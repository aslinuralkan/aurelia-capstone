"""Check of the metric code on tiny hand-computed examples (proposal Section 7.3)."""

import math

import numpy as np
import pytest

from aurelia.evaluation.metrics import (
    catalog_coverage,
    intra_list_diversity,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
)


def test_ndcg_perfect_and_zero():
    assert ndcg_at_k(["a", "b", "c"], {"a", "b"}, k=3) == pytest.approx(1.0)
    assert ndcg_at_k(["x", "y", "z"], {"a"}, k=3) == 0.0
    assert ndcg_at_k(["a"], set(), k=3) == 0.0


def test_ndcg_hand_computed():
    # relevant at ranks 2 and 3; ideal puts them at ranks 1 and 2
    dcg = 1 / math.log2(3) + 1 / math.log2(4)
    idcg = 1 / math.log2(2) + 1 / math.log2(3)
    assert ndcg_at_k(["x", "a", "b"], {"a", "b"}, k=3) == pytest.approx(dcg / idcg)


def test_ndcg_ideal_is_capped_at_k():
    # 5 relevant items but k=2: two hits at the top is perfect
    assert ndcg_at_k(["a", "b"], {"a", "b", "c", "d", "e"}, k=2) == pytest.approx(1.0)


def test_precision_recall():
    ranked = ["a", "x", "b", "y"]
    assert precision_at_k(ranked, {"a", "b", "c"}, k=4) == pytest.approx(0.5)
    assert recall_at_k(ranked, {"a", "b", "c"}, k=4) == pytest.approx(2 / 3)
    assert precision_at_k(ranked, {"a"}, k=10) == pytest.approx(0.1)  # divides by k, not len


def test_coverage():
    assert catalog_coverage([[0, 1], [1, 2]], n_items=10) == pytest.approx(0.3)


def test_intra_list_diversity():
    e = np.eye(3, dtype=np.float32)
    assert intra_list_diversity([0, 1, 2], e) == pytest.approx(1.0)
    same = np.ones((3, 2), dtype=np.float32) / np.sqrt(2)
    assert intra_list_diversity([0, 1, 2], same) == pytest.approx(0.0, abs=1e-6)
    assert intra_list_diversity([0], e) == 0.0
