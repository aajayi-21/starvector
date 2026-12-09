# Spec SF1 — the skill board with no trial floor

**Status:** ruled 2026-12-09 (§9). The owner selected the direction on
2026-12-09: remove the floor of 30 trials and rank each player by the
expected rank. Built on branch `feat/skill-floor`.
**Phase:** after the production cutover. The game is live, and a new
player waits about 30 days before the skill board shows a rank. The
owner calls that a stop on adoption.
**Architecture sections:** §17 (Layer 9).
**Working agreement:** `CLAUDE.md` §2 (I2, I6), §5 (the tiers of
change), §9, §10, §11.
**Input:** the simulations of 2026-12-09, `validation/skill_floor.py` at
seed 20261209, record `validation/records/skill-floor-20261209.json`.

This spec is written for implementation by an AI agent. Where a value is
not given by the architecture or an earlier spec, §9 says so. Do not
implement an open decision without agreement.

---

## 1. Purpose

The skill board shows no rank until one player has 30 daily trials. A
player sends one daily trial a day, and instant trials do not count
(spec IM1), thus the first rank comes after about 30 days. A player who
starts today sees no rank for a month.

Spec M1 §6 says that the floor is not necessary for a correct ranking.
The expected rank puts a player with a small trial count at the middle,
with a wide likely range. The floor stays because §17 asks for it. This
spec removes the floor from the ranking. It keeps the floor of 30 trials
on the population reports, where the simulations show that it does
necessary work.

## 2. What stands today

| Value | Code | Effect |
|---|---|---|
| `ELIGIBLE_TRIAL_FLOOR = 30` | `core/aggregate.py:70` | A player gets a rank at 30 trials. The board shows nothing until one player gets there. |
| `FIT_PLAYER_FLOOR = 30` | `core/aggregate.py:71` | Below 30 eligible players, the fit uses the declared pair `μ = 0.0`, `τ = 0.15`, and the board shows `Provisional`. It gates no rank. |
| `eligible_trial_floor()` | `core/aggregate.py:836` | The recomputed floor. At 200 eligible players it can go above 30 and not below (the ruling of 2026-08-15). |
| `skill_board_value()` | `service/rollup.py:270` | The fit, the variation report, the stopping monitor, the ranks, and the discovery report read the eligible players alone. |
| `GatedBoard`, `NotYetRanked`, `Provisional` | `web/src/screens/leaderboard.tsx` | The copy of the floor. |
| Sign-up threat table | `docs/specs/sign-up.md:396` | Gives the floor as one defense against accounts made in bulk. |

## 3. The simulations

`validation/skill_floor.py` makes 200 seasons for each world. A season
has 200 players and 100 days. Each player starts on a random day, sends
on a random part of the days (between 30% and 100% of them), and stops
playing with a chance of 3% each day. About 86% of the players have
fewer than 30 trials at the end of the season, and about 45% have fewer
than 10. The trials use the corrected score of spec AG1 at 1,392 decoys.

The five worlds:

- **No skill.** Each player at a skill number of one.
- **Skill.** A tenth of the players at `log θ = 0.3`, a skill number of
  1.35. The correct width between players is 0.09.
- **Stop after a good start.** No skill. A player stops for good at the
  first trial from the fifth on where the mean corrected score is 0.65
  or more.
- **Stop after a good run.** No skill. The same rule from the 30th trial
  on, at a mean of 0.55 or more. This is the player who knows the floor.
- **Accounts in bulk.** The no-skill players and 50 accounts with
  3 to 7 trials each.

The five rules:

| Rule | Who gets a rank | Who the shrinkage fit reads | Who the variation report reads |
|---|---|---|---|
| floor (today) | 30 trials or more | 30 trials or more | 30 trials or more |
| open | each player | each player | each player |
| split | each player | 30 trials or more | 30 trials or more |
| **hybrid (proposed)** | each player | each player | 30 trials or more |
| active | each player with a send in the last 14 days | each player | 30 trials or more |

When the fit gives a width of zero, each player gets the middle rank
and the board has no top (§4.4). The top measures below read the
seasons with a width above zero.

### 3.1 Results

| World | Measure | floor | open | split | hybrid | active |
|---|---|---|---|---|---|---|
| No skill | players with a rank | 14% | 100% | 100% | 100% | 43% |
| No skill | top 10 at fewer than 10 trials (45% of the ranked players) | — | 8% | 14% | 8% | 11% |
| No skill | first rank at fewer than 10 trials | — | 0% | 2% | 0% | 3% |
| No skill | variation report fires at 5% | 3% | 6% | 3% | 3% | 3% |
| No skill | fit width of zero, all ranks equal | 16% | 60% | 16% | 60% | 60% |
| Skill | skilled share of the top 10 (10% of the players) | 27% | 43% | 42% | 43% | 33% |
| Skill | first rank is a skilled player | 73% | 74% | 70% | 74% | 63% |
| Skill | fitted width (correct value 0.09) | 0.129 | 0.078 | 0.129 | 0.078 | 0.078 |
| Skill | variation report fires at 5% | 35% | 30% | 35% | 35% | 35% |
| Good start | stoppers in the top 10 (14% of the ranked players) | — | 40% | 50% | 40% | 26% |
| Good start | first rank is a stopper | — | 20% | 34% | 20% | 12% |
| Good start | variation report fires at 5% | 1% | **42%** | 1% | 1% | 1% |
| Good start | stopping monitor on each player (zero with no stoppers) | −0.18 | −0.17 | −0.18 | −0.17 | −0.17 |
| Good run | stoppers in the top 10 | 56% | 36% | 29% | 36% | 16% |
| Good run | first rank is a stopper | **94%** | 53% | 42% | 53% | 39% |
| Good run | stoppers in the ranked players | 25% | 4% | 3% | 4% | 3% |
| Bulk | bulk accounts in the top 10 (21% of the ranked players) | — | 5% | 9% | 5% | 3% |
| Bulk | first rank is a bulk account | — | 1% | 2% | 1% | 1% |

### 3.2 What the numbers say

1. **The floor does not stop the player who stops after a good run.**
   It moves the stop to the 30th trial. A player who plays to 30 and
   stops after a good run holds the first rank in 94% of the seasons
   today. With no floor, the players who play on are added to the
   board, and the share falls to 53%.
2. **The expected rank keeps a short run off the top.** With no skill,
   the players with fewer than 10 trials are 45% of the board. They
   hold 8% of the top 10 and none of the first ranks with the hybrid
   rule. Accounts in bulk are 21% of the board and hold 5% of the top
   10 and 1% of the first ranks.
3. **The board finds more skilled players.** The skilled share of the
   top 10 goes from 27% to 43%, because the skilled players with fewer
   than 30 trials get a rank. The first rank stays at 73% to 74%.
4. **The variation report must stay at 30 trials.** When it reads each
   player, players who stop after a good start make it fire in 42% of
   the seasons with no skill. At 30 trials it fires in 1%. The report
   is a site-wide claim ("the players are different"), thus the open rule is
   not safe.
5. **The fit reads each player.** The split rule fits on the players
   with 30 trials, which is the declared width of 0.15 for most of a
   season. That width shrinks a short run less, and stoppers get 34%
   of the first ranks against 20% with the hybrid rule. The fit on each
   player gets the width nearer the correct value: 0.078 against a correct
   0.09, where the declared width gives 0.129.
6. **The stopping monitor sees stoppers when it reads each player.**
   The harness gives the monitor each player at each rule. It reads
   −0.17 with stoppers and 0.00 with no stoppers. Today the monitor
   reads the players with 30 trials alone, and the floor keeps most of
   the stoppers out of it.
7. **The cost: an equal board comes sooner.** With no skill, the fit on
   each player gives a width of zero in 60% of the seasons, and each
   player gets the middle rank. That is the correct answer (§17: the
   players are not distinguishable at this time), and today's board gives it
   too when 30 players have 30 trials. With no floor, it comes in the
   first weeks. §4.4 and D5 handle the screen.

## 4. The change

### 4.1 Who gets a rank

Each player with one or more revealed daily trials gets a rank on the
skill board (D1). The rank is the posterior expected rank of spec M1 §6,
with no change. The likely range and the trial count show with equal
weight, as today. A player with 3 trials has a likely range of about
95% of the board, and the board says that in plain words.

### 4.2 The two fits

- **The shrinkage fit** reads each ranked player (D2). It gives `μ` and
  `τ` for the steadied skill and the ranks. Below `FIT_PLAYER_FLOOR`
  players it uses the declared pair, as today, and the board shows
  `Provisional`.
- **The report fit** reads the players with 30 trials or more (D2). It
  gives the variation report: `τ̂` with its interval, the variation
  statistic, and the prediction interval. The constant
  `ELIGIBLE_TRIAL_FLOOR` keeps the value 30 and gets the name
  `REPORT_TRIAL_FLOOR`, because it sets the report set and not the
  ranked set.

### 4.3 The other reports

- **The stopping monitor** reads each ranked player, with the shrinkage
  fit (D3). The monitor is there to see players who stop after a short
  run, and the floor kept those players out of it.
- **The discovery report** reads the fixed-count evidence of the players
  with 30 trials or more (D4). The site-wide claim keeps the meaning it
  has today.
- **The day check** does not change. It reads the day ranks, not the
  players.
- **The recomputed floor** stays as a report. It becomes the trial count
  where a player's own number holds half the weight of the steadied
  skill. It gates nothing.

### 4.4 The equal board

When the shrinkage fit gives `τ = 0`, `posterior_ranks` gives each
player the middle rank and the full range, as today. The board must
not put a sequence on equal players (§17, I6: a prior that forces the
width above zero makes ability from noise). D5 sets the copy.

### 4.5 What does not change

- The trial score, the corrected score, the skill number, the hit
  number, the evidence of the two directions, and the stored pairs.
- The daily board and its floor of 3 played days (spec A2 §9.5).
- Instant trials do not go on the skill board (spec IM1).
- No stored record gets a new required field, and no field goes (spec
  SC1).

## 5. The store and the wire

- **The board file.** `data/skill-board.<hash8>.json` is a cache that the
  rollup makes again from the pairs at each reveal. The board gets a
  format of its own, `BOARD_FORMAT = 1` with the field `board_format`,
  and a board of the floor rule is made again and not read (D7). The
  pair format does not change, thus no pair is made again.
- **`GET /api/leaderboard/skill`.** The fields stay. Their values change:
  - `active` is `true` at one ranked player.
  - `eligible_count` counts the ranked players, and each row has
    `eligible` set to `true`.
  - `eligibility_floor` is 1, the trial count for a rank.
  - The new field `report_floor` is 30. The variation report
    reads the players at or above it.
  - The new field `equal` is `true` when the shrinkage fit gives
    `τ = 0`.
- **Public database.** No change. The example query "players with 30
  trials or more" (`service/public.py:1173`) is an example and stays.

## 6. The screens

The copy is in `web/src/screens/leaderboard.tsx`. D6 ruled these
strings.

- **`GatedBoard`** shows only when no player has a revealed daily trial:
  `The skill ranking starts after the first daily challenge is revealed.`
- **`NotYetRanked`** goes. Each player with a trial has a rank.
- **`Provisional`**: `Provisional — fewer than 30 players, so the
  ranking uses a typical spread between players instead of measuring
  it.`
- **The equal board** (D5): the table sorts by trial count down, the
  `Place` column shows `—`, and one line says `The results so far do
  not tell the players apart. Everyone shares the middle place until
  they do.`

## 7. The changes to the architecture and to earlier specs

D8 agreed these edits.

- **ARCHITECTURE §17, "Players select when to stop."** The sentence that
  asks for a minimum of about 30 for eligibility changes to: the board
  shows the trial count and the likely range with equal weight. The
  expected rank keeps a short run off the top. The stopping monitor
  reads each player, and the variation report reads the players with 30
  trials or more. A note gives the numbers of §3.1, with the result
  that a floor moves the stop and does not prevent it.
- **ARCHITECTURE §17, the fit.** "Below about 30 eligible players"
  becomes "below 30 ranked players" for the shrinkage fit. The report
  fit keeps the floor of 30 trials.
- **Spec M1 §6, Eligibility.** A note of 2026-12-09 points here. The
  rulings of 2026-08-15 (ruling 9) and 2026-08-16 that keep the floor
  are reversed for the ranked set and stay for the report set.
- **Spec A2 §9, the threat table.** The bulk-account row reads: the
  skill board ranks each account, and the expected rank holds accounts
  made in bulk to 5% of the top 10 at 21% of the board (§3.1).
- **`CLAUDE.md` §5.** Layer 9 is in the no-change tier. This spec
  changes no published number: the trial scores, the skill numbers,
  the hit numbers, and the evidence stay. It changes who is on the
  board and the population of the shrinkage fit, thus the steadied
  skill and the ranks change. The ranks change at each reveal today.
  D8 records the owner's agreement.

## 8. Testing

- **Unit.** `skill_board_value` ranks a player with one trial. The
  shrinkage fit reads each player and the report fit reads the players
  with 30 trials or more. With no player at 30 trials the variation
  report is `None` and the ranks show. A fit width of zero gives
  `equal` set to `true` and the middle rank for each player.
- **Rollup.** A board of the floor rule is made again from the pairs.
  The pairs are not made again.
- **Harness.** `validation/skill_floor.py` gives the rows of §3.1 from
  the seed. A short test runs 20 seasons of the no-skill world and
  checks that the first rank goes to a player with fewer than 10 trials
  in less than 10% of them.
- **Endpoints and web.** The tests that hold the strings `30 results`
  and the count of eligible players change with the copy of §6:
  `tests/service/test_skill_endpoints.py`, `tests/service/test_rollup.py`,
  `web/tests/unit/mock.test.ts`, `web/tests/component/leaderboard.test.tsx`,
  and `web/e2e/05-leaderboard.spec.ts`.
- **Prose.** Vale on this spec, on the architecture edits, and on each
  docstring the build writes.

## 9. Decisions, ruled 2026-12-09

The owner selected the direction on 2026-12-09 and ruled each part on
the same day.

- **D1 — the trial count for a rank.** One revealed daily trial. The
  skill number at one trial uses `n / S`, and the board shows it.
- **D2 — the two fits.** The hybrid rule of §4.2. The shrinkage fit
  reads each ranked player, and the variation report has a fit of its
  own on the players with 30 trials or more.
- **D3 — the stopping monitor.** It reads each ranked player.
- **D4 — the discovery report.** It reads the players with 30 trials or
  more, as today.
- **D5 — the equal board.** The copy and the sort of §6. A declared
  width as a replacement for a fitted zero is not an alternative (§17,
  I6).
- **D6 — the copy.** The strings of §6, with no short-run note. The
  likely range and the trial count show with equal weight, and they
  give that information.
- **D7 — the board format.** A format of its own for the skill board.
  Then the pairs are not made again.
- **D8 — the architecture and the tier.** The edits of §7. The owner
  agrees that the change to the ranked set and the shrinkage fit does
  not touch a published score.
- **The window of recent sends.** Not in this spec.

**The numbers of the window of recent sends.** The active rule cuts the
stoppers in the top 10 from 40% to 26% (good start) and from 36% to 16%
(good run). It also cuts the skilled share of the top 10 from 43% to
33%, and it ranks 43% of the players. It is a different trade, and a
spec of its own can start from these numbers.

## 10. Build items

1. **SF1.1.** This spec and the harness `validation/skill_floor.py` with
   its record, Vale-clean.
2. **SF1.2.** `core/aggregate.py`: `REPORT_TRIAL_FLOOR`, the fit floor of
   ranked players, and unit tests.
3. **SF1.3.** `service/rollup.py`: the ranked set, the two fits, the
   reports of §4.3, `equal`, `report_floor`, and the board format, with
   tests.
4. **SF1.4.** The web copy of §6, the mock, and the web tests.
5. **SF1.5.** The edits of §7 and the short harness test.

Each item is one commit, green and Vale-clean on the touched prose.

## 11. Out of scope, with causes

- **Instant trials on the skill board.** Spec IM1 keeps them off. A
  different spec can examine that.
- **The window of recent sends.** §9.
- **The daily board floor of 3 played days.** It is a defense against
  accounts made in bulk on a board with no shrinkage. This spec does not
  touch the daily board.
- **The hit number on the board.** Spec AG1, D2b.

## 12. Changes at build time

- **`report_population`.** The board holds the report fit as a field of
  its own, adjacent to `variation`. The `Spread between players` row
  reads it, thus the value and its interval come from one fit.
- **The new fields are required on the wire.** `report_floor`, `equal`,
  and `report_population` are in each board. The board is a cache, and
  a board of an earlier format reads as not built (D7), thus no reader
  gets a board with no such fields. No stored record changes.
- **`skill_board_is_current`.** The name `board_is_current` is the check
  of the daily board, thus the check of the skill board formats has a
  name of its own.
- **`eligible_trial_floor` goes.** No membership floor is recomputed.
  `recomputed_trial_floor` stays as a report.
- **Two strings that §6 did not give.** With no player at 30 trials, the
  `All players` section says `The spread between players is measured
  from players with 30 results or more. Nobody has that many yet.` The
  line of the discovery report does not show when it tested no player.
  Before, the section said `differ by about —` and `0 of 0 players`.
- **The browser end-to-end tests did not run.** Their web server builds
  `web/dist`, which is the deploy build. The component tests and a check
  in the sandbox server cover the screen.
