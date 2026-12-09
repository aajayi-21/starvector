/**
 * Your results (mock 1d, spec W1 B9; copy and the two repairs per
 * spec BR1 §6): the skill number in plain words, the streak, the
 * best and the typical result, each day as a star against the 50%
 * guessing line, and each day with a link to its results.
 *
 * The screen opens as a sky (ui/results-sky.tsx, owner request of
 * 2026-11-21): each revealed day is its own sketch, drawn as a
 * constellation and sized by its result. A scroll down leaves the sky:
 * the stars settle into the chart of the days, and the numbers follow.
 *
 * Under the sky two columns share the width. The first leads with the
 * skill number on a scale whose middle is chance, and one line of what
 * it stands for; four single numbers follow on hairlines. The longer
 * explanations fold behind one row with their words unchanged: each
 * sentence is a claim about the scoring. The column states numbers and
 * no verdict. The second column holds the table of the days. Nothing
 * here has a box.
 *
 * The two repairs of docs/final-push.md §7.2: the best result is the
 * best share beaten — ranks from pools of different sizes do not
 * compare — and the median of an even count is the mean of the two
 * middle values.
 *
 * Instant trials (spec IM1 §24, owner ruling of 2026-12-07): the sky,
 * the chart, and the list hold the settled instant trials of the
 * account with its days, and a filter in the corner of the sky picks
 * the mode and the dates (ui/results-filter.tsx). The trials come from
 * one path, page by page. The filter governs what shows and no number:
 * the skill number, the hit number, the streak, the best and the
 * typical result read days alone, and the instant record stands in its
 * own block (spec IM1 §4 and §9: no statistic mixes the modes). A guest
 * has no such screen (router.tsx).
 */

import { CaretRight } from "@phosphor-icons/react";
import { useInfiniteQuery, useQueries, useQuery } from "@tanstack/react-query";
import { Link, useSearch } from "@tanstack/react-router";
import { useEffect, useMemo, useState } from "react";

import { useApi } from "../api/client";
import type {
  HistoryDayRow,
  HistoryView,
  InstantHistoryRow,
  InstantRecord,
  MeView,
  NotScoredRow,
} from "../api/types";
import { friendlyMessage } from "../api/types";
import { SKY_DAYS } from "../sky/core";
import {
  calendarOf,
  isSettled,
  latest,
  passes,
  passesDate,
  type ResultCalendar,
  type ResultFilter,
  resultsOf,
  type SettledTrialRow,
  type SkyResult,
} from "../sky/results";
import type { DayNames } from "../ui/day-names";
import { useDayNames } from "../ui/day-names";
import {
  formatInstant,
  median,
  ordinal,
  percentBeaten,
  skillAsPercent,
} from "../ui/format";
import { RecordLine } from "../ui/instant-record";
import { useNarrow } from "../ui/narrow";
import { filterOf, ResultsFilter } from "../ui/results-filter";
import { type ResultSketch, ResultsSky } from "../ui/results-sky";
import { ShareResultButton } from "../ui/share-button";

/**
 * How many results the list shows before the player asks for more. A
 * layout limit only: the button under the list shows the rest.
 */
const LIST_DAYS = 12;
/** How many more results a press of `Show more` adds to the list. */
const LIST_STEP = 24;
/**
 * Below this many results the skill number is labeled an early
 * estimate. A display note only: the number itself is the server's,
 * and nothing is withheld or rounded.
 */
const EARLY_RESULTS = 5;

/** What the screen holds of the instant trials of the account. */
interface InstantTrials {
  /** The trials of the pages that are in, the newest first. */
  rows: ReadonlyArray<InstantHistoryRow>;
  /** The instant record, or null with no answer. */
  record: InstantRecord | null;
  /** True when the server has a page after the ones that are in. */
  hasMore: boolean;
  /** Reads the page after the ones that are in. */
  readMore: () => void;
}

export function HistoryScreen(): React.JSX.Element {
  const api = useApi();
  const names = useDayNames();
  const filter = filterOf(useSearch({ from: "/history" }));
  const history = useQuery({
    queryKey: ["history"],
    queryFn: () => api.getHistory(),
  });
  const me = useQuery({ queryKey: ["me"], queryFn: () => api.getMe() });
  // The instant trials of the account, page by page. The key starts
  // with the key of the instant screen, so a send there makes these
  // pages stale too. A refusal (instant trials off) is no trial.
  const instant = useInfiniteQuery({
    queryKey: ["instant", "trials"],
    queryFn: ({ pageParam }) => api.getInstantTrials(pageParam),
    initialPageParam: undefined as number | undefined,
    getNextPageParam: (last) => last.next_before ?? undefined,
    retry: false,
  });
  const rows = useMemo(
    () => instant.data?.pages.flatMap((page) => page.trials) ?? [],
    [instant.data],
  );
  const hasMore = instant.hasNextPage && !instant.isError;
  const readMore = (): void => {
    if (hasMore && !instant.isFetchingNextPage) {
      void instant.fetchNextPage();
    }
  };
  // The sky holds the latest results. The first view waits for the
  // trials that it can hold, so the sky is made one time.
  const settledIn = rows.filter(isSettled).length;
  const skyWaits = hasMore && settledIn < SKY_DAYS;
  // biome-ignore lint/correctness/useExhaustiveDependencies: `readMore` reads the query of this render; the count of rows says when a page came in.
  useEffect(() => {
    if (skyWaits) {
      readMore();
    }
  }, [skyWaits, rows.length]);

  const trials: InstantTrials = {
    rows,
    record: instant.data?.pages[0]?.record ?? null,
    hasMore,
    readMore,
  };
  const loading = history.isPending || instant.isPending || skyWaits;
  const settled = rows.some(isSettled);

  // With a result, the sky is the head of the screen and holds the title.
  if (
    !loading &&
    history.data !== undefined &&
    (history.data.days.length > 0 || settled)
  ) {
    return (
      <div className="results">
        <HistoryBody
          view={history.data}
          me={me.data ?? null}
          trials={trials}
          filter={filter}
        />
      </div>
    );
  }
  const waiting = rows.length - settledIn;
  return (
    <div className="results results-plain">
      <header className="page-header">
        <h1 className="h-display">Your results</h1>
        <p className="muted results-lead">
          Each day you've played, measured against chance.
        </p>
      </header>
      {history.isError ? (
        <div className="notice notice-bad" role="alert">
          {friendlyMessage(history.error)}
        </div>
      ) : loading || history.data === undefined ? (
        <p className="subtle" aria-busy="true">
          Loading…
        </p>
      ) : (
        <section className="card page-narrow">
          <h2>No results yet</h2>
          <p className="muted">
            Your first result appears after your first day closes.
          </p>
          {waiting > 0 ? (
            <p className="muted small" data-testid="waiting-note">
              {waiting === 1
                ? "An instant trial of yours is waiting for its photo."
                : `${waiting} instant trials of yours are waiting for their photos.`}
            </p>
          ) : null}
          {history.data.not_scored.length > 0 ? (
            <p className="muted small" data-testid="not-scored-note">
              We couldn't score your send of{" "}
              {history.data.not_scored
                .map((row) => names.short(row.day))
                .join(", ")}
              . It doesn't count toward your results.
            </p>
          ) : null}
          <div>
            <Link to="/today" className="btn btn-primary">
              Go to today's sketch
            </Link>
          </div>
        </section>
      )}
    </div>
  );
}

/** How often luck alone does this well, in words. */
export function luckSentence(evidenceP: number): string {
  if (evidenceP < 0.001) {
    return "Luck alone does this well less than 1 time in 1,000.";
  }
  const percent = Math.round(evidenceP * 100);
  if (percent < 1) {
    return "Luck alone does this well less than 1% of the time.";
  }
  if (percent >= 99) {
    return "Luck alone does at least this well almost every time.";
  }
  return `Luck alone does at least this well about ${percent}% of the time.`;
}

function bestOf(days: ReadonlyArray<HistoryDayRow>): HistoryDayRow | undefined {
  let best: HistoryDayRow | undefined;
  for (const row of days) {
    if (best === undefined || row.p > best.p) {
      best = row;
    }
  }
  return best;
}

function HistoryBody(props: {
  view: HistoryView;
  me: MeView | null;
  trials: InstantTrials;
  filter: ResultFilter;
}): React.JSX.Element {
  const { view, trials, filter } = props;
  const api = useApi();
  const names = useDayNames();
  const narrow = useNarrow();
  const [limit, setLimit] = useState(LIST_DAYS);
  // The rollover hour and the season come with the season facts, which
  // the top bar reads on each screen: no new read.
  const about = useQuery({
    queryKey: ["about"],
    queryFn: () => api.getAbout(),
    staleTime: Number.POSITIVE_INFINITY,
  });
  const hour = about.data?.closes_at_utc ?? null;
  const calendar = useMemo(() => calendarOf(names, hour), [names, hour]);
  // A test season has no public page of an instant trial.
  const trialPages = about.data !== undefined && !about.data.test_season;

  // The results of the two modes, the newest first, and the ones that
  // the filter shows. The sky holds the latest of those.
  const all = useMemo(
    () => resultsOf(view.days, trials.rows, calendar),
    [view.days, trials.rows, calendar],
  );
  const { kind, from, to } = filter;
  const shown = useMemo(
    () => all.filter((result) => passes(result, { kind, from, to })),
    [all, kind, from, to],
  );
  const sky = useMemo(() => latest(shown, SKY_DAYS), [shown]);
  // The oldest trial that is in: the pages after it hold older trials.
  const oldest = trials.rows[trials.rows.length - 1];
  const horizon =
    !trials.hasMore || filter.kind === "daily" || oldest === undefined
      ? null
      : whenOf(oldest);
  // With a first date in the filter, the pages after that date hold
  // nothing that the filter shows.
  const deeper =
    horizon !== null &&
    (filter.from === null || calendar.momentDate(horizon) >= filter.from);
  const instantShown = shown.filter(
    (result) => result.kind === "instant",
  ).length;
  const entries = resultEntries(view, trials.rows, calendar, filter, horizon);
  const listed = entries.slice(0, limit);
  // The sky and the list read on while they have room and the server
  // has trials that the filter can show.
  const wants = deeper && (instantShown < SKY_DAYS || limit > entries.length);
  // biome-ignore lint/correctness/useExhaustiveDependencies: `readMore` reads the query of this render; the count of rows says when a page came in.
  useEffect(() => {
    if (wants) {
      trials.readMore();
    }
  }, [wants, trials.rows.length]);

  // The sketch of each day in the sky: the player's own stored send.
  // A stored send does not change, so one read serves the visit, and
  // the result screen of a day shares the same cache entry. The sketch
  // of an instant trial comes in its row.
  const skyDays = sky.flatMap((result) =>
    result.kind === "day" ? [result.row.day] : [],
  );
  const sends = useQueries({
    queries: skyDays.map((day) => ({
      queryKey: ["submission", day],
      queryFn: () => api.getSubmission(day),
      staleTime: Number.POSITIVE_INFINITY,
      retry: false,
    })),
  });
  const sketchOf = (result: SkyResult): ResultSketch => {
    if (result.kind === "instant") {
      return result.row.strokes.length > 0 ? result.row.strokes : null;
    }
    const send = sends[skyDays.indexOf(result.row.day)];
    if (send?.data !== undefined) {
      return send.data.record.canvas_strokes;
    }
    // No stored send to read: the day keeps its star and has no drawing.
    return send?.isError === true ? null : undefined;
  };
  // The dates that a calendar of the filter offers: each date with a
  // row of the mode shown, with or without a range of dates.
  const dates = resultEntries(view, trials.rows, calendar, {
    kind: filter.kind,
    from: null,
    to: null,
  }).map((entry) => entry.date);
  // The numbers read each day, with or without a filter.
  const streak = props.me?.streak ?? 0;
  const best = bestOf(view.days);
  const typical = median(view.days.map((row) => row.p));
  // A list of days alone keeps the words of a day.
  const mixed = trials.rows.length > 0;
  const record = trials.record;

  return (
    <>
      <ResultsSky
        results={sky}
        more={shown.length > sky.length || deeper}
        sketchOf={sketchOf}
        player={props.me?.player ?? ""}
        trialPages={trialPages}
        filter={<ResultsFilter filter={filter} dates={dates} />}
        empty={
          <>
            <p>No results match this filter.</p>
            <Link
              to="/history"
              search={{}}
              replace
              resetScroll={false}
              className="btn btn-secondary"
            >
              Show all results
            </Link>
          </>
        }
      />
      <div className="results-grid results-numbers">
        <section className="skill" aria-labelledby="skill-heading">
          {view.skill === null ? (
            <>
              <h2 id="skill-heading">Skill number</h2>
              <p className="muted">
                {view.days.length === 0
                  ? "Your skill number appears after your first daily challenge result."
                  : "Your skill number appears after your first result."}
              </p>
            </>
          ) : (
            <>
              <div className="skill-top">
                <h2 id="skill-heading">Skill number</h2>
                <div className="figure skill-number">
                  {view.skill.theta.toFixed(2)}
                </div>
              </div>
              <SkillScale theta={view.skill.theta} />
              <p>
                1.00 is chance, the same thing as averaging 50%. Yours is the
                same as averaging {skillAsPercent(view.skill.theta)}%. Based on{" "}
                {view.skill.n} {view.skill.n === 1 ? "result" : "results"}.
              </p>
              <p className="muted">{luckSentence(view.skill.evidence_p)}</p>
              {view.skill.n < EARLY_RESULTS ? (
                <p className="badge badge-warn skill-early">
                  Early estimate — it swings a lot until you have more days
                </p>
              ) : null}
            </>
          )}
          <dl className="skill-figures">
            {view.skill === null ? null : (
              <Figure label="Hit number">
                <span data-testid="hit-number">
                  {view.skill.hit_number.toFixed(2)}
                </span>
              </Figure>
            )}
            <Figure
              label="Best result"
              unit={best === undefined ? "" : names.short(best.day)}
            >
              {best === undefined ? "—" : `${percentBeaten(best.p)}%`}
            </Figure>
            <Figure label="Typical result" unit="the middle of your results">
              {typical === undefined ? "—" : `${percentBeaten(typical)}%`}
            </Figure>
            <Figure label="Streak" unit={streak === 1 ? "day" : "days"}>
              {streak}
            </Figure>
          </dl>
          {view.skill === null ? null : (
            <details className="row-disclosure skill-more">
              <summary>
                What these numbers mean
                <span className="row-meta">
                  <CaretRight
                    size={16}
                    aria-hidden="true"
                    className="row-chevron"
                  />
                </span>
              </summary>
              <div className="row-body">
                <p className="muted small">
                  The leaderboard shows a steadied version of the skill number,
                  which stays near the middle until enough results back it. The
                  two can differ.
                </p>
                <p className="muted small">
                  For the hit number, chance is 1.00 as well. Higher means more
                  of your results land near the very top. The skill number
                  rewards a steady edge, and the hit number rewards occasional
                  strong hits.
                </p>
              </div>
            </details>
          )}
          {record === null || record.sent === 0 ? null : (
            <section
              className="instant-numbers"
              aria-labelledby="instant-heading"
            >
              <h2 id="instant-heading">Instant trials</h2>
              <RecordLine record={record} />
              <p className="muted small">
                Instant trials stand on their own. The numbers above count your
                days alone.
              </p>
            </section>
          )}
        </section>

        <section className="days" aria-labelledby="days-heading">
          <h2 id="days-heading">
            {mixed ? "Every result" : "Every day you've played"}
          </h2>
          {entries.length === 0 ? (
            <p className="muted" data-testid="no-match">
              No results match this filter.
            </p>
          ) : narrow ? (
            <ul
              className="day-list"
              aria-label={mixed ? "Each result" : "Each day"}
            >
              {listed.map((entry) => (
                <DayRow
                  key={entry.key}
                  entry={entry}
                  names={names}
                  trialPages={trialPages}
                />
              ))}
            </ul>
          ) : (
            <div className="table-scroll days-table">
              <table className="table">
                <thead>
                  <tr>
                    <th scope="col">{mixed ? "When" : "Date"}</th>
                    <th scope="col">Code</th>
                    <th scope="col" className="num">
                      Result
                    </th>
                    <th scope="col" className="num">
                      Place
                    </th>
                    <th scope="col">
                      <span className="visually-hidden">Details and share</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {listed.map((entry) =>
                    entry.kind === "not-scored" ? (
                      <NotScoredLine
                        key={entry.key}
                        row={entry.row}
                        names={names}
                      />
                    ) : entry.kind === "scored" ? (
                      <ScoredLine
                        key={entry.key}
                        row={entry.row}
                        names={names}
                      />
                    ) : (
                      <InstantLine
                        key={entry.key}
                        entry={entry}
                        trialPages={trialPages}
                      />
                    ),
                  )}
                </tbody>
              </table>
            </div>
          )}
          {entries.length > limit || (deeper && entries.length > 0) ? (
            <div className="days-more">
              {mixed ? (
                // The trials come page by page, so the count of all the
                // results is not here: the list adds a step.
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => setLimit((old) => old + LIST_STEP)}
                >
                  Show more
                </button>
              ) : (
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => setLimit(Number.POSITIVE_INFINITY)}
                >
                  Show all {entries.length} days
                </button>
              )}
            </div>
          ) : null}
        </section>
      </div>
    </>
  );
}

/** One single number of the summary, with its name over it. */
function Figure(props: {
  label: string;
  unit?: string;
  children: React.ReactNode;
}): React.JSX.Element {
  return (
    <div className="skill-figure">
      <dt>{props.label}</dt>
      <dd>
        <span className="figure">{props.children}</span>
        {props.unit === undefined || props.unit === "" ? null : (
          <span className="skill-figure-unit">{props.unit}</span>
        )}
      </dd>
    </div>
  );
}

/** The two ends of the skill scale: half of chance and twice chance. */
const SCALE_LOW = 0.5;
const SCALE_HIGH = 2;

/**
 * Where a skill number sits against chance. The scale is in ratios, so
 * 1.00 is its middle, and a number beyond an end sits at that end. A
 * drawing of the number above it: it adds no fact and no verdict.
 */
function SkillScale(props: { theta: number }): React.JSX.Element {
  const span = Math.log(SCALE_HIGH) - Math.log(SCALE_LOW);
  const raw =
    (Math.log(Math.max(props.theta, 1e-6)) - Math.log(SCALE_LOW)) / span;
  const at = Math.max(0, Math.min(1, raw)) * 100;
  return (
    <div className="skill-scale">
      <div
        className="meter"
        role="img"
        aria-label={`Skill number ${props.theta.toFixed(2)}. 1.00 is chance.`}
      >
        <div className="meter-chance" />
        <div className="skill-dot" style={{ left: `${at}%` }} />
      </div>
      <div className="meter-scale" aria-hidden="true">
        <span>{SCALE_LOW.toFixed(2)}</span>
        <span>1.00, guessing</span>
        <span>{SCALE_HIGH.toFixed(2)}</span>
      </div>
    </div>
  );
}

/** One row of the list: a day or an instant trial, with or without a result. */
type ResultEntry = { key: string; when: number; date: string } & (
  | { kind: "scored"; row: HistoryDayRow }
  | { kind: "not-scored"; row: NotScoredRow }
  | { kind: "instant"; row: SettledTrialRow }
  | { kind: "waiting"; row: InstantHistoryRow }
);

/** Where an instant trial stands in time: its receive time. */
function whenOf(row: InstantHistoryRow): number {
  const when =
    row.received_at === null ? Number.NaN : Date.parse(row.received_at);
  return Number.isNaN(when) ? 0 : when;
}

/**
 * The rows of the list that the filter shows, the newest first: the
 * scored days, the days with no score (spec CR1 §7), the settled
 * instant trials, and the trials that wait for a photo.
 *
 * `horizon` is the time of the oldest trial that is in, while the
 * server has older trials. A row older than it waits for those pages,
 * so the list holds no hole.
 */
function resultEntries(
  view: HistoryView,
  trials: ReadonlyArray<InstantHistoryRow>,
  calendar: ResultCalendar,
  filter: ResultFilter,
  horizon: number | null = null,
): ResultEntry[] {
  const dayEntry = (
    kind: "scored" | "not-scored",
    row: HistoryDayRow | NotScoredRow,
  ): ResultEntry =>
    ({
      kind,
      key: `day:${row.day}`,
      when: calendar.dayWhen(row.day),
      date: calendar.dayDate(row.day),
      row,
    }) as ResultEntry;
  const entries: ResultEntry[] = [
    ...view.days.map((row) => dayEntry("scored", row)),
    ...view.not_scored.map((row) => dayEntry("not-scored", row)),
    ...trials.map((row): ResultEntry => {
      const when = whenOf(row);
      const base = {
        key: `instant:${row.trial_id}`,
        when,
        date: calendar.momentDate(when),
      };
      return isSettled(row)
        ? { ...base, kind: "instant", row }
        : { ...base, kind: "waiting", row };
    }),
  ];
  return entries
    .filter(
      (entry) =>
        passesDate(
          entry.kind === "scored" || entry.kind === "not-scored"
            ? "day"
            : "instant",
          entry.date,
          filter,
        ) &&
        (horizon === null || entry.when >= horizon),
    )
    .sort((a, b) =>
      a.when !== b.when ? b.when - a.when : a.key < b.key ? -1 : 1,
    );
}

function ScoredLine(props: {
  row: HistoryDayRow;
  names: DayNames;
}): React.JSX.Element {
  const { row } = props;
  return (
    <tr>
      <td>
        <time dateTime={row.day}>{props.names.long(row.day)}</time>
      </td>
      <td className="results-code">{row.trial_code}</td>
      <td className="num">{percentBeaten(row.p)}%</td>
      <td className="num nowrap muted">
        {ordinal(row.target_rank)} of {row.decoy_count + 1}
      </td>
      <td className="num">
        <span className="row-actions">
          <Link to="/reveal" search={{ day: row.day }}>
            Details
          </Link>
          <ShareResultButton
            variant="icon"
            day={row.day}
            trialCode={row.trial_code}
            trial={row}
          />
        </span>
      </td>
    </tr>
  );
}

function NotScoredLine(props: {
  row: NotScoredRow;
  names: DayNames;
}): React.JSX.Element {
  const { row } = props;
  return (
    <tr data-testid="not-scored-row">
      <td>
        <time dateTime={row.day}>{props.names.long(row.day)}</time>
      </td>
      <td className="results-code">{row.trial_code}</td>
      <td className="num muted" colSpan={2}>
        Not scored
      </td>
      <td className="num">
        <span className="row-actions">
          <Link to="/reveal" search={{ day: row.day }}>
            Details
          </Link>
        </span>
      </td>
    </tr>
  );
}

/** One instant trial in the table, with or without its result. */
function InstantLine(props: {
  entry: Extract<ResultEntry, { kind: "instant" | "waiting" }>;
  trialPages: boolean;
}): React.JSX.Element {
  const { entry } = props;
  const { row } = entry;
  return (
    <tr data-testid={entry.kind === "instant" ? "instant-row" : "waiting-row"}>
      <td>
        <InstantWhen row={row} />
      </td>
      <td className="results-code">{row.trial_code}</td>
      {entry.kind === "waiting" ? (
        <td className="num muted" colSpan={2}>
          Waiting for a photo
        </td>
      ) : (
        <>
          <td className="num">{percentBeaten(entry.row.p)}%</td>
          <td className="num nowrap muted">
            {ordinal(entry.row.trial.target_rank)} of{" "}
            {entry.row.trial.decoy_count + 1}
          </td>
        </>
      )}
      <td className="num">
        <span className="row-actions">
          {entry.kind === "instant" && props.trialPages ? (
            <Link
              to="/t/$date/$trialId"
              params={{ date: row.date, trialId: row.trial_id }}
            >
              Details
            </Link>
          ) : null}
        </span>
      </td>
    </tr>
  );
}

/** The time of an instant trial, with the mark of its mode. */
function InstantWhen(props: { row: InstantHistoryRow }): React.JSX.Element {
  const at = props.row.received_at ?? "";
  return (
    <>
      <time dateTime={at}>{formatInstant(at)}</time>{" "}
      <span className="results-tag">Instant</span>
    </>
  );
}

/**
 * One result on a phone: the whole row is the link to its page. The
 * share control of a day is on that screen. A trial that waits for its
 * photo, and a trial of a test season, has no page to open.
 */
function DayRow(props: {
  entry: ResultEntry;
  names: DayNames;
  trialPages: boolean;
}): React.JSX.Element {
  const { entry } = props;
  if (entry.kind === "instant" || entry.kind === "waiting") {
    const { row } = entry;
    const inner = (
      <>
        <span className="day-row-when">
          <span>
            <InstantWhen row={row} />
          </span>
          <span className="results-code">{row.trial_code}</span>
        </span>
        {entry.kind === "waiting" ? (
          <span className="day-row-result muted">Waiting for a photo</span>
        ) : (
          <span className="day-row-result">
            <strong>{percentBeaten(entry.row.p)}%</strong>
            <span className="muted nowrap">
              {ordinal(entry.row.trial.target_rank)} of{" "}
              {entry.row.trial.decoy_count + 1}
            </span>
          </span>
        )}
      </>
    );
    return (
      <li
        data-testid={entry.kind === "instant" ? "instant-row" : "waiting-row"}
      >
        {entry.kind === "instant" && props.trialPages ? (
          <Link
            to="/t/$date/$trialId"
            params={{ date: row.date, trialId: row.trial_id }}
            className="day-row"
          >
            {inner}
            <CaretRight size={16} aria-hidden="true" />
          </Link>
        ) : (
          <div className="day-row">{inner}</div>
        )}
      </li>
    );
  }
  return (
    <li
      {...(entry.kind === "not-scored"
        ? { "data-testid": "not-scored-row" }
        : {})}
    >
      <Link to="/reveal" search={{ day: entry.row.day }} className="day-row">
        <span className="day-row-when">
          <time dateTime={entry.row.day}>
            {props.names.long(entry.row.day)}
          </time>
          <span className="results-code">{entry.row.trial_code}</span>
        </span>
        {entry.kind === "not-scored" ? (
          <span className="day-row-result muted">Not scored</span>
        ) : (
          <span className="day-row-result">
            <strong>{percentBeaten(entry.row.p)}%</strong>
            <span className="muted nowrap">
              {ordinal(entry.row.target_rank)} of {entry.row.decoy_count + 1}
            </span>
          </span>
        )}
        <CaretRight size={16} aria-hidden="true" />
      </Link>
    </li>
  );
}
