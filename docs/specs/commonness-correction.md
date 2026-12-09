# Spec CC1 — the commonness correction: the mean and the spread of each image

**Status:** ruled on 2026-12-08 (§11). Built on the branch
`feat/commonness-correction` (§12). The owner adopted the rule of the
mean alone, `image-mean-v1` (O9, §12.9). Its fit record has the
verdict `pass` of the owner, and the owner froze the weights (O5,
§12.11). The branch waits for its merge and the deployment of
`deploy/README.md` §11.
**Phase:** after the production cutover. Layer 5 is in the tier that
changes rarely, and `CLAUDE.md` §5 tells that its formula is fixed. This
spec proposes a change of that formula, thus each part of it needs a
ruling.
**Architecture sections:** §3 (rule 2), §13 (Layer 5), §14 (Layer 6),
§23 (V5).
**Working agreement:** `CLAUDE.md` §2 (I1, I2, I3, I4, I6), §5, §9, §10,
§11.
**Input:**

- the instant results of 2026-12-05 and 2026-12-06: high results on
  photographs that get high results from many sketches
- the V5 record of the production lineage,
  `validation/records/v5-prod-wit-b120e769.json`
- the analysis of 2026-12-06 (§3)
- spec IB1, the image bias table (`docs/specs/image-bias.md`)
- spec P4 §11 and decision D9, the V5 statistic
- spec F1, the weight fit and freeze (`docs/specs/weight-freeze.md`)
- spec SC1 rule 4, a new scoring configuration writes adjacent rows

The reader of this spec is an AI agent that implements it.

---

## 1. Purpose

Layer 5 has a correction that removes the baseline appeal of each pool
image (architecture §13.1). The correction of today removes a part of
that appeal and not all of it. The part that stays is the image bias of
spec IB1. Some photographs get a high result from a sketch that has no
connection with them.

This spec proposes a second correction for Layer 5, and a line for
harness V5. It does not change a score today.

What the image bias does, and what it does not do:

- **Chance stays 0.5.** The beacon picks the target with an equal chance
  for each pool image. For one fixed submission the trial score is thus
  spread equally from 0 to 1, with each correction and with none.
- **One result reads as more than it is.** A part of one trial score
  comes from the photograph that the beacon picked, and not from the
  submission.
- **The scores of one day move together.** Each player of the daily
  challenge has the same target. A target with a high image bias lifts
  the trial score of each player of that day.
- **The sensitivity goes down.** The image bias is noise for the skill
  number. A player with an effect that is not zero needs more trials to
  show it.

## 2. What stands today, with evidence

- **The formula.** `core/normalize.py`, `commonness_correct`:
  `corrected = 2 × raw − common(x)`. The commonness table is the mean of
  the raw score of the image across the background set (architecture
  §13.2, `pipeline/commonness.py`).
- **The formula removes half of the mean.** The mean of `raw(q, x)`
  across the background set is `common(x)`. The mean of the corrected
  score is thus `2 × common(x) − common(x) = common(x)`. An image with a
  high commonness keeps a high corrected score. The architecture (§13.1)
  tells that the multiplication by two is the standard correction of the
  literature. In that correction the subtracted term is a mean across the nearest
  items, and here it is a mean across the full background set.
- **Harness V5 saw the tail.** The record of 2026-11-13 has 83 of 1,393
  images above 3.0 times the equal share. They hold 29.6% of the
  top-ten positions. One image has 108 appearances against 7.2.
- **Harness V5 has no line.** Spec P4 decision D9 makes the record a
  description, and the verdict of that record is the word of the owner.
- **Harness V2 cannot see the image bias.** V2 tests the spread of the
  trial scores with a random target. That spread does not change with
  an image bias.
- **The background set is not the players.** The tables come from 500
  sketches of a public dataset and 500 synthetic submissions (spec P4
  D11). No table reads a send of a player.

## 3. The analysis of 2026-12-06

One script calculated the scores of stored submissions of the
production lineage. It read the provider cache alone, and it sent
nothing. The script is not in the
repository. Build item CC1.1 makes it a harness.

- **Fit set:** 800 background submissions: the 500 sketches of the
  dataset half, with their descriptions, and 300 of the 500 synthetic
  submissions.
- **Null set:** the 500 sketches of the V2 split, which no table reads.
  Each one gets two scores: for the sketch alone, and for the sketch
  with its description. For each pool image the script calculates the mean
  rank across the 500 submissions. With no image bias each mean is 0.5,
  and the standard deviation of the means is 0.013.
- **Signal set:** the 200 synthetic submissions that the fit set does
  not hold, each with the pool image that it comes from. They hold words
  and no sketch.

| Correction | Deviation, sketch | Deviation, sketch and words | Mean score of the source image | Source image in the top ten |
|---|---|---|---|---|
| No correction | 0.174 | 0.135 | 0.794 | 56% |
| Today, `2 × raw − common` | 0.129 | 0.125 | 0.794 | 56% |
| `raw − common` | 0.095 | 0.127 | 0.795 | 56% |
| The mean and the spread of each image (§4) | 0.076 | 0.060 | 0.796 | 55% |
| The quantile of each image | 0.069 | 0.056 | 0.777 | 30% |

The top-ten positions of the null set, with an equal share of 3.6
appearances:

| Correction | Largest count, sketch | Largest count, sketch and words | Images above 3.0 times the equal share |
|---|---|---|---|
| Today | 109 | 72 | 109 and 121 |
| The mean and the spread of each image (§4) | 33 | 43 | 78 and 112 |

What the analysis shows:

- The correction of §4 makes the deviation smaller by about half, and
  the signal of the words stays.
- The correction `raw − common` helps a sketch alone. It does not help a
  sketch with words.
- The quantile correction has the smallest deviation, and it cuts the
  signal. The source image is in the top ten for 30% of the submissions
  and not for 56%. This spec does not propose it.
- No correction gets to 0.013. The deviation that stays is about five
  times the value of chance.

The limits of the analysis:

- It measures the signal of words alone. The signal of a sketch needs
  harness V1, which the script did not do.
- The null set is sketches of the public dataset. The sketches of the
  players are a different population. Spec IB1 measures the image bias
  on the sends of the players.
- It reads one lineage: `prod-wit-001`, 1,393 images.

## 4. The proposed correction

For one channel `c`, one submission `q`, and one pool image `x`:

```
z(q, x)         = (raw(q, x) − mean of raw(q, ·) across the pool)
                  / (standard deviation of raw(q, ·) across the pool)

m_c(x)          = mean of z(q_bg, x) across the background set
s_c(x)          = standard deviation of z(q_bg, x) across the background set

corrected(q, x) = (z(q, x) − m_c(x)) / s_c(x)
```

Standardizing (architecture §13.3) and fusion (§14) follow as they do
today.

- **Why the submission is standardized first.** The raw scores of two
  submissions have different scales. The mean and the spread of an image
  have a meaning only when each background submission is on one scale.
  The architecture (§3, rule 2) has a caution here. A change of scale of
  the submission before the correction changes the ranking. Here that change
  is deliberate, and it is a part of the method.
- **Why the spread.** Two images with the same mean can have a
  different spread across submissions. The image with the larger spread
  gets the first positions and the last positions more frequently. The
  division by `s_c(x)` gives each image the same spread across the
  background set.
- **A transform that reads the image (I2).** The two tables read the
  image, thus the correction changes the ranking. §3 is the cause.
- **No target (I1).** The two tables come from the background set alone.
  The correction reads the submission and the pool.
- **No fit on a trial of a player (I6).** The background set is the set
  of today. O7 (§11) is the ruling on a different background set.
- **A background submission that does not activate the channel** adds
  nothing to the tables of that channel, as it does today.
- **A spread of zero.** If `s_c(x)` is zero for an image, the build of
  the tables stops with an error. It does not write a default value.

## 5. What a build changes

- **The architecture.** §13.1 and §13.2 get the new formula and the two
  tables, and §3 gets a sentence on the standardized submission.
- **`CLAUDE.md` §5.** The tier table tells that the Layer 5 formula is
  fixed. The table gets a dated note.
- **The `Normalize` contract.** `CLAUDE.md` §5 holds
  `Callable[[PoolScores, PoolScores], PoolScores]`: the raw scores and
  the commonness table. The correction of §4 reads two tables. O3 (§11)
  is the ruling.
- **The glossary.** `m_c(x)` is the commonness score of today on a new
  scale. `s_c(x)` has no name. O4 (§11) is the ruling.
- **`core/normalize.py`** gets the new pure function.
- **`pipeline/commonness.py`** builds the two tables for each channel
  from one read of the background set. The commonness config hash holds
  the name of the method (I4).
- **The fusion weights.** The weights of today were fitted with the
  correction of today. O5 (§11) is the ruling.
- **A new scoring configuration.** The trial rows of the pinned
  configuration stay, and a second configuration writes adjacent rows
  (spec SC1 rule 4). O6 (§11) is the ruling on the boards.
- **Harness V5** gets the statistic of §3 and a line. O2 (§11) is the
  ruling.

## 6. Gates before an adoption

Each gate is a record with numbers, for the new scoring configuration:

1. **V1.** The signal of a sketch is not below the value of today.
2. **V2.** The trial scores of the null set keep an equal spread from 0
   to 1.
3. **V3.** The curve stays monotone.
4. **V4.** Each channel has a measured effect with the weights of O5.
5. **V5.** The record holds the statistic of §3, and it is on the
   correct side of the line of O2.
6. **The rescore test.** Each stored trial row of each pinned
   configuration comes again byte for byte.

## 7. What does not change

- Layer 0, Layer 1, Layer 8, and Layer 9.
- The pool, its near-duplicate groups, and the decoy set.
- Each stored record and each frozen store.
- The pick of the target.
- The trial rows of the configuration of today.

## 8. Not in this spec

- **Tables from the sends of the players.** Architecture §13.2 names
  that migration. The table of spec IB1 tells how large the difference
  between the two populations is.
- **A removal of pool images.** A removal is a new pool version.
- **A subtraction of the image bias from a trial score.** It is a
  transform that reads the image after the ranking. It is against
  rule I2.
- **The quantile correction.** §3 shows that it cuts the signal.

## 9. Testing

- The new function agrees with the formula of §4 on fixed inputs, and
  it does not change its arguments.
- An image with a larger mean across the background set gets no
  advantage. The test uses a background set of random scores with a
  planted constant for one image. The mean rank of that image is 0.5.
- A constant added to each image of one submission does not change the
  ranking.
- A table with a spread of zero stops the build.
- The length of the result is `N`.
- The invariant tests of `CLAUDE.md` §9 stay green. No module before
  `core/ranking.py` reads a target.

## 10. Build items, after the rulings

1. **CC1.1.** The analysis of §3 as a part of harness V5. It gives the
   mean rank of each image across the null set, the deviation of the
   means, and the value of chance.
2. **CC1.2.** The pure function of §4 with its unit tests.
3. **CC1.3.** The build of the two tables and the config hash.
4. **CC1.4.** The architecture text, the note of `CLAUDE.md` §5, and the
   new scoring config.
5. **CC1.5.** The gates of §6, each with its record.
6. **CC1.6.** The adoption: the server configuration, and the adjacent
   rows of O6.

## 11. Rulings of 2026-12-08

The owner gave each ruling on 2026-12-08.

- **O1 — the adoption.** Adopted. Layer 5 gets the correction of §4.
- **O2 — the line of V5.** The statistic is the deviation of the mean
  rank of §3, as the field `image_rank_deviation` of the V5 record. The
  line is 0.10, for the sketch alone and for the sketch with its
  description. A deviation at or below 0.10 is on the correct side.
- **O3 — the `Normalize` contract.** Alternative (a). The commonness of
  one channel is one frozen record, `CommonnessTable`, with the name of
  the rule and two arrays. `Normalize` keeps two arguments: the raw
  scores and that record.
- **O4 — the name of `s_c(x)`.** The term is **commonness spread**,
  written `spread_c(x)`. Architecture §2 gets the entry.
- **O5 — the fusion weights.** Alternative (b). A new fit with the
  procedure of spec F1, on the fit data of that spec and on no trial of
  a player. The owner gives the verdict on the fit record before the
  weights freeze. The placement channel stays cut for this lineage, as
  the owner ruled on 2026-11-13.
- **O6 — the boards and the skill number.** Alternative (b). Each daily
  send and each instant send gets an adjacent row of the new
  configuration. The boards and the skill numbers read the new rows.
- **O7 — the background set.** Alternative (a): the background set of
  today.
- **O8 — what a result page tells.** A page shows the score of the
  active configuration alone, and it does not name an earlier score.
- **O9 — the rule.** The rule of the mean alone, `image-mean-v1`
  (§12.9), and not the rule of §4. The owner accepts the two values of
  that rule on the incorrect side of a gate. The first is the deviation
  of the sketch alone in V5, 0.1072 against the line of O2. The second
  is the first ten and the mean target rank in V1, against gate 1 of
  §6. The line of O2 and the text of §6 do not change. The production
  config is `configs/scoring/prod-wit-mixed-mean.json`.

**Ruling O8 and the architecture do not agree.** Architecture §21
(rescore, do not migrate) tells to keep the earlier version where the
players can see it for a time, thus they can see what changed. Ruling O8
shows the new score alone on each page.

The results index (spec BR1) holds the two rows of each daily send,
with the column `pinned`. The public database (spec R1) shows the new
scores, as the pages do (§12.10). This build does not change the text of
§21. The owner rules if §21 gets a dated note.

## 12. Build notes

### 12.1 What the build adds

- **The rules.** `core/normalize.py` gets the rules
  `image-mean-spread-v1` and `image-mean-v1` (§12.9). The commonness
  section of a scoring config names its rule in the field
  `correction_rule`. A config with no field has the rule
  `twice-raw-v1`, the formula of today.
- **The tables.** For the rule `image-mean-spread-v1`,
  `pipeline/commonness.py` writes a second file for each channel,
  `<channel>.spread.npy`, adjacent to the table of the mean. The name of
  the rule enters the commonness config hash.
- **Harness V5.** `validation/image_rank.py` calculates the statistic
  of §3, and the V5 record holds it with the line of O2.
- **The configs.** `configs/scoring/prod-wit-mixed-mean.json` is the
  scoring config of the production lineage with the rule of O9.
  `configs/scoring/prod-wit-mixed-cc1.json` has the rule of §4, and
  its records stay as the measurements of §12.8.

### 12.2 The hashes of the earlier configurations

The field `correction_rule` enters the config JSON and the hashes only
when it is not `twice-raw-v1`. Each scoring config of today thus keeps
its scoring hash and its commonness hash, and each stored trial row
comes again byte for byte (rule I4).

### 12.3 Where the new rows are

- **A daily send.** The adjacent row is in the store, as spec SC1 rule
  4 tells: `days/<day>/trials/<player>.<hash8>.json`.
- **An instant send.** The adjacent row is a cache below the data root:
  `instant-rows/<hash8>/<date>/<trial_id>.json`. The stored send and its
  stored target give it again (rule I4), thus it is not a play record.
  The build adds no stored record type, and no new frozen store.

The command `sv day rescore --config <file>` writes the two types of
rows. With no range of dates it also scores each settled instant send.
The command `sv rollup assemble --scoring-config-hash <hash>` then
writes the boards of the new configuration.

### 12.4 What the server reads

- At its start, the server calculates the scoring hash of the config
  that it names: the active configuration
  (`service/scoring.py`, `config_scoring_hash`). It reads the config
  and the slot hashes, and not the pool.
- The server does not start when a revealed day or a settled instant
  send of a different configuration has no row of the active
  configuration, or when the skill board of the active configuration is
  not there (`service/active_rows.py`, `missing_rows`). The message
  names the two commands of §12.3.
- The reveal, the history, the boards, the export of a player, the
  instant result, and the public trial page read the rows of the active
  configuration.

### 12.5 The day of the change

A day keeps the scoring config of its open. A day that opens before the
server changes its config thus closes with the earlier config. Its
reveal also writes the adjacent rows of the active configuration and
adds the day to the boards of that configuration (`service/day.py`,
`reveal_day`).

### 12.6 Known limits

- **A pending instant send.** The step that gives a result to an
  instant send refuses a send of a different configuration (spec IM1). An instant send with no result
  when the server stops for the change thus stays pending. This limit
  was there before this spec. Stop the server at a time when no instant
  send waits for its pulse.
- **The operator console** reads the pinned row of each daily send.

### 12.7 The measured values before the fit

Harness V5 on the production lineage `prod-wit-001` (1,393 images),
with the provider cache alone and no network, and with the weights of
today (0.5 and 0.5):

| Config | Deviation, sketch | Deviation, sketch and description | Images above 3.0 times the equal share |
|---|---|---|---|
| Today, `twice-raw-v1` | 0.1288 | 0.1246 | 83 |
| `image-mean-spread-v1` | 0.0993 | 0.0780 | 26 |

The value of chance is 0.013 (§3). The two values of the new rule are on
the correct side of the line of O2. The margin of the sketch alone is
small: 0.0993 against the line of 0.10, and the analysis of §3 gave
0.076. A sketch alone activates the outline channel alone, thus the
weights do not change that value. A possible cause: the outline tables
come from 739 background submissions, and the synthetic submissions
with rectangle groups are a part of them. A different background set is
a change of O7.

### 12.8 The fit and the gates

Each record is in `validation/records`, with its verdict field open.
Each run read the provider cache alone and sent nothing.

- **The fit (O5).** `fit-prod-wit-cc1-5098880a.json`, with the fit
  config `configs/fit/prod-wit-cc1.json`. That config is
  `configs/fit/prod-wit.json` with a different tag: the name of a fit
  record comes from the hash of its fit config, and the record of
  2026-11-13 holds the verdict of that fit. The winner is element 0.45,
  outline 0.45, and placement 0.10, at 0.905334 on the fit trials and
  0.899306 on the holdout trials. With the placement channel cut, the
  best mix is element 0.50 and outline 0.50, at 0.905321: the frozen
  weights of today. The scoring hash thus stays `a50b8530`, because
  `fusion.fit_record` is not in the hash.
- **V1 — on the incorrect side of gate 1.**
  `v1-prod-wit-photo-inst-sym-cc1-13681d43.json`, the sketch alone, 200
  pairs in 1,593 images:

  | Record | First rank | First ten | Mean trial score | Mean target rank |
  |---|---|---|---|---|
  | Today, `v1-prod-wit-photo-inst-sym-55e1fa23` | 0.600 | 0.940 | 0.9983 | 3.7 |
  | `image-mean-spread-v1` | 0.525 | 0.875 | 0.9951 | 8.8 |

  Pair by pair, the new rule gives 69 targets a lower position and 24
  targets a higher position (sign test, p = 0.000003). It removes 15
  targets from the first ten and adds 2 (p = 0.002). Gate 1 of §6 tells
  that the signal of a sketch is not below the value of today, and this
  record shows a lower signal.
- **V2.** `v2-prod-wit-mixed-cc1-6b3b21be.json`: on 500 null trials the
  Kolmogorov-Smirnov (KS) statistic is 0.0252 (significance 0.91), and
  the mean trial score is 0.5006. Today: 0.0283 and 0.4959.
- **V3.** `v3-prod-wit-cc1-6307958e.json`: monotone, with the level
  means 0.99998, 0.99896, 0.94184, 0.73685, and 0.44595. The interval of
  level 4 (0.406 to 0.486) does not hold 0.5, as in the record of today
  (0.409 to 0.490).
- **V4.** `v4-prod-wit-cc1-eb8648c4.json`: a new fit with the outline
  channel out costs 0.0153 on the holdout trials, and with the element
  channel out 0.0727. Today: 0.0150 and 0.0708. The placement channel
  costs 0.0003, below the line of 0.01, thus the cut of 2026-11-13 stays
  correct.
- **V5.** `v5-prod-wit-cc1-1210f367.json`: the deviation is 0.0993 for
  the sketch alone and 0.0780 for the sketch with its description, with
  chance at 0.0129. The two values are on the correct side of the line
  of O2 (§12.7). 26 images are above 3.0 times the equal share, against
  83 today.
- **The rescore test.** The full suite passes: 2790 tests, 5 skipped,
  with each frozen store and the rescore invariant.

### 12.9 The rule of the mean alone

The owner asked for the measurements of a third rule before a ruling on
gate 1: `image-mean-v1`. It is the correction of §4 with no division by
the commonness spread:

```
corrected(q, x) = z(q, x) − m_c(x)
```

Its table holds the mean alone, and a table of that rule with a spread
stops the scoring. The name of the rule enters the hashes, as for
`image-mean-spread-v1` (§12.2). The configs are
`configs/scoring/prod-wit-mixed-mean.json` and
`configs/scoring/prod-wit-photo-inst-sym-mean.json`. Each run read the
provider cache alone and sent nothing, and each record has its verdict
field open.

| Record | V1 first rank | V1 first ten | V1 mean target rank | V5 deviation, sketch | V5 deviation, sketch and description | V5 images above 3.0 times the equal share |
|---|---|---|---|---|---|---|
| Today, `twice-raw-v1` | 0.600 | 0.940 | 3.7 | 0.1288 | 0.1246 | 83 |
| `image-mean-v1` | 0.615 | 0.915 | 5.0 | 0.1072 | 0.0839 | 66 |
| `image-mean-spread-v1` | 0.525 | 0.875 | 8.8 | 0.0993 | 0.0780 | 26 |

- **V1.** `v1-prod-wit-photo-inst-sym-mean-6874ee5c.json`, the same 200
  pairs as §12.8. We compare pair by pair. Against today, the rule of
  the mean alone gives 43 targets a lower position and 23 a higher
  position (sign test, p = 0.019). It removes 5 targets from the first
  ten and adds none (p = 0.063). It removes 6 targets from the first
  position and adds 9 (p = 0.61). The first rank is not below the value
  of today. The first ten is below it, and the mean target rank is a
  lower position than today (5.0 against 3.7).
  Against `image-mean-spread-v1`, it gives 70 targets a higher position
  and 26 a lower position (p = 0.000008).
- **V5.** `v5-prod-wit-cc1-76784cc9.json`: the deviation of the sketch
  with its description, 0.0839, is on the correct side of the line of
  O2. The deviation of the sketch alone, 0.1072, is on the incorrect
  side. Chance is 0.0129.
- **V2.** `v2-prod-wit-mixed-mean-3cf6c2eb.json`: on 500 null trials the
  KS statistic is 0.0250 (significance 0.91), and the mean trial score
  is 0.4994.
- **V3, V4, and the fit of O5.** After ruling O9, §12.11.

The division by the commonness spread costs the most signal of a sketch
in V1. It changes the deviation of the sketch with its description by
0.006 alone. The two rules are near the line of O2 for the sketch
alone, on its two sides.

### 12.10 The public database

The owner ruled on 2026-12-08 that the public database also shows the
new scores. The build of a snapshot (`service/public.py`) reads the
rows of the active configuration, as the server does (§12.4):

- The command reads the scoring config that the config file of the
  server names, and the table `meta` gets the key
  `scoring_config_hash`.
- Each trial of a daily send and of an instant send is the row of the
  active configuration. For a day of that configuration it is the
  pinned row, else the adjacent row. The day ranks are of that configuration.
- The table `configs` holds the active configuration, and the
  configuration of each day in the file.
- A send with no row of the active configuration stops the build, and
  so does a day with no day-score file at it. The message names the
  command of §12.3. The file thus does not hold scores of two
  configurations.

Spec R1 §5 gets a dated note.

### 12.11 The fit and the gates of the rule of O9

Each run read the provider cache alone and sent nothing. The verdict
field of each record other than the fit record is open.

- **The fit (O5).** `fit-prod-wit-mean-bd9c42c6.json`, with the fit
  config `configs/fit/prod-wit-mean.json`: `configs/fit/prod-wit.json`
  with the tag `prod-wit-mean`, for the cause of §12.8. The winner is
  element 0.45, outline 0.50, and placement 0.05, at 0.906462 on the fit
  trials and 0.900209 on the holdout trials. With the placement channel
  cut, the best mix is element 0.50 and outline 0.50, at 0.906435: the
  frozen weights of today. The scoring hash of
  `configs/scoring/prod-wit-mixed-mean.json` thus stays `fb8b7923`.
  **Verdict of the owner, 2026-12-08: `pass`.** The weights freeze at
  element 0.50 and outline 0.50. The two configs of the rule of O9 name
  the new fit record, and the verdict fields of that record hold the
  verdict.

  | Fit record | Winner | Fit trials | Holdout trials | Element 0.50, outline 0.50 |
  |---|---|---|---|---|
  | Today, `fit-prod-wit-43b3ca6a` | 0.45, 0.50, 0.05 | 0.906632 | 0.900987 | 0.906615 |
  | `image-mean-v1` | 0.45, 0.50, 0.05 | 0.906462 | 0.900209 | 0.906435 |
  | `image-mean-spread-v1` | 0.45, 0.45, 0.10 | 0.905334 | 0.899306 | 0.905321 |

- **V3.** `v3-prod-wit-mean-3cbef54d.json`: monotone, with the level
  means 0.99999, 0.99925, 0.94227, 0.73545, and 0.44613. The interval of
  level 4 (0.407 to 0.486) does not hold 0.5, as in the record of today.
- **V4.** `v4-prod-wit-mean-06b0ac3e.json`: a new fit with the outline
  channel out costs 0.0151 on the holdout trials, and with the element
  channel out 0.0708. Today: 0.0150 and 0.0708. The placement channel
  costs −0.0001, below the line of 0.01, thus the cut of 2026-11-13
  stays correct. With the placement channel out, the new fit is element
  0.50 and outline 0.50.
- **V1, V2, and V5.** §12.9.

