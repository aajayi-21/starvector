import { describe, expect, it } from "vitest";

import { chanceLine } from "../../src/ui/format";

describe("the chance line of one result (spec IM1 §5.5)", () => {
  it("reads a rare result as one trial in N, rounded down", () => {
    // The 71st place of 1393: 1393 / 71 is 19.6.
    expect(chanceLine(71, 1393)).toBe(
      "About 1 trial in 19 scores this high by chance.",
    );
    expect(chanceLine(1, 1393)).toBe(
      "About 1 trial in 1,393 scores this high by chance.",
    );
    expect(chanceLine(139, 1393)).toBe(
      "About 1 trial in 10 scores this high by chance.",
    );
  });

  it("reads a usual result in tenths", () => {
    // The 476th place of 1393 is a result of 65%.
    expect(chanceLine(476, 1393)).toBe(
      "About 3 trials in 10 score this high by chance.",
    );
    expect(chanceLine(697, 1393)).toBe(
      "About 5 trials in 10 score this high by chance.",
    );
    expect(chanceLine(1115, 1393)).toBe(
      "About 8 trials in 10 score this high by chance.",
    );
    expect(chanceLine(150, 1393)).toBe(
      "About 1 trial in 10 scores this high by chance.",
    );
  });

  it("says that nearly every trial gets to the last places", () => {
    expect(chanceLine(1393, 1393)).toBe(
      "Nearly every trial scores this high by chance.",
    );
    expect(chanceLine(1330, 1393)).toBe(
      "Nearly every trial scores this high by chance.",
    );
  });

  it("never reads a result as rarer when the place gets worse", () => {
    let last = Number.POSITIVE_INFINITY;
    for (let rank = 1; rank <= 1393; rank += 1) {
      const text = chanceLine(rank, 1393);
      const oneIn = /1 trial in ([\d,]+)/.exec(text);
      const tenths = /About (\d+) trials in 10/.exec(text);
      const rarity = oneIn
        ? Number((oneIn[1] as string).replace(",", ""))
        : tenths
          ? 10 / Number(tenths[1])
          : 1;
      expect(rarity).toBeLessThanOrEqual(last);
      last = rarity;
    }
  });

  it("has no hit mark and no cutoff word (rule I2)", () => {
    for (const rank of [1, 71, 476, 1393]) {
      expect(chanceLine(rank, 1393)).not.toMatch(/\bhit\b|success|correct/i);
    }
  });

  it("keeps a place that is out of range in the range", () => {
    expect(chanceLine(0, 100)).toBe(chanceLine(1, 100));
    expect(chanceLine(500, 100)).toBe(chanceLine(100, 100));
  });
});
