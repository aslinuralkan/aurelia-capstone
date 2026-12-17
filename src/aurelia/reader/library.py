"""Full texts of public-domain books (seed/texts/<external_id>.json.gz).

Only books whose copyright has expired have a file here; see scripts/fetch_texts.py. A book
without a file is simply not readable in the app.
"""

import gzip
import json
from functools import lru_cache
from pathlib import Path

from aurelia.config import get_settings


def _folder() -> Path:
    return Path(get_settings().texts_dir)


def _path(external_id: str | None) -> Path | None:
    # Catalog ids come from our own seed, but never let one point outside the folder.
    if not external_id or not external_id.replace("-", "").isalnum():
        return None
    return _folder() / f"{external_id}.json.gz"


@lru_cache(maxsize=4096)
def has_text(external_id: str | None) -> bool:
    path = _path(external_id)
    return path is not None and path.is_file()


def readable_ids() -> list[str]:
    return sorted(p.name.removesuffix(".json.gz") for p in _folder().glob("*.json.gz"))


@lru_cache(maxsize=8)
def load_text(external_id: str) -> dict | None:
    path = _path(external_id)
    if path is None or not path.is_file():
        return None
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return json.load(f)


def progress_at(text: dict, chapter: int, paragraph: int) -> float:
    """Share of the book that lies before this paragraph, between 0 and 1."""
    lengths = [[len(p) for p in c["paragraphs"]] for c in text["chapters"]]
    total = sum(map(sum, lengths)) or 1
    before = sum(map(sum, lengths[:chapter])) + sum(lengths[chapter][:paragraph])
    return before / total
