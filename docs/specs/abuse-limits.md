# Spec AB1 — abuse limits

**Status:** ruled 2026-12-05, built on branch `feat/abuse-limits`. F1, F2,
and F3 (§3) repair defects and change no ruled value. The owner ruled D1
to D8 (§5) on 2026-12-05. D6 and D7 are postponed.

**Phase:** after the production cutover. Instant mode is open on
production.

**Architecture sections:** none. This spec changes the server shell
alone.
**Working agreement:** `CLAUDE.md` §2 (I7), §10.
**Input:**

- spec BR1 §4.2, the window limiter
- spec A2 §9.2, the password caps
- spec PW1, the proof of work
- spec IM1 §6, the instant caps
- spec S2 ruling 1, one server process

Nothing here touches Layer 0, Layer 1, the atom types, the element schema,
or a stored record. No path reads a target before its reveal, and no
refusal follows a target (I7).

---

## 1. Purpose

A check of the HTTP surface on 2026-12-05 asked one question: what can a
client with `curl` do that a person in a browser cannot? The answer for
access is "nothing more". The operator paths answer 404 at the edge, and
the server asks for the bearer. No score shows before a reveal. Each
credential `POST` checks the site of the page.

The answer for cost is different. A script does what the browser does, as
fast as it can. Three types of defect come from that:

- **A cap of the process is a cap of each player.** A cap that counts the
  uses of all clients stops each client when a script fills it. The cap
  on bad passwords of the process (200 in 10 minutes) stops each sign-in
  on the site. A script fills it with no proof of work.
- **A paid step before its count.** The instant send encodes before the
  write lock (spec IM1 §5.4). Parallel sends of one trial each paid for an
  encode, and the cap of all owners counted one send.
- **An address is not one client.** The caps key on the client address.
  The site has an IPv6 address, and one IPv6 network of a host has
  2^64 addresses.

## 2. What it is not

- **It is not a test of a person.** The proof of work of spec PW1 stays a
  cost, and no CAPTCHA comes in.
- **It does not change the boards.** A script that makes many accounts
  until one has a good record is a cost that spec A2 §9 and spec IM1 §18
  record. The floors of spec M1 and the shrinkage of spec AG1 stay the
  answer.
- **It keeps no new record.** Each counter is in the memory of the
  process, as the counters of spec BR1 are. A start of the server sets
  each of them to zero.

## 3. Repairs with no ruling

### 3.1 F1 — one encode for each instant send

The send path claims a slot for its owner before `check_send`, and
frees it after `store_send` in each condition (`settle.SendClaims`). A
send of an owner that comes while a different send of that owner
encodes gets 409 `{"cause":"instant-sent"}`, with no encode. The web app
shows the text of that cause today.

This makes the sentence of spec IM1 §6 correct again: one send is one
encode. The cap of all owners thus sets the maximum cost of one day. F1
also stops one owner from holding more than one worker thread with
encodes.

Test: `test_a_send_during_an_encode_pays_for_no_encode` sends a second
`POST` from the first encode. Before the repair the test reads two
encodes, and after it one.

### 3.2 F2 — the image path reads each day record one time

`GET /image/{image_id}` reads no session. It read each day record for
each `GET`, thus its cost increased with the count of days. The server
keeps the set of revealed targets (`server.RevealedTargets`). A
revealed day keeps its target, thus the cache reads again only the days
that are not revealed. A reveal by the rollover timer, which is a
different process, shows at the next `GET`.

### 3.3 F3 — a deadline on the avatar body

The body cap (spec PL1 §1) does not read `PUT /api/account/avatar`,
because that path has its own cap and its own refusal. It thus had no
deadline. The avatar read has the deadline of the body cap, 30 s, and
answers 408 `{"cause":"body-too-slow"}` after it.

## 4. The defects that wait for a ruling

| Item | Today | What a script does |
|---|---|---|
| Bad passwords of the process | 200 in 10 minutes stops sign-in and recovery for each player | 200 bad `POST`s in 10 minutes from 20 IPv4 addresses, or from one IPv6 network |
| Bad passwords for one username | 10 in 10 minutes stops new sign-ins of that name | 10 `POST`s stop one player, and each name is on a board |
| The client address | the full address, for each counter | a new IPv6 address for each `POST` |
| Sign-ups and guests of the process | 1,000 in 24 hours each | one proof costs about 2.8 s on one processor (measured 2026-12-05), thus 1,000 proofs cost one machine with 8 processors some minutes |
| Instant sends of all owners | `instant_day_cap`, 8,000 on one UTC date | about 400 accounts at 20 sends use the full day, and then no player has an instant trial |
| Daily sends | no cap of the process | the accounts of each day stay, thus the count of sends that the close encodes increases each day |
| One OpenRouter key | the close and the instant trial use one key | a key with no credit stops the close of the day |

## 5. Decisions

The owner ruled each row on 2026-12-05.

| # | Decision | Value | Status |
|---|---|---|---|
| D1 | The cap on bad passwords of the process | Remove it. The cap for each username sets a maximum of 1,440 guesses at one account in 24 hours, from each count of addresses. Each guess costs one Argon2id digest. The cap of the process adds a small protection to that. It is also the cheapest procedure that stops sign-in for each player. The cap on device codes of the process (spec BR1 §4.2) stays. A code lives 10 minutes, and its path is for a player with a session on a different device. | ruled as proposed |
| D2 | The cap for each username (spec A2 D10) | Keep it. It stops new sign-ins of one name, and it does not stop a session. It is the defense against guesses from many addresses. A key of address and name together gives a script 10 guesses for each address. | ruled as proposed |
| D3 | The client address of an IPv6 client | The first 64 bits of the address. Players in one IPv6 network then share each cap, as players behind one IPv4 router do today. IPv4 does not change. | ruled as proposed |
| D4 | A cap on instant sends for each client address, for all the owners of that address | 40 stored sends in 24 hours, for each client address of D3. A window counter in memory: the start and the send read it before a store write, and a stored send counts. The refusal is 429 `{"cause":"instant-limit"}`. The process has no second count: `instant_day_cap` is that count. | ruled |
| D5 | The share of guests in the instant sends of one date | A second configuration value, `instant_guest_day_cap`, 4,000 on production. Guest sends stop at it with 503 `{"cause":"instant-full"}`, and account sends go on to `instant_day_cap`. A configuration with `instant` at `open` and no `instant_guest_day_cap` does not parse, and the value cannot be more than `instant_day_cap`. A trial counts by the owner type of its start. | ruled |
| D6 | A second OpenRouter key for the instant trial | Proposed, not built: the instant path gets its encoders from a second environment value, `STARVECTOR_INSTANT_OPENROUTER_KEY`, with its own credit limit at OpenRouter. The close keeps `OPENROUTER_API_KEY`. The two sets of encoders share the pool context and the provider cache, thus the process holds one copy of the pool. With no second key, the server refuses to start with instant mode on. | postponed by the owner: one key at this time |
| D7 | A cap on daily sends | None in this spec. One send costs USD 0.000123 to encode, thus 30,000 sends cost USD 3.7 at a close. Measure the time of a close at that count before a cap. A cap of the process moves the defect of §1 to the daily challenge. | ruled: no cap, measure first |
| D8 | The cost of the proof of work (spec PW1 D3) | Keep it. It costs a script some seconds for each account, and nobody measured the time on a phone. D3 and D4 bound one machine better than a slower proof. | ruled as proposed |

## 6. The edits to earlier specs

After the rulings, these edits go in with the build:

- **Spec A2 §9.2:** the row of the process for bad passwords goes (D1).
  The text names the client address of D3.
- **Spec IM1 §6:** the cap for each address (D4) and the share of guests
  (D5) go in the table of caps. The sentence about the cap of all owners
  names F1.
- **Spec BR1 §4.2:** the client address of D3. The spec of that cap is
  `docs/specs/beta-readiness.md`.
- **`deploy/README.md` §10:** the guest share (D5) and the refusals of D4
  and D5.

## 7. Deployment

Production has `"instant": "open"`. A server of this build with that
value and no `instant_guest_day_cap` does not start (D5). Thus the
sequence is:

1. Add the field to `/etc/starvector/service.json` before the new code
   goes to the box:

   ```
   "instant_guest_day_cap": 4000
   ```

   The server of before this build refuses an unknown field. Thus write
   the field and the new code at one time, and start the server after
   the two are on the box.
2. Start the server: `sudo systemctl restart starvector`. The counters
   in memory start at zero.
3. Check it from a different machine:

   ```
   curl -s https://<domain>/api/about        # "instant": "open"
   curl -s -o /dev/null -w "%{http_code}\n" https://<domain>/api/dev
   ```

   The second command gives 404. Sign in one time with your own account,
   and play one instant trial.

The Caddyfile and the systemd units do not change.

## 8. Not in this spec

- **Two starts at one moment.** `settle.start_trial` reads the open start
  and writes a new one with no lock, thus two parallel starts of one owner
  can make two trials. Each send counts against the caps, and F1 holds
  one send of an owner at a time. The rule of spec IM1 §5.1, one open
  start for each owner, is thus not correct in that condition. A lock
  repairs it. It is not in this spec, because it changes no cost.
- **A check of the CR1 guard.** If a script can make the provider refuse
  more than 10% of the sends of a day, the close holds (spec CR1). This
  spec did not find such a send. A test with fake refusals goes with the
  measurement of D7.
- **The access journal of the edge.** Caddy keeps no access journal
  (`deploy/Caddyfile`), thus the operator has no record of a script. A
  journal needs the filter that the Caddyfile names first.

## 9. Testing

Built with F1 to F3:

- `tests/service/test_instant_paths.py`: a send that comes during an
  encode pays for no encode, a refused encode frees the claim, and the
  claims of two owners.
- `tests/service/test_trial_server.py`: the image of a target follows a
  reveal from a different process.
- `tests/service/test_player_readiness.py`: a slow avatar body stops at
  the deadline.

For each ruled decision:

- **D1:** 300 bad passwords from 30 addresses. A good pair from a 31st
  address then signs in.
- **D3:** two addresses of one IPv6 network share one key, two networks
  do not, and IPv4 keys stay as they are.
- **D4:** the sends of two owners of one address count together, the
  refusal is 429 `{"cause":"instant-limit"}`, and the refused send pays
  for no encode.
- **D5:** guest sends stop at the guest share, and account sends go on.
- **D6:** postponed, thus no test.
