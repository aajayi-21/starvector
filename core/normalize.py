"""Layer 5 normalization: commonness correction, then standardizing.

Implements docs/ARCHITECTURE.md section 13 through
docs/specs/scoring-path.md section 10 and docs/specs/commonness-correction.md
section 4. Runs for each channel alone (R13) — nothing here knows a
channel name. Correction changes the ranking. Standardizing does not
(Rule 2).
"""

import numpy as np
from numpy.typing import NDArray

from core.types import CommonnessTable, PoolScores

# The standardized scores of the background set for one channel: one
# row for each background submission, shape (B, N), float64.
StandardizedRows = NDArray[np.float64]


def _checked_scores(scores: PoolScores, name: str) -> None:
    if scores.ndim != 1:
        raise ValueError(f"{name} must be 1-D, got shape {scores.shape}")
    if scores.dtype != np.float32:
        raise ValueError(f"{name} must be float32, got {scores.dtype}")
    if not np.isfinite(scores).all():
        # NaN clears == and < comparisons without a signal, and a
        # NaN-fed rank is a plausible number that is incorrect (R14).
        raise ValueError(f"{name} holds a non-finite value")


def _checked_length(raw: PoolScores, table: PoolScores, name: str) -> None:
    if raw.shape != table.shape:
        raise ValueError(
            f"length mismatch: raw {raw.shape} against {name} "
            f"{table.shape}")


def commonness_correct(raw: PoolScores, table: CommonnessTable) -> PoolScores:
    """Remove the baseline appeal of each image (architecture section 13).

    raw has length N, and table holds the commonness tables of the same
    channel, length N. The rule of the table selects the correction:

    - "twice-raw-v1": corrected = 2 * raw - commonness.
    - "image-mean-spread-v1": corrected = (z - commonness) / spread,
      with z the standardized raw score (spec CC1 section 4).
    - "image-mean-v1": corrected = z - commonness (spec CC1 section
      12.9).

    The result has length N, float32. The rules give different
    rankings. Thus the rule is part of the commonness configuration
    hash and of the scoring configuration hash.
    """
    _checked_scores(raw, "raw")
    match table.rule:
        case "twice-raw-v1":
            return _twice_raw(raw, table)
        case "image-mean-spread-v1":
            return _image_mean_spread(raw, table)
        case "image-mean-v1":
            return _image_mean(raw, table)
        case _:
            raise ValueError(f"unknown correction rule: {table.rule!r}")


def _twice_raw(raw: PoolScores, table: CommonnessTable) -> PoolScores:
    """2 * raw - commonness, in float64, given as float32."""
    if table.spread is not None:
        raise ValueError("a twice-raw-v1 table holds no commonness spread")
    _checked_scores(table.commonness, "commonness")
    _checked_length(raw, table.commonness, "commonness")
    corrected = 2.0 * raw.astype(np.float64) - table.commonness   # (N,)
    return corrected.astype(np.float32)


def _image_mean_spread(raw: PoolScores,
                       table: CommonnessTable) -> PoolScores:
    """(standardize(raw) - commonness) / spread, given as float32.

    The submission is standardized first: the commonness score and the
    commonness spread of an image are statistics of standardized
    scores, thus the raw scores of the submission go to that scale
    before the image tables apply. That rescale comes before an
    image-dependent step, thus it changes the ranking, and the change
    is a part of the method (spec CC1 section 4).
    """
    if table.spread is None:
        raise ValueError(
            "an image-mean-spread-v1 table needs a commonness spread")
    _checked_scores(table.commonness, "commonness")
    _checked_scores(table.spread, "spread")
    _checked_length(raw, table.commonness, "commonness")
    _checked_length(raw, table.spread, "spread")
    if not (table.spread > 0.0).all():
        raise ValueError("the commonness spread holds a value that is not "
                         "above zero")
    z = standardize(raw).astype(np.float64)                       # (N,)
    corrected = (z - table.commonness) / table.spread             # (N,)
    return corrected.astype(np.float32)


def _image_mean(raw: PoolScores, table: CommonnessTable) -> PoolScores:
    """standardize(raw) - commonness, given as float32.

    The commonness score is the mean of the standardized score, thus the
    submission goes to that scale first, as in _image_mean_spread. With
    no division, an image with a large commonness spread keeps it: this
    rule removes the mean of each image alone.
    """
    if table.spread is not None:
        raise ValueError("an image-mean-v1 table holds no commonness spread")
    _checked_scores(table.commonness, "commonness")
    _checked_length(raw, table.commonness, "commonness")
    z = standardize(raw).astype(np.float64)                       # (N,)
    corrected = z - table.commonness                              # (N,)
    return corrected.astype(np.float32)


def spread_tables(rows: StandardizedRows) -> tuple[PoolScores, PoolScores]:
    """The commonness score and the commonness spread of each image.

    rows holds the standardized scores of the background submissions of
    one channel, shape (B, N), float64, one row for each background
    submission. The answer is the mean and the population standard
    deviation (ddof 0) of each column, two arrays of shape (N,),
    float32 (spec CC1 section 4).

    The population standard deviation agrees with standardize. A spread of zero
    means that the background gave one image the same standardized
    score each time: the division has no value, thus it raises. A
    default spread makes plausible numbers that are incorrect (R14).
    """
    if rows.ndim != 2 or rows.shape[0] < 1 or rows.shape[1] < 1:
        raise ValueError(f"rows must have shape (B, N), got {rows.shape}")
    if rows.dtype != np.float64:
        raise ValueError(f"rows must be float64, got {rows.dtype}")
    if not np.isfinite(rows).all():
        raise ValueError("rows hold a non-finite value")
    mean = rows.mean(axis=0)                                      # (N,)
    spread = rows.std(axis=0, ddof=0)                             # (N,)
    if not (spread > 0.0).all():
        zero = int((spread <= 0.0).sum())
        raise ValueError(
            f"{zero} image(s) have a commonness spread of zero across the "
            "background set: the correction has no value for them")
    return mean.astype(np.float32), spread.astype(np.float32)


def standardize(scores: PoolScores) -> PoolScores:
    """Rescale to average 0 and standard deviation 1 across the pool.

    Architecture section 13.3. Population standard deviation (ddof 0),
    accumulated in float64 in a fixed sequence. A deviation of zero
    means the channel gave each image an equal score — degenerate, and
    a silent zero makes plausible numbers that are incorrect (R14) —
    thus it raises.
    """
    _checked_scores(scores, "scores")
    wide = scores.astype(np.float64)
    average = wide.mean()
    deviation = wide.std(ddof=0)
    if deviation == 0.0:
        raise ValueError(
            "standard deviation is zero: the channel gave each image an "
            "equal score")
    return ((wide - average) / deviation).astype(np.float32)   # (N,)
