# Spec CC2 — the background set of the commonness tables

**Status:** ruled 2026-12-09 (§11). This spec changes ruling O7 of spec
CC1 (the background set of today). Build items CC2.1 and CC2.2 are built on branch
`feat/background-set`, and §13 holds the records of candidate A.
CC2.3 waits for the owner's word on those records.
**Phase:** after the switch of the production server to the rule
`image-mean-v1` on 2026-12-09 (spec CC1, ruling O9).
**Architecture sections:** §13.2 (the background set), §23 (V5).
**Working agreement:** `CLAUDE.md` §2 (I1, I2, I3, I4, I6), §5, §9, §10.
**Input:**

- the check on the production server of 2026-12-09: the rank of each
  send with the scoring config of today and with the earlier config
- the instant trial `c2bb18c4` of 2026-12-08: a sketch of handwritten
  words, with the Elder Wand photo as the target
- spec CC1 §3, §12.7, and §12.9: the measurements of the rules
- spec IB1 (`docs/specs/image-bias.md`): the image bias table
- spec P4 decision D11: the background set of the production lineage

The reader of this spec is an AI agent that implements it.

---

## 1. Purpose

The correction of spec CC1 removes the mean of each image across the
background set. It removes only a bias that the background set shows.
An image that gets high scores from a type of sketch that the background
set does not hold keeps its bias.

This spec does three things:

1. It makes the image bias table read the scores of the active
   configuration. The owner then sees the image bias of the sends of the
   players with the scores of today (§3).
2. It measures a background set with no rectangle sketches in the
   outline tables. This candidate needs no network (§4).
3. After the records of candidate A, it builds a background set with
   handwriting and doodles of persons. This candidate needs downloads
   and paid encodings (§5).

---

## 2. What stands today, with evidence

- **The background set** (spec P4 D11) has 1,000 submissions:
  - 500 sketches of the public dataset FS-COCO, from the background
    split, each with its description.
  - 500 synthetic submissions of the generator of source B, with the
    seed `20260813`.

  The synthetic submissions of levels 0 to 2 hold rectangle strokes: a
  rectangle at the box of each element of a relation. The synthetic
  submissions of levels 3 and 4 hold words and no stroke. The outline
  tables thus come from 739 submissions: the 500 sketches and 239
  synthetic submissions with rectangles (spec CC1 §12.7).
- **No background submission is handwriting.** FS-COCO holds sketches
  of scenes of photographs. The rectangles are boxes.
- **The check of 2026-12-09.** 61 sends have a row of the config of
  today and a row of the earlier config. 60 of them have a different
  rank. The scores move to the middle:

  | Sends | Count | Lower with the rule of today | Mean change |
  |---|---|---|---|
  | Earlier score 0.85 or more | 13 | 10 | −0.031 |
  | Earlier score 0.2 or less | 15 | 5 | +0.040 |
  | All | 61 | 31 | −0.005 |

  The median change is 0.038, and the largest changes are near 0.2.
- **The instant trial `c2bb18c4`.** The sketch is two handwritten words,
  and the send has no typed words. The sketch thus activates the outline
  channel alone. The target is the Elder Wand photo (`6cc09feb1104…`).
  Its position goes from 6 to 12 of 1,393. Its score goes from 0.996 to
  0.992. A sketch of handwriting has long thin strokes, and the photo is
  a long thin object.
- **Harness V5, the sketch alone.** The deviation is 0.1288 with the
  earlier rule and 0.1072 with the rule of today. The line of CC1 ruling
  O2 is 0.10 (spec CC1 §12.9).
- **The background set changes the value.** The analysis of spec CC1 §3
  used 800 background submissions: the 500 sketches and 300 of the
  synthetic submissions. It gave 0.076 for the sketch alone with the
  rule of CC1 §4. Harness V5 with the background set of today gave
  0.0993 for the same rule (spec CC1 §12.7). The two runs also have a
  different fit set, thus this is an indication and not a measurement.
- **The image bias table reads the pinned rows alone** (spec IB1 §4).
  After the switch, no send has a pinned row of the config of today
  (`fb8b7923`). The command thus stops with the message `no settled
  send of the wired scoring configuration fb8b7923 is in the store`.
- **Harness V5 has no handwriting.** Its null set is 500 FS-COCO sketches
  of the V2 split. It cannot see the bias of the trial `c2bb18c4`.

---

## 3. The image bias of the sends of the players (build item CC2.1)

The image bias table (spec IB1) gets two changes.

### 3.1 The rows of the wired configuration

Spec IB1 §4 changes as follows:

- **A day or an instant send** can have the preparation of the wired
  config and a different scoring hash. The command reads it with its row
  of the wired configuration. For a daily send, that row is the adjacent trial row
  (`service/active_rows.py`, `read_daily_row`). For an instant send, it
  is the adjacent row in the data root (`active_instant_row`).
- **The self-check** of spec IB1 §4 compares the counts of the command
  with that row.
- **A send with no row of the wired configuration** gets a count, and
  the command does not read it. The command prints the count with the command that writes the
  rows: `sv day rescore --config <file>`.
- **A send of a different preparation** is not read, as today.
- **`meta.json`** gives the count of pinned rows and of adjacent rows
  that the command read.

With this change, the command gives two tables from the same sends:

- With `--config configs/scoring/prod-wit-mixed.json`, the table of the
  earlier rule.
- With the config of the server, the table of the rule of today.

The two tables give the image bias of each image before and after the
switch, for the Elder Wand photo too.

### 3.2 A candidate configuration

A candidate config of §4 or §5 has no row in the store. A rescore
writes the rows of a config as adjacent trial rows. The store keeps each
file for all time (rule I4), and a candidate can stay a candidate. This
spec thus adds a flag to the command:

- **`--candidate`.** The command reads each settled send of the
  preparation of the wired config, with no check of its scoring hash.
  It does not do the self-check, because no stored row agrees with a
  candidate config. `meta.json` gets `"candidate": true`.
- The command writes no file in the store. The tables of the candidate
  go to the data root of the server, as for a rule of today.

### 3.3 The invariants

- **I1.** The table does not change a score. The target enters the table
  as in spec IB1 §3.2: a cell with the target of its send is not counted.
- **I6.** The table is an analysis, as harness V5 is (spec P4 D9). It
  enters no fit, and no weight comes from it. The candidates of this
  spec are fixed before the measurement (§4, §5), thus the table cannot
  select a background set from many. The gates of §6 are the records of
  the harnesses, and the table is a description for the owner.

---

## 4. Candidate A: the outline tables with no rectangles (build item CC2.2)

### 4.1 What changes

The outline tables come from the 500 sketches of the dataset half
alone. The element tables and the placement tables keep the full
background set.

- **The config.** The commonness section gets the field
  `outline_background` with the value `"dataset"`. A config with no
  field has the background set of today. The field enters the config
  JSON and the hashes only when it is there, as `correction_rule` does
  (spec CC1 §12.2). Each config of today thus keeps its hashes.
- **The build of the tables.** `build_tables`
  (`pipeline/commonness.py`) reads one background set and knows nothing
  about its sources (spec P4 D12). It does not change. The caller builds
  the tables two times: from the full background set, and from the
  dataset half alone. The outline table comes from the second build,
  and the other tables from the first. The meta file of the tables gives
  the count of contributors of each channel.
- **The rule** stays `image-mean-v1`.

### 4.2 Why this candidate first

- The vectors of the 500 sketches are in the provider cache. The tables
  and the harnesses run from the cache, with no network and no cost.
- The rectangles are not sketches of a player. A player sketches lines
  and shapes, and does not sketch the box of each element.

### 4.3 A risk

The outline tables read 500 submissions and not 739. The mean of each
image thus has a larger standard error. Architecture §13.2 asks for a
background set of thousands of submissions. The records of §6
show if the smaller set is worse.

### 4.4 The measurements

From the provider cache, for the config of candidate A:

- The tables.
- Harness V5, for the sketch alone and for the sketch with words.
- Harness V1, V2, V3, and V4, with the weights of today.
- The image bias table of §3.2 on the production server. The tables of
  candidate A go from the laptop to the server.

The new fit of spec CC1 O5 follows only if the owner adopts the
candidate.

---

## 5. Candidate B: handwriting and doodles of persons (build item CC2.3)

This candidate follows the records of candidate A (R4).

### 5.1 What changes

The background set gets a third source: sketches of persons, with no
words. Each one is strokes alone.

- **Handwriting: 250 samples of the dataset rmpp-hwr-db** (R5). Lines
  of English text, written with a stylus on a tablet. The license is
  CC BY 4.0. The text of a sample is not a word of the pool, and the
  sample stays a sketch with no words.
- **Doodles: 250 drawings of the dataset `Quick, Draw!`** (R5). Fast
  drawings of persons in a browser game, from 345 categories. The
  license is CC BY 4.0. The build does not read the name of the
  category, and it reads each drawing of a file, with no filter on the
  field `recognized`.

A seeded random selection picks the samples, thus the background set reproduces
byte for byte. Each dataset gets a section in the commonness config, as
FS-COCO has today: the source, the SHA-256 of each file, and the
`coordinate_extent`. The strokes go to the canvas coordinates of the wire
record, and the record walks the production path (I5).

A sketch with no words activates the outline channel alone. The element
tables and the placement tables thus do not change.

### 5.2 The count of rmpp-hwr-db

The dataset does not publish its count of writers and samples. The
first step of CC2.3 thus counts the English samples and the writers in
the download.

- **500 English samples or more.** The handwriting comes from
  rmpp-hwr-db: 250 samples for the background set and 250 for the null
  set of §5.5.
- **Less than 500.** The handwriting comes from UJI Pen Characters
  version 2 (CC BY 4.0, 11,640 letters of 60 writers). The generator
  puts the letters of one writer in a line as words. The letter shapes
  are of persons, and the distance between the letters is synthetic.
- **The writers.** When the dataset names the writer of each sample,
  the background set and the null set hold different writers. The paid
  step of §5.4 prints the count of writers, and the owner reads it
  before the start.

### 5.3 Why

The sends of the players hold sketches of words and loose strokes, made
fast on a screen. The trial `c2bb18c4` is one. The correction removes
the bias of such a sketch only when the background set holds sketches of
that type. Sketches of persons are nearer to the sends than the output of
a synthetic generator.

### 5.4 The downloads and the cost

- **The downloads.** The owner downloads the files, because each
  network command is the work of the owner. rmpp-hwr-db is a GitHub
  repository with a copy on Hugging Face. `Quick, Draw!` has one file for
  each category in a Google Cloud Storage bucket. Each category file
  holds many thousand drawings, thus the build reads a set of
  categories and not all 345. CC2.3 proposes that set, with the count of
  bytes to download, before the download.
- **The encodings.** Each new sketch needs a vector of the sketch
  encoder, thus a paid `POST` to the provider. The background set and
  the null set give 1,000 new vectors. Before it sends a vector, the
  build prints the count of new vectors and the counts of §5.2. It also
  prints the price of one vector, from the records of the provider
  cache. The owner starts the paid step (R7).

### 5.5 A null set of sketches of persons

Harness V5 cannot see this bias today (§2). The same datasets give a
null set of 500: 250 of handwriting and 250 doodles. It has a different
seed and no sample of the background set. No table reads it.
Harness V5 gets a third mode on that set. A smaller deviation on the
null set of FS-COCO alone does not show that the candidate helps the
sends of the players.

### 5.6 The credits

The license CC BY 4.0 asks for a credit. The table of datasets in
`README.md` gets a row for each dataset that the build reads, with its
license. The references get the citation of each. rmpp-hwr-db asks
for the credit "rmpp-hwr-db contributors" with the URL of the
repository.

### 5.7 A limit

A stylus on a tablet does not make the handwriting of a mouse or a
finger on the canvas of the game. The null set of §5.5 has the same
limit. The image bias table of §3 is the check on the sends of the
players.

---

## 6. Gates before an adoption

Each gate is a record with numbers for the config of the candidate. It
compares with the records of the rule of today (spec CC1 §12.9 and
§12.11):

1. **V1.** The first rank and the first ten are not below 0.615 and
   0.915.
2. **V2.** The trial scores of the null set keep an equal spread from 0
   to 1.
3. **V3.** The curve stays monotone.
4. **V4.** Each channel has a measured effect.
5. **V5.** The deviation of the sketch alone is below 0.1072.
   The deviation of the sketch with words is below 0.0839.
   For candidate B, the third mode of V5 (§5.5) also has a
   deviation below the value of the rule of today.
6. **The image bias table** of §3.2 is a description for the owner, and
   not a gate (§3.3).
7. **The rescore test.** Each stored trial row of each pinned
   configuration comes again byte for byte.

---

## 7. What a switch changes

An adopted candidate is a new scoring configuration with a new
commonness hash and a new scoring hash. The switch is the procedure of
`deploy/README.md` §11, with the name of the new config and of its
tables. A rescore writes the adjacent rows. The boards of the new
configuration follow, and then the server config names it. No stored
row changes. The pages show the new scores alone (spec CC1, ruling O8).

---

## 8. What does not change

- The rule `image-mean-v1` and the weights of spec CC1 O5.
- Layer 0, Layer 1, the atom types, and the element schema.
- The pool, the preparation, and each stored record.
- The dataset half and the synthetic half of the background set.

---

## 9. Not in this spec

- **Candidate C: the sends of the players as the background set.**
  Architecture §13.2 tells to move to the submissions of the players
  when there are thousands of them. The store holds 61 sends with a
  result today. Spec P4 D11 tells that no table reads a send of a
  player. This candidate thus needs its own spec, with a ruling on D11
  and on I6.
- **A different rule.** The quantile rule of spec CC1 §3 cuts the signal
  of the words, and this spec does not propose it.
- **A schedule for new tables.** Architecture §13.2 tells to make the
  tables again on a schedule. That procedure follows candidate C.

---

## 10. Build items

- **CC2.1** — the image bias table: the rows of the wired configuration
  (§3.1) and the flag `--candidate` (§3.2), with tests on a frozen store.
- **CC2.2** — candidate A: the field `outline_background`, the two
  builds of §4.1, the config, the tables, and the records of §4.4.
- **CC2.3** — candidate B, after the records of candidate A (R4). It
  holds the count of §5.2 and the dataset sections of the config. It
  also holds the null set, the third mode of V5, the paid encoding step,
  the credits, and the records.

CC2.1 and CC2.2 use no network and have no cost. CC2.3 needs downloads
and paid encodings, and the owner starts the two.

---

## 11. Decisions, ruled 2026-12-09

The owner ruled R1 to R9 on 2026-12-09.

- **R1 — the rows of the wired configuration.** Yes: the image bias
  table reads the adjacent row of a send of an earlier configuration
  (§3.1).
- **R2 — a candidate configuration.** The flag `--candidate` (§3.2). The
  store holds rows of an adopted configuration alone.
- **R3 — candidate A.** Build and measure it (§4).
- **R4 — candidate B.** Yes, after the records of candidate A (§5).
- **R5 — the source of candidate B.** Changed from the draft. The draft
  proposed a font with single strokes and synthetic loose strokes. The
  owner asked for datasets of persons:
  - Handwriting from rmpp-hwr-db, with UJI Pen Characters version 2 as
    the alternative (§5.2).
  - Doodles from `Quick, Draw!` in the position of the synthetic loose
    strokes.

  The research of 2026-12-09 also found three datasets with different
  terms. BRUSH (27,649 sentences of 170 writers) and IAM-OnDB are for
  non-commercial research alone. The terms of UNIPEN do not agree with
  each other. The owner picked
  the datasets with the license CC BY 4.0.
- **R6 — the count of candidate B.** 500 for the background set (250 of
  handwriting and 250 doodles) and a null set of 500 with a different
  seed. No measurement gives these numbers.
- **R7 — the paid step.** The owner starts the encoding of the new
  sketches after the build prints the counts and the price (§5.4).
- **R8 — the gates.** The gates of §6 compare with the records of the
  rule of today.
- **R9 — spec CC1 O7.** When the owner adopts a candidate, ruling O7 of
  spec CC1 gets a dated note that names this spec.

---

## 12. Changes at build time

- **A day reads in full or not at all.** §3.1 counts each send with no
  row of the wired configuration. The build also counts its day, and
  the command reads no send of such a day. A part of a day gives a
  target column with a part of the sends of that target.
- **The names of the counts.** `meta.json` gives these counts in
  `not_read`:
  - `days_of_a_different_status`, as in spec IB1.
  - `days_of_a_different_preparation` and
    `instant_sends_of_a_different_preparation`, keyed by the first eight
    characters of the preparation. Spec IB1 named them
    `days_of_a_different_lineage` and
    `instant_sends_of_a_different_lineage`. A different scoring hash is
    no longer a different group, thus the new name tells what the
    group is.
  - `days_with_a_missing_row`, `daily_sends_with_no_row`, and
    `instant_sends_with_no_row`.
  - `daily_sends_with_a_quarantine_record` and
    `instant_sends_with_no_result`, as in spec IB1.

  `rows_read` gives the count of `pinned` and `adjacent` rows, and
  `candidate` tells if the run had the flag.
- **The target columns come from the scores.** The command calculates
  `beaten`, `tied`, and `D` at the target from the fused score of each
  send. With a row, the self-check makes these counts equal to the
  stored counts. A candidate run of a configuration with a row for each
  send thus gives the bytes of the table with the self-check. A test
  shows that equality on the frozen stores.
- **The hash of the artifact** (`job_hash`) gets the key `candidate`
  alone with the flag. Each artifact directory of spec IB1 keeps its
  key.
- **The frozen stores hold adjacent rows.** The day `2026-11-01` of each
  frozen store has adjacent rows of the channels config (spec S1 R8).
  With R1, a run with that config reads them, and the tests read twelve
  daily sends where spec IB1 read eight. No frozen file changes.
- **The selection of the dataset half.** The dataset half is each row of
  the background set with no key prefix `synthetic://`. The generator of
  source B writes that prefix. The constant `SYNTHETIC_KEY_PREFIX` of
  `pipeline/commonness.py` holds it. `ensure_commonness_tables` makes
  the second build. The function `build_commonness_tables` does not
  change (§4.1).
- **A required argument.** `ensure_commonness_tables` gets the argument
  `outline_background` with no default value, as `rule`. A caller that
  does not give it stops, thus a table of the full background set
  cannot go to the key of a dataset table.
- **A config check.** The value `"dataset"` with no synthetic half is a
  config error: the dataset half is then the full background set, and
  the field gives a new hash for the same tables.
- **The meta file of the tables** gives `outline_background` when it is
  `"dataset"`, and a read-back with a different value stops.

---

## 13. The records of candidate A, 2026-12-09

The configs are `configs/scoring/prod-wit-mixed-cc2a.json` and
`configs/scoring/prod-wit-photo-inst-sym-cc2a.json`. Each one is the
config of today with `"outline_background": "dataset"` and a different
tag. The mixed config has the scoring hash `8a2cf7cf` and the commonness
hash `18802579`. The outline tables read 500 submissions, and the
element tables 1,000. Each harness read the provider cache with no
provider key, and no harness sent a `POST`.

| Gate (§6) | Rule of today | Candidate A | Record |
|---|---|---|---|
| V1, first rank | 0.615 | 0.600 | `v1-prod-wit-photo-inst-sym-cc2a-b6635867` |
| V1, first ten | 0.915 | 0.910 | the same |
| V1, mean rank | 5.03 | 5.72 | the same |
| V2, KS statistic | 0.0250 | 0.0227 | `v2-prod-wit-mixed-cc2a-f15d66b5` |
| V3, monotone | yes | yes | `v3-prod-wit-mean-9f00fea0` |
| V4, full holdout objective | 0.9002 | 0.9003 | `v4-prod-wit-mean-1160d676` |
| V5, sketch alone | 0.1072 | 0.0267 | `v5-prod-wit-cc1-6728ef4f` |
| V5, sketch with words | 0.0839 | 0.0337 | the same |

The value of chance for V5 is 0.0129, and the line of CC1 ruling O2 is
0.10.

- **V5.** The two deviations go below the line of O2 for the first time.
  The deviation of the sketch alone goes from 0.1072 to 0.0267.
- **A limit of V5.** The null set of V5 is 500 FS-COCO sketches of the V2
  split. The outline tables of candidate A read the 500 FS-COCO sketches
  of the background split. The two sets are different sketches from one
  dataset, thus a part of the decrease comes from that agreement. V5
  does not show the bias of handwriting (§2).
- **V1.** Of 200 pairs, candidate A is below the record of today by
  three pairs at the first rank and by one pair in the first ten. Pair by
  pair, 32 targets have a lower position, 23 a higher position, and 145
  the same position. A sign test on the 55 changes gives p = 0.28. The
  gate of R8 is "not below", thus candidate A is a miss of gate 1 as
  ruled.
- **The tail of V5.** V5 counts the images above three times the equal
  share in the first ten of the background set itself. The count goes
  from 66 to 68, and the most appearances of one image from 77 to 107.
  The background set holds the 500 synthetic submissions, and their
  rectangle sketches no longer enter the outline tables. The tail thus
  measures sketches that a player does not make.
- **V2, V3, V4.** No change of note. V4 gives the full weights 0.45,
  0.45, and 0.10. The placement channel does not get the line of its
  ablation, as with the rule of today.
- **The image bias table** of the sends of the players (§3.2) waits for
  the build on the server and the tables of candidate A there.
