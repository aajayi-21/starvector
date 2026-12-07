/**
 * The types of the part of `gifenc` that the replay export uses. The
 * package has no types of its own.
 */
declare module "gifenc" {
  /** A color table: one [r, g, b] for each index, 256 at the most. */
  export type GifPalette = number[][];

  export interface GifFrameOptions {
    /** The color table. The first frame must give one: it is global. */
    palette?: GifPalette;
    /** How long the frame shows, in milliseconds. */
    delay?: number;
    /** -1 plays one time, 0 plays with no end, a count plays that often. */
    repeat?: number;
  }

  export interface GifEncoder {
    writeFrame(
      index: Uint8Array,
      width: number,
      height: number,
      options?: GifFrameOptions,
    ): void;
    finish(): void;
    bytes(): Uint8Array;
  }

  export function GIFEncoder(): GifEncoder;

  /** The index of the nearest palette color for each RGBA pixel. */
  export function applyPalette(
    rgba: Uint8Array | Uint8ClampedArray,
    palette: GifPalette,
    format?: "rgb565" | "rgb444" | "rgba4444",
  ): Uint8Array;
}
