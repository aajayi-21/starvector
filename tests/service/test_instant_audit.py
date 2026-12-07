"""The instant audit command (spec IA1): what it reads, and what it prints.

The frozen-store tests are the fence of spec SC1 for this command: it
reads a trial store, and each stored file comes out with the bytes that
it had. The command writes no file at all. The world of fake providers
holds the conditions of the two sections: an account with many trials,
a guest, a guest that an account claimed, a send with no sketch, and a
send with no result.
"""

import dataclasses
import os
import re
import shutil
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from fastapi.testclient import TestClient
from frozen_fixture import (frozen_stores, holds_instant, manifest_of,
                            read_lineage, replay_providers)
from sv_world import config_file
from svc_fixture import (QUICK_PROOF, QUICK_PROOF_KEYS, QuickDigester,
                         build_service_fixture, make_vp1)

from providers.cache_only import ProviderCacheMiss
from service import (guests, image_bias, instant_audit, instant_store,
                     scoring)
from service import instant_audit_stat as stat
from service.config import ServiceConfig
from service.server import create_app

OPERATOR_TOKEN = "test-operator-token"
GOOD = "correct horse battery"
ORIGIN = {"origin": "https://testserver"}
LONG_HEX = re.compile(r"[0-9a-f]{64}")


# ---- each frozen store ----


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
        root=Path(lineage["store_root"]),
        providers=replay_providers(frozen),
        config=ServiceConfig(
            player="ade", scoring_config=sorted(lineage["configs"])[0],
            data_root=lineage["data_root"],
            store_root=lineage["store_root"], port=8399))


def _stored_counts(root: Path) -> dict[str, int]:
    """The settled trials, the sends with no result, and the starts with
    no send, counted from the files of the store."""
    counts = {"settled": 0, "sends_with_no_result": 0,
              "starts_with_no_send": 0}
    for date in instant_store.list_dates(root):
        for trial_id in instant_store.list_trials(root, date):
            if instant_store.read_send_or_none(root, date, trial_id) is None:
                counts["starts_with_no_send"] += 1
            elif instant_store.read_result_or_none(
                    root, date, trial_id) is None:
                counts["sends_with_no_result"] += 1
            else:
                counts["settled"] += 1
    return counts


def _first_line(counts: dict[str, int]) -> str:
    return ("instant-audit " + " ".join(
        f"{name}={counts[name]}" for name in (
            "settled", "sends_with_no_result", "starts_with_no_send")))


def _lineage_config(world: SimpleNamespace, trial) -> str:
    return next(path for path, values in world.lineage["configs"].items()
                if values["scoring_config_hash"] == trial.scoring_config_hash)


def test_the_audit_changes_no_stored_file_and_makes_no_file(world) -> None:
    """Spec SC1 and decision D2: the store, the pool, and each data
    directory come out with the bytes that they had, and no file is
    new. Each section of the command is in the check."""
    before = manifest_of(world.copy)
    lines = instant_audit.audit_lines(world.config)
    collected = instant_audit.collect_trials(world.root)
    read = 0
    for trial in collected.trials:
        instant_audit.audit_lines(world.config, owner=trial.owner)
        if trial.strokes == 0:
            continue
        instant_audit.audit_lines(
            world.config, like=trial.trial_code,
            config_path=_lineage_config(world, trial),
            providers=world.providers)
        read += 1
    assert manifest_of(world.copy) == before
    assert lines[0] == _first_line(_stored_counts(world.root))
    if holds_instant(world.frozen):
        assert read > 0
    else:
        assert lines == [
            "instant-audit settled=0 sends_with_no_result=0 "
            "starts_with_no_send=0",
            "instant-audit no settled instant trial: no summary"]


def test_a_trial_with_no_result_is_counted_and_not_read(world) -> None:
    if not holds_instant(world.frozen):
        pytest.skip("this frozen store has no instant trial")
    counts = _stored_counts(world.root)
    assert counts["sends_with_no_result"] == 1
    assert counts["starts_with_no_send"] == 1
    collected = instant_audit.collect_trials(world.root)
    assert len(collected.trials) == counts["settled"]
    assert collected.starts_with_no_send == 1
    assert sum(collected.pending.values()) == 1
    # Each trial that was read has a result record, and its score and
    # its target are those of that record.
    for trial in collected.trials:
        result = instant_store.read_result_or_none(
            world.root, trial.date, trial.trial_id)
        assert result is not None
        assert trial.score == result.row["p"]
        assert trial.target_id == result.target_id
    lines = instant_audit.audit_lines(world.config)
    assert "instant-audit lineage " in "\n".join(lines)
    assert sum(int(line.rsplit("=", 1)[1]) for line in lines
               if line.startswith("instant-audit lineage ")) \
        == counts["settled"]


def test_the_printed_text_holds_no_image_and_no_guest_digest(world) -> None:
    if not holds_instant(world.frozen):
        pytest.skip("this frozen store has no instant trial")
    collected = instant_audit.collect_trials(world.root)
    text = []
    for trial in collected.trials:
        text.extend(instant_audit.audit_lines(world.config,
                                              owner=trial.owner))
        if trial.strokes:
            text.extend(instant_audit.audit_lines(
                world.config, like=trial.trial_id,
                config_path=_lineage_config(world, trial),
                providers=world.providers))
    printed = "\n".join(text)
    # An image identifier and each stored digest have 64 hex
    # characters. A trial identifier has 32, and a lineage shows 8.
    assert LONG_HEX.search(printed) is None
    for trial in collected.trials:
        assert trial.target_id not in printed
        assert trial.target_id[:16] not in printed


# ---- a world of fake providers ----


def _sketch(lines: int, words: list[str] | None = None) -> dict:
    """A wire record with `lines` level strokes, and words or none."""
    return {
        "impressions": words or [],
        "canvas_strokes": [
            {"points": [[0.1, 0.1 + 0.8 * number / lines],
                        [0.5, 0.12 + 0.8 * number / lines],
                        [0.9, 0.1 + 0.8 * number / lines]],
             "group_id": None}
            for number in range(lines)],
        "groups": [], "relations": [], "pasted_text": None,
    }


def _words(words: list[str]) -> dict:
    return {"impressions": words, "canvas_strokes": [], "groups": [],
            "relations": [], "pasted_text": None}


def _proof(client, path: str) -> str:
    import altcha

    challenge = altcha.Challenge.from_dict(client.get(path).json())
    return altcha.Payload(
        challenge, altcha.solve_challenge(challenge)).to_base64()


def _client(app) -> TestClient:
    return TestClient(app, base_url="https://testserver", headers=ORIGIN)


def _guest(app) -> tuple[TestClient, str]:
    client = _client(app)
    made = client.post("/api/guest", json={
        "proof": _proof(client, "/api/guest/challenge"),
        "agrees_public": True})
    assert made.status_code == 201, made.text
    return client, made.json()["owner"]


def _sign_up(client, name: str) -> None:
    made = client.post("/api/signup", json={
        "username": name, "password": GOOD, "agrees_public": True,
        "proof": _proof(client, "/api/signup/challenge")})
    assert made.status_code == 201, made.text


def _play(client, app, wire: dict, settle: bool = True) -> dict:
    trial = client.post("/api/instant/start").json()
    sent = client.post(
        f"/api/instant/{trial['date']}/{trial['trial_id']}/send", json=wire)
    assert sent.status_code == 200, sent.text
    if settle:
        assert app.state.instant.tick() == 1
    return trial


@pytest.fixture(scope="module")
def play(tmp_path_factory) -> dict:
    base = tmp_path_factory.mktemp("instant-audit")
    fixture = make_vp1(build_service_fixture(base / "prod", dev_only=False,
                                             with_credits=True), base)
    config = dataclasses.replace(
        fixture["service_config"], signup="open", instant="open",
        instant_day_cap=400, instant_guest_day_cap=400)
    app = create_app(config, operator_token=OPERATOR_TOKEN,
                     digester=QuickDigester(), usual_passwords=frozenset(),
                     proof_keys=QUICK_PROOF_KEYS, proof_settings=QUICK_PROOF)
    root = Path(config.store_root)
    trials = {}
    opal = _client(app)
    _sign_up(opal, "opal")
    for lines in (2, 3, 4, 5, 6):
        trials[f"opal-{lines}"] = _play(opal, app, _sketch(lines))
    trials["opal-words"] = _play(opal, app, _words(["mist on a lake"]))
    guest, guest_id = _guest(app)
    trials["guest"] = _play(guest, app, _sketch(7, ["a quiet lake"]))
    claimed, claimed_id = _guest(app)
    trials["claimed-1"] = _play(claimed, app, _sketch(8))
    _sign_up(claimed, "ruby")
    trials["ruby-2"] = _play(claimed, app, _sketch(9))
    trials["pending"] = _play(guest, app, _sketch(10), settle=False)
    started = opal.post("/api/instant/start").json()
    return {"config": config, "root": root, "base": base,
            "trials": trials, "guest": guest_id, "claimed": claimed_id,
            "started": started, "image_ids": fixture["image_ids"],
            "service_config_path": str(config_file(base, config))}


def _code(play: dict, name: str) -> str:
    trial = play["trials"][name]
    start = instant_store.read_start_or_none(
        play["root"], trial["date"], trial["trial_id"])
    return start.trial_code


def _section(lines: list[str], head: str) -> list[str]:
    """The rows below the line that starts with head: each one starts
    with two spaces."""
    start = next(number for number, line in enumerate(lines)
                 if line.startswith(head))
    rows = []
    for line in lines[start + 1:]:
        if not line.startswith("  "):
            break
        rows.append(line)
    return rows


def test_the_summary_counts_each_settled_trial(play) -> None:
    lines = instant_audit.audit_lines(play["config"], min_trials=2)
    assert lines[0] == ("instant-audit settled=9 sends_with_no_result=1 "
                        "starts_with_no_send=1")
    assert lines[0] == _first_line(_stored_counts(play["root"]))
    text = "\n".join(lines)
    # opal, the guest, and ruby with the trial of the claimed guest.
    assert " owners=3" in text
    bins = next(line for line in lines
                if line.startswith("instant-audit bins "))
    counts = [int(part.split("=")[1]) for part in bins.split()[2:12]]
    assert len(counts) == 10 and sum(counts) == 9
    assert bins.endswith("equal_share=0.9")
    assert "instant-audit trials with strokes=8 " in text
    rows = _section(lines, "instant-audit owners with 2 or more")
    assert [row.split()[0] for row in rows] \
        == ["account:opal", "account:ruby"]
    assert rows[0].split()[1] == "trials=6"
    assert rows[1].split()[1] == "trials=2"
    # The floor is an argument: a larger one drops ruby.
    larger = instant_audit.audit_lines(play["config"], min_trials=3)
    assert [row.split()[0] for row in _section(
        larger, "instant-audit owners with 3 or more")] == ["account:opal"]
    # A different count of intervals is an argument too.
    four = instant_audit.audit_lines(play["config"], bins=4)
    assert next(line for line in four if " bins " in line).count("=") == 5


def test_the_owner_section_holds_each_settled_trial(play) -> None:
    lines = instant_audit.audit_lines(play["config"], owner="opal")
    rows = _section(lines, "instant-audit owner account:opal settled=6")
    names = ("opal-2", "opal-3", "opal-4", "opal-5", "opal-6", "opal-words")
    # The sequence of the sends, with not one trial removed.
    assert [row.split()[1] for row in rows] \
        == [_code(play, name) for name in names]
    assert [row.split()[3] for row in rows] \
        == ["strokes=2", "strokes=3", "strokes=4", "strokes=5", "strokes=6",
            "strokes=0"]
    assert rows[-1].endswith("impressions=1")
    scores = [float(row.split()[2].removeprefix("score=")) for row in rows]
    last = lines[-1]
    assert last.startswith("instant-audit owner account:opal mean=")
    assert f"mean={sum(scores) / len(scores):.4f}" in last
    # The owner with its type before it is the same owner.
    assert instant_audit.audit_lines(
        play["config"], owner="account:opal") == lines


def test_the_trials_of_a_claimed_guest_are_trials_of_the_account(
        play) -> None:
    lines = instant_audit.audit_lines(play["config"], owner="ruby")
    rows = _section(lines, "instant-audit owner account:ruby settled=2")
    assert [row.split()[1] for row in rows] \
        == [_code(play, "claimed-1"), _code(play, "ruby-2")]
    # The claimed guest is not an owner of its own.
    with pytest.raises(instant_audit.InstantAuditRefusal,
                       match="no settled instant trial"):
        instant_audit.audit_lines(play["config"], owner=play["claimed"])
    # A guest with no claim keeps its identifier, and its send with no
    # result is counted.
    guest = instant_audit.audit_lines(play["config"], owner=play["guest"])
    assert (f"instant-audit owner guest:{play['guest']} settled=1 "
            "sends_with_no_result=1") in guest
    with pytest.raises(instant_audit.InstantAuditRefusal):
        instant_audit.audit_lines(play["config"], owner="nobody")


def _expected_sequence(play: dict, named: str) -> list[tuple[str, float]]:
    """The other sketch trials by their similarity to the named one,
    from the vectors of the wired encoder."""
    wired = instant_audit.wire_with_no_network(play["config"], None, None)
    collected = instant_audit.collect_trials(play["root"])
    vectors = {}
    for trial in collected.trials:
        vector = instant_audit.sketch_vector(trial.record, wired)
        if vector is not None:
            vectors[trial.trial_code] = vector.astype(np.float64)
    rows = [(code, float(vector @ vectors[named]))
            for code, vector in vectors.items() if code != named]
    return sorted(rows, key=lambda row: -row[1])


def test_the_like_section_sorts_by_the_similarity(play) -> None:
    named = _code(play, "opal-4")
    lines = instant_audit.audit_lines(play["config"], like=named)
    head = (f"instant-audit like {named} candidates=7 with_no_sketch=1 "
            "of_a_different_lineage=0")
    assert head in lines
    rows = _section(lines, head)
    assert rows[0].split()[:2] == ["named", named]
    listed = rows[1:]
    expected = _expected_sequence(play, named)
    assert len(expected) == 7
    assert [row.split()[1] for row in listed] \
        == [code for code, _ in expected]
    similarity = [float(row.split()[0]) for row in listed]
    assert similarity == sorted(similarity, reverse=True)
    assert similarity == pytest.approx(
        [value for _, value in expected], abs=1e-4)
    # The named trial is not a row, and the send with no sketch and
    # the send with no result are not candidates.
    codes = {row.split()[1] for row in listed}
    assert named not in codes
    assert _code(play, "opal-words") not in codes
    assert _code(play, "pending") not in codes
    # The mean is the mean of the rows: the named trial is not in it.
    scores = [float(row.split()[-1].removeprefix("score=")) for row in listed]
    line = stat.mean_line(scores)
    assert lines[-1] == (
        f"instant-audit like rows=7 mean={line.mean:.4f} "
        f"standard_error={line.standard_error:.4f} "
        f"distance={line.distance:+.2f} (the named trial is not in this mean)")


def test_nearest_is_a_count_of_rows(play) -> None:
    named = _code(play, "opal-4")
    trial_id = play["trials"]["opal-4"]["trial_id"]
    # The trial identifier names the same trial as the code.
    lines = instant_audit.audit_lines(play["config"], like=trial_id,
                                      nearest=2)
    rows = _section(lines, f"instant-audit like {named} ")[1:]
    assert [row.split()[1] for row in rows] \
        == [code for code, _ in _expected_sequence(play, named)[:2]]
    assert lines[-1].startswith("instant-audit like rows=2 mean=")


def test_a_name_of_no_sketch_trial_stops_the_like_section(play) -> None:
    with pytest.raises(instant_audit.InstantAuditRefusal,
                       match="has no sketch"):
        instant_audit.audit_lines(play["config"],
                                  like=_code(play, "opal-words"))
    with pytest.raises(instant_audit.InstantAuditRefusal,
                       match="no settled instant trial has the code"):
        instant_audit.audit_lines(play["config"],
                                  like=_code(play, "pending"))
    for name, value in (("nearest", 0), ("min_trials", 0), ("bins", 0)):
        with pytest.raises(instant_audit.InstantAuditRefusal,
                           match="must be 1 or more"):
            instant_audit.audit_lines(play["config"], **{name: value})


def test_a_code_of_two_trials_stops_with_the_two_identifiers(play) -> None:
    collected = instant_audit.collect_trials(play["root"])
    first, second = collected.trials[0], collected.trials[1]
    twin = second._replace(trial_code=first.trial_code)
    with pytest.raises(instant_audit.InstantAuditRefusal) as refusal:
        instant_audit.named_trial((first, twin), first.trial_code)
    assert first.trial_id in str(refusal.value)
    assert second.trial_id in str(refusal.value)
    assert instant_audit.named_trial((first, twin), second.trial_id) is twin


class _MissesEach:
    """An encoder slot with the hash of a wired slot and no vector."""

    def __init__(self, wired: object) -> None:
        self.config_hash = wired.config_hash

    def encode_images(self, images):
        raise ProviderCacheMiss("no vector for a sketch")

    def encode_texts(self, texts):
        raise ProviderCacheMiss("no vector for a text")


def _missing(config, data_root):
    slots = _WIRED(config, data_root)
    return {name: _MissesEach(slot) for name, slot in slots.items()}


_WIRED = image_bias.cache_only_providers


def test_the_command_line_prints_the_audit_and_no_image(
        play, capsys, monkeypatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "a-key-that-is-not-read")
    monkeypatch.setenv("VOYAGE_API_KEY", "a-key-that-is-not-read")
    before = manifest_of(play["base"])
    named = _code(play, "opal-3")
    code = instant_audit.main(
        ["--service-config", play["service_config_path"], "--owner", "opal",
         "--like", named, "--nearest", "3", "--min-trials", "2"])
    printed = capsys.readouterr()
    assert code == 0, printed.err
    assert printed.err == ""
    # The command removed each provider key from its own environment.
    assert "OPENROUTER_API_KEY" not in os.environ
    assert "VOYAGE_API_KEY" not in os.environ
    assert printed.out.startswith(
        "instant-audit settled=9 sends_with_no_result=1 "
        "starts_with_no_send=1\n")
    assert "instant-audit owner account:opal settled=6" in printed.out
    assert f"instant-audit like {named} candidates=7" in printed.out
    assert "instant-audit like rows=3 mean=" in printed.out
    # No image identifier, no stored digest, and no guest digest.
    assert LONG_HEX.search(printed.out) is None
    for image_id in play["image_ids"]:
        assert image_id not in printed.out
    for guest in (play["guest"], play["claimed"]):
        record = guests.read_guest_or_none(play["root"], guest)
        assert record.token_hash not in printed.out
    # No file is new, and no stored file changed.
    assert manifest_of(play["base"]) == before


def test_the_command_line_stops_with_one_for_a_miss(
        play, capsys, monkeypatch) -> None:
    monkeypatch.setattr(image_bias, "cache_only_providers", _missing)
    before = manifest_of(play["base"])
    code = instant_audit.main(
        ["--service-config", play["service_config_path"],
         "--like", _code(play, "opal-3")])
    printed = capsys.readouterr()
    assert code == 1
    # No line of the audit, and each trial with a sketch is named.
    assert printed.out == ""
    assert "8 trial(s) have a sketch vector that is not in the provider " \
           "cache" in printed.err
    for name in ("opal-2", "guest", "claimed-1", "ruby-2"):
        trial = play["trials"][name]
        assert f"  {trial['date']} {trial['trial_id']}" in printed.err
    assert play["trials"]["opal-words"]["trial_id"] not in printed.err
    assert manifest_of(play["base"]) == before


def test_a_run_with_no_like_wires_no_provider(
        play, capsys, monkeypatch) -> None:
    def refuses(*arguments, **named):
        raise AssertionError("the summary wired a provider")

    monkeypatch.setattr(image_bias, "cache_only_providers", refuses)
    monkeypatch.setattr(scoring, "wire_for_close", refuses)
    code = instant_audit.main(
        ["--service-config", play["service_config_path"], "--owner", "ruby"])
    printed = capsys.readouterr()
    assert code == 0, printed.err
    assert "instant-audit owner account:ruby settled=2" in printed.out
    # A name of no trial stops before the wiring.
    code = instant_audit.main(
        ["--service-config", play["service_config_path"],
         "--like", "NOCODE"])
    printed = capsys.readouterr()
    assert code == 1 and printed.out == ""
    assert "refused: no settled instant trial has the code" in printed.err


def test_an_owner_of_no_trial_stops_with_one(play, capsys) -> None:
    code = instant_audit.main(
        ["--service-config", play["service_config_path"],
         "--owner", "nobody"])
    printed = capsys.readouterr()
    assert code == 1 and printed.out == ""
    assert "refused: the owner 'nobody' has no settled instant trial" \
        in printed.err
