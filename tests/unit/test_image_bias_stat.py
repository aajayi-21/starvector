"""Unit tests for the image bias statistic (spec IB1 section 3).

The first tests hold the pairwise numbers of this module equal to
Layer 8: core/ranking.py does not change for the analysis (decision
D2), thus the agreement is a test and not a shared function.
"""

import numpy as np
import pytest

from core.aggregate import corrected_score
from core.ranking import day_rank, decoy_set, rank
from core.types import PoolIndex
from service import image_bias_stat as stat
from tests.conftest import make_pool_index

# The count of first positions of harness V5 (architecture section 23).
TOP = 10


def _pool(count: int, duplicates: dict[int, int]) -> PoolIndex:
    """A pool of count images. duplicates maps a position to the position
    of the near-duplicate group that it joins."""
    ids = tuple(f"{position:064x}" for position in range(count))
    groups = [ids[duplicates.get(position, position)]
              for position in range(count)]
    return make_pool_index(
        index_id="e" * 64, image_ids=ids,
        outline_vectors=np.zeros((count, 6, 2), dtype=np.float32),
        outline_space_mean=np.zeros(2, dtype=np.float32),
        group_ids=tuple(groups))


def _statistics(sends: list[tuple[str, np.ndarray, int]], index: PoolIndex,
                top_count: int = TOP) -> np.ndarray:
    """The statistics of sends given as (owner, scores, target position)."""
    decoys = stat.group_decoys(index.group_ids)
    count = len(index.image_ids)
    parts: dict[str, np.ndarray] = {}
    for owner, scores, target in sends:
        part = stat.send_part(
            scores, decoys, stat.counted_cells(index.group_ids, target),
            top_count)
        parts[owner] = parts.get(owner, np.zeros((5, count))) + part
    return sum(stat.owner_statistics(part) for part in parts.values())


def test_the_decoys_of_each_candidate_agree_with_layer_8() -> None:
    index = _pool(9, {1: 0, 5: 4, 6: 4})
    decoys = stat.group_decoys(index.group_ids)
    for position, candidate in enumerate(index.image_ids):
        assert decoys[position].tolist() \
            == decoy_set(index, candidate).tolist()


def test_the_candidate_counts_agree_with_rank_at_each_candidate() -> None:
    index = _pool(12, {1: 0, 5: 4, 6: 4})
    decoys = stat.group_decoys(index.group_ids)
    rng = np.random.default_rng(3)
    for _ in range(20):
        # Integer scores, thus equal scores occur in and out of a group.
        scores = rng.integers(0, 4, size=12).astype(np.float32)
        beaten, tied = stat.candidate_counts(scores, decoys)
        corrected = stat.candidate_scores(beaten, tied, decoys.sum(axis=1))
        for position, candidate in enumerate(index.image_ids):
            trial = rank(scores, candidate, decoy_set(index, candidate),
                         index)
            assert (int(beaten[position]), int(tied[position])) \
                == (trial.beaten, trial.tied)
            assert int(decoys[position].sum()) == trial.decoy_count
            assert corrected[position] == pytest.approx(corrected_score(
                trial.beaten, trial.tied, trial.decoy_count))


def test_the_day_rank_from_the_candidate_scores_agrees_with_layer_8() -> None:
    index = _pool(12, {1: 0, 5: 4, 6: 4})
    decoys = stat.group_decoys(index.group_ids)
    rng = np.random.default_rng(2)
    scores = rng.integers(0, 5, size=(4, 12)).astype(np.float32)
    days = np.mean([
        stat.candidate_scores(*stat.candidate_counts(row, decoys),
                              decoys.sum(axis=1))
        for row in scores], axis=0)                          # (N,) A(t)
    for position, candidate in enumerate(index.image_ids):
        lower = int(np.count_nonzero(days < days[position]))
        level = int(np.count_nonzero(days == days[position])) - 1
        assert (lower + 0.5 * level + 0.5) / 12 \
            == pytest.approx(day_rank(scores, candidate, index))


def test_the_values_of_one_send_sum_to_zero_for_groups_of_one() -> None:
    index = _pool(40, {})
    decoys = stat.group_decoys(index.group_ids)
    rng = np.random.default_rng(5)
    for scores in (rng.standard_normal(40).astype(np.float32),
                   rng.integers(0, 3, size=40).astype(np.float32)):
        beaten, tied = stat.candidate_counts(scores, decoys)
        corrected = stat.candidate_scores(beaten, tied, decoys.sum(axis=1))
        assert float(np.sum(corrected - 0.5)) == pytest.approx(0.0, abs=1e-12)


def test_a_cell_of_the_target_group_is_not_counted() -> None:
    index = _pool(8, {5: 4, 6: 4})
    assert stat.counted_cells(index.group_ids, 4).tolist() \
        == [True, True, True, True, False, False, False, True]
    assert stat.counted_cells(index.group_ids, 0).tolist() \
        == [False, True, True, True, True, True, True, True]
    scores = np.arange(8, dtype=np.float32)
    table = stat.bias_table(
        _statistics([("ade", scores, 4), ("bea", scores, 0)], index, 3),
        stat.group_decoys(index.group_ids).sum(axis=1), 3)
    assert table["count"].tolist() == [1, 2, 2, 2, 1, 1, 1, 2]


def test_random_vectors_give_a_bias_that_agrees_with_the_null() -> None:
    # 400 sends of a pool of 60 images, each one a random vector with no
    # connection to the pool. The image bias of each image is then a
    # draw with the standard error se_null. The seed is fixed.
    index = _pool(60, {7: 3, 9: 3})
    rng = np.random.default_rng(11)
    sends = [(f"owner-{number}", rng.standard_normal(60).astype(np.float32),
              int(rng.integers(0, 60))) for number in range(400)]
    table = stat.bias_table(
        _statistics(sends, index),
        stat.group_decoys(index.group_ids).sum(axis=1), TOP)
    standard = table["bias"] / table["se_null"]              # (60,)
    assert abs(float(np.mean(standard))) < 0.5
    assert 0.6 < float(np.std(standard)) < 1.4
    # The two measured errors agree with the null one: each send has its
    # own owner, and the cells of one image have no connection.
    assert np.allclose(table["se_send"], table["se_null"], rtol=0.2)
    assert np.allclose(table["se_owner"], table["se_null"], rtol=0.2)
    observed, null = stat.variance_summary(table["bias"], table["se_null"])
    assert 0.4 < observed / null < 1.8


def test_a_constant_added_to_one_image_gives_it_a_positive_bias() -> None:
    index = _pool(60, {})
    rng = np.random.default_rng(13)
    sends = []
    for number in range(200):
        scores = rng.standard_normal(60).astype(np.float32)
        scores[17] += 1.5
        sends.append((f"owner-{number}", scores, int(rng.integers(0, 60))))
    table = stat.bias_table(
        _statistics(sends, index),
        stat.group_decoys(index.group_ids).sum(axis=1), TOP)
    assert table["bias"][17] > 10 * table["se_null"][17]
    others = np.delete(table["bias"], 17)
    # The image bias is relative: the other images go below zero.
    assert float(np.mean(others)) < 0.0
    assert table["top_count"][17] > 3 * table["top_share"][17]
    assert table["mean_value"][17] == pytest.approx(1.5, abs=0.3)


def test_an_owner_with_many_equal_sends_widens_the_owner_error() -> None:
    index = _pool(30, {})
    rng = np.random.default_rng(17)
    repeated = rng.standard_normal(30).astype(np.float32)
    sends = [("one-owner", repeated, 0)] * 40
    sends += [(f"owner-{number}", rng.standard_normal(30).astype(np.float32),
               0) for number in range(40)]
    table = stat.bias_table(
        _statistics(sends, index),
        stat.group_decoys(index.group_ids).sum(axis=1), TOP)
    best = int(np.argmax(repeated))
    assert table["owners"][best] == 41
    assert table["se_owner"][best] > 2 * table["se_send"][best]


def test_the_statistics_of_two_sets_of_owners_add() -> None:
    index = _pool(20, {3: 2})
    rng = np.random.default_rng(19)
    first = [(f"a-{number % 3}", rng.standard_normal(20).astype(np.float32),
              int(rng.integers(0, 20))) for number in range(9)]
    second = [(f"b-{number % 2}", rng.standard_normal(20).astype(np.float32),
               int(rng.integers(0, 20))) for number in range(8)]
    together = _statistics(first + second, index)
    assert np.allclose(together,
                       _statistics(first, index) + _statistics(second, index))


def test_the_first_positions_follow_the_rule_of_harness_v5() -> None:
    rng = np.random.default_rng(23)
    scores = rng.integers(0, 6, size=40).astype(np.float32)
    places = stat.top_places(scores, TOP)
    expected = np.argsort(-scores, kind="stable")[:TOP]
    assert sorted(np.flatnonzero(places).tolist()) == sorted(expected.tolist())
    assert int(places.sum()) == TOP


def test_a_column_with_no_value_is_not_a_number() -> None:
    index = _pool(6, {})
    scores = np.arange(6, dtype=np.float32)
    table = stat.bias_table(
        _statistics([("ade", scores, 2)], index, 3),
        stat.group_decoys(index.group_ids).sum(axis=1), 3)
    # The target image has no counted cell, and one send is one owner.
    assert np.isnan(table["bias"][2]) and table["count"][2] == 0
    assert np.isnan(table["se_null"][2])
    assert np.all(np.isnan(table["se_send"]))
    assert np.all(np.isnan(table["se_owner"]))
    assert np.all(np.isfinite(np.delete(table["bias"], 2)))
    assert stat.variance_summary(np.full(6, np.nan), np.full(6, np.nan)) \
        is None


def test_bad_arrays_are_refused() -> None:
    index = _pool(6, {})
    decoys = stat.group_decoys(index.group_ids)
    with pytest.raises(ValueError, match="shape"):
        stat.candidate_counts(np.zeros(5, dtype=np.float32), decoys)
    bad = np.zeros(6, dtype=np.float32)
    bad[3] = np.nan
    with pytest.raises(ValueError, match="finite"):
        stat.candidate_counts(bad, decoys)
    with pytest.raises(ValueError, match="empty decoy set"):
        stat.group_decoys(("g",) * 4)
    with pytest.raises(ValueError, match="not in the pool"):
        stat.counted_cells(index.group_ids, 6)
    with pytest.raises(ValueError, match="top_count"):
        stat.top_places(np.zeros(6, dtype=np.float32), 7)
    with pytest.raises(ValueError, match="shape"):
        stat.owner_statistics(np.zeros((4, 6)))
    with pytest.raises(ValueError, match="shape"):
        stat.bias_table(np.zeros((8, 6)), decoys.sum(axis=1), 3)
