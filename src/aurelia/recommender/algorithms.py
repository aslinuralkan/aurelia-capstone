"""The five systems of the study, shared by the API and the offline experiment.

B0  popularity baseline
B1  content-based (book text embeddings)
B2  item-based collaborative filtering (Sarwar et al., 2001)
H1  hybrid: s(u,i) = a*content + b*collab + g*genre - d*negative [+ n*note]   (Burke, 2002)
H2  H1 followed by MMR re-ranking (Carbonell & Goldstein, 1998)

Every system runs with and without the note signal so the effect of notes can be isolated:
* B1, H1, H2: the content profile is unit(sum liked) + eta * unit(sum notes)  (proposal 3.1)
* H1, H2 also get a separate term nu * cos(item, mean note), min-max scaled like the other
  terms. Through the content profile alone the note signal is diluted by alpha and by the
  liked-book vector; the separate term lets tuning give notes their own weight (nu = 0 turns
  it off, so validation can also decide that notes do not help).
* B0, B2: they have no content profile, so "with notes" adds eta * cos(item, mean note).
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

import numpy as np
from scipy import sparse

SYSTEMS: tuple[str, ...] = ("B0", "B1", "B2", "H1", "H2")


@dataclass(frozen=True)
class Weights:
    alpha: float = 1.0  # content
    beta: float = 0.5  # collaborative
    gamma: float = 0.2  # genre
    delta: float = 0.3  # negative (similarity to disliked books)
    eta: float = 0.5  # note signal inside the content profile (and for B0, B2)
    nu: float = 0.5  # separate note term in H1/H2
    lam: float = 0.7  # MMR relevance/diversity trade-off
    mmr_pool: int = 100


@dataclass
class UserProfile:
    liked: list[int] = field(default_factory=list)  # item positions in the index
    disliked: list[int] = field(default_factory=list)
    note_embeddings: np.ndarray | None = None  # (m, d), L2-normalised


def _unit(v: np.ndarray) -> np.ndarray:
    n = float(np.linalg.norm(v))
    return v / n if n > 0 else v


def _minmax(x: np.ndarray) -> np.ndarray:
    lo, hi = float(np.min(x)), float(np.max(x))
    if hi - lo < 1e-12:
        return np.zeros_like(x, dtype=np.float32)
    return ((x - lo) / (hi - lo)).astype(np.float32)


def item_item_cosine(
    user_pos: Sequence[int], item_pos: Sequence[int], n_items: int
) -> sparse.csr_matrix:
    """Cosine similarity between items over binary 'liked' vectors (zero diagonal)."""
    if len(item_pos) == 0:
        return sparse.csr_matrix((n_items, n_items), dtype=np.float32)
    n_users = int(max(user_pos)) + 1
    x = sparse.csr_matrix(
        (np.ones(len(item_pos), dtype=np.float32), (user_pos, item_pos)), shape=(n_users, n_items)
    )
    x.data[:] = 1.0  # duplicates were summed; make it binary again
    norms = np.sqrt(np.asarray(x.sum(axis=0)).ravel())
    norms[norms == 0] = 1.0
    xn = x @ sparse.diags(1.0 / norms)
    sim = (xn.T @ xn).tocsr().astype(np.float32)
    sim.setdiag(0)
    sim.eliminate_zeros()
    return sim


@dataclass
class ItemIndex:
    item_ids: list  # external ids (DB primary keys or dataset book ids)
    embeddings: np.ndarray  # (n, d), L2-normalised
    genres: list[frozenset[str]]
    popularity: np.ndarray  # (n,)
    item_sim: sparse.csr_matrix | None = None
    # Catalog mean subtracted from item embeddings (None = not centred). Note embeddings are
    # shifted by the same vector so items and notes stay in one space.
    center: np.ndarray | None = None

    def __post_init__(self) -> None:
        self.pos = {item_id: i for i, item_id in enumerate(self.item_ids)}
        # Binary item x genre matrix, so genre scores are one sparse product per user.
        vocab: dict[str, int] = {}
        rows, cols = [], []
        for i, gs in enumerate(self.genres):
            for g in gs:
                rows.append(i)
                cols.append(vocab.setdefault(g, len(vocab)))
        self.genre_matrix = sparse.csr_matrix(
            (np.ones(len(rows), dtype=np.float32), (rows, cols)),
            shape=(len(self.genres), max(len(vocab), 1)),
        )

    def __len__(self) -> int:
        return len(self.item_ids)

    @classmethod
    def build(
        cls,
        item_ids: Sequence,
        embeddings: np.ndarray,
        genres: Sequence[Iterable[str]],
        likes: Iterable[tuple[object, object]] = (),
        prior_popularity: Sequence[float] | None = None,
        center: bool = True,
    ) -> "ItemIndex":
        """``likes`` are (user_id, item_id) pairs of training users only.

        ``center`` subtracts the catalog mean from every embedding and re-normalises. Sentence
        embeddings share a common direction (anisotropy), so short, near-empty book texts end
        up close to every profile; centring removes that shared part.
        """
        item_ids = list(item_ids)
        pos = {item_id: i for i, item_id in enumerate(item_ids)}
        users: dict[object, int] = {}
        u_idx, i_idx = [], []
        for user_id, item_id in likes:
            if item_id in pos:
                u_idx.append(users.setdefault(user_id, len(users)))
                i_idx.append(pos[item_id])
        n = len(item_ids)
        pop = np.zeros(n, dtype=np.float32)
        if prior_popularity is not None:
            pop += np.asarray(prior_popularity, dtype=np.float32)
        np.add.at(pop, np.asarray(i_idx, dtype=int), 1.0)
        emb = np.asarray(embeddings, dtype=np.float32)
        mean = None
        if center and len(emb) > 1:
            mean = emb.mean(axis=0)
            emb = emb - mean
            norms = np.linalg.norm(emb, axis=1, keepdims=True)
            norms[norms == 0] = 1.0
            emb = emb / norms
        return cls(
            item_ids=item_ids,
            embeddings=emb,
            genres=[frozenset(g) for g in genres],
            popularity=pop,
            item_sim=item_item_cosine(u_idx, i_idx, n),
            center=mean,
        )


# --- individual signals --------------------------------------------------------------------


def popularity_scores(index: ItemIndex) -> np.ndarray:
    return _minmax(np.log1p(index.popularity))


def note_vector(profile: UserProfile, center: np.ndarray | None = None) -> np.ndarray | None:
    notes = profile.note_embeddings
    if notes is None or len(notes) == 0:
        return None
    notes = np.asarray(notes, dtype=np.float32)
    if center is not None:
        notes = notes - center
    return _unit(notes.sum(axis=0))


def note_scores(index: ItemIndex, profile: UserProfile) -> np.ndarray:
    v = note_vector(profile, index.center)
    if v is None:
        return np.zeros(len(index), dtype=np.float32)
    return index.embeddings @ v


def content_scores(
    index: ItemIndex, profile: UserProfile, eta: float, use_notes: bool
) -> np.ndarray:
    v = np.zeros(index.embeddings.shape[1], dtype=np.float32)
    if profile.liked:
        v += _unit(index.embeddings[profile.liked].sum(axis=0))
    if use_notes:
        nv = note_vector(profile, index.center)
        if nv is not None:
            v += eta * nv
    v = _unit(v)
    return index.embeddings @ v


def collab_scores(index: ItemIndex, profile: UserProfile) -> np.ndarray:
    if index.item_sim is None or not profile.liked:
        return np.zeros(len(index), dtype=np.float32)
    return np.asarray(index.item_sim[profile.liked].sum(axis=0)).ravel().astype(np.float32)


def genre_scores(index: ItemIndex, profile: UserProfile) -> np.ndarray:
    """Share of the user's liked-genre mass that each item covers."""
    if not profile.liked:
        return np.zeros(len(index), dtype=np.float32)
    counts = np.asarray(index.genre_matrix[profile.liked].sum(axis=0)).ravel()
    total = counts.sum()
    if total == 0:
        return np.zeros(len(index), dtype=np.float32)
    return (index.genre_matrix @ counts / total).astype(np.float32)


def negative_scores(index: ItemIndex, profile: UserProfile) -> np.ndarray:
    if not profile.disliked:
        return np.zeros(len(index), dtype=np.float32)
    sims = index.embeddings @ index.embeddings[profile.disliked].T
    return np.clip(sims.max(axis=1), 0.0, None).astype(np.float32)


# --- systems -------------------------------------------------------------------------------


def score(
    system: str, index: ItemIndex, profile: UserProfile, w: Weights, use_notes: bool
) -> np.ndarray:
    if system == "B0":
        s = popularity_scores(index)
        if use_notes:
            s = s + w.eta * _minmax(note_scores(index, profile))
    elif system == "B1":
        s = content_scores(index, profile, w.eta, use_notes)
    elif system == "B2":
        s = _minmax(collab_scores(index, profile))
        if use_notes:
            s = s + w.eta * _minmax(note_scores(index, profile))
    elif system in ("H1", "H2"):
        s = (
            w.alpha * _minmax(content_scores(index, profile, w.eta, use_notes))
            + w.beta * _minmax(collab_scores(index, profile))
            + w.gamma * genre_scores(index, profile)
            - w.delta * negative_scores(index, profile)
        )
        if use_notes and w.nu:
            s = s + w.nu * _minmax(note_scores(index, profile))
    else:
        raise ValueError(f"unknown system {system!r}; expected one of {SYSTEMS}")
    # A tiny popularity tie-break keeps rankings stable when a signal is flat (e.g. no CF data).
    return s.astype(np.float32) + 1e-6 * popularity_scores(index)


def mmr(scores: np.ndarray, embeddings: np.ndarray, k: int, lam: float, pool: int) -> list[int]:
    """Maximal Marginal Relevance: argmax lam*rel(i) - (1-lam)*max_{j in S} sim(i, j)."""
    finite = np.flatnonzero(np.isfinite(scores))
    if finite.size == 0:
        return []
    cand = finite[np.argsort(-scores[finite], kind="stable")[:pool]]
    rel = _minmax(scores[cand])
    emb = embeddings[cand]
    max_sim = np.full(len(cand), -np.inf, dtype=np.float32)
    chosen_mask = np.zeros(len(cand), dtype=bool)
    picked: list[int] = []
    for _ in range(min(k, len(cand))):
        redundancy = np.where(np.isfinite(max_sim), max_sim, 0.0)
        value = lam * rel - (1.0 - lam) * redundancy
        value[chosen_mask] = -np.inf
        j = int(np.argmax(value))
        chosen_mask[j] = True
        picked.append(int(cand[j]))
        max_sim = np.maximum(max_sim, emb @ emb[j])
    return picked


def recommend(
    system: str,
    index: ItemIndex,
    profile: UserProfile,
    k: int = 10,
    weights: Weights = Weights(),
    use_notes: bool = True,
    exclude: Iterable[int] = (),
) -> list[int]:
    """Return the positions of the top-k items. Seed (liked/disliked) items are excluded."""
    s = score(system, index, profile, weights, use_notes)
    s[list(profile.liked)] = -np.inf
    s[list(profile.disliked)] = -np.inf
    excl = list(exclude)
    if excl:
        s[excl] = -np.inf
    if system == "H2":
        return mmr(s, index.embeddings, k, weights.lam, weights.mmr_pool)
    finite = np.flatnonzero(np.isfinite(s))
    top = finite[np.argsort(-s[finite], kind="stable")[:k]]
    return [int(i) for i in top]
