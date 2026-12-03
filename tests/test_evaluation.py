import numpy as np
import pandas as pd
import pytest

from aurelia.embeddings import HashingEmbedder
from aurelia.evaluation import protocol, runner, stats, synthetic


def test_bootstrap_ci_contains_mean():
    mean, lo, hi = stats.bootstrap_ci(np.arange(100), n_boot=500)
    assert lo < mean < hi
    assert mean == pytest.approx(49.5)


def test_paired_comparison_detects_a_clear_gain():
    rng = np.random.default_rng(0)
    b = rng.random(200)
    res = stats.paired_comparison(b + 0.1 + rng.normal(0, 0.01, 200), b, n_boot=200)
    assert res["mean_diff"] == pytest.approx(0.1, abs=0.005)
    assert res["ci_low"] > 0 and res["wilcoxon_p"] < 0.01


def test_paired_comparison_handles_no_difference():
    res = stats.paired_comparison([0.2, 0.3], [0.2, 0.3], n_boot=50)
    assert res["mean_diff"] == 0 and res["wilcoxon_p"] == 1.0


@pytest.fixture()
def toy() -> pd.DataFrame:
    rows = []
    for u, n_liked, n_text in (("ok", 8, 5), ("few", 5, 5), ("notext", 9, 2)):
        for i in range(n_liked):
            rows.append(
                {
                    "user_id": u,
                    "book_id": f"{u}{i}",
                    "rating": 5,
                    "timestamp": i,
                    "review_text": f"note {u}{i}" if i < n_text else "",
                }
            )
        rows.append(
            {
                "user_id": u,
                "book_id": f"{u}-bad",
                "rating": 1,
                "timestamp": 99,
                "review_text": "meh",
            }
        )
    return pd.DataFrame(rows)


def test_eligibility(toy):
    assert protocol.eligible_users(toy) == ["ok"]
    report = protocol.eligibility_report(toy)
    assert report["eligible_users"] == 1 and report["users"] == 3


def test_cases_do_not_leak_hidden_books(toy):
    for strategy in ("earliest", "random"):
        for n in (1, 3, 5):
            (case,) = protocol.make_cases(toy, ["ok"], n, strategy, seed=1)
            assert len(case.seeds) == n
            assert not set(case.seeds) & case.targets
            # notes come only from seed books
            assert set(case.notes) == {f"note {b}" for b in case.seeds}
            assert "ok-bad" not in case.targets  # disliked books are never targets


def test_earliest_strategy_takes_first_reviewed_books(toy):
    (case,) = protocol.make_cases(toy, ["ok"], 3, "earliest")
    assert case.seeds == ("ok0", "ok1", "ok2")


def test_training_data_excludes_eval_users(toy):
    train = protocol.training_interactions(toy, ["ok"])
    assert "ok" not in set(train["user_id"])


def test_synthetic_end_to_end(tmp_path):
    books, inter = synthetic.generate(n_users=80, n_books=120, seed=3)
    emb = HashingEmbedder(64)
    texts = [
        f"{t}. {d}. {' '.join(g)}"
        for t, d, g in zip(books.title, books.description, books.genres, strict=True)
    ]
    cfg = runner.ExperimentConfig(n_boot=50, max_eval_users=40, tune=False, data_label="SYNTHETIC")
    result = runner.run(cfg, books, emb.encode(texts), inter, emb)

    assert set(result.summary["system"]) == {"B0", "B1", "B2", "H1", "H2"}
    assert set(result.summary["notes"]) == {False, True}
    assert result.summary["ndcg"].between(0, 1).all()
    # Signals carry information on data built from genre clusters: H1 should beat popularity.
    s = result.summary.set_index(["strategy", "n_seeds", "system", "notes"])
    assert s.loc[("earliest", 3, "H1", False), "ndcg"] > s.loc[("earliest", 3, "B0", False), "ndcg"]
    # O3: re-ranking should not lower intra-list diversity.
    assert (
        s.loc[("earliest", 3, "H2", True), "ild"]
        >= s.loc[("earliest", 3, "H1", True), "ild"] - 1e-9
    )

    path = runner.write_report(result, tmp_path / "report")
    text = path.read_text()
    assert "SYNTHETIC" in text and "stands in for private notes" in text
    assert (tmp_path / "report" / "comparisons.csv").exists()


def test_too_few_users_raises(toy):
    books = pd.DataFrame(
        {"book_id": toy["book_id"].unique(), "genres": [[]] * toy["book_id"].nunique()}
    )
    emb = HashingEmbedder(16)
    with pytest.raises(ValueError, match="data ladder"):
        runner.run(
            runner.ExperimentConfig(tune=False), books, emb.encode(list(books.book_id)), toy, emb
        )


def test_goodreads_language_codes():
    from aurelia.pipeline.goodreads import normalize_language

    assert normalize_language("eng") == "en"
    assert normalize_language("en-US") == "en"
    assert normalize_language("tur") == "tr"
    assert normalize_language("per") == "fa"
    assert normalize_language("") == "" and normalize_language(None) == ""


def test_collapse_editions_to_works():
    from aurelia.pipeline.goodreads import collapse_to_works

    editions = pd.DataFrame(
        [
            # work 7: two editions, the second is more popular but has no description
            ("1", "7", "Leaves of Grass", "a1", "Whitman's poems", "en", ["poetry"], 10),
            ("2", "7", "Leaves of Grass (Deluxe)", "a1", "", "", ["classics"], 50),
            ("3", "", "Standalone", "a2", "desc", "tr", [], 5),  # no work id
        ],
        columns=[
            "book_id",
            "work_id",
            "title",
            "author",
            "description",
            "language",
            "genres",
            "popularity",
        ],
    )
    ts = pd.to_datetime(["2015-01-01", "2016-01-01", "2014-01-01", "2014-06-01"], utc=True)
    inter = pd.DataFrame(
        {
            "user_id": ["u", "u", "v", "v"],
            "book_id": ["1", "2", "1", "3"],
            "rating": [3, 5, 4, 2],
            "review_text": ["first read", "loved it on reread", "", ""],
            "timestamp": ts,
        }
    )
    books, out = collapse_to_works(editions, inter)

    w = books.set_index("book_id")
    assert set(w.index) == {"w7", "b3"}
    assert w.loc["w7", "title"] == "Leaves of Grass (Deluxe)"  # most-rated edition
    assert w.loc["w7", "description"] == "Whitman's poems"  # falls back to another edition
    assert w.loc["w7", "language"] == "en"
    assert w.loc["w7", "genres"] == ["classics", "poetry"]
    assert w.loc["w7", "popularity"] == 60
    assert sorted(w.loc["w7", "edition_ids"]) == ["1", "2"]

    o = out.set_index(["user_id", "book_id"]).sort_index()
    assert len(o) == 3
    u = o.loc[("u", "w7")]
    assert u["rating"] == 5  # the most recent rating
    assert u["timestamp"] == ts[0]  # the earliest date added
    assert u["review_text"] == "first read\n\nloved it on reread"
    assert o.loc[("v", "b3"), "rating"] == 2


def test_author_field_uses_names_and_main_role():
    from aurelia.pipeline.goodreads import author_field

    names = {"1": "Rumi", "2": "Coleman Barks", "3": "Someone"}
    authors = [{"author_id": "1", "role": ""}, {"author_id": "2", "role": "Translator"}]
    assert author_field(authors, names) == "Rumi"
    # only contributors with a role: keep them rather than return nothing
    assert author_field([{"author_id": "2", "role": "Translator"}], names) == "Coleman Barks"
    # no names table: never embed numeric ids
    assert author_field(authors, None) == ""
