import numpy as np
import pandas as pd
from sqlalchemy import func, select

from aurelia.catalog.models import Book, BookEmbedding, CatalogLike
from aurelia.embeddings import HashingEmbedder
from aurelia.notes.models import Note, NoteEmbedding
from aurelia.pipeline.dbload import load_catalog, reembed_stale
from tests.conftest import SEED, book_id


def _dataset():
    books = pd.DataFrame(
        {
            "book_id": ["w1", "w2", "w3"],
            "title": ["Leaves of Grass", "Ariel", "Odes"],
            "author": ["Walt Whitman", "Sylvia Plath", "Pablo Neruda"],
            "description": ["poems", "", "odes to common things"],
            "language": ["en", "", "es"],
            "genres": [["poetry"], ["poetry"], ["poetry", "classics"]],
            "popularity": [100, 50, 10],
        }
    )
    vecs = HashingEmbedder(384).encode(books["title"].tolist())
    inter = pd.DataFrame(
        {
            "user_id": ["a", "a", "b", "b", "c"],
            "book_id": ["w1", "w2", "w1", "w3", "w2"],
            "rating": [5, 4, 5, 2, 4],
        }
    )
    return books, vecs, inter


def test_load_catalog_is_idempotent_and_pseudonymises_users(app):
    books, vecs, inter = _dataset()
    with app.state.sessionmaker() as s:
        assert load_catalog(s, books, vecs, "hashing-384", inter) == (3, 4)  # rating 2 skipped
        assert load_catalog(s, books, vecs, "hashing-384", inter) == (0, 0)
        users = set(s.scalars(select(CatalogLike.source_user)).all())
        assert users == {1, 2, 3}  # small integers, not the dataset's ids
        ariel = s.scalar(select(Book).where(Book.external_id == "gr:w2"))
        assert ariel.embedding.model_name == "hashing-384"
        assert s.scalar(select(func.count()).select_from(Book)) == 3 + len(SEED)


def test_catalog_likes_feed_collaborative_filtering(app, client, auth):
    books, vecs, inter = _dataset()
    with app.state.sessionmaker() as s:
        load_catalog(s, books, vecs, "hashing-384", inter)
    leaves = book_id(client, "Leaves of Grass")
    client.put(f"/api/shelf/{leaves}", json={"status": "read", "rating": 5}, headers=auth)
    r = client.get("/api/recommendations", params={"system": "B2", "k": 3}, headers=auth)
    titles = [x["book"]["title"] for x in r.json()["items"]]
    assert titles[0] in {"Ariel", "Odes"}  # both were liked together with Leaves of Grass


def test_reembed_stale_books_and_notes(app, client, auth):
    bid = book_id(client, "Dune")
    client.post(f"/api/books/{bid}/notes", json={"text": "loved the desert politics"}, headers=auth)

    class Other(HashingEmbedder):
        def __init__(self):
            super().__init__(384)
            self.name = "other-model"

    with app.state.sessionmaker() as s:
        n_books = s.scalar(select(func.count()).select_from(Book))
        assert reembed_stale(s, Other()) == (n_books, 1)
        assert reembed_stale(s, Other()) == (0, 0)
        assert set(s.scalars(select(BookEmbedding.model_name)).all()) == {"other-model"}
        assert set(s.scalars(select(NoteEmbedding.model_name)).all()) == {"other-model"}
        assert s.scalar(select(func.count()).select_from(Note)) == 1
        assert np.isclose(np.linalg.norm(s.scalars(select(NoteEmbedding.embedding)).first()), 1)
