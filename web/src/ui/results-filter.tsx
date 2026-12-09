/**
 * The filter of Your results (spec IM1 §24, owner ruling of
 * 2026-12-07): which mode shows — the two, the daily challenge, or the
 * instant trials — and a range of dates. It stands in the top right
 * corner of the sky, and on a phone one `Filter` button opens it.
 *
 * The filter is in the address of the screen (`/history?kind=…&from=…
 * &to=…`), so a reload and a shared address keep it. It governs what
 * the sky, the chart, and the list show. It governs no number: the
 * skill number and each other number of the screen read each day, with
 * or without a filter.
 */

import { CalendarBlank, FunnelSimple } from "@phosphor-icons/react";
import { Link, useNavigate } from "@tanstack/react-router";
import { useId, useRef, useState } from "react";

import type { KindFilter, ResultFilter } from "../sky/results";
import { isFiltered } from "../sky/results";
import type { CalendarDate } from "./day-names";
import { Calendar, type CalendarDay, useCalendarClose } from "./day-stepper";
import { dateKey, monthOf } from "./month-grid";
import { useNarrow } from "./narrow";

/**
 * The search of `/history`: the mode and a range of dates. With no value
 * the screen shows the two modes and each date.
 */
export interface HistorySearch {
  kind?: "daily" | "instant";
  /** The first date shown, "YYYY-MM-DD". */
  from?: string;
  /** The last date shown, "YYYY-MM-DD". */
  to?: string;
}

const KINDS: ReadonlyArray<readonly [KindFilter, string]> = [
  ["both", "Both"],
  ["daily", "Daily"],
  ["instant", "Instant"],
];

const SHORT_DATE = new Intl.DateTimeFormat(undefined, {
  month: "short",
  day: "numeric",
  timeZone: "UTC",
});
const LONG_DATE = new Intl.DateTimeFormat(undefined, {
  weekday: "short",
  month: "short",
  day: "numeric",
  timeZone: "UTC",
});

/** "2026-11-20" as a date of a calendar, or null for other text. */
function calendarDateOf(iso: string): CalendarDate | null {
  const found = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  return found === null
    ? null
    : {
        year: Number(found[1]),
        month: Number(found[2]) - 1,
        date: Number(found[3]),
      };
}

/** The date as words. It is a calendar date: no zone moves it. */
function wordsOf(date: CalendarDate, format: Intl.DateTimeFormat): string {
  return format.format(new Date(Date.UTC(date.year, date.month, date.date)));
}

/** The search of the address for a filter: no key for a value not set. */
export function searchOf(filter: ResultFilter): HistorySearch {
  return {
    ...(filter.kind === "both" ? {} : { kind: filter.kind }),
    ...(filter.from === null ? {} : { from: filter.from }),
    ...(filter.to === null ? {} : { to: filter.to }),
  };
}

/** The filter that the search of the address holds. */
export function filterOf(search: HistorySearch): ResultFilter {
  return {
    kind: search.kind ?? "both",
    from: search.from ?? null,
    to: search.to ?? null,
  };
}

export function ResultsFilter(props: {
  filter: ResultFilter;
  /**
   * The dates that hold a result of the mode shown, "YYYY-MM-DD": the
   * dates that a calendar offers.
   */
  dates: ReadonlyArray<string>;
}): React.JSX.Element {
  const { filter } = props;
  const narrow = useNarrow();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const frame = useRef<HTMLDivElement | null>(null);
  const toggle = useRef<HTMLButtonElement | null>(null);
  const panelId = useId();
  useCalendarClose(narrow && open, setOpen, frame, toggle);

  const go = (next: ResultFilter): void => {
    // The page holds its place: the filter stands over the chart too.
    void navigate({
      to: "/history",
      search: searchOf(next),
      replace: true,
      resetScroll: false,
    });
  };
  const sorted = [...new Set(props.dates)].sort();
  const cells = new Map<string, CalendarDay>();
  for (const iso of sorted) {
    const date = calendarDateOf(iso);
    if (date !== null) {
      cells.set(dateKey(date), {
        day: iso,
        date,
        name: wordsOf(date, LONG_DATE),
      });
    }
  }
  const dated = filter.from !== null || filter.to !== null;
  const active = isFiltered(filter);

  const panel = (
    <div
      className={
        narrow ? "results-filter-panel is-pop" : "results-filter-panel"
      }
      id={panelId}
    >
      <nav className="seg results-kinds" aria-label="Which results show">
        {KINDS.map(([kind, word]) => (
          <Link
            key={kind}
            to="/history"
            search={searchOf({ ...filter, kind })}
            replace
            resetScroll={false}
            // The router marks a link whose search is a part of the
            // search of the address: `Both` holds no mode, so it is a
            // part of each. The whole search must be equal.
            activeOptions={{ exact: true }}
            aria-current={filter.kind === kind ? "page" : undefined}
          >
            {word}
          </Link>
        ))}
      </nav>
      {/* biome-ignore lint/a11y/useSemanticElements: a fieldset draws a box, and nothing here has one. */}
      <div className="results-dates" role="group" aria-label="Dates">
        <DateBound
          word="From"
          value={filter.from}
          unset={sorted[0] ?? null}
          cells={cells}
          note="Results from this date on."
          onPick={(from) =>
            go({
              ...filter,
              from,
              to: filter.to !== null && filter.to < from ? null : filter.to,
            })
          }
        />
        <DateBound
          word="To"
          value={filter.to}
          unset={sorted[sorted.length - 1] ?? null}
          cells={cells}
          note="Results up to this date."
          onPick={(to) =>
            go({
              ...filter,
              to,
              from:
                filter.from !== null && filter.from > to ? null : filter.from,
            })
          }
        />
        <button
          type="button"
          className="text-button results-all-dates"
          disabled={!dated}
          onClick={() => go({ ...filter, from: null, to: null })}
        >
          All dates
        </button>
      </div>
    </div>
  );

  return (
    <div className="results-filter" ref={frame}>
      {narrow ? (
        <button
          type="button"
          ref={toggle}
          className="btn btn-secondary results-filter-toggle"
          aria-expanded={open}
          aria-controls={open ? panelId : undefined}
          onClick={() => setOpen((old) => !old)}
        >
          <FunnelSimple size={18} aria-hidden="true" />
          Filter
          {active ? (
            <>
              <span className="results-filter-on" aria-hidden="true" />
              <span className="visually-hidden"> (on)</span>
            </>
          ) : null}
        </button>
      ) : null}
      {!narrow || open ? panel : null}
    </div>
  );
}

/** One end of the range of dates: a button that opens a calendar. */
function DateBound(props: {
  word: "From" | "To";
  /** The date that the filter holds, or null. */
  value: string | null;
  /** The date that stands with no value: the end of the results. */
  unset: string | null;
  cells: ReadonlyMap<string, CalendarDay>;
  note: string;
  onPick: (date: string) => void;
}): React.JSX.Element {
  const [open, setOpen] = useState(false);
  const frame = useRef<HTMLDivElement | null>(null);
  const opener = useRef<HTMLButtonElement | null>(null);
  const calendarId = useId();
  useCalendarClose(open, setOpen, frame, opener);

  const held = props.value === null ? null : calendarDateOf(props.value);
  const fallback = props.unset === null ? null : calendarDateOf(props.unset);
  const start = held ?? fallback;
  return (
    <div className="results-date" ref={frame}>
      <button
        type="button"
        ref={opener}
        className="day-date results-date-button"
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-controls={open ? calendarId : undefined}
        disabled={start === null}
        onClick={() => setOpen((old) => !old)}
      >
        <span className="results-date-word">{props.word}</span>{" "}
        <strong className={held === null ? "is-unset" : undefined}>
          {start === null ? "—" : wordsOf(start, SHORT_DATE)}
        </strong>
        <CalendarBlank size={16} aria-hidden="true" />
      </button>
      {open && start !== null ? (
        <div id={calendarId}>
          <Calendar
            days={props.cells}
            shown={held === null ? null : dateKey(held)}
            start={monthOf(start)}
            note={props.note}
            onPick={(picked) => {
              setOpen(false);
              if (picked !== null) {
                props.onPick(picked);
              }
            }}
          />
        </div>
      ) : null}
    </div>
  );
}
