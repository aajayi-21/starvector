"""The instant audit command of spec IA1: settled instant trials in, text out.

Spec: docs/specs/instant-audit.md. This module is the shell of the
audit. It reads the instant trials of the trial store, gives their
stored trial scores to the pure statistic (instant_audit_stat.py), and
prints lines. It writes no file.

Analysis data. No scoring, fit, pool, or commonness code reads this
module. The command reads the target of a trial from the result record
of a settled trial (rules I1 and I7), and it counts targets alone: no
line that it prints holds an image identifier (spec R1 section 7). It
has no cutoff score and it puts no mark on a trial, a sketch, or an
owner (rule I2). A number that it prints is not evidence until a spec
sets the test before the data is read (rule I6).
"""

import argparse
import os
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import NamedTuple

import numpy as np

from core.canonical import JsonValue
from core.intake import validate_submission
from core.types import Submission
from pipeline.config import ConfigError, load_scoring_config
from pipeline.score import encode_submission
from providers.cache_only import ProviderCacheMiss
from service import guests, image_bias, instant, instant_store, scoring, store
from service import instant_audit_stat as stat
from service.config import (ServiceConfig, ServiceConfigError,
                            load_service_config)
from service.instant_book import build_book

JOB = "instant-audit"

# Three values that the owner did not rule (spec IA1 section 11, O1 to
# O3). Each one is the default of an argument, and no code reads the
# constant in a different position.
DEFAULT_NEAREST = 20
DEFAULT_MIN_TRIALS = 5
DEFAULT_BINS = 10

# The atom type with the vector that the outline channel reads
# (core/types.py, ROUTING_TABLE).
DRAWING = "WHOLE-DRAWING"


class InstantAuditRefusal(ValueError):
    """The command stopped, and it printed no line of the audit."""


class SettledTrial(NamedTuple):
    """One instant trial with a stored send and a stored result.

    owner is the owner type, a colon, and the store key, after the
    claim rule of spec IM1 section 7.4. score is the stored trial
    score. target_id stays in the shell and is counted, not printed.
    """

    date: str
    trial_id: str
    trial_code: str
    owner: str
    received_at: str
    score: float
    target_id: str
    strokes: int
    points: int
    impressions: int
    preparation_version_id: str
    scoring_config_hash: str
    record: JsonValue


class Collected(NamedTuple):
    """The settled trials in the sequence of the sends, and the others.

    pending holds, for each owner, the count of sends with no result.
    """

    trials: tuple[SettledTrial, ...]
    starts_with_no_send: int
    pending: dict[str, int]


# ---- the trials (spec section 2) ----


def owner_label(root: Path, kind: str, key: str) -> str:
    """The owner that a trial counts for, as type:key (decision D4).

    The trials of a guest that an account claimed are trials of that
    account. The claim record alone is read: the guest record, with the
    digest of the cookie secret, is not.
    """
    if kind == instant.GUEST:
        claim = guests.read_claim_or_none(root, key)
        if claim is not None:
            return f"{instant.ACCOUNT}:{claim.player}"
    return f"{kind}:{key}"


def _send_counts(record: JsonValue, where: str) -> tuple[int, int, int]:
    """The counts of strokes, points, and impressions of one wire record."""
    if not isinstance(record, Mapping):
        raise store.StoreError(f"{where}: the send record is not an object")
    strokes = record.get("canvas_strokes")
    impressions = record.get("impressions")
    if not isinstance(strokes, list) or not isinstance(impressions, list):
        raise store.StoreError(
            f"{where}: the send record has no strokes or no impressions")
    points = 0
    for stroke in strokes:
        if not isinstance(stroke, Mapping) \
                or not isinstance(stroke.get("points"), list):
            raise store.StoreError(f"{where}: a stroke has no points")
        points += len(stroke["points"])
    return len(strokes), points, len(impressions)


def collect_trials(root: Path) -> Collected:
    """Each settled instant trial of the store, and counts of the others.

    Reads the store and writes nothing. The book checks the chain of
    the sends, thus a store with a removed send stops here with
    StoreError. A start with no send and a send with no result are
    counted and not read.
    """
    book = build_book(root)
    found: list[tuple[int, SettledTrial]] = []
    starts_with_no_send = 0
    pending: dict[str, int] = {}
    for date in instant_store.list_dates(root):
        for trial_id in instant_store.list_trials(root, date):
            where = f"instant trial {date}/{trial_id}"
            entry = book.entry(trial_id)
            send = instant_store.read_send_or_none(root, date, trial_id)
            if entry is None:
                raise store.StoreError(f"{where}: not in the book")
            if send is None:
                starts_with_no_send += 1
                continue
            owner = owner_label(root, entry.owner.kind, entry.owner.key)
            if entry.p is None or entry.target_id is None:
                pending[owner] = pending.get(owner, 0) + 1
                continue
            strokes, points, impressions = _send_counts(send.record, where)
            found.append((send.chain_position, SettledTrial(
                date=date, trial_id=trial_id, trial_code=entry.trial_code,
                owner=owner, received_at=send.received_at,
                score=float(entry.p), target_id=entry.target_id,
                strokes=strokes, points=points, impressions=impressions,
                preparation_version_id=send.preparation_version_id,
                scoring_config_hash=send.scoring_config_hash,
                record=send.record)))
    # The position in the chain is the sequence of the sends (spec IM1
    # section 11): two sends can have one time, and not one position.
    found.sort(key=lambda row: row[0])
    return Collected(trials=tuple(trial for _, trial in found),
                     starts_with_no_send=starts_with_no_send,
                     pending=pending)


# ---- the summary (spec section 3) ----


def _lineage(trial: SettledTrial) -> str:
    return (f"{trial.preparation_version_id[:8]}/"
            f"{trial.scoring_config_hash[:8]}")


def _mean_text(line: stat.MeanLine) -> str:
    return (f"mean={line.mean:.4f} standard_error={line.standard_error:.4f} "
            f"distance={line.distance:+.2f}")


def _correlation_text(value: float | None) -> str:
    return "none" if value is None else f"{value:+.3f}"


def summary_lines(collected: Collected, min_trials: int,
                  bins: int) -> list[str]:
    """The lines of the summary: all settled trials against chance.

    With no settled trial the answer is the line of the counts and one
    line that says so: an empty store is not a refusal.
    """
    trials = collected.trials
    lines = [
        f"{JOB} settled={len(trials)} "
        f"sends_with_no_result={sum(collected.pending.values())} "
        f"starts_with_no_send={collected.starts_with_no_send}"]
    if not trials:
        lines.append(f"{JOB} no settled instant trial: no summary")
        return lines
    scores = [trial.score for trial in trials]
    owners = [trial.owner for trial in trials]
    dates = sorted(trial.date for trial in trials)
    lines.append(f"{JOB} dates first={dates[0]} last={dates[-1]} "
                 f"owners={len(set(owners))}")
    lineages: dict[str, int] = {}
    for trial in trials:
        lineages[_lineage(trial)] = lineages.get(_lineage(trial), 0) + 1
    for name, count in sorted(lineages.items()):
        lines.append(f"{JOB} lineage {name} trials={count}")
    lines.append(f"{JOB} all trials chance={stat.CHANCE_MEAN:.4f} "
                 + _mean_text(stat.mean_line(scores)))
    counts = stat.bin_counts(scores, bins)
    lines.append(
        f"{JOB} bins "
        + " ".join(f"{number / bins:.2f}-{(number + 1) / bins:.2f}={count}"
                   for number, count in enumerate(counts))
        + f" equal_share={len(scores) / bins:.1f}")
    statistic = stat.ks_statistic(scores)
    lines.append(
        f"{JOB} ks statistic={statistic:.4f} "
        f"significance={stat.ks_significance(statistic, len(scores)):.4f}")
    sketched = [trial for trial in trials if trial.strokes > 0]
    sketched_scores = [trial.score for trial in sketched]
    by_strokes = stat.rank_correlation(
        [float(trial.strokes) for trial in sketched], sketched_scores)
    by_points = stat.rank_correlation(
        [float(trial.points) for trial in sketched], sketched_scores)
    lines.append(
        f"{JOB} trials with strokes={len(sketched)} rank_correlation "
        f"strokes={_correlation_text(by_strokes)} "
        f"points={_correlation_text(by_points)}")
    different, most = stat.target_counts(
        [trial.target_id for trial in trials])
    lines.append(f"{JOB} targets different={different} "
                 f"most_trials_with_one={most}")
    table = stat.owner_table(owners, scores, min_trials)
    lines.append(f"{JOB} owners with {min_trials} or more settled "
                 f"trials: {len(table)}")
    lines.extend(f"  {row.owner}  trials={row.line.count}  "
                 + _mean_text(row.line) for row in table)
    return lines


# ---- the trials of one owner (spec section 4) ----


def owner_lines(collected: Collected, name: str) -> list[str]:
    """Each settled trial of one owner, in the sequence of the sends.

    name is the store key of the owner, with or with no type before
    it. The rows hold each settled trial of the owner.
    An owner with no settled trial stops with InstantAuditRefusal.
    """
    wanted = {name} if ":" in name else {
        f"{kind}:{name}" for kind in instant.OWNER_KINDS}
    mine = [trial for trial in collected.trials if trial.owner in wanted]
    if not mine:
        raise InstantAuditRefusal(
            f"the owner {name!r} has no settled instant trial")
    owner = mine[0].owner
    lines = [f"{JOB} owner {owner} settled={len(mine)} "
             f"sends_with_no_result={collected.pending.get(owner, 0)}"]
    lines.extend(
        f"  {trial.received_at[:19]}  {trial.trial_code}  "
        f"score={trial.score:.4f}  strokes={trial.strokes}  "
        f"impressions={trial.impressions}" for trial in mine)
    lines.append(f"{JOB} owner {owner} "
                 + _mean_text(stat.mean_line([trial.score for trial in mine])))
    return lines


# ---- the sketches nearest to one sketch (spec section 5) ----


def named_trial(trials: Sequence[SettledTrial], name: str) -> SettledTrial:
    """The settled trial with this trial code or trial identifier.

    A code that two settled trials have stops with the two trial
    identifiers in the message, and a name of no settled trial stops
    also.
    """
    found = [trial for trial in trials
             if name in (trial.trial_id, trial.trial_code)]
    if not found:
        raise InstantAuditRefusal(
            f"no settled instant trial has the code or the identifier "
            f"{name!r}")
    if len(found) > 1:
        rows = ", ".join(f"{trial.date}/{trial.trial_id}" for trial in found)
        raise InstantAuditRefusal(
            f"{len(found)} settled trials have the code {name!r} - give "
            f"one trial identifier: {rows}")
    return found[0]


def sketch_vector(record: JsonValue,
                  wired: scoring.WiredScoring) -> np.ndarray | None:
    """The unit vector of the sketch of one stored send, or None.

    Layer 0 and Layer 1 as the scoring path does them, then the sketch
    encoder on the WHOLE-DRAWING atom alone: the vector that the
    outline channel reads, of shape (d,). The text encoder gets
    nothing. A send with no WHOLE-DRAWING atom has no vector, and the
    answer is None. A vector that is not in the provider cache raises
    ProviderCacheMiss.
    """
    context = wired.context
    submission = validate_submission(record, context.gates,
                                     context.render.canvas_px)
    drawing = tuple(atom for atom in submission.atoms
                    if atom.type == DRAWING)
    if not drawing:
        return None
    encoded = encode_submission(Submission(atoms=drawing), context.render,
                                wired.encoders)
    vectors = [encoded.vectors[atom.id] for atom in drawing
               if atom.id in encoded.vectors]
    if len(vectors) != 1:
        raise ValueError(
            f"a send has {len(vectors)} encoded {DRAWING} atoms, and the "
            "outline channel reads one")
    return vectors[0]


def wire_with_no_network(service_config: ServiceConfig,
                         config_path: str | None,
                         providers: Mapping[str, object] | None,
                         ) -> scoring.WiredScoring:
    """The scoring surface of one config, wired to send nothing.

    The wiring of spec IB1 section 5, with no change. providers holds
    injected encoder slots (tests).
    """
    data_root = Path(service_config.data_root)
    path = config_path or service_config.scoring_config
    config = load_scoring_config(Path(path))
    if providers is None:
        providers = image_bias.cache_only_providers(config, data_root)
    return scoring.wire_for_close(config, path, data_root, providers)


def like_lines(collected: Collected, name: str, count: int,
               wired: scoring.WiredScoring) -> list[str]:
    """The settled trials with a sketch nearest to the named sketch.

    The candidates are the settled trials of the wired lineage with a
    WHOLE-DRAWING atom. The rows are the first `count` candidates in
    the sequence of the similarity to the named sketch. The named trial
    is not in the mean of the rows, because a person names a trial for
    its score (decision D5). Each trial with a vector that is not in
    the provider cache is collected, and one or more of them stop the
    command with InstantAuditRefusal.
    """
    named = named_trial(collected.trials, name)
    lineage = (wired.preparation_version_id, wired.scoring_hash)
    if (named.preparation_version_id, named.scoring_config_hash) != lineage:
        raise InstantAuditRefusal(
            f"the trial {named.trial_code} has the lineage "
            f"{_lineage(named)}, and the wired scoring config has "
            f"{lineage[0][:8]}/{lineage[1][:8]} - name its config with "
            "--config")
    candidates: list[SettledTrial] = []
    vectors: list[np.ndarray] = []
    misses: list[SettledTrial] = []
    other_lineage = 0
    no_sketch = 0
    for trial in collected.trials:
        if (trial.preparation_version_id,
                trial.scoring_config_hash) != lineage:
            other_lineage += 1
            continue
        try:
            vector = sketch_vector(trial.record, wired)
        except ProviderCacheMiss:
            misses.append(trial)
            continue
        if vector is None:
            no_sketch += 1
            continue
        candidates.append(trial)
        vectors.append(vector)
    if misses:
        rows = "\n".join(f"  {trial.date} {trial.trial_id}"
                         for trial in misses)
        raise InstantAuditRefusal(
            f"{len(misses)} trial(s) have a sketch vector that is not in "
            "the provider cache, and the command sends nothing. The "
            f"trials:\n{rows}")
    positions = [number for number, trial in enumerate(candidates)
                 if trial.trial_id == named.trial_id]
    if not positions:
        raise InstantAuditRefusal(
            f"the trial {named.trial_code} has no sketch")
    stacked = np.stack(vectors)                                 # (n, d)
    found = stat.nearest(stacked, positions[0], count)
    lines = [
        f"{JOB} like {named.trial_code} candidates={len(candidates) - 1} "
        f"with_no_sketch={no_sketch} of_a_different_lineage={other_lineage}",
        f"  named   {named.trial_code}  {named.owner}  {named.date}  "
        f"score={named.score:.4f}"]
    rows = [(candidates[row], similarity) for row, similarity in found]
    lines.extend(
        f"  {similarity:+.4f}  {trial.trial_code}  {trial.owner}  "
        f"{trial.date}  score={trial.score:.4f}"
        for trial, similarity in rows)
    if rows:
        lines.append(
            f"{JOB} like rows={len(rows)} "
            + _mean_text(stat.mean_line([trial.score for trial, _ in rows]))
            + " (the named trial is not in this mean)")
    else:
        lines.append(f"{JOB} like rows=0: no other trial has a sketch")
    return lines


# ---- the command (spec section 7) ----


def audit_lines(service_config: ServiceConfig, *,
                owner: str | None = None, like: str | None = None,
                nearest: int = DEFAULT_NEAREST,
                min_trials: int = DEFAULT_MIN_TRIALS,
                bins: int = DEFAULT_BINS,
                config_path: str | None = None,
                providers: Mapping[str, object] | None = None,
                ) -> list[str]:
    """Each line of one audit. Reads the store and writes no file.

    The summary is always there. owner adds the trials of one owner,
    and like adds the trials nearest to one named trial. With no like
    the function wires no provider and reads no pool artifact. A
    refusal raises InstantAuditRefusal, and the caller then prints no
    line of the audit.
    """
    for label, value in (("--nearest", nearest), ("--min-trials", min_trials),
                         ("--bins", bins)):
        if value < 1:
            raise InstantAuditRefusal(f"{label} must be 1 or more")
    collected = collect_trials(Path(service_config.store_root))
    lines = summary_lines(collected, min_trials, bins)
    if owner is not None:
        lines.extend(owner_lines(collected, owner))
    if like is not None:
        # The named trial is found before the wiring: a name of no
        # trial stops with no pool artifact read.
        named_trial(collected.trials, like)
        wired = wire_with_no_network(service_config, config_path, providers)
        lines.extend(like_lines(collected, like, nearest, wired))
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="service.instant_audit",
        description="Print the audit of the settled instant trials of "
                    "spec IA1. Analysis data: it writes no file, and it "
                    "sends nothing to a provider.")
    parser.add_argument("--service-config",
                        default="configs/service/dev-wit.json")
    parser.add_argument("--owner", default=None,
                        help="show each settled trial of this owner")
    parser.add_argument("--like", default=None, metavar="TRIAL",
                        help="a trial code or a trial identifier: show the "
                             "trials with the nearest sketches")
    parser.add_argument("--nearest", type=int, default=DEFAULT_NEAREST,
                        help="the count of rows of --like")
    parser.add_argument("--min-trials", type=int, default=DEFAULT_MIN_TRIALS,
                        help="the fewest settled trials of an owner in the "
                             "owner table")
    parser.add_argument("--bins", type=int, default=DEFAULT_BINS,
                        help="the count of equal intervals of the score")
    parser.add_argument("--config", default=None,
                        help="scoring config override, for --like")
    arguments = parser.parse_args(argv)

    # The command sends nothing: it reads no provider key (spec IB1
    # section 5).
    for name in image_bias.PROVIDER_KEY_NAMES:
        os.environ.pop(name, None)
    try:
        service_config = load_service_config(Path(arguments.service_config))
        lines = audit_lines(
            service_config, owner=arguments.owner, like=arguments.like,
            nearest=arguments.nearest, min_trials=arguments.min_trials,
            bins=arguments.bins, config_path=arguments.config)
    except (ServiceConfigError, ConfigError, store.StoreError,
            ValueError) as error:
        print(f"refused: {error}", file=sys.stderr)
        return 1
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
