import { describe, expect, it } from "vitest";

import type { HistoryDayRow, InstantHistoryRow } from "../../src/api/types";
import {
  calendarOf,
  isFiltered,
  isSettled,
  latest,
  NO_FILTER,
  passes,
  passesDate,
  type ResultCalendar,
  resultsOf,
  type SkyResult,
} from "../../src/sky/results";
import { makeDayNames } from "../../src/ui/day-names";

/** A calendar in UTC: a day closes at the end of its date. */
const UTC: ResultCalendar = {
  dayWhen: (label) => Date.parse(`${label}T00:00:00Z`) + 86_400_000,
  dayDate: (label) => label,
  momentDate: (ms) => new Date(ms).toISOString().slice(0, 10),
};

function day(label: string, p: number): HistoryDayRow {
  return {
    day: label,
    trial_code: "DAY000",
    p,
    target_rank: 3,
    decoy_count: 9,
  };
}

function trial(
  id: string,
  receivedAt: string,
  p: number | null,
): InstantHistoryRow {
  return {
    date: receivedAt.slice(0, 10),
    trial_id: id,
    trial_code: "TRL000",
    received_at: receivedAt,
    status: p === null ? "pending" : "settled",
    p,
    trial:
      p === null
        ? null
        : { p, decoy_count: 9, beaten: 5, tied: 0, target_rank: 4 },
    strokes: [],
  };
}

const keys = (results: ReadonlyArray<SkyResult>): string[] =>
  results.map((result) => result.key);

describe("the results of the two modes", () => {
  it("puts days and settled trials in one sequence, the newest first", () => {
    const results = resultsOf(
      [day("2026-12-02", 0.4), day("2026-12-01", 0.9)],
      [
        trial("b", "2026-12-02T23:00:00+00:00", 0.7),
        trial("a", "2026-12-01T10:00:00+00:00", 0.2),
        trial("c", "2026-12-03T00:05:00+00:00", 0.6),
      ],
      UTC,
    );
    // A day stands at its close, and a trial at its receive time.
    expect(keys(results)).toEqual([
      "instant:c",
      "day:2026-12-02",
      "instant:b",
      "day:2026-12-01",
      "instant:a",
    ]);
    expect(results.map((result) => result.date)).toEqual([
      "2026-12-03",
      "2026-12-02",
      "2026-12-02",
      "2026-12-01",
      "2026-12-01",
    ]);
    expect(results[0]).toMatchObject({ kind: "instant", p: 0.6 });
    expect(results[1]).toMatchObject({ kind: "day", p: 0.4 });
  });

  it("holds no trial that waits for its photo", () => {
    const waiting = trial("w", "2026-12-03T10:00:00+00:00", null);
    expect(isSettled(waiting)).toBe(false);
    expect(
      keys(
        resultsOf(
          [],
          [waiting, trial("s", "2026-12-02T10:00:00+00:00", 0.5)],
          UTC,
        ),
      ),
    ).toEqual(["instant:s"]);
    // A row with a score and no trial numbers is not a result.
    const torn = {
      ...trial("t", "2026-12-02T10:00:00+00:00", 0.5),
      trial: null,
    };
    expect(isSettled(torn)).toBe(false);
  });

  it("changes no result: the row and the score come out as they went in", () => {
    const row = day("2026-12-01", 0.25);
    const [result] = resultsOf([row], [], UTC);
    expect(result?.row).toBe(row);
    expect(result?.p).toBe(0.25);
  });
});

describe("the calendar of a reader", () => {
  it("puts a day at its close and names its date as its name does", () => {
    // The day labeled Dec 2 with a rollover at 22:00 UTC runs from
    // Dec 1 22:00 to Dec 2 22:00.
    const names = makeDayNames("22:00", { timeZone: "UTC" });
    const calendar = calendarOf(names, "22:00");
    expect(calendar.dayWhen("2026-12-02")).toBe(
      Date.parse("2026-12-02T22:00:00Z"),
    );
    expect(calendar.dayDate("2026-12-02")).toBe("2026-12-01");
  });

  it("closes a day at the end of its UTC date with no rollover hour", () => {
    const calendar = calendarOf(makeDayNames(null), null);
    expect(calendar.dayWhen("2026-12-02")).toBe(
      Date.parse("2026-12-03T00:00:00Z"),
    );
    expect(calendar.dayDate("2026-12-02")).toBe("2026-12-02");
    expect(calendar.momentDate(Date.parse("2026-12-02T12:00:00Z"))).toMatch(
      /^2026-12-0[123]$/,
    );
  });
});

describe("the filter", () => {
  const results = resultsOf(
    [day("2026-12-02", 0.4), day("2026-11-20", 0.9)],
    [
      trial("a", "2026-12-02T10:00:00+00:00", 0.2),
      trial("b", "2026-11-25T10:00:00+00:00", 0.6),
    ],
    UTC,
  );
  const shown = (filter: Parameters<typeof passes>[1]): string[] =>
    keys(results.filter((result) => passes(result, filter)));

  it("shows each result with no value", () => {
    expect(isFiltered(NO_FILTER)).toBe(false);
    expect(shown(NO_FILTER)).toHaveLength(4);
  });

  it("shows one mode", () => {
    expect(shown({ ...NO_FILTER, kind: "daily" })).toEqual([
      "day:2026-12-02",
      "day:2026-11-20",
    ]);
    expect(shown({ ...NO_FILTER, kind: "instant" })).toEqual([
      "instant:a",
      "instant:b",
    ]);
    expect(isFiltered({ ...NO_FILTER, kind: "instant" })).toBe(true);
  });

  it("shows a range of dates, with its two ends in it", () => {
    expect(shown({ ...NO_FILTER, from: "2026-11-25" })).toEqual([
      "day:2026-12-02",
      "instant:a",
      "instant:b",
    ]);
    expect(shown({ ...NO_FILTER, to: "2026-11-25" })).toEqual([
      "instant:b",
      "day:2026-11-20",
    ]);
    expect(
      shown({ kind: "instant", from: "2026-11-21", to: "2026-12-01" }),
    ).toEqual(["instant:b"]);
    expect(isFiltered({ ...NO_FILTER, to: "2026-11-25" })).toBe(true);
    expect(
      passesDate("day", "2026-11-25", { ...NO_FILTER, kind: "instant" }),
    ).toBe(false);
  });
});

describe("the latest results of the sky", () => {
  /** `count` days and `many` trials on each of the last dates. */
  function world(count: number, many: number, dates: number): SkyResult[] {
    const days = Array.from({ length: count }, (_, index) =>
      day(
        new Date(Date.UTC(2026, 10, 30 - index)).toISOString().slice(0, 10),
        0.5,
      ),
    );
    const trials: InstantHistoryRow[] = [];
    for (let date = 0; date < dates; date += 1) {
      for (let index = 0; index < many; index += 1) {
        const at = new Date(Date.UTC(2026, 10, 30 - date, 12, index));
        trials.push(trial(`t${date}-${index}`, at.toISOString(), 0.5));
      }
    }
    return resultsOf(days, trials, UTC);
  }
  const count = (results: ReadonlyArray<SkyResult>, kind: string): number =>
    results.filter((result) => result.kind === kind).length;

  it("keeps each result under the cap", () => {
    const results = world(10, 2, 5);
    expect(latest(results, 60)).toEqual(results);
  });

  it("gives each mode half of the places when it has that many", () => {
    // 40 days, and 20 trials on each of 5 dates: the trials alone are
    // newer than most days, and they do not take each place.
    const kept = latest(world(40, 20, 5), 60);
    expect(kept).toHaveLength(60);
    expect(count(kept, "day")).toBe(30);
    expect(count(kept, "instant")).toBe(30);
    // The newest of each mode, the newest first.
    expect(kept[0]?.when).toBeGreaterThanOrEqual(kept[59]?.when as number);
    expect(keys(kept)).toContain("day:2026-11-30");
    expect(keys(kept)).toContain("instant:t0-19");
    expect(keys(kept)).not.toContain("day:2026-10-22");
  });

  it("gives the places that one mode does not fill to the other", () => {
    const kept = latest(world(8, 20, 5), 60);
    expect(count(kept, "day")).toBe(8);
    expect(count(kept, "instant")).toBe(52);
    const few = latest(world(70, 1, 4), 60);
    expect(count(few, "instant")).toBe(4);
    expect(count(few, "day")).toBe(56);
  });

  it("gives one mode each place when the filter shows that mode", () => {
    const days = world(70, 0, 0);
    const kept = latest(days, 60);
    expect(kept).toHaveLength(60);
    expect(keys(kept)[0]).toBe("day:2026-11-30");
  });
});
