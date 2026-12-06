"""The ruled limits of spec AB1 (docs/specs/abuse-limits.md), through the
server.

D1: no cap of the process on bad passwords. D3: an IPv6 client counts by
its first 64 bits. D4: a cap on the instant sends of one client address.
D5: the share of guests in the instant sends of one date. Each client
address here comes from the last forwarded entry behind a loopback peer,
as it does behind the edge.
"""

import dataclasses
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from svc_fixture import (QUICK_PROOF, QUICK_PROOF_KEYS, QuickDigester,
                         build_service_fixture, make_vp1, mixed_wire_record)

from service import limits, settle
from service.config import ServiceConfigError, parse_service_config
from service.server import create_app

OPERATOR_TOKEN = "test-operator-token"
GOOD = "correct horse battery"
OTHER = "a second good password"
ORIGIN = {"origin": "https://testserver"}


def _app(config):
    return create_app(config, operator_token=OPERATOR_TOKEN,
                      digester=QuickDigester(), usual_passwords=frozenset(),
                      proof_keys=QUICK_PROOF_KEYS, proof_settings=QUICK_PROOF)


def _from(app, address: str) -> TestClient:
    """A browser behind the edge at one client address."""
    return TestClient(app, base_url="https://testserver",
                      headers={**ORIGIN, "x-forwarded-for": address},
                      client=("127.0.0.1", 50000))


def _proof(client, path: str) -> str:
    import altcha

    answer = client.get(path)
    assert answer.status_code == 200, answer.text
    challenge = altcha.Challenge.from_dict(answer.json())
    solution = altcha.solve_challenge(challenge)
    assert solution is not None
    return altcha.Payload(challenge, solution).to_base64()


def _sign_up(client, name: str) -> None:
    answer = client.post("/api/signup", json={
        "username": name, "password": GOOD, "agrees_public": True,
        "proof": _proof(client, "/api/signup/challenge")})
    assert answer.status_code == 201, answer.text


def _guest(client) -> None:
    answer = client.post("/api/guest", json={
        "proof": _proof(client, "/api/guest/challenge"),
        "agrees_public": True})
    assert answer.status_code == 201, answer.text


def _instant_config(tmp_path: Path, *, day_cap: int = 400,
                    guest_cap: int | None = 400):
    fixture = make_vp1(build_service_fixture(tmp_path), tmp_path)
    return fixture, dataclasses.replace(
        fixture["service_config"], signup="open", instant="open",
        instant_day_cap=day_cap, instant_guest_day_cap=guest_cap)


def _start(client):
    return client.post("/api/instant/start")


def _send(client, trial: dict):
    return client.post(
        f"/api/instant/{trial['date']}/{trial['trial_id']}/send",
        json=mixed_wire_record())


def _play(client) -> None:
    trial = _start(client)
    assert trial.status_code == 200, trial.text
    sent = _send(client, trial.json())
    assert sent.status_code == 200, sent.text


# -- D1: no cap of the process on bad passwords ------------------------


def test_bad_passwords_from_many_addresses_stop_no_sign_in(tmp_path) -> None:
    """300 bad passwords from 30 addresses, each at its own cap, were
    more than the cap of the process of before (200). A good pair from a
    31st address signs in."""
    fixture = build_service_fixture(tmp_path)
    app = _app(dataclasses.replace(fixture["service_config"], signup="open"))
    _sign_up(_from(app, "198.51.100.1"), "alice")
    for number in range(30):
        client = _from(app, f"203.0.113.{number}")
        for _ in range(limits.CLIENT_CAP):
            answer = client.post("/api/signin", json={
                "username": f"nobody-{number}", "password": OTHER})
            assert answer.status_code == 401
        refused = client.post("/api/signin", json={
            "username": f"nobody-{number}", "password": OTHER})
        assert refused.status_code == 429
    good = _from(app, "198.51.100.31").post(
        "/api/signin", json={"username": "alice", "password": GOOD})
    assert good.status_code == 200, good.text


def test_a_limiter_with_no_process_cap_counts_each_key() -> None:
    now = [0.0]
    limiter = limits.WindowLimiter(client_cap=2, global_cap=None,
                                   clock=lambda: now[0])
    for number in range(500):
        key = f"key-{number}"
        assert limiter.allowed(key)
        limiter.record(key)
        limiter.record(key)
        assert not limiter.allowed(key)
    now[0] = limits.WINDOW_SECONDS
    assert limiter.allowed("key-0")
    # The table of keys drops the keys with no use in the window when it
    # doubles, thus it stays at most two times the live keys.
    for number in range(600):
        limiter.record(f"new-{number}")
    assert not any(key.startswith("key-") for key in limiter._by_key)
    assert len(limiter._by_key) == 600


# -- D3: an IPv6 client counts by its first 64 bits --------------------


@pytest.mark.parametrize("peer, forwarded, key", [
    ("127.0.0.1", "2001:db8:1:2:aaaa::1", "2001:db8:1:2::/64"),
    ("127.0.0.1", "2001:db8:1:2:bbbb::9", "2001:db8:1:2::/64"),
    ("127.0.0.1", "2001:db8:1:3::1", "2001:db8:1:3::/64"),
    ("2001:db8:5:6::7", None, "2001:db8:5:6::/64"),
    ("127.0.0.1", "::ffff:203.0.113.9", "203.0.113.9"),
    ("127.0.0.1", "203.0.113.9", "203.0.113.9"),
    ("198.51.100.4", "203.0.113.9", "198.51.100.4"),
    ("::1", "2001:db8::1", "2001:db8::/64"),
    ("testclient", None, "testclient"),
    (None, None, "unknown"),
])
def test_the_client_key_of_an_address(peer, forwarded, key) -> None:
    assert limits.client_key(peer, forwarded) == key


def test_two_addresses_of_one_ipv6_network_share_a_cap(tmp_path) -> None:
    fixture = build_service_fixture(tmp_path)
    app = _app(dataclasses.replace(fixture["service_config"], signup="open"))
    for number in range(limits.CLIENT_CAP):
        answer = _from(app, f"2001:db8:7:7::{number + 1:x}").post(
            "/api/signin", json={"username": f"nobody-{number}",
                                 "password": OTHER})
        assert answer.status_code == 401
    same_network = _from(app, "2001:db8:7:7:ffff::1").post(
        "/api/signin", json={"username": "nobody-x", "password": OTHER})
    assert same_network.status_code == 429
    other_network = _from(app, "2001:db8:7:8::1").post(
        "/api/signin", json={"username": "nobody-x", "password": OTHER})
    assert other_network.status_code == 401


# -- D4: the instant sends of one client address -----------------------


def test_the_owners_of_one_address_share_the_address_cap(
        tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(limits, "INSTANT_ADDRESS_CAP", 3)
    _, config = _instant_config(tmp_path)
    app = _app(config)
    first = _from(app, "203.0.113.5")
    _guest(first)
    second = _from(app, "203.0.113.5")
    _sign_up(second, "bob")
    _play(first)
    _play(first)
    _play(second)
    # The fourth send of the address: the start is refused.
    refused = _start(second)
    assert refused.status_code == 429
    assert refused.json() == {"cause": "instant-limit"}
    other = _from(app, "203.0.113.6")
    _guest(other)
    _play(other)


def test_a_send_at_the_address_cap_pays_for_no_encode(
        tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(limits, "INSTANT_ADDRESS_CAP", 1)
    _, config = _instant_config(tmp_path)
    app = _app(config)
    client = _from(app, "203.0.113.5")
    _guest(client)
    second = _from(app, "203.0.113.5")
    _guest(second)
    held = _start(second).json()
    _play(client)
    encodes: list[int] = []
    monkeypatch.setattr(settle, "encode_submission",
                        lambda *_a, **_k: encodes.append(1))
    refused = _send(second, held)
    assert refused.status_code == 429
    assert refused.json() == {"cause": "instant-limit"}
    assert encodes == []


def test_the_address_cap_is_40_in_24_hours() -> None:
    assert limits.INSTANT_ADDRESS_CAP == 40
    assert limits.INSTANT_ADDRESS_WINDOW_SECONDS == 24 * 60 * 60


# -- D5: the share of guests -------------------------------------------


def test_guest_sends_stop_at_the_guest_share(tmp_path) -> None:
    _, config = _instant_config(tmp_path, day_cap=4, guest_cap=2)
    app = _app(config)
    for number in range(2):
        client = _from(app, f"203.0.113.{number}")
        _guest(client)
        _play(client)
    late = _from(app, "203.0.113.9")
    _guest(late)
    refused = _start(late)
    assert refused.status_code == 503
    assert refused.json() == {"cause": "instant-full"}
    account = _from(app, "203.0.113.10")
    _sign_up(account, "carol")
    _play(account)
    _play(account)
    full = _start(account)
    assert full.status_code == 503
    assert full.json() == {"cause": "instant-full"}


def test_a_guest_trial_that_started_before_the_share_is_refused(
        tmp_path) -> None:
    _, config = _instant_config(tmp_path, day_cap=4, guest_cap=1)
    app = _app(config)
    early = _from(app, "203.0.113.1")
    _guest(early)
    held = _start(early).json()
    other = _from(app, "203.0.113.2")
    _guest(other)
    _play(other)
    refused = _send(early, held)
    assert refused.status_code == 503
    assert refused.json() == {"cause": "instant-full"}


def _raw(**changes) -> dict:
    raw = {"config_version": 1, "player": "ade",
           "scoring_config": "s.json", "data_root": "d", "store_root": "s",
           "port": 8000, "beacon": {"kind": "fake"},
           "instant": "open", "instant_day_cap": 8000,
           "instant_guest_day_cap": 4000}
    raw.update(changes)
    return {key: value for key, value in raw.items() if value is not None}


def test_the_guest_share_parses() -> None:
    config = parse_service_config(_raw(), "test")
    assert config.instant_guest_day_cap == 4000


@pytest.mark.parametrize("changes, words", [
    ({"instant_guest_day_cap": None}, "needs instant_guest_day_cap"),
    ({"instant_guest_day_cap": 8001}, "more than instant_day_cap"),
    ({"instant_guest_day_cap": 0}, "integer of 1 or more"),
    ({"instant_guest_day_cap": True}, "integer of 1 or more"),
])
def test_the_guest_share_refuses(changes, words) -> None:
    with pytest.raises(ServiceConfigError, match=words):
        parse_service_config(_raw(**changes), "test")


def test_accounts_mode_needs_no_guest_share() -> None:
    config = parse_service_config(
        _raw(instant="accounts", instant_guest_day_cap=None), "test")
    assert config.instant_guest_day_cap is None


def test_open_mode_with_no_guest_share_does_not_start(tmp_path) -> None:
    _, config = _instant_config(tmp_path, guest_cap=None)
    with pytest.raises(ServiceConfigError, match="instant_guest_day_cap"):
        _app(config)
