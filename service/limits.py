"""The limits of the server (spec BR1 section 4, spec PL1 section 1).

The window limiter counts uses in a sliding window, for each key
and for the full process, and refuses when one of the two counts gets
to its cap. A limiter can have no count of the process (spec AB1 D1).
A cap of the process stops each client when one script fills it. Two
uses share it. A device code is eight characters from
a 31-character alphabet and lives ten minutes, thus a guess is hopeless
one at a time, and the limiter keeps it hopeless in bulk by counting
redemptions that do not succeed. Practice scoring spends provider
quota that a close needs, thus the limiter counts scores for each
player.

In memory, for one process: the server is one process (spec S2
ruling 1). A new start empties the counts, and that is not a hole a
guess can use - the global cap holds across each window.

The body cap and the record caps guard the paths that accept new
records. They do not enter Layer 0, which is frozen: a stored
submission must validate forever, whatever these values become.
"""

import asyncio
import ipaddress
import logging
import re
import threading
import time
from collections import deque
from collections.abc import Awaitable, Callable, MutableMapping
from dataclasses import dataclass, field
from typing import Any

WINDOW_SECONDS = 10 * 60
CLIENT_CAP = 10
GLOBAL_CAP = 200

# The body cap: the record caps below at about 40 bytes for a point
# fit in it, and so does the avatar cap of the store.
BODY_BYTE_CAP = 1_048_576
BODY_READ_SECONDS = 30.0

# The record caps. A worst-path zigzag costs about 0.08 ms for each
# point in Layer 0 (measured 2026-11-03), thus 1.6 s at most.
STROKE_CAP = 2_000
POINT_CAP = 20_000

# One page of the sends of a day (spec SS1 section 7.2). A page holds
# no more points than one send can, thus its answer is about the
# dimension of one body at the cap. A send with no stroke has no
# point, thus the page also has a count of entries (spec SS1 section
# 15, D2).
PAGE_ENTRY_CAP = 24

# The password counters (spec A2 section 9.2). Failures for a client
# address and for the process use the window and the two caps at the
# top of this module. A username has its own cap (decision D10), and
# the accounts made have a window and two caps of their own (decision
# D11).
NAME_FAILURE_CAP = 10
SIGNUP_WINDOW_SECONDS = 24 * 60 * 60
SIGNUP_CLIENT_CAP = 10
SIGNUP_GLOBAL_CAP = 1_000
_NAME_KEY = re.compile(r"[a-z0-9-]{1,64}")

# The instant trial (spec IM1 section 6). The two day caps are ruling 5
# of that spec: the sends of one owner on one UTC date. The server
# counts them from the store, thus they are not window counters. The
# cap of all owners is a value of the server configuration (decision
# D4), because the owner sets it from a budget.
INSTANT_GUEST_DAY_CAP = 5
INSTANT_ACCOUNT_DAY_CAP = 20

# The guests made (spec IM1 decision D5): the values of the sign-up
# caps, with a counter of their own.
GUEST_WINDOW_SECONDS = 24 * 60 * 60
GUEST_CLIENT_CAP = 10
GUEST_GLOBAL_CAP = 1_000

# The instant sends of one client address (spec AB1 D4): the stored
# sends of each owner behind that address, in a window of 24 hours. The
# limiter has no count of the process, because instant_day_cap is that
# count.
INSTANT_ADDRESS_WINDOW_SECONDS = 24 * 60 * 60
INSTANT_ADDRESS_CAP = 40

# The bits of an IPv6 address that name one client (spec AB1 D3). One
# network of a host has 2^64 addresses, thus one full address is not
# one client.
IPV6_CLIENT_BITS = 64

_BODY_TOO_LARGE = b'{"cause":"body-too-large"}'
BODY_TOO_SLOW = b'{"cause":"body-too-slow"}'

_INVITE_PATH = re.compile(r"/join/[^\s?\"]*")


@dataclass
class WindowLimiter:
    """Counts uses in a sliding window, for each key and in total.

    A container of counts in the shell: the handlers share one, and
    the lock serializes the threads that can touch it. With global_cap
    None the limiter counts for each key alone (spec AB1 D1).
    """

    window_seconds: float = WINDOW_SECONDS
    client_cap: int = CLIENT_CAP
    global_cap: int | None = GLOBAL_CAP
    clock: Callable[[], float] = time.monotonic
    _by_key: dict[str, deque] = field(default_factory=dict)
    _total: deque = field(default_factory=deque)
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _sweep_mark: int = 0

    def _trim(self, times: deque, now: float) -> None:
        while times and now - times[0] >= self.window_seconds:
            times.popleft()

    def allowed(self, key: str) -> bool:
        """The key can go again: the two counts are below their caps."""
        with self._lock:
            now = self.clock()
            self._trim(self._total, now)
            times = self._by_key.get(key)
            if times is not None:
                self._trim(times, now)
                if not times:
                    del self._by_key[key]
                    times = None
            client_count = 0 if times is None else len(times)
            return client_count < self.client_cap and (
                self.global_cap is None
                or len(self._total) < self.global_cap)

    def record(self, key: str) -> None:
        """Count one use, for the key and in total."""
        with self._lock:
            now = self.clock()
            self._by_key.setdefault(key, deque()).append(now)
            if self.global_cap is not None:
                self._total.append(now)
            bound = self._sweep_mark if self.global_cap is None \
                else self.global_cap
            if len(self._by_key) > bound:
                self._sweep(now)
                self._sweep_mark = 2 * len(self._by_key)

    def _sweep(self, now: float) -> None:
        """Drop each key with no use in the window.

        With a cap of the process, the live keys are global_cap at
        most, thus this removal at that count keeps the table bounded.
        With no cap of the process, the table doubles between two
        removals. The cost of one removal thus divides between the
        records before it, and the table is at most two times the live
        keys.
        """
        for key in [name for name, times in self._by_key.items()
                    if not times or now - times[-1] >= self.window_seconds]:
            del self._by_key[key]


def client_key(peer: str | None, forwarded_for: str | None) -> str:
    """The client to count one use against.

    Behind the edge, the peer is the loopback address and Caddy
    appends the client's address to X-Forwarded-For. The last entry
    is the one the edge wrote. The entries before it come from the
    client and prove nothing. With no edge in front, the peer is the
    client. An IPv6 address counts by its network (spec AB1 D3).
    """
    if peer in ("127.0.0.1", "::1") and forwarded_for:
        last = forwarded_for.split(",")[-1].strip()
        if last:
            return address_group(last)
    if not peer:
        return "unknown"
    return address_group(peer)


def address_group(address: str) -> str:
    """The client that one address names (spec AB1 D3).

    An IPv4 address names one client. An IPv6 address names the network
    of its first IPV6_CLIENT_BITS bits. An IPv6 address that holds an
    IPv4 address names that IPv4 address. Text that is not an address
    stays as it is: a test client has a name and no address.
    """
    try:
        parsed = ipaddress.ip_address(address)
    except ValueError:
        return address
    if isinstance(parsed, ipaddress.IPv4Address):
        return str(parsed)
    if parsed.ipv4_mapped is not None:
        return str(parsed.ipv4_mapped)
    # From the integer value: the zone of a scoped address stays out.
    network = ipaddress.IPv6Network((int(parsed), IPV6_CLIENT_BITS),
                                    strict=False)
    return str(network)


def guest_limiter() -> WindowLimiter:
    """A limiter of the guests made (spec IM1 decision D5)."""
    return WindowLimiter(window_seconds=GUEST_WINDOW_SECONDS,
                         client_cap=GUEST_CLIENT_CAP,
                         global_cap=GUEST_GLOBAL_CAP)


def instant_day_cap(owner_kind: str) -> int:
    """The sends of one owner on one UTC date (spec IM1 ruling 5)."""
    match owner_kind:
        case "guest":
            return INSTANT_GUEST_DAY_CAP
        case "account":
            return INSTANT_ACCOUNT_DAY_CAP
    raise ValueError(f"not an owner type: {owner_kind!r}")


def name_failure_limiter() -> WindowLimiter:
    """A limiter of failures for each username (spec A2 decision D10).

    It has no count of the process (spec AB1 D1).
    """
    return WindowLimiter(client_cap=NAME_FAILURE_CAP, global_cap=None)


def password_failure_limiter() -> WindowLimiter:
    """A limiter of password failures for each client address.

    The cap of spec A2 section 9.2, with no count of the process (spec
    AB1 D1). That count stopped each sign-in when a script filled it.
    """
    return WindowLimiter(global_cap=None)


def instant_address_limiter() -> WindowLimiter:
    """A limiter of instant sends for each client address (AB1 D4)."""
    return WindowLimiter(window_seconds=INSTANT_ADDRESS_WINDOW_SECONDS,
                         client_cap=INSTANT_ADDRESS_CAP, global_cap=None)


def signup_limiter() -> WindowLimiter:
    """A limiter of the accounts made (spec A2 decision D11)."""
    return WindowLimiter(window_seconds=SIGNUP_WINDOW_SECONDS,
                         client_cap=SIGNUP_CLIENT_CAP,
                         global_cap=SIGNUP_GLOBAL_CAP)


def name_key(username: object) -> str:
    """The key to count one failure against, for a typed username.

    Text that cannot be a stored name shares one key, thus a caller
    cannot fill the table with keys of its own invention.
    """
    if isinstance(username, str) and _NAME_KEY.fullmatch(username.lower()):
        return username.lower()
    return "(not a name)"


def record_caps_refusal(record: object, *, stroke_cap: int = STROKE_CAP,
                        point_cap: int = POINT_CAP) -> str | None:
    """The refusal text for a wire record above a cap, or None.

    The check counts and does not validate: a record with a bad shape
    gets None here and the bad-shape refusal from Layer 0, thus one
    module owns that wording. It stops at the first value above the
    cap, thus its cost is bounded too.
    """
    if not isinstance(record, dict):
        return None
    strokes = record.get("canvas_strokes")
    if not isinstance(strokes, list):
        return None
    if len(strokes) > stroke_cap:
        return f"{len(strokes)} strokes, limit {stroke_cap}"
    points = 0
    for stroke in strokes:
        path = stroke.get("points") if isinstance(stroke, dict) else None
        if isinstance(path, list):
            points += len(path)
            if points > point_cap:
                return f"more than {point_cap} points"
    return None


# The whitespace set that core/atoms.py pins for pasted text (rule R6 of
# that module): ASCII alone, because the Unicode tables of the
# interpreter can move between versions. A test holds the two equal.
ASCII_WHITESPACE = " \t\n\r\v\f"


def blank_text_refusal(record: object) -> str | None:
    """The refusal text for whitespace-only impressions or a label, or None.

    Spec CR1 section 3. Layer 0 refuses an empty row of impressions
    alone, thus a row of spaces becomes a text atom, and the encoder of
    the close receives it. An empty label stays as it is: it makes an
    unlabeled group. Like record_caps_refusal, this reads the shape and
    does not validate it, thus a record with a bad shape gets None here
    and the refusal of Layer 0.
    """
    if not isinstance(record, dict):
        return None
    impressions = record.get("impressions")
    if isinstance(impressions, list):
        for position, text in enumerate(impressions):
            if isinstance(text, str) and text \
                    and not text.strip(ASCII_WHITESPACE):
                return f"impressions[{position}] holds whitespace alone"
    groups = record.get("groups")
    if isinstance(groups, list):
        for position, group in enumerate(groups):
            label = group.get("label") if isinstance(group, dict) else None
            if isinstance(label, str) and label \
                    and not label.strip(ASCII_WHITESPACE):
                return f"groups[{position}].label holds whitespace alone"
    return None


class RedactInvitePaths(logging.Filter):
    """Replace the token in each invite path of an access line.

    Uvicorn gives the path in the arguments of its record. An invite
    is a credential until its token turns, thus it must not enter the
    journal.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple):
            record.args = tuple(
                _INVITE_PATH.sub("/join/[redacted]", value)
                if isinstance(value, str) else value
                for value in record.args)
        return True


Scope = MutableMapping[str, Any]
Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]


async def _refuse(send: Send, status: int, body: bytes) -> None:
    await send({"type": "http.response.start", "status": status,
                "headers": [(b"content-type", b"application/json"),
                            (b"content-length", str(len(body)).encode())]})
    await send({"type": "http.response.body", "body": body})


def _declared_length(scope: Scope) -> int | None:
    for name, value in scope.get("headers", ()):
        if name == b"content-length":
            return int(value) if value.isdigit() else None
    return None


class BodyCap:
    """Read each body in full, with a byte cap and a deadline.

    Plain ASGI, because a handler that reads the stream itself catches
    each error of a wrapped read and calls it a bad shape. The app runs
    after the last byte, thus no handler waits on a slow client, and
    this holds the cap at most for each connection.

    The paths in the last argument keep their own stream check: the
    avatar path has its own cap and its own refusal.
    """

    def __init__(self, app: Callable[[Scope, Receive, Send], Awaitable[None]],
                 *, cap: int = BODY_BYTE_CAP,
                 seconds: float = BODY_READ_SECONDS,
                 exempt: tuple[str, ...] = ()) -> None:
        self.app = app
        self.cap = cap
        self.seconds = seconds
        self.exempt = exempt

    async def __call__(self, scope: Scope, receive: Receive,
                       send: Send) -> None:
        if scope["type"] != "http" or scope["path"] in self.exempt:
            await self.app(scope, receive, send)
            return
        declared = _declared_length(scope)
        if declared is not None and declared > self.cap:
            await _refuse(send, 413, _BODY_TOO_LARGE)
            return
        messages: list[Message] = []
        received = 0
        try:
            async with asyncio.timeout(self.seconds):
                while True:
                    message = await receive()
                    if message["type"] == "http.disconnect":
                        return
                    received += len(message.get("body", b""))
                    if received > self.cap:
                        await _refuse(send, 413, _BODY_TOO_LARGE)
                        return
                    messages.append(message)
                    if not message.get("more_body", False):
                        break
        except TimeoutError:
            await _refuse(send, 408, BODY_TOO_SLOW)
            return
        pending = iter(messages)

        async def replay() -> Message:
            following = next(pending, None)
            return await receive() if following is None else following

        await self.app(scope, replay, send)
