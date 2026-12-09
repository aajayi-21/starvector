"""Unit tests for the Layer 5 algebra and its ranking properties."""

import numpy as np
import pytest

from core.normalize import commonness_correct, spread_tables, standardize
from core.types import CommonnessTable

SEEDS = range(20)


def _ranking(scores: np.ndarray) -> list[int]:
    return list(np.argsort(scores, kind="stable"))


def _twice_raw(common: np.ndarray) -> CommonnessTable:
    return CommonnessTable(rule="twice-raw-v1", commonness=common,
                           spread=None)


def _mean_spread(common: np.ndarray, spread: np.ndarray) -> CommonnessTable:
    return CommonnessTable(rule="image-mean-spread-v1", commonness=common,
                           spread=spread)


def _mean_only(common: np.ndarray) -> CommonnessTable:
    return CommonnessTable(rule="image-mean-v1", commonness=common,
                           spread=None)


def test_the_correction_formula_is_pinned() -> None:
    raw = np.asarray([1.0, 2.0, 3.0], dtype=np.float32)
    common = np.asarray([0.5, 1.0, 4.0], dtype=np.float32)
    corrected = commonness_correct(raw, _twice_raw(common))
    assert corrected == pytest.approx([1.5, 3.0, 2.0])
    assert corrected.dtype == np.float32


def test_a_non_constant_table_changes_the_ranking() -> None:
    raw = np.asarray([1.0, 2.0], dtype=np.float32)
    common = np.asarray([0.0, 10.0], dtype=np.float32)
    assert _ranking(raw) == [0, 1]
    assert _ranking(commonness_correct(raw, _twice_raw(common))) == [1, 0]


def test_the_mean_spread_formula_is_pinned() -> None:
    # Spec CC1 section 4: z = standardize(raw), then (z - m) / s.
    raw = np.asarray([1.0, 2.0, 3.0, 6.0], dtype=np.float32)
    common = np.asarray([0.5, -0.5, 0.0, 0.25], dtype=np.float32)
    spread = np.asarray([1.0, 2.0, 0.5, 4.0], dtype=np.float32)
    wide = raw.astype(np.float64)
    z = (wide - wide.mean()) / wide.std(ddof=0)
    by_hand = (z - common) / spread
    corrected = commonness_correct(raw, _mean_spread(common, spread))
    assert corrected == pytest.approx(by_hand, abs=1e-6)
    assert corrected.dtype == np.float32
    assert corrected.shape == raw.shape


def test_the_mean_only_formula_is_pinned() -> None:
    # Spec CC1 section 12.9: z = standardize(raw), then z - m.
    raw = np.asarray([1.0, 2.0, 3.0, 6.0], dtype=np.float32)
    common = np.asarray([0.5, -0.5, 0.0, 0.25], dtype=np.float32)
    wide = raw.astype(np.float64)
    z = (wide - wide.mean()) / wide.std(ddof=0)
    corrected = commonness_correct(raw, _mean_only(common))
    assert corrected == pytest.approx(z - common, abs=1e-6)
    assert corrected.dtype == np.float32
    assert corrected.shape == raw.shape


def test_a_submission_constant_or_scale_keeps_the_mean_only_ranking() -> None:
    for seed in SEEDS:
        rng = np.random.default_rng(seed)
        raw = rng.normal(0.0, 1.0, 30).astype(np.float32)
        common = rng.normal(0.0, 0.3, 30).astype(np.float32)
        table = _mean_only(common)
        base = _ranking(commonness_correct(raw, table))
        moved = (raw * np.float32(2.5) + np.float32(4.0)).astype(np.float32)
        assert _ranking(commonness_correct(moved, table)) == base


def test_the_correction_does_not_change_its_arguments() -> None:
    raw = np.asarray([1.0, 2.0, 3.0, 6.0], dtype=np.float32)
    common = np.asarray([0.5, -0.5, 0.0, 0.25], dtype=np.float32)
    spread = np.asarray([1.0, 2.0, 0.5, 4.0], dtype=np.float32)
    copies = (raw.copy(), common.copy(), spread.copy())
    commonness_correct(raw, _mean_spread(common, spread))
    commonness_correct(raw, _twice_raw(common))
    for before, after in zip(copies, (raw, common, spread), strict=True):
        assert np.array_equal(before, after)


def test_a_submission_constant_or_scale_keeps_the_spread_ranking() -> None:
    # The submission is standardized first: a constant added to each
    # image of one submission, or a positive multiplier, changes no rank.
    for seed in SEEDS:
        rng = np.random.default_rng(seed)
        raw = rng.normal(0.0, 1.0, 40).astype(np.float32)
        table = _mean_spread(rng.normal(0.0, 0.3, 40).astype(np.float32),
                             rng.uniform(0.5, 2.0, 40).astype(np.float32))
        base = _ranking(commonness_correct(raw, table))
        shifted = (raw + np.float32(7.5)).astype(np.float32)
        scaled = (raw * np.float32(3.0)).astype(np.float32)
        assert _ranking(commonness_correct(shifted, table)) == base
        assert _ranking(commonness_correct(scaled, table)) == base


def _mean_rank_of(position: int, table: CommonnessTable,
                  submissions: np.ndarray) -> float:
    """The mean rank of one image, 0 to 1, across submissions (B, N)."""
    count = submissions.shape[1]
    ranks = []
    for raw in submissions:
        corrected = commonness_correct(raw.astype(np.float32), table)
        order = np.argsort(corrected, kind="stable")
        ranks.append(float(np.nonzero(order == position)[0][0])
                     / (count - 1))
    return float(np.mean(ranks))


def test_an_image_with_a_larger_mean_gets_no_advantage() -> None:
    # Spec CC1 section 9: a background of random scores with a planted
    # constant for one image. The new submissions of the same
    # population give that image a mean rank of 0.5 with the spread
    # rule. The default rule keeps a half of the constant.
    rng = np.random.default_rng(7)
    count, background_count, trial_count = 60, 2000, 400
    planted = 3

    def population(rows: int) -> np.ndarray:
        scores = rng.normal(0.0, 1.0, (rows, count))
        scores[:, planted] += 1.5
        return scores

    background = population(background_count)                 # (B, N)
    rows = np.stack([standardize(row.astype(np.float32)).astype(np.float64)
                     for row in background])
    common, spread = spread_tables(rows)
    fresh = population(trial_count)
    spread_rank = _mean_rank_of(planted, _mean_spread(common, spread), fresh)
    twice_common = background.mean(axis=0).astype(np.float32)
    twice_rank = _mean_rank_of(planted, _twice_raw(twice_common), fresh)
    mean_rank = _mean_rank_of(planted, _mean_only(common), fresh)
    # The standard error of a mean of 400 ranks with an equal spread is 0.014.
    assert spread_rank == pytest.approx(0.5, abs=0.06)
    assert mean_rank == pytest.approx(0.5, abs=0.06)
    # The default rule keeps the constant one time: about 0.69 here.
    assert twice_rank > 0.62


def test_an_image_with_a_larger_spread_gets_no_advantage_at_the_top() -> None:
    # Two images with the same mean and a different spread: the wide
    # image gets the top positions more frequently with the default
    # rule. The division by the commonness spread removes that.
    rng = np.random.default_rng(11)
    count, background_count, trial_count = 50, 3000, 600
    wide_image = 5

    def population(rows: int) -> np.ndarray:
        scores = rng.normal(0.0, 1.0, (rows, count))
        scores[:, wide_image] *= 3.0
        return scores

    background = population(background_count)
    rows = np.stack([standardize(row.astype(np.float32)).astype(np.float64)
                     for row in background])
    table = _mean_spread(*spread_tables(rows))
    fresh = population(trial_count)
    top = 0
    for raw in fresh:
        corrected = commonness_correct(raw.astype(np.float32), table)
        top += int(np.argmax(corrected) == wide_image)
    # Equal share is 600 / 50 = 12 top positions. With no division the
    # wide image gets about a third of them.
    assert top < 40
    mean_only = _mean_only(table.commonness)
    top_mean_only = sum(
        int(np.argmax(commonness_correct(raw.astype(np.float32),
                                         mean_only)) == wide_image)
        for raw in fresh)
    # The mean-only rule keeps the advantage of the wide image: the
    # measurement of spec CC1 section 12.9 reads this cost.
    assert top_mean_only > 100


def test_spread_tables_give_the_mean_and_the_population_deviation() -> None:
    rows = np.asarray([[0.0, 1.0, -1.0], [2.0, 1.5, 1.0], [1.0, 2.0, 0.0]])
    common, spread = spread_tables(rows)
    assert common == pytest.approx(rows.mean(axis=0))
    assert spread == pytest.approx(rows.std(axis=0, ddof=0))
    assert common.dtype == np.float32 and spread.dtype == np.float32


def test_a_spread_of_zero_stops_the_build() -> None:
    rows = np.asarray([[0.0, 1.0, 0.5], [2.0, 1.0, -0.5]])
    with pytest.raises(ValueError, match="spread of zero"):
        spread_tables(rows)


def test_spread_tables_refuse_bad_input() -> None:
    with pytest.raises(ValueError, match="shape"):
        spread_tables(np.zeros(3))
    with pytest.raises(ValueError, match="float64"):
        spread_tables(np.ones((2, 3), dtype=np.float32))
    with pytest.raises(ValueError, match="non-finite"):
        spread_tables(np.asarray([[0.0, np.nan], [1.0, 2.0]]))


def test_the_two_rules_refuse_the_tables_of_the_other() -> None:
    raw = np.asarray([1.0, 2.0, 3.0], dtype=np.float32)
    ones = np.ones(3, dtype=np.float32)
    with pytest.raises(ValueError, match="no commonness spread"):
        commonness_correct(raw, CommonnessTable(
            rule="twice-raw-v1", commonness=ones, spread=ones))
    with pytest.raises(ValueError, match="needs a commonness spread"):
        commonness_correct(raw, _mean_spread(ones, None))
    with pytest.raises(ValueError, match="not above zero"):
        commonness_correct(raw, _mean_spread(
            ones, np.asarray([1.0, 0.0, 1.0], dtype=np.float32)))
    with pytest.raises(ValueError, match="no commonness spread"):
        commonness_correct(raw, CommonnessTable(
            rule="image-mean-v1", commonness=ones, spread=ones))
    with pytest.raises(ValueError, match="unknown correction rule"):
        commonness_correct(raw, CommonnessTable(
            rule="no-such-rule", commonness=ones, spread=None))


def test_standardizing_keeps_the_ranking() -> None:
    for seed in SEEDS:
        scores = np.random.default_rng(seed).normal(
            5.0, 3.0, 40).astype(np.float32)
        assert _ranking(standardize(scores)) == _ranking(scores)


def test_a_constant_shift_keeps_the_ranking() -> None:
    for seed in SEEDS:
        scores = np.random.default_rng(seed).normal(
            0.0, 1.0, 40).astype(np.float32)
        shifted = (scores + np.float32(7.5)).astype(np.float32)
        assert _ranking(shifted) == _ranking(scores)
        assert _ranking(standardize(shifted)) == _ranking(scores)


def test_standardize_output_has_mean_zero_and_deviation_one() -> None:
    scores = np.asarray([1.0, 2.0, 3.0, 4.0], dtype=np.float32)
    standardized = standardize(scores)
    assert float(standardized.mean()) == pytest.approx(0.0, abs=1e-6)
    assert float(standardized.std(ddof=0)) == pytest.approx(1.0, rel=1e-5)


def test_zero_deviation_raises() -> None:
    scores = np.full(5, 2.5, dtype=np.float32)
    with pytest.raises(ValueError, match="standard deviation is zero"):
        standardize(scores)


def test_length_mismatch_raises() -> None:
    raw = np.zeros(3, dtype=np.float32)
    with pytest.raises(ValueError, match="length mismatch"):
        commonness_correct(raw, _twice_raw(np.zeros(4, dtype=np.float32)))
    with pytest.raises(ValueError, match="length mismatch"):
        commonness_correct(np.arange(3, dtype=np.float32), _mean_spread(
            np.zeros(4, dtype=np.float32), np.ones(4, dtype=np.float32)))


def test_wrong_dtype_raises() -> None:
    with pytest.raises(ValueError, match="float32"):
        standardize(np.zeros(3, dtype=np.float64))


def test_a_non_finite_value_raises() -> None:
    poisoned = np.asarray([1.0, float("nan"), 2.0], dtype=np.float32)
    zeros = np.zeros(3, dtype=np.float32)
    with pytest.raises(ValueError, match="non-finite"):
        standardize(poisoned)
    with pytest.raises(ValueError, match="non-finite"):
        commonness_correct(poisoned, _twice_raw(zeros))
    with pytest.raises(ValueError, match="non-finite"):
        commonness_correct(zeros, _twice_raw(poisoned))
    with pytest.raises(ValueError, match="non-finite"):
        commonness_correct(np.arange(3, dtype=np.float32),
                           _mean_spread(zeros, poisoned))
