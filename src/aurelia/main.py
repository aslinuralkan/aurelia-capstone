import logging
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from aurelia import __version__
from aurelia.catalog.router import router as catalog_router
from aurelia.config import Settings, get_settings
from aurelia.db import make_engine, make_sessionmaker
from aurelia.embeddings import get_embedder
from aurelia.logging_setup import configure_logging
from aurelia.notes.router import router as notes_router
from aurelia.reader.router import router as reader_router
from aurelia.recommender.router import router as recommender_router
from aurelia.recommender.service import RecommenderService
from aurelia.shelf.router import router as shelf_router
from aurelia.users.router import router as users_router

WEB_DIR = Path(__file__).parent / "web"


class RevalidatedStaticFiles(StaticFiles):
    """Static files the browser must revalidate (cheap with the ETag), so a new app.js is
    picked up right after an update instead of a stale cached copy."""

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Build the recommender index in the background, so the first reader does not wait
        # for it (a loaded dataset takes a few seconds; objective O4).
        threading.Thread(target=_warm_up, args=(app,), daemon=True).start()
        yield

    app = FastAPI(
        title="Aurelia",
        version=__version__,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )

    engine = make_engine(settings.database_url)
    app.state.settings = settings
    app.state.engine = engine
    app.state.sessionmaker = make_sessionmaker(engine)
    app.state.embedder = get_embedder(settings)
    app.state.recommender = RecommenderService(ttl_seconds=settings.index_ttl_seconds)

    for r in (
        users_router,
        catalog_router,
        shelf_router,
        notes_router,
        reader_router,
        recommender_router,
    ):
        app.include_router(r, prefix="/api")

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok", "version": __version__, "embedder": app.state.embedder.name}

    if settings.serve_web and WEB_DIR.exists():
        app.mount("/static", RevalidatedStaticFiles(directory=WEB_DIR), name="static")

        @app.get("/", include_in_schema=False)
        def index() -> FileResponse:
            return FileResponse(WEB_DIR / "index.html", headers={"Cache-Control": "no-cache"})

    return app


def _warm_up(app: FastAPI) -> None:
    try:
        with app.state.sessionmaker() as db:
            app.state.recommender.index(db)
    except Exception:  # an empty or not yet migrated database is fine here
        logging.getLogger(__name__).warning("could not pre-build the recommender index")
