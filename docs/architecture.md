# Architecture

Aurelia is a **modular monolith**: one FastAPI service, five modules, one PostgreSQL database
with pgvector. A single deployable is easier for a team of three than microservices, and the
module boundaries keep the code separated (proposal Section 3.2).

```
Reader (web app)                FastAPI modular monolith             PostgreSQL + pgvector
┌──────────────────┐            ┌──────────────────────────┐        ┌─────────────────────────┐
│ Recommendations  │  ───────▶  │ catalog      shelf       │  ────▶ │ books, book_embeddings  │
│ Shelf            │  ◀───────  │ notes (private)          │  ◀──── │ users, shelf_items      │
│ Book + notes     │            │ recommender  B0 … H2     │        │ notes                   │
└──────────────────┘            │ evaluation (metrics)     │        │ note_embeddings (CASCADE)│
                                └──────────────────────────┘        └─────────────────────────┘
                                                                                ▲
Offline pipeline: UCSD Goodreads → cleaning, eligible users → Sentence-BERT → cold-start runs
```

## Modules

| Module | Code | Responsibility |
|---|---|---|
| catalog | `src/aurelia/catalog` | Books (Turkish and English), search, book embeddings |
| shelf | `src/aurelia/shelf` | A reader's books, status and 1–5 rating. ≥4 = liked, ≤2 = disliked |
| notes | `src/aurelia/notes` | Private notes, note embeddings, semantic search over own notes |
| recommender | `src/aurelia/recommender` | B0, B1, B2, H1, H2 (`algorithms.py`) and serving (`service.py`) |
| evaluation | `src/aurelia/evaluation` | Metrics, cold-start protocol, statistics, experiment runner |
| reader | `src/aurelia/reader` | Full texts of public-domain books (`seed/texts`) and the reading position |
| users | `src/aurelia/users` | Sign-up, sign-in, export, account deletion |

`recommender/algorithms.py` is pure NumPy/SciPy and has no database code, so the **same
functions** run in the API and in the offline experiment. What we measure is what we ship.

## Request flow for recommendations

1. `GET /api/recommendations?system=H2&use_notes=true` (signed in).
2. `RecommenderService` reuses a cached `ItemIndex` (book embeddings, genres, popularity,
   item-item CF matrix) or rebuilds it after `AURELIA_INDEX_TTL_SECONDS`.
3. The user profile is built from the shelf (liked/disliked) and the user's note embeddings.
4. A reader with nothing on the shelf and no notes gets the popularity baseline (`cold_start: true`).
5. The response carries, per book, the liked book it is most similar to ("because you liked …").

## Embeddings

`AURELIA_EMBEDDER=sbert` uses `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`
(384 dimensions), so Turkish and English share one space. `AURELIA_EMBEDDER=hashing` is a
download-free stand-in for development and CI. The database column is `vector(384)`; if you
switch to a model with another size, change `AURELIA_EMBEDDING_DIM` and add a migration.

Books are embedded once (`aurelia seed-db` / `aurelia embed`) and reused. A note is embedded
when it is created or edited.

## API

OpenAPI docs are served at `/api/docs`. Main endpoints:

| Method | Path | Notes |
|---|---|---|
| POST | `/api/auth/register`, `/api/auth/login` | returns a bearer token |
| GET | `/api/books?q=&language=` | public catalog |
| GET/PUT/DELETE | `/api/shelf[/{book_id}]` | own shelf only |
| GET/POST | `/api/books/{id}/notes` | own notes only |
| PATCH/DELETE | `/api/notes/{id}` | 404 for other users' notes |
| DELETE | `/api/notes` | delete all own notes |
| POST | `/api/notes/search` | query in the body, never in the URL |
| GET | `/api/recommendations` | `system`, `use_notes`, `k` |
| GET | `/api/me/export` | everything we store about the user |
| DELETE | `/api/me` | deletes the account and everything with it |

## Quality attributes (ISO/IEC 25010:2023)

* **Functional suitability**: unit and API tests, metric code checked on hand-computed examples.
* **Performance efficiency**: cached index, precomputed book embeddings, HNSW index; Locust
  test for p95 ≤ 2 s at 10 clients (`loadtest/`).
* **Security**: see [privacy.md](privacy.md).
* **Maintainability**: module boundaries, typed code, ruff, CI on SQLite and PostgreSQL.
* **Usability** (ISO 9241-11): three screens and a reader, light and dark theme; see [usability-test.md](usability-test.md).
