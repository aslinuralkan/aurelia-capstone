import numpy as np
import pytest

from aurelia.embeddings import l2_normalize
from aurelia.recommender.algorithms import (
    SYSTEMS,
    ItemIndex,
    UserProfile,
    Weights,
    item_item_cosine,
    mmr,
    recommend,
)


@pytest.fixture()
def index() -> ItemIndex:
    # Two clusters: items 0-2 point along x, items 3-5 along y. Item 6 is popular and unrelated.
    emb = l2_normalize(
        np.array(
            [
                [1, 0.1, 0],
                [1, 0.2, 0],
                [1, 0, 0.1],
                [0, 1, 0.1],
                [0.1, 1, 0],
                [0, 1, 0.2],
                [0, 0, 1],
            ],
            dtype=np.float32,
        )
    )
    likes = [("u1", 0), ("u1", 1), ("u2", 0), ("u2", 1), ("u3", 3), ("u3", 4)]
    likes += [(f"p{i}", 6) for i in range(20)]
    return ItemIndex.build(
        item_ids=list(range(7)),
        embeddings=emb,
        genres=[["a"], ["a"], ["a"], ["b"], ["b"], ["b"], ["c"]],
        likes=likes,
    )


def test_item_item_cosine_is_symmetric_with_zero_diagonal():
    sim = item_item_cosine([0, 0, 1, 1], [0, 1, 0, 2], 3).toarray()
    assert np.allclose(sim, sim.T)
    assert np.allclose(np.diag(sim), 0)
    assert sim[0, 1] > 0 and sim[1, 2] == 0


def test_popularity_baseline_ranks_popular_item_first(index):
    assert recommend("B0", index, UserProfile(liked=[0]), k=3, use_notes=False)[0] == 6


@pytest.mark.parametrize("system", ["B1", "H1", "H2"])
def test_content_systems_stay_in_cluster(index, system):
    recs = recommend(system, index, UserProfile(liked=[0]), k=2, use_notes=False)
    assert recs[0] in (1, 2)


def test_collaborative_filtering_uses_co_likes(index):
    assert recommend("B2", index, UserProfile(liked=[0]), k=1, use_notes=False) == [1]


def test_seed_books_are_never_recommended(index):
    for system in SYSTEMS:
        recs = recommend(system, index, UserProfile(liked=[0, 3]), k=5, use_notes=False)
        assert 0 not in recs and 3 not in recs


def test_notes_move_the_profile(index):
    # Liked an x-book but every note talks about the y-direction.
    notes = l2_normalize(np.array([[0, 1, 0]], dtype=np.float32))
    profile = UserProfile(liked=[0], note_embeddings=notes)
    w = Weights(eta=3.0)
    without = recommend("B1", index, profile, k=1, weights=w, use_notes=False)
    with_notes = recommend("B1", index, profile, k=1, weights=w, use_notes=True)
    assert without[0] in (1, 2)
    assert with_notes[0] in (3, 4, 5)


def test_notes_alone_handle_a_reader_with_no_likes(index):
    notes = l2_normalize(np.array([[0, 1, 0]], dtype=np.float32))
    recs = recommend("H1", index, UserProfile(note_embeddings=notes), k=1, use_notes=True)
    assert recs[0] in (3, 4, 5)


def test_negative_term_pushes_disliked_cluster_down(index):
    w = Weights(alpha=0.0, beta=0.0, gamma=0.0, delta=1.0)
    recs = recommend("H1", index, UserProfile(disliked=[3]), k=7, weights=w, use_notes=False)
    assert set(recs[-2:]) == {4, 5}


def test_mmr_diversifies():
    emb = l2_normalize(np.array([[1, 0], [1, 0.01], [0, 1]], dtype=np.float32))
    scores = np.array([1.0, 0.99, 0.5])
    assert mmr(scores, emb, k=2, lam=1.0, pool=10) == [0, 1]  # pure relevance
    assert mmr(scores, emb, k=2, lam=0.5, pool=10) == [0, 2]  # diversity wins


def test_mmr_skips_excluded_items():
    emb = np.eye(3, dtype=np.float32)
    assert mmr(np.array([-np.inf, 1.0, 0.5]), emb, k=5, lam=0.7, pool=10) == [1, 2]


def test_unknown_system_raises(index):
    with pytest.raises(ValueError):
        recommend("X9", index, UserProfile())


def test_centering_removes_shared_direction():
    rng = np.random.default_rng(0)
    shared = np.ones(8, dtype=np.float32)
    emb = shared * 3 + rng.normal(size=(50, 8)).astype(np.float32)
    emb /= np.linalg.norm(emb, axis=1, keepdims=True)
    raw = ItemIndex.build(list(range(50)), emb, [[]] * 50, center=False)
    cen = ItemIndex.build(list(range(50)), emb, [[]] * 50, center=True)
    assert raw.center is None and cen.center is not None
    assert np.allclose(np.linalg.norm(cen.embeddings, axis=1), 1.0, atol=1e-5)
    mean_cos = lambda e: float((e @ e.T).mean())  # noqa: E731
    assert mean_cos(cen.embeddings) < 0.1 < mean_cos(raw.embeddings)


def test_h1_note_term_is_separate_and_can_be_off(index):
    from aurelia.recommender.algorithms import score

    note = l2_normalize(np.array([[0, 1, 0.1]], dtype=np.float32))  # points at cluster y
    p = UserProfile(liked=[0], note_embeddings=note)
    only_term = Weights(eta=0.0, nu=1.0)
    off = Weights(eta=0.0, nu=0.0)
    with_term = score("H1", index, p, only_term, use_notes=True)
    without = score("H1", index, p, off, use_notes=True)
    assert np.allclose(without, score("H1", index, p, off, use_notes=False))
    # the note pulls cluster y up relative to the unrelated item 6
    assert (with_term[3] - with_term[6]) > (without[3] - without[6])
