/**
 * The results of the Your results screen, of the two modes (spec IM1
 * §24, ruling of 2026-12-07): each revealed day of the daily challenge
 * and each settled instant trial is one result, and the sky, the chart
 * under it, and the list read the same sequence.
 *
 * Pure functions over the two answers of the server. They order and
 * filter results; they grade nothing and make no number of the two
 * modes together (spec IM1 §4 and §9: no statistic mixes them). A trial
 * that waits for its photo has no result, so it is no result here (I7).
 */

import type {
  HistoryDayRow,
  InstantHistoryRow,
  TrialValue,
} from "../api/types";
import { dayClose, labelMidnight } from "../ui/day-calendar";
import type { DayNames } from "../ui/day-names";

/** An instant trial with its result. */
export type SettledTrialRow = InstantHistoryRow & {
  p: number;
  received_at: string;
  trial: TrialValue;
};

interface ResultBase {
  /** One key for the result, of the two modes: a React key. */
  key: string;
  /** Where the result stands in time, in milliseconds. */
  when: number;
  /** The calendar date of the result for the reader, "YYYY-MM-DD". */
  date: string;
  /** The trial score, from 0 to 1. */
  p: number;
}

export interface DayResult extends ResultBase {
  kind: "day";
  row: HistoryDayRow;
}

export interface InstantResult extends ResultBase {
  kind: "instant";
  row: SettledTrialRow;
}

export type SkyResult = DayResult | InstantResult;

/** Which mode the filter shows. */
export type KindFilter = "both" | "daily" | "instant";

export interface ResultFilter {
  kind: KindFilter;
  /** The first date shown, "YYYY-MM-DD", or null for no bound. */
  from: string | null;
  /** The last date shown, "YYYY-MM-DD", or null for no bound. */
  to: string | null;
}

export const NO_FILTER: ResultFilter = { kind: "both", from: null, to: null };

/** Where a day and an instant stand in time, for the reader. */
export interface ResultCalendar {
  /** The instant at which a day stands: its close. */
  dayWhen(label: string): number;
  /** The date that the name of a day says, "YYYY-MM-DD". */
  dayDate(label: string): string;
  /** The date of an instant in the reader's zone, "YYYY-MM-DD". */
  momentDate(ms: number): string;
}

const DAY_MS = 86_400_000;

function isoDate(year: number, month: number, date: number): string {
  return `${String(year).padStart(4, "0")}-${String(month + 1).padStart(2, "0")}-${String(date).padStart(2, "0")}`;
}

/**
 * The calendar of this reader. A day stands at its close, and its date
 * is the one that its name says (ui/day-names.ts). With no rollover
 * hour a day closes at the end of its UTC date.
 */
export function calendarOf(
  names: DayNames,
  closesAtUtc: string | null,
): ResultCalendar {
  return {
    dayWhen(label) {
      const close = dayClose(label, closesAtUtc);
      if (close !== null) {
        return close.getTime();
      }
      const midnight = labelMidnight(label);
      return midnight === null ? 0 : midnight + DAY_MS;
    },
    dayDate(label) {
      const date = names.calendarDate(label);
      return date === null ? label : isoDate(date.year, date.month, date.date);
    },
    momentDate(ms) {
      const local = new Date(ms);
      return isoDate(local.getFullYear(), local.getMonth(), local.getDate());
    },
  };
}

/** True for a trial with a result: the others wait for their photo. */
export function isSettled(row: InstantHistoryRow): row is SettledTrialRow {
  return row.p !== null && row.trial !== null && row.received_at !== null;
}

/** The newest result first; at one instant, by the key. */
function newestFirst(a: ResultBase, b: ResultBase): number {
  if (a.when !== b.when) {
    return b.when - a.when;
  }
  return a.key < b.key ? -1 : a.key > b.key ? 1 : 0;
}

/**
 * The results of the two modes as one sequence, the newest first. A day
 * stands at its close and a trial at its receive time. A trial with no
 * result is not in it.
 */
export function resultsOf(
  days: ReadonlyArray<HistoryDayRow>,
  trials: ReadonlyArray<InstantHistoryRow>,
  calendar: ResultCalendar,
): SkyResult[] {
  const found: SkyResult[] = days.map((row) => ({
    kind: "day",
    key: `day:${row.day}`,
    when: calendar.dayWhen(row.day),
    date: calendar.dayDate(row.day),
    p: row.p,
    row,
  }));
  for (const row of trials) {
    if (!isSettled(row)) {
      continue;
    }
    const when = Date.parse(row.received_at);
    found.push({
      kind: "instant",
      key: `instant:${row.trial_id}`,
      when: Number.isNaN(when) ? 0 : when,
      date: calendar.momentDate(Number.isNaN(when) ? 0 : when),
      p: row.p,
      row,
    });
  }
  return found.sort(newestFirst);
}

/** True when the filter shows a result of this mode on this date. */
export function passesDate(
  kind: "day" | "instant",
  date: string,
  filter: ResultFilter,
): boolean {
  if (
    filter.kind !== "both" &&
    (filter.kind === "daily") !== (kind === "day")
  ) {
    return false;
  }
  return (
    (filter.from === null || date >= filter.from) &&
    (filter.to === null || date <= filter.to)
  );
}

/** True when the filter shows this result. */
export function passes(result: SkyResult, filter: ResultFilter): boolean {
  return passesDate(result.kind, result.date, filter);
}

/** True when the filter holds a mode or a date. */
export function isFiltered(filter: ResultFilter): boolean {
  return filter.kind !== "both" || filter.from !== null || filter.to !== null;
}

/**
 * The latest `cap` results, the newest first. With the two modes in the
 * sequence, each mode keeps half of the places when it has that many:
 * twenty instant trials on one date do not push each day out of the
 * sky. The places that a mode does not fill go to the newest of the
 * other results.
 */
export function latest(
  results: ReadonlyArray<SkyResult>,
  cap: number,
): SkyResult[] {
  const ordered = [...results].sort(newestFirst);
  if (ordered.length <= cap) {
    return ordered;
  }
  const half = Math.floor(cap / 2);
  const kept = new Set<SkyResult>();
  for (const kind of ["day", "instant"] as const) {
    const ofKind = ordered.filter((each) => each.kind === kind);
    for (const result of ofKind.slice(0, half)) {
      kept.add(result);
    }
  }
  for (const result of ordered) {
    if (kept.size >= cap) {
      break;
    }
    kept.add(result);
  }
  return ordered.filter((result) => kept.has(result));
}
