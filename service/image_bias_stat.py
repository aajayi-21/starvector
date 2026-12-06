"""The image bias statistic of spec IB1: pure functions on arrays.

Spec: docs/specs/image-bias.md section 3. Analysis data alone: no
scoring, fit, pool, or commonness code reads this module or its
output (section 7 of that spec). The functions read arrays and give
arrays. They read no file, no clock, and no configuration.

The candidate score is the corrected score of spec AG1 section 3 with
a candidate image in the position of the target. This module
calculates it pair by pair, as the definition of architecture section
16 reads, and the tests hold it equal to core.ranking. Layer 8 does
not change for it (decision D2).
"""

from collections.abc import Sequence

import numpy as np
from numpy.typing import NDArray

BoolArray = NDArray[np.bool_]
IntArray = NDArray[np.int64]
FloatArray = NDArray[np.float64]
# The fused, standardized, or raw scores of one send, shape (N,).
SurfaceScores = NDArray[np.floating]

# The rows of the sums of one owner, each of shape (N,): the counted
# cells, the sum of the candidate score minus 0.5, the sum of its
# square, the sum of the surface score, and the cells in the first
# positions.
PART_ROWS = ("count", "sum", "sum_squares", "value_sum", "top_count")

# The rows of the statistics array: the part rows summed across the
# owners, then the three owner sums of the grouped standard error and
# the count of owners with a counted cell.
STATISTICS = (*PART_ROWS, "owner_square", "owner_cross",
              "owner_count_square", "owners")

# The columns that bias_table gives, each of shape (N,).
COLUMNS = ("count", "bias", "se_null", "se_send", "se_owner", "owners",
           "top_count", "top_share", "mean_value")


def group_decoys(group_ids: Sequence[str]) -> BoolArray:
    """The decoys of each candidate, shape (N, N).

    Row t marks the decoys of candidate t: the pool minus the
    near-duplicate group of t, as core.ranking.decoy_set gives for the
    target t. The memory is N squared bytes.
    """
    groups = np.asarray(group_ids)
    if groups.ndim != 1 or groups.shape[0] < 1:
        raise ValueError("group_ids must be a sequence of one group "
                         "identifier for each pool image")
    decoys = groups[None, :] != groups[:, None]              # (N, N)
    if not decoys.any(axis=1).all():
        raise ValueError("a candidate has an empty decoy set")
    return decoys


def candidate_counts(scores: SurfaceScores,
                     decoys: BoolArray) -> tuple[IntArray, IntArray]:
    """The beaten and the tied decoys at each candidate, shapes (N,).

    beaten[t] counts the decoys of t with a score below the score of
    t, and tied[t] the decoys of t with a score equal to it. The
    scores are compared in their own dtype, as Layer 8 compares them.
    """
    count = decoys.shape[0]
    if decoys.shape != (count, count):
        raise ValueError(f"decoys must be square, got {decoys.shape}")
    if scores.shape != (count,):
        raise ValueError(
            f"scores must have shape ({count},), got {scores.shape}")
    if not np.all(np.isfinite(scores)):
        raise ValueError("scores must be finite")
    at_candidate = scores[:, None]                           # (N, 1)
    at_decoy = scores[None, :]                               # (1, N)
    beaten = ((at_decoy < at_candidate) & decoys).sum(axis=1)   # (N,)
    tied = ((at_decoy == at_candidate) & decoys).sum(axis=1)    # (N,)
    return beaten.astype(np.int64), tied.astype(np.int64)


def candidate_scores(beaten: IntArray, tied: IntArray,
                     decoy_counts: IntArray) -> FloatArray:
    """The corrected score at each candidate, shape (N,).

    (beaten + 0.5 tied + 0.5) / (D + 1), the formula of
    core.aggregate.corrected_score, with D the decoy count of each
    candidate.
    """
    return (beaten + 0.5 * tied + 0.5) / (decoy_counts + 1.0)


def counted_cells(group_ids: Sequence[str],
                  target_position: int) -> BoolArray:
    """The candidates that one send counts for, shape (N,).

    A candidate in the near-duplicate group of the target of the send
    is not counted (decision D3): a connection of the send with its
    own target does not enter the image bias.
    """
    groups = np.asarray(group_ids)
    if not 0 <= target_position < groups.shape[0]:
        raise ValueError(
            f"target position {target_position} is not in the pool of "
            f"{groups.shape[0]} images")
    return groups != groups[target_position]


def top_places(scores: SurfaceScores, top_count: int) -> BoolArray:
    """The images in the first top_count positions of one send, (N,).

    The rule of harness V5: a stable sort of the negative scores, and
    the first top_count entries.
    """
    if not 1 <= top_count <= scores.shape[0]:
        raise ValueError(
            f"top_count must be from 1 to {scores.shape[0]}, got "
            f"{top_count}")
    first = np.argsort(-scores, kind="stable")[:top_count]
    places = np.zeros(scores.shape[0], dtype=np.bool_)
    places[first] = True
    return places


def send_part(scores: SurfaceScores, decoys: BoolArray,
              counted: BoolArray, top_count: int) -> FloatArray:
    """The part rows of one send on one surface, shape (5, N).

    The rows follow PART_ROWS. A cell that is not counted adds zero to
    each row. The parts of the sends of one owner add to the part of
    that owner.
    """
    beaten, tied = candidate_counts(scores, decoys)
    centered = candidate_scores(beaten, tied, decoys.sum(axis=1)) - 0.5
    weight = counted.astype(np.float64)                      # (N,)
    return np.stack([
        weight,
        weight * centered,
        weight * centered * centered,
        weight * scores.astype(np.float64),
        weight * top_places(scores, top_count),
    ])                                                       # (5, N)


def owner_statistics(part: FloatArray) -> FloatArray:
    """The statistics rows of one owner, shape (9, N).

    part is the sum of the send parts of the owner, shape (5, N). The
    rows follow STATISTICS. The statistics of two sets of owners with
    no shared owner add.
    """
    if part.ndim != 2 or part.shape[0] != len(PART_ROWS):
        raise ValueError(
            f"part must have shape ({len(PART_ROWS)}, N), got {part.shape}")
    count, total = part[0], part[1]
    return np.concatenate([
        part,
        np.stack([total * total, total * count, count * count,
                  (count > 0).astype(np.float64)]),
    ])                                                       # (9, N)


def _root(values: FloatArray) -> FloatArray:
    """The square root, with a negative value of the rounding as zero."""
    return np.sqrt(np.maximum(values, 0.0))


def bias_table(statistics: FloatArray, decoy_counts: IntArray,
               top_count: int) -> dict[str, FloatArray]:
    """The columns of spec IB1 section 3 for one surface, each (N,).

    statistics has shape (9, N) with the rows of STATISTICS. The
    output has the keys of COLUMNS. A column with no value for an
    image holds NaN there: the image bias with no counted cell, se_send
    below two counted cells, and se_owner below two owners. top_share
    is the equal share of the first positions, top_count n / N.
    """
    if statistics.ndim != 2 or statistics.shape[0] != len(STATISTICS):
        raise ValueError(
            f"statistics must have shape ({len(STATISTICS)}, N), got "
            f"{statistics.shape}")
    rows = dict(zip(STATISTICS, statistics, strict=True))
    count = rows["count"]                                    # (N,)
    pool_count = count.shape[0]
    if decoy_counts.shape != (pool_count,):
        raise ValueError(
            f"decoy_counts must have shape ({pool_count},), got "
            f"{decoy_counts.shape}")
    some = count > 0
    safe = np.where(some, count, 1.0)
    bias = np.where(some, rows["sum"] / safe, np.nan)
    mean_value = np.where(some, rows["value_sum"] / safe, np.nan)

    positions = decoy_counts + 1.0
    se_null = np.where(
        some, _root((1.0 - positions ** -2.0) / (12.0 * safe)), np.nan)

    many = count > 1
    spread = (rows["sum_squares"] - safe * np.where(some, bias, 0.0) ** 2) \
        / np.where(many, count - 1.0, 1.0)
    se_send = np.where(many, _root(spread / safe), np.nan)

    centered = np.where(some, bias, 0.0)
    between = rows["owner_square"] - 2.0 * centered * rows["owner_cross"] \
        + centered ** 2 * rows["owner_count_square"]
    se_owner = np.where(rows["owners"] > 1, _root(between) / safe, np.nan)

    return {
        "count": count,
        "bias": bias,
        "se_null": se_null,
        "se_send": se_send,
        "se_owner": se_owner,
        "owners": rows["owners"],
        "top_count": rows["top_count"],
        "top_share": top_count * count / pool_count,
        "mean_value": mean_value,
    }


def variance_summary(bias: FloatArray,
                     se_null: FloatArray) -> tuple[float, float] | None:
    """The variance of the image bias across the pool, and its null value.

    The first number is the variance of the image bias across the
    images that have one. The second is the mean of the squared
    se_null of those images: the variance that sends with no connection
    to the pool give. None when no image has an image bias. A
    description, not a test.
    """
    known = np.isfinite(bias)
    if not known.any():
        return None
    return float(np.var(bias[known])), float(np.mean(se_null[known] ** 2))
