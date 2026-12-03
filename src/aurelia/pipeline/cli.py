"""Command line for the offline pipeline and the database seed.

aurelia prepare --interactions ... --reviews ... --books ... [--genres ...]   (WP3)
aurelia count-eligible                                                       (WP3, M1)
aurelia embed                                                                (WP5)
aurelia experiment [--synthetic]                                             (WP4-WP9)
aurelia seed-db [--catalog seed/demo_catalog.json]
aurelia load-goodreads [--data data/processed] [--no-likes]
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from aurelia.config import get_settings
from aurelia.embeddings import book_text, get_embedder

DATA = Path("data/processed")


def _books_texts(books: pd.DataFrame) -> list[str]:
    return [
        book_text(r.title, r.author, r.description, list(r.genres))
        for r in books.itertuples(index=False)
    ]


def cmd_prepare(args) -> None:
    from aurelia.pipeline import goodreads

    args.out.mkdir(parents=True, exist_ok=True)
    inter = goodreads.load_interactions(args.interactions, args.reviews, args.max_users)
    books = goodreads.load_books(args.books, args.genres, set(inter["book_id"]), args.authors)
    inter = inter[inter["book_id"].isin(set(books["book_id"]))]
    if not args.keep_editions:
        n_ed, n_int = len(books), len(inter)
        books, inter = goodreads.collapse_to_works(books, inter)
        print(
            f"collapsed {n_ed:,} editions into {len(books):,} works; "
            f"{n_int:,} interactions into {len(inter):,}"
        )
    inter.to_parquet(args.out / "interactions.parquet", index=False)
    books.to_parquet(args.out / "books.parquet", index=False)
    print(f"wrote {len(inter):,} interactions and {len(books):,} books to {args.out}")


def cmd_count_eligible(args) -> None:
    from aurelia.evaluation.protocol import eligibility_report

    inter = pd.read_parquet(args.data / "interactions.parquet")
    report = eligibility_report(inter, min_liked=args.min_liked, max_seeds=args.max_seeds)
    print(json.dumps(report, indent=2))


def cmd_embed(args) -> None:
    books = pd.read_parquet(args.data / "books.parquet")
    embedder = get_embedder(get_settings())
    vecs = embedder.encode(_books_texts(books))
    np.save(args.data / "book_embeddings.npy", vecs)
    (args.data / "book_embeddings.json").write_text(
        json.dumps({"model": embedder.name, "n": len(books), "dim": int(vecs.shape[1])})
    )
    print(f"embedded {len(books):,} books with {embedder.name}")


def cmd_experiment(args) -> None:
    from aurelia.evaluation import runner, synthetic

    embedder = get_embedder(get_settings())
    if args.synthetic:
        books, inter = synthetic.generate(seed=args.seed)
        book_vecs = embedder.encode(_books_texts(books))
        label = "SYNTHETIC"
    else:
        books = pd.read_parquet(args.data / "books.parquet")
        inter = pd.read_parquet(args.data / "interactions.parquet")
        book_vecs = np.load(args.data / "book_embeddings.npy")
        label = args.label
    cfg = runner.ExperimentConfig(
        n_boot=args.n_boot,
        max_eval_users=args.max_eval_users,
        seed=args.seed,
        tune=not args.no_tune,
        data_label=label,
    )
    result = runner.run(cfg, books, book_vecs, inter, embedder)
    path = runner.write_report(result, args.out)
    print(f"report written to {path}")


def cmd_seed_db(args) -> None:
    from sqlalchemy import select

    from aurelia.catalog.models import Book, BookEmbedding
    from aurelia.db import make_engine, make_sessionmaker

    settings = get_settings()
    embedder = get_embedder(settings)
    session = make_sessionmaker(make_engine(settings.database_url))()
    data = json.loads(args.catalog.read_text(encoding="utf-8"))
    added = 0
    with session:
        existing = set(session.scalars(select(Book.external_id)).all())
        new = [b for b in data if b["external_id"] not in existing]
        if new:
            texts = [book_text(b["title"], b["author"], b["description"], b["genres"]) for b in new]
            for b, vec in zip(new, embedder.encode(texts), strict=True):
                book = Book(**b)
                book.embedding = BookEmbedding(model_name=embedder.name, embedding=vec)
                session.add(book)
                added += 1
            session.commit()
    print(f"seeded {added} new books ({len(data) - added} already present) with {embedder.name}")
    from aurelia.pipeline.dbload import reembed_stale

    with session:
        n_books, n_notes = reembed_stale(session, embedder)
    if n_books or n_notes:
        print(f"re-embedded {n_books} books and {n_notes} notes with {embedder.name}")


def cmd_load_goodreads(args) -> None:
    """Load the prepared Goodreads works (and their likes) into the app database."""
    from aurelia.db import make_engine, make_sessionmaker
    from aurelia.pipeline.dbload import load_catalog

    settings = get_settings()
    meta = json.loads((args.data / "book_embeddings.json").read_text())
    expected = settings.sbert_model if settings.embedder == "sbert" else None
    if meta["model"] != expected:
        raise SystemExit(
            f"book_embeddings.npy was made with {meta['model']}, but the app embeds notes with "
            f"{settings.embedder!r}{' (' + expected + ')' if expected else ''}. Set "
            "AURELIA_EMBEDDER=sbert, or rerun `aurelia embed` with the app's embedder."
        )
    books = pd.read_parquet(args.data / "books.parquet")
    vecs = np.load(args.data / "book_embeddings.npy")
    inter = (
        None
        if args.no_likes
        else pd.read_parquet(
            args.data / "interactions.parquet", columns=["user_id", "book_id", "rating"]
        )
    )
    session = make_sessionmaker(make_engine(settings.database_url))()
    with session:
        n_books, n_likes = load_catalog(session, books, vecs, meta["model"], inter)
    print(
        f"loaded {n_books:,} books and {n_likes:,} likes ({len(books) - n_books:,} already present)"
    )


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="aurelia")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("prepare", help="read raw UCSD Goodreads files into parquet")
    s.add_argument("--interactions", type=Path, required=True)
    s.add_argument("--reviews", type=Path)
    s.add_argument("--books", type=Path, required=True)
    s.add_argument("--genres", type=Path)
    s.add_argument("--authors", type=Path, help="goodreads_book_authors.json.gz (author names)")
    s.add_argument("--max-users", type=int)
    s.add_argument("--keep-editions", action="store_true", help="do not merge editions into works")
    s.add_argument("--out", type=Path, default=DATA)
    s.set_defaults(func=cmd_prepare)

    s = sub.add_parser("count-eligible", help="how many users qualify for the cold-start test")
    s.add_argument("--data", type=Path, default=DATA)
    s.add_argument("--min-liked", type=int, default=6)
    s.add_argument("--max-seeds", type=int, default=5)
    s.set_defaults(func=cmd_count_eligible)

    s = sub.add_parser("embed", help="embed book texts once and cache them")
    s.add_argument("--data", type=Path, default=DATA)
    s.set_defaults(func=cmd_embed)

    s = sub.add_parser("experiment", help="run B0..H2 with and without notes")
    s.add_argument("--data", type=Path, default=DATA)
    s.add_argument("--out", type=Path, default=Path("reports/latest"))
    s.add_argument("--synthetic", action="store_true", help="labeled synthetic smoke run")
    s.add_argument("--label", default="real")
    s.add_argument("--n-boot", type=int, default=1000)
    s.add_argument("--max-eval-users", type=int)
    s.add_argument("--seed", type=int, default=0)
    s.add_argument("--no-tune", action="store_true")
    s.set_defaults(func=cmd_experiment)

    s = sub.add_parser("seed-db", help="load the demo catalog into the database")
    s.add_argument("--catalog", type=Path, default=Path("seed/demo_catalog.json"))
    s.set_defaults(func=cmd_seed_db)

    s = sub.add_parser("load-goodreads", help="load prepared Goodreads works into the app database")
    s.add_argument("--data", type=Path, default=DATA)
    s.add_argument("--no-likes", action="store_true", help="books only, no likes for CF")
    s.set_defaults(func=cmd_load_goodreads)

    args = p.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    sys.exit(main())
