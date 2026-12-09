# Spec IB1 — the image bias: one analysis table for the pool

**Status:** ruled 2026-12-06 (§11), built on branch `feat/image-bias`. O9
and O10 (§12) are open. §14 records the changes made at build time.
**Phase:** after the production cutover. The production pool is
`prod-wit-001` (1,393 images), and daily and instant trials are in play.
**Architecture sections:** §13 (Layer 5, commonness), §16 (Layer 8), §17
(Layer 9), §23 (V5).
**Working agreement:** `CLAUDE.md` §2 (I1, I2, I3, I4, I6, I7), §5, §9,
§10.
**Input:**

- the owner's observation of 2026-12-06: some photographs seem to get
  better results than others
- spec AG1 §3 and §5, the corrected score and the day number
- spec P4 §11, harness V5, and its record
  `validation/records/v5-prod-wit-b120e769.json`
- spec R1 §7, what the public database does not hold
- spec SC1, stored files do not change
- spec OC1 §3.4, the commands that go to a module command

This spec adds one offline command and one directory of analysis data. It
touches no layer of the scoring path, no stored record, no pool artifact,
no commonness table, and no public file.

---

## 1. Purpose

The owner sees that some photographs seem to be better: a day with such a
photograph as the target seems to give higher trial scores. The
architecture has a name for the cause. An image with a high baseline
appeal ranks high for a submission that has no connection with it, and
Layer 5 removes that appeal with the commonness tables (§13). The tables
come from a background set that is not the sends of the players. If the
sends of the players are a different population, a part of the appeal
stays in the fused score.

This spec measures what stays. For each pool image it calculates the
**image bias**: how far above or below 0.5 the image lands as a candidate
target, as a mean across the settled sends. The result is a table for
analysis at a subsequent time. Nothing reads it to score a trial.

The image bias does not move chance. The beacon picks the target with an
equal chance for each pool image, thus the expected trial score with no
skill stays 0.5 (spec AG1 §5). The image bias is a difference between
days: with no skill, the expected trial score of a day with the target
`x` is `0.5 + bias(x)`.

## 2. What stands today, with evidence

- **No number for each image is kept.** `core/ranking.py`, `day_rank`,
  calculates the day number `A(t)` of each candidate `t` and gives back
  the rank of the target alone. Harness V5 counts how frequently each
  image is in the first ten positions across the background set
  (`validation/v5.py`), and writes the histogram and no row for an image.
- **The correction has a measured tail.** The V5 record of the production
  lineage has 83 of 1,393 images above 3.0 times the equal share. The
  outline slope is +0.279 and the element slope is −0.244.
- **The tables do not read the players.** `pipeline/commonness.py` makes
  each table from the background set of the scoring config. The
  architecture (§13.2) tells the reader to move to the submissions of the
  players when there are sufficient of them.
- **The trial store holds each raw send.** A daily send is in
  `store/days/<day>/submissions/`, and an instant send is in
  `store/instant/<date>/<trial_id>/send.json`. The scoring path from a
  raw send to the fused pool scores has no target
  (`pipeline/score.py`).
- **The provider cache has no read-only mode.** `resolved_rows` in
  `providers/embedding_rows.py` reads the cache first and sends a `POST`
  for each vector that is not there. `deploy/sv` gives the provider key
  to each command.

## 3. Definitions

### 3.1 The candidate score

A **surface** is one score vector of a send, with one number for each
pool image: the fused score, the standardized score of one weighted
channel, or the raw score of one weighted channel (before the commonness
correction).

For a send `s`, a surface with the vector `v`, and a candidate image
`x`:

```
decoys(x)   = the pool minus the near-duplicate group of x
D(x)        = the count of decoys(x)
beaten_s(x) = #{y in decoys(x) : v(y) < v(x)}
tied_s(x)   = #{y in decoys(x) : v(y) = v(x)}
c_s(x)      = (beaten_s(x) + 0.5 × tied_s(x) + 0.5) / (D(x) + 1)
```

`decoys(x)` is what `decoy_set` gives (`core/ranking.py`), and `c_s(x)`
is the corrected score of spec AG1 §3 with `x` in the position of the
target. For the fused surface and the target of the send, `beaten`,
`tied`, and `D` are the stored numbers of the trial row.

### 3.2 The counted cells

A cell is one pair of a send and a candidate. The cell of `s` and `x` is
**counted** when the target of `s` is not in the near-duplicate group of
`x`. A cell that is not counted adds nothing to a sum of `x`
(D3).

The cause: if the players have skill, a send has a connection with its
own target. The rule keeps that connection out of the image bias. The
image bias of `x` thus comes from sends that were for a different
photograph.

### 3.3 The image bias

For a surface, a set of sends, and a candidate `x`:

```
n(x)    = the count of counted cells of x
bias(x) = Σ over counted cells of (c_s(x) − 0.5) / n(x)
```

With groups of one image, the values `c_s(x) − 0.5` of one send sum to
zero across the pool. The image bias is thus relative: an image above
zero implies images below zero.

The table gives each image bias for three sets of sends: `daily`,
`instant`, and `all`.

### 3.4 The standard errors

The table gives three standard errors for each image bias (D6). Not one
of them is a test, and the table has no mark for an image.

- **`se_null`:** `√((1 − (D(x) + 1)⁻²) / (12 × n(x)))`. It is correct
  when each send gives each pool image an equal chance of each position,
  the sends have no connection with each other, and no two scores are
  equal. The candidate score is then one of `D + 1` centers of the unit
  interval with equal chance.
- **`se_send`:** the sample standard deviation of `c_s(x) − 0.5` across
  the counted cells, divided by `√n(x)`. It is `null` when `n(x)` is
  below 2.
- **`se_owner`:** the sends of one owner are one group. An account can
  make 20 instant sends in a day and a guest 5 (`service/limits.py`),
  thus the sends of one owner are not samples with no connection. With
  `T_o` the sum of `c_s(x) − 0.5` across the counted cells of owner `o`
  and `n_o` their count:

  ```
  se_owner(x) = √(Σ over owners of (T_o − bias(x) × n_o)²) / n(x)
  ```

  It is `null` when fewer than 2 owners have a counted cell of `x`. The
  owner of a daily send is its player. The owner of an instant send is
  the owner of its start record. An account with daily sends and instant
  sends is one owner in the set `all`.

`se_owner` is the headline (D6). With 1,393 images, about 70 images are
more than 1.96 standard errors from zero by chance alone. A reader of
the table must not read one image as a result.

### 3.5 The other columns

- **The first ten positions.** For each surface, the count of counted
  cells in which `x` is in the first ten positions of
  `argsort(−v, stable)`: the rule and the ten of harness V5
  (architecture §23, `validation/v5.py`). The equal share is
  `10 × n(x) / N`.
- **The mean score.** For each surface, the mean of `v(x)` across the
  counted cells. On a raw surface this mean has the unit of the
  commonness table of that channel (D5).
- **The stored commonness.** The value of the commonness table of each
  weighted channel at `x`.
- **The image as the target.** The number of revealed days with `x` as
  the target, the number of sends with `x` as their target, and the mean
  corrected score of those sends, from the stored counts. These three are
  a description. With no skill, `0.5 + bias(x)` is the expected value of
  that mean, and the two do not share a send.

## 4. What the command reads

Note, 2026-12-09 (spec CC2 §3, rulings R1 and R2): a day or a send of
the wired preparation and a different scoring hash reads with its row of
the wired configuration, and the flag `--candidate` reads each send with
no row. Spec CC2 §3 and §12 give the rules and the names of the counts.
The items below give the rules of before that change.

- **One scoring configuration for each run.** The command wires one
  scoring config: the config of the server configuration, or the config
  that `--config` names.
- **The days (D1).** A day with the status `revealed`, the preparation of
  the wired config, and the scoring hash of the wired config. A day with
  a different status is not read.
- **The daily sends.** Each send of such a day with a pinned trial row. A
  send with a quarantine record has no trial row and is not read. An
  adjacent trial row of a different config is not read.
- **The instant sends.** Each send with a result record, the preparation
  of the wired config, and the scoring hash of the wired config. A send
  with no result is not read.
- **A different lineage.** A day or a send of a different preparation or
  a different scoring hash is not read. `meta.json` counts each such
  group, and the command prints the counts. A second run with that config
  reads them.
- **Withheld sends and removed accounts (D7).** They are read. The table
  holds no text, no sketch, and no player name.
- **From the raw send.** Each send goes through the scoring path again:
  `validate_submission`, `encode_submission`, `standardized_channels`,
  and `fuse`. The command reads no file of `data/day-scores/`.
- **The self-check.** For each send, the command calculates `beaten`,
  `tied`, and `D` at the target of the send on the fused surface, and compares
  them with the stored trial row. One difference stops the command with
  the send named, and the command writes nothing.
- **Dates.** `--from` and `--to` limit the days and the dates of the
  instant trials.
- **No send.** A run that finds no send to read stops with an error.

## 5. No network

The command sends nothing to a provider.

1. The command removes `OPENROUTER_API_KEY` and `VOYAGE_API_KEY` from
   its own environment before it wires a provider.
2. For a slot of the provider `openrouter`, it makes the same encoder
   that the close makes, with the same slot configuration and the same
   cache directory. The client of that encoder has a transport that
   sends nothing: `providers/cache_only.py`. The transport raises
   `ProviderCacheMiss` for each `POST`.
3. The command compares the config hash of each encoder with the slot
   hash of the scoring config. A difference stops the command.
4. For a slot of the provider `fake`, it makes the fake encoder, which
   has no network. A different provider stops the command.
5. A vector that is in the cache is read. A vector that is not in the
   cache raises `ProviderCacheMiss`. The command records the send and
   goes to the subsequent send.
6. After the last send, if one or more sends had a miss, the command
   writes nothing, prints each such send, and stops with the status 1.
   It has no flag that skips a send.

A cause of a miss: the cache key of a sketch is the digest of the bytes
of its rendered PNG (`providers/openrouter/embeddings.py`). A change of
the image library can change those bytes. O9 (§12) is the open ruling on
the remedy.

## 6. The artifact

```
data/image-bias/<index_id 8>/<job_hash 8>/<sends_digest 8>/
  sums.daily.npy
  sums.instant.npy
  sums.all.npy
  images.jsonl
  meta.json
```

- **`job_hash`** is the SHA-256 of the canonical JSON of: the name and
  the version of the command, the scoring config hash, the commonness
  config hash, the count of first positions, the rule of the counted
  cells, the day statuses that are read, and the surface names (I4).
- **`sends_digest`** is the SHA-256 of the canonical JSON of the sorted
  rows of mode, date, trial identifier, and target identifier of each
  send that was read. A run on more sends thus gets a new directory.
- **`sums.<set>.npy`** is a float64 array with the shape (surfaces,
  statistics, N). The third axis follows `image_ids` of the pool index.
  The statistics are sums, thus two arrays of two sets of sends with no
  shared owner add. `meta.json` names the two axes.
- **`images.jsonl`** has one row for each pool image: the image
  identifier, the group identifier, the decoy count, the stored
  commonness, the columns of §3 for each set and each surface, and the
  columns of the image as the target. Measured values have six decimal places.
- **`meta.json`** is written last. It holds the full hashes, each
  parameter with its source, the counts and the date range of each mode,
  the groups that were not read, the counts of the self-check, the
  provider posts (zero) and cache hits, the variance of the image bias
  across the pool adjacent to its value with no skill, the count of
  images above 3.0 times the equal share (spec P4 D9), and
  `"analysis_only": true`.

The artifact holds no player name, no text of a send, and no row for one
send (D4).

## 7. Fences

- **Analysis data.** No scoring, fit, pool, or commonness code reads
  `data/image-bias/`. A test scans the modules for an import of the two
  new modules.
- **I6.** The table is not an input of a fit. A change of the fusion
  weights, a removal of a pool image, or a commonness table that comes
  from this table is a change of the method. It needs its own spec and
  the versioned migration of architecture §13.2. A subtraction of the
  image bias of the target from a trial score is a transform that
  depends on the image (I2), and the same rule applies.
- **I1.** The command reads the target of a send after the pool scores
  of that send are complete, and in the shell. The modules are in
  `service/`, which the fit side cannot import
  (`tests/unit/test_fit_isolation.py`). `core/ranking.py` does not
  change (D2).
- **I7.** The command reads revealed days and settled instant trials
  alone, and no path of the server reads its output.
- **Spec R1 §7.** `images.jsonl` holds each image identifier of the pool.
  It stays in `data/`, which is not in the repository. No record goes to
  `validation/records/`, no table goes to the public database, and the
  command prints no image identifier. A copy of the directory is a copy
  of the pool.
- **Spec SC1.** The command writes below `data/image-bias/` alone. A
  test on each frozen store proves that no stored file changes.
- **No mark.** The table has no flag, no threshold, and no sorted
  sequence of "good" images.

## 8. The command

```
uv run python -m service.image_bias --service-config <path>
    [--config <scoring config>] [--from <date>] [--to <date>]
```

The command prints the counts and the path of the artifact.

`sv analysis image-bias` gives its arguments to this module (D8), as the
commands of spec OC1 §3.4 do. It reads the store and writes no stored
file, and it sends nothing to the server. On the production host:

```
sudo nice sv analysis image-bias
```

## 9. Testing

The statistic (`tests/unit/test_image_bias_stat.py`):

- The candidate counts agree with `rank` and `decoy_set` at each
  candidate, with equal scores and with groups of two and three.
- The day rank that comes from the candidate scores agrees with
  `day_rank`.
- The values of one send sum to zero for groups of one.
- Random vectors give an image bias that agrees with `se_null`.
- A constant added to one image gives that image a positive image bias.
- A cell of the target group is not counted.
- An owner with many equal sends makes `se_owner` larger than `se_send`.

The transport (`tests/providers/test_cache_only.py`):

- An encoder with an empty cache raises `ProviderCacheMiss` and sends
  nothing.
- With a filled cache it gives the stored vectors with zero posts.

The command (`tests/service/test_image_bias.py`):

- On each frozen store, no stored file changes, and the self-check
  compares each send that was read.
- A second run gives the same bytes.
- An open day and an instant trial with no result are not read.
- A miss gives the status 1 and no file, with the provider key in the
  environment.
- The printed text holds no image identifier.

The fence (`tests/unit/test_image_bias_isolation.py`):

- No module of `core/`, `pipeline/`, `pool/`, `providers/`,
  `validation/`, or `tools/` imports the two new modules.
- In `service/`, the operator command alone names them.

## 10. Build items

1. **IB1.1.** This spec.
2. **IB1.2.** `service/image_bias_stat.py` with its unit tests.
3. **IB1.3.** `providers/cache_only.py` with its unit tests.
4. **IB1.4.** `service/image_bias.py` with the tests of the command and
   the fence.
5. **IB1.5.** The `sv analysis image-bias` command and the sentence in
   spec OC1 §3.4.

## 11. Decisions, ruled 2026-12-06

The owner ruled O1 to O8 as proposed.

- **D1 (O1) — the days.** `revealed` days alone.
- **D2 (O2) — Layer 8.** `core/ranking.py` does not change. The pure
  module calculates §3.1 pair by pair, and the tests hold it
  equal to `rank`, `decoy_set`, and `day_rank`.
- **D3 (O3) — the counted cells and the first positions.** A cell is not
  counted when the target of the send is in the near-duplicate group of
  the candidate. The count of first positions is ten, from harness V5. The
  3.0 of spec P4 D9 is in `meta.json` alone.
- **D4 (O4) — what is stored.** Sums for each image. No matrix with a row
  for each send, and no player name.
- **D5 (O5) — before the correction.** The raw surface of each weighted
  channel is in the table, with its mean score in the unit of the
  commonness table.
- **D6 (O6) — the headline standard error.** `se_owner`.
- **D7 (O7) — withheld sends and removed accounts.** They are read.
- **D8 (O8) — the operator command.** `sv analysis image-bias`, with one
  sentence in spec OC1 §3.4.

## 12. Open rulings

- **O9 — the remedy for a miss.** A daily send has a remedy today:
  `sv day day-scores --date <day>` scores the day again with the network
  and fills the cache. An instant send has none: no command scores a
  stored instant send again. The options are a new command that fills
  the cache from stored instant sends, or a flag of this command that
  skips a send with a miss and counts it. This spec builds no remedy.
- **O10 — the Vale vocabulary.** The terms of this spec give no error
  today, thus this spec proposes no change of the vocabulary.

## 13. Not in this spec

- **A correction.** This spec measures the image bias. It changes no
  score.
- **A commonness table from the sends of the players.** Architecture
  §13.2 names that migration. The raw columns of D5 are a first look at
  what such a table holds.
- **A monitor.** Spec PP1 names a V5 hotspot monitor. This command is run
  by the operator when the operator wants the table.
- **A split by the modality of a send.** A channel surface reads the
  sends that activate that channel, and no surface splits the sends by
  what they contain (I5).

## 14. Changes at build time

- **The test of the transport** is `tests/providers/test_cache_only.py`.
  The draft put it in `tests/unit/`. The tests of the OpenRouter
  encoders are in `tests/providers/`.
- **The variance values of `meta.json`** have twelve decimal places. A
  variance of the image bias is small against the six places of a
  measured value.
- **A target that is not in the wired pool** stops the command, with the
  send named.
- **The columns of the image as the target** are `days`, and for each
  set `sends` and `mean`.
- **The fence test** also reads `service/`, and it reads the text of
  each module for the name of the command and of its directory. The
  permitted modules are in that test.
- **Decision D8** adds `analysis image-bias` to the command table of
  spec OC1, with the sentence in spec OC1 §3.4. The command writes no
  journal record, as each module command (spec OC1 ruling D8).
