"""Cold-start protocol (proposal Sections 3.1 and 3.4).

* A rating of 4 or more counts as liked.
* An eligible user has at least ``min_liked`` (6) liked books, and at least ``max_seeds`` (5)
  of them carry review text, so every seed can contribute a note.
* For n in {1, 3, 5} we keep n liked books as seeds and hide the user's other liked books as
  targets. Strategy "earliest" takes the first n by time, "random" draws n at random.
* Only the review text of seed books is used as notes, so nothing from hidden books leaks in.
* Evaluation users (validation and test) are removed entirely from the data used to build the
  collaborative-filtering matrix and popularity counts.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

LIKE_THRESHOLD = 4


@dataclass(frozen=True)
class ColdStartCase:
    user_id: object
    n_seeds: int
    strategy: str
    seeds: tuple  # book ids
    targets: frozenset  # book ids
    notes: tuple[str, ...]  # review text of the seed books, standing in for private notes


def liked_rows(interactions: pd.DataFrame) -> pd.DataFrame:
    return interactions[interactions["rating"] >= LIKE_THRESHOLD]


def _has_text(s: pd.Series) -> pd.Series:
    return s.fillna("").astype(str).str.strip().str.len() > 0


def eligible_users(interactions: pd.DataFrame, min_liked: int = 6, max_seeds: int = 5) -> list:
    liked = liked_rows(interactions)
    if "review_text" not in liked:
        return []
    per_user = (
        liked.assign(_txt=_has_text(liked["review_text"]))
        .groupby("user_id")
        .agg(n_liked=("book_id", "nunique"), n_text=("_txt", "sum"))
    )
    ok = per_user[(per_user["n_liked"] >= min_liked) & (per_user["n_text"] >= max_seeds)]
    return sorted(ok.index.tolist(), key=str)


def eligibility_report(interactions: pd.DataFrame, min_liked: int = 6, max_seeds: int = 5) -> dict:
    """Numbers for WP3 task 3.2, 'count eligible users'."""
    liked = liked_rows(interactions)
    users = eligible_users(interactions, min_liked, max_seeds)
    return {
        "users": int(interactions["user_id"].nunique()),
        "books": int(interactions["book_id"].nunique()),
        "interactions": int(len(interactions)),
        "liked_interactions": int(len(liked)),
        "with_review_text": int(
            _has_text(interactions.get("review_text", pd.Series([], dtype=str))).sum()
        ),
        "users_with_min_liked": int(
            (liked.groupby("user_id")["book_id"].nunique() >= min_liked).sum()
        ),
        "eligible_users": len(users),
    }


def split_users(
    users: list,
    val_frac: float = 0.2,
    eval_frac: float = 0.5,
    max_eval_users: int | None = None,
    seed: int = 0,
) -> tuple[list, list]:
    """Pick evaluation users and split them into validation and test.

    Only ``eval_frac`` of the eligible users are held out; the rest stay in the training data,
    otherwise collaborative filtering and popularity would have nothing to learn from.
    """
    rng = np.random.default_rng(seed)
    order = list(users)
    rng.shuffle(order)
    n_eval = int(round(len(order) * eval_frac))
    if max_eval_users is not None:
        n_eval = min(n_eval, max_eval_users)
    order = order[: max(n_eval, min(2, len(order)))]
    n_val = max(1, int(round(len(order) * val_frac))) if len(order) > 1 else 0
    return order[:n_val], order[n_val:]


def make_cases(
    interactions: pd.DataFrame,
    users: list,
    n_seeds: int,
    strategy: str = "earliest",
    seed: int = 0,
) -> list[ColdStartCase]:
    if strategy not in ("earliest", "random"):
        raise ValueError("strategy must be 'earliest' or 'random'")
    rng = np.random.default_rng(seed)
    liked = liked_rows(interactions)
    liked = liked[liked["user_id"].isin(set(users))].drop_duplicates(["user_id", "book_id"])
    if "timestamp" in liked:
        liked = liked.sort_values(["user_id", "timestamp"], kind="stable")
    cases = []
    for user_id, rows in liked.groupby("user_id", sort=False):
        pool = rows[_has_text(rows["review_text"])]
        if len(pool) < n_seeds:
            continue
        if strategy == "earliest":
            seed_rows = pool.iloc[:n_seeds]
        else:
            seed_rows = pool.iloc[np.sort(rng.choice(len(pool), size=n_seeds, replace=False))]
        seeds = tuple(seed_rows["book_id"].tolist())
        targets = frozenset(rows["book_id"].tolist()) - set(seeds)
        if not targets:
            continue
        cases.append(
            ColdStartCase(
                user_id=user_id,
                n_seeds=n_seeds,
                strategy=strategy,
                seeds=seeds,
                targets=targets,
                notes=tuple(seed_rows["review_text"].astype(str).tolist()),
            )
        )
    return cases


def training_interactions(interactions: pd.DataFrame, eval_users: list) -> pd.DataFrame:
    return interactions[~interactions["user_id"].isin(set(eval_users))]
