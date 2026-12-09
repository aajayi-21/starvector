import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Api } from "../../src/api/client";
import { makeMockApi } from "../../src/api/mock";
import { ApiError } from "../../src/api/types";
import * as replayExport from "../../src/share/replay-export";
import * as share from "../../src/share/share";
import * as replay from "../../src/sketch/replay";
import { makeDayNames } from "../../src/ui/day-names";
import { HARNESS_TODAY, renderAt } from "./harness";

beforeEach(() => {
  window.localStorage.clear();
});

afterEach(() => {
  vi.restoreAllMocks();
});

const api = () => makeMockApi({ today: HARNESS_TODAY });
const pct = (p: number): string => `${Math.floor(p * 100 + 1e-9)}%`;

describe("the results screen", () => {
  it("leads with the result against chance, from the trial row alone", async () => {
    const view = await api().getReveal();
    renderAt("/reveal");
    const trial = view.trial;
    expect(
      await screen.findByText(`You beat ${pct(trial?.p ?? 0)} of the photos`),
    ).toBeDefined();
    expect(
      screen.getByText(`${trial?.beaten} of the other ${trial?.decoy_count}`),
    ).toBeDefined();
    expect(
      screen.getByRole("img", { name: /Guessing averages 50%/ }),
    ).toBeDefined();
    // No "good match" grading anywhere (spec M1 §9).
    expect(screen.queryByText(/great|excellent|strong result/i)).toBeNull();
  });

  it("credits the hidden photo and links its page", async () => {
    const view = await api().getReveal();
    renderAt("/reveal");
    const link = (await screen.findByRole("link", {
      name: view.credit?.source,
    })) as HTMLAnchorElement;
    expect(link.href).toBe(view.credit?.page);
    expect(link.target).toBe("_blank");
    expect(
      screen.getByText(new RegExp(view.credit?.title ?? "")),
    ).toBeDefined();
  });

  it("lists matched words with lines and unmatched words last", async () => {
    const view = await api().getReveal();
    renderAt("/reveal");
    const card = (await screen.findByText("What connected")).closest(
      "section",
    ) as HTMLElement;
    const matched = view.report.filter((row) => row.element !== null);
    const unmatched = view.report.filter((row) => row.element === null);
    expect(within(card).getAllByRole("img")).toHaveLength(matched.length);
    for (const row of unmatched) {
      const item = within(card).getByText(row.atom_text).closest("li");
      expect(item?.textContent).toMatch(/no close match in this photo/);
      // No line: the word counted for nothing.
      expect(item?.querySelector("[role='img']")).toBeNull();
    }
  });

  it("shows everyone's result for the day, with you named as you", async () => {
    const view = await api().getReveal();
    const board = await api().getLeaderboard(view.day);
    renderAt("/reveal");
    const card = (await screen.findByText("Everyone this day")).closest(
      "section",
    ) as HTMLElement;
    expect(await within(card).findByText("You")).toBeDefined();
    // Each other row shows the username (spec A2 ruling 3).
    const named = board.rows.filter((row) => row.player !== "ade");
    for (const row of named) {
      expect(within(card).getAllByText(row.player).length).toBeGreaterThan(0);
    }
    // The caller is past the floor on this day: nothing is marked.
    expect(within(card).queryByText("Only you can see this row")).toBeNull();
  });

  it("marks the caller's own row while it is below the floor (spec A2 §9.5)", async () => {
    const base = api();
    const below = {
      ...base,
      getLeaderboard: async (day?: string) => {
        const board = await base.getLeaderboard(day);
        return {
          ...board,
          rows: board.rows.map((row) =>
            row.player === "ade" ? { ...row, public: false } : row,
          ),
          floor: { played_days: 3, caller_played_days: 1 },
        };
      },
    };
    renderAt("/reveal", below);
    const card = (await screen.findByText("Everyone this day")).closest(
      "section",
    ) as HTMLElement;
    const badge = await within(card).findByText("Only you can see this row");
    expect(badge.closest("tr")?.className).toBe("is-you");
    expect(
      within(card).getByText(/once you have played on 3 earlier days/),
    ).toBeDefined();
  });

  it("folds the fairness check away, with the command to run", async () => {
    const view = await api().getReveal();
    renderAt("/reveal");
    const summary = await screen.findByText("Check that this day was fair");
    fireEvent.click(summary);
    expect(screen.getByText(view.secret ?? "")).toBeDefined();
    expect(screen.getByText(view.commitment ?? "")).toBeDefined();
    expect(
      screen.getByText(
        `printf '%s:%s' ${view.target_id} ${view.secret} | sha256sum`,
      ),
    ).toBeDefined();
  });

  it("replays the stored sketch", async () => {
    const view = renderAt("/reveal");
    await screen.findByText("Your sketch");
    // Loading shows nothing, and the loaded copy replays.
    expect(screen.queryByText(/isn't stored on this device/)).toBeNull();
    await waitFor(() =>
      expect(
        view.container.querySelectorAll(".picture-frame canvas"),
      ).toHaveLength(1),
    );
    expect(screen.queryByText(/isn't stored on this device/)).toBeNull();
  });

  it("has the controls of the replay below the sketch (spec SS1 §6.1)", async () => {
    // The sketch of the results keeps the line of the drawing canvas.
    const draw = vi.spyOn(replay, "drawReplayStrokes");
    const strokes: ReadonlyArray<replay.ReplayStroke>[] = [];
    vi.spyOn(replayExport, "renderReplayGif").mockImplementation(
      async (given) => {
        strokes.push(given);
        return new Blob(["gif"], { type: "image/gif" });
      },
    );
    const deliver = vi
      .spyOn(share, "deliverShareImage")
      .mockResolvedValue("saved");
    const wired = api();
    const view = await wired.getReveal();
    const stored = await wired.getSubmission(view.day);
    renderAt("/reveal", wired);
    const again = await screen.findByRole("button", {
      name: "Replay your sketch",
    });
    fireEvent.click(again);
    expect((again as HTMLButtonElement).disabled).toBe(false);
    expect(draw.mock.calls.length).toBeGreaterThan(0);
    for (const call of draw.mock.calls) {
      expect(call[4]).toBe(3);
    }
    fireEvent.click(
      screen.getByRole("button", { name: "Save the replay as a GIF" }),
    );
    await waitFor(() => expect(deliver).toHaveBeenCalledTimes(1));
    // The stored strokes of the day: the points and the colors alone.
    expect(strokes[0]).toEqual(
      stored.record.canvas_strokes.map((stroke) =>
        stroke.color === undefined
          ? { points: stroke.points }
          : { points: stroke.points, color: stroke.color },
      ),
    );
    const [, card] = deliver.mock.calls[0] as [
      Blob,
      { fileName: string; shareText: string },
    ];
    expect(card.fileName).toBe(`starvector-replay-${view.day}.gif`);
    // The words name the day, and hold no result.
    expect(card.shareText).toBe(
      `My sketch for Starvector, ${makeDayNames("22:00").long(view.day)}.`,
    );
    expect(card.shareText).not.toMatch(/%/);
  });

  it("has no controls of the replay with no stored sketch", async () => {
    const wired = api();
    const view = await wired.getReveal();
    renderAt("/reveal", {
      ...wired,
      getSubmission: () =>
        Promise.reject(new ApiError(404, undefined, "no submission")),
    });
    expect(view.trial).not.toBeNull();
    expect(
      await screen.findByText("Your sketch isn't stored on this device."),
    ).toBeDefined();
    expect(
      screen.queryByRole("button", { name: "Replay your sketch" }),
    ).toBeNull();
  });

  it("says results aren't in on the constant 404", async () => {
    const refusing: Api = {
      ...api(),
      getReveal: () =>
        Promise.reject(new ApiError(404, undefined, "not revealed")),
    };
    renderAt("/reveal?day=1999-01-01", refusing);
    expect(await screen.findByText("Results aren't in yet")).toBeDefined();
  });
});
