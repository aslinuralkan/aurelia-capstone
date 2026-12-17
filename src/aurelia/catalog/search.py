"""Catalog search that forgives case, accents and Turkish letters.

Databases lower-case "I" and "İ" by their own locale rules, so "ÇALIKUŞU" would not find
"Çalıkuşu". Instead every book stores a folded copy of its title and author (``title_key``,
``author_key``), and the query is folded the same way.
"""

import re
import unicodedata

from sqlalchemy import and_, case, or_


def fold(text: str) -> str:
    """Lower-case ASCII-like text: "Çalıkuşu" and "CALIKUSU" both become "calikusu"."""
    text = text.replace("İ", "i").replace("ı", "i").replace("ø", "o").replace("Ø", "o")
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", text).strip()


def matches(title_key, author_key, query: str):
    """Every word has to appear in the title or the author, in any order."""
    return and_(
        *(
            or_(title_key.contains(w, autoescape=True), author_key.contains(w, autoescape=True))
            for w in fold(query).split()
        )
    )


def rank(title_key, query: str):
    """The exact title first, then titles that start with the words or contain them."""
    q = fold(query)
    return case(
        (title_key == q, 0),
        (title_key.startswith(q, autoescape=True), 1),
        (title_key.contains(q, autoescape=True), 2),
        else_=3,
    )
