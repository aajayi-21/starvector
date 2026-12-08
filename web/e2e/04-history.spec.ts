import { expect, type Page, test } from "@playwright/test";

import { blockExternalHosts, signIn } from "./helpers";

// The fixture server is serial and holds its records: 02-instant plays
// one instant trial for this account before this file. Each count here
// comes from the two answers of the server, so the file holds with or
// without that trial.

interface TrialRow {
  date: string;
  trial_id: string;
  status: string;
  p: number | null;
  trial: { target_rank: number; decoy_count: number } | null;
}

/** The days and the instant trials of the account, from the server. */
async function serverFacts(page: Page) {
  const history = await (
    await page.request.get("http://127.0.0.1:8199/api/history")
  ).json();
  const answer = await page.request.get(
    "http://127.0.0.1:8199/api/instant/trials",
  );
  expect(answer.status()).toBe(200);
  expect(answer.headers()["cache-control"]).toBe("private, no-store");
  const instant = await answer.json();
  const trials: TrialRow[] = instant.trials;
  // The fixture has less than one page of trials.
  expect(instant.next_before).toBeNull();
  const settled = trials.filter((row) => row.status === "settled");
  return { history, instant, trials, settled };
}

const STARS = /^Your (days|results), the oldest first$/;

test("your results render the live numbers", async ({ page }) => {
  await signIn(page);
  await blockExternalHosts(page);
  const { history: expected, trials } = await serverFacts(page);
  expect(expected.days.length).toBeGreaterThan(0);
  const theta = expected.skill?.theta.toFixed(2);
  expect(theta).toBeDefined();

  await page.goto("/history");
  await expect(
    page.getByRole("heading", { name: "Skill number" }),
  ).toBeVisible();
  await expect(page.getByText(theta as string, { exact: true })).toBeVisible();
  // The hit number of spec AG1 shows the server's value.
  await expect(page.getByTestId("hit-number")).toHaveText(
    expected.skill.hit_number.toFixed(2),
  );
  // The list holds each day and each instant trial, 12 rows at first.
  const table = page.locator("section.days");
  await expect(table.locator("tbody tr")).toHaveCount(
    Math.min(12, expected.days.length + trials.length),
  );
  await expect(
    table.getByRole("link", { name: "Details" }).first(),
  ).toBeVisible();
  // The filter governs the list and no number.
  await page.getByRole("link", { name: "Daily", exact: true }).click();
  await expect(page).toHaveURL(/\/history\?kind=daily$/);
  await expect(table.locator("tbody tr")).toHaveCount(
    Math.min(12, expected.days.length),
  );
  await expect(page.getByTestId("instant-row")).toHaveCount(0);
  await expect(page.getByText(theta as string, { exact: true })).toBeVisible();
  await expect(page.getByTestId("hit-number")).toHaveText(
    expected.skill.hit_number.toFixed(2),
  );
});

test("the sky holds a star for each day and opens one", async ({ page }) => {
  await signIn(page);
  await blockExternalHosts(page);
  const { history: expected, settled } = await serverFacts(page);
  const newest = expected.days[0];
  const beaten = `You beat ${Math.floor(newest.p * 100 + 1e-9)}% of the photos`;

  await page.goto("/history");
  // By default the sky holds the two modes: one star for each day and
  // each settled instant trial, 60 at most (sky/core.ts).
  await expect(
    page.getByRole("group", { name: STARS }).getByRole("button"),
  ).toHaveCount(Math.min(expected.days.length + settled.length, 60));
  // The filter in the corner shows the days alone.
  await page.getByRole("link", { name: "Daily", exact: true }).click();
  const stars = page
    .getByRole("group", { name: "Your days, the oldest first" })
    .getByRole("button");
  await expect(stars).toHaveCount(Math.min(expected.days.length, 60));
  // The words of a day are out of sight, and empty, until a day opens.
  const plate = page.locator(".sky-plate");
  await expect(plate).toBeEmpty();

  // The keyboard opens a day. The newest day is the last star.
  await stars.last().focus();
  await page.keyboard.press("Enter");
  await expect(plate).toContainText(beaten);
  await expect(
    plate.getByRole("link", { name: "Photo and details" }),
  ).toHaveAttribute("href", `/reveal?day=${newest.day}`);
  await page.keyboard.press("Escape");
  await expect(plate).toBeEmpty();

  // A pointer opens a day too, with a press on its star.
  const box = await stars.last().boundingBox();
  if (box === null) {
    throw new Error("the star has no place on the screen");
  }
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
  await expect(plate).toContainText(beaten);

  // A scroll leaves the sky: the day closes, and the numbers follow.
  await page.locator("#days-heading").scrollIntoViewIfNeeded();
  await expect(plate).toBeEmpty();
  await expect(
    page.getByRole("heading", { name: "Skill number" }),
  ).toBeVisible();
});

// Spec IM1 §24, ruling of 2026-12-07. 02-instant plays the trial.
test("an instant trial has its star, and opens as a day does", async ({
  page,
}) => {
  await signIn(page);
  await blockExternalHosts(page);
  const { history, instant, settled } = await serverFacts(page);
  expect(settled.length).toBeGreaterThan(0);
  const newest = settled[0] as TrialRow;
  const percent = Math.floor((newest.p as number) * 100 + 1e-9);

  await page.goto("/history?kind=instant");
  const stars = page
    .getByRole("group", { name: "Your results, the oldest first" })
    .getByRole("button");
  await expect(stars).toHaveCount(Math.min(settled.length, 60));
  await expect(page.locator(".sky-star.is-instant")).toHaveCount(
    Math.min(settled.length, 60),
  );
  // No star of a trial has the halo of the best result.
  await expect(page.locator(".sky-star.is-best")).toHaveCount(0);

  // The words over the star: the date, the time, and the result.
  const box = await stars.last().boundingBox();
  if (box === null) {
    throw new Error("the star has no place on the screen");
  }
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  await expect(page.locator(".sky-label")).toHaveText(
    new RegExp(`\\d{1,2}:\\d{2}.* · ${percent}%$`),
  );

  // The opened trial says what an opened day says.
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
  const plate = page.locator(".sky-plate");
  await expect(plate).toContainText("Instant trial");
  await expect(plate).toContainText(`You beat ${percent}% of the photos`);
  const rank = newest.trial?.target_rank as number;
  const pool = (newest.trial?.decoy_count as number) + 1;
  await expect(plate).toContainText(
    new RegExp(`${rank}(st|nd|rd|th) of ${pool} photos`),
  );
  await expect(
    plate.getByRole("img", { name: /Guessing averages 50%/ }),
  ).toBeVisible();
  // The fixture world is a development pool: a trial has no public
  // page, so the plate has no link.
  await expect(plate.getByRole("link")).toHaveCount(0);
  await page.keyboard.press("Escape");
  await expect(plate).toBeEmpty();

  // The record stands in its own block, and no daily number reads it.
  const block = page.locator("section.instant-numbers");
  await expect(
    block.getByRole("heading", { name: "Instant trials" }),
  ).toBeVisible();
  await expect(block).toContainText(
    `Your record: ${instant.record.sent} ${instant.record.sent === 1 ? "trial" : "trials"}`,
  );
  await expect(
    page.getByText(history.skill.theta.toFixed(2), { exact: true }),
  ).toBeVisible();
  await expect(page.getByTestId("instant-row")).toHaveCount(
    Math.min(12, settled.length),
  );

  // `Both` puts the days back, and a range with no result says so.
  await page.getByRole("link", { name: "Both", exact: true }).click();
  await expect(page).toHaveURL(/\/history$/);
  await expect(
    page.getByRole("group", { name: STARS }).getByRole("button"),
  ).toHaveCount(Math.min(history.days.length + settled.length, 60));
  await page.goto("/history?to=2001-01-01");
  await expect(
    page.getByText("No results match this filter.").first(),
  ).toBeVisible();
  await page.getByRole("link", { name: "Show all results" }).click();
  await expect(
    page.getByRole("group", { name: STARS }).getByRole("button"),
  ).toHaveCount(Math.min(history.days.length + settled.length, 60));
});

test("the filter is one button on a phone", async ({ page }) => {
  await signIn(page);
  await blockExternalHosts(page);
  const { history } = await serverFacts(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/history");
  await expect(
    page.getByRole("link", { name: "Daily", exact: true }),
  ).toHaveCount(0);
  const toggle = page.getByRole("button", { name: /^Filter/ });
  await toggle.click();
  await page.getByRole("link", { name: "Daily", exact: true }).click();
  await expect(page).toHaveURL(/\/history\?kind=daily$/);
  await expect(
    page
      .getByRole("group", { name: "Your days, the oldest first" })
      .getByRole("button"),
  ).toHaveCount(Math.min(history.days.length, 60));
  // The button says that a filter is on.
  await expect(toggle).toHaveText(/Filter\s*\(on\)/);
  // The page has no sideways scroll with the panel open.
  const wide = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth,
  );
  expect(wide).toBe(false);
});

test("keyboard focus lands on the top bar with a visible ring", async ({
  page,
}) => {
  await signIn(page);
  await blockExternalHosts(page);
  await page.goto("/history");
  await page.locator("body").click({ position: { x: 5, y: 300 } });
  await page.keyboard.press("Tab");
  const focused = page.locator(":focus");
  await expect(focused).toBeVisible();
  const outline = await focused.evaluate(
    (el) => getComputedStyle(el).outlineStyle,
  );
  expect(outline).not.toBe("none");
});
