"""Runs the cold-start experiment end to end and writes the evaluation report (WP4-WP9)."""

import itertools
import json
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

import numpy as np
import pandas as pd

from aurelia.embeddings import Embedder
from aurelia.evaluation import metrics, protocol, stats
from aurelia.recommender.algorithms import SYSTEMS, ItemIndex, UserProfile, Weights, recommend

METRICS = ("ndcg", "precision", "recall", "ild")


@dataclass
class ExperimentConfig:
    seeds: tuple[int, ...] = (1, 3, 5)
    strategies: tuple[str, ...] = ("earliest", "random")
    systems: tuple[str, ...] = SYSTEMS
    k: int = 10
    n_boot: int = 1000
    val_frac: float = 0.2  # share of evaluation users used for tuning
    eval_frac: float = 0.5  # share of eligible users held out; the rest train CF/popularity
    max_eval_users: int | None = None
    seed: int = 0
    tune: bool = True
    data_label: str = "real"  # "real", "reduced", or "SYNTHETIC" - printed on every result


@dataclass
class ExperimentResult:
    config: ExperimentConfig
    weights: Weights
    eligibility: dict
    per_user: pd.DataFrame
    summary: pd.DataFrame
    comparisons: pd.DataFrame
    notes: list[str] = field(default_factory=list)


def build_index(books: pd.DataFrame, book_embeddings: np.ndarray, train: pd.DataFrame) -> ItemIndex:
    liked = protocol.liked_rows(train)
    return ItemIndex.build(
        item_ids=books["book_id"].tolist(),
        embeddings=book_embeddings,
        genres=books["genres"].tolist() if "genres" in books else [[]] * len(books),
        likes=zip(liked["user_id"], liked["book_id"], strict=True),
    )


def embed_notes(cases: list[protocol.ColdStartCase], embedder: Embedder) -> dict[str, np.ndarray]:
    texts = sorted({t for c in cases for t in c.notes})
    if not texts:
        return {}
    vecs = embedder.encode(texts)
    return dict(zip(texts, vecs, strict=True))


def profile_for(case: protocol.ColdStartCase, index: ItemIndex, note_vecs: dict) -> UserProfile:
    notes = [note_vecs[t] for t in case.notes if t in note_vecs]
    return UserProfile(
        liked=[index.pos[b] for b in case.seeds if b in index.pos],
        note_embeddings=np.stack(notes) if notes else None,
    )


def evaluate(
    index: ItemIndex,
    cases: list[protocol.ColdStartCase],
    system: str,
    use_notes: bool,
    w: Weights,
    k: int,
    note_vecs: dict,
) -> tuple[pd.DataFrame, float]:
    rows, lists = [], []
    for case in cases:
        targets = {index.pos[b] for b in case.targets if b in index.pos}
        if not targets:
            continue
        recs = recommend(system, index, profile_for(case, index, note_vecs), k, w, use_notes)
        lists.append(recs)
        rows.append(
            {
                "user_id": case.user_id,
                "ndcg": metrics.ndcg_at_k(recs, targets, k),
                "precision": metrics.precision_at_k(recs, targets, k),
                "recall": metrics.recall_at_k(recs, targets, k),
                "ild": metrics.intra_list_diversity(recs, index.embeddings),
            }
        )
    return pd.DataFrame(rows), metrics.catalog_coverage(lists, len(index))


def tune_weights(
    index: ItemIndex, val_cases: list[protocol.ColdStartCase], note_vecs: dict, k: int
) -> Weights:
    """Grid search on validation users only. Never touches test users."""
    if not val_cases:
        return Weights()

    def mean_ndcg(w: Weights, system: str = "H1") -> float:
        df, _ = evaluate(index, val_cases, system, True, w, k, note_vecs)
        return float(df["ndcg"].mean()) if len(df) else 0.0

    best, best_score = Weights(), -1.0
    for a, b, g, eta in itertools.product(
        (0.5, 1.0), (0.0, 0.5, 1.0), (0.0, 0.2), (0.25, 0.5, 1.0)
    ):
        w = Weights(alpha=a, beta=b, gamma=g, eta=eta, nu=0.0)
        s = mean_ndcg(w)
        if s > best_score:
            best, best_score = w, s
    # Second stage: how notes enter H1 (inside the content profile, as a separate term, or
    # both). nu = 0 and eta = 0 are in the grid, so "notes off" can win.
    for eta, nu in itertools.product((0.0, 0.25, 0.5, 1.0), (0.0, 0.25, 0.5, 1.0)):
        w = replace(best, eta=eta, nu=nu)
        s = mean_ndcg(w)
        if s > best_score:
            best, best_score = w, s
    # O3: pick the most diverse lambda whose NDCG stays within 5% (relative) of plain H1.
    for lam in (0.5, 0.6, 0.7, 0.8, 0.9):
        if mean_ndcg(replace(best, lam=lam), "H2") >= 0.95 * best_score:
            return replace(best, lam=lam)
    return replace(best, lam=0.9)


def _summarise(per_user: pd.DataFrame, coverage: dict, n_boot: int, seed: int) -> pd.DataFrame:
    rows = []
    keys = ["strategy", "n_seeds", "system", "notes"]
    for key, grp in per_user.groupby(keys, sort=True):
        row = dict(zip(keys, key, strict=True))
        row["users"] = len(grp)
        for m in METRICS:
            mean, lo, hi = stats.bootstrap_ci(grp[m], n_boot=n_boot, seed=seed)
            row.update({m: mean, f"{m}_ci_low": lo, f"{m}_ci_high": hi})
        row["coverage"] = coverage[key]
        rows.append(row)
    return pd.DataFrame(rows)


def _paired(per_user, strategy, n, sys_a, notes_a, sys_b, notes_b, metric, n_boot, seed):
    def pick(system, notes):
        sel = per_user[
            (per_user["strategy"] == strategy)
            & (per_user["n_seeds"] == n)
            & (per_user["system"] == system)
            & (per_user["notes"] == notes)
        ]
        return sel.set_index("user_id")[metric]

    a, b = pick(sys_a, notes_a), pick(sys_b, notes_b)
    common = a.index.intersection(b.index)
    if len(common) == 0:
        return None
    res = stats.paired_comparison(a[common].to_numpy(), b[common].to_numpy(), n_boot, seed)
    return {
        "strategy": strategy,
        "n_seeds": n,
        "a": f"{sys_a}{'+notes' if notes_a else ''}",
        "b": f"{sys_b}{'+notes' if notes_b else ''}",
        "metric": metric,
        **res,
    }


def _comparisons(per_user: pd.DataFrame, cfg: ExperimentConfig) -> pd.DataFrame:
    rows = []
    for strategy, n in itertools.product(cfg.strategies, cfg.seeds):
        args = (cfg.n_boot, cfg.seed)
        # O2: value of notes, per system.
        for system in cfg.systems:
            rows.append(_paired(per_user, strategy, n, system, True, system, False, "ndcg", *args))
        # O1: hybrid against the popularity and content-only baselines.
        for notes in (False, True):
            for base in ("B0", "B1"):
                if {"H1", base} <= set(cfg.systems):
                    rows.append(
                        _paired(per_user, strategy, n, "H1", notes, base, notes, "ndcg", *args)
                    )
        # O3: re-ranking against the plain hybrid.
        if {"H1", "H2"} <= set(cfg.systems):
            for m in ("ndcg", "ild"):
                rows.append(_paired(per_user, strategy, n, "H2", True, "H1", True, m, *args))
    return pd.DataFrame([r for r in rows if r is not None])


def run(
    cfg: ExperimentConfig,
    books: pd.DataFrame,
    book_embeddings: np.ndarray,
    interactions: pd.DataFrame,
    embedder: Embedder,
) -> ExperimentResult:
    books = books.reset_index(drop=True)
    eligibility = protocol.eligibility_report(interactions, max_seeds=max(cfg.seeds))
    users = protocol.eligible_users(interactions, max_seeds=max(cfg.seeds))
    if len(users) < 2:
        raise ValueError(
            f"only {len(users)} eligible users; move down the data ladder (proposal R1)"
        )
    val_users, test_users = protocol.split_users(
        users, cfg.val_frac, cfg.eval_frac, cfg.max_eval_users, cfg.seed
    )
    train = protocol.training_interactions(interactions, val_users + test_users)
    index = build_index(books, book_embeddings, train)

    all_cases = {
        (s, n, part): protocol.make_cases(interactions, us, n, s, cfg.seed)
        for s in cfg.strategies
        for n in cfg.seeds
        for part, us in (("val", val_users), ("test", test_users))
    }
    note_vecs = embed_notes([c for cs in all_cases.values() for c in cs], embedder)

    weights = Weights()
    if cfg.tune:
        mid = sorted(cfg.seeds)[len(cfg.seeds) // 2]
        weights = tune_weights(index, all_cases[(cfg.strategies[0], mid, "val")], note_vecs, cfg.k)

    frames, coverage = [], {}
    for s, n in itertools.product(cfg.strategies, cfg.seeds):
        cases = all_cases[(s, n, "test")]
        for system, notes in itertools.product(cfg.systems, (False, True)):
            df, cov = evaluate(index, cases, system, notes, weights, cfg.k, note_vecs)
            frames.append(df.assign(strategy=s, n_seeds=n, system=system, notes=notes))
            coverage[(s, n, system, notes)] = cov
    per_user = pd.concat(frames, ignore_index=True)

    return ExperimentResult(
        config=cfg,
        weights=weights,
        eligibility=eligibility | {"val_users": len(val_users), "test_users": len(test_users)},
        per_user=per_user,
        summary=_summarise(per_user, coverage, cfg.n_boot, cfg.seed),
        comparisons=_comparisons(per_user, cfg),
        notes=[
            f"Data: {cfg.data_label}. Review text of seed books stands in for private notes "
            "(proposal limitation R2).",
            f"Embedder: {embedder.name}.",
        ],
    )


def write_report(result: ExperimentResult, outdir: Path) -> Path:
    outdir.mkdir(parents=True, exist_ok=True)
    result.per_user.to_csv(outdir / "per_user.csv", index=False)
    result.summary.to_csv(outdir / "summary.csv", index=False)
    result.comparisons.to_csv(outdir / "comparisons.csv", index=False)
    meta = {
        "config": asdict(result.config),
        "weights": asdict(result.weights),
        "eligibility": result.eligibility,
    }
    (outdir / "run.json").write_text(json.dumps(meta, indent=2, default=str))

    k = result.config.k
    lines = [f"# Aurelia cold-start evaluation ({result.config.data_label})", ""]
    lines += [f"> {n}" for n in result.notes] + [""]
    lines += ["## Data", "", "```json", json.dumps(result.eligibility, indent=2), "```", ""]
    lines += ["## Tuned weights (validation users)", "", f"`{asdict(result.weights)}`", ""]
    lines += [f"## Summary (mean with 95% bootstrap CI, k={k})", ""]
    cols = ["strategy", "n_seeds", "system", "notes", "users"]
    view = result.summary[cols].copy()
    for m in ("ndcg", "precision", "recall", "ild"):
        s = result.summary
        view[f"{m}@{k}" if m != "ild" else "ILD"] = [
            f"{a:.4f} [{lo:.4f}, {hi:.4f}]"
            for a, lo, hi in zip(s[m], s[f"{m}_ci_low"], s[f"{m}_ci_high"], strict=True)
        ]
    view["coverage"] = result.summary["coverage"].map(lambda x: f"{x:.3f}")
    lines += [view.to_markdown(index=False), ""]
    lines += ["## Paired comparisons (A - B, one-sided H1: A > B)", ""]
    if len(result.comparisons):
        lines += [result.comparisons.to_markdown(index=False, floatfmt=".4f"), ""]
    path = outdir / "report.md"
    path.write_text("\n".join(lines))
    return path
