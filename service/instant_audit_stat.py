"""The statistics of the instant audit (spec IA1 sections 3 and 5.3).

Spec: docs/specs/instant-audit.md. Pure functions: sequences of stored
trial scores in, numbers out. No file, no clock, no store, and no
target here. The shell (instant_audit.py) reads the store.

Analysis data. Each function describes the stored trial scores against
chance (architecture section 16). Not one of them gives a verdict, and
not one of them has a cutoff score (rule I2).
"""

import math
from collections.abc import Sequence
from typing import NamedTuple

import numpy as np

# With no information a trial score has an equal chance of each value
# from 0 to 1 (architecture section 16): the mean and the variance of
# that chance.
CHANCE_MEAN = 0.5
CHANCE_VARIANCE = 1.0 / 12.0

# The terms of the significance series: the count of validation/v2.py.
_KOLMOGOROV_TERMS = 100


class MeanLine(NamedTuple):
    """The mean of some trial scores against chance (spec section 3.1).

    distance is the number of standard errors between the mean and
    0.5. It is a description, not a test.
    """

    count: int
    mean: float
    standard_error: float
    distance: float


class OwnerLine(NamedTuple):
    """One row of the owner table (spec section 3.6)."""

    owner: str
    line: MeanLine


def mean_line(scores: Sequence[float]) -> MeanLine:
    """The count, the mean, the standard error, and the distance.

    scores holds one trial score for each trial, each from 0 to 1. The
    standard error is that of chance, the square root of 1 / (12 n).
    An empty sequence stops with ValueError: it has no mean.
    """
    count = len(scores)
    if count == 0:
        raise ValueError("no scores")
    mean = math.fsum(scores) / count
    standard_error = math.sqrt(CHANCE_VARIANCE / count)
    return MeanLine(count=count, mean=mean, standard_error=standard_error,
                    distance=(mean - CHANCE_MEAN) / standard_error)


def bin_counts(scores: Sequence[float], bins: int) -> tuple[int, ...]:
    """The count of scores in each of `bins` equal intervals of [0, 1].

    Interval k holds the scores from k / bins to below (k + 1) / bins,
    and the last interval also holds 1.0. The answer has `bins` counts
    that sum to the count of scores. A score that is not from 0 to 1
    stops with ValueError: it is not a trial score.
    """
    if bins < 1:
        raise ValueError("bins must be positive")
    counts = [0] * bins
    for score in scores:
        if not 0.0 <= score <= 1.0:
            raise ValueError(f"not a trial score: {score!r}")
        counts[min(int(score * bins), bins - 1)] += 1
    return tuple(counts)


def ks_statistic(scores: Sequence[float]) -> float:
    """The two-sided Kolmogorov-Smirnov statistic against chance.

    D = max across sorted values u_(i) of max(i/n - u_(i),
    u_(i) - (i-1)/n): the formula of validation/v2.py. This module has
    its own copy, because a module that reads the trials of the players
    does not import the fit side (spec section 13, rule I6). A unit
    test holds the two equal.
    """
    if len(scores) == 0:
        raise ValueError("no scores")
    ordered = np.sort(np.asarray(scores, dtype=np.float64))   # (n,)
    count = ordered.shape[0]
    positions = np.arange(1, count + 1, dtype=np.float64)     # (n,)
    above = positions / count - ordered
    below = ordered - (positions - 1.0) / count
    return float(np.maximum(above, below).max())


def ks_significance(statistic: float, count: int) -> float:
    """The asymptotic significance value of the statistic.

    Q(lambda) = 2 * sum for k >= 1 of (-1)^(k-1) exp(-2 k^2 lambda^2)
    at lambda = sqrt(n) * D, in the limits 0 and 1: the formula of
    validation/v2.py, with a unit test that holds the two equal.
    """
    if count < 1:
        raise ValueError("count must be positive")
    lam = math.sqrt(count) * statistic
    if lam == 0.0:
        return 1.0
    total = 0.0
    for k in range(1, _KOLMOGOROV_TERMS + 1):
        total += (-1.0) ** (k - 1) * math.exp(-2.0 * k * k * lam * lam)
    return min(1.0, max(0.0, 2.0 * total))


def _mean_ranks(values: Sequence[float]) -> np.ndarray:
    """The rank of each value from 1, with the mean rank on equal values."""
    array = np.asarray(values, dtype=np.float64)              # (n,)
    _, inverse, counts = np.unique(array, return_inverse=True,
                                   return_counts=True)
    ends = np.cumsum(counts)                                  # (u,)
    # The equal values of one group have the ranks end - count + 1 to
    # end, and their mean is end - (count - 1) / 2.
    ranks = (ends - (counts - 1) / 2.0)[inverse]              # (n,)
    return ranks


def rank_correlation(first: Sequence[float],
                     second: Sequence[float]) -> float | None:
    """The rank correlation of two sequences of one length, or None.

    Mean ranks on equal values, as the function of validation/v5.py: a
    unit test holds the two equal. A constant sequence, or a sequence
    with fewer than two values, has no rank correlation, and the answer
    is None.
    """
    if len(first) != len(second):
        raise ValueError("the two sequences do not have one length")
    if len(first) < 2:
        return None
    a = _mean_ranks(first)
    b = _mean_ranks(second)
    a = a - a.mean()
    b = b - b.mean()
    scale = float(np.sqrt((a * a).sum() * (b * b).sum()))
    if scale == 0.0:
        return None
    return float((a * b).sum() / scale)


def target_counts(targets: Sequence[str]) -> tuple[int, int]:
    """The count of different targets, and the most trials with one.

    targets holds the target of each settled trial. The answer holds
    two counts and no target. An empty sequence gives (0, 0).
    """
    seen: dict[str, int] = {}
    for target in targets:
        seen[target] = seen.get(target, 0) + 1
    return len(seen), max(seen.values(), default=0)


def owner_table(owners: Sequence[str], scores: Sequence[float],
                floor: int) -> tuple[OwnerLine, ...]:
    """The mean line of each owner with `floor` or more trials.

    owners and scores have one entry for each trial. The rows are in
    the sequence of the count, largest first, then of the owner. The
    sequence is not a sequence by score, and the table has no mark.
    """
    if len(owners) != len(scores):
        raise ValueError("the owners and the scores do not have one length")
    grouped: dict[str, list[float]] = {}
    for owner, score in zip(owners, scores):
        grouped.setdefault(owner, []).append(score)
    rows = [OwnerLine(owner=owner, line=mean_line(values))
            for owner, values in grouped.items() if len(values) >= floor]
    return tuple(sorted(rows, key=lambda row: (-row.line.count, row.owner)))


def nearest(vectors: np.ndarray, named: int,
            count: int) -> tuple[tuple[int, float], ...]:
    """The rows nearest to the named row, with their similarity.

    vectors has the shape (n, d) with unit-norm rows. The similarity of
    two rows is the cosine of the angle between them. The answer holds
    the row number and the similarity of the first `count` rows in the
    sequence of the similarity, largest first, and equal values keep
    the sequence of the rows. The named row is not in the answer. The
    similarity gives the sequence alone: no value of it is a limit.
    """
    if vectors.ndim != 2:
        raise ValueError("vectors must have the shape (n, d)")
    if not 0 <= named < vectors.shape[0]:
        raise ValueError("the named row is not a row of vectors")
    if count < 0:
        raise ValueError("count must not be negative")
    similarity = vectors.astype(np.float64) @ vectors[named].astype(
        np.float64)                                           # (n,)
    order = [int(row) for row in np.argsort(-similarity, kind="stable")
             if int(row) != named]
    return tuple((row, float(similarity[row])) for row in order[:count])
