import gzip
import json
import logging
from pathlib import Path

import pytest
from sqlalchemy import func, select

from aurelia.config import Settings
from aurelia.main import WEB_DIR
from aurelia.notes.models import Note, NoteEmbedding
from aurelia.security import create_token, hash_password, read_token, verify_password
from tests.conftest import book_id, signup


def test_password_hash_and_token_roundtrip():
    h = hash_password("s3cret-pass")
    assert (
        "s3cret" not in h and verify_password("s3cret-pass", h) and not verify_password("nope", h)
    )
    tok = create_token(7, "k", 60)
    assert read_token(tok, "k") == 7
    assert read_token(tok, "other-key") is None
    assert read_token(create_token(7, "k", -1), "k") is None


def test_health_and_web(client):
    assert client.get("/api/health").json()["status"] == "ok"
    assert "Aurelia" in client.get("/").text


def test_auth_flow(client):
    signup(client, "alice")
    assert (
        client.post(
            "/api/auth/register", json={"username": "alice", "password": "another-pass"}
        ).status_code
        == 409
    )
    assert (
        client.post(
            "/api/auth/login", json={"username": "alice", "password": "wrong-pass"}
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/auth/login", json={"username": "alice", "password": "correct horse"}
        ).status_code
        == 200
    )
    assert client.get("/api/shelf").status_code == 401


def test_catalog_search(client):
    assert client.get("/api/books", params={"q": "dune"}).json()[0]["title"] == "Dune"
    tr = client.get("/api/books", params={"language": "tr"}).json()
    assert [b["title"] for b in tr] == ["Kürk Mantolu Madonna"]


def test_search_puts_title_matches_first(client):
    titles = [b["title"] for b in client.get("/api/books", params={"q": "jane"}).json()]
    assert titles == ["Jane Eyre", "Pride and Prejudice"]  # the second one matches its author


@pytest.mark.parametrize(
    "query",
    ["kürk mantolu", "KÜRK MANTOLU", "kurk mantolu", "Madonna sabahattin", "SABAHATTİN ali"],
)
def test_search_forgives_case_accents_and_word_order(client, query):
    found = client.get("/api/books", params={"q": query}).json()
    assert [b["title"] for b in found] == ["Kürk Mantolu Madonna"]


def test_search_treats_wildcards_as_text(client):
    assert client.get("/api/books", params={"q": "%"}).json() == []
    assert client.get("/api/books", params={"q": "_"}).json() == []


def test_shelf(client, auth):
    dune = book_id(client, "Dune")
    r = client.put(f"/api/shelf/{dune}", json={"status": "read", "rating": 5}, headers=auth)
    assert r.status_code == 200 and r.json()["rating"] == 5
    assert client.put(f"/api/shelf/{dune}", json={"rating": 9}, headers=auth).status_code == 422
    assert len(client.get("/api/shelf", headers=auth).json()) == 1
    assert client.delete(f"/api/shelf/{dune}", headers=auth).status_code == 204


def test_notes_crud_and_search(client, auth):
    dune = book_id(client, "Dune")
    jane = book_id(client, "Jane Eyre")
    n1 = client.post(
        f"/api/books/{dune}/notes", json={"text": "desert ecology and spice politics"}, headers=auth
    ).json()
    client.post(
        f"/api/books/{jane}/notes",
        json={"text": "the governess and the gothic manor"},
        headers=auth,
    )
    assert len(client.get(f"/api/books/{dune}/notes", headers=auth).json()) == 1

    r = client.patch(
        f"/api/notes/{n1['id']}", json={"text": "spice and desert planets"}, headers=auth
    )
    assert r.json()["text"] == "spice and desert planets"

    hits = client.post("/api/notes/search", json={"query": "desert spice"}, headers=auth).json()
    assert hits[0]["id"] == n1["id"]


def test_notes_are_private(client, auth):
    dune = book_id(client, "Dune")
    note = client.post(
        f"/api/books/{dune}/notes", json={"text": "my private thought"}, headers=auth
    ).json()
    mallory = signup(client, "mallory")
    # Someone else's note behaves as if it does not exist.
    assert client.get(f"/api/books/{dune}/notes", headers=mallory).json() == []
    assert (
        client.patch(f"/api/notes/{note['id']}", json={"text": "x"}, headers=mallory).status_code
        == 404
    )
    assert client.delete(f"/api/notes/{note['id']}", headers=mallory).status_code == 404
    assert client.post("/api/notes/search", json={"query": "private"}, headers=mallory).json() == []
    assert client.get("/api/notes", headers=mallory).json() == []


def _count(app, model):
    with app.state.sessionmaker() as s:
        return s.scalar(select(func.count()).select_from(model))


def test_deleting_a_note_deletes_its_embedding(app, client, auth):
    """O6: deleting a note removes its text and its embedding."""
    dune = book_id(client, "Dune")
    note = client.post(
        f"/api/books/{dune}/notes", json={"text": "to be forgotten"}, headers=auth
    ).json()
    assert _count(app, NoteEmbedding) == 1
    assert client.delete(f"/api/notes/{note['id']}", headers=auth).status_code == 204
    assert _count(app, Note) == 0 and _count(app, NoteEmbedding) == 0


def test_delete_all_notes_and_account(app, client, auth):
    for title in ("Dune", "Foundation"):
        client.post(
            f"/api/books/{book_id(client, title)}/notes",
            json={"text": f"about {title}"},
            headers=auth,
        )
    other = signup(client, "bob")
    client.post(
        f"/api/books/{book_id(client, 'Dune')}/notes", json={"text": "bob's note"}, headers=other
    )

    assert client.delete("/api/notes", headers=auth).status_code == 204
    assert _count(app, Note) == 1 and _count(app, NoteEmbedding) == 1  # bob's stay

    client.put(f"/api/shelf/{book_id(client, 'Dune')}", json={"rating": 4}, headers=other)
    assert client.delete("/api/me", headers=other).status_code == 204
    assert _count(app, Note) == 0 and _count(app, NoteEmbedding) == 0
    assert client.get("/api/shelf", headers=other).status_code == 401


def test_export(client, auth):
    dune = book_id(client, "Dune")
    client.put(f"/api/shelf/{dune}", json={"rating": 5}, headers=auth)
    client.post(f"/api/books/{dune}/notes", json={"text": "exported note"}, headers=auth)
    data = client.get("/api/me/export", headers=auth).json()
    assert data["user"]["username"] == "reader1"
    assert data["shelf"][0]["title"] == "Dune"
    assert data["notes"][0]["text"] == "exported note" and data["notes"][0]["has_embedding"]
    assert "password_hash" not in str(data)


def test_note_text_never_reaches_logs(client, auth, caplog):
    secret = "zebra-quartz-unique-phrase"
    dune = book_id(client, "Dune")
    with caplog.at_level(logging.DEBUG):
        n = client.post(f"/api/books/{dune}/notes", json={"text": secret}, headers=auth).json()
        client.post("/api/notes/search", json={"query": secret}, headers=auth)
        client.patch(f"/api/notes/{n['id']}", json={"text": secret + "!"}, headers=auth)
        client.get(f"/api/books/{dune}/notes", headers=auth)
    assert secret not in caplog.text


def test_cold_start_falls_back_to_popularity(client, auth):
    r = client.get("/api/recommendations", headers=auth).json()
    assert r["cold_start"] is True
    assert r["items"][0]["book"]["title"] == "Dune"  # most popular in the seed catalog


def test_recommendations_follow_likes_and_notes(client, auth):
    client.put(
        f"/api/shelf/{book_id(client, 'Pride and Prejudice')}", json={"rating": 5}, headers=auth
    )
    r = client.get(
        "/api/recommendations", params={"system": "H1", "use_notes": False, "k": 3}, headers=auth
    ).json()
    titles = [i["book"]["title"] for i in r["items"]]
    assert r["cold_start"] is False
    assert "Pride and Prejudice" not in titles
    assert {"Jane Eyre", "Kürk Mantolu Madonna"} & set(titles)
    assert r["items"][0]["because"] == "Pride and Prejudice"

    for system in ("B0", "B1", "B2", "H1", "H2"):
        res = client.get("/api/recommendations", params={"system": system}, headers=auth)
        assert res.status_code == 200 and len(res.json()["items"]) > 0
    assert (
        client.get("/api/recommendations", params={"system": "Z"}, headers=auth).status_code == 422
    )


def test_web_files_are_revalidated(client):
    assert client.get("/").headers["cache-control"] == "no-cache"
    assert client.get("/static/app.js").headers["cache-control"] == "no-cache"


@pytest.fixture()
def readable(app, tmp_path, monkeypatch):
    """Gives the first seeded book a tiny text of two chapters."""
    from aurelia.reader import library

    folder = tmp_path / "texts"
    folder.mkdir()
    text = {
        "source": "Test library",
        "source_url": "https://example.org",
        "license": "public domain",
        "chapters": [
            {"title": "One", "paragraphs": ["a" * 60, "b" * 40]},
            {"title": "Two", "paragraphs": ["c" * 100]},
        ],
    }
    (folder / "t0.json.gz").write_bytes(gzip.compress(json.dumps(text).encode()))
    monkeypatch.setattr(library, "get_settings", lambda: Settings(texts_dir=str(folder)))
    library.has_text.cache_clear()
    library.load_text.cache_clear()
    yield
    library.has_text.cache_clear()
    library.load_text.cache_clear()


def test_reader_serves_text_only_where_it_exists(client, auth, readable):
    dune, other = book_id(client, "Dune"), book_id(client, "Foundation")
    assert client.get(f"/api/books/{dune}").json()["readable"] is True
    assert client.get(f"/api/books/{other}").json()["readable"] is False

    listed = client.get("/api/books", params={"readable": True}).json()
    assert [b["title"] for b in listed] == ["Dune"]

    contents = client.get(f"/api/books/{dune}/contents", headers=auth).json()
    assert [c["title"] for c in contents["chapters"]] == ["One", "Two"]
    chapter = client.get(f"/api/books/{dune}/chapters/1", headers=auth).json()
    assert chapter["paragraphs"] == ["c" * 100]
    assert client.get(f"/api/books/{dune}/chapters/9", headers=auth).status_code == 404
    assert client.get(f"/api/books/{other}/contents", headers=auth).status_code == 404
    assert client.get(f"/api/books/{dune}/contents").status_code == 401


def test_reading_position_is_saved_on_the_shelf(client, auth, readable):
    dune = book_id(client, "Dune")
    url = f"/api/books/{dune}/position"
    r = client.put(url, json={"chapter": 0, "paragraph": 1}, headers=auth)
    assert r.status_code == 200
    assert (r.json()["status"], r.json()["progress"]) == ("reading", 0.3)
    # Rating the book later keeps the position, and the position keeps the rating
    client.put(f"/api/shelf/{dune}", json={"status": "read", "rating": 5}, headers=auth)
    client.put(url, json={"chapter": 1, "paragraph": 0, "finished": True}, headers=auth)
    item = client.get("/api/shelf", headers=auth).json()[0]
    assert (item["status"], item["rating"], item["progress"]) == ("read", 5, 1.0)
    assert item["chapter"] == 1
    assert client.put(url, json={"chapter": 7, "paragraph": 0}, headers=auth).status_code == 422
    other = signup(client, "reader2")
    assert client.get("/api/shelf", headers=other).json() == []


def test_note_keeps_its_quote_and_place(client, auth):
    dune = book_id(client, "Dune")
    body = {"text": "Korku üzerine güzel bir cümle", "quote": "Fear", "chapter": 2, "paragraph": 5}
    note = client.post(f"/api/books/{dune}/notes", json=body, headers=auth).json()
    assert (note["quote"], note["chapter"], note["paragraph"]) == ("Fear", 2, 5)
    edited = client.patch(f"/api/notes/{note['id']}", json={"text": "Yeni"}, headers=auth).json()
    assert (edited["text"], edited["quote"]) == ("Yeni", "Fear")
    exported = client.get("/api/me/export", headers=auth).json()["notes"][0]
    assert exported["quote"] == "Fear"


def test_web_page_asks_nothing_from_other_servers():
    """docs/privacy.md promises no third-party scripts, fonts or trackers."""
    for path in (*WEB_DIR.glob("*.js"), *WEB_DIR.glob("*.css"), WEB_DIR / "index.html"):
        text = path.read_text(encoding="utf-8").replace("http://www.w3.org/2000/svg", "")
        assert "http://" not in text and "https://" not in text, path.name


def test_every_shipped_text_is_a_readable_catalog_book():
    catalog = {b["external_id"] for b in json.loads(Path("seed/demo_catalog.json").read_text())}
    files = list(Path("seed/texts").glob("*.json.gz"))
    assert files
    for path in files:
        assert path.name.removesuffix(".json.gz") in catalog
        text = json.loads(gzip.decompress(path.read_bytes()))
        assert text["license"] == "public domain" and text["source_url"].startswith("https://")
        assert all(c["title"] and c["paragraphs"] for c in text["chapters"])
