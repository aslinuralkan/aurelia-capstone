"""Labeled synthetic data, the last rung of the data fallback ladder (proposal Section 3.4).

It exists so the whole pipeline can be exercised in tests and smoke runs. Results on it say
nothing about real readers and must always be labeled SYNTHETIC.
"""

import numpy as np
import pandas as pd

_GENRES = {
    "mystery": ["detective", "murder", "clue", "suspect", "alibi", "dedektif", "cinayet"],
    "romance": ["love", "heart", "wedding", "longing", "aşk", "kalp", "özlem"],
    "scifi": ["spaceship", "planet", "robot", "future", "uzay", "gezegen", "gelecek"],
    "fantasy": ["dragon", "wizard", "quest", "kingdom", "ejderha", "büyücü", "krallık"],
    "history": ["empire", "war", "dynasty", "revolution", "imparatorluk", "savaş", "devrim"],
    "philosophy": ["meaning", "ethics", "existence", "mind", "anlam", "etik", "varoluş"],
}
_NOTE_TEMPLATES = [
    "loved the {w1} and the {w2}",
    "too slow in the middle but the {w1} stayed with me",
    "{w1} ve {w2} çok iyi anlatılmış",
    "the {w1} felt real, want more about {w2}",
]


def generate(
    n_users: int = 300, n_books: int = 400, likes_per_user: tuple[int, int] = (6, 25), seed: int = 0
) -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    names = list(_GENRES)
    book_rows = []
    for b in range(n_books):
        g = names[b % len(names)]
        extra = names[rng.integers(len(names))]
        words = (
            rng.choice(_GENRES[g], size=4).tolist() + rng.choice(_GENRES[extra], size=1).tolist()
        )
        book_rows.append(
            {
                "book_id": f"b{b}",
                "title": f"Synthetic {g} #{b}",
                "author": f"Author {b % 37}",
                "description": " ".join(words),
                "language": "tr" if b % 3 == 0 else "en",
                "genres": sorted({g, extra}),
                "popularity": 0,
            }
        )
    books = pd.DataFrame(book_rows)
    by_genre = {
        g: books.index[books["genres"].map(lambda gs, g=g: g in gs)].to_numpy() for g in names
    }

    inter_rows = []
    for u in range(n_users):
        fav = rng.choice(names, size=2, replace=False)
        n_like = int(rng.integers(*likes_per_user))
        pool = np.concatenate([by_genre[fav[0]], by_genre[fav[1]]])
        liked = rng.choice(pool, size=min(n_like, len(pool)), replace=False)
        noise = rng.choice(n_books, size=max(1, n_like // 3), replace=False)
        for t, b in enumerate(liked):
            words = rng.choice(_GENRES[fav[t % 2]], size=2)
            tmpl = _NOTE_TEMPLATES[int(rng.integers(len(_NOTE_TEMPLATES)))]
            inter_rows.append(
                {
                    "user_id": f"u{u}",
                    "book_id": f"b{b}",
                    "rating": int(rng.integers(4, 6)),
                    "review_text": tmpl.format(w1=words[0], w2=words[1]),
                    "timestamp": t,
                }
            )
        for t, b in enumerate(noise):
            inter_rows.append(
                {
                    "user_id": f"u{u}",
                    "book_id": f"b{b}",
                    "rating": int(rng.integers(1, 4)),
                    "review_text": "",
                    "timestamp": 1000 + t,
                }
            )
    interactions = pd.DataFrame(inter_rows).drop_duplicates(["user_id", "book_id"])
    return books, interactions
