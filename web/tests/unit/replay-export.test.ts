import { describe, expect, it } from "vitest";

import {
  EXPORT_FPS,
  encodeGif,
  frameTimes,
  gifPalette,
  replayFileName,
} from "../../src/share/replay-export";

/**
 * Walk the blocks of a GIF and count its frames. The walk reads the
 * structure of the file and not a byte pattern, so pixel data that
 * looks like a block start does not count.
 */
function parseGif(bytes: Uint8Array): {
  signature: string;
  width: number;
  height: number;
  colors: number;
  frames: number;
  delays: number[];
  loops: number | null;
  ended: boolean;
} {
  const signature = String.fromCharCode(...bytes.slice(0, 6));
  const width = (bytes[6] as number) | ((bytes[7] as number) << 8);
  const height = (bytes[8] as number) | ((bytes[9] as number) << 8);
  const packed = bytes[10] as number;
  const colors = (packed & 0x80) === 0 ? 0 : 2 ** ((packed & 0x07) + 1);
  let at = 13 + colors * 3;
  let frames = 0;
  const delays: number[] = [];
  let loops: number | null = null;
  let ended = false;
  const skipSubBlocks = () => {
    while ((bytes[at] as number) !== 0) {
      at += (bytes[at] as number) + 1;
    }
    at += 1;
  };
  while (at < bytes.length) {
    const block = bytes[at] as number;
    if (block === 0x3b) {
      ended = true;
      break;
    }
    if (block === 0x21) {
      const label = bytes[at + 1] as number;
      if (label === 0xf9) {
        // Graphic control: the delay is in hundredths of a second.
        delays.push(
          (bytes[at + 4] as number) | ((bytes[at + 5] as number) << 8),
        );
      }
      if (label === 0xff) {
        // The Netscape block: the count of loops, 0 for no end.
        loops = (bytes[at + 16] as number) | ((bytes[at + 17] as number) << 8);
      }
      at += 2;
      skipSubBlocks();
      continue;
    }
    if (block === 0x2c) {
      frames += 1;
      const local = bytes[at + 9] as number;
      at += 10;
      if ((local & 0x80) !== 0) {
        at += 3 * 2 ** ((local & 0x07) + 1);
      }
      at += 1; // The smallest code size of the pixel data.
      skipSubBlocks();
      continue;
    }
    throw new Error(`not a GIF block at byte ${at}: ${block}`);
  }
  return { signature, width, height, colors, frames, delays, loops, ended };
}

/** One square frame of one RGBA color. */
function flat(side: number, rgb: [number, number, number]): Uint8ClampedArray {
  const rgba = new Uint8ClampedArray(side * side * 4);
  for (let index = 0; index < side * side; index += 1) {
    rgba.set([...rgb, 255], index * 4);
  }
  return rgba;
}

describe("the frames of a saved replay (spec SS1 §6.1)", () => {
  it("has one frame for each step, and the last one at the end", () => {
    const times = frameTimes(1500);
    expect(times[0]).toBe(0);
    expect(times[1]).toBe(1000 / EXPORT_FPS);
    expect(times[times.length - 1]).toBe(1500);
    // 30 steps of 50 ms, and the frame of the full sketch.
    expect(times).toHaveLength(31);
  });

  it("ends on the full sketch when the length is not a full step", () => {
    const times = frameTimes(1520);
    expect(times[times.length - 1]).toBe(1520);
    expect(times[times.length - 2]).toBe(1500);
  });
});

describe("the color table of the GIF", () => {
  it("starts with the ground, and has a ramp to each line color", () => {
    const palette = gifPalette([
      { points: [[0, 0]] },
      { points: [[0, 0]], color: "#bf616a" },
      { points: [[1, 1]], color: "#bf616a" },
    ]);
    // The ground, and 16 steps for the ink and for the one color.
    expect(palette).toHaveLength(1 + 2 * 16);
    expect(palette[0]).toEqual([0x1f, 0x24, 0x30]);
    expect(palette[16]).toEqual([0xec, 0xef, 0xf4]);
    expect(palette[32]).toEqual([0xbf, 0x61, 0x6a]);
    // The middle of the ramp is the middle of the two colors.
    expect(palette[8]).toEqual([
      Math.round((0x1f + 0xec) / 2),
      Math.round((0x24 + 0xef) / 2),
      Math.round((0x30 + 0xf4) / 2),
    ]);
  });

  it("fits the format with each color of the drawing palette", () => {
    const colors = [
      "#bf616a",
      "#d08770",
      "#ebcb8b",
      "#a3be8c",
      "#81a1c1",
      "#b48ead",
      "#8fbcbb",
    ];
    const palette = gifPalette([
      { points: [[0, 0]] },
      ...colors.map((color) => ({
        points: [[0, 0]] as [number, number][],
        color,
      })),
    ]);
    expect(palette.length).toBeLessThanOrEqual(256);
  });
});

describe("the bytes of the GIF", () => {
  const side = 8;
  const palette = gifPalette([{ points: [[0, 0]] }]);
  const ground: [number, number, number] = [0x1f, 0x24, 0x30];
  const ink: [number, number, number] = [0xec, 0xef, 0xf4];

  it("is a GIF of the given side, with each frame and its time", async () => {
    const bytes = await encodeGif(
      [
        { rgba: flat(side, ground), delayMs: 50 },
        { rgba: flat(side, ink), delayMs: 50 },
        { rgba: flat(side, ink), delayMs: 1200 },
      ],
      side,
      palette,
    );
    const gif = parseGif(bytes);
    expect(gif.signature).toBe("GIF89a");
    expect(gif.width).toBe(side);
    expect(gif.height).toBe(side);
    expect(gif.frames).toBe(3);
    // Hundredths of a second: 50 ms, 50 ms, and the hold of 1.2 s.
    expect(gif.delays).toEqual([5, 5, 120]);
    // The replay plays again with no end.
    expect(gif.loops).toBe(0);
    expect(gif.ended).toBe(true);
    expect(gif.colors).toBeGreaterThanOrEqual(palette.length);
  });

  it("reads frames that are made one at a time", async () => {
    async function* frames() {
      yield { rgba: flat(side, ground), delayMs: 50 };
      yield { rgba: flat(side, ink), delayMs: 50 };
    }
    const gif = parseGif(await encodeGif(frames(), side, palette));
    expect(gif.frames).toBe(2);
  });

  it("refuses a frame of a different size, and a file with no frame", async () => {
    await expect(
      encodeGif([{ rgba: flat(4, ground), delayMs: 50 }], side, palette),
    ).rejects.toThrow(/not 8 by 8/);
    await expect(encodeGif([], side, palette)).rejects.toThrow(/no frame/);
  });
});

describe("the name of a saved replay", () => {
  it("has the day and the type of the file", () => {
    expect(replayFileName("2026-12-06", "image/gif")).toBe(
      "starvector-replay-2026-12-06.gif",
    );
    expect(replayFileName("2026-12-06", "video/mp4")).toBe(
      "starvector-replay-2026-12-06.mp4",
    );
    expect(replayFileName("2026-12-06", "video/webm")).toBe(
      "starvector-replay-2026-12-06.webm",
    );
  });
});
