import { describe, expect, it } from "vitest";

import type { ReplayContext, ReplayStroke } from "../../src/sketch/replay";
import {
  drawReplayStrokes,
  REPLAY_PACING,
  replayTimeline,
  strokesAt,
} from "../../src/sketch/replay";

const LINE: ReplayStroke = {
  points: [
    [0.1, 0.5],
    [0.5, 0.5],
    [0.9, 0.5],
  ],
};
const SHORT: ReplayStroke = {
  points: [
    [0.2, 0.2],
    [0.2, 0.3],
  ],
  color: "#bf616a",
};
const DOT: ReplayStroke = {
  points: [
    [0.7, 0.7],
    [0.7, 0.7],
  ],
};

/** A sketch long enough that the generated replay goes over the cap. */
function longSketch(strokes: number): ReplayStroke[] {
  return Array.from({ length: strokes }, (_, index) => ({
    points: [
      [0.05, (index + 1) / (strokes + 1)],
      [0.95, (index + 1) / (strokes + 1)],
    ] as Array<[number, number]>,
  }));
}

describe("the timeline of a replay (spec SS1 §6.1)", () => {
  it("plays the strokes in the sequence of the record, with no step back", () => {
    const timeline = replayTimeline([LINE, SHORT, DOT]);
    const flat = timeline.times.flat();
    for (let index = 1; index < flat.length; index += 1) {
      expect(flat[index]).toBeGreaterThanOrEqual(flat[index - 1] as number);
    }
    // A stroke starts after the stroke before it has ended.
    const [first, second, third] = timeline.times;
    expect(second?.[0]).toBeGreaterThan(first?.[first.length - 1] as number);
    expect(third?.[0]).toBeGreaterThan(second?.[second.length - 1] as number);
    expect(flat[flat.length - 1]).toBeLessThanOrEqual(timeline.totalMs);
  });

  it("moves the pen at one speed along a stroke", () => {
    const [times] = replayTimeline([LINE]).times;
    // The middle point is at half the length, thus at half the time.
    const [start, middle, end] = times as number[];
    expect((middle as number) - (start as number)).toBeCloseTo(
      (end as number) - (middle as number),
      8,
    );
  });

  it("slows a short sketch to the shortest replay", () => {
    const timeline = replayTimeline([SHORT]);
    expect(timeline.totalMs).toBe(REPLAY_PACING.minTotalMs);
    const [times] = timeline.times;
    expect(times?.[times.length - 1]).toBeCloseTo(REPLAY_PACING.minTotalMs, 8);
  });

  it("speeds a long sketch up to the longest replay", () => {
    const strokes = longSketch(40);
    const timeline = replayTimeline(strokes);
    expect(timeline.totalMs).toBe(REPLAY_PACING.maxTotalMs);
    const flat = timeline.times.flat();
    expect(flat[flat.length - 1]).toBeCloseTo(REPLAY_PACING.maxTotalMs, 6);
  });

  it("keeps a sketch between the two limits at its own length", () => {
    // Three strokes of 0.9 of a side each: 600 ms each at the pen
    // speed, and two pauses.
    const timeline = replayTimeline(longSketch(3));
    const natural =
      3 * (0.9 / REPLAY_PACING.penSpeed) * 1000 + 2 * REPLAY_PACING.gapMs;
    expect(timeline.totalMs).toBeCloseTo(natural, 6);
    expect(timeline.totalMs).toBeGreaterThan(REPLAY_PACING.minTotalMs);
    expect(timeline.totalMs).toBeLessThan(REPLAY_PACING.maxTotalMs);
  });

  it("gives a dot a step of its own", () => {
    const timeline = replayTimeline([DOT, LINE]);
    const [dot, line] = timeline.times;
    expect(line?.[0]).toBeGreaterThan(dot?.[0] as number);
  });

  it("has no length for a sketch with no stroke", () => {
    expect(replayTimeline([])).toEqual({ times: [], totalMs: 0 });
    expect(strokesAt([], replayTimeline([]), 0)).toEqual([]);
  });

  it("is the same for the same strokes", () => {
    expect(replayTimeline([LINE, SHORT])).toEqual(
      replayTimeline([LINE, SHORT]),
    );
  });
});

describe("a recorded time for each point", () => {
  // The hand was slow on the first half of the line, and fast on the
  // second. It then stopped for a minute before the second stroke.
  const timed: ReplayStroke[] = [
    {
      points: [
        [0.1, 0.5, 1000],
        [0.5, 0.5, 1900],
        [0.9, 0.5, 2000],
      ],
    },
    {
      points: [
        [0.2, 0.2, 62_000],
        [0.2, 0.3, 62_500],
      ],
    },
  ];

  it("keeps the pace of the hand inside a stroke", () => {
    const [times] = replayTimeline(timed).times;
    const [start, middle, end] = times as number[];
    const slow = (middle as number) - (start as number);
    const fast = (end as number) - (middle as number);
    expect(slow / fast).toBeCloseTo(9, 6);
  });

  it("cuts a long pause to the pause of a replay", () => {
    const timeline = replayTimeline(timed);
    // 1000 ms of the first stroke, the capped pause, 500 ms of the
    // second: the minute is gone.
    expect(timeline.totalMs).toBeCloseTo(1000 + REPLAY_PACING.gapMs + 500, 6);
    const [first, second] = timeline.times;
    expect((second?.[0] as number) - (first?.[2] as number)).toBeCloseTo(
      REPLAY_PACING.gapMs,
      6,
    );
  });

  it("generates the pace when one point has no time", () => {
    const part: ReplayStroke[] = [
      {
        points: [
          [0.1, 0.5, 1000],
          [0.5, 0.5],
          [0.9, 0.5, 2000],
        ],
      },
    ];
    expect(replayTimeline(part)).toEqual(replayTimeline([LINE]));
  });

  it("generates the pace when a time goes back", () => {
    const back: ReplayStroke[] = [
      {
        points: [
          [0.1, 0.5, 2000],
          [0.5, 0.5, 1500],
          [0.9, 0.5, 2500],
        ],
      },
    ];
    expect(replayTimeline(back)).toEqual(replayTimeline([LINE]));
  });
});

describe("the sketch at one time of the replay", () => {
  const strokes = [LINE, SHORT];
  const timeline = replayTimeline(strokes);

  it("shows the first point as the pen comes down", () => {
    expect(strokesAt(strokes, timeline, 0)).toEqual([{ points: [[0.1, 0.5]] }]);
  });

  it("puts the pen on the line between two points", () => {
    const [times] = timeline.times;
    const quarter = ((times?.[0] as number) + (times?.[1] as number)) / 2;
    const [visible] = strokesAt(strokes, timeline, quarter);
    expect(visible?.points).toHaveLength(2);
    expect(visible?.points[1]?.[0]).toBeCloseTo(0.3, 8);
    expect(visible?.points[1]?.[1]).toBeCloseTo(0.5, 8);
  });

  it("does not show a stroke before it starts", () => {
    const [first, second] = timeline.times;
    const between = ((first?.[2] as number) + (second?.[0] as number)) / 2;
    const visible = strokesAt(strokes, timeline, between);
    expect(visible).toEqual([{ points: LINE.points }]);
  });

  it("shows the full sketch at the end, with the color of each stroke", () => {
    const full = [
      { points: LINE.points },
      { points: SHORT.points, color: "#bf616a" },
    ];
    expect(strokesAt(strokes, timeline, timeline.totalMs)).toEqual(full);
    expect(strokesAt(strokes, timeline, timeline.totalMs + 5000)).toEqual(full);
  });

  it("drops the time of a point from what it shows", () => {
    const timed: ReplayStroke[] = [
      {
        points: [
          [0.1, 0.5, 0],
          [0.9, 0.5, 400],
        ],
      },
    ];
    const visible = strokesAt(timed, replayTimeline(timed), 1e9);
    expect(visible).toEqual([
      {
        points: [
          [0.1, 0.5],
          [0.9, 0.5],
        ],
      },
    ]);
  });

  it("only adds to what shows as the time goes on", () => {
    let shown = 0;
    for (let t = 0; t <= timeline.totalMs; t += timeline.totalMs / 50) {
      const count = strokesAt(strokes, timeline, t).reduce(
        (sum, stroke) => sum + stroke.points.length,
        0,
      );
      expect(count).toBeGreaterThanOrEqual(shown);
      shown = count;
    }
  });
});

describe("the drawing of a replay frame", () => {
  function recorder(): {
    context: ReplayContext;
    calls: Array<[string, ...number[]]>;
    strokes: Array<{ color: string; width: number }>;
  } {
    const calls: Array<[string, ...number[]]> = [];
    const strokes: Array<{ color: string; width: number }> = [];
    const context = {
      strokeStyle: "",
      lineWidth: 0,
      lineCap: "butt",
      lineJoin: "miter",
      beginPath: () => calls.push(["beginPath"]),
      moveTo: (x: number, y: number) => calls.push(["moveTo", x, y]),
      lineTo: (x: number, y: number) => calls.push(["lineTo", x, y]),
      stroke(this: { strokeStyle: string; lineWidth: number }) {
        strokes.push({ color: this.strokeStyle, width: this.lineWidth });
      },
    } as unknown as ReplayContext;
    return { context, calls, strokes };
  }

  it("draws each stroke at the size of the box, with its color", () => {
    const { context, calls, strokes } = recorder();
    drawReplayStrokes(
      context,
      [
        { points: LINE.points as never },
        { points: SHORT.points as never, color: "#bf616a" },
      ],
      200,
      100,
      2.5,
      "#eceff4",
    );
    expect(calls[1]).toEqual(["moveTo", 20, 50]);
    expect(calls[3]).toEqual(["lineTo", 180, 50]);
    expect(strokes).toEqual([
      { color: "#eceff4", width: 2.5 },
      { color: "#bf616a", width: 2.5 },
    ]);
    expect(context.lineCap).toBe("round");
    expect(context.lineJoin).toBe("round");
  });

  it("draws one point as a dot", () => {
    const { context, calls } = recorder();
    drawReplayStrokes(context, [{ points: [[0.5, 0.5]] }], 100, 100, 3, "#fff");
    expect(calls).toEqual([
      ["beginPath"],
      ["moveTo", 50, 50],
      ["lineTo", 50, 50],
    ]);
  });
});
