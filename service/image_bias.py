"""The image bias command of spec IB1: settled sends in, one table out.

Spec: docs/specs/image-bias.md. This module is the shell of the
analysis. It reads the trial store, scores each settled send again
through the scoring path with no network, gives the pool scores to
the pure statistic (image_bias_stat.py), and writes the table below
data/image-bias/.

Analysis data. No scoring, fit, pool, or commonness code reads this
module or its output. A result read from the table is not evidence
until a spec fixes the test before the data is read (rule I6). The
target of a send enters here after the pool scores of that send are
complete (rule I1), and the command reads revealed days and settled
instant trials alone (rule I7). The table holds each image identifier
of the pool, thus it stays in the data directory and no line that
the command prints holds one (spec R1 section 7).

Spec CC2 section 3 adds two procedures. A send of an earlier scoring
configuration reads with its adjacent row of the wired configuration,
thus the table stays available after a switch. With the candidate flag
the command scores each send of the wired preparation with a
configuration that has no row in the store, reads no row, and makes no
self-check.
"""

import argparse
import itertools
import os
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import NamedTuple

import numpy as np

from core.aggregate import corrected_score
from core.canonical import (JsonValue, canonical_json, quantize_measured,
                            sha256_hex)
from core.fusion import fuse
from core.intake import validate_submission
from pipeline.config import ConfigError, ScoringConfig, load_scoring_config
from pipeline.score import (channel_scores, encode_submission,
                            standardized_channels)
from pool.artifacts import write_json_pretty, write_jsonl
from pool.preparation.manifest import save_npy_atomic
from providers.cache_only import (PLACEHOLDER_KEY, CacheOnlyTransport,
                                  ProviderCacheMiss)
from service import active_rows, instant_store, scoring, store
from service import image_bias_stat as stat
from service.config import (ServiceConfig, ServiceConfigError,
                            load_service_config)
from validation import harness

JOB = "image-bias"
# A change of a definition of spec IB1 section 3 moves this number, and
# with it the hash of the artifact directory (rule I4).
JOB_VERSION = 1

# The count of first positions: the ten of harness V5 (architecture
# section 23, validation/v5.py). Decision D3.
TOP_COUNT = 10
# The multiple of the equal share that harness V5 counts images above
# (spec P4 decision D9). It is in meta.json alone, as a description.
TAIL_MULTIPLE = 3.0
# The day statuses that the command reads (decision D1).
DAY_STATUSES = ("revealed",)
# The rule of the counted cells (decision D3, spec section 3.2).
LEAVE_OUT = "target-near-duplicate-group"

DAILY = "daily"
INSTANT = "instant"
ALL = "all"
MODES = (DAILY, INSTANT)
SETS = (DAILY, INSTANT, ALL)

FUSED = "fused"
RAW_SUFFIX = "_raw"

# The row that gives the stored counts of a send (spec CC2 section 3).
PINNED = "pinned"
ADJACENT = "adjacent"
# A send that the candidate flag reads has no row.
CANDIDATE = "candidate"

# The provider keys that the command removes from its own environment
# before it wires a provider (spec section 5).
PROVIDER_KEY_NAMES = ("OPENROUTER_API_KEY", "VOYAGE_API_KEY")


class ImageBiasRefusal(ValueError):
    """The command stopped, and it wrote nothing."""


class StoredSend(NamedTuple):
    """One settled send, with the stored counts of its trial row.

    owner is the owner type, a colon, and the owner name: one key for
    the daily sends and the instant sends of one account. row names the
    row that gives counts: PINNED, ADJACENT, or CANDIDATE. counts holds
    the beaten, tied, and decoy counts of that row, and it is None for
    CANDIDATE.
    """

    mode: str
    date: str
    trial_id: str
    owner: str
    target_id: str
    record: JsonValue
    row: str
    counts: tuple[int, int, int] | None


class Collected(NamedTuple):
    """The sends that the wired configuration reads, and what it does not.

    day_targets holds the target of each day that was read, with or
    with no send. not_read holds the counts of spec section 4.
    """

    sends: tuple[StoredSend, ...]
    day_targets: tuple[str, ...]
    not_read: dict[str, JsonValue]


class ImageBiasResult(NamedTuple):
    """Where the artifact is, and the counts that the command prints."""

    directory: Path
    sends: dict[str, int]
    owners: dict[str, int]
    not_read: dict[str, JsonValue]
    compared: int
    cache_hits: int
    config_path: str
    candidate: bool
    rows: dict[str, int]
    sends_with_no_row: int


def surface_names(weights: Mapping[str, float]) -> tuple[str, ...]:
    """The surfaces of one scoring configuration, in the array sequence.

    The fused score, then the standardized score of each weighted
    channel, then the raw score of each weighted channel (decision D5).
    """
    channels = sorted(weights)
    return (FUSED, *channels, *(name + RAW_SUFFIX for name in channels))


def job_hash(scoring_hash: str, commonness_hash: str,
             surfaces: Sequence[str], candidate: bool = False) -> str:
    """The hash of what the command calculates (rule I4).

    The candidate key enters alone when it is set: each artifact
    directory of before spec CC2 keeps its key, and a candidate table
    does not go in the directory of a table with a self-check.
    """
    return sha256_hex(canonical_json({
        "job": JOB,
        "job_version": JOB_VERSION,
        "scoring_config_hash": scoring_hash,
        "commonness_config_hash": commonness_hash,
        "top_count": TOP_COUNT,
        "leave_out": LEAVE_OUT,
        "day_statuses": list(DAY_STATUSES),
        "surfaces": list(surfaces),
        **({"candidate": True} if candidate else {}),
    }))


def sends_digest(sends: Sequence[StoredSend]) -> str:
    """The digest of the sends that were read: mode, date, trial, target."""
    rows = sorted([send.mode, send.date, send.trial_id, send.target_id]
                  for send in sends)
    return sha256_hex(canonical_json(rows))


def artifact_dir(data_root: Path, index_id: str, job: str,
                 digest: str) -> Path:
    """The directory of one artifact (spec section 6)."""
    return data_root / JOB / index_id[:8] / job[:8] / digest[:8]


# ---- the wiring with no network (spec section 5) ----


def _cache_only_client(config: ScoringConfig):
    from providers.openrouter.client import (OpenRouterClient,
                                             OpenRouterClientConfig)

    section = config.providers.openrouter
    return OpenRouterClient(
        OpenRouterClientConfig(
            max_concurrency=section.max_concurrency,
            requests_per_second=section.requests_per_second,
            timeout_seconds=section.timeout_seconds,
            retry_limit=section.retry_limit),
        api_key=PLACEHOLDER_KEY, transport=CacheOnlyTransport())


def _cache_only_sketch_encoder(config: ScoringConfig, data_root: Path):
    slot = config.providers.sketch_encoder
    match slot.provider:
        case "openrouter":
            from providers.openrouter.embeddings import (
                EmbeddingSlotConfig, OpenRouterImageEncoder)

            return OpenRouterImageEncoder(
                EmbeddingSlotConfig(
                    slot="sketch_encoder",
                    model=slot.model
                    or config.providers.openrouter.default_model,
                    dimension=slot.dimension or 0,
                    encoding_format="float",
                    instruction=slot.instruction_template),
                _cache_only_client(config),
                data_root / "cache" / "openrouter")
        case "fake":
            # The fake encoder has no network.
            return harness.wire_sketch_encoder(config, data_root)
        case unknown:
            raise ImageBiasRefusal(
                f"the sketch_encoder provider {unknown!r} has no wiring "
                "with no network")


def _cache_only_text_encoder(config: ScoringConfig, data_root: Path):
    slot = config.providers.text_encoder
    match slot.provider:
        case "openrouter":
            from providers.openrouter.embeddings import (
                EmbeddingSlotConfig, OpenRouterTextEncoder)

            return OpenRouterTextEncoder(
                EmbeddingSlotConfig(
                    slot="text_encoder",
                    model=slot.model
                    or config.providers.openrouter.default_model,
                    dimension=slot.dimension or 0,
                    encoding_format="float"),
                _cache_only_client(config),
                data_root / "cache" / "openrouter")
        case "fake":
            return harness.wire_text_encoder(config, data_root)
        case unknown:
            raise ImageBiasRefusal(
                f"the text_encoder provider {unknown!r} has no wiring "
                "with no network")


def cache_only_providers(config: ScoringConfig,
                         data_root: Path) -> dict[str, object]:
    """The two encoder slots of config, wired to send nothing.

    An OpenRouter slot gets the encoder of the close with the same slot
    configuration and the same cache directory, on a client with the
    transport of providers/cache_only.py. A cache hit reads. A vector
    that is not in the cache raises ProviderCacheMiss. The config hash
    of each encoder must equal the slot hash of the scoring
    configuration: a difference means this wiring and the wiring of the
    close do not agree, and the command stops.
    """
    sketch = _cache_only_sketch_encoder(config, data_root)
    text = _cache_only_text_encoder(config, data_root)
    for name, encoder, expected in (
            ("sketch_encoder", sketch, harness.sketch_encoder_hash(config)),
            ("text_encoder", text, harness.text_encoder_hash(config))):
        if encoder.config_hash != expected:
            raise ImageBiasRefusal(
                f"the {name} slot wired with no network has the config "
                f"hash {encoder.config_hash[:8]}, and the scoring config "
                f"gives {expected[:8]}")
    return {"sketch_encoder": sketch, "text_encoder": text}


# ---- the sends (spec section 4) ----


def _in_dates(date: str, from_date: str | None, to_date: str | None) -> bool:
    return (from_date is None or date >= from_date) \
        and (to_date is None or date <= to_date)


def _counts_of(row: object, where: str) -> tuple[int, int, int]:
    """The beaten, tied, and decoy counts of one stored trial row."""
    if not isinstance(row, Mapping):
        raise store.StoreError(f"{where}: the trial row is not an object")
    values = []
    for name in ("beaten", "tied", "decoy_count"):
        value = row.get(name)
        if isinstance(value, bool) or not isinstance(value, int):
            raise store.StoreError(
                f"{where}: the trial row has no integer {name}")
        values.append(value)
    return values[0], values[1], values[2]


def _add(counts: dict[str, int], key: str) -> None:
    counts[key] = counts.get(key, 0) + 1


def _daily_row(root: Path, record: store.DayRecord, player: str,
               wired: scoring.WiredScoring, candidate: bool,
               ) -> tuple[str, tuple[int, int, int] | None] | None:
    """The row of one daily send, or None for a missing adjacent row.

    The pinned row of a day of the wired scoring hash is always there,
    thus a missing pinned row raises. The adjacent row of a day of a
    different scoring hash is there after a rescore with the wired
    configuration (spec CC2 section 3.1).
    """
    if candidate:
        return CANDIDATE, None
    path = active_rows.daily_row_path(root, record, player,
                                      wired.scoring_hash)
    row = store.read_json_or_none(path)
    pinned = record.scoring_config_hash == wired.scoring_hash
    if row is None:
        if pinned:
            raise store.StoreError(
                f"{path}: a revealed day has no stored trial row")
        return None
    return (PINNED if pinned else ADJACENT), _counts_of(row, str(path))


def _daily_sends(root: Path, wired: scoring.WiredScoring,
                 from_date: str | None, to_date: str | None,
                 candidate: bool,
                 ) -> tuple[list[StoredSend], list[str], dict[str, JsonValue]]:
    """The sends of the revealed days of the wired preparation.

    A day of the wired scoring hash reads with its pinned rows, and a
    day of a different scoring hash with the adjacent rows of the wired
    configuration. A day with a send that has no such row is counted
    and not read: the command reads a day in full or not at all. With
    candidate, each day reads with no row.
    """
    sends: list[StoredSend] = []
    day_targets: list[str] = []
    other_status = 0
    quarantined = 0
    days_with_a_missing_row = 0
    sends_with_no_row = 0
    other_preparation: dict[str, int] = {}
    for day in store.list_days(root):
        if not _in_dates(day, from_date, to_date):
            continue
        record = store.read_day_record(root, day)
        if record.status not in DAY_STATUSES:
            other_status += 1
            continue
        if record.preparation_version_id != wired.preparation_version_id:
            _add(other_preparation, record.preparation_version_id[:8])
            continue
        if record.target_id is None:
            raise store.StoreError(f"day {day} is revealed with no target")
        held = set(store.list_quarantined(root, day))
        day_sends: list[StoredSend] = []
        missing = 0
        for player in store.list_submissions(root, day):
            if player in held:
                # A send with a quarantine record has no trial row.
                quarantined += 1
                continue
            stored = store.read_json_or_none(
                store.submission_path(root, day, player))
            if stored is None or "record" not in stored:
                raise store.StoreError(
                    f"day {day}: the submission of {player} does not parse")
            found = _daily_row(root, record, player, wired, candidate)
            if found is None:
                missing += 1
                continue
            row, counts = found
            day_sends.append(StoredSend(
                mode=DAILY, date=day, trial_id=str(stored["trial_id"]),
                owner=f"account:{player}", target_id=record.target_id,
                record=stored["record"], row=row, counts=counts))
        if missing:
            days_with_a_missing_row += 1
            sends_with_no_row += missing
            continue
        day_targets.append(record.target_id)
        sends.extend(day_sends)
    return sends, day_targets, {
        "days_of_a_different_status": other_status,
        "days_of_a_different_preparation":
            dict(sorted(other_preparation.items())),
        "days_with_a_missing_row": days_with_a_missing_row,
        "daily_sends_with_no_row": sends_with_no_row,
        "daily_sends_with_a_quarantine_record": quarantined,
    }


def _instant_sends(root: Path, data_root: Path,
                   wired: scoring.WiredScoring,
                   from_date: str | None, to_date: str | None,
                   candidate: bool,
                   ) -> tuple[list[StoredSend], dict[str, JsonValue]]:
    """The settled instant sends of the wired preparation.

    A send of the wired scoring hash reads with its pinned row, and a
    send of a different scoring hash with its adjacent row below the
    data root. A send with no such row is counted and not read. With
    candidate, each send reads with no row.
    """
    sends: list[StoredSend] = []
    no_result = 0
    no_row = 0
    other_preparation: dict[str, int] = {}
    for date in instant_store.list_dates(root):
        if not _in_dates(date, from_date, to_date):
            continue
        for trial_id in instant_store.list_trials(root, date):
            send = instant_store.read_send_or_none(root, date, trial_id)
            if send is None:
                # A start with no send is not a send.
                continue
            result = instant_store.read_result_or_none(root, date, trial_id)
            if result is None:
                no_result += 1
                continue
            if send.preparation_version_id != wired.preparation_version_id:
                _add(other_preparation, send.preparation_version_id[:8])
                continue
            if candidate:
                row, counts = CANDIDATE, None
            elif send.scoring_config_hash == wired.scoring_hash:
                row, counts = PINNED, _counts_of(
                    result.row, f"instant trial {trial_id} of {date}")
            else:
                path = active_rows.instant_row_path(
                    data_root, wired.scoring_hash, date, trial_id)
                adjacent = store.read_json_or_none(path)
                if adjacent is None:
                    no_row += 1
                    continue
                row, counts = ADJACENT, _counts_of(adjacent, str(path))
            sends.append(StoredSend(
                mode=INSTANT, date=date, trial_id=trial_id,
                owner=f"{send.owner_kind}:{send.owner}",
                target_id=result.target_id, record=send.record,
                row=row, counts=counts))
    return sends, {
        "instant_sends_with_no_result": no_result,
        "instant_sends_of_a_different_preparation":
            dict(sorted(other_preparation.items())),
        "instant_sends_with_no_row": no_row,
    }


def collect_sends(root: Path, data_root: Path, wired: scoring.WiredScoring,
                  from_date: str | None = None,
                  to_date: str | None = None,
                  candidate: bool = False) -> Collected:
    """Each settled send of the wired preparation, and the counts of the others.

    Reads the store and the adjacent rows below the data root, and
    writes nothing. A day or a send of a different preparation is
    counted and not read: one artifact holds one preparation. A day or
    a send with no row of the wired configuration is counted and not
    read (spec CC2 section 3.1).
    """
    daily, day_targets, daily_not_read = _daily_sends(
        root, wired, from_date, to_date, candidate)
    instant, instant_not_read = _instant_sends(
        root, data_root, wired, from_date, to_date, candidate)
    return Collected(sends=(*daily, *instant),
                     day_targets=tuple(day_targets),
                     not_read={**daily_not_read, **instant_not_read})


# ---- the scores of one send ----


def send_surfaces(record: JsonValue,
                  wired: scoring.WiredScoring) -> dict[str, np.ndarray]:
    """The surfaces of one stored send, each of shape (N,), no target.

    The sequence of the close: validate, encode, the weighted active
    channels, fusion. A channel that the send does not activate has no
    surface. The raw surface of a channel is its score before the
    commonness correction.
    """
    context = wired.context
    submission = validate_submission(record, context.gates,
                                     context.render.canvas_px)
    encoded = encode_submission(submission, context.render, wired.encoders)
    standardized = standardized_channels(encoded, context)
    surfaces: dict[str, np.ndarray] = {
        FUSED: fuse(standardized, context.weights)}
    for name, scores in standardized.items():
        surfaces[name] = scores
        surfaces[name + RAW_SUFFIX] = channel_scores(
            name, encoded, context.index, context.outline, context.element,
            context.placement)
    return surfaces


class _Accumulated(NamedTuple):
    """The sums of one run. Arrays are indexed by the pool sequence."""

    sums: dict[str, np.ndarray]            # set -> (S, 9, N)
    target_sends: dict[str, np.ndarray]    # set -> (N,)
    target_totals: dict[str, np.ndarray]   # set -> (N,)
    owners: dict[str, int]
    compared: int
    misses: tuple[StoredSend, ...]


def _target_counts(fused: np.ndarray, decoys: np.ndarray,
                   position: int) -> tuple[int, int, int]:
    """The beaten, tied, and decoy counts of the target on the fused score."""
    beaten, tied = stat.candidate_counts(fused, decoys)     # each (N,)
    return (int(beaten[position]), int(tied[position]),
            int(decoys[position].sum()))


def _check_counts(send: StoredSend, found: tuple[int, int, int]) -> None:
    """The self-check of spec section 4: the stored counts come again."""
    if found != send.counts:
        raise ImageBiasRefusal(
            f"the {send.mode} send {send.trial_id} of {send.date} scores to "
            f"beaten, tied, decoys = {found}, and its {send.row} trial row "
            f"has {send.counts} - the wired configuration does not give "
            "the stored row again")


def _accumulate(sends: Sequence[StoredSend], wired: scoring.WiredScoring,
                surfaces: Sequence[str]) -> _Accumulated:
    """Score each send and sum its parts, one owner at a time."""
    index = wired.context.index
    count = len(index.image_ids)
    positions = {image_id: position
                 for position, image_id in enumerate(index.image_ids)}
    decoys = stat.group_decoys(index.group_ids)              # (N, N)
    shape = (len(surfaces), len(stat.STATISTICS), count)
    sums = {name: np.zeros(shape) for name in SETS}
    target_sends = {name: np.zeros(count) for name in SETS}
    target_totals = {name: np.zeros(count) for name in SETS}
    owners = dict.fromkeys(SETS, 0)
    compared = 0
    misses: list[StoredSend] = []

    ordered = sorted(sends, key=lambda send: (send.owner, send.mode,
                                              send.date, send.trial_id))
    for _owner, group in itertools.groupby(
            ordered, key=lambda send: send.owner):
        parts = {mode: np.zeros((len(surfaces), len(stat.PART_ROWS), count))
                 for mode in MODES}
        read = dict.fromkeys(MODES, False)
        for send in group:
            if send.target_id not in positions:
                raise ImageBiasRefusal(
                    f"the {send.mode} send {send.trial_id} of {send.date} "
                    "has a target that is not in the wired pool")
            try:
                scores = send_surfaces(send.record, wired)
            except ProviderCacheMiss:
                misses.append(send)
                continue
            position = positions[send.target_id]
            found = _target_counts(scores[FUSED], decoys, position)
            # A candidate send has no row to check (spec CC2 section
            # 3.2). With a row, the check makes found equal to its
            # counts, thus the target columns read found for each send.
            if send.counts is not None:
                _check_counts(send, found)
                compared += 1
            counted = stat.counted_cells(index.group_ids, position)
            for number, name in enumerate(surfaces):
                if name in scores:
                    parts[send.mode][number] += stat.send_part(
                        scores[name], decoys, counted, TOP_COUNT)
            read[send.mode] = True
            corrected = corrected_score(*found)
            for name in (send.mode, ALL):
                target_sends[name][position] += 1
                target_totals[name][position] += corrected
        folded = {DAILY: parts[DAILY], INSTANT: parts[INSTANT],
                  ALL: parts[DAILY] + parts[INSTANT]}
        was_read = {DAILY: read[DAILY], INSTANT: read[INSTANT],
                    ALL: read[DAILY] or read[INSTANT]}
        for name in SETS:
            if not was_read[name]:
                continue
            owners[name] += 1
            for number in range(len(surfaces)):
                sums[name][number] += stat.owner_statistics(
                    folded[name][number])
    return _Accumulated(sums=sums, target_sends=target_sends,
                        target_totals=target_totals, owners=owners,
                        compared=compared, misses=tuple(misses))


# ---- the artifact (spec section 6) ----


def _measured(value: float) -> float | None:
    """One measured value at six decimal places, or None for no value."""
    return None if not np.isfinite(value) else quantize_measured(value)


def _variance(value: float) -> float:
    """One variance at twelve decimal places: a variance of the image
    bias is small against the six places of a measured value."""
    return round(float(value), 12)


def _columns(table: Mapping[str, np.ndarray],
             position: int) -> dict[str, JsonValue]:
    """The columns of one image on one surface, for images.jsonl."""
    row: dict[str, JsonValue] = {}
    for name in stat.COLUMNS:
        value = float(table[name][position])
        row[name] = int(value) if name in ("count", "owners", "top_count") \
            else _measured(value)
    return row


def _image_rows(wired: scoring.WiredScoring, surfaces: Sequence[str],
                tables: Mapping[str, Mapping[str, Mapping[str, np.ndarray]]],
                decoy_counts: np.ndarray, day_targets: Sequence[str],
                accumulated: _Accumulated) -> list[dict[str, JsonValue]]:
    """One row for each pool image, in the pool sequence."""
    index = wired.context.index
    days = dict.fromkeys(index.image_ids, 0)
    for target in day_targets:
        days[target] += 1
    rows = []
    for position, image_id in enumerate(index.image_ids):
        target: dict[str, JsonValue] = {"days": days[image_id]}
        for name in SETS:
            sends = int(accumulated.target_sends[name][position])
            target[name] = {
                "sends": sends,
                "mean": None if sends == 0 else quantize_measured(
                    accumulated.target_totals[name][position] / sends)}
        row: dict[str, JsonValue] = {
            "image_id": image_id,
            "group_id": index.group_ids[position],
            "decoy_count": int(decoy_counts[position]),
            "commonness": {
                name: quantize_measured(float(table.commonness[position]))
                for name, table in sorted(wired.context.commonness.items())
                if name in wired.context.weights},
            "target": target,
        }
        for name in SETS:
            row[name] = {surface: _columns(tables[name][surface], position)
                         for surface in surfaces}
        rows.append(row)
    return rows


def _spread(tables: Mapping[str, Mapping[str, Mapping[str, np.ndarray]]],
            surfaces: Sequence[str]) -> dict[str, JsonValue]:
    """The description of each table for meta.json: no test, no mark."""
    spread: dict[str, JsonValue] = {}
    for name in SETS:
        by_surface: dict[str, JsonValue] = {}
        for surface in surfaces:
            table = tables[name][surface]
            summary = stat.variance_summary(table["bias"], table["se_null"])
            some = table["count"] > 0
            by_surface[surface] = {
                "images_with_a_counted_cell": int(some.sum()),
                "bias_variance": None if summary is None
                else _variance(summary[0]),
                "null_variance": None if summary is None
                else _variance(summary[1]),
                "images_above_tail_multiple": int(
                    (table["top_count"][some]
                     > TAIL_MULTIPLE * table["top_share"][some]).sum()),
            }
        spread[name] = by_surface
    return spread


def _mode_counts(sends: Sequence[StoredSend],
                 owners: Mapping[str, int]) -> dict[str, JsonValue]:
    counts: dict[str, JsonValue] = {}
    for name in SETS:
        dates = sorted(send.date for send in sends
                       if name == ALL or send.mode == name)
        counts[name] = {
            "sends": len(dates),
            "owners": owners[name],
            "first_date": dates[0] if dates else None,
            "last_date": dates[-1] if dates else None,
        }
    return counts


def _provider_count(wired: scoring.WiredScoring, name: str) -> int:
    return sum(int(getattr(encoder, name, 0)) for encoder in wired.encoders)


def _row_counts(sends: Sequence[StoredSend]) -> dict[str, int]:
    """The count of sends that each row type gave (spec CC2 section 3.1)."""
    return {name: sum(1 for send in sends if send.row == name)
            for name in (PINNED, ADJACENT)}


def build_image_bias(service_config: ServiceConfig, *,
                     config_path: str | None = None,
                     from_date: str | None = None,
                     to_date: str | None = None,
                     candidate: bool = False,
                     providers: Mapping[str, object] | None = None,
                     clock: Callable[[], str] = harness.default_clock,
                     ) -> ImageBiasResult:
    """Read the settled sends of one preparation and write the artifact.

    config_path names the scoring config, the config of the server
    configuration when None. With candidate set, the command gives each
    settled send of the wired preparation a score with that config,
    reads no row, and makes no self-check (spec CC2 section 3.2).
    providers holds
    injected encoder slots (tests). With None the two slots are wired
    to send nothing, and a vector that is not in the provider cache
    stops the command.

    Raises ImageBiasRefusal when no send of the lineage is there, when
    a send does not score to its stored counts, or when one or more
    sends miss the cache. A refusal writes nothing. The store, the pool,
    and each other data directory are read and not written.
    """
    root = Path(service_config.store_root)
    data_root = Path(service_config.data_root)
    path = config_path or service_config.scoring_config
    config = load_scoring_config(Path(path))
    if providers is None:
        providers = cache_only_providers(config, data_root)
    wired = scoring.wire_for_close(config, path, data_root, providers)
    posts_before = _provider_count(wired, "post_count")
    hits_before = _provider_count(wired, "cache_hit_count")

    collected = collect_sends(root, data_root, wired, from_date, to_date,
                              candidate)
    if not collected.sends:
        raise ImageBiasRefusal(
            "no settled send with a row of the wired scoring configuration "
            f"{wired.scoring_hash[:8]} is in the store - not read: "
            f"{canonical_json(collected.not_read)}")
    surfaces = surface_names(wired.context.weights)
    accumulated = _accumulate(collected.sends, wired, surfaces)
    if accumulated.misses:
        lines = "\n".join(
            f"  {send.mode} {send.date} {send.trial_id}"
            for send in accumulated.misses)
        raise ImageBiasRefusal(
            f"{len(accumulated.misses)} send(s) have a vector that is not "
            "in the provider cache, and the command sends nothing. No "
            f"file was written. The sends:\n{lines}")
    posts = _provider_count(wired, "post_count") - posts_before
    if posts:
        raise ImageBiasRefusal(
            f"a provider counted {posts} POST(s) - the command must send "
            "nothing")

    index = wired.context.index
    decoy_counts = stat.group_decoys(index.group_ids).sum(axis=1)   # (N,)
    tables = {
        name: {surface: stat.bias_table(accumulated.sums[name][number],
                                        decoy_counts, TOP_COUNT)
               for number, surface in enumerate(surfaces)}
        for name in SETS}
    job = job_hash(wired.scoring_hash, wired.commonness_hash, surfaces,
                   candidate)
    digest = sends_digest(collected.sends)
    directory = artifact_dir(data_root, index.index_id, job, digest)
    for name in SETS:
        save_npy_atomic(directory / f"sums.{name}.npy",
                        accumulated.sums[name])
    write_jsonl(directory / "images.jsonl", _image_rows(
        wired, surfaces, tables, decoy_counts, collected.day_targets,
        accumulated))
    cache_hits = _provider_count(wired, "cache_hit_count") - hits_before
    mode_counts = _mode_counts(collected.sends, accumulated.owners)
    rows = _row_counts(collected.sends)
    no_row = int(collected.not_read["daily_sends_with_no_row"]) \
        + int(collected.not_read["instant_sends_with_no_row"])
    # meta.json is the last file: a directory with no meta.json is not
    # complete.
    write_json_pretty(directory / "meta.json", {
        "job": JOB,
        "job_version": JOB_VERSION,
        "analysis_only": True,
        "note": "Analysis data of spec IB1. No scoring, fit, pool, or "
                "commonness code reads this directory. It holds each "
                "image identifier of the pool, and it is not published.",
        "index_id": index.index_id,
        "preparation_version_id": wired.preparation_version_id,
        "scoring_config_path": path,
        "scoring_config_hash": wired.scoring_hash,
        "commonness_config_hash": wired.commonness_hash,
        "job_hash": job,
        "sends_digest": digest,
        "parameters": {
            "top_count": {
                "value": TOP_COUNT,
                "source": "harness V5, architecture section 23 "
                          "(spec IB1 D3)"},
            "tail_multiple": {
                "value": TAIL_MULTIPLE,
                "source": "spec P4 decision D9 (spec IB1 D3)"},
            "leave_out": {"value": LEAVE_OUT, "source": "spec IB1 D3"},
            "day_statuses": {"value": list(DAY_STATUSES),
                             "source": "spec IB1 D1"},
            "from_date": from_date,
            "to_date": to_date,
        },
        "sets": list(SETS),
        "surfaces": list(surfaces),
        "statistics": list(stat.STATISTICS),
        "columns": list(stat.COLUMNS),
        "array_shape": [len(surfaces), len(stat.STATISTICS),
                        len(index.image_ids)],
        "pool_image_count": len(index.image_ids),
        "sends": mode_counts,
        "days_read": len(collected.day_targets),
        "not_read": collected.not_read,
        "candidate": candidate,
        "rows_read": rows,
        "self_check": {"compared": accumulated.compared,
                       "equal": accumulated.compared},
        "provider_posts": posts,
        "provider_cache_hits": cache_hits,
        "spread": _spread(tables, surfaces),
        "created_at": clock(),
    })
    return ImageBiasResult(
        directory=directory,
        sends={name: int(mode_counts[name]["sends"]) for name in SETS},
        owners=dict(accumulated.owners), not_read=collected.not_read,
        compared=accumulated.compared, cache_hits=cache_hits,
        config_path=path, candidate=candidate, rows=rows,
        sends_with_no_row=no_row)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="service.image_bias",
        description="Write the image bias table of spec IB1. Analysis "
                    "data: it changes no score, and it sends nothing to "
                    "a provider.")
    parser.add_argument("--service-config",
                        default="configs/service/dev-wit.json")
    parser.add_argument("--config", default=None,
                        help="scoring config override")
    parser.add_argument("--from", dest="from_date", default=None)
    parser.add_argument("--to", dest="to_date", default=None)
    parser.add_argument(
        "--candidate", action="store_true",
        help="score each send with a config that has no row in the store: "
             "no row is read and no self-check is made (spec CC2)")
    arguments = parser.parse_args(argv)

    # The command sends nothing: it reads no provider key (spec IB1
    # section 5).
    for name in PROVIDER_KEY_NAMES:
        os.environ.pop(name, None)
    try:
        service_config = load_service_config(Path(arguments.service_config))
        result = build_image_bias(
            service_config, config_path=arguments.config,
            from_date=arguments.from_date, to_date=arguments.to_date,
            candidate=arguments.candidate)
    except (ServiceConfigError, ConfigError, store.StoreError,
            ValueError) as error:
        print(f"refused: {error}", file=sys.stderr)
        return 1
    print("image-bias sends "
          + "  ".join(f"{name}={result.sends[name]}" for name in SETS))
    print("image-bias owners "
          + "  ".join(f"{name}={result.owners[name]}" for name in SETS))
    if result.candidate:
        print("image-bias candidate: no stored row is read, and no "
              "self-check is made")
    else:
        print("image-bias rows "
              + "  ".join(f"{name}={count}"
                          for name, count in result.rows.items()))
    print(f"image-bias not read {canonical_json(result.not_read)}")
    if result.sends_with_no_row:
        print(f"image-bias {result.sends_with_no_row} send(s) have no row "
              "of the wired configuration. Write the rows with: "
              f"sv day rescore --config {result.config_path}")
    print(f"image-bias self-check compared={result.compared} "
          f"equal={result.compared}  provider_posts=0 "
          f"cache_hits={result.cache_hits}")
    print(f"image-bias wrote {result.directory}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
