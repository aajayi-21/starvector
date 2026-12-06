/**
 * The replay of a sketch as a file (spec SS1 §6.1): a GIF or a video,
 * made on this device from the strokes. Nothing goes to a server. The
 * file shows the sketch and nothing more: no score, no code, and no
 * word of the send (I7, spec SS1 §6).
 *
 * The frames come from the pure timeline of sketch/replay. The GIF
 * encoder is `gifenc`, loaded at the first export and not before, so
 * a player who saves no replay does not download it. The video is
 * recorded by the browser from a canvas that is not on the page.
 */

import type { GifPalette } from "gifenc";

import { strokeWidthFor } from "../sketch/core";
import type { ReplayStroke } from "../sketch/replay";
import { drawReplayStrokes, replayTimeline, strokesAt } from "../sketch/replay";

/** The frames each second of a saved replay (spec SS1 §6.1). */
export const EXPORT_FPS = 20;
/** How long the finished sketch stays at the end of a saved replay. */
export const HOLD_MS = 1200;
/** The side of the GIF: a file a chat takes with no wait. */
export const GIF_SIDE = 540;
/** The side of the video. */
export const VIDEO_SIDE = 720;

/** The ground and the ink of a shared sketch (share/draw.ts). */
const GROUND = "#1f2430";
const INK = "#eceff4";

/** The steps between the ground and one line color in the GIF palette. */
const RAMP = 16;

export type ReplayFormat = "gif" | "video";

/** The times of the frames of a saved replay, the last one at the end. */
export function frameTimes(
  totalMs: number,
  fps: number = EXPORT_FPS,
): number[] {
  const step = 1000 / fps;
  const times: number[] = [];
  for (let t = 0; t < totalMs; t += step) {
    times.push(t);
  }
  times.push(totalMs);
  return times;
}

function rgbOf(color: string): [number, number, number] {
  return [
    Number.parseInt(color.slice(1, 3), 16),
    Number.parseInt(color.slice(3, 5), 16),
    Number.parseInt(color.slice(5, 7), 16),
  ];
}

/**
 * The color table of the GIF: the ground, and for each line color a
 * ramp from the ground to it. The edge of a line is a mix of the two,
 * so the ramp keeps the edge smooth. A sketch has nine line colors at
 * the most (the ink and the palette), thus the table stays below the
 * 256 entries of the format.
 */
export function gifPalette(strokes: ReadonlyArray<ReplayStroke>): GifPalette {
  const ground = rgbOf(GROUND);
  const colors = new Set<string>();
  for (const stroke of strokes) {
    colors.add(stroke.color ?? INK);
  }
  const palette: GifPalette = [ground];
  for (const color of colors) {
    const line = rgbOf(color);
    for (let step = 1; step <= RAMP; step += 1) {
      const share = step / RAMP;
      palette.push(
        ground.map((value, channel) =>
          Math.round(value + share * ((line[channel] as number) - value)),
        ),
      );
    }
  }
  if (palette.length > 256) {
    throw new Error(
      `a GIF holds 256 colors, and the sketch has ${colors.size}`,
    );
  }
  return palette;
}

export interface GifFrame {
  /** RGBA pixels, `side * side * 4` bytes. */
  rgba: Uint8Array | Uint8ClampedArray;
  /** How long the frame shows, in milliseconds. */
  delayMs: number;
}

/**
 * The bytes of a GIF that plays its frames with no end. Each frame is
 * a full square of `side` pixels, mapped to the one color table. The
 * frames are read one at a time, so a caller that makes each frame as
 * it is asked for holds one frame of pixels and no more.
 */
export async function encodeGif(
  frames: Iterable<GifFrame> | AsyncIterable<GifFrame>,
  side: number,
  palette: GifPalette,
): Promise<Uint8Array> {
  const { GIFEncoder, applyPalette } = await import("gifenc");
  const gif = GIFEncoder();
  let first = true;
  for await (const frame of frames) {
    if (frame.rgba.length !== side * side * 4) {
      throw new Error(
        `a frame of ${frame.rgba.length} bytes is not ${side} by ${side} pixels`,
      );
    }
    const index = applyPalette(frame.rgba, palette);
    gif.writeFrame(
      index,
      side,
      side,
      first
        ? { palette, delay: frame.delayMs, repeat: 0 }
        : { delay: frame.delayMs },
    );
    first = false;
  }
  if (first) {
    throw new Error("a GIF with no frame");
  }
  gif.finish();
  return gif.bytes();
}

function exportCanvas(side: number): {
  canvas: HTMLCanvasElement;
  context: CanvasRenderingContext2D;
} {
  const canvas = document.createElement("canvas");
  canvas.width = side;
  canvas.height = side;
  const context = canvas.getContext("2d", { willReadFrequently: true });
  if (context === null) {
    throw new Error("this browser gives no 2D canvas");
  }
  return { canvas, context };
}

/** One frame of the replay on the full canvas: the ground, then the lines. */
function drawFrame(
  context: CanvasRenderingContext2D,
  strokes: ReadonlyArray<ReplayStroke>,
  timeline: ReturnType<typeof replayTimeline>,
  side: number,
  t: number,
): void {
  context.fillStyle = GROUND;
  context.fillRect(0, 0, side, side);
  // The line of a shared sketch (spec SS1 D7): the share of the side
  // that the scorer's render has.
  drawReplayStrokes(
    context,
    strokesAt(strokes, timeline, t),
    side,
    side,
    strokeWidthFor(side),
    INK,
  );
}

/** Give the page a turn, so a long export does not hold the screen. */
function pause(): Promise<void> {
  return new Promise((resolve) => window.setTimeout(resolve, 0));
}

/** The replay of a sketch as a GIF. */
export async function renderReplayGif(
  strokes: ReadonlyArray<ReplayStroke>,
): Promise<Blob> {
  const timeline = replayTimeline(strokes);
  if (timeline.totalMs === 0) {
    throw new Error("a sketch with no stroke has no replay");
  }
  const { context } = exportCanvas(GIF_SIDE);
  const times = frameTimes(timeline.totalMs);
  const step = 1000 / EXPORT_FPS;
  // Each frame is drawn when the encoder asks for it: a replay of six
  // seconds is 120 frames of more than a megabyte each.
  async function* frames(): AsyncGenerator<GifFrame> {
    for (let index = 0; index < times.length; index += 1) {
      drawFrame(context, strokes, timeline, GIF_SIDE, times[index] as number);
      yield {
        rgba: context.getImageData(0, 0, GIF_SIDE, GIF_SIDE).data,
        delayMs: index === times.length - 1 ? HOLD_MS : step,
      };
      if (index % 10 === 9) {
        await pause();
      }
    }
  }
  const bytes = await encodeGif(frames(), GIF_SIDE, gifPalette(strokes));
  return new Blob([bytes as BlobPart], { type: "image/gif" });
}

/** The video types to try, in sequence: MP4 plays in the most places. */
const VIDEO_TYPES = [
  "video/mp4;codecs=avc1.42E01E",
  "video/mp4",
  "video/webm;codecs=vp9",
  "video/webm;codecs=vp8",
  "video/webm",
] as const;

/**
 * The video type that this browser can record, or null when it can
 * record none. A browser with null shows no video control.
 */
export function videoType(): string | null {
  if (
    typeof MediaRecorder === "undefined" ||
    typeof HTMLCanvasElement.prototype.captureStream !== "function"
  ) {
    return null;
  }
  return (
    VIDEO_TYPES.find((type) => MediaRecorder.isTypeSupported(type)) ?? null
  );
}

/**
 * The replay of a sketch as a video. The browser records the canvas
 * while the replay plays, so the export takes the time of the replay
 * and of the hold at its end.
 */
export async function renderReplayVideo(
  strokes: ReadonlyArray<ReplayStroke>,
  type: string,
): Promise<Blob> {
  const timeline = replayTimeline(strokes);
  if (timeline.totalMs === 0) {
    throw new Error("a sketch with no stroke has no replay");
  }
  const { canvas, context } = exportCanvas(VIDEO_SIDE);
  drawFrame(context, strokes, timeline, VIDEO_SIDE, 0);
  const stream = canvas.captureStream(EXPORT_FPS);
  const recorder = new MediaRecorder(stream, { mimeType: type });
  const chunks: Blob[] = [];
  recorder.addEventListener("dataavailable", (event) => {
    if (event.data.size > 0) {
      chunks.push(event.data);
    }
  });
  const stopped = new Promise<void>((resolve, reject) => {
    recorder.addEventListener("stop", () => resolve());
    recorder.addEventListener("error", () =>
      reject(new Error("the browser stopped the recording")),
    );
  });
  recorder.start();
  const start = performance.now();
  const end = timeline.totalMs + HOLD_MS;
  await new Promise<void>((resolve) => {
    const timer = window.setInterval(() => {
      const t = performance.now() - start;
      drawFrame(context, strokes, timeline, VIDEO_SIDE, t);
      if (t >= end) {
        window.clearInterval(timer);
        resolve();
      }
    }, 1000 / EXPORT_FPS);
  });
  recorder.stop();
  await stopped;
  for (const track of stream.getTracks()) {
    track.stop();
  }
  const blob = new Blob(chunks, { type: type.split(";")[0] ?? type });
  if (blob.size === 0) {
    throw new Error("the browser recorded no video");
  }
  return blob;
}

/** The file name of a saved replay of the sketch of one day. */
export function replayFileName(day: string, blobType: string): string {
  const extension =
    blobType === "image/gif"
      ? "gif"
      : blobType === "video/mp4"
        ? "mp4"
        : "webm";
  return `starvector-replay-${day}.${extension}`;
}
