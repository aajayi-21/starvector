/**
 * The calendar of a row of days: a month of days in a dialog, and the
 * rule that closes it. The leaderboard has the row (screens/
 * leaderboard.tsx).
 *
 * The Play screen had a row of days here until 2026-12-08. An earlier
 * day cannot be played (spec IM1 §15), and the row opened the results
 * of that day, so the owner ruled that the row goes (spec IM1 §24).
 *
 * An earlier day reads as the local date on which it started
 * (ui/day-names.ts), and the calendar puts it on that date.
 */

import { CaretLeft, CaretRight } from "@phosphor-icons/react";
import { useEffect, useState } from "react";

import type { CalendarDate } from "./day-names";
import {
  compareMonths,
  dateKey,
  type Month,
  monthCells,
  monthOf,
  shiftMonth,
} from "./month-grid";

const WEEKDAYS = ["S", "M", "T", "W", "T", "F", "S"] as const;
const MONTH_NAME = new Intl.DateTimeFormat(undefined, {
  month: "long",
  year: "numeric",
  timeZone: "UTC",
});

/** What a cell of the calendar holds: an earlier day, or the day in play. */
export interface CalendarDay {
  /** The label of an earlier day, or null for the day in play. */
  day: string | null;
  date: CalendarDate;
  name: string;
}

/**
 * A month of days in a dialog. The leaderboard has one too, for its
 * row of revealed days (screens/leaderboard.tsx).
 */
export function Calendar(props: {
  days: ReadonlyMap<string, CalendarDay>;
  /** The key of the day on the screen now. */
  shown: string | null;
  start: Month;
  /** The line under the month. */
  note: string;
  onPick: (day: string | null) => void;
  /** Absent: no "Surprise me". */
  onSurprise?: () => void;
}): React.JSX.Element {
  const [month, setMonth] = useState(props.start);
  const all = [...props.days.values()].map((each) => monthOf(each.date));
  const first = all.reduce(
    (least, each) => (compareMonths(each, least) < 0 ? each : least),
    month,
  );
  const last = all.reduce(
    (most, each) => (compareMonths(each, most) > 0 ? each : most),
    month,
  );
  return (
    <div className="day-calendar" role="dialog" aria-label="Pick a day">
      <div className="day-calendar-head">
        <button
          type="button"
          className="btn btn-icon"
          aria-label="The month before"
          disabled={compareMonths(month, first) <= 0}
          onClick={() => setMonth((old) => shiftMonth(old, -1))}
        >
          <CaretLeft size={18} aria-hidden="true" />
        </button>
        <strong aria-live="polite">
          {MONTH_NAME.format(new Date(Date.UTC(month.year, month.month, 1)))}
        </strong>
        <button
          type="button"
          className="btn btn-icon"
          aria-label="The month after"
          disabled={compareMonths(month, last) >= 0}
          onClick={() => setMonth((old) => shiftMonth(old, 1))}
        >
          <CaretRight size={18} aria-hidden="true" />
        </button>
      </div>
      <div className="day-calendar-grid">
        {WEEKDAYS.map((letter, index) => (
          // biome-ignore lint/suspicious/noArrayIndexKey: the weekdays never reorder.
          <span key={index} className="day-calendar-weekday" aria-hidden="true">
            {letter}
          </span>
        ))}
        {monthCells(month).map((date, index) => {
          if (date === null) {
            // biome-ignore lint/suspicious/noArrayIndexKey: the empty cells before the first date never reorder.
            return <span key={`lead-${index}`} />;
          }
          const key = dateKey(date);
          const held = props.days.get(key);
          if (held === undefined) {
            return (
              <span key={key} className="day-calendar-day is-off">
                {date.date}
              </span>
            );
          }
          return (
            <button
              key={key}
              type="button"
              className={
                held.day === null
                  ? "day-calendar-day is-today"
                  : "day-calendar-day"
              }
              aria-label={held.name}
              aria-pressed={key === props.shown}
              onClick={() => props.onPick(held.day)}
            >
              {date.date}
            </button>
          );
        })}
      </div>
      <div className="day-calendar-foot">
        <span className="subtle tiny">{props.note}</span>
        {props.onSurprise === undefined ? null : (
          <button
            type="button"
            className="btn btn-ghost"
            onClick={props.onSurprise}
          >
            Surprise me
          </button>
        )}
      </div>
    </div>
  );
}

/**
 * A press outside the frame of a row of days, or Escape, closes its
 * calendar. Escape gives the focus back to the date that opened it.
 */
export function useCalendarClose(
  open: boolean,
  setOpen: (open: boolean) => void,
  frame: React.RefObject<HTMLElement | null>,
  opener: React.RefObject<HTMLElement | null>,
): void {
  useEffect(() => {
    if (!open) {
      return;
    }
    const onPress = (event: PointerEvent): void => {
      if (
        frame.current !== null &&
        event.target instanceof Node &&
        !frame.current.contains(event.target)
      ) {
        setOpen(false);
      }
    };
    const onKey = (event: KeyboardEvent): void => {
      if (event.key === "Escape") {
        setOpen(false);
        opener.current?.focus();
      }
    };
    document.addEventListener("pointerdown", onPress);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("pointerdown", onPress);
      document.removeEventListener("keydown", onKey);
    };
  }, [open, setOpen, frame, opener]);
}
