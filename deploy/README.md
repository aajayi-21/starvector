# Deployment runbook (spec S2 §4)

Provider-neutral: an Ubuntu 24.04 VPS with 2 GB or more. Named
examples and prices sit in spec S2 ruling 1. The owner runs each
command here — the API key stays out of transcripts.

## 1. The box

```
adduser --system --group --home /srv/starvector starvector
apt update && apt install -y caddy restic ufw unattended-upgrades
```

Install `uv` (the Python runner) as root:
`curl -LsSf https://astral.sh/uv/install.sh | sh` and put the
binary at `/usr/local/bin/uv`. It builds the environment in step 2.
The units then start the environment's own interpreter.

## 2. The app

```
sudo -u starvector git clone <repo> /srv/starvector/app
cd /srv/starvector/app
sudo -u starvector uv sync                 # writes .venv
sudo -u starvector mkdir -p store data     # the writable roots
cd web && sudo -u starvector pnpm install && sudo -u starvector pnpm build
```

The store and the pool data live in the app directory
(`store/`, `data/`) — the paths the units mark writable. The two
directories must be there before the unit starts: systemd refuses
a `ReadWritePaths` entry that is missing. Copy the pool artifacts for the release the
server config names into `data/`.

## 3. Configuration

Two files with two different readers:

```
mkdir -p /etc/starvector
chown root:starvector /etc/starvector && chmod 750 /etc/starvector

cp deploy/env.example /etc/starvector/env          # add the key
chmod 600 /etc/starvector/env                      # root reads it

# the server process reads this one as the starvector user
$EDITOR /etc/starvector/service.json
chown root:starvector /etc/starvector/service.json
chmod 640 /etc/starvector/service.json
```

systemd reads `EnvironmentFile` as root before it drops
privileges, thus the key file stays root-only. The server process
opens the other file as the `starvector` user, thus the group
needs read permission on it.

`service.json` holds `config_version`, `player`, `scoring_config`,
`data_root`, `store_root`, `port`, and (optional) `closes_at_utc`,
the daily rollover hour in UTC: the countdown shows it, and the
rollover timer closes each day at it (spec BR1 §3). Paths are relative to the unit's working
directory (`/srv/starvector/app`).

## 4. The units and the edge

```
cp deploy/starvector.service deploy/starvector-dev.service \
   /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now starvector
cp deploy/Caddyfile /etc/caddy/Caddyfile   # set the real domain
caddy validate --config /etc/caddy/Caddyfile   # the build box has no Caddy
systemctl reload caddy
```

Point the domain's A and AAAA records at the box first — Caddy
fetches the certificate when the first browser arrives.

`starvector-dev.service` stays stopped. §7 starts it when the
operator needs the console.

Mint the first player (§7) before the first start: a server with no
player record refuses to start without `--dev` or `--single-player`
(spec BR1 §4).

*Note, 2026-11-19 (spec A2 §10.2):* no command mints a player from
2026-11-13. A server with an empty store starts when the server config
holds `"signup": "open"`, and the environment file holds the operator
token and the password pepper. The server refuses to start when one of
the two secrets has no value.

*Note, 2026-11-19 (spec PW1 §3.4):* with sign-up open, the environment
file also holds `STARVECTOR_ALTCHA_KEY`. The server signs each sign-up
challenge with it, and refuses to start when it has no value.

The daily rollover, after a week of days moved by hand:

```
cp deploy/starvector-day.service deploy/starvector-day.timer \
   deploy/starvector-day-failed.service /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now starvector-day.timer
```

The timer fires each hour, and most firings move nothing (spec PL1 §3).
Keep `closes_at_utc` on the hour. A close that does not complete gets a new
try at the next firing, and `starvector-day-failed.service` alerts when a run dies. The
deployment guides (section 14) have the full procedure. The console's
Automatic days tab pauses and resumes the timer and shows its runs,
and its `Do what is due now` button does the due steps at the moment
you press it. The unit keeps its lock and its run
records in `store/rollover/` (spec BR1 §7.2), thus it has write
access to the store.

## 5. Firewall and updates

```
ufw default deny incoming
ufw default allow outgoing
ufw limit OpenSSH
ufw allow 80/tcp && ufw allow 443/tcp && ufw allow 443/udp
ufw enable
dpkg-reconfigure -plow unattended-upgrades
```

Set `Automatic-Reboot "true"` and `Automatic-Reboot-Time "04:30"`
in `/etc/apt/apt.conf.d/50unattended-upgrades` — out of the game
window. The server rebuilds its resident context on start.

## 6. Backup

```
cp deploy/restic-env.example /etc/starvector/restic-env  # fill in
chmod 600 /etc/starvector/restic-env
cp deploy/restic-backup.* /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now restic-backup.timer
```

The units load `/etc/starvector/restic-env` on their own. A
command typed by hand needs it too — restic reads the repository
and the password from the environment:

```
sudo bash -c 'set -a; . /etc/starvector/restic-env; set +a; restic init'
sudo bash -c 'set -a; . /etc/starvector/restic-env; set +a; \
    restic snapshots'
```

Use a remote credential that cannot delete (spec S2 §4). Do the
`restic restore` drill after the first snapshot and compare
`store/` byte for byte:

```
sudo bash -c 'set -a; . /etc/starvector/restic-env; set +a; \
    restic restore latest --target /tmp/restore-drill'
diff -r /srv/starvector/app/store /tmp/restore-drill/srv/starvector/app/store
```

## 7. The operator plane

The public process runs without `--dev`, thus its console
surfaces answer 404 and `/image` serves revealed targets alone.
The proxy also answers 404 on `/dev.html`, `/api/dev`,
`/api/dev/*`, the three day lifecycle paths, the player mint, and
the results reader `/api/ops/*`.
It keeps refusing `/dev` and `/ui/dev.js`, which name nothing in
the server since the hand-written pages retired. A caller that
tries a console-shaped path meets a 404 and not the app shell.

*Note, 2026-11-13 (spec A2):* the player mint and the invite are gone.
A person makes an account with a username and a password when the
server config has `"signup": "open"`, and the environment file has a
third secret, `STARVECTOR_PASSWORD_PEPPER`. `docs/droplet-deployment.md`
section 13 has the procedure. The text about the mint below is the
record of before that date.

The mint wants the proxy refusal because of something the others
do not have. It is the one operator path that needs no `--dev`,
thus it is live in the public process, and that process must hold
the operator token. The bearer alone then stands in front of it.
The console reaches the mint through the tunnel and the
command-line path runs on the box, thus the public edge wants no
path to it.

The console runs against the dev unit, which binds
`127.0.0.1:8001`. The proxy holds no path to that port:

```
# on the box
systemctl start starvector-dev

# on the laptop
ssh -L 8001:127.0.0.1:8001 <box>
cd web && VITE_PROXY_TARGET=http://127.0.0.1:8001 pnpm dev
# open http://localhost:5173/dev.html

# on the box, at the end of the work
systemctl stop starvector-dev
```

The two processes share the store. The store's `write_once_json`
records and its guarded status moves keep that safe, and the
operator moves days from the dev unit.

### The operator command (spec OC1)

`sv` is the operator's command on the box. It does each thing that
the console does, with no dev unit and no tunnel. Install it one time:

```
sudo install -o root -g root -m 0755 deploy/sv /usr/local/sbin/sv
```

Then sign in with SSH and use it:

```
sudo sv status                       # the latest day, the schedule, the server
sudo sv days                         # each stored day
sudo sv day show                     # the latest day and its sends
sudo sv day close                    # close and score
sudo sv day reveal
sudo sv day open
sudo sv schedule                     # the automatic days
sudo sv schedule pause --note "..."  # also: resume, run
sudo sv players list
sudo sv players show <name>
sudo sv players recovery-code <name>
sudo sv players revoke <name>
sudo sv players delete <name>        # the preview. Add --confirm <name>
sudo sv db status
sudo sv db query "SELECT ..."
sudo sv log                          # who did what, and when
```

`sudo sv --help` and `sudo sv <group> --help` show each command.

- **The key is `sudo`.** The script reads the operator token from
  `/etc/starvector/env` and becomes the user `starvector`, thus each
  record that it writes is one that the server can read. Do not start
  `python -m service.operator_cli` as `root` or as your own user on the
  box: the command refuses a user that does not own the store.
- **Day moves go to the public process** on the loopback address, with
  the bearer. The other commands read and write the store directly,
  and the server reads each change at its next read.
- **A question comes first.** A command that cannot be put back asks,
  and continues on the word `yes`. `--yes` gives the answer for a
  script. A deletion wants the typed username in `--confirm`.
- **A recovery code prints one time,** to a terminal. It does not go
  to a file or a pipe without `--code-to-pipe`.
- **The target of a day that is not revealed does not show.** The
  terminal refuses the target and the rank of an open day (spec S1
  R3).
- **The journal.** Each change writes a `start` record and an `end`
  record in `store/operator-log/`: the time, your login name, the
  command, the player or the day, and the outcome. It holds no code,
  no token, and no text that a player wrote. `sudo sv log` reads it.
  The console writes the same journal, with the fixed name `console`
  (spec OC1 section 13). A move of the timer shows as `token-holder`.
- `--json` gives each answer as JSON.

The module commands (`service.players`, `service.day`,
`service.index`, and the others) stay, and the timer unit uses
`service.rollover`. They write no journal record, thus use `sv` for
the work of each day.

### The operator token

The tunnel and the proxy refusal are two layers. The bearer token
is the third. It holds when the other two are misconfigured. Put
`STARVECTOR_OPERATOR_TOKEN` in `/etc/starvector/env` before the
first invite goes out. **The server refuses to start when the
store holds player records and this token is not set.**

The token stands in front of the three day lifecycle paths, the
console surfaces, and the player mint. The console asks for it in
a field and keeps it in the browser's local storage.

A check that does not agree on a console surface answers the same
404 that the surface gives with no `--dev` flag. That is
deliberate: a 401 there tells an outsider that this deployment
runs the flag. The lifecycle paths answer 401, because they are in
each process and there is nothing to hide.

### Inviting a player

*Note, 2026-11-19 (spec A2) — superseded:* the `mint`, `rotate`, and
`restore` commands below are gone, and a `/join` address answers 404.
Each person makes an account at the sign-up screen. The note at the
start of §7 has the procedure. This section is the record of the
procedure before 2026-11-13.

```
# on the box, as the starvector user
cd /srv/starvector/app
.venv/bin/python -m service.players \
    --service-config /etc/starvector/service.json \
    --origin https://<domain> \
    mint <name> --display-name "<label>"
```

The invite prints one time and stays good until `rotate` or `revoke`,
with no end date (spec PL1 §5). The store keeps its digest alone, thus
an invite nobody can find wants `rotate` and not a lookup. `list`
shows the roster with no secret in it, `revoke` stops a player and
ends their sessions, and `restore` puts one back with a new invite.
`sessions <name>`, `signout <name>`, and `prune` read and end
sessions (spec BR1 §4). A `rotate` leaves each signed-in device
signed in.

### The results index

The results index is a SQLite copy of the store for programs to
read (spec BR1 §5). It lives in `data/index/` and a command makes it
again from the store at each moment, thus it needs no backup:

```
.venv/bin/python -m service.index \
    --service-config /etc/starvector/service.json build
.venv/bin/python -m service.index \
    --service-config /etc/starvector/service.json verify
STARVECTOR_EXPORT_SALT=<a secret> .venv/bin/python -m service.index \
    --service-config /etc/starvector/service.json \
    export --out /tmp/research --format csv
```

`sqlite3 -readonly` reads the file directly. Through the tunnel, a
script reads the revealed trial rows with the bearer:
`GET /api/ops/trials?from=2026-09-01&to=2026-09-30&player=<name>`.

## 8. The pick after the close (spec VP1)

From the first day after the player records start again (ruling D8), the
production server picks each target from a drand pulse after the close.
Do these steps before that day opens. `docs/production-cutover.md` puts
them in sequence with the pool copy, the new store, and sign-up. The box reads
`/etc/starvector/service.json` and runs the app as `starvector` in
`/srv/starvector/app`.

1. The production pool is prepared and copied into `data/`, and
   `/etc/starvector/service.json` names its scoring config and holds
   `"closes_at_utc"`.
2. On the box, make the pool key and the root file:

   ```
   cd /srv/starvector/app
   sudo -u starvector .venv/bin/python -m service.pool_keys make \
       --service-config /etc/starvector/service.json
   ```

   The key goes to `data/pool-keys/<preparation version>.key`, mode
   600, and the daily backup holds it with `data/`. Without the key a
   close cannot make its proof and refuses to start. Do not put the key
   in the repository, and do not make a second one: a new key gives a
   new root.
3. Put the root file in the public repository. Copy it to the laptop,
   commit it, and push it to the default branch:

   ```
   scp <box>:/srv/starvector/app/configs/pool-roots/<version>.json \
       configs/pool-roots/
   git add configs/pool-roots && git commit -m "Pool root of <version>"
   git push
   ```

   The push must come before the first vp1 day opens: the repository
   history is the timestamp of the root. Then, on the box, remove the
   copy that the make command wrote and get the commit, so the checkout
   is clean:

   ```
   sudo -u starvector rm configs/pool-roots/<version>.json
   sudo -u starvector git pull
   ```

4. Add the two fields to `/etc/starvector/service.json`:

   ```
   "pick_protocol": "vp1",
   "beacon": {"kind": "drand"}
   ```

   The defaults are the two relays of the spec, a margin of 60 seconds,
   a grace of 30 seconds, and 10 minutes of retries (ruling D2).
5. `timedatectl` says `System clock synchronized: yes`. Each rollover
   compares the clock with one of the drand relays, and an offset above
   5 seconds sends the failure ping.
6. Check that the two relays agree on a recent pulse:

   ```
   ROUND=$(curl -s https://api.drand.sh/52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971/public/latest \
       | python3 -c 'import json,sys; print(json.load(sys.stdin)["round"])')
   sudo -u starvector .venv/bin/python -m service.beacon "$ROUND"
   ```

7. Load the new config:

   ```
   sudo systemctl restart starvector
   ```

   The next day that opens is a vp1 day. `GET /api/day` then holds
   `"protocol": "vp1"` and the pulse number.

When a pool version retires, publish its key adjacent to its root file
(ruling D5), so each reader can calculate the full root.

## 9. The smoke checklist

- The site answers on HTTPS with the app. `/history`,
  `/leaderboard`, and the other app paths load when typed into the
  address bar. `/assets/*` for an incorrect hash answers 404, not
  HTML.
- `curl -s -o /dev/null -w "%{http_code}" https://<domain>/dev.html`
  → 404. The same for `/api/dev`, `/api/dev/days`,
  `/api/day/close`, `/api/players`, and `/api/ops/trials`.
- `curl https://<domain>/image/<an unrevealed image id>` → 404.
- **`curl -sI https://<domain>/join/bogus` → the server's 404, and
  the content type is JSON and not `text/html`.** HTML here means
  the `/join` path fell to the app fallback, thus the edge does not
  send it to the server. No test in the repository sees this one,
  because it lives in the edge configuration alone. *Note,
  2026-11-19 (spec A2):* the server answered 401 here before
  2026-11-13. The invite is gone, and each token gets the constant 404.
- `curl -s https://<domain>/api/signup` → a JSON body with `"open": true` when the
  server config opens sign-up.
- With the dev unit started and the tunnel up, the console shows
  the days, the automatic days, the players with their devices, and
  the results database (spec BR1 §7).
- `systemctl reboot` → the site is back with no hand work.
- `restic snapshots` shows the daily entries, and the `restore`
  drill passes.

## 10. Instant trials and guest play (spec IM1)

The instant trial is off until the server configuration turns it on.
A box that updates to this code and changes no configuration keeps its
behavior, with two differences: practice is gone, and each player sees
the notice one time, because its text is at version 3.

### What must be there first

- The steps of §8: the pool key, the committed pool root, and the
  `beacon` part of the config. An instant trial reads the three, also on a server
  with `"pick_protocol": "commit-v1"` for its days.
- `timedatectl` says `System clock synchronized: yes`. The server
  refuses each instant send while its clock is more than 3 seconds from
  the clock of the drand relays.
- For guests: `STARVECTOR_ALTCHA_KEY` in `/etc/starvector/env`, as
  sign-up has it (spec PW1).

### The cap, from a budget

One instant send is one encode at the model provider. The field
`instant_day_cap` is the largest count of instant sends on one UTC
date, for all players together. It is the bound on the cost of a date,
and the server does not start with instant trials on and no cap.

Measure the cost of one send on the laptop, with the key in the
environment. The command encodes three sample sends, thus it costs
money, and it writes nothing to a store or to the vector cache:

```
OPENROUTER_API_KEY=... uv run python -m tools.instant_cost \
    --config configs/scoring/prod-wit-mixed.json --budget-usd 1
```

Its last line is the cap that the budget pays for. Use that number, or
a smaller one.

### The sequence: off, accounts, open

1. Add the two fields to `/etc/starvector/service.json`, and load the
   config:

   ```
   "instant": "accounts",
   "instant_day_cap": <the number of the measurement>
   ```

   ```
   sudo systemctl restart starvector
   ```

   Each account then has the instant trial in `Play`, with 20 sends on
   a date. A visitor with no account sees no change.
2. Check it:

   ```
   curl -s https://<domain>/api/about            # "instant": "accounts"
   curl -s https://<domain>/api/instant/head     # the chain, count 0
   ```

   Play one trial with your own account. The result comes 3 to 6
   seconds after the send.
3. When that is good, change the value to `"open"`, add the guest share
   (spec AB1 D5), and load the config again:

   ```
   "instant": "open",
   "instant_day_cap": <the number of the measurement>,
   "instant_guest_day_cap": <half of instant_day_cap>
   ```

   The first screen then has `Try an instant trial`, and a guest has 5
   sends on a date. The guests of all clients stop at
   `instant_guest_day_cap`, and accounts go on to `instant_day_cap`. With
   `"open"` and no `instant_guest_day_cap`, the server does not start.
   `"off"` puts the two back.

### What the server does

- **The loop.** One loop in the server process gets each pulse and
  gives each send its result. It starts with the server. A send that
  waited through a stop of the server gets its result after the start.
- **The journal.** `journalctl -u starvector` shows a line with
  `starvector.instant` for a pulse that did not check, for a send with
  no result, and for a clock that was not measured.
- **A change of the pool or of the scoring config.** A send that waits
  for its pulse at the time of the change gets no result with the new
  config. Make such a change at a quiet time, and read the journal after
  it.
- **The refusals that a player sees.** `instant-limit` is the cap of
  one player, or the cap of 40 sends in 24 hours for one client address
  (spec AB1 D4). `instant-full` is `instant_day_cap`, or
  `instant_guest_day_cap` for a guest. `clock` is the clock guard.
  `encoder` is the model provider, and that send is not stored.

### A response that must not be public

Each instant trial has a public page from the moment of its result. To
remove a sketch from its page and from each subsequent snapshot:

```
sudo sv public withhold-instant <date> <trial_id> --note "the cause"
sudo sv public release-instant <date> <trial_id>
sudo sv public withheld
```

The date and the identifier are the two parts of the page address,
`/t/<date>/<trial_id>`. The score, the photo, and the record of the
owner stay on the page.

### Backup, and the public database

- `store/instant/` and `store/guests/` are play records. They are in
  `store/`, thus the daily backup of §6 holds them with no change. The
  drill of §6 compares them too.
- The pool key is in `data/pool-keys/`, and the backup holds it. A
  server with no key gives no result to an instant send.
- A snapshot of the public database holds the instant trials in tables
  with the prefix `instant_`. Check a snapshot before it goes out:

  ```
  uv run python tools/check_instant.py --database <the .sqlite file>
  ```

### Two lines for the smoke checklist

- `curl -sI https://<domain>/t/2026-01-01/x | grep -i x-robots-tag`
  shows `noindex`. The header for the page comes from the edge
  configuration, thus load the new `deploy/Caddyfile` with this code.
- `curl -s -o /dev/null -w "%{http_code}" https://<domain>/api/practice`
  shows 404.

## 11. A new scoring configuration (spec CC1)

The pages and the boards read the rows of one scoring configuration:
the configuration that `scoring_config` in `service.json` names. A
change of that field thus needs the rows of the new configuration for
each send of the earlier one. The server does not start with a send
that has no row of its configuration, and its message names the two
commands below. The change of spec CC1 touches no file in `web/`, thus
it needs no new build of the web app.

On the laptop, send the commonness tables of the new configuration. The
box cannot make them, because it does not hold the background set:

```
ssh <box> 'mkdir -p staging/data/commonness/fff3dddd'
rsync -a data/commonness/fff3dddd/172ba4ca <box>:staging/data/commonness/fff3dddd/
```

On the box, at a time that is not near the rollover hour:

1. Get the code, and copy the tables to the app directory:

   ```
   cd /srv/starvector/app && sudo -u starvector git pull && sudo -u starvector uv sync
   sudo rsync -a --chown=starvector:starvector \
       ~/staging/data/commonness/ /srv/starvector/app/data/commonness/
   ```

2. Stop the server at a time when no instant send waits for its result.
   A send with no result at the stop stays pending after the change
   (spec CC1 §12.6).

   ```
   sudo systemctl stop starvector
   ```

3. Write the rows of the new configuration. The command scores each
   send of each revealed day and each instant send with a result again,
   from the provider cache. It changes no stored row. Its last line
   gives the command of step 4 with the scoring hash.

   ```
   sudo sv day rescore --config configs/scoring/prod-wit-mixed-mean.json
   ```

4. Write the boards of the new configuration:

   ```
   sudo sv rollup assemble --scoring-config-hash <the hash of step 3>
   ```

5. In `/etc/starvector/service.json`, set
   `"scoring_config": "configs/scoring/prod-wit-mixed-mean.json"`, and
   start the server:

   ```
   sudo systemctl start starvector
   sudo journalctl -u starvector -n 20
   ```

   If the journal says that sends have no row for the active scoring
   configuration, a day closed or a send came in after step 3. Do steps
   3 and 4 again, and start the server again.

6. Open the reveal of a day before the change and the leaderboard. The
   two show the scores of the new configuration (spec CC1, ruling O8).

To go back, do steps 2 to 5 with the earlier config: the sends after
the change then get the rows of the earlier configuration.
