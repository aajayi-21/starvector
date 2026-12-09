/**
 * The live fetch adapter (spec W1 §6 and the §7 surfaces spec S2
 * made live). Relative URLs only — the dev proxy and same-origin
 * serving both work unchanged. No retries and no fallbacks: a
 * failed call throws ApiError and the screen shows it (§8).
 */

import type { Api } from "./client";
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
  RefusalBody,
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
import { ApiError } from "./types";

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(url, init);
  } catch {
    throw new ApiError(0);
  }
  if (!response.ok) {
    let body: RefusalBody = {};
    try {
      body = (await response.json()) as RefusalBody;
    } catch {
      // A non-JSON error body keeps the bare status.
    }
    throw new ApiError(response.status, body.cause, body.detail);
  }
  return (await response.json()) as T;
}

function postJson<T>(url: string, payload: unknown): Promise<T> {
  return request<T>(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function makeRealApi(): Api {
  return {
    getDay(): Promise<DayView> {
      return request<DayView>("/api/day");
    },
    submit(day: string, record: WireRecord): Promise<SubmissionAck> {
      // The day rides the query and not the record: stored bytes stay
      // as they were (spec PL1 §2).
      return postJson<SubmissionAck>(
        `/api/submission?day=${encodeURIComponent(day)}`,
        record,
      );
    },
    getReveal(day?: string): Promise<RevealView> {
      return request<RevealView>(
        day === undefined
          ? "/api/reveal"
          : `/api/reveal?day=${encodeURIComponent(day)}`,
      );
    },
    imageUrl(imageId: string): string {
      return `/image/${imageId}`;
    },
    startDay(): Promise<{ ok: boolean }> {
      // No body: the server reads the session and its own clock (spec
      // R1 §4).
      return request<{ ok: boolean }>("/api/day/start", { method: "POST" });
    },
    getRevealedDays(): Promise<RevealedDays> {
      return request<RevealedDays>("/api/days");
    },
    getInstant(): Promise<InstantView> {
      return request<InstantView>("/api/instant");
    },
    startInstant(): Promise<InstantOpen> {
      return request<InstantOpen>("/api/instant/start", { method: "POST" });
    },
    sendInstant(
      date: string,
      trialId: string,
      record: WireRecord,
    ): Promise<InstantReceipt> {
      return postJson<InstantReceipt>(
        `/api/instant/${encodeURIComponent(date)}/${encodeURIComponent(trialId)}/send`,
        record,
      );
    },
    getInstantTrial(date: string, trialId: string): Promise<InstantTrial> {
      return request<InstantTrial>(
        `/api/instant/${encodeURIComponent(date)}/${encodeURIComponent(trialId)}`,
      );
    },
    getInstantTrials(before?: number): Promise<InstantTrialsPage> {
      const cursor = before === undefined ? "" : `?before=${before}`;
      return request<InstantTrialsPage>(`/api/instant/trials${cursor}`);
    },
    getPublicTrial(date: string, trialId: string): Promise<PublicTrial> {
      return request<PublicTrial>(
        `/api/trial/${encodeURIComponent(date)}/${encodeURIComponent(trialId)}`,
      );
    },
    guestChallengeUrl(): string | null {
      return "/api/guest/challenge";
    },
    makeGuest(agreesPublic: boolean, proof?: string): Promise<GuestAck> {
      return postJson<GuestAck>("/api/guest", {
        agrees_public: agreesPublic,
        ...(proof === undefined ? {} : { proof }),
      });
    },
    getHistory(): Promise<HistoryView> {
      return request<HistoryView>("/api/history");
    },
    getLeaderboard(day?: string): Promise<LeaderboardView> {
      return request<LeaderboardView>(
        day === undefined
          ? "/api/leaderboard"
          : `/api/leaderboard?day=${encodeURIComponent(day)}`,
      );
    },
    getSkillLeaderboard(): Promise<SkillBoardView> {
      // No credentials option: fetch defaults to same-origin, thus
      // the session cookie rides and the client handles no
      // credential (spec M1 §9).
      return request<SkillBoardView>("/api/leaderboard/skill");
    },
    getSubmission(day: string): Promise<StoredSubmission> {
      return request<StoredSubmission>(
        `/api/submission?day=${encodeURIComponent(day)}`,
      );
    },
    getSends(day: string, before?: number): Promise<SendsPage> {
      const cursor = before === undefined ? "" : `&before=${before}`;
      return request<SendsPage>(
        `/api/sends?day=${encodeURIComponent(day)}${cursor}`,
      );
    },
    getMe(): Promise<MeView> {
      return request<MeView>("/api/me");
    },
    putAccount(description: string): Promise<AccountAck> {
      return request<AccountAck>("/api/account", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ description }),
      });
    },
    putAvatar(image: Blob): Promise<AvatarAck> {
      // Raw bytes, no form encoding — the server reads the magic
      // bytes and ignores any declared type.
      return request<AvatarAck>("/api/account/avatar", {
        method: "PUT",
        body: image,
      });
    },
    deleteAvatar(): Promise<AvatarAck> {
      return request<AvatarAck>("/api/account/avatar", {
        method: "DELETE",
      });
    },
    avatarUrl(player: string, avatarHash: string): string {
      // The hash is the cache-busting key: a new picture changes
      // the URL and no stale copy survives an edit.
      return `/api/avatar/${encodeURIComponent(player)}?v=${avatarHash.slice(0, 8)}`;
    },
    postConsent(notice: number): Promise<ConsentAck> {
      // JSON with its media type, as each credential POST (spec A2 §8).
      return postJson<ConsentAck>("/api/account/consent", { notice });
    },
    getDoor(): Promise<DoorView> {
      return request<DoorView>("/api/door");
    },
    postDoor(
      player: string,
      displayName?: string,
      operatorToken?: string,
    ): Promise<DoorAck> {
      return request<DoorAck>("/api/door", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...(operatorToken === undefined || operatorToken === ""
            ? {}
            : { Authorization: `Bearer ${operatorToken}` }),
        },
        body: JSON.stringify({
          player,
          ...(displayName === undefined ? {} : { display_name: displayName }),
        }),
      });
    },
    getAbout(): Promise<AboutView> {
      return request<AboutView>("/api/about");
    },
    getSessions(): Promise<SessionsView> {
      return request<SessionsView>("/api/sessions");
    },
    removeSession(id: string): Promise<{ removed: number }> {
      return request<{ removed: number }>(
        `/api/sessions/${encodeURIComponent(id)}`,
        { method: "DELETE" },
      );
    },
    signOutOthers(): Promise<{ removed: number }> {
      return postJson<{ removed: number }>("/api/sessions/others/signout", {});
    },
    signOut(): Promise<{ signed_out: boolean }> {
      return postJson<{ signed_out: boolean }>("/api/session/signout", {});
    },
    issueDeviceCode(): Promise<DeviceCodeView> {
      return postJson<DeviceCodeView>("/api/device-code", {});
    },
    redeemDeviceCode(code: string): Promise<SignInAck> {
      return postJson<SignInAck>("/api/device-code/redeem", { code });
    },
    exportUrl(): string {
      return "/api/me/export";
    },
    // Spec A2 §8. Each credential POST is JSON with its media type,
    // which the server wants, and the browser adds the Origin header
    // the server compares with the host. No credential goes in a URL.
    getSignup(): Promise<SignupView> {
      return request<SignupView>("/api/signup");
    },
    signupChallengeUrl(): string | null {
      return "/api/signup/challenge";
    },
    signUp(
      username: string,
      password: string,
      agreesPublic: boolean,
      proof?: string,
    ): Promise<RecoveryAck> {
      return postJson<RecoveryAck>("/api/signup", {
        username,
        password,
        agrees_public: agreesPublic,
        ...(proof === undefined ? {} : { proof }),
      });
    },
    signIn(username: string, password: string): Promise<SignInAck> {
      return postJson<SignInAck>("/api/signin", { username, password });
    },
    recover(
      username: string,
      recoveryCode: string,
      password: string,
    ): Promise<RecoveryAck> {
      return postJson<RecoveryAck>("/api/recover", {
        username,
        recovery_code: recoveryCode,
        password,
      });
    },
    setPassword(
      password: string,
      currentPassword?: string,
    ): Promise<PasswordAck> {
      return postJson<PasswordAck>("/api/account/password", {
        ...(currentPassword === undefined
          ? {}
          : { current_password: currentPassword }),
        password,
      });
    },
    newRecoveryCode(currentPassword: string): Promise<RecoveryCodeAck> {
      return postJson<RecoveryCodeAck>("/api/account/recovery-code", {
        current_password: currentPassword,
      });
    },
    stopOperatorCode(): Promise<{ stopped: boolean }> {
      return request<{ stopped: boolean }>("/api/account/recovery-code/stop", {
        method: "POST",
      });
    },
    deleteAccount(username: string, password: string): Promise<DeletedAck> {
      return postJson<DeletedAck>("/api/account/delete", {
        username,
        password,
      });
    },
  };
}
