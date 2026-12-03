"""Reads the UCSD Book Graph (Goodreads) files into tidy tables.

Download the files yourself from the UCSD McAuley Lab page (academic use only; never commit or
redistribute them) and put them in ``data/raw/``. A genre subset such as *poetry* or
*mystery_thriller_crime* is a good start (WP3 task 3.1). Files are gzip'd JSON lines:

* ``goodreads_books_<subset>.json.gz``         book metadata
* ``goodreads_interactions_<subset>.json.gz``  user_id, book_id, rating, date_added, ...
* ``goodreads_reviews_<subset>.json.gz``       user_id, book_id, rating, review_text, ...
* ``goodreads_book_genres_initial.json.gz``    optional fuzzy genre labels
"""

import gzip
import json
from collections.abc import Iterator
from pathlib import Path

import pandas as pd


def read_jsonl(path: Path, limit: int | None = None) -> Iterator[dict]:
    opener = gzip.open if str(path).endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8") as fh:
        for i, line in enumerate(fh):
            if limit is not None and i >= limit:
                break
            if line.strip():
                yield json.loads(line)


def load_interactions(
    interactions_path: Path, reviews_path: Path | None = None, max_users: int | None = None
) -> pd.DataFrame:
    cols = ["user_id", "book_id", "rating", "date_added"]
    df = pd.DataFrame(
        ({c: r.get(c) for c in cols} for r in read_jsonl(interactions_path)), columns=cols
    )
    df = df[df["rating"].astype(int) > 0]  # 0 means "shelved but not rated"
    df["rating"] = df["rating"].astype(int)
    if max_users is not None:
        keep = df["user_id"].drop_duplicates().iloc[:max_users]
        df = df[df["user_id"].isin(set(keep))]
    if reviews_path is not None:
        rev = pd.DataFrame(
            (
                {
                    "user_id": r["user_id"],
                    "book_id": r["book_id"],
                    "review_text": r.get("review_text", ""),
                }
                for r in read_jsonl(reviews_path)
            ),
            columns=["user_id", "book_id", "review_text"],
        ).drop_duplicates(["user_id", "book_id"])
        df = df.merge(rev, on=["user_id", "book_id"], how="left")
    else:
        df["review_text"] = ""
    df["review_text"] = df["review_text"].fillna("")
    df["timestamp"] = pd.to_datetime(
        df.pop("date_added"), format="%a %b %d %H:%M:%S %z %Y", errors="coerce", utc=True
    )
    return df.drop_duplicates(["user_id", "book_id"]).reset_index(drop=True)


# Goodreads mixes ISO 639-2 codes ("eng", "tur", "spa") with locales ("en-US", "en-GB").
_ISO3_TO_1 = {
    "eng": "en",
    "tur": "tr",
    "spa": "es",
    "por": "pt",
    "per": "fa",
    "fas": "fa",
    "ara": "ar",
    "ita": "it",
    "fre": "fr",
    "fra": "fr",
    "ger": "de",
    "deu": "de",
    "dut": "nl",
    "nld": "nl",
    "ind": "id",
    "jpn": "ja",
    "rus": "ru",
    "pol": "pl",
    "swe": "sv",
    "gre": "el",
    "ell": "el",
}


def normalize_language(code: str | None) -> str:
    """Return a two-letter code, or "" when Goodreads has no language for the book."""
    code = (code or "").strip().lower()
    if not code:
        return ""
    base = code.split("-")[0]
    return _ISO3_TO_1.get(base, base[:8])


def load_books(books_path: Path, genres_path: Path | None, book_ids: set[str]) -> pd.DataFrame:
    genres: dict[str, list[str]] = {}
    if genres_path is not None:
        for r in read_jsonl(genres_path):
            if r["book_id"] in book_ids:
                genres[r["book_id"]] = sorted(r.get("genres", {}))
    rows = []
    for r in read_jsonl(books_path):
        if r["book_id"] not in book_ids:
            continue
        authors = r.get("authors") or []
        rows.append(
            {
                "book_id": r["book_id"],
                "title": r.get("title_without_series") or r.get("title", ""),
                "author": ",".join(a.get("author_id", "") for a in authors),
                "description": r.get("description", ""),
                "language": normalize_language(r.get("language_code")),
                "genres": genres.get(r["book_id"], []),
                "popularity": int(r.get("ratings_count") or 0),
            }
        )
    return pd.DataFrame(rows)
