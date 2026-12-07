"""The statistics of the instant audit (spec IA1 section 8).

Each copy of a harness formula is held equal to its source here, so
the pure module does not import the fit side.
"""

import math

import numpy as np
import pytest

from service import instant_audit_stat as stat
from validation import v2, v5


def _steps(count: int) -> list[float]:
    """Scores at equal steps: the centers of count intervals."""
    return [(number + 0.5) / count for number in range(count)]


def test_the_mean_line_is_the_distance_from_chance() -> None:
    line = stat.mean_line([0.9, 0.7, 0.8])
    assert line.count == 3
    assert line.mean == pytest.approx(0.8)
    assert line.standard_error == pytest.approx(math.sqrt(1 / 36))
    assert line.distance == pytest.approx(0.3 / math.sqrt(1 / 36))
    centered = stat.mean_line(_steps(40))
    assert centered.mean == pytest.approx(0.5)
    assert centered.distance == pytest.approx(0.0, abs=1e-12)
    with pytest.raises(ValueError):
        stat.mean_line([])


def test_the_bins_sum_to_the_count() -> None:
    scores = [0.0, 0.05, 0.1, 0.1999, 0.5, 0.95, 0.999, 1.0, 1.0]
    counts = stat.bin_counts(scores, 10)
    assert counts == (2, 2, 0, 0, 0, 1, 0, 0, 0, 4)
    assert sum(counts) == len(scores)
    # Scores at equal steps put an equal count in each interval.
    assert stat.bin_counts(_steps(200), 10) == (20,) * 10
    assert stat.bin_counts(_steps(200), 4) == (50,) * 4
    assert stat.bin_counts([], 10) == (0,) * 10


def test_a_value_that_is_not_a_trial_score_stops_the_bins() -> None:
    with pytest.raises(ValueError):
        stat.bin_counts([1.2], 10)
    with pytest.raises(ValueError):
        stat.bin_counts([-0.1], 10)
    with pytest.raises(ValueError):
        stat.bin_counts([0.5], 0)


def test_the_ks_functions_agree_with_harness_v2() -> None:
    rng = np.random.default_rng(20261206)
    for count in (1, 2, 17, 400):
        scores = rng.random(count).tolist()
        statistic = stat.ks_statistic(scores)
        assert statistic == v2.ks_statistic(scores)
        assert stat.ks_significance(statistic, count) \
            == v2.ks_significance(statistic, count)
    with pytest.raises(ValueError):
        stat.ks_statistic([])
    with pytest.raises(ValueError):
        stat.ks_significance(0.1, 0)


def test_scores_at_equal_steps_give_a_small_statistic() -> None:
    scores = _steps(500)
    statistic = stat.ks_statistic(scores)
    assert statistic == pytest.approx(0.5 / 500)
    assert stat.ks_significance(statistic, 500) > 0.999
    # Scores that are all high are far from chance.
    high = [0.9 + 0.1 * score for score in scores]
    assert stat.ks_statistic(high) > 0.89
    assert stat.ks_significance(stat.ks_statistic(high), 500) < 1e-9


def test_the_rank_correlation_agrees_with_harness_v5() -> None:
    rng = np.random.default_rng(7)
    first = rng.integers(0, 12, size=60).astype(float).tolist()
    second = rng.random(60).tolist()
    assert stat.rank_correlation(first, second) \
        == pytest.approx(v5.spearman(first, second), abs=1e-12)
    # Equal values on the two sides.
    third = rng.integers(0, 4, size=60).astype(float).tolist()
    assert stat.rank_correlation(first, third) \
        == pytest.approx(v5.spearman(first, third), abs=1e-12)


def test_a_planted_increasing_relation_gives_one() -> None:
    strokes = [1.0, 4.0, 9.0, 30.0, 31.0, 200.0]
    scores = [0.02, 0.1, 0.4, 0.41, 0.8, 0.99]
    assert stat.rank_correlation(strokes, scores) == pytest.approx(1.0)
    assert stat.rank_correlation(strokes, scores[::-1]) \
        == pytest.approx(-1.0)


def test_a_constant_sequence_has_no_rank_correlation() -> None:
    assert stat.rank_correlation([3.0, 3.0, 3.0], [0.1, 0.5, 0.9]) is None
    assert stat.rank_correlation([1.0], [0.4]) is None
    assert stat.rank_correlation([], []) is None
    with pytest.raises(ValueError):
        stat.rank_correlation([1.0, 2.0], [0.5])


def test_the_target_counts_hold_no_target() -> None:
    assert stat.target_counts(["a", "b", "a", "c", "a"]) == (3, 3)
    assert stat.target_counts(["a", "b"]) == (2, 1)
    assert stat.target_counts([]) == (0, 0)


def test_the_owner_table_counts_each_owner() -> None:
    owners = ["account:ana"] * 3 + ["guest:guest-1"] * 2 \
        + ["account:bo"] * 3 + ["account:cy"]
    scores = [0.9, 0.7, 0.8, 0.1, 0.3, 0.5, 0.5, 0.5, 0.99]
    table = stat.owner_table(owners, scores, floor=2)
    # The largest count first, then the owner: no sequence by score.
    assert [row.owner for row in table] \
        == ["account:ana", "account:bo", "guest:guest-1"]
    ana, bo, guest = table
    assert ana.line == stat.mean_line([0.9, 0.7, 0.8])
    assert bo.line.mean == pytest.approx(0.5)
    assert bo.line.distance == pytest.approx(0.0)
    assert guest.line.count == 2
    assert guest.line.mean == pytest.approx(0.2)
    assert guest.line.distance == pytest.approx(-0.3 / math.sqrt(1 / 24))
    # The floor drops an owner with fewer trials.
    assert [row.owner for row in stat.owner_table(owners, scores, floor=3)] \
        == ["account:ana", "account:bo"]
    assert len(stat.owner_table(owners, scores, floor=1)) == 4
    with pytest.raises(ValueError):
        stat.owner_table(owners, scores[:-1], floor=1)


def _unit(rows: list[list[float]]) -> np.ndarray:
    array = np.asarray(rows, dtype=np.float32)
    return array / np.linalg.norm(array, axis=1, keepdims=True)


def test_the_nearest_rows_are_in_the_sequence_of_the_similarity() -> None:
    vectors = _unit([[1.0, 0.0],      # 0, the named row
                     [0.0, 1.0],      # 1, at a right angle
                     [1.0, 0.1],      # 2, the nearest
                     [-1.0, 0.0],     # 3, the opposite
                     [1.0, 1.0]])     # 4, between
    found = stat.nearest(vectors, 0, 3)
    assert [row for row, _ in found] == [2, 4, 1]
    assert found[0][1] == pytest.approx(1.0 / math.sqrt(1.01), abs=1e-6)
    assert found[1][1] == pytest.approx(math.sqrt(0.5), abs=1e-6)
    assert found[2][1] == pytest.approx(0.0, abs=1e-6)
    # The count is a count of rows: each other row comes with a larger
    # count, and no similarity value is a limit.
    assert [row for row, _ in stat.nearest(vectors, 0, 10)] == [2, 4, 1, 3]
    assert stat.nearest(vectors, 0, 0) == ()


def test_the_named_row_is_not_in_the_answer() -> None:
    # A second sketch with the same vector is a candidate. The named
    # row is not.
    vectors = _unit([[1.0, 0.0], [1.0, 0.0], [0.0, 1.0]])
    assert [row for row, _ in stat.nearest(vectors, 1, 5)] == [0, 2]
    assert [row for row, _ in stat.nearest(vectors, 0, 5)] == [1, 2]
    with pytest.raises(ValueError):
        stat.nearest(vectors, 3, 1)
    with pytest.raises(ValueError):
        stat.nearest(vectors[0], 0, 1)
    with pytest.raises(ValueError):
        stat.nearest(vectors, 0, -1)
