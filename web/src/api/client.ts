/**
 * The Api interface the screens consume (spec W1 §6) and the
 * composite wiring. Spec S2 made the §7 contract live, thus the
 * composite serves the live adapter outright and the mock stays
 * for the full-mock mode. No screen holds a URL.
 */

import { createContext, useContext } from "react";
import type {
  AboutView,
  AccountAck,
  AvatarAck,
  ConsentAck,
  DayView,
  DeletedAck,
  DeviceCodeView,
  DoorAck,
  DoorView,
  GuestAck,
  HistoryView,
  InstantOpen,
  InstantReceipt,
  InstantTrial,
  InstantTrialsPage,
  InstantView,
  LeaderboardView,
  MeView,
  PasswordAck,
  PublicTrial,
  RecoveryAck,
  RecoveryCodeAck,
  RevealedDays,
  RevealView,
  SendsPage,
  SessionsView,
  SignInAck,
  SignupView,
  SkillBoardView,
  StoredSubmission,
  SubmissionAck,
  WireRecord,
} from "./types";

export interface DayApi {
  getDay(): Promise<DayView>;
  /** The day it was composed for: a mismatch is a 409 (spec PL1 §2). */
  submit(day: string, record: WireRecord): Promise<SubmissionAck>;
  /** No argument: the latest day. With a day: that day's reveal. */
  getReveal(day?: string): Promise<RevealView>;
  imageUrl(imageId: string): string;
  /**
   * Tells the server that the drawing screen shows the open day (spec
   * R1 §4). The server records the first one for each player and each
   * day with its own clock, and the answer is one constant body.
   */
  startDay(): Promise<{ ok: boolean }>;
}

/** The revealed days: the row of days of Play and of the leaderboard. */
export interface DaysApi {
  getRevealedDays(): Promise<RevealedDays>;
}

/**
 * The instant trial (spec IM1 §12.3). An account or a guest is the
 * caller. Each other caller gets the constant 401, and a server with
 * instant trials off gives the constant 404.
 */
export interface InstantApi {
  getInstant(): Promise<InstantView>;
  /** Makes a trial, or gives the open one of the caller. */
  startInstant(): Promise<InstantOpen>;
  sendInstant(
    date: string,
    trialId: string,
    record: WireRecord,
  ): Promise<InstantReceipt>;
  getInstantTrial(date: string, trialId: string): Promise<InstantTrial>;
  /**
   * The instant trials of an account, the newest first, each with its
   * sketch (spec IM1 §24). An account alone is the caller: a guest gets
   * the constant 401. `before` is the cursor of an earlier page.
   */
  getInstantTrials(before?: number): Promise<InstantTrialsPage>;
  /**
   * The public page of one settled trial (spec IM1 §10). No identity:
   * each reader gets it, and the constant 404 for a trial that is not
   * public.
   */
  getPublicTrial(date: string, trialId: string): Promise<PublicTrial>;
}

/** Guest play (spec IM1 §7): a cookie of the browser is the identity. */
export interface GuestApi {
  /**
   * Where the guest gate reads its proof-of-work challenge, or `null`
   * in a world with no server to sign one.
   */
  guestChallengeUrl(): string | null;
  /**
   * Makes a guest, or records the agreement of the guest of this
   * browser to the current notice. `proof` is the payload of the
   * solved challenge; a browser with a guest needs none.
   */
  makeGuest(agreesPublic: boolean, proof?: string): Promise<GuestAck>;
}

export interface HistoryApi {
  getHistory(): Promise<HistoryView>;
}

export interface LeaderboardApi {
  /** No argument: the newest revealed day (spec M1 §8). */
  getLeaderboard(day?: string): Promise<LeaderboardView>;
  getSkillLeaderboard(): Promise<SkillBoardView>;
}

export interface ArchiveApi {
  getSubmission(day: string): Promise<StoredSubmission>;
}

/**
 * The sends of a day, as sketches alone (spec SS1 §7). Send, then see:
 * a day that is not revealed answers a caller whose own send of that
 * day is stored, and the constant 404 for each other caller.
 */
export interface SendsApi {
  /** `before` is the cursor of an earlier page's `next_before`. */
  getSends(day: string, before?: number): Promise<SendsPage>;
}

export interface AccountApi {
  getMe(): Promise<MeView>;
  putAccount(description: string): Promise<AccountAck>;
  /** The body is the raw image bytes - downscaled client-side. */
  putAvatar(image: Blob): Promise<AvatarAck>;
  deleteAvatar(): Promise<AvatarAck>;
  /** The hash rides the URL as the cache-busting key. */
  avatarUrl(player: string, avatarHash: string): string;
  /**
   * Records the caller's agreement to the notice that results are
   * public (spec R1 §3.2). `notice` is the version the screen showed:
   * a number that is not the server's current one is a 409.
   */
  postConsent(notice: number): Promise<ConsentAck>;
}

/** The open door (spec A1 §4): dev servers only, 404 elsewhere. */
export interface DoorApi {
  getDoor(): Promise<DoorView>;
  /** The server wants the operator token once a player exists. */
  postDoor(
    player: string,
    displayName?: string,
    operatorToken?: string,
  ): Promise<DoorAck>;
}

/** The season facts (spec BR1 §6): no session needed. */
export interface AboutApi {
  getAbout(): Promise<AboutView>;
}

/** Sessions, device codes, sign-out, and the data export (BR1 §4–5). */
export interface SessionApi {
  getSessions(): Promise<SessionsView>;
  removeSession(id: string): Promise<{ removed: number }>;
  signOutOthers(): Promise<{ removed: number }>;
  signOut(): Promise<{ signed_out: boolean }>;
  issueDeviceCode(): Promise<DeviceCodeView>;
  redeemDeviceCode(code: string): Promise<SignInAck>;
  /** A same-origin URL the browser downloads as a file. */
  exportUrl(): string;
}

/**
 * Accounts with a username and a password (spec A2 §8). A password
 * and a recovery code travel in a POST body alone, never in a URL.
 */
export interface CredentialApi {
  /** 200 when the server makes accounts; the constant 404 when not. */
  getSignup(): Promise<SignupView>;
  /**
   * Where the sign-up form reads its proof-of-work challenge (spec PW1
   * §4), or `null` in a world with no server to sign one.
   */
  signupChallengeUrl(): string | null;
  /**
   * `agreesPublic` is the agreement to the notice that results are
   * public (spec R1 §3.2). The server makes no account without it.
   * `proof` is the payload of the solved challenge (spec PW1 §3.2):
   * the server makes no account without one, and the mock world
   * accepts each sign-up with or without it.
   */
  signUp(
    username: string,
    password: string,
    agreesPublic: boolean,
    proof?: string,
  ): Promise<RecoveryAck>;
  signIn(username: string, password: string): Promise<SignInAck>;
  /** Replaces the password and answers with a new recovery code. */
  recover(
    username: string,
    recoveryCode: string,
    password: string,
  ): Promise<RecoveryAck>;
  /**
   * No current password: the first password of a player from before
   * spec A2, and the answer then holds the first recovery code.
   */
  setPassword(password: string, currentPassword?: string): Promise<PasswordAck>;
  newRecoveryCode(currentPassword: string): Promise<RecoveryCodeAck>;
  /** Removes the operator's code; the session alone is sufficient. */
  stopOperatorCode(): Promise<{ stopped: boolean }>;
  /**
   * Deletes the caller's account (spec MD1 §4.3). The username typed
   * again and the password; the answer removes the cookie.
   */
  deleteAccount(username: string, password: string): Promise<DeletedAck>;
}

export type Api = DayApi &
  DaysApi &
  InstantApi &
  GuestApi &
  HistoryApi &
  LeaderboardApi &
  ArchiveApi &
  SendsApi &
  AccountApi &
  DoorApi &
  AboutApi &
  SessionApi &
  CredentialApi;

export type ApiMode = "composite" | "mock";

/**
 * The composite: every surface is live (spec S2 made the §7
 * contract real). Full-mock mode serves everything from the mock
 * adapter — offline UI work and tests.
 */
export function composeApi(live: Api, mock: Api, mode: ApiMode): Api {
  return mode === "mock" ? mock : live;
}

export const ApiContext = createContext<Api | null>(null);

export function useApi(): Api {
  const api = useContext(ApiContext);
  if (api === null) {
    throw new Error("useApi called without an ApiContext provider");
  }
  return api;
}
