import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from aurelia.config import Settings
from aurelia.main import create_app
from aurelia.models import Base

SEED = [
    (
        "Dune",
        "Frank Herbert",
        "en",
        ["science-fiction", "desert", "politics"],
        "A noble family takes over a desert planet, spice, ecology and power.",
    ),
    (
        "Foundation",
        "Isaac Asimov",
        "en",
        ["science-fiction", "empire"],
        "A mathematician predicts the fall of a galactic empire.",
    ),
    (
        "Neuromancer",
        "William Gibson",
        "en",
        ["science-fiction", "cyberpunk"],
        "A hacker, cyberspace and an artificial intelligence.",
    ),
    (
        "Pride and Prejudice",
        "Jane Austen",
        "en",
        ["romance", "classic"],
        "Manners, marriage and first impressions in Regency England.",
    ),
    (
        "Jane Eyre",
        "Charlotte Brontë",
        "en",
        ["romance", "gothic", "classic"],
        "An orphan governess falls for the brooding master of a manor.",
    ),
    (
        "Kürk Mantolu Madonna",
        "Sabahattin Ali",
        "tr",
        ["romance", "classic"],
        "Berlin'de yaşanmış bir aşk ve yalnızlık üzerine bir roman.",
    ),
    (
        "Murder on the Orient Express",
        "Agatha Christie",
        "en",
        ["mystery", "crime"],
        "A detective, a snowbound train and twelve suspects to a murder.",
    ),
    (
        "The Hound of the Baskervilles",
        "Arthur Conan Doyle",
        "en",
        ["mystery", "gothic"],
        "A detective investigates a spectral hound on the moors.",
    ),
]


@pytest.fixture()
def settings(tmp_path) -> Settings:
    url = os.environ.get("AURELIA_TEST_DATABASE_URL", f"sqlite+pysqlite:///{tmp_path}/test.db")
    return Settings(
        database_url=url,
        secret_key="test-secret",
        embedder="hashing",
        embedding_dim=384,
        index_ttl_seconds=0,
        serve_web=True,
    )


@pytest.fixture()
def app(settings):
    app = create_app(settings)
    engine = app.state.engine
    if engine.dialect.name == "postgresql":
        with engine.begin() as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    _seed(app)
    yield app
    Base.metadata.drop_all(engine)
    engine.dispose()


def _seed(app) -> None:
    from aurelia.catalog.models import Book, BookEmbedding
    from aurelia.embeddings import book_text

    emb = app.state.embedder
    with app.state.sessionmaker() as s:
        for i, (title, author, lang, genres, desc) in enumerate(SEED):
            b = Book(
                external_id=f"t{i}",
                title=title,
                author=author,
                language=lang,
                genres=genres,
                description=desc,
                popularity=10 * (len(SEED) - i),
            )
            b.embedding = BookEmbedding(
                model_name=emb.name,
                embedding=emb.encode([book_text(title, author, desc, genres)])[0],
            )
            s.add(b)
        s.commit()


@pytest.fixture()
def client(app) -> TestClient:
    return TestClient(app)


def signup(client: TestClient, username: str = "reader1", password: str = "correct horse") -> dict:
    r = client.post("/api/auth/register", json={"username": username, "password": password})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture()
def auth(client) -> dict:
    return signup(client)


def book_id(client: TestClient, title: str) -> int:
    return client.get("/api/books", params={"q": title}).json()[0]["id"]
