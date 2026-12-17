# Aurelia

Privacy-first book recommendations from readers' own notes, with cold-start support.

Capstone project, Bahçeşehir University, Faculty of Engineering and Natural Sciences.
Team: Aslınur Alkan, Baran Salış (Artificial Intelligence Engineering), Celil Korkut (Management Engineering).
Advisors: Murat Göksin Bakır, Selçuk Tuzcuoğlu.

## Research question

For readers with one to five liked books, do notes written next to books improve
recommendations compared with ratings alone, without reducing diversity or weakening privacy?

We compare five systems, each with and without the note signal:

| ID | System | Module |
|----|--------|--------|
| B0 | Popularity baseline | `recommender/algorithms.py` |
| B1 | Content-based (multilingual Sentence-BERT) | 〃 |
| B2 | Item-based collaborative filtering | 〃 |
| H1 | Hybrid: `α·content + β·collab + γ·genre − δ·negative` | 〃 |
| H2 | H1 + MMR re-ranking for diversity | 〃 |

Metrics: NDCG@10, Precision@10, Recall@10, catalog coverage and intra-list diversity, with 95%
bootstrap CIs and paired tests (`evaluation/`). The protocol is in
[docs/experiment-protocol.md](docs/experiment-protocol.md).

## Architecture

A FastAPI modular monolith with five modules (catalog, shelf, notes, recommender, evaluation),
PostgreSQL + pgvector, SQLAlchemy and Alembic, all run with Docker Compose. A small web front
end has three screens: recommendations, shelf, and a book page with notes. Public-domain books can
also be read inside the app, where a note can be attached to a selected sentence.

```
src/aurelia/
  catalog/       books + book embeddings, search
  shelf/         a reader's books and ratings
  notes/         private notes + note embeddings (separate table, cascade delete)
  users/         sign-up, sign-in, export, delete account
  recommender/   B0..H2 (pure NumPy/SciPy, shared by API and experiments) + serving
  evaluation/    metrics, cold-start protocol, statistics, experiment runner, synthetic data
  pipeline/      CLI: prepare UCSD data, count eligible users, embed, run experiments, seed DB
  reader/        texts of public-domain books and the reading position
  web/           the three screens and the reader (plain HTML/JS, nothing from other servers)
alembic/         database migrations
docs/            architecture, privacy (KVKK/GDPR), protocol, work plan, risks, usability test
loadtest/        Locust load test for O4 (p95 ≤ 2 s at 10 clients)
```

See [docs/architecture.md](docs/architecture.md).

## Quick start

With Docker:

```bash
docker compose up --build
```

Open http://localhost:8000, create an account, add a few books to your shelf, rate them and
write a note. API docs are at http://localhost:8000/api/docs.

The image uses the multilingual Sentence-BERT model (CPU build of torch). The model is cached
in `~/.cache/huggingface` on the host, so it is downloaded only once. On first start the demo
catalog, and any book or note embedded with another model, is (re-)embedded automatically.
For a small, fast image without a model:

```bash
AURELIA_EXTRAS="" AURELIA_EMBEDDER=hashing docker compose up --build
```

To use the prepared Goodreads works instead of only the 40-book demo catalog (after the
offline steps below have written `data/processed/`):

```bash
docker compose exec api aurelia load-goodreads
```

This loads 25,409 poetry works with their precomputed embeddings, and the dataset's likes
(under integer pseudonyms) so collaborative filtering works in the app. The data stays local:
the dataset license forbids redistribution.

Without Docker (needs a local PostgreSQL with pgvector):

```bash
uv sync
cp .env.example .env
uv run alembic upgrade head
uv run aurelia seed-db
uv run uvicorn --factory aurelia.main:create_app --reload
```

## Reading in the app

Eleven books have their full text in `seed/texts/`: ten from Project Gutenberg and a selection of
Ömer Seyfettin's stories from Turkish Wikisource. `scripts/fetch_texts.py` downloads and cleans
them. Only add books whose copyright has expired; the script explains the rule. Books without a
file work as before, they just have no "Start reading" button.

The reader turns pages with the arrow keys, the mouse wheel, a swipe or the buttons, remembers the
place on the shelf, and follows the light or dark theme. Select a sentence to write a note on it.
Only the note is embedded for recommendations, not the quoted sentence.

## Tests

```bash
uv run pytest
uv run ruff check .
```

Tests run on SQLite by default. To run them against PostgreSQL + pgvector, set
`AURELIA_TEST_DATABASE_URL` (CI does this).

The whole app can also be checked in a real browser, with the stack running. The script makes its
own account, goes through every screen, the reader, a phone layout, accessibility rules and error
cases, and deletes the account at the end:

```bash
uv run scripts/e2e.py                      # installed Chrome
uv run scripts/e2e.py --browser webkit     # Safari's engine
uv run scripts/e2e.py --all-pages          # also turn every page of every book
```

## Offline experiment

The UCSD Goodreads data is for academic use only. Download it yourself into `data/raw/`; it is
git-ignored and must never be committed or redistributed.

```bash
uv sync --extra ml --extra pipeline
uv run aurelia prepare \
  --interactions data/raw/goodreads_interactions_poetry.json.gz \
  --reviews data/raw/goodreads_reviews_poetry.json.gz \
  --books data/raw/goodreads_books_poetry.json.gz \
  --genres data/raw/goodreads_book_genres_initial.json.gz \
  --authors data/raw/goodreads_book_authors.json.gz
uv run aurelia count-eligible            # WP3 task 3.2, input to milestone M1
AURELIA_EMBEDDER=sbert uv run aurelia embed
AURELIA_EMBEDDER=sbert uv run aurelia experiment --out reports/poetry
```

A labeled synthetic smoke run checks the whole pipeline without any download:

```bash
uv run aurelia experiment --synthetic --out reports/synthetic
```

Results on synthetic data say nothing about real readers; the report labels them SYNTHETIC.

## Privacy

Notes are private by default, there are no sharing endpoints, note text is never logged, and
deleting a note (or the account) deletes its embedding by cascade. Readers can export everything
as JSON. Details and the KVKK 6698 / GDPR checklist: [docs/privacy.md](docs/privacy.md).

## Project management

Work packages, milestones and owners: [docs/work-plan.md](docs/work-plan.md).
Risks: [docs/risks.md](docs/risks.md). Usability test plan (O5): [docs/usability-test.md](docs/usability-test.md).
