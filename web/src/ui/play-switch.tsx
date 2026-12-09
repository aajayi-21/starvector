/**
 * The frame of the Play place: the daily challenge and the instant
 * trial are two views of one screen (spec IM1 §8 and §16). A two-way
 * switch moves between them. The daily view also holds the days in a
 * row (ui/day-stepper.tsx): today is the last one, and a step back
 * opens the results of that day. Each view keeps its own path, so the
 * browser's back button works.
 *
 * Each view that has the switch draws the same grid (styles/play.css):
 * the drawing area, and the side whose head is the switch, one row,
 * the code, and one line. Thus the switch and the code have one place
 * on the screen, with a canvas or with a message (owner ruling of
 * 2026-12-07). A view with a message puts it in the drawing area, on
 * a plate (intake/stage-plate.tsx).
 */

import { useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";

import { useApi } from "../api/client";
import { StagePlate } from "../intake/stage-plate";
import { DayCode } from "./code-cells";
import { DayStepper } from "./day-stepper";

export type PlayView = "today" | "instant";

export function PlayFrame(props: {
  children: React.ReactNode;
}): React.JSX.Element {
  return <div className="play">{props.children}</div>;
}

/** The way to how it works: a wide screen has it here and nowhere else. */
export function PlayHow(): React.JSX.Element {
  return (
    <Link to="/how" className="play-how">
      How it works
    </Link>
  );
}

/**
 * The two modes of Play, with the one on the screen marked current. A
 * server with instant trials off has one mode, thus no switch.
 */
export function PlaySwitch(props: {
  view: PlayView;
}): React.JSX.Element | null {
  const api = useApi();
  const about = useQuery({
    queryKey: ["about"],
    queryFn: () => api.getAbout(),
    staleTime: Number.POSITIVE_INFINITY,
  });
  if (about.data?.instant === "off") {
    return null;
  }
  return (
    <nav className="seg play-modes" aria-label="Play modes">
      <Link
        to="/today"
        aria-current={props.view === "today" ? "page" : undefined}
      >
        Daily challenge
      </Link>
      <Link
        to="/instant"
        aria-current={props.view === "instant" ? "page" : undefined}
      >
        Instant trial
      </Link>
    </nav>
  );
}

/**
 * The head of the side: the switch first, then what the view puts
 * under it. Each view of Play with the switch has this head in the
 * same cell of the grid.
 */
export function PlayHead(props: {
  view: PlayView;
  /** The name of the head for a reader of the page. */
  label: string;
  children?: React.ReactNode;
}): React.JSX.Element {
  return (
    <section className="play-day" aria-label={props.label}>
      <PlaySwitch view={props.view} />
      {props.children}
    </section>
  );
}

/**
 * The row under the switch on a view with no row of days: the name of
 * the mode, and one fact. It has the height of the row of days, so the
 * code stands at one height in the two modes.
 */
export function PlayRow(props: {
  mode: string;
  children?: React.ReactNode;
}): React.JSX.Element {
  return (
    <p className="play-row">
      <strong>{props.mode}</strong>
      {props.children === undefined || props.children === null ? null : (
        <span>{props.children}</span>
      )}
    </p>
  );
}

/** The place of the code, while the view has no code. */
export function EmptyCode(): React.JSX.Element {
  return (
    <p className="code day-code is-empty" aria-hidden="true">
      ––––––
    </p>
  );
}

/**
 * A view of Play that holds a message and no canvas. The message is in
 * the drawing area, and the switch, the row, and the place of the code
 * stand where they stand beside the canvas.
 */
export function PlayMessage(props: {
  title: string;
  view: PlayView;
  /** True: the title is for a reader of the page alone. */
  titleHidden?: boolean;
  /**
   * False: no row of days on the daily view. A guest gets it, because
   * the row reads the day and a guest sends no daily read.
   */
  days?: boolean;
  /** The fact in the row under the switch, on a view with no days. */
  fact?: React.ReactNode;
  /** The code of the view, when it has one. */
  code?: string;
  /** The line under the place of the code. */
  note?: string;
  /** What the side holds, at its head. */
  side?: React.ReactNode;
  /** What ends the side, over the way to how it works. */
  foot?: React.ReactNode;
  /** True while the view waits for its first read. */
  busy?: boolean;
  /** True for a message to read: its lines start at the left edge. */
  reading?: boolean;
  children?: React.ReactNode;
}): React.JSX.Element {
  const mode = props.view === "today" ? "Daily challenge" : "Instant trial";
  return (
    <div className="workspace">
      <PlayHead view={props.view} label={mode}>
        {props.view === "today" && props.days !== false ? (
          <DayStepper />
        ) : (
          <PlayRow mode={mode}>{props.fact}</PlayRow>
        )}
        {props.code === undefined ? (
          <EmptyCode />
        ) : (
          <DayCode code={props.code} />
        )}
        <div className="play-day-meta">
          {/* The line keeps its height with no words in it. */}
          <p className="muted">{props.note ?? " "}</p>
        </div>
      </PlayHead>
      <StagePlate label={props.title} busy={props.busy} reading={props.reading}>
        <h1
          className={props.titleHidden === true ? "visually-hidden" : undefined}
        >
          {props.title}
        </h1>
        {props.children}
      </StagePlate>
      <aside className="side-cell" aria-label={`${mode}, more`}>
        <div className="side-panel">
          {props.side === undefined ? null : (
            <div className="side-scroll">{props.side}</div>
          )}
          <div className="side-foot">
            {props.foot}
            <PlayHow />
          </div>
        </div>
      </aside>
    </div>
  );
}
