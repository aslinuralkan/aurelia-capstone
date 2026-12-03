"""Reads the UCSD Book Graph (Goodreads) files into tidy tables.

Download the files yourself from the UCSD McAuley Lab page (academic use only; never commit or
redistribute them) and put them in ``data/raw/``. A genre subset such as *poetry* or
*mystery_thriller_crime* is a good start (WP3 task 3.1). Files are gzip'd JSON lines:

* ``goodreads_books_<subset>.json.gz``         book metadata
* ``goodreads_interactions_<subset>.json.gz``  user_id, book_id, rating, date_added, ...
* ``goodreads_reviews_<subset>.json.gz``       user_id, book_id, rating, review_text, ...
* ``goodreads_book_genres_initial.json.gz``    optional fuzzy genre labels
* ``goodreads_book_authors.json.gz``           optional author names (books only carry ids)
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


def load_author_names(authors_path: Path, author_ids: set[str] | None = None) -> dict[str, str]:
    names = {}
    for r in read_jsonl(authors_path):
        aid = str(r.get("author_id", ""))
        if author_ids is None or aid in author_ids:
            names[aid] = (r.get("name") or "").strip()
    return names


def author_field(authors: list[dict], names: dict[str, str] | None) -> str:
    """Names of the main authors; translators, illustrators etc. only if there is no main one.

    Without a names table this returns "": raw Goodreads ids are numbers and would only add
    noise to the text we embed.
    """
    if not names:
        return ""
    main = [a for a in authors if not (a.get("role") or "").strip()] or authors
    out = [names.get(str(a.get("author_id", "")), "") for a in main]
    return ", ".join(dict.fromkeys(n for n in out if n))


def load_books(
    books_path: Path,
    genres_path: Path | None,
    book_ids: set[str],
    authors_path: Path | None = None,
) -> pd.DataFrame:
    names = load_author_names(authors_path) if authors_path is not None else None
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
                "work_id": str(r.get("work_id") or ""),
                "title": r.get("title_without_series") or r.get("title", ""),
                "author": author_field(authors, names),
                "author_ids": ",".join(str(a.get("author_id", "")) for a in authors),
                "description": r.get("description", ""),
                "language": normalize_language(r.get("language_code")),
                "genres": genres.get(r["book_id"], []),
                "popularity": int(r.get("ratings_count") or 0),
            }
        )
    return pd.DataFrame(rows)


def collapse_to_works(
    editions: pd.DataFrame, interactions: pd.DataFrame
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Merge every edition and translation of a work into one catalog item.

    Goodreads lists each edition as its own book, so without this the recommender would
    suggest other editions of a book the reader already liked.

    Books: the key becomes ``w<work_id>`` (or ``b<book_id>`` when a book has no work id). The
    representative edition is the one with the most ratings; it gives the title, author,
    description and language, falling back to another edition when a field is empty. Genres
    are the union over editions, popularity the sum. ``edition_ids`` keeps the source ids.

    Interactions: one row per (user, work). The rating is the most recent one, the timestamp
    the earliest (so "earliest seeds" keeps its meaning) and review texts are joined.
    """
    ed = editions.copy()
    ed["work_key"] = [
        f"w{w}" if w else f"b{b}" for w, b in zip(ed["work_id"], ed["book_id"], strict=True)
    ]
    ed = ed.sort_values(["work_key", "popularity"], ascending=[True, False], kind="stable")

    def first_nonempty(col: pd.Series) -> str:
        for v in col:
            if isinstance(v, str) and v.strip():
                return v
        return ""

    grouped = ed.groupby("work_key", sort=False)
    books = pd.DataFrame(
        {
            "book_id": list(grouped.groups),
            "title": grouped["title"].agg(first_nonempty).to_numpy(),
            "author": grouped["author"].agg(first_nonempty).to_numpy(),
            "author_ids": grouped["author_ids"].agg(first_nonempty).to_numpy()
            if "author_ids" in ed
            else "",
            "description": grouped["description"].agg(first_nonempty).to_numpy(),
            "language": grouped["language"].agg(first_nonempty).to_numpy(),
            "genres": grouped["genres"]
            .agg(lambda gs: sorted({g for lst in gs for g in lst}))
            .to_numpy(),
            "popularity": grouped["popularity"].sum().to_numpy(),
            "edition_ids": grouped["book_id"].agg(list).to_numpy(),
        }
    )

    to_work = dict(zip(ed["book_id"], ed["work_key"], strict=True))
    inter = interactions[interactions["book_id"].isin(to_work)].copy()
    inter["book_id"] = inter["book_id"].map(to_work)
    inter = inter.sort_values(["user_id", "book_id", "timestamp"], kind="stable")
    dup = inter.duplicated(["user_id", "book_id"], keep=False)
    single, multi = inter[~dup], inter[dup]
    if len(multi):

        def join_reviews(texts: pd.Series) -> str:
            seen = [t for t in dict.fromkeys(texts) if isinstance(t, str) and t.strip()]
            return "\n\n".join(seen)

        g = multi.groupby(["user_id", "book_id"], sort=False)
        merged = g.agg(
            rating=("rating", "last"),
            review_text=("review_text", join_reviews),
            timestamp=("timestamp", "min"),
        ).reset_index()
        inter = pd.concat([single, merged[single.columns]], ignore_index=True)
    return books, inter.reset_index(drop=True)
