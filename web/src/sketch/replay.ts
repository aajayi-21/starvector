/**
 * The replay of a sketch (spec SS1 §6.1): a pure timeline of the
 * strokes, and the part of each stroke that shows at one time. No DOM,
 * no clock, and no RNG: the caller gives the time.
 *
 * A stored stroke has no time today, so the timeline is generated: the
 * pen moves at one speed along each stroke, in the sequence of the
 * record, with a short pause between strokes. A point can hold a time
 * as its third number (the wire format has that slot, architecture
 * §8). When each point of the sketch has one, the timeline keeps the
 * pace of the hand and cuts the long pauses.
 */

/** One point: x and y from 0 to 1, and a time in milliseconds or none. */
export type ReplayPoint = readonly [number, number, number?];

export interface ReplayStroke {
  points: ReadonlyArray<ReplayPoint>;
  color?: string | undefined;
}

/** The pace of a replay. Each time is in milliseconds. */
export interface ReplayPacing {
  /** The pen speed of a generated replay, in sides of the canvas a second. */
  penSpeed: number;
  /** The shortest time a stroke takes: a dot still shows as a step. */
  minStrokeMs: number;
  /** The pause between two strokes, and the cap of a recorded pause. */
  gapMs: number;
  /** The shortest full replay: a short sketch is slowed to this. */
  minTotalMs: number;
  /** The longest full replay: a long sketch is sped up to this. */
  maxTotalMs: number;
}

/**
 * The pace of the replay (spec SS1 §6.1, owner ruling 2026-12-06). A
 * sketch of a few lines takes a second and a half. A dense sketch
 * takes six seconds and no more, so a saved file stays small.
 */
export const REPLAY_PACING: ReplayPacing = {
  penSpeed: 1.5,
  minStrokeMs: 80,
  gapMs: 150,
  minTotalMs: 1500,
  maxTotalMs: 6000,
};

export interface ReplayTimeline {
  /** For each stroke, the time of each of its points: it does not go down. */
  times: ReadonlyArray<ReadonlyArray<number>>;
  /** The time at which the full sketch shows. */
  totalMs: number;
}

/** The part of one stroke that shows at one time. */
export interface VisibleStroke {
  points: ReadonlyArray<readonly [number, number]>;
  color?: string | undefined;
}

function hasTimes(strokes: ReadonlyArray<ReplayStroke>): boolean {
  let any = false;
  for (const stroke of strokes) {
    let last = Number.NEGATIVE_INFINITY;
    for (const point of stroke.points) {
      const time = point[2];
      // A time that goes back is not a time of the hand: no part of
      // the sketch is replayed from a record that is half usable.
      if (typeof time !== "number" || !Number.isFinite(time) || time < last) {
        return false;
      }
      last = time;
      any = true;
    }
  }
  return any;
}

/** The time of each point of one stroke from its start, at one pen speed. */
function generatedOffsets(
  stroke: ReplayStroke,
  pacing: ReplayPacing,
): number[] {
  const lengths: number[] = [0];
  for (let index = 1; index < stroke.points.length; index += 1) {
    const a = stroke.points[index - 1] as ReplayPoint;
    const b = stroke.points[index] as ReplayPoint;
    const before = lengths[index - 1] as number;
    lengths.push(before + Math.hypot(b[0] - a[0], b[1] - a[1]));
  }
  const length = lengths[lengths.length - 1] ?? 0;
  const duration = Math.max(
    (length / pacing.penSpeed) * 1000,
    pacing.minStrokeMs,
  );
  // A stroke with no length is a dot: each point shows at its start.
  return lengths.map((at) => (length === 0 ? 0 : (at / length) * duration));
}

/** The time of each point of one stroke from its start, as recorded. */
function recordedOffsets(stroke: ReplayStroke): number[] {
  const first = stroke.points[0]?.[2] ?? 0;
  return stroke.points.map((point) => (point[2] ?? first) - first);
}

/**
 * The timeline of a sketch. The strokes play in the sequence of the
 * record. The full replay takes from `minTotalMs` to `maxTotalMs`: a
 * shorter or a longer one is scaled, strokes and pauses the same. A
 * sketch with no point has a timeline of zero length.
 */
export function replayTimeline(
  strokes: ReadonlyArray<ReplayStroke>,
  pacing: ReplayPacing = REPLAY_PACING,
): ReplayTimeline {
  const recorded = hasTimes(strokes);
  const times: number[][] = [];
  let cursor = 0;
  let lastEnd: number | null = null;
  for (const stroke of strokes) {
    if (stroke.points.length === 0) {
      times.push([]);
      continue;
    }
    const offsets = recorded
      ? recordedOffsets(stroke)
      : generatedOffsets(stroke, pacing);
    const span = Math.max(
      offsets[offsets.length - 1] ?? 0,
      recorded ? 0 : pacing.minStrokeMs,
    );
    if (lastEnd !== null) {
      // A recorded pause plays at its own length, up to the cap: the
      // time a player took to think is not part of the replay.
      const start = stroke.points[0]?.[2];
      const pause =
        recorded && typeof start === "number"
          ? Math.min(Math.max(start - lastEnd, 0), pacing.gapMs)
          : pacing.gapMs;
      cursor += pause;
    }
    times.push(offsets.map((offset) => cursor + offset));
    cursor += span;
    if (recorded) {
      lastEnd = stroke.points[stroke.points.length - 1]?.[2] ?? null;
    } else {
      lastEnd = cursor;
    }
  }
  if (cursor === 0) {
    return { times, totalMs: 0 };
  }
  const totalMs = Math.min(
    Math.max(cursor, pacing.minTotalMs),
    pacing.maxTotalMs,
  );
  const scale = totalMs / cursor;
  return {
    times: times.map((stroke) => stroke.map((time) => time * scale)),
    totalMs,
  };
}

/**
 * The sketch as it shows at time `t` of its timeline: each stroke that
 * has started, up to the place of the pen. The place of the pen
 * between two points is on the line between them. At `totalMs` and
 * after it the answer is the full sketch. A stroke that has not
 * started is not in the answer.
 */
export function strokesAt(
  strokes: ReadonlyArray<ReplayStroke>,
  timeline: ReplayTimeline,
  t: number,
): VisibleStroke[] {
  const visible: VisibleStroke[] = [];
  strokes.forEach((stroke, strokeIndex) => {
    const times = timeline.times[strokeIndex] ?? [];
    const first = times[0];
    if (first === undefined || (t < first && t < timeline.totalMs)) {
      return;
    }
    const points: Array<readonly [number, number]> = [];
    for (let index = 0; index < stroke.points.length; index += 1) {
      const point = stroke.points[index] as ReplayPoint;
      const at = times[index] ?? first;
      if (at <= t || t >= timeline.totalMs) {
        points.push([point[0], point[1]]);
        continue;
      }
      // The pen is between the point before and this one.
      const before = stroke.points[index - 1];
      const beforeAt = times[index - 1];
      if (before !== undefined && beforeAt !== undefined && t > beforeAt) {
        const share = (t - beforeAt) / (at - beforeAt);
        points.push([
          before[0] + share * (point[0] - before[0]),
          before[1] + share * (point[1] - before[1]),
        ]);
      }
      break;
    }
    visible.push(
      stroke.color === undefined ? { points } : { points, color: stroke.color },
    );
  });
  return visible;
}

/** The context calls that the drawing of a replay frame uses. */
export type ReplayContext = Pick<
  CanvasRenderingContext2D,
  | "strokeStyle"
  | "lineWidth"
  | "lineCap"
  | "lineJoin"
  | "beginPath"
  | "moveTo"
  | "lineTo"
  | "stroke"
>;

/**
 * Draw the strokes of one replay frame in a box of `width` by `height`
 * units of the context, with one line width. A part of one point is a
 * dot: the pen has come down and has not moved. The caller clears or
 * fills the ground first.
 */
export function drawReplayStrokes(
  context: ReplayContext,
  strokes: ReadonlyArray<VisibleStroke>,
  width: number,
  height: number,
  lineWidth: number,
  ink: string,
): void {
  context.lineWidth = lineWidth;
  context.lineCap = "round";
  context.lineJoin = "round";
  for (const stroke of strokes) {
    const first = stroke.points[0];
    if (first === undefined) {
      continue;
    }
    context.strokeStyle = stroke.color ?? ink;
    context.beginPath();
    context.moveTo(first[0] * width, first[1] * height);
    if (stroke.points.length === 1) {
      // A line to itself draws the round end.
      context.lineTo(first[0] * width, first[1] * height);
    }
    for (let index = 1; index < stroke.points.length; index += 1) {
      const point = stroke.points[index] as readonly [number, number];
      context.lineTo(point[0] * width, point[1] * height);
    }
    context.stroke();
  }
}
