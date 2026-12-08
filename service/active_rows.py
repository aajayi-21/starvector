"""The trial rows that the pages and the boards read (spec CC1 O6, O8).

A day or an instant send keeps the trial row of the scoring
configuration that gave its first score: the pinned row. A rescore with a
different configuration writes an adjacent row and changes no stored
row (spec SC1 rule 4). The server reads the rows of one configuration,
its own: the active configuration. For a day or a send of that
configuration the row is the pinned row. For a day or a send of a
different configuration the row is the adjacent row of the active
configuration (ruling O6), and a page shows that score alone (ruling
O8).

The adjacent row of a day is in the store, as spec S1 R8 says. The
adjacent row of an instant send is a cache below the data root, keyed
by the scoring hash: the stored send and its stored target give it
again (rule I4), thus it is not a play record.
"""

from collections.abc import Mapping
from pathlib import Path

from core.canonical import JsonValue, canonical_json_pretty
from pool.artifacts import write_bytes_atomic
from service import instant_store, rollup, store
from service.store import StoreError


def daily_row_path(root: Path, record: store.DayRecord, player: str,
                   active_hash: str) -> Path:
    """The path of the row of one player for the active configuration."""
    if record.scoring_config_hash == active_hash:
        return store.trial_row_path(root, record.day, player)
    return store.trial_row_path(root, record.day, player, active_hash[:8])


def read_daily_row(root: Path, record: store.DayRecord, player: str,
                   active_hash: str) -> dict | None:
    """The row of one player for the active configuration, or None.

    None means that the player has no row: no send, or a send with a
    quarantine record. The start of the server checks that each send
    send has its row (missing_rows), thus None does not stand for a
    rescore that nobody made.
    """
    return store.read_json_or_none(
        daily_row_path(root, record, player, active_hash))


def instant_row_path(data_root: Path, scoring_hash: str, date: str,
                     trial_id: str) -> Path:
    """The adjacent row of one instant send for one configuration."""
    return (data_root / "instant-rows" / scoring_hash[:8] / date
            / f"{trial_id}.json")


def write_instant_row(data_root: Path, scoring_hash: str, date: str,
                      trial_id: str, row: Mapping[str, JsonValue]) -> bool:
    """Write the adjacent row of one instant send. Repeatable.

    The answer tells if the function wrote a file: with the same row
    at the path it writes nothing. A different row at the path raises:
    the same send, the same target, and the same configuration give the
    same row (rule I4).
    """
    path = instant_row_path(data_root, scoring_hash, date, trial_id)
    rendered = canonical_json_pretty(dict(row)) + "\n"
    if path.is_file():
        if path.read_text(encoding="utf-8") != rendered:
            raise StoreError(
                f"{path}: a rescore gives a different row for this send - "
                "the configuration no longer gives its stored row (I4)")
        return False
    write_bytes_atomic(path, rendered.encode("utf-8"))
    return True


def active_instant_row(data_root: Path, date: str,
                       send: instant_store.SendRecord,
                       result: instant_store.ResultRecord,
                       active_hash: str) -> Mapping[str, JsonValue]:
    """The row of one settled instant send for the active configuration.

    A settled send always has a row, thus a missing adjacent row raises
    with the command that writes it.
    """
    if send.scoring_config_hash == active_hash:
        return result.row
    path = instant_row_path(data_root, active_hash, date, send.trial_id)
    row = store.read_json_or_none(path)
    if row is None:
        raise StoreError(
            f"instant trial {send.trial_id} has no row for the active "
            f"scoring configuration {active_hash[:8]} - run the rescore "
            "with that configuration (sv day rescore)")
    return row


def missing_rows(root: Path, data_root: Path,
                 active_hash: str) -> list[str]:
    """Each send with a score and no row for the active configuration.

    The server reads the rows of its own configuration alone, thus each
    revealed day and each settled instant send of a different
    configuration needs its adjacent row, and the boards of the active
    configuration must be there. The answer names each missing row, and
    an empty answer means that the store and the data root are complete.
    """
    gaps: list[str] = []
    # The assembly writes no skill board with no row to fold, thus the
    # check wants a board only when a row of an earlier configuration
    # is there to read.
    adjacent_rows = False
    for day in store.list_days(root):
        record = store.read_day_record(root, day)
        if record.status != "revealed" \
                or record.scoring_config_hash == active_hash:
            continue
        held = set(store.list_quarantined(root, day))
        for player in store.list_submissions(root, day):
            if player in held:
                continue
            adjacent_rows = True
            path = daily_row_path(root, record, player, active_hash)
            if not path.is_file():
                gaps.append(f"day {day}: no row of {player} for "
                            f"{active_hash[:8]}")
    if adjacent_rows and not rollup.skill_board_path(
            data_root, active_hash).is_file():
        gaps.append(f"no skill board for {active_hash[:8]}")
    for date in instant_store.list_dates(root):
        for trial_id in instant_store.list_trials(root, date):
            send = instant_store.read_send_or_none(root, date, trial_id)
            if send is None or send.scoring_config_hash == active_hash:
                continue
            if instant_store.read_result_or_none(root, date,
                                                 trial_id) is None:
                continue
            if not instant_row_path(data_root, active_hash, date,
                                    trial_id).is_file():
                gaps.append(f"instant trial {date}/{trial_id}: no row for "
                            f"{active_hash[:8]}")
    return gaps
