# Spec CC1 — the commonness correction: the mean and the spread of each image

**Status:** draft of 2026-12-06. Not ruled (§11). Nothing is built. On
2026-12-06 the owner ruled to measure first: this spec waits for the
first table of spec IB1 from the production sends.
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

The reader of this spec is an AI agent that implements it. Do not
implement an open ruling of §11 without agreement.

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

## 11. Open rulings

- **O1 — the adoption.** Does the project change the Layer 5 formula?
  The owner ruled on 2026-12-06 to read the table of spec IB1 first.
- **O2 — the line of V5.** The architecture gives no line (spec P4 D9).
  The statistic can be the deviation of the mean rank of §3, or the
  count of images above 3.0 times the equal share. The measured values:
  0.129 and 0.125 today, 0.076 and 0.060 with §4, and 0.013 for chance.
  This spec proposes no value for the line. The owner sets it.
- **O3 — the `Normalize` contract.** Alternative (a): the commonness of one
  channel is one frozen record with two arrays, and the signature keeps
  two arguments. Alternative (b): the signature gets a third argument. This
  spec recommends (a).
- **O4 — the name of `s_c(x)`.** The glossary has no term for the
  spread of an image across the background set. The term needs the
  agreement of the owner, and possibly an entry in the Vale vocabulary.
- **O5 — the fusion weights.** Alternative (a): the frozen weights stay.
  Alternative (b): a new fit with the procedure of spec F1, on the fit data
  of that spec and on no trial of a player. This spec recommends (b),
  because the inputs of the fusion change.
- **O6 — the boards and the skill number.** Alternative (a): the records of
  the players start again with the new configuration. Alternative (b): each
  stored send gets an adjacent row, and the boards read the new rows.
  Alternative (c): the boards read the rows of two configurations. This spec
  does not recommend (c): one skill number then comes from two scoring
  methods.
- **O7 — the background set.** Alternative (a): the background set of today.
  Alternative (b): wait for the sends of the players (architecture §13.2).
  The table of spec IB1 gives the count of sends and the image bias on
  them.
- **O8 — what a result page tells.** Does the public trial page name
  the scoring configuration of a trial when two configurations have
  rows?
