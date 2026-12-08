"""The image rank deviation of harness V5 (spec CC1 section 3, ruling O2).

Pure functions on arrays. For each submission of the null set, each pool
image gets its candidate score: the corrected score of spec AG1 section
3 with that image in the position of the target. The statistic is the
standard deviation across the pool of the mean candidate score of each
image. With no image bias each mean is 0.5, and the deviation is near
the value of chance that chance_deviation gives. The functions read no
file, no clock, and no configuration.

The candidate score is the definition of spec IB1 section 3.1. Spec IB1
keeps its own module for analysis data alone, thus this module holds a
copy of the formula, and its tests hold it equal to core.ranking.
"""

from collections.abc import Sequence

import numpy as np
from numpy.typing import NDArray

BoolArray = NDArray[np.bool_]
FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]

# The pass line of ruling O2 (owner, 2026-12-08): the deviation of each
# mode of the null set is at most this value.
DEVIATION_LINE = 0.10


def decoy_rows(group_ids: Sequence[str]) -> BoolArray:
    """The decoys of each candidate, shape (N, N).

    Row t marks the pool minus the near-duplicate group of image t, as
    core.ranking.decoy_set gives for the target t.
    """
    groups = np.asarray(group_ids)
    if groups.ndim != 1 or groups.shape[0] < 2:
        raise ValueError("group_ids must hold a group for each pool image")
    decoys = groups[None, :] != groups[:, None]              # (N, N)
    if not decoys.any(axis=1).all():
        raise ValueError("a candidate has an empty decoy set")
    return decoys


def candidate_scores(scores: NDArray[np.floating],
                     decoys: BoolArray) -> FloatArray:
    """The candidate score of each pool image for one submission, (N,).

    scores holds the fused score of each pool image, shape (N,). The
    scores are compared in their own dtype, as Layer 8 compares them.
    The answer is (beaten + 0.5 tied + 0.5) / (D + 1) at each image.
    """
    count = decoys.shape[0]
    if decoys.shape != (count, count):
        raise ValueError(f"decoys must be square, got {decoys.shape}")
    if scores.shape != (count,):
        raise ValueError(
            f"scores must have shape ({count},), got {scores.shape}")
    if not np.isfinite(scores).all():
        raise ValueError("scores must be finite")
    at_candidate = scores[:, None]                           # (N, 1)
    at_decoy = scores[None, :]                               # (1, N)
    beaten = ((at_decoy < at_candidate) & decoys).sum(axis=1)    # (N,)
    tied = ((at_decoy == at_candidate) & decoys).sum(axis=1)     # (N,)
    decoy_count = decoys.sum(axis=1)                             # (N,)
    return (beaten + 0.5 * tied + 0.5) / (decoy_count + 1.0)


def rank_deviation(mean_scores: FloatArray) -> float:
    """The population standard deviation of the mean candidate scores."""
    if mean_scores.ndim != 1 or mean_scores.shape[0] < 2:
        raise ValueError("mean_scores must hold a value for each pool image")
    return float(np.std(mean_scores, ddof=0))


def chance_deviation(decoys: BoolArray, submission_count: int) -> float:
    """The deviation with no image bias, for submission_count submissions.

    With no bias a candidate score is one of D + 1 equal-chance centers
    of the unit interval, with variance (1 - (D + 1)^-2) / 12. The mean
    of n of them has that variance divided by n (spec IB1 se_null). The
    answer is the root of the mean of those variances across the pool.
    """
    if submission_count < 1:
        raise ValueError("submission_count must be 1 or more")
    sides = decoys.sum(axis=1).astype(np.float64) + 1.0          # (N,)
    variance = (1.0 - sides ** -2.0) / (12.0 * submission_count)  # (N,)
    return float(np.sqrt(variance.mean()))
