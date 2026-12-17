from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="AURELIA_", env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://aurelia:aurelia@localhost:5432/aurelia"
    secret_key: str = "change-me"
    token_ttl_seconds: int = 60 * 60 * 24 * 7

    # "hashing" (no download, for dev/tests) or "sbert" (multilingual Sentence-BERT).
    embedder: str = "hashing"
    sbert_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    embedding_dim: int = 384

    # How long the in-memory recommender index is reused before it is rebuilt from the DB.
    index_ttl_seconds: float = 60.0
    serve_web: bool = True
    # Full texts of public-domain books for the in-app reader (scripts/fetch_texts.py).
    texts_dir: str = "seed/texts"


@lru_cache
def get_settings() -> Settings:
    return Settings()
