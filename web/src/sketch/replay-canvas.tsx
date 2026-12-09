/**
 * The replay of a stored sketch on the page (spec SS1 §6.1): the
 * strokes draw themselves in the sequence of the record. The timeline
 * and the drawing are the pure functions of sketch/replay. This file
 * is the shell: the canvas, the frames of the browser, and its clock.
 *
 * A reader who asks for less movement gets the finished sketch, and
 * the replay starts on the control alone.
 */

import { useEffect, useMemo, useRef } from "react";

import type { CssSize } from "./canvas";
import { sizeBackingStore } from "./canvas";
import { STROKE_WIDTH_PX, strokeWidthFor } from "./core";
import type { ReplayStroke, ReplayTimeline } from "./replay";
import { drawReplayStrokes, replayTimeline, strokesAt } from "./replay";

const INK = "#eceff4";
const REDUCED_MOTION = "(prefers-reduced-motion: reduce)";

function reducedMotion(): boolean {
  return window.matchMedia?.(REDUCED_MOTION).matches === true;
}

export function AnimatedReplay(props: {
  strokes: ReadonlyArray<ReplayStroke>;
  /**
   * The count of the plays that the reader asked for. A higher count
   * starts the replay again. Zero is the first show: it plays, or it
   * shows the finished sketch to a reader who asked for less movement.
   */
  play: number;
  /** Told when a replay starts and when it ends. */
  onPlaying?: (playing: boolean) => void;
  /**
   * What the picture is, for a reader who cannot see it. A replay
   * with no label is an ornament: its screen names the sketch.
   */
  label?: string;
  /**
   * The line of the sketch. A panel of the app keeps the line of the
   * drawing canvas, STROKE_WIDTH_PX at each size. A page that a share
   * link opens gives `share`: the line has the same part of the side
   * as in the scorer's render (strokeWidthFor).
   */
  line?: "screen" | "share";
}): React.JSX.Element {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const strokesRef = useRef(props.strokes);
  strokesRef.current = props.strokes;
  const timeline = useMemo(
    () => replayTimeline(props.strokes),
    [props.strokes],
  );
  const timelineRef = useRef(timeline);
  timelineRef.current = timeline;
  const onPlayingRef = useRef(props.onPlaying);
  onPlayingRef.current = props.onPlaying;
  const shareLineRef = useRef(props.line === "share");
  shareLineRef.current = props.line === "share";
  // The time of the replay that the canvas shows: the end when no
  // replay is in progress, thus a resize draws the finished sketch.
  const shownRef = useRef(Number.POSITIVE_INFINITY);
  const sizeRef = useRef<CssSize>({ width: 0, height: 0 });

  // The canvas follows the size of its box, and keeps what it shows.
  useEffect(() => {
    const container = containerRef.current;
    const canvas = canvasRef.current;
    if (container === null || canvas === null) {
      return;
    }
    const observer = new ResizeObserver((entries) => {
      const entry = entries[0] ?? null;
      const rect = entry?.contentRect;
      sizeRef.current = {
        width: rect?.width ?? container.clientWidth,
        height: rect?.height ?? container.clientHeight,
      };
      const context = sizeBackingStore(canvas, entry, sizeRef.current);
      if (context !== null) {
        drawAt(
          context,
          strokesRef.current,
          timelineRef.current,
          sizeRef.current,
          shownRef.current,
          shareLineRef.current,
        );
      }
    });
    observer.observe(container);
    return () => observer.disconnect();
  }, []);

  // One play of the timeline, from the first point to the full sketch.
  // A play starts on the count alone: the strokes and the timeline are
  // read from their refs, so new strokes do not start a play.
  useEffect(() => {
    const canvas = canvasRef.current;
    const context = canvas?.getContext("2d") ?? null;
    if (context === null) {
      return;
    }
    const strokes = strokesRef.current;
    const timeline = timelineRef.current;
    const show = (t: number) => {
      shownRef.current = t;
      drawAt(
        context,
        strokes,
        timeline,
        sizeRef.current,
        t,
        shareLineRef.current,
      );
    };
    if (timeline.totalMs === 0 || (props.play === 0 && reducedMotion())) {
      show(Number.POSITIVE_INFINITY);
      return;
    }
    let frame = 0;
    let start: number | null = null;
    let done = false;
    let inFrame = false;
    const finish = () => {
      done = true;
      show(Number.POSITIVE_INFINITY);
      onPlayingRef.current?.(false);
    };
    const tick = () => {
      if (done) {
        return;
      }
      if (inFrame) {
        // A frame source that does not wait gives no time to play in:
        // show the finished sketch.
        finish();
        return;
      }
      inFrame = true;
      const now = performance.now();
      start ??= now;
      const t = now - start;
      if (t >= timeline.totalMs) {
        finish();
      } else {
        show(t);
        frame = requestAnimationFrame(tick);
      }
      inFrame = false;
    };
    onPlayingRef.current?.(true);
    frame = requestAnimationFrame(tick);
    return () => {
      // A replay that the reader cut short does not report its end:
      // the next one reports its own start.
      done = true;
      cancelAnimationFrame?.(frame);
      shownRef.current = Number.POSITIVE_INFINITY;
    };
  }, [props.play]);

  return (
    <div
      ref={containerRef}
      // The screen can give the ground an edge (styles/play.css).
      className="replay-ground"
      // A picture with a name, or an ornament with none.
      {...(props.label === undefined
        ? {}
        : { role: "img", "aria-label": props.label })}
      style={{
        aspectRatio: "1 / 1",
        width: "100%",
        background: "var(--canvas, #1f2430)",
        borderRadius: 2,
        overflow: "hidden",
      }}
    >
      <canvas
        ref={canvasRef}
        style={{ width: "100%", height: "100%", display: "block" }}
      />
    </div>
  );
}

function drawAt(
  context: CanvasRenderingContext2D,
  strokes: ReadonlyArray<ReplayStroke>,
  timeline: ReplayTimeline,
  size: CssSize,
  t: number,
  shareLine: boolean,
): void {
  context.clearRect(0, 0, size.width, size.height);
  drawReplayStrokes(
    context,
    strokesAt(strokes, timeline, t),
    size.width,
    size.height,
    shareLine ? strokeWidthFor(size.width) : STROKE_WIDTH_PX,
    INK,
  );
}
