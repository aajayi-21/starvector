# Spec IA1 — the instant audit: the settled instant trials against chance

**Status:** ruled 2026-12-06 (§10, alternative 2a of the owner), built on branch
`feat/image-bias`. §11 holds the open rulings, and §13 records the changes
made at build time.
**Phase:** after the production cutover. Instant trials are in play (spec
IM1).
**Architecture sections:** §16 (Layer 8), §17 (Layer 9), §23 (V2).
**Working agreement:** `CLAUDE.md` §2 (I1, I2, I6, I7), §5, §9, §10.
**Input:**

- the question of the owner of 2026-12-05 and 2026-12-06: do sketches of
  one type always get a high trial score
- spec IM1 §5 and §9, the pick of an instant trial and the record of an
  owner
- spec IB1, the image bias, and its wiring with no network
- spec R1 §7, what the public database does not hold
- spec SC1, stored files do not change
- spec OC1 §3.4, the commands that go to a module command

This spec adds one command that reads the trial store and prints text. It
writes no file. It touches no layer of the scoring path, no stored record,
no pool artifact, and no public file.

---

## 1. Purpose

A person sees four results of sketches of one subject, and each result is
high. Two causes are possible, and the four results do not tell which one
is correct.

1. **Selection.** A player makes many trials and shows the high ones. The
   results that a person sees are then not a sample of the trials.
2. **A defect.** The pick of the target has a connection with the score.

With no defect, the trial score of one finished sketch has an equal chance
of each position, because the pick reads a public random number that comes
after the send (spec IM1 §5). The subject of a sketch thus cannot move its
mean trial score from 0.5. The stored trials can show a defect, and a
person who sees some results cannot.

This command reads each settled instant trial and answers three questions:

- Do the trial scores of all the trials agree with chance?
- What are the trials of one owner, with not one of them removed?
- What are the trial scores of the sketches nearest to one named sketch?

The command gives numbers. It makes no test with a verdict, and it puts no
mark on a trial, a sketch, or an owner.

## 2. What the command reads

- **The chain.** The command builds the book of the instant trials with
  `build_book` (`service/instant_book.py`). A chain with a removed or a
  changed send stops the command (spec IM1 §11).
- **Settled trials.** A trial with a stored send and a stored result. The
  trial score, the three counts, and the target are those of the result
  record. The command does not score a send again.
- **Not read.** A start with no send, and a send with no result. The
  command counts them and prints the two counts.
- **The owner.** The owner of the start record, with the rule of spec IM1
  §7.4: the trials of a guest that an account claimed are trials of that
  account. The printed owner is the type, a colon, and the store key
  (`account:<name>` or `guest:<identifier>`).
- **The guest identifier** is `guest-` and 16 random hex characters. It
  comes from no datum of the visitor, and the public database holds it
  (spec IM1 §7.1, §13). The command does not read the guest record, thus
  it cannot print the digest of a cookie secret.
- **The send.** The count of strokes, the count of points, and the count
  of impressions of the stored wire record. The command prints no text of
  a send.
- **Each lineage.** The summary reads the trials of each scoring
  configuration, because a trial score has the same chance of each
  value with each one. The command prints the count of trials for each lineage.

## 3. The summary

The command always prints the summary. `n` is the count of settled trials
and `p` is the trial score of one trial.

### 3.1 The mean

```
mean     = Σ p / n
se       = √(1 / (12 × n))
distance = (mean − 0.5) / se
```

With no information, one trial score has the mean 0.5 and the variance
1/12 (architecture §16). `distance` is the number of standard errors
between the mean and chance. It is a description, and the command gives no
verdict from it.

### 3.2 The bins

The count of trials in each of ten equal intervals of the trial score. The
interval `k` holds the scores from `k / 10` to below `(k + 1) / 10`, and
the last one also holds 1.0. With no information each interval gets `n /
10` trials. The command prints the ten counts and that equal share.

The ten intervals are in the position of a count of results above one
score, which is a cutoff score (`CLAUDE.md` §10).

### 3.3 The Kolmogorov–Smirnov statistic

The statistic `D` against an equal chance of each value from 0 to 1, and
its asymptotic significance value: the formulas of harness V2 (`validation/v2.py`). §13
tells why the command has its own copy of the two functions.

### 3.4 The sketch and the score

For the trials with one or more strokes: the rank correlation between the
count of strokes and the trial score, and between the count of points and
the trial score. The rank correlation has mean ranks on equal values, as in
`validation/v5.py`. A constant sequence has no rank correlation, and the
command then prints `none`.

This is the answer to the idea that a dense sketch gets a higher
score. With no defect, the two values are near zero.

### 3.5 The targets

The count of different targets, and the largest count of trials with one
target. The command prints the two counts and no image identifier.

### 3.6 The owners

For each owner with `--min-trials` or more settled trials: the count, the
mean, and the distance of §3.1. The rows are sorted by the count, largest
first, then by the owner. The table has no mark for an owner.

## 4. The trials of one owner

`--owner <name>` adds one section. `<name>` is the store key of the owner,
with or with no type before it.

- One row for each settled trial of that owner, in the sequence of the
  chain of the sends (spec IM1 §11): the time of the send, the trial code, the trial score, the count
  of strokes, and the count of impressions.
- Then the count, the mean, and the distance of §3.1.
- Then the count of sends of that owner that have no result.

The section holds each settled trial of the owner. A person who has some
results of an owner can thus compare them with all of them.

An owner with no settled trial stops the command.

## 5. The sketches nearest to one sketch

`--like <trial>` adds one section. `<trial>` is a trial code or a trial
identifier. A trial code that two settled trials have stops the command,
and the message gives the two trial identifiers.

### 5.1 The vector of a sketch

The command validates the stored wire record (Layer 0), assembles its atoms
(Layer 1), and encodes the `WHOLE-DRAWING` atom with the sketch encoder of
the scoring path (`encode_submission`, `pipeline/score.py`). The vector is
the one that the outline channel reads. The command gives the encoder no
`DESCRIPTION` atom, thus the text encoder gets nothing.

A send with no `WHOLE-DRAWING` atom has no vector and is not a candidate.

### 5.2 The candidates

The settled trials with a `WHOLE-DRAWING` atom, the preparation of the
wired scoring config, and the scoring hash of the wired scoring config. A
trial of a different lineage is counted and not read. The wired config is
the config of the server configuration, or the config that `--config`
names. A named trial of a different lineage stops the command.

### 5.3 The rows

The similarity of two sketches is the cosine of the angle between their
two unit vectors. The command sorts the candidates by their similarity to the named
sketch, largest first, and prints the first `--nearest` of them: the
similarity, the trial code, the owner, the date, and the trial score.

The similarity gives the sequence alone. No similarity value is a limit:
`--nearest` is a count of rows.

Then the command prints the count, the mean, and the distance of §3.1 for
those rows.

**The named trial is not in that mean.** A person names a trial because
its result was high. A mean with that trial in it has the selection that
this command is there to remove. The command prints the named trial on a
line of its own.

### 5.4 No network

The section uses the wiring of spec IB1 §5 with no change:
`cache_only_providers` of `service/image_bias.py` and the transport of
`providers/cache_only.py`. The vector of the sketch of a settled trial is
in the provider cache, because the server gave that sketch a score.

A vector that is not in the cache raises `ProviderCacheMiss`. The command
records the trial and goes to the subsequent trial. After the last trial,
if one or more trials had a miss, the command prints each such trial on the
error stream, prints no line of the audit, and stops with the status 1. It
has no flag that skips a trial. Open ruling O9 of spec IB1 is the remedy,
and this spec builds none.

The command removes `OPENROUTER_API_KEY` and `VOYAGE_API_KEY` from its own
environment before it does a different thing. A run with no `--like` wires
no provider and reads no pool artifact.

## 6. Fences

- **Analysis data.** No scoring, fit, pool, or commonness code reads the
  two new modules. A test scans the modules for an import of them.
- **I1 and I7.** The command reads the target of a trial from the result
  record of a settled trial, in the shell, and it counts targets alone. A
  send with no result is not read. No path of the server reads this
  command.
- **I2.** The command reads stored trial scores. It makes no number from a
  raw score, and it has no cutoff score. The similarity of §5 sorts the
  rows and limits nothing.
- **I6.** No number of this command is an input of a fit. The fit side
  cannot import `service/` (`tests/unit/test_fit_isolation.py`), and the
  two modules import no fit-side module (§13).
- **Spec R1 §7.** The command prints no image identifier of the pool.
- **Spec SC1.** The command writes no file. A test on each frozen store
  proves that no stored file changes.
- **Not for publication.** The printed text holds the store key of each
  owner in it, as the operator console does. It is for the operator.
- **No mark.** The command prints no verdict, no flag, and no sorted
  sequence of owners or sketches by a score.

## 7. The command

```
uv run python -m service.instant_audit --service-config <path>
    [--owner <name>] [--like <trial>] [--nearest <count>]
    [--min-trials <count>] [--bins <count>] [--config <scoring config>]
```

`sv analysis instant-audit` gives its arguments to this module, as the
commands of spec OC1 §3.4 do. On the production host:

```
sudo nice sv analysis instant-audit --owner <name>
sudo nice sv analysis instant-audit --like <trial code>
```

A refusal goes to the error stream, and the status is then 1. The command
then prints no line of the audit. A store with no settled instant trial is
not a refusal: the summary prints the count 0.

## 8. Testing

The statistic (`tests/unit/test_instant_audit_stat.py`):

- The ten counts sum to the count of trials, and the score 1.0 is in the
  last interval.
- The Kolmogorov–Smirnov functions agree with those of `validation/v2.py`,
  and scores at equal steps give a small statistic.
- The rank correlation agrees with that of `validation/v5.py`, and a
  planted increasing relation gives 1.
- The owner table has the correct counts, means, and distances, and it
  drops an owner below the floor.
- The sequence of the nearest vectors is correct, and the named
  vector is not in it.

The command (`tests/service/test_instant_audit.py`):

- On each frozen store, no stored file changes and no new file is there.
- A send with no result and a start with no send are counted and not read.
- The printed text holds no image identifier and no digest of a guest
  record.
- `--owner` gives each settled trial of the owner, a claimed guest also.
- `--like` sorts by the similarity, does not read a send with no sketch,
  and does not put the named trial in the mean.
- A miss gives the status 1 and no line of the audit.
- A run with no `--like` wires no provider.

The fence (`tests/unit/test_instant_audit_isolation.py`):

- No module of `core/`, `pipeline/`, `pool/`, `providers/`, `validation/`,
  or `tools/` imports the two new modules.
- In `service/`, the operator command alone imports the shell.
- The two modules import no module of the fit side.
- The fence of spec IB1 permits the shell to import
  `service/image_bias.py` (O4).

## 9. Build items

1. **IA1.1.** This spec.
2. **IA1.2.** `service/instant_audit_stat.py` with its unit tests.
3. **IA1.3.** `service/instant_audit.py` with the tests of the command and
   the fence.
4. **IA1.4.** The `sv analysis instant-audit` command and the sentence in
   spec OC1 §3.4.

## 10. Decisions

The owner ruled alternative 2a on 2026-12-06: a read-only audit command in
`sv analysis`, with the trials nearest to one sketch.

- **D1 — the trials.** Settled instant trials alone, from the stored
  result records. Daily trials are not in this command: the day number of
  spec AG1 §5 is their test.
- **D2 — no file.** The command prints text and writes nothing.
- **D3 — bins, no cutoff score.** Ten equal intervals of the trial score.
- **D4 — the owner of a claimed guest** is the account (spec IM1 §7.4).
- **D5 — the named trial** is not in the mean of §5.3.
- **D6 — a miss stops the section,** as in spec IB1 §5.
- **D7 — the operator command.** `sv analysis instant-audit`, with one
  sentence in spec OC1 §3.4. It writes no journal record, as each module
  command.

## 11. Open rulings

Three values are build values. The owner did not rule them, and each one is
an argument of the command.

- **O1 — `--nearest`.** The default is 20 rows.
- **O2 — `--min-trials`.** The default is 5 trials, the value of the first
  script.
- **O3 — `--bins`.** The default is 10 intervals.

One more ruling is open.

- **O4 — the wiring module.** The shell imports `cache_only_providers` from
  `service/image_bias.py`, thus the fence test of spec IB1 permits one more
  module to import that module. The audit does not read the image bias
  table. A wiring module of its own is the alternative.

## 12. Not in this spec

- **A test with a verdict.** The command describes. A test of a
  hypothesis needs a spec that fixes the test before the data is read
  (I6).
- **Daily trials.** D1.
- **A group of sketches by subject.** The command sorts by similarity to
  one sketch. It makes no clusters and gives no name to a subject.
- **A remedy for a miss.** Open ruling O9 of spec IB1.

## 13. Changes at build time

- **The Kolmogorov–Smirnov functions and the rank correlation** have a copy
  in `service/instant_audit_stat.py`. The functions of `validation/v2.py`
  and `validation/v5.py` are in modules of the fit side
  (`tests/unit/test_fit_isolation.py`). A module that reads the trials of
  the players does not import the fit side (I6). The unit tests hold each
  copy equal to its source.
- **The half of the sketches with the most strokes,** a line of the first
  script, is not in the command. The rank correlation of §3.4 gives the
  same answer with no split.
- **A refusal prints no line of the audit.** The command makes each line
  before it prints the first one. The draft printed the summary and then
  stopped in the `--like` section.
- **The fence** is a test file of its own,
  `tests/unit/test_instant_audit_isolation.py`. It also holds that the two
  modules import no module of the fit side.
