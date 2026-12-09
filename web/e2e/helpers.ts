import { pbkdf2Sync } from "node:crypto";

import type { APIRequestContext, Locator, Page } from "@playwright/test";
import { expect } from "@playwright/test";

/** Kept equal to serve_fixture.py by hand. */
export const SERVER = "http://127.0.0.1:8199";
export const OPERATOR_TOKEN = "e2e-operator-token";
export const OPERATOR_HEADERS = {
  Authorization: `Bearer ${OPERATOR_TOKEN}`,
};
/**
 * The sessions the fixture plants, with pinned secrets (spec BR1 §4:
 * the cookie holds a session and no credential). Kept equal to
 * serve_fixture.py SESSION_SECRETS by hand.
 */
export const SESSIONS = {
  ade: `ade.${"3".repeat(43)}`,
  bru: `bru.${"4".repeat(43)}`,
};

/**
 * Plant a session cookie, in the manner a sign-in does.
 *
 * The fixture stores players, so every player surface refuses
 * without one. Cookies ignore ports, thus a single 127.0.0.1 entry
 * covers the app on 4173 and the server on 8199 — which is why
 * `page.request` calls at the server keep working.
 *
 * This is the ambient path. The server's own Set-Cookie is exercised
 * by the specs that sign a browser in for real: with a device code,
 * with the dev door, and with a username and a password (spec A2).
 */
export async function signIn(
  page: Page,
  session: string = SESSIONS.ade,
): Promise<void> {
  await page.context().addCookies([
    {
      name: "sv_session",
      value: session,
      domain: "127.0.0.1",
      path: "/",
    },
  ]);
}

/** The offline posture: anything off-loopback is aborted. */
export async function blockExternalHosts(page: Page): Promise<void> {
  await page.route("**/*", (route) => {
    const url = new URL(route.request().url());
    if (url.hostname !== "127.0.0.1" && url.hostname !== "localhost") {
      return route.abort();
    }
    return route.continue();
  });
}

/** Draw one stroke across the sketch canvas in fractional coords. */
export async function drawStroke(
  page: Page,
  from: readonly [number, number],
  to: readonly [number, number],
): Promise<void> {
  const canvas = page.getByTestId("sketch-canvas");
  const box = await canvas.boundingBox();
  if (box === null) {
    throw new Error("the sketch canvas is not visible");
  }
  const at = (f: readonly [number, number]) =>
    [box.x + box.width * f[0], box.y + box.height * f[1]] as const;
  const [x0, y0] = at(from);
  const [x1, y1] = at(to);
  await page.mouse.move(x0, y0);
  await page.mouse.down();
  await page.mouse.move(x1, y1, { steps: 8 });
  await page.mouse.up();
}

export async function canvasPoint(
  page: Page,
  fraction: readonly [number, number],
): Promise<readonly [number, number]> {
  const box = await page.getByTestId("sketch-canvas").boundingBox();
  if (box === null) {
    throw new Error("the sketch canvas is not visible");
  }
  return [
    box.x + box.width * fraction[0],
    box.y + box.height * fraction[1],
  ] as const;
}

/**
 * A payload that solves a new sign-up challenge of the fixture server
 * (spec PW1 §3), for a spec that makes an account with a direct POST.
 * The fixture signs cheap challenges, so the loop ends in a few tries.
 * It derives keys as the widget does: PBKDF2-SHA-256 of the nonce and
 * the counter as a big-endian 32-bit integer.
 */
export async function solvedProof(request: APIRequestContext): Promise<string> {
  const answer = await request.get("/api/signup/challenge");
  if (answer.status() !== 200) {
    throw new Error(`no challenge: ${answer.status()}`);
  }
  const challenge = await answer.json();
  const parameters = challenge.parameters;
  const nonce = Buffer.from(parameters.nonce, "hex");
  const salt = Buffer.from(parameters.salt, "hex");
  for (let counter = 0; counter < 1_000_000; counter += 1) {
    const password = Buffer.alloc(nonce.length + 4);
    nonce.copy(password);
    password.writeUInt32BE(counter, nonce.length);
    const derivedKey = pbkdf2Sync(
      password,
      salt,
      parameters.cost,
      parameters.keyLength,
      "sha256",
    ).toString("hex");
    if (derivedKey.startsWith(parameters.keyPrefix)) {
      const payload = { challenge, solution: { counter, derivedKey } };
      return Buffer.from(JSON.stringify(payload)).toString("base64");
    }
  }
  throw new Error("the fixture challenge did not solve");
}

/** Where an element is in the window, and its size. */
export interface Place {
  x: number;
  y: number;
  width: number;
  height: number;
}

/** The place of a visible element. */
export async function placeOf(locator: Locator): Promise<Place> {
  await expect(locator).toBeVisible();
  const box = await locator.boundingBox();
  if (box === null) {
    throw new Error("the element has no box");
  }
  return box;
}

/**
 * Two places are one place: the element did not move and did not
 * change size. Half a pixel is the room for a rounded layout value.
 */
export function expectSamePlace(now: Place, before: Place): void {
  for (const side of ["x", "y", "width", "height"] as const) {
    expect(Math.abs(now[side] - before[side]), side).toBeLessThanOrEqual(0.5);
  }
}

/** True when the centre of the first place is inside the second. */
export function centreInside(inner: Place, outer: Place): boolean {
  const x = inner.x + inner.width / 2;
  const y = inner.y + inner.height / 2;
  return (
    x > outer.x &&
    x < outer.x + outer.width &&
    y > outer.y &&
    y < outer.y + outer.height
  );
}
