/**
 * The results sky (the Your results screen): each result as its own
 * sketch, drawn as a constellation. The drawings stand scattered over
 * the window with no grid, and each is sized by its result: the larger
 * the drawing, the better the result. A press on one opens that result
 * as words on the sky. A scroll down leaves the sky: each drawing folds
 * into its star, the stars go to their places on the chart, and the
 * numbers follow under it.
 *
 * A result is a revealed day of the daily challenge or a settled
 * instant trial (sky/results.ts; spec IM1 §24, ruling of 2026-12-07).
 * The two show the same things: the words over the star, and the same
 * opened plate. An instant trial has a small diamond for its star and
 * the words `Instant trial` on its plate. The halo and the label of the
 * best result stand on a day alone: no number here mixes the two modes
 * (spec IM1 §4 and §9).
 *
 * The sky reads revealed days and settled trials alone, so it says
 * nothing of the open day or of a trial that waits for its photo (I7).
 * It draws what the history holds and grades nothing: the line of
 * chance on the chart is the one reference (I2), and the words of an
 * opened result state the number against 50%.
 *
 * React renders the nodes here; sky/engine.ts moves them on each frame
 * and sky/core.ts holds the geometry. A sketch of a day arrives after
 * the history does, so a day is a star first and its drawing grows out
 * of the star.
 */

import {
  ArrowRight,
  CaretDown,
  CaretLeft,
  CaretRight,
  X,
} from "@phosphor-icons/react";
import { Link } from "@tanstack/react-router";
import { useEffect, useMemo, useRef, useState } from "react";

import type { SketchStroke } from "../api/types";
import { ReplayCanvas } from "../sketch/canvas";
import { type Figure, figureOf, SKY_DAYS, seedOf } from "../sky/core";
import { createSky, type Sky } from "../sky/engine";
import type { SkyResult } from "../sky/results";
import { ChanceMeter } from "./chance-meter";
import { type DayNames, useDayNames } from "./day-names";
import {
  formatInstant,
  formatInstantDay,
  ordinal,
  percentBeaten,
} from "./format";

/**
 * The sketch of a result: its strokes, null for a send with no sketch
 * to show, and undefined while it loads.
 */
export type ResultSketch = ReadonlyArray<SketchStroke> | null | undefined;

/** "Nov 20" for a day, and the date of the send for an instant trial. */
function shortOf(result: SkyResult, names: DayNames): string {
  return result.kind === "day"
    ? names.short(result.row.day)
    : formatInstantDay(result.row.received_at);
}

/** "Fri, Nov 20" for a day, "Nov 20, 6:00 PM" for an instant trial. */
function longOf(result: SkyResult, names: DayNames): string {
  return result.kind === "day"
    ? names.long(result.row.day)
    : formatInstant(result.row.received_at);
}

/** The words that name a result for a reader who does not see it. */
function spokenOf(result: SkyResult, names: DayNames): string {
  return result.kind === "day"
    ? longOf(result, names)
    : `Instant trial, ${longOf(result, names)}`;
}

/** The ink of a stroke with no palette color, on the sky. */
const INK = "#dfe5f5";

function pointsOf(points: ReadonlyArray<readonly [number, number]>): string {
  return points.map(([x, y]) => `${x.toFixed(4)},${y.toFixed(4)}`).join(" ");
}

/** The figures of the results, kept so a render does not draw them again. */
function useFigures(
  results: ReadonlyArray<SkyResult>,
  sketchOf: (result: SkyResult) => ResultSketch,
): Array<Figure | null> {
  const kept = useRef(
    new Map<string, { sketch: ResultSketch; figure: Figure | null }>(),
  );
  return results.map((result) => {
    const sketch = sketchOf(result);
    const held = kept.current.get(result.key);
    if (held !== undefined && held.sketch === sketch) {
      return held.figure;
    }
    const figure = sketch && sketch.length > 0 ? figureOf(sketch) : null;
    kept.current.set(result.key, { sketch, figure });
    return figure;
  });
}

export function ResultsSky(props: {
  /** The results of the sky, the newest first (sky/results.ts). */
  results: ReadonlyArray<SkyResult>;
  /** True when the player has more results than the sky holds. */
  more: boolean;
  /** The sketch of a result. */
  sketchOf: (result: SkyResult) => ResultSketch;
  /** The player's name: the same player gets the same sky. */
  player: string;
  /**
   * True when an instant trial has a public page to open. A test
   * season has none (spec IM1 §24).
   */
  trialPages: boolean;
  /** The filter of the results, for the top right corner. */
  filter?: React.ReactNode;
  /** What the sky says with no result to show. */
  empty?: React.ReactNode;
}): React.JSX.Element {
  const names = useDayNames();
  // Oldest first, as the chart runs.
  const shown = useMemo(() => [...props.results].reverse(), [props.results]);
  const figures = useFigures(shown, props.sketchOf);
  const stageRef = useRef<HTMLDivElement | null>(null);
  const skyRef = useRef<Sky | null>(null);
  const [picked, setPicked] = useState<number | null>(null);
  // The best result is a number of the daily challenge: the halo and
  // the label of the chart stand on a day, and no instant trial takes
  // them (spec IM1 §4).
  const best = shown.reduce<SkyResult | undefined>(
    (top, result) =>
      result.kind === "day" && (top === undefined || result.p > top.p)
        ? result
        : top,
    undefined,
  );

  // The engine holds the places of the results. A change of the
  // results is a new sky; a change of a name or of a sketch is not.
  const results = shown.map((result) => `${result.key}:${result.p}`).join(" ");
  // biome-ignore lint/correctness/useExhaustiveDependencies: `results` is the content of `shown`, and the sky is built again for a change of content alone.
  useEffect(() => {
    const stage = stageRef.current;
    if (stage === null) {
      return;
    }
    setPicked(null);
    const sky = createSky(
      stage,
      shown.map((result) => ({ p: result.p })),
      seedOf(props.player),
      { onPick: setPicked },
      { best: best === undefined ? -1 : shown.indexOf(best) },
    );
    skyRef.current = sky;
    return () => {
      sky.dispose();
      skyRef.current = null;
    };
  }, [results, props.player]);

  const drawn = figures.map((figure) => (figure === null ? "0" : "1")).join("");
  // biome-ignore lint/correctness/useExhaustiveDependencies: `drawn` says which days have a drawing; the engine reads the new nodes.
  useEffect(() => {
    skyRef.current?.syncFigures();
  }, [drawn]);

  // biome-ignore lint/correctness/useExhaustiveDependencies: a new sky has no chosen day until this effect tells it.
  useEffect(() => {
    skyRef.current?.setPicked(picked);
  }, [picked, results]);

  const first = shown[0];
  const last = shown[shown.length - 1];
  const middle = shown[Math.floor(shown.length / 2)];
  const { more } = props;
  const open = picked === null ? undefined : shown[picked];
  const sketch = open === undefined ? undefined : props.sketchOf(open);
  // A sky of days alone keeps the words of a day. With an instant
  // trial in it, a star is a result.
  const mixed = shown.some((result) => result.kind === "instant");
  const noun = mixed ? "result" : "day";
  const filter =
    props.filter === undefined ? null : (
      <div className="sky-filter" data-sky="filter">
        {props.filter}
      </div>
    );

  if (shown.length === 0) {
    return (
      <section
        className="sky-space is-empty"
        aria-label="Your results as a sky of your sketches"
      >
        <div className="sky-stage" ref={stageRef}>
          <header className="sky-head">
            <h1 className="h-display">Your results</h1>
          </header>
          <canvas className="sky-field" data-sky="field" />
          <div className="sky-veil" aria-hidden="true" />
          {filter}
          <div className="sky-none">{props.empty}</div>
        </div>
      </section>
    );
  }

  return (
    <section
      className="sky-space"
      aria-label="Your results as a sky of your sketches"
    >
      <div className="sky-stage" ref={stageRef}>
        {/* The title comes first for a reader of the page; the layers of
            the sky take their order from styles/sky.css. */}
        <header className="sky-head">
          <h1 className="h-display">Your results</h1>
          <div className="sky-caps">
            <p data-sky="cap-sky">
              {more
                ? `The sketches of your latest ${SKY_DAYS} ${noun}s, each as its own constellation.`
                : `Each ${noun}'s sketch, as its own constellation.`}{" "}
              The larger the drawing, the better the result.
              {mixed ? " A diamond is an instant trial." : ""}
            </p>
            <p data-sky="cap-chart">
              {more
                ? `Each star is one of your latest ${SKY_DAYS} ${noun}s, newest on the right.`
                : `Each star is one ${noun}, newest on the right.`}{" "}
              A higher star is a better result. The dashed line is 50% — what
              guessing averages.
            </p>
          </div>
        </header>
        {filter}
        {/* The faint stars behind: a picture with nothing to read. */}
        <canvas className="sky-field" data-sky="field" />
        <svg className="sky-lines" aria-hidden="true">
          <polyline className="sky-thread" data-sky="thread" />
          <g className="sky-chance" data-sky="chance">
            <line data-sky="chance-line" />
            <text data-sky="scale-middle">50%</text>
            <text
              className="sky-atlas sky-wide"
              data-sky="chance-word"
              textAnchor="end"
            >
              guessing
            </text>
          </g>
          <g className="sky-frame" data-sky="frame">
            <line data-sky="edge-top" />
            <line data-sky="edge-foot" />
            <text data-sky="scale-top">100%</text>
            <text data-sky="scale-foot">0%</text>
            <text className="sky-atlas" data-sky="date-first">
              {first === undefined ? "" : shortOf(first, names)}
            </text>
            <text
              className="sky-atlas sky-wide"
              data-sky="date-middle"
              textAnchor="middle"
            >
              {/* The middle date needs room between the two end dates. */}
              {middle === undefined || shown.length < 9
                ? ""
                : shortOf(middle, names)}
            </text>
            <text className="sky-atlas" data-sky="date-last" textAnchor="end">
              {last === undefined || shown.length < 2
                ? ""
                : shortOf(last, names)}
            </text>
            <text className="sky-atlas" data-sky="date-best">
              {best === undefined || shown.length < 2
                ? ""
                : `${shortOf(best, names)}, ${percentBeaten(best.p)}%`}
            </text>
          </g>
          <line className="sky-leader" data-sky="leader" />
        </svg>
        <div className="sky-figs" data-sky="figs" aria-hidden="true">
          {shown.map((result, index) => {
            const figure = figures[index];
            if (figure === null || figure === undefined) {
              return null;
            }
            return (
              <svg
                key={result.key}
                className="sky-fig"
                viewBox="0 0 1 1"
                aria-hidden="true"
                data-sky-fig=""
                data-index={index}
                data-ax={figure.anchor[0]}
                data-ay={figure.anchor[1]}
              >
                {figure.lines.map((line, lineIndex) => (
                  <polyline
                    // biome-ignore lint/suspicious/noArrayIndexKey: the strokes of a stored sketch keep their order.
                    key={lineIndex}
                    points={pointsOf(line.points)}
                    stroke={line.color ?? INK}
                  />
                ))}
                {/* The first star is the result's own button, over the drawing. */}
                {figure.dots.slice(1).map(([x, y]) => (
                  <circle key={`${x}:${y}`} cx={x} cy={y} />
                ))}
              </svg>
            );
          })}
        </div>
        <span className="sky-label" data-sky="label" aria-hidden="true" />
        {/* biome-ignore lint/a11y/useSemanticElements: a fieldset draws a box, and nothing here has one. */}
        <div
          className="sky-stars"
          data-sky="stars"
          role="group"
          aria-label={`Your ${noun}s, the oldest first`}
        >
          {shown.map((result, index) => (
            <button
              key={result.key}
              type="button"
              className={
                result.kind === "instant"
                  ? "sky-star is-instant"
                  : result === best
                    ? "sky-star is-best"
                    : "sky-star"
              }
              data-sky-star=""
              data-index={index}
              data-kind={result.kind}
              // The same words for the two modes: the date, and the
              // result. An instant trial adds its time.
              data-hover={`${result.kind === "day" ? shortOf(result, names) : longOf(result, names)} · ${percentBeaten(result.p)}%`}
              aria-label={`${spokenOf(result, names)}: ${percentBeaten(result.p)} percent`}
              aria-pressed={picked === index}
            >
              <span className="sky-star-dot" />
            </button>
          ))}
        </div>
        <div className="sky-scrim" aria-hidden="true" />
        <div className="sky-veil" aria-hidden="true" />
        {/* The opened result, said one time for a reader who does not see it. */}
        <p className="visually-hidden" role="status">
          {open === undefined
            ? ""
            : `${spokenOf(open, names)}: you beat ${percentBeaten(open.p)}% of the photos.`}
        </p>
        <div className="sky-dock">
          <aside
            className="sky-plate"
            data-sky="plate"
            aria-label={`The chosen ${noun}`}
          >
            {open === undefined || picked === null ? null : (
              <>
                <div className="sky-plate-top">
                  <p className="eyebrow">
                    {open.kind === "instant" ? (
                      <span className="sky-kind">Instant trial</span>
                    ) : null}
                    <time
                      dateTime={
                        open.kind === "day"
                          ? open.row.day
                          : open.row.received_at
                      }
                    >
                      {longOf(open, names)}
                    </time>
                    <span className="sky-code">{open.row.trial_code}</span>
                  </p>
                  <button
                    type="button"
                    className="btn btn-icon"
                    aria-label={
                      open.kind === "day"
                        ? "Close this day"
                        : "Close this trial"
                    }
                    onClick={() => setPicked(null)}
                  >
                    <X size={18} aria-hidden="true" />
                  </button>
                </div>
                <p className="sky-plate-lead">
                  You beat <strong>{percentBeaten(open.p)}%</strong> of the
                  photos
                </p>
                <ChanceMeter p={open.p} />
                <div className="sky-plate-row">
                  <div className="picture-frame is-sketch sky-plate-sketch">
                    {sketch === undefined ? null : sketch === null ||
                      sketch.length === 0 ? (
                      <p className="small picture-empty">
                        {open.kind === "day"
                          ? "No sketch this day."
                          : "No sketch in this trial."}
                      </p>
                    ) : (
                      <ReplayCanvas strokes={sketch} />
                    )}
                  </div>
                  <div className="sky-plate-side">
                    <p className="muted">
                      {open.kind === "day"
                        ? `${ordinal(open.row.target_rank)} of ${open.row.decoy_count + 1}`
                        : `${ordinal(open.row.trial.target_rank)} of ${open.row.trial.decoy_count + 1}`}{" "}
                      photos
                    </p>
                    {open.kind === "day" ? (
                      <Link
                        to="/reveal"
                        search={{ day: open.row.day }}
                        className="foot-link"
                      >
                        Photo and details
                        <ArrowRight size={18} aria-hidden="true" />
                      </Link>
                    ) : props.trialPages ? (
                      <Link
                        to="/t/$date/$trialId"
                        params={{
                          date: open.row.date,
                          trialId: open.row.trial_id,
                        }}
                        className="foot-link"
                      >
                        Photo and details
                        <ArrowRight size={18} aria-hidden="true" />
                      </Link>
                    ) : null}
                  </div>
                </div>
                <div className="sky-plate-steps">
                  <button
                    type="button"
                    className="btn btn-icon"
                    aria-label={`The ${noun} before`}
                    disabled={picked === 0}
                    onClick={() => setPicked(picked - 1)}
                  >
                    <CaretLeft size={18} aria-hidden="true" />
                  </button>
                  <button
                    type="button"
                    className="btn btn-icon"
                    aria-label={`The ${noun} after`}
                    disabled={picked === shown.length - 1}
                    onClick={() => setPicked(picked + 1)}
                  >
                    <CaretRight size={18} aria-hidden="true" />
                  </button>
                  <span className="subtle tiny">
                    {mixed ? "Result" : "Day"} {picked + 1} of {shown.length}
                  </span>
                </div>
              </>
            )}
          </aside>
        </div>
        <p className="sky-cue" data-sky="cue">
          <span>Press a sketch to open its {noun}</span>
          <span>Scroll down for the numbers</span>
          <CaretDown size={18} aria-hidden="true" />
        </p>
      </div>
    </section>
  );
}
