"""Text embedders for books and notes.

* ``SentenceBertEmbedder`` is the one the proposal describes: a multilingual Sentence-BERT model
  (Reimers & Gurevych 2019, 2020) so Turkish and English share one space.
* ``HashingEmbedder`` needs no download. It is a deterministic bag of words and character
  trigrams, good enough for development, CI and the synthetic smoke experiment. Do not report
  research results with it.
"""

import hashlib
import re
from functools import lru_cache
from typing import Protocol

import numpy as np

from aurelia.config import Settings

_TOKEN = re.compile(r"\w+", re.UNICODE)


class Embedder(Protocol):
    name: str
    dim: int

    def encode(self, texts: list[str]) -> np.ndarray:
        """Return an (n, dim) float32 array of L2-normalised vectors."""
        ...


def l2_normalize(x: np.ndarray) -> np.ndarray:
    x = np.asarray(x, dtype=np.float32)
    norms = np.linalg.norm(x, axis=-1, keepdims=True)
    norms[norms == 0] = 1.0
    return x / norms


class HashingEmbedder:
    def __init__(self, dim: int = 384):
        self.dim = dim
        self.name = f"hashing-{dim}"

    def _features(self, text: str) -> list[str]:
        tokens = [t.casefold() for t in _TOKEN.findall(text)]
        feats = list(tokens)
        for tok in tokens:
            padded = f"<{tok}>"
            feats.extend(padded[i : i + 3] for i in range(len(padded) - 2))
        return feats

    def encode(self, texts: list[str]) -> np.ndarray:
        out = np.zeros((len(texts), self.dim), dtype=np.float32)
        for row, text in enumerate(texts):
            for feat in self._features(text or ""):
                h = int.from_bytes(hashlib.blake2b(feat.encode(), digest_size=8).digest(), "little")
                out[row, h % self.dim] += 1.0 if (h >> 63) & 1 else -1.0
        return l2_normalize(out)


class SentenceBertEmbedder:
    def __init__(self, model_name: str):
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:  # pragma: no cover - depends on optional extra
            raise RuntimeError(
                "sentence-transformers is not installed. Run `uv sync --extra ml` "
                "or set AURELIA_EMBEDDER=hashing."
            ) from exc
        self._model = SentenceTransformer(model_name)
        # Renamed to get_embedding_dimension in sentence-transformers 6.
        get_dim = getattr(self._model, "get_embedding_dimension", None)
        if get_dim is None:
            get_dim = self._model.get_sentence_embedding_dimension
        self.dim = int(get_dim())
        self.name = model_name

    def encode(self, texts: list[str]) -> np.ndarray:
        vecs = self._model.encode(
            texts, batch_size=64, normalize_embeddings=True, show_progress_bar=len(texts) > 256
        )
        return np.asarray(vecs, dtype=np.float32)


def build_embedder(kind: str, dim: int, model_name: str) -> Embedder:
    if kind == "hashing":
        return HashingEmbedder(dim)
    if kind == "sbert":
        emb = SentenceBertEmbedder(model_name)
        if emb.dim != dim:
            raise ValueError(
                f"{model_name} has dim {emb.dim} but AURELIA_EMBEDDING_DIM is {dim}; "
                "they must match the database schema."
            )
        return emb
    raise ValueError(f"unknown embedder {kind!r}; use 'hashing' or 'sbert'")


@lru_cache(maxsize=4)
def _cached(kind: str, dim: int, model_name: str) -> Embedder:
    return build_embedder(kind, dim, model_name)


def get_embedder(settings: Settings) -> Embedder:
    return _cached(settings.embedder, settings.embedding_dim, settings.sbert_model)


def book_text(title: str, author: str, description: str, genres: list[str]) -> str:
    """The text we embed for a book."""
    parts = [title, author, ", ".join(genres), description]
    return ". ".join(p for p in parts if p)
