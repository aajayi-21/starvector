"""Unit tests for the image rank deviation of harness V5 (spec CC1)."""

import numpy as np
import pytest

from core.ranking import rank
from tests.conftest import make_pool_index
from validation.image_rank import (DEVIATION_LINE, candidate_scores,
                                   chance_deviation, decoy_rows,
                                   rank_deviation)


def _index(group_ids):
    count = len(group_ids)
    ids = tuple(chr(97 + position) * 64 for position in range(count))
    vectors = np.ones((count, 1, 4), dtype=np.float32)
    return make_pool_index(index_id="f" * 64, image_ids=ids,
                           outline_vectors=vectors,
                           outline_space_mean=np.zeros(4, dtype=np.float32),
                           group_ids=tuple(group_ids))


def test_the_candidate_score_agrees_with_layer_8() -> None:
    # Groups of one, two, and three images, and equal scores.
    groups = ("g0", "g1", "g1", "g2", "g3", "g3", "g3", "g4")
    index = _index(groups)
    scores = np.asarray([0.3, 0.9, 0.1, 0.3, 0.5, -0.2, 0.3, 0.7],
                        dtype=np.float32)
    candidates = candidate_scores(scores, decoy_rows(groups))
    from core.aggregate import corrected_score
    from core.ranking import decoy_set
    for position, image_id in enumerate(index.image_ids):
        trial = rank(scores, image_id, decoy_set(index, image_id), index)
        assert candidates[position] == pytest.approx(corrected_score(
            trial.beaten, trial.tied, trial.decoy_count))


def test_equal_scores_count_one_half() -> None:
    groups = ("a", "b", "c")
    scores = np.asarray([1.0, 1.0, 1.0], dtype=np.float32)
    # Each candidate: 2 decoys tied, (0 + 1 + 0.5) / 3 = 0.5.
    assert candidate_scores(scores, decoy_rows(groups)) == pytest.approx(
        [0.5, 0.5, 0.5])


def test_random_scores_give_the_value_of_chance() -> None:
    rng = np.random.default_rng(3)
    count, submissions = 200, 400
    groups = tuple(f"g{position}" for position in range(count))
    decoys = decoy_rows(groups)
    totals = np.zeros(count)
    for _ in range(submissions):
        scores = rng.standard_normal(count).astype(np.float32)
        totals += candidate_scores(scores, decoys)
    measured = rank_deviation(totals / submissions)
    chance = chance_deviation(decoys, submissions)
    assert chance == pytest.approx(np.sqrt(1.0 / (12.0 * submissions)),
                                   rel=0.01)
    assert measured == pytest.approx(chance, rel=0.15)


def test_a_planted_bias_moves_the_deviation_above_the_line() -> None:
    rng = np.random.default_rng(5)
    count, submissions = 200, 300
    groups = tuple(f"g{position}" for position in range(count))
    decoys = decoy_rows(groups)
    lean = np.linspace(-1.5, 1.5, count)
    totals = np.zeros(count)
    for _ in range(submissions):
        scores = (rng.standard_normal(count) + lean).astype(np.float32)
        totals += candidate_scores(scores, decoys)
    assert rank_deviation(totals / submissions) > DEVIATION_LINE


def test_bad_input_raises() -> None:
    with pytest.raises(ValueError, match="a group for each"):
        decoy_rows(("a",))
    with pytest.raises(ValueError, match="empty decoy set"):
        decoy_rows(("a", "a"))
    decoys = decoy_rows(("a", "b", "c"))
    with pytest.raises(ValueError, match="shape"):
        candidate_scores(np.zeros(2, dtype=np.float32), decoys)
    with pytest.raises(ValueError, match="finite"):
        candidate_scores(np.asarray([0.0, np.nan, 1.0], dtype=np.float32),
                         decoys)
    with pytest.raises(ValueError, match="1 or more"):
        chance_deviation(decoys, 0)
