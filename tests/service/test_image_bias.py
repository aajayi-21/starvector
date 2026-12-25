"""The image bias command (spec IB1): what it reads, and what it writes.

The frozen-store tests are the fence of spec SC1 for this command: it
reads a trial store and a pool, and each stored file comes out with
the bytes that it had. The command writes below data/image-bias/ and
in no other directory.
"""

import dataclasses
import json
import os
import shutil
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from frozen_fixture import (frozen_stores, holds_instant, manifest_of,
                            read_lineage, replay_providers)
from sv_world import config_file
from svc_fixture import FIXED_CLOCK, build_service_fixture, mixed_wire_record

from pipeline.config import load_scoring_config
from providers.cache_only import ProviderCacheMiss
from service import active_rows, image_bias, instant_store, store
from service import image_bias_stat as stat
from service.config import ServiceConfig
from service.day import close_day, open_day, reveal_day

ARTIFACT_PREFIX = "pool/data/image-bias/"


@pytest.fixture(params=frozen_stores(), ids=lambda path: path.name)
def frozen(request) -> Path:
    return request.param


@pytest.fixture
def world(frozen, tmp_path, monkeypatch) -> SimpleNamespace:
    """A copy of one frozen world, with the copy as the working
    directory: the stored paths are relative, as in a deployment."""
    copy = tmp_path / "world"
    shutil.copytree(frozen / "world", copy)
    monkeypatch.chdir(copy)
    lineage = read_lineage(frozen)
    return SimpleNamespace(
        frozen=frozen, lineage=lineage, copy=copy,
        root=Path(lineage["store_root"]), data=Path(lineage["data_root"]),
        providers=replay_providers(frozen),
        config=ServiceConfig(
            player="ade", scoring_config=sorted(lineage["configs"])[0],
            data_root=lineage["data_root"],
            store_root=lineage["store_root"], port=8399))


def _expected_sends(root: Path, data: Path, scoring_hash: str,
                    candidate: bool = False) -> dict[str, int]:
    """The sends that the command reads for one scoring hash, counted
    from the store with the rules of spec IB1 section 4 and spec CC2
    section 3: a day reads when each of its sends has a row of the
    configuration, pinned or adjacent, and an instant send when it has
    such a row. A candidate reads each send."""
    daily = 0
    for day in store.list_days(root):
        record = store.read_day_record(root, day)
        if record.status != "revealed":
            continue
        held = set(store.list_quarantined(root, day))
        players = [player for player in store.list_submissions(root, day)
                   if player not in held]
        if candidate or all(
                active_rows.daily_row_path(root, record, player,
                                           scoring_hash).is_file()
                for player in players):
            daily += len(players)
    instant = 0
    for date in instant_store.list_dates(root):
        for trial_id in instant_store.list_trials(root, date):
            send = instant_store.read_send_or_none(root, date, trial_id)
            result = instant_store.read_result_or_none(root, date, trial_id)
            if send is None or result is None:
                continue
            if candidate or send.scoring_config_hash == scoring_hash \
                    or active_rows.instant_row_path(
                        data, scoring_hash, date, trial_id).is_file():
                instant += 1
    return {"daily": daily, "instant": instant, "all": daily + instant}


def _run(world: SimpleNamespace, path: str,
         candidate: bool = False) -> image_bias.ImageBiasResult:
    return image_bias.build_image_bias(
        world.config, config_path=path, providers=world.providers,
        candidate=candidate, clock=lambda: FIXED_CLOCK)


def test_the_command_changes_no_stored_file(world) -> None:
    """Spec SC1: the store, the pool, and each data directory come out
    with the bytes that they had. The new files are the artifact."""
    before = manifest_of(world.copy)
    read = 0
    for path, values in sorted(world.lineage["configs"].items()):
        expected = _expected_sends(world.root, world.data,
                                   values["scoring_config_hash"])
        result = _run(world, path)
        assert result.sends == expected
        # The self-check compared each send that was read: a moved hash
        # reads nothing, and the counts catch that.
        assert result.compared == expected["all"] > 0
        read += result.compared
    after = manifest_of(world.copy)
    assert {name: digest for name, digest in after.items()
            if not name.startswith(ARTIFACT_PREFIX)} == before
    new = sorted(name for name in after if name not in before)
    assert new and all(name.startswith(ARTIFACT_PREFIX) for name in new)
    # Two lineage configs, and each one has its own directory.
    assert len({name.rsplit("/", 1)[0] for name in new}) \
        == len(world.lineage["configs"])
    assert read > 0


def test_a_second_run_gives_the_same_bytes(world) -> None:
    path = sorted(world.lineage["configs"])[-1]
    first = _run(world, path)
    before = manifest_of(first.directory)
    second = _run(world, path)
    assert second.directory == first.directory
    assert manifest_of(second.directory) == before
    assert sorted(before) == ["images.jsonl", "meta.json", "sums.all.npy",
                              "sums.daily.npy", "sums.instant.npy"]


def test_an_open_day_and_an_unsettled_trial_are_not_read(world) -> None:
    path = "scoring-config-channels.json"
    result = _run(world, path)
    meta = json.loads((result.directory / "meta.json").read_text())
    statuses = [store.read_day_record(world.root, day).status
                for day in store.list_days(world.root)]
    assert "open" in statuses
    assert meta["not_read"]["days_of_a_different_status"] \
        == sum(1 for status in statuses if status != "revealed")
    # The day of the other lineage config reads with its adjacent rows
    # (spec CC2 section 3.1), thus each revealed day is read.
    assert meta["not_read"]["days_of_a_different_preparation"] == {}
    assert meta["not_read"]["days_with_a_missing_row"] == 0
    assert meta["days_read"] == sum(
        1 for status in statuses if status == "revealed")
    assert meta["rows_read"]["adjacent"] > 0
    assert meta["candidate"] is False
    if holds_instant(world.frozen):
        assert meta["not_read"]["instant_sends_with_no_result"] == 1
        assert meta["sends"]["instant"]["sends"] > 0
    else:
        assert meta["sends"]["instant"]["sends"] == 0
    assert meta["analysis_only"] is True
    assert meta["provider_posts"] == 0
    assert meta["parameters"]["top_count"]["value"] == 10


def test_the_artifact_holds_the_table_of_the_spec(world) -> None:
    path = "scoring-config-channels.json"
    result = _run(world, path)
    meta = json.loads((result.directory / "meta.json").read_text())
    rows = [json.loads(line) for line in
            (result.directory / "images.jsonl").read_text().splitlines()]
    count = meta["pool_image_count"]
    assert len(rows) == count
    assert meta["surfaces"] == ["fused", "element", "outline",
                                "element_raw", "outline_raw"]
    assert meta["statistics"] == list(stat.STATISTICS)
    sums = {name: np.load(result.directory / f"sums.{name}.npy")
            for name in meta["sets"]}
    for name, array in sums.items():
        assert array.shape == (5, len(stat.STATISTICS), count)
        assert array.dtype == np.float64
    # Each send counts for each image that is not in the group of its
    # target, thus the counted cells of the fused surface sum to this.
    sends = meta["sends"]["all"]["sends"]
    counted = int(sums["all"][0, 0].sum())
    assert count * sends - 3 * sends <= counted < count * sends
    # The sets of sends have no shared send, thus the plain sums add.
    assert np.allclose(sums["all"][:, :5],
                       sums["daily"][:, :5] + sums["instant"][:, :5])
    # The image rows hold the columns of the table for each surface.
    first = rows[0]
    assert set(first) == {"image_id", "group_id", "decoy_count",
                          "commonness", "target", "daily", "instant", "all"}
    assert set(first["all"]["fused"]) == set(stat.COLUMNS)
    assert set(first["commonness"]) == {"element", "outline"}
    targets = sum(row["target"]["all"]["sends"] for row in rows)
    assert targets == sends
    assert sum(row["target"]["days"] for row in rows) == meta["days_read"]
    # The values of the candidate score minus 0.5 sum to zero across a
    # pool of groups of one, thus the sum row is near zero in total.
    assert abs(float(sums["all"][0, 1].sum())) < sends
    # No player name and no text of a send is in the artifact.
    text = (result.directory / "images.jsonl").read_text() \
        + (result.directory / "meta.json").read_text()
    for day in store.list_days(world.root):
        for player in store.list_submissions(world.root, day):
            assert f'"{player}"' not in text


class _MissesEach:
    """An encoder slot with the hash of a wired slot and no vector."""

    def __init__(self, wired: object) -> None:
        self.config_hash = wired.config_hash

    def encode_images(self, images):
        raise ProviderCacheMiss("no vector for a sketch")

    def encode_texts(self, texts):
        raise ProviderCacheMiss("no vector for a text")


def test_a_miss_stops_the_command_and_writes_no_file(world) -> None:
    path = "scoring-config-channels.json"
    providers = dict(world.providers)
    providers["sketch_encoder"] = _MissesEach(providers["sketch_encoder"])
    before = manifest_of(world.copy)
    with pytest.raises(image_bias.ImageBiasRefusal) as refusal:
        image_bias.build_image_bias(world.config, config_path=path,
                                    providers=providers)
    text = str(refusal.value)
    assert "not in the provider cache" in text
    assert "No file was written" in text
    # Each send with a sketch is named by its mode, date, and trial.
    assert text.count("\n  daily ") >= 1
    assert manifest_of(world.copy) == before


def test_a_row_that_does_not_come_again_stops_the_command(
        world, monkeypatch) -> None:
    path = "scoring-config-channels.json"
    real = image_bias.send_surfaces

    def shifted(record, wired):
        surfaces = real(record, wired)
        # A different fused vector: the stored counts do not come again.
        surfaces[image_bias.FUSED] = -surfaces[image_bias.FUSED]
        return surfaces

    monkeypatch.setattr(image_bias, "send_surfaces", shifted)
    before = manifest_of(world.copy)
    with pytest.raises(image_bias.ImageBiasRefusal,
                       match="does not give the stored row again"):
        _run(world, path)
    assert manifest_of(world.copy) == before


def test_a_day_with_a_missing_row_is_counted_and_not_read(world) -> None:
    """Spec CC2 section 3.1: the days of the channels config have no
    row of the plain config. Each such day is counted and not read, and
    the day of the plain config reads with its pinned rows."""
    path = "scoring-config.json"
    scoring_hash = world.lineage["configs"][path]["scoring_config_hash"]
    result = _run(world, path)
    meta = json.loads((result.directory / "meta.json").read_text())
    pinned_days = []
    other_days = []
    for day in store.list_days(world.root):
        record = store.read_day_record(world.root, day)
        if record.status != "revealed":
            continue
        (pinned_days if record.scoring_config_hash == scoring_hash
         else other_days).append(day)
    assert pinned_days and other_days
    assert meta["days_read"] == len(pinned_days)
    assert meta["not_read"]["days_with_a_missing_row"] == len(other_days)
    # A send with a quarantine record has no row, and it is counted as
    # such a send.
    assert meta["not_read"]["daily_sends_with_no_row"] == sum(
        len(set(store.list_submissions(world.root, day))
            - set(store.list_quarantined(world.root, day)))
        for day in other_days)
    assert meta["rows_read"]["adjacent"] == 0
    assert result.sends_with_no_row >= len(other_days)
    assert result.config_path == path


def test_the_command_line_names_the_rescore_for_a_missing_row(
        world, capsys, monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(image_bias, "cache_only_providers",
                        lambda config, data_root: world.providers)
    moved = dataclasses.replace(world.config,
                                scoring_config="scoring-config.json")
    code = image_bias.main(
        ["--service-config", str(config_file(tmp_path, moved))])
    printed = capsys.readouterr()
    assert code == 0, printed.err
    assert "image-bias rows pinned=" in printed.out
    assert "have no row of the wired configuration. Write the rows " \
           "with: sv day rescore --config scoring-config.json" in printed.out


def test_the_candidate_flag_reads_each_send_with_no_row(world) -> None:
    """Spec CC2 section 3.2: each settled send of the wired preparation
    gets a score with the config, with no row and no self-check, and the
    table goes in a directory of its own."""
    path = "scoring-config.json"
    scoring_hash = world.lineage["configs"][path]["scoring_config_hash"]
    before = manifest_of(world.copy)
    result = _run(world, path, candidate=True)
    meta = json.loads((result.directory / "meta.json").read_text())
    assert result.sends == _expected_sends(world.root, world.data,
                                           scoring_hash, candidate=True)
    assert result.compared == 0 and result.candidate is True
    assert meta["candidate"] is True
    assert meta["rows_read"] == {"pinned": 0, "adjacent": 0}
    assert meta["self_check"] == {"compared": 0, "equal": 0}
    assert meta["not_read"]["days_with_a_missing_row"] == 0
    after = manifest_of(world.copy)
    assert {name: digest for name, digest in after.items()
            if not name.startswith(ARTIFACT_PREFIX)} == before
    checked = _run(world, path)
    assert checked.directory != result.directory


def test_a_candidate_with_each_row_gives_the_table_of_the_rows(
        world) -> None:
    """With a row for each send, a candidate run reads the same sends,
    and the target counts of the scores equal the stored counts: the two
    tables have the same bytes."""
    path = "scoring-config-channels.json"
    checked = _run(world, path)
    candidate = _run(world, path, candidate=True)
    if checked.sends != candidate.sends:
        pytest.skip("this world has a send with no row of the config")
    for name in ("images.jsonl", "sums.all.npy", "sums.daily.npy",
                 "sums.instant.npy"):
        assert (checked.directory / name).read_bytes() \
            == (candidate.directory / name).read_bytes()


def test_no_send_of_the_lineage_stops_the_command(world) -> None:
    path = "scoring-config-channels.json"
    with pytest.raises(image_bias.ImageBiasRefusal, match="no settled send"):
        image_bias.build_image_bias(
            world.config, config_path=path, providers=world.providers,
            from_date="2030-01-01")


# ---- the command line, on a world of fake providers ----

DAY = "2026-08-12"


def _revealed_world(tmp_path: Path) -> dict:
    fixture = build_service_fixture(tmp_path)
    config = fixture["service_config"]
    open_day(config, date=DAY, clock=lambda: FIXED_CLOCK,
             pick_seed="a" * 32, secret="b" * 64)
    for position, player in enumerate(("ade", "bru", "cy")):
        record = {**mixed_wire_record(),
                  "impressions": [f"impression {position}", "a far ridge"]}
        store.write_once_json(
            store.submission_path(fixture["store"], DAY, player),
            {"day": DAY, "player": player, "trial_id": f"{position}" * 32,
             "received_at": FIXED_CLOCK, "record": record})
    close_day(config, clock=lambda: FIXED_CLOCK)
    reveal_day(config, clock=lambda: FIXED_CLOCK)
    fixture["service_config_path"] = str(config_file(tmp_path, config))
    return fixture


def test_the_command_line_writes_the_table_and_prints_no_image(
        tmp_path, capsys, monkeypatch) -> None:
    fixture = _revealed_world(tmp_path)
    monkeypatch.setenv("OPENROUTER_API_KEY", "a-key-that-is-not-read")
    monkeypatch.setenv("VOYAGE_API_KEY", "a-key-that-is-not-read")
    before = manifest_of(fixture["store"])
    code = image_bias.main(
        ["--service-config", fixture["service_config_path"]])
    printed = capsys.readouterr()
    assert code == 0, printed.err
    # The command removed each provider key from its own environment.
    assert "OPENROUTER_API_KEY" not in os.environ
    assert "VOYAGE_API_KEY" not in os.environ
    assert "image-bias sends daily=3  instant=0  all=3" in printed.out
    assert "self-check compared=3 equal=3" in printed.out
    for image_id in fixture["image_ids"]:
        assert image_id not in printed.out and image_id not in printed.err
    assert manifest_of(fixture["store"]) == before
    directory = Path(printed.out.strip().splitlines()[-1]
                     .removeprefix("image-bias wrote "))
    meta = json.loads((directory / "meta.json").read_text())
    assert meta["analysis_only"] is True
    assert meta["sends"]["daily"] == {
        "sends": 3, "owners": 3, "first_date": DAY, "last_date": DAY}
    rows = [json.loads(line) for line in
            (directory / "images.jsonl").read_text().splitlines()]
    assert [row["image_id"] for row in rows] == list(fixture["image_ids"])
    target = store.read_day_record(fixture["store"], DAY).target_id
    for row in rows:
        fused = row["all"]["fused"]
        if row["image_id"] == target:
            # The three sends have this image as their target: no
            # counted cell, and no image bias.
            assert fused["count"] == 0 and fused["bias"] is None
            assert row["target"] == {
                "days": 1, "daily": row["target"]["daily"],
                "instant": {"sends": 0, "mean": None},
                "all": row["target"]["all"]}
            assert row["target"]["all"]["sends"] == 3
            assert 0.0 < row["target"]["all"]["mean"] < 1.0
        else:
            assert fused["count"] == 3 and fused["owners"] == 3
            assert -0.5 < fused["bias"] < 0.5
            assert fused["se_owner"] is not None


def test_the_command_line_stops_with_one_for_a_miss(
        tmp_path, capsys, monkeypatch) -> None:
    fixture = _revealed_world(tmp_path)
    monkeypatch.setenv("OPENROUTER_API_KEY", "a-key-that-is-not-read")
    wired = image_bias.cache_only_providers

    def misses(config, data_root):
        slots = wired(config, data_root)
        return {name: _MissesEach(slot) for name, slot in slots.items()}

    monkeypatch.setattr(image_bias, "cache_only_providers", misses)
    data = Path(fixture["service_config"].data_root)
    code = image_bias.main(
        ["--service-config", fixture["service_config_path"]])
    printed = capsys.readouterr()
    assert code == 1
    assert "3 send(s) have a vector that is not in the provider cache" \
        in printed.err
    assert f"daily {DAY} {'0' * 32}" in printed.err
    assert not (data / "image-bias").exists()
    assert printed.out == ""


def test_the_wiring_of_the_production_config_sends_nothing(
        tmp_path, monkeypatch) -> None:
    """The scoring config of production names the OpenRouter slots. The
    wiring with no network gives the encoders of the close, with the
    slot hashes of the config, and an empty cache raises a miss."""
    repo = Path(__file__).resolve().parents[2]
    monkeypatch.setenv("OPENROUTER_API_KEY", "a-key-that-is-not-read")
    config = load_scoring_config(
        repo / "configs" / "scoring" / "prod-wit-mixed.json")
    slots = image_bias.cache_only_providers(config, tmp_path)
    assert config.providers.sketch_encoder.provider == "openrouter"
    with pytest.raises(ProviderCacheMiss):
        slots["text_encoder"].encode_texts(["a red barn"])
    with pytest.raises(ProviderCacheMiss):
        slots["sketch_encoder"].encode_images([b"\x89PNG\r\n\x1a\n-test"])
    assert not list(tmp_path.rglob("*"))


def test_a_provider_with_no_offline_wiring_is_refused(tmp_path) -> None:
    repo = Path(__file__).resolve().parents[2]
    config = load_scoring_config(
        repo / "configs" / "scoring" / "prod-wit-mixed.json")
    slot = dataclasses.replace(config.providers.sketch_encoder,
                               provider="voyage")
    moved = dataclasses.replace(config, providers=dataclasses.replace(
        config.providers, sketch_encoder=slot))
    with pytest.raises(image_bias.ImageBiasRefusal, match="no wiring"):
        image_bias.cache_only_providers(moved, tmp_path)
