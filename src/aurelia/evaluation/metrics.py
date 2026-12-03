"""Ranking metrics with binary relevance (a hidden liked book is relevant)."""

from collections.abc import Collection, Iterable, Sequence

import numpy as np


def _dcg(gains: Sequence[float]) -> float:
    return float(sum(g / np.log2(i + 2) for i, g in enumerate(gains)))


def ndcg_at_k(ranked: Sequence, relevant: Collection, k: int = 10) -> float:
    if not relevant:
        return 0.0
    gains = [1.0 if r in relevant else 0.0 for r in ranked[:k]]
    ideal = _dcg([1.0] * min(len(relevant), k))
    return _dcg(gains) / ideal if ideal > 0 else 0.0


def precision_at_k(ranked: Sequence, relevant: Collection, k: int = 10) -> float:
    return sum(1 for r in ranked[:k] if r in relevant) / k


def recall_at_k(ranked: Sequence, relevant: Collection, k: int = 10) -> float:
    if not relevant:
        return 0.0
    return sum(1 for r in ranked[:k] if r in relevant) / len(relevant)


def catalog_coverage(rec_lists: Iterable[Sequence], n_items: int) -> float:
    """Share of the catalog that appears in at least one recommendation list."""
    seen = set()
    for recs in rec_lists:
        seen.update(recs)
    return len(seen) / n_items if n_items else 0.0


def intra_list_diversity(positions: Sequence[int], embeddings: np.ndarray) -> float:
    """1 - mean pairwise cosine similarity inside one list (embeddings are L2-normalised)."""
    if len(positions) < 2:
        return 0.0
    e = embeddings[list(positions)]
    sims = e @ e.T
    iu = np.triu_indices(len(positions), k=1)
    return float(1.0 - sims[iu].mean())
