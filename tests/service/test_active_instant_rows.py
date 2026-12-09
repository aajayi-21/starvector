"""Integration: the instant sends of an earlier configuration (spec CC1 O6).

The world is a copy of the frozen store of spec IM1: its instant sends
got their scores from one config of its lineage, and the other config is
the active configuration of these tests. The rescore writes an adjacent
row below the data root for each settled send, the server reads it,
and no stored file changes. The frozen store itself stays as it is.
"""

import json
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest
from frozen_fixture import read_lineage, replay_providers

from pipeline.config import load_scoring_config
from service import (active_rows, instant_book, instant_store, public,
                     scoring, settle)
from service.store import StoreError

FROZEN = Path(__file__).parent / "fixtures" / "frozen-store-2026-11-im1"


@pytest.fixture
def world(tmp_path, monkeypatch) -> SimpleNamespace:
    copy = tmp_path / "world"
    shutil.copytree(FROZEN / "world", copy)
    monkeypatch.chdir(copy)
    monkeypatch.setattr(public, "PUBLIC_CHAINS",
                        (*public.PUBLIC_CHAINS, "fake"))
    lineage = read_lineage(FROZEN)
    root = Path(lineage["store_root"])
    sends = [(date, instant_store.read_send_or_none(root, date, trial_id))
             for date in instant_store.list_dates(root)
             for trial_id in instant_store.list_trials(root, date)]
    settled = [(date, send) for date, send in sends if send is not None
               and instant_store.read_result_or_none(
                   root, date, send.trial_id) is not None]
    pinned = {send.scoring_config_hash for _, send in settled}
    assert len(pinned) == 1
    (other,) = [path for path, values in lineage["configs"].items()
                if values["scoring_config_hash"] not in pinned]
    (own,) = [path for path, values in lineage["configs"].items()
              if values["scoring_config_hash"] in pinned]
    providers = replay_providers(FROZEN)
    data = Path(lineage["data_root"])

    def wire(path: str) -> scoring.WiredScoring:
        return scoring.wire_for_close(load_scoring_config(Path(path)), path,
                                      data, providers)

    return SimpleNamespace(root=root, data=data, settled=settled,
                           own=wire(own), other=wire(other))


def _snapshot(root: Path) -> dict[str, bytes]:
    return {str(path.relative_to(root)): path.read_bytes()
            for path in sorted(root.rglob("*")) if path.is_file()}


def test_the_rescore_writes_adjacent_rows_and_changes_no_stored_file(
        world) -> None:
    assert world.settled
    before = _snapshot(world.root)
    counts = settle.rescore_instant(world.root, world.data, world.other)
    assert counts == {"compared": 0, "equal": 0,
                      "written": len(world.settled), "present": 0}
    assert _snapshot(world.root) == before
    for date, send in world.settled:
        path = active_rows.instant_row_path(
            world.data, world.other.scoring_hash, date, send.trial_id)
        row = json.loads(path.read_text())
        assert row["trial_id"] == send.trial_id
        assert row["scoring_config_hash"] == world.other.scoring_hash
    # Repeatable: a second run writes nothing.
    again = settle.rescore_instant(world.root, world.data, world.other)
    assert again["written"] == 0
    assert again["present"] == len(world.settled)


def test_the_rescore_with_the_pinned_config_compares(world) -> None:
    counts = settle.rescore_instant(world.root, world.data, world.own)
    assert counts == {"compared": len(world.settled),
                      "equal": len(world.settled), "written": 0,
                      "present": 0}
    assert not (world.data / "instant-rows").exists()


def test_the_gap_of_each_settled_send_closes_with_the_rescore(world) -> None:
    active = world.other.scoring_hash

    def instant_gaps() -> list[str]:
        return [gap for gap in active_rows.missing_rows(
            world.root, world.data, active) if gap.startswith("instant")]

    assert len(instant_gaps()) == len(world.settled)
    settle.rescore_instant(world.root, world.data, world.other)
    assert instant_gaps() == []


def test_the_active_row_of_a_send(world) -> None:
    date, send = world.settled[0]
    result = instant_store.read_result_or_none(world.root, date,
                                               send.trial_id)
    assert active_rows.active_instant_row(
        world.data, date, send, result, world.own.scoring_hash) == result.row
    with pytest.raises(StoreError, match="sv day rescore"):
        active_rows.active_instant_row(world.data, date, send, result,
                                       world.other.scoring_hash)
    settle.rescore_instant(world.root, world.data, world.other)
    row = active_rows.active_instant_row(world.data, date, send, result,
                                         world.other.scoring_hash)
    assert row["scoring_config_hash"] == world.other.scoring_hash


def test_the_book_reads_the_row_it_is_given(world) -> None:
    settle.rescore_instant(world.root, world.data, world.other)
    marked = 0.123

    def marked_row(date, send, result):
        row = dict(active_rows.active_instant_row(
            world.data, date, send, result, world.other.scoring_hash))
        return {**row, "p": marked}

    book = instant_book.build_book(world.root, row_of=marked_row)
    for _date, send in world.settled:
        assert book.entry(send.trial_id).p == marked
    stored = instant_book.build_book(world.root)
    for date, send in world.settled:
        result = instant_store.read_result_or_none(world.root, date,
                                                   send.trial_id)
        assert stored.entry(send.trial_id).p == result.row["p"]


def test_a_different_row_at_the_path_raises(world) -> None:
    settle.rescore_instant(world.root, world.data, world.other)
    date, send = world.settled[0]
    path = active_rows.instant_row_path(
        world.data, world.other.scoring_hash, date, send.trial_id)
    row = json.loads(path.read_text())
    assert not active_rows.write_instant_row(
        world.data, world.other.scoring_hash, date, send.trial_id, row)
    with pytest.raises(StoreError, match="different row"):
        active_rows.write_instant_row(
            world.data, world.other.scoring_hash, date, send.trial_id,
            {**row, "p": 0.5 if row["p"] != 0.5 else 0.25})
