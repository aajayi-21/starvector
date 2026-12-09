import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { Api } from "../../src/api/client";
import { makeMockApi } from "../../src/api/mock";
import { luckSentence } from "../../src/screens/history";
import { SKY_DAYS } from "../../src/sky/core";
import { calendarOf, resultsOf } from "../../src/sky/results";
import { makeDayNames } from "../../src/ui/day-names";
import { formatInstant, median, ordinal } from "../../src/ui/format";
import { HARNESS_TODAY, renderAt } from "./harness";

const pct = (p: number): string => `${Math.floor(p * 100 + 1e-9)}%`;

describe("the Your results screen", () => {
  it("renders the skill number in plain words", async () => {
    const view = await makeMockApi({ today: HARNESS_TODAY }).getHistory();
    renderAt("/history");
    expect(
      await screen.findByText(view.skill?.theta.toFixed(2) as string),
    ).toBeDefined();
    expect(screen.getByText("Skill number")).toBeDefined();
    expect(screen.getByText(/1.00 is chance/)).toBeDefined();
    expect(
      screen.getByText(luckSentence(view.skill?.evidence_p ?? 1)),
    ).toBeDefined();
    // No jargon on the player's screen.
    expect(screen.queryByText(/shrunk/)).toBeNull();
    expect(screen.queryByText(/evidence/i)).toBeNull();
    expect(screen.queryByText(/not wired/)).toBeNull();
  });

  it("names each day for the local date it started on, and keeps the label", async () => {
    const view = await makeMockApi({ today: HARNESS_TODAY }).getHistory();
    const row = view.days[0];
    if (row === undefined) {
      throw new Error("the mock history has no day");
    }
    // The mock server's rollover hour is 22:00 UTC. The name is the one
    // that the rule gives in the zone of this machine, and the label
    // stays in the page as the identifier.
    const name = makeDayNames("22:00").long(row.day);
    const page = renderAt("/history");
    await screen.findByText("Skill number");
    await screen.findAllByText(name);
    const time = page.container.querySelector(`time[datetime="${row.day}"]`);
    expect(time?.textContent).toBe(name);
  });

  it("folds the longer explanations behind one row, words unchanged", async () => {
    renderAt("/history");
    const summary = await screen.findByText("What these numbers mean");
    const more = summary.closest("details") as HTMLDetailsElement;
    expect(more.open).toBe(false);
    expect(within(more).getByText(/steadied version/)).toBeDefined();
    expect(
      within(more).getByText(/rewards occasional strong hits/),
    ).toBeDefined();
  });

  it("states numbers and no verdict in the summary", async () => {
    renderAt("/history");
    await screen.findByText("Skill number");
    expect(
      screen.getByRole("img", {
        name: /^Skill number \d\.\d\d\. 1\.00 is chance\.$/,
      }),
    ).toBeDefined();
    for (const label of [
      "Hit number",
      "Best result",
      "Typical result",
      "Streak",
    ]) {
      expect(screen.getByText(label)).toBeDefined();
    }
    expect(
      screen.queryByText(/good|bad|well done|about the same as/i),
    ).toBeNull();
  });

  it("lists each day with a link to its results", async () => {
    const view = await makeMockApi({ today: HARNESS_TODAY }).getHistory();
    renderAt("/history");
    const table = (await screen.findByText("Every day you've played")).closest(
      "section",
    ) as HTMLElement;
    // The list starts with the latest days, and one button shows the rest.
    fireEvent.click(
      within(table).getByRole("button", {
        name: `Show all ${view.days.length} days`,
      }),
    );
    const links = within(table).getAllByRole("link", { name: "Details" });
    expect(links).toHaveLength(view.days.length);
    expect((links[0] as HTMLAnchorElement).href).toContain(
      `/reveal?day=${view.days[0]?.day}`,
    );
  });

  // The two repairs of docs/final-push.md §7.2, on the four days the
  // plan measured: the best is the best share beaten, and the median
  // of an even count is the mean of the two middle values.
  it("computes the best and the typical result correctly", async () => {
    const days = [
      {
        day: "2026-08-18",
        trial_code: "07V1JL",
        p: 0.8079,
        target_rank: 40,
        decoy_count: 203,
      },
      {
        day: "2026-08-17",
        trial_code: "OCRH6J",
        p: 0.0985,
        target_rank: 184,
        decoy_count: 203,
      },
      {
        day: "2026-08-13",
        trial_code: "T70EKY",
        p: 0.9911,
        target_rank: 3,
        decoy_count: 224,
      },
      {
        day: "2026-08-12",
        trial_code: "ZM5BTM",
        p: 0.9688,
        target_rank: 8,
        decoy_count: 224,
      },
    ];
    const api: Api = {
      ...makeMockApi({ today: HARNESS_TODAY }),
      getHistory: () =>
        Promise.resolve({
          days,
          not_scored: [],
          skill: {
            theta: 1.167,
            shrunk: 1.013,
            hit_number: 1.31,
            evidence_p: 0.258,
            n: 4,
          },
        }),
    };
    renderAt("/history", api);
    const best = (await screen.findByText("Best result")).closest(
      "section",
    ) as HTMLElement;
    expect(within(best).getByText("99%")).toBeDefined();
    const typical = screen
      .getByText("Typical result")
      .closest("section") as HTMLElement;
    // (0.8079 + 0.9688) / 2 = 0.88835, shown as 88% — not 96%.
    expect(within(typical).getByText("88%")).toBeDefined();
    // The hit number sits below the skill number (spec AG1 §7).
    expect(screen.getByTestId("hit-number").textContent).toBe("1.31");
    // Each row keeps its own pool size.
    expect(screen.getByText("3rd of 225")).toBeDefined();
    expect(screen.getByText("40th of 204")).toBeDefined();
    expect(screen.getByText(/Early estimate/)).toBeDefined();
    expect(pct(0.9911)).toBe("99%");
  });

  it("opens as a sky with one star for each day", async () => {
    const page = renderAt("/history");
    const view = await makeMockApi({ today: HARNESS_TODAY }).getHistory();
    const sky = await screen.findByRole("region", {
      name: "Your results as a sky of your sketches",
    });
    const stars = within(
      within(sky).getByRole("group", { name: "Your days, the oldest first" }),
    ).getAllByRole("button");
    // One star for each day, and the halo of the best one.
    expect(stars).toHaveLength(Math.min(view.days.length, SKY_DAYS));
    expect(sky.querySelectorAll(".sky-star.is-best")).toHaveLength(1);
    // The oldest day is the first star, as the chart runs.
    const oldest = view.days[Math.min(view.days.length, SKY_DAYS) - 1];
    expect(stars[0]?.getAttribute("aria-label")).toBe(
      `${makeDayNames("22:00").long(oldest?.day as string)}: ${Math.floor((oldest?.p as number) * 100 + 1e-9)} percent`,
    );
    // The chart that the sky settles into keeps the line of chance.
    expect(sky.querySelector('[data-sky="chance-line"]')).not.toBeNull();
    expect(screen.getByText(/dashed line is 50%/)).toBeDefined();
    // The title stands on the sky, one time.
    expect(
      within(sky).getByRole("heading", { name: "Your results" }),
    ).toBeDefined();
    expect(page.container.querySelectorAll("h1")).toHaveLength(1);
  });

  it("draws each day's sketch as a constellation", async () => {
    const view = await makeMockApi({ today: HARNESS_TODAY }).getHistory();
    const page = renderAt("/history");
    await screen.findByText("Skill number");
    // A sketch arrives after the history: each day's own stored send.
    await waitFor(() =>
      expect(page.container.querySelectorAll("[data-sky-fig]")).toHaveLength(
        Math.min(view.days.length, SKY_DAYS),
      ),
    );
    const figure = page.container.querySelector("[data-sky-fig]");
    expect(figure?.querySelectorAll("polyline").length).toBeGreaterThan(0);
    // The drawings are pictures of the stars, which hold the names.
    expect(figure?.getAttribute("aria-hidden")).toBe("true");
  });

  it("keeps a day's star when the day has no stored sketch", async () => {
    const base = makeMockApi({ today: HARNESS_TODAY });
    const view = await base.getHistory();
    const asked: string[] = [];
    const api: Api = {
      ...base,
      getSubmission: (day: string) => {
        asked.push(day);
        return Promise.reject(new Error("no stored send"));
      },
    };
    const page = renderAt("/history", api);
    const sky = await screen.findByRole("region", {
      name: "Your results as a sky of your sketches",
    });
    const count = Math.min(view.days.length, SKY_DAYS);
    const stars = within(
      within(sky).getByRole("group", { name: "Your days, the oldest first" }),
    ).getAllByRole("button");
    expect(stars).toHaveLength(count);
    // One read for each day of the sky, and no more.
    await waitFor(() => expect(asked).toHaveLength(count));
    // The day opens with its number, and says that it has no sketch.
    fireEvent.click(stars[0] as HTMLElement);
    expect(await within(sky).findByText("No sketch this day.")).toBeDefined();
    expect(page.container.querySelectorAll("[data-sky-fig]")).toHaveLength(0);
  });

  it("opens a day from its star, and steps through the days", async () => {
    const view = await makeMockApi({ today: HARNESS_TODAY }).getHistory();
    renderAt("/history");
    const sky = await screen.findByRole("region", {
      name: "Your results as a sky of your sketches",
    });
    const stars = within(
      within(sky).getByRole("group", { name: "Your days, the oldest first" }),
    ).getAllByRole("button");
    const newest = view.days[0];
    const before = view.days[1];
    if (newest === undefined || before === undefined) {
      throw new Error("the mock history has fewer than two days");
    }
    const plate = within(sky).getByRole("complementary", {
      name: "The chosen day",
    });
    expect(plate.textContent).toBe("");
    fireEvent.click(stars[stars.length - 1] as HTMLElement);
    // The words state the number against the 50% mark, and no verdict.
    expect(
      within(plate).getByText(
        (_, node) =>
          node?.tagName === "P" &&
          node.textContent === `You beat ${pct(newest.p)} of the photos`,
      ),
    ).toBeDefined();
    expect(
      within(plate).getByRole("img", {
        name: /Guessing averages 50%/,
      }),
    ).toBeDefined();
    expect(
      (
        within(plate).getByRole("link", {
          name: "Photo and details",
        }) as HTMLAnchorElement
      ).href,
    ).toContain(`/reveal?day=${newest.day}`);
    expect(stars[stars.length - 1]?.getAttribute("aria-pressed")).toBe("true");
    // The newest day has no day after it.
    expect(
      (
        within(plate).getByRole("button", {
          name: "The day after",
        }) as HTMLButtonElement
      ).disabled,
    ).toBe(true);
    fireEvent.click(
      within(plate).getByRole("button", { name: "The day before" }),
    );
    expect(
      within(plate).getByText(
        (_, node) =>
          node?.tagName === "P" &&
          node.textContent === `You beat ${pct(before.p)} of the photos`,
      ),
    ).toBeDefined();
    // The arrow keys step as the buttons do, and Escape lets the day go.
    fireEvent.keyDown(document, { key: "ArrowRight" });
    expect(stars[stars.length - 1]?.getAttribute("aria-pressed")).toBe("true");
    fireEvent.keyDown(document, { key: "Escape" });
    expect(plate.textContent).toBe("");
    expect(screen.queryByText(/good|bad|well done/i)).toBeNull();
  });

  it("sends a player with no result to today", async () => {
    const api: Api = {
      ...makeMockApi({ today: HARNESS_TODAY }),
      getHistory: () =>
        Promise.resolve({ days: [], not_scored: [], skill: null }),
    };
    renderAt("/history", api);
    expect(await screen.findByText("No results yet")).toBeDefined();
  });
});

// Spec IM1 §24, owner ruling of 2026-12-07: the instant trials of an
// account stand in the sky with its days, a star of a trial shows what
// a star of a day shows, and a filter picks the mode and the dates.
describe("instant trials in Your results", () => {
  const SKY = "Your results as a sky of your sketches";
  const MIXED = "Your results, the oldest first";
  const DAYS = "Your days, the oldest first";

  /** The mock world with `count` instant trials: the newest one waits. */
  function world(count: number) {
    const options = { today: HARNESS_TODAY, instantHistory: count };
    return { api: makeMockApi(options), twin: makeMockApi(options) };
  }

  /** The days and each trial of a mock world, as the server gives them. */
  async function facts(twin: Api) {
    const view = await twin.getHistory();
    const trials = [];
    let cursor: number | undefined;
    for (;;) {
      const page = await twin.getInstantTrials(cursor);
      trials.push(...page.trials);
      if (page.next_before === null) {
        break;
      }
      cursor = page.next_before;
    }
    const settled = trials.filter((row) => row.status === "settled");
    return { view, trials, settled };
  }

  const starsOf = (sky: HTMLElement, name: string): HTMLElement[] =>
    within(within(sky).getByRole("group", { name })).getAllByRole("button");

  it("holds the days and the settled trials in one sky", async () => {
    const { api, twin } = world(6);
    const { view, settled } = await facts(twin);
    expect(settled).toHaveLength(5);
    renderAt("/history", api);
    const sky = await screen.findByRole("region", { name: SKY });
    // One star for each day and each settled trial. The trial that
    // waits for its photo has no star.
    expect(starsOf(sky, MIXED)).toHaveLength(view.days.length + 5);
    expect(sky.querySelectorAll(".sky-star.is-instant")).toHaveLength(5);
    expect(sky.querySelectorAll('[data-kind="day"]')).toHaveLength(
      view.days.length,
    );
    expect(screen.getByText(/A diamond is an instant trial/)).toBeDefined();
    // The sketch of a trial comes in its row: no read of a day for it.
    await waitFor(() =>
      expect(sky.querySelectorAll("[data-sky-fig]").length).toBeGreaterThan(
        view.days.length,
      ),
    );
    // The star of a trial says the date, the time, and the result.
    const newest = settled[0];
    const star = within(sky).getByRole("button", {
      name: `Instant trial, ${formatInstant(newest?.received_at ?? "")}: ${pct(newest?.p ?? 0).slice(0, -1)} percent`,
    });
    expect(star.dataset.hover).toBe(
      `${formatInstant(newest?.received_at ?? "")} · ${pct(newest?.p ?? 0)}`,
    );
  });

  it("keeps the halo and the label of the best result on a day", async () => {
    const base = makeMockApi({ today: HARNESS_TODAY });
    const view = await base.getHistory();
    // The sky reads its days from the oldest: of two equal results, the
    // older one has the halo.
    const best = [...view.days]
      .reverse()
      .reduce((top, row) => (row.p > top.p ? row : top));
    // One instant trial with a result above each day: each photo beaten.
    const api: Api = {
      ...base,
      getInstantTrials: () =>
        Promise.resolve({
          total: 1,
          next_before: null,
          record: { sent: 1, settled: 1, mean_p: 1, hit_number: 3.1 },
          trials: [
            {
              date: "2026-08-10",
              trial_id: "a".repeat(32),
              trial_code: "TOPTOP",
              received_at: "2026-08-10T12:00:00+00:00",
              status: "settled",
              p: 1,
              trial: {
                p: 1,
                decoy_count: 239,
                beaten: 239,
                tied: 0,
                target_rank: 1,
              },
              strokes: [],
            },
          ],
        }),
    };
    renderAt("/history", api);
    const sky = await screen.findByRole("region", { name: SKY });
    const halo = sky.querySelectorAll(".sky-star.is-best");
    expect(halo).toHaveLength(1);
    expect(halo[0]?.getAttribute("data-kind")).toBe("day");
    const name = makeDayNames("22:00").short(best.day);
    expect(sky.querySelector('[data-sky="date-best"]')?.textContent).toBe(
      `${name}, ${pct(best.p)}`,
    );
    // The numbers read days alone (spec IM1 §4 and §9).
    const figure = screen.getByText("Best result").closest("div");
    expect(figure?.textContent).toContain(pct(best.p));
    expect(figure?.textContent).not.toContain("100%");
    expect(screen.getByText(/Based on \d+ results?\./).textContent).toContain(
      `Based on ${view.skill?.n} `,
    );
  });

  it("opens an instant trial with the words of a day", async () => {
    const { api, twin } = world(6);
    const { settled } = await facts(twin);
    const row = settled[1];
    if (row === undefined || row.trial === null || row.p === null) {
      throw new Error("the mock world has no settled trial");
    }
    renderAt("/history", api);
    const sky = await screen.findByRole("region", { name: SKY });
    const plate = within(sky).getByRole("complementary", {
      name: "The chosen result",
    });
    expect(plate.textContent).toBe("");
    fireEvent.click(
      within(sky).getByRole("button", {
        name: new RegExp(
          `^Instant trial, ${formatInstant(row.received_at ?? "")}: `,
        ),
      }),
    );
    expect(within(plate).getByText("Instant trial")).toBeDefined();
    expect(within(plate).getByText(row.trial_code)).toBeDefined();
    expect(
      within(plate).getByText(
        (_, node) =>
          node?.tagName === "P" &&
          node.textContent === `You beat ${pct(row.p ?? 0)} of the photos`,
      ),
    ).toBeDefined();
    expect(
      within(plate).getByRole("img", { name: /Guessing averages 50%/ }),
    ).toBeDefined();
    expect(
      within(plate).getByText(
        `${ordinal(row.trial.target_rank)} of ${row.trial.decoy_count + 1} photos`,
      ),
    ).toBeDefined();
    // The mock world is a test season: a trial has no public page.
    expect(within(plate).queryByRole("link")).toBeNull();
    expect(
      within(plate).getByRole("button", { name: "Close this trial" }),
    ).toBeDefined();
    // The steps go through the results of the two modes.
    expect(
      within(plate).getByRole("button", { name: "The result before" }),
    ).toBeDefined();
    expect(screen.queryByText(/good|bad|well done/i)).toBeNull();
  });

  it("links an opened trial to its public page in a season with one", async () => {
    const { api: base, twin } = world(3);
    const { settled } = await facts(twin);
    const row = settled[0];
    const api: Api = {
      ...base,
      getAbout: async () => ({
        ...(await base.getAbout()),
        test_season: false,
      }),
    };
    renderAt("/history", api);
    const sky = await screen.findByRole("region", { name: SKY });
    const stars = sky.querySelectorAll<HTMLElement>(".sky-star.is-instant");
    fireEvent.click(stars[stars.length - 1] as HTMLElement);
    const link = (await within(sky).findByRole("link", {
      name: "Photo and details",
    })) as HTMLAnchorElement;
    expect(link.href).toContain(`/t/${row?.date}/${row?.trial_id}`);
    // The list has the same address for the trial.
    const listed = within(
      screen.getAllByTestId("instant-row")[0] as HTMLElement,
    ).getByRole("link", { name: "Details" }) as HTMLAnchorElement;
    expect(listed.href).toContain(`/t/${row?.date}/${row?.trial_id}`);
  });

  it("filters by the mode, in the address, and moves no number", async () => {
    const { api, twin } = world(6);
    const { view } = await facts(twin);
    const plain = renderAt("/history", api);
    await screen.findByRole("region", { name: SKY });
    const numbers = (): string =>
      (screen.getByText("Skill number").closest("section") as HTMLElement)
        .textContent ?? "";
    const unfiltered = numbers();
    expect(unfiltered).toContain(view.skill?.theta.toFixed(2));
    plain.unmount();

    renderAt("/history?kind=instant", world(6).api);
    const sky = await screen.findByRole("region", { name: SKY });
    const filter = within(sky).getByRole("navigation", {
      name: "Which results show",
    });
    expect(
      within(filter)
        .getByRole("link", { name: "Instant" })
        .getAttribute("aria-current"),
    ).toBe("page");
    expect(
      within(filter)
        .getByRole("link", { name: "Both" })
        .getAttribute("aria-current"),
    ).toBeNull();
    // The sky and the list hold instant trials alone.
    expect(starsOf(sky, MIXED)).toHaveLength(5);
    expect(sky.querySelectorAll('[data-kind="day"]')).toHaveLength(0);
    const list = screen.getByText("Every result").closest("section");
    expect(list?.querySelectorAll("tbody tr")).toHaveLength(6);
    expect(screen.getAllByTestId("instant-row")).toHaveLength(5);
    expect(
      within(screen.getByTestId("waiting-row")).getByText(
        "Waiting for a photo",
      ),
    ).toBeDefined();
    // The filter governs what shows, and no number.
    expect(numbers()).toBe(unfiltered);

    // A press on a mode changes the sky.
    fireEvent.click(within(filter).getByRole("link", { name: "Daily" }));
    await waitFor(() =>
      expect(starsOf(sky, DAYS)).toHaveLength(view.days.length),
    );
    expect(sky.querySelectorAll(".sky-star.is-instant")).toHaveLength(0);
    expect(screen.queryAllByTestId("instant-row")).toHaveLength(0);
    expect(screen.queryByTestId("waiting-row")).toBeNull();
    expect(
      within(filter)
        .getByRole("link", { name: "Daily" })
        .getAttribute("aria-current"),
    ).toBe("page");
    expect(numbers()).toBe(unfiltered);
  });

  it("filters by a range of dates", async () => {
    const { api, twin } = world(8);
    const { view, trials } = await facts(twin);
    const all = resultsOf(
      view.days,
      trials,
      calendarOf(makeDayNames("22:00"), "22:00"),
    );
    const from = all[Math.floor(all.length / 2)]?.date as string;
    const expected = all.filter((result) => result.date >= from).length;
    expect(expected).toBeGreaterThan(0);
    expect(expected).toBeLessThan(all.length);

    renderAt(`/history?from=${from}`, api);
    const sky = await screen.findByRole("region", { name: SKY });
    expect(starsOf(sky, MIXED)).toHaveLength(expected);
    // `All dates` takes the range away.
    fireEvent.click(within(sky).getByRole("button", { name: "All dates" }));
    await waitFor(() => expect(starsOf(sky, MIXED)).toHaveLength(all.length));
    expect(
      (
        within(sky).getByRole("button", {
          name: "All dates",
        }) as HTMLButtonElement
      ).disabled,
    ).toBe(true);

    // A date of the calendar is the last date shown.
    fireEvent.click(within(sky).getByRole("button", { name: /^To / }));
    const calendar = within(sky).getByRole("dialog", { name: "Pick a day" });
    const dates = calendar.querySelectorAll<HTMLElement>(
      "button.day-calendar-day",
    );
    expect(dates.length).toBeGreaterThan(0);
    fireEvent.click(dates[0] as HTMLElement);
    await waitFor(() =>
      expect(sky.querySelectorAll("[data-sky-star]").length).toBeLessThan(
        all.length,
      ),
    );
    expect(sky.querySelectorAll("[data-sky-star]").length).toBeGreaterThan(0);
    expect(within(sky).queryByRole("dialog")).toBeNull();
  });

  it("says when the filter shows no result, and shows each one again", async () => {
    const view = await makeMockApi({ today: HARNESS_TODAY }).getHistory();
    // An account with days and no instant trial.
    renderAt("/history?kind=instant");
    expect(
      await screen.findAllByText("No results match this filter."),
    ).toHaveLength(2);
    expect(screen.queryByText("No results yet")).toBeNull();
    // The numbers stay.
    expect(
      screen.getByText(view.skill?.theta.toFixed(2) as string),
    ).toBeDefined();
    expect(screen.getByTestId("hit-number")).toBeDefined();
    fireEvent.click(screen.getByRole("link", { name: "Show all results" }));
    const sky = await screen.findByRole("region", { name: SKY });
    await waitFor(() =>
      expect(starsOf(sky, DAYS)).toHaveLength(view.days.length),
    );
  });

  it("says `No results yet` with no day and no settled trial alone", async () => {
    const empty = { days: [], not_scored: [], skill: null };
    // One trial, and it waits for its photo: no result.
    const waiting: Api = {
      ...world(1).api,
      getHistory: () => Promise.resolve(empty),
    };
    const first = renderAt("/history", waiting);
    expect(await screen.findByText("No results yet")).toBeDefined();
    expect(screen.getByTestId("waiting-note").textContent).toMatch(
      /waiting for its photo/,
    );
    first.unmount();

    // Two settled trials and no day: the sky of the trials.
    const trials: Api = {
      ...world(3).api,
      getHistory: () => Promise.resolve(empty),
    };
    renderAt("/history", trials);
    const sky = await screen.findByRole("region", { name: SKY });
    expect(starsOf(sky, MIXED)).toHaveLength(2);
    expect(screen.queryByText("No results yet")).toBeNull();
    // No instant trial makes a skill number or a best result.
    expect(
      screen.getByText(/after your first daily challenge result/),
    ).toBeDefined();
    expect(sky.querySelectorAll(".sky-star.is-best")).toHaveLength(0);
    expect(screen.queryByTestId("hit-number")).toBeNull();
  });

  it("states the instant record in its own block", async () => {
    const { api, twin } = world(6);
    const record = (await twin.getInstantTrials()).record;
    renderAt("/history", api);
    const block = (
      await screen.findByRole("heading", { name: "Instant trials" })
    ).closest("section") as HTMLElement;
    expect(block.textContent).toContain(
      `Your record: 6 trials, ${pct(record.mean_p ?? 0)} on average, 1 waiting for a photo. Chance is 50%.`,
    );
    // An account with no instant trial has no such block.
    const plain = renderAt("/history");
    await within(plain.container).findByText("Skill number");
    expect(
      within(plain.container).queryByRole("heading", {
        name: "Instant trials",
      }),
    ).toBeNull();
  });

  it("reads the pages that the sky can hold, and more for the list", async () => {
    const { api: base, twin } = world(80);
    const { view } = await facts(twin);
    let reads = 0;
    const api: Api = {
      ...base,
      getInstantTrials: (before?: number) => {
        reads += 1;
        return base.getInstantTrials(before);
      },
    };
    renderAt("/history", api);
    const sky = await screen.findByRole("region", { name: SKY });
    // The mock gives 12 trials a page. Six pages hold the 60 results
    // that the sky can hold; the seventh page is not read.
    expect(reads).toBe(6);
    // Each mode keeps its half of the sky when it has that many.
    const days = sky.querySelectorAll('[data-kind="day"]').length;
    expect(days).toBeGreaterThan(0);
    expect(starsOf(sky, MIXED)).toHaveLength(SKY_DAYS);
    expect(sky.querySelectorAll(".sky-star.is-instant")).toHaveLength(
      SKY_DAYS - days,
    );
    // The caption of the sky and the caption of the chart say it.
    expect(
      screen.getAllByText(new RegExp(`your latest ${SKY_DAYS} results`)),
    ).toHaveLength(2);
    const list = screen
      .getByText("Every result")
      .closest("section") as HTMLElement;
    expect(list.querySelectorAll("tbody tr")).toHaveLength(12);
    const more = within(list).getByRole("button", { name: "Show more" });
    fireEvent.click(more);
    expect(list.querySelectorAll("tbody tr")).toHaveLength(36);
    fireEvent.click(more);
    fireEvent.click(more);
    expect(list.querySelectorAll("tbody tr")).toHaveLength(84);
    expect(reads).toBe(6);
    // One more step is beyond the trials that are in: the last page
    // comes, and the list holds each day and each trial.
    fireEvent.click(more);
    await waitFor(() => expect(reads).toBe(7));
    await waitFor(() =>
      expect(list.querySelectorAll("tbody tr")).toHaveLength(
        80 + view.days.length + view.not_scored.length,
      ),
    );
    expect(
      within(list).queryByRole("button", { name: "Show more" }),
    ).toBeNull();
    // The sky did not change: it held the latest results before.
    expect(starsOf(sky, MIXED)).toHaveLength(SKY_DAYS);
  });
});

describe("the median", () => {
  it("is the middle value, or the mean of the two middle values", () => {
    expect(median([])).toBeUndefined();
    expect(median([3])).toBe(3);
    expect(median([1, 9, 5])).toBe(5);
    expect(median([0.8079, 0.0985, 0.9911, 0.9688])).toBeCloseTo(0.88835);
  });
});

describe("the luck sentence", () => {
  it("reads the tail probability in plain words", () => {
    expect(luckSentence(0.258)).toBe(
      "Luck alone does at least this well about 26% of the time.",
    );
    expect(luckSentence(0.0004)).toMatch(/less than 1 time in 1,000/);
    expect(luckSentence(0.004)).toMatch(/less than 1%/);
    expect(luckSentence(0.995)).toMatch(/almost every time/);
  });
});
