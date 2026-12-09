"""Integration: the pages read the rows of the active configuration.

Spec CC1 rulings O6 and O8. A day of an earlier scoring configuration
shows the adjacent row of the configuration that the server names, the
boards are the boards of that configuration, and a server with a
missing row does not start. No stored file changes.
"""

import dataclasses
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from svc_fixture import FIXED_CLOCK, build_service_fixture, mixed_wire_record

from pipeline.config import load_scoring_config
from service import active_rows, rollup, scoring, store
from service.config import ServiceConfigError
from service.day import close_day, open_day, rescore_days, reveal_day
from service.server import create_app

DAY = "2026-08-12"
# A score that no fake scoring gives: the page that shows it read the
# adjacent row.
MARKED_P = 0.123


def _snapshot(root: Path) -> dict[str, bytes]:
    return {str(path.relative_to(root)): path.read_bytes()
            for path in sorted(root.rglob("*")) if path.is_file()}


def _closed_day(fixture: dict, day: str = DAY) -> None:
    open_day(fixture["service_config"], date=day,
             clock=lambda: FIXED_CLOCK, pick_seed="a" * 32,
             secret="b" * 64)
    store.write_once_json(
        store.submission_path(fixture["store"], day, "ade"),
        {"day": day, "player": "ade", "trial_id": "f" * 32,
         "received_at": FIXED_CLOCK, "record": mixed_wire_record()})
    close_day(fixture["service_config"], providers=fixture["providers"],
              clock=lambda: FIXED_CLOCK)


def _moved_config(fixture: dict) -> str:
    """A second scoring config: a weights change, thus a new scoring hash
    and the same commonness tables (D12)."""
    original = Path(fixture["scoring_config_path"])
    document = json.loads(original.read_text())
    document["fusion"]["weights"] = {"outline": 2.0, "element": 1.0}
    moved = original.parent / "scoring-config-moved.json"
    moved.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    return str(moved)


def _switched(fixture: dict, config_path: str):
    return dataclasses.replace(fixture["service_config"],
                               scoring_config=config_path)


def _rescored_world(tmp_path):
    """A revealed day of the first config, rescored and assembled with
    the second. The adjacent row carries MARKED_P."""
    fixture = build_service_fixture(tmp_path)
    _closed_day(fixture)
    reveal_day(fixture["service_config"], clock=lambda: FIXED_CLOCK)
    moved = _moved_config(fixture)
    switched = _switched(fixture, moved)
    rescore_days(switched, config_path=moved, providers=fixture["providers"])
    active = scoring.config_scoring_hash(moved, fixture["providers"])
    record = store.read_day_record(fixture["store"], DAY)
    adjacent = active_rows.daily_row_path(fixture["store"], record, "ade",
                                          active)
    row = json.loads(adjacent.read_text())
    row["p"] = MARKED_P
    adjacent.write_text(json.dumps(row, indent=2) + "\n", encoding="utf-8")
    rollup.assemble(switched, scoring_hash=active)
    return fixture, switched, active


def test_the_cheap_hash_is_the_hash_of_the_wiring(tmp_path) -> None:
    fixture = build_service_fixture(tmp_path)
    path = fixture["scoring_config_path"]
    wired = scoring.wire_for_close(load_scoring_config(Path(path)), path,
                                   fixture["data"], fixture["providers"])
    assert scoring.config_scoring_hash(path, fixture["providers"]) \
        == wired.scoring_hash
    # The fake slots give the hash that the config alone gives, thus the
    # server (which wires no injected provider) reads the same hash.
    assert scoring.config_scoring_hash(path) == wired.scoring_hash


def test_a_server_with_a_gap_does_not_start(tmp_path) -> None:
    fixture = build_service_fixture(tmp_path)
    _closed_day(fixture)
    reveal_day(fixture["service_config"], clock=lambda: FIXED_CLOCK)
    moved = _moved_config(fixture)
    active = scoring.config_scoring_hash(moved)
    gaps = active_rows.missing_rows(fixture["store"], fixture["data"],
                                    active)
    assert gaps == [f"day {DAY}: no row of ade for {active[:8]}",
                    f"no skill board for {active[:8]}"]
    with pytest.raises(ServiceConfigError,
                       match=r"2 scored sends .* sv day rescore --config "
                             r".*sv rollup assemble --scoring-config-hash "
                             + active):
        create_app(_switched(fixture, moved))


def test_an_open_day_and_a_closed_day_are_not_gaps(tmp_path) -> None:
    fixture = build_service_fixture(tmp_path)
    _closed_day(fixture)
    active = scoring.config_scoring_hash(_moved_config(fixture))
    # The closed day reveals at a subsequent time, and its reveal
    # writes the rows of the active configuration (test below).
    assert active_rows.missing_rows(fixture["store"], fixture["data"],
                                    active) == []


def test_after_the_rescore_each_page_reads_the_adjacent_row(tmp_path) -> None:
    fixture, switched, active = _rescored_world(tmp_path)
    assert active_rows.missing_rows(fixture["store"], fixture["data"],
                                    active) == []
    before = _snapshot(fixture["store"])
    client = TestClient(create_app(switched))
    reveal = client.get("/api/reveal", params={"day": DAY}).json()
    assert reveal["trial"]["p"] == MARKED_P
    history = client.get("/api/history").json()
    assert [row["p"] for row in history["days"]] == [MARKED_P]
    board = client.get("/api/leaderboard", params={"day": DAY}).json()
    assert [row["p"] for row in board["rows"]] == [MARKED_P]
    export = client.get("/api/me/export").json()
    assert [entry["result"]["p"] for entry in export["days"]] == [MARKED_P]
    # The reads change no stored file.
    assert _snapshot(fixture["store"]) == before


def test_the_board_falls_back_to_the_adjacent_rows(tmp_path) -> None:
    fixture, switched, active = _rescored_world(tmp_path)
    rollup.leaderboard_path(fixture["data"], DAY, active).unlink()
    client = TestClient(create_app(switched))
    board = client.get("/api/leaderboard", params={"day": DAY}).json()
    assert [row["p"] for row in board["rows"]] == [MARKED_P]


def test_a_server_of_the_pinned_config_reads_the_pinned_row(tmp_path) -> None:
    fixture, _switched_config, _active = _rescored_world(tmp_path)
    client = TestClient(create_app(fixture["service_config"]))
    pinned = json.loads(store.trial_row_path(fixture["store"], DAY,
                                             "ade").read_text())
    reveal = client.get("/api/reveal", params={"day": DAY}).json()
    assert reveal["trial"]["p"] == pinned["p"] != MARKED_P


def test_a_day_of_the_earlier_config_reveals_into_the_active_boards(
        tmp_path) -> None:
    # The day of the switch: it opened and closed with the first config,
    # and the server that reveals it names the second.
    fixture = build_service_fixture(tmp_path)
    _closed_day(fixture)
    moved = _moved_config(fixture)
    switched = _switched(fixture, moved)
    active = scoring.config_scoring_hash(moved, fixture["providers"])
    reveal_day(switched, clock=lambda: FIXED_CLOCK,
               providers=fixture["providers"])
    record = store.read_day_record(fixture["store"], DAY)
    assert record.scoring_config_hash != active
    assert active_rows.daily_row_path(fixture["store"], record, "ade",
                                      active).is_file()
    assert rollup.leaderboard_path(fixture["data"], DAY, active).is_file()
    assert rollup.skill_board_path(fixture["data"], active).is_file()
    # The boards of the pinned config are there too: the reveal of the
    # pinned config stays as it was.
    assert rollup.skill_board_path(fixture["data"],
                                   record.scoring_config_hash).is_file()
    assert active_rows.missing_rows(fixture["store"], fixture["data"],
                                    active) == []
    client = TestClient(create_app(switched))
    adjacent = json.loads(active_rows.daily_row_path(
        fixture["store"], record, "ade", active).read_text())
    reveal = client.get("/api/reveal", params={"day": DAY}).json()
    assert reveal["trial"]["p"] == adjacent["p"]
