import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { makeMockApi } from "../../src/api/mock";
import type { WireRecord } from "../../src/api/types";
import * as replayExport from "../../src/share/replay-export";
import * as share from "../../src/share/share";
import type { ReplayStroke } from "../../src/sketch/replay";
import { AnimatedReplay } from "../../src/sketch/replay-canvas";
import { makeDayNames } from "../../src/ui/day-names";
import { HARNESS_TODAY, renderAt } from "./harness";

const SENTINEL = "zq-sentinel";
const RECORD: WireRecord = {
  impressions: [`${SENTINEL}-word`],
  canvas_strokes: [
    {
      points: [
        [0.1, 0.2],
        [0.4, 0.5],
      ],
      group_id: "g1",
      color: "#bf616a",
    },
    {
      points: [
        [0.6, 0.6],
        [0.8, 0.7],
      ],
      group_id: null,
    },
  ],
  groups: [{ id: "g1", label: `${SENTINEL}-label` }],
  relations: [],
  pasted_text: `${SENTINEL}-note`,
};

/** A day with a send, and the copy of it that the device kept. */
async function sentHere(record: WireRecord = RECORD) {
  const api = makeMockApi({ today: HARNESS_TODAY });
  await api.submit(HARNESS_TODAY, record);
  window.localStorage.setItem(
    `sv:sent:${HARNESS_TODAY}`,
    JSON.stringify(record),
  );
  return api;
}

beforeEach(() => {
  window.localStorage.clear();
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  Reflect.deleteProperty(HTMLCanvasElement.prototype, "captureStream");
});

describe("the replay of the sketch on the sent view (spec SS1 §6.1)", () => {
  it("has the control that plays the sketch again", async () => {
    renderAt("/today", await sentHere());
    const replay = await screen.findByRole("button", {
      name: "Replay your sketch",
    });
    // A play is a thing to do more than one time.
    fireEvent.click(replay);
    fireEvent.click(replay);
    expect((replay as HTMLButtonElement).disabled).toBe(false);
  });

  it("saves the replay as a GIF of the sketch alone", async () => {
    const strokes: ReadonlyArray<ReplayStroke>[] = [];
    vi.spyOn(replayExport, "renderReplayGif").mockImplementation(
      async (given) => {
        strokes.push(given);
        return new Blob(["gif"], { type: "image/gif" });
      },
    );
    const deliver = vi
      .spyOn(share, "deliverShareImage")
      .mockResolvedValue("saved");
    renderAt("/today", await sentHere());
    fireEvent.click(
      await screen.findByRole("button", { name: "Save the replay as a GIF" }),
    );
    await waitFor(() => expect(deliver).toHaveBeenCalledTimes(1));
    // The points and the colors of the strokes, and nothing more: no
    // group and no label of the send.
    expect(strokes[0]).toEqual([
      {
        points: [
          [0.1, 0.2],
          [0.4, 0.5],
        ],
        color: "#bf616a",
      },
      {
        points: [
          [0.6, 0.6],
          [0.8, 0.7],
        ],
      },
    ]);
    const [blob, card] = deliver.mock.calls[0] as [
      Blob,
      { fileName: string; shareText: string },
    ];
    expect(blob.type).toBe("image/gif");
    expect(card.fileName).toBe(`starvector-replay-${HARNESS_TODAY}.gif`);
    // The words that go with the file name the day, and hold no word
    // of the send, no code, and no result.
    expect(card.shareText).toBe(
      `My sketch for Starvector, ${makeDayNames("22:00").long(HARNESS_TODAY)}.`,
    );
    expect(card.shareText).not.toContain(SENTINEL);
    expect(card.shareText).not.toMatch(/%/);
    expect(await screen.findByText("Replay saved.")).toBeDefined();
  });

  it("says so when the file was not made, and lets the player try again", async () => {
    vi.spyOn(replayExport, "renderReplayGif").mockRejectedValue(
      new Error("no canvas"),
    );
    renderAt("/today", await sentHere());
    const save = await screen.findByRole("button", {
      name: "Save the replay as a GIF",
    });
    fireEvent.click(save);
    expect(
      await screen.findByText("Couldn't make the file. Try again."),
    ).toBeDefined();
    expect((save as HTMLButtonElement).disabled).toBe(false);
  });

  it("has no video control in a browser that records no video", async () => {
    // jsdom has no MediaRecorder, as an old browser has none.
    renderAt("/today", await sentHere());
    await screen.findByRole("button", { name: "Save the replay as a GIF" });
    expect(
      screen.queryByRole("button", { name: "Save the replay as a video" }),
    ).toBeNull();
  });

  it("saves the replay as a video, in the type the browser records", async () => {
    vi.stubGlobal("MediaRecorder", {
      isTypeSupported: (type: string) => type.startsWith("video/webm"),
    });
    Object.defineProperty(HTMLCanvasElement.prototype, "captureStream", {
      configurable: true,
      value: () => ({}),
    });
    const types: string[] = [];
    vi.spyOn(replayExport, "renderReplayVideo").mockImplementation(
      async (_strokes, type) => {
        types.push(type);
        return new Blob(["webm"], { type: "video/webm" });
      },
    );
    const deliver = vi
      .spyOn(share, "deliverShareImage")
      .mockResolvedValue("saved");
    renderAt("/today", await sentHere());
    fireEvent.click(
      await screen.findByRole("button", { name: "Save the replay as a video" }),
    );
    await waitFor(() => expect(deliver).toHaveBeenCalledTimes(1));
    // MP4 is tried first. This browser records WebM alone.
    expect(types).toEqual(["video/webm;codecs=vp9"]);
    const [, card] = deliver.mock.calls[0] as [Blob, { fileName: string }];
    expect(card.fileName).toBe(`starvector-replay-${HARNESS_TODAY}.webm`);
  });

  it("has no replay for a send with no stroke", async () => {
    renderAt(
      "/today",
      await sentHere({ ...RECORD, canvas_strokes: [], groups: [] }),
    );
    await screen.findByRole("list", { name: "Your words" });
    expect(
      screen.queryByRole("button", { name: "Replay your sketch" }),
    ).toBeNull();
    expect(
      screen.queryByRole("button", { name: "Save the replay as a GIF" }),
    ).toBeNull();
  });

  it("has no replay on a device with no copy of the send", async () => {
    const api = makeMockApi({ today: HARNESS_TODAY });
    await api.submit(HARNESS_TODAY, RECORD);
    renderAt("/today", api);
    await screen.findByText(/You're in for today/);
    expect(
      screen.queryByRole("button", { name: "Replay your sketch" }),
    ).toBeNull();
  });
});

describe("the canvas of the replay", () => {
  const strokes: ReplayStroke[] = [
    {
      points: [
        [0.1, 0.5],
        [0.9, 0.5],
      ],
    },
  ];

  it("ends on the finished sketch, and says when it plays", () => {
    // The frames of this test environment do not wait, so the replay
    // has no time to play in: it shows the finished sketch.
    const playing: boolean[] = [];
    render(
      <AnimatedReplay
        strokes={strokes}
        play={0}
        onPlaying={(value) => playing.push(value)}
      />,
    );
    expect(playing[0]).toBe(true);
    expect(playing[playing.length - 1]).toBe(false);
  });

  it("does not play at the first show for a reader who asked for less movement", () => {
    vi.stubGlobal("matchMedia", (query: string) => ({
      matches: query.includes("reduce"),
      media: query,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
    }));
    const playing: boolean[] = [];
    const view = render(
      <AnimatedReplay
        strokes={strokes}
        play={0}
        onPlaying={(value) => playing.push(value)}
      />,
    );
    expect(playing).toEqual([]);
    // The control is the reader's own choice: it plays.
    view.rerender(
      <AnimatedReplay
        strokes={strokes}
        play={1}
        onPlaying={(value) => playing.push(value)}
      />,
    );
    expect(playing[0]).toBe(true);
  });

  it("plays nothing for a sketch with no stroke", () => {
    const playing: boolean[] = [];
    render(
      <AnimatedReplay
        strokes={[]}
        play={0}
        onPlaying={(value) => playing.push(value)}
      />,
    );
    expect(playing).toEqual([]);
  });
});
