# Spec CC2 — the background set of the commonness tables

**Status:** draft of 2026-12-09. No ruling. This spec proposes a change
of ruling O7 of spec CC1 (the background set of today), and the rulings
of §11 are open.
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
3. It proposes, for a ruling, a background set with handwriting and
   loose strokes. This candidate needs paid encodings (§5).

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

## 5. Candidate B: handwriting and loose strokes (a proposal)

This candidate needs the rulings R4 to R7 of §11 before a build.

### 5.1 What changes

The background set gets a third source: synthetic sketches with no
words.

- **Handwriting.** Words of the pool vocabulary, written with a font
  with single strokes. The position, the height, the slant, and a small
  jitter of each point come from a seeded generator.
- **Loose strokes.** Lines, arcs, circles, and scribbles from a seeded
  generator.

A sketch with no words activates the outline channel alone. The element
tables and the placement tables thus do not change. The generator is a
pure function of its seed and its config, as the generator of source B
is (spec P4 R12).

### 5.2 Why

The sends of the players hold sketches of words and loose strokes. The
trial `c2bb18c4` is one. The correction removes the bias of such a
sketch only when the background set holds sketches of that type.

### 5.3 The cost

Each new sketch needs a vector of the sketch encoder, thus a paid
`POST` to the provider. Before it sends a vector, the build prints the
count of new vectors. It also prints the price of one vector, from the
records of the provider cache. The owner starts the paid step (spec CC1: the owner runs
each network command).

### 5.4 A null set of handwriting

Harness V5 cannot see this bias today (§2). The same generator, with a
different seed, gives a null set of handwriting and loose strokes that no
table reads. Harness V5 gets a third mode on that set. A smaller
deviation on the null set of FS-COCO alone does not show that the
candidate helps the sends of the players.

### 5.5 A limit

The synthetic handwriting is not the handwriting of the players. The
null set of §5.4 has the same limit. The image bias table of §3 is the
check on the sends of the players.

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
   For candidate B, the handwriting mode of V5 (§5.4) also has a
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
- **CC2.3** — candidate B, after the rulings R4 to R7. It holds the
  generator, the null set, the third mode of V5, the paid encoding step,
  and the records.

CC2.1 and CC2.2 use no network and have no cost.

---

## 11. Rulings needed

- **R1 — the rows of the wired configuration.** The image bias table
  reads the adjacent row of a send of an earlier configuration (§3.1).
  Proposed: yes.
- **R2 — a candidate configuration.** The flag `--candidate` (§3.2), or
  a rescore that writes the rows of the candidate to the store.
  Proposed: the flag. The store then holds rows of an adopted
  configuration alone.
- **R3 — candidate A.** The outline tables from the dataset half alone
  (§4). Proposed: build and measure it.
- **R4 — candidate B.** Build the generator of handwriting and loose
  strokes (§5). Proposed: yes, after the records of candidate A.
- **R5 — the font.** A font with single strokes and a free license (the
  Hershey fonts), as a data file of the repository, with the notice of
  its license. Proposed: yes.
- **R6 — the count of candidate B.** Proposed: 500 sketches, with 250
  of handwriting and 250 of loose strokes. The null set has 500 with a
  different seed. This number is a proposal, and no measurement gives
  it.
- **R7 — the paid step.** The owner starts the encoding of the new
  sketches after the build prints the count and the price (§5.3).
- **R8 — the gates.** The gates of §6 compare with the records of the
  rule of today. Proposed: yes.
- **R9 — spec CC1 O7.** When the owner adopts a candidate, ruling O7 of
  spec CC1 gets a dated note that names this spec.
