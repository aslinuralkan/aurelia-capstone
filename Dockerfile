FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.5.11 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1

# Set to "--extra ml" to bake the multilingual Sentence-BERT model support into the image.
ARG EXTRAS=""

WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project ${EXTRAS}
COPY src ./src
COPY alembic ./alembic
COPY alembic.ini ./
COPY seed ./seed
RUN uv sync --frozen --no-dev ${EXTRAS}

ENV PATH="/app/.venv/bin:$PATH"
EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && aurelia seed-db && uvicorn --factory aurelia.main:create_app --host 0.0.0.0 --port 8000"]
