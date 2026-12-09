/**
 * The replay of a sketch, with its controls (spec SS1 §6.1): the
 * sketch draws itself, `Replay` plays it again, and two controls save
 * the replay as a GIF or as a video. The file is made on this device
 * and shows the sketch alone: no score, no code, and no word of the
 * send.
 *
 * Four screens show it: the view after a daily send, the result of an
 * instant trial, the results of a day, and the page of one instant
 * trial. Each screen puts the picture and the controls in its own
 * layout, so the controls are a part of their own (`ReplayControls`),
 * and the screen holds the count of the plays.
 */

import { ArrowCounterClockwise, DownloadSimple } from "@phosphor-icons/react";
import { useMemo, useState } from "react";

import {
  renderReplayGif,
  renderReplayVideo,
  replayFileName,
  videoType,
} from "../share/replay-export";
import { deliverShareImage } from "../share/share";
import type { ReplayStroke } from "../sketch/replay";
import { AnimatedReplay } from "../sketch/replay-canvas";

type Status =
  | "idle"
  | "making-gif"
  | "recording"
  | "shared"
  | "saved"
  | "failed";

const STATUS_TEXT: Record<Status, string> = {
  idle: "",
  "making-gif": "Making the GIF…",
  recording: "Recording the video…",
  shared: "Shared.",
  saved: "Replay saved.",
  failed: "Couldn't make the file. Try again.",
};

/**
 * The strokes of a replay: the points and the colors alone, as for the
 * image of the sketch. No group and no label of the send goes on.
 */
export function replayStrokes(
  strokes: ReadonlyArray<ReplayStroke>,
): ReplayStroke[] {
  return strokes.map(
    (stroke): ReplayStroke =>
      stroke.color === undefined
        ? { points: stroke.points }
        : { points: stroke.points, color: stroke.color },
  );
}

/**
 * The controls of a replay: play it again, and save it as a GIF or as
 * a video. `strokes` are the strokes of `replayStrokes`, the same ones
 * that the picture of the screen draws.
 */
export function ReplayControls(props: {
  strokes: ReadonlyArray<ReplayStroke>;
  /** The UTC date of the send, for the name of a saved file. */
  date: string;
  /** The words that go with a shared file: no score and no code. */
  shareText: string;
  /** The reader asked for one more play. */
  onReplay: () => void;
  /**
   * Whose sketch the controls name: `your` on a screen of the player's
   * own results (the default), and `the` on a public page, where the
   * reader can be a different person.
   */
  whose?: "your" | "the";
  /** A class of the screen, for the place of the controls. */
  className?: string;
}): React.JSX.Element {
  const { strokes } = props;
  const [status, setStatus] = useState<Status>("idle");
  // What the browser can record does not change while the page is open.
  const video = useMemo(() => videoType(), []);
  const busy = status === "making-gif" || status === "recording";

  async function save(
    make: () => Promise<Blob>,
    working: Status,
  ): Promise<void> {
    setStatus(working);
    try {
      const blob = await make();
      const outcome = await deliverShareImage(blob, {
        fileName: replayFileName(props.date, blob.type),
        shareText: props.shareText,
      });
      setStatus(outcome === "cancelled" ? "idle" : outcome);
    } catch {
      setStatus("failed");
    }
  }

  return (
    <div
      className={
        props.className === undefined
          ? "replay-controls"
          : `replay-controls ${props.className}`
      }
    >
      <button
        type="button"
        className="btn btn-ghost"
        aria-label={`Replay ${props.whose ?? "your"} sketch`}
        onClick={props.onReplay}
      >
        <ArrowCounterClockwise size={18} aria-hidden="true" />
        <span>Replay</span>
      </button>
      <button
        type="button"
        className="btn btn-ghost"
        aria-label="Save the replay as a GIF"
        disabled={busy}
        onClick={() => void save(() => renderReplayGif(strokes), "making-gif")}
      >
        <DownloadSimple size={18} aria-hidden="true" />
        <span>Save as GIF</span>
      </button>
      {video === null ? null : (
        <button
          type="button"
          className="btn btn-ghost"
          aria-label="Save the replay as a video"
          disabled={busy}
          onClick={() =>
            void save(() => renderReplayVideo(strokes, video), "recording")
          }
        >
          <DownloadSimple size={18} aria-hidden="true" />
          <span>Save as video</span>
        </button>
      )}
      <span
        className={
          status === "failed" ? "share-status share-status-bad" : "share-status"
        }
        role="status"
        aria-live="polite"
      >
        {STATUS_TEXT[status]}
      </span>
    </div>
  );
}

/**
 * The replay of the view after a daily send: the picture, then the
 * controls. The strokes come from the record that the device kept.
 */
export function SketchReplay(props: {
  /** The day of the send, for the name of a saved file. */
  day: string;
  /** The name of the day in the reader's zone, for the share text. */
  dateLine: string;
  strokes: ReadonlyArray<ReplayStroke>;
}): React.JSX.Element {
  const strokes = useMemo(() => replayStrokes(props.strokes), [props.strokes]);
  const [play, setPlay] = useState(0);
  return (
    <>
      <div className="sent-sketch" aria-hidden="true">
        <AnimatedReplay strokes={strokes} play={play} />
      </div>
      <ReplayControls
        className="sent-replay"
        strokes={strokes}
        date={props.day}
        shareText={`My sketch for Starvector, ${props.dateLine}.`}
        onReplay={() => setPlay((count) => count + 1)}
      />
    </>
  );
}
