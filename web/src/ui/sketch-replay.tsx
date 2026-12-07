/**
 * The replay of the player's own sketch, with its controls (spec SS1
 * §6.1): the sketch draws itself, `Replay` plays it again, and two
 * controls save the replay as a GIF or as a video. The file is made on
 * this device and shows the sketch alone: no score, no code, and no
 * word of the send.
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

export function SketchReplay(props: {
  /** The day of the send, for the name of a saved file. */
  day: string;
  /** The name of the day in the reader's zone, for the share text. */
  dateLine: string;
  strokes: ReadonlyArray<ReplayStroke>;
}): React.JSX.Element {
  // The points and the colors alone go on, as for the image of the
  // sketch: no group and no label of the send is in a replay.
  const strokes = useMemo(
    () =>
      props.strokes.map(
        (stroke): ReplayStroke =>
          stroke.color === undefined
            ? { points: stroke.points }
            : { points: stroke.points, color: stroke.color },
      ),
    [props.strokes],
  );
  const [play, setPlay] = useState(0);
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
        fileName: replayFileName(props.day, blob.type),
        shareText: `My sketch for Starvector, ${props.dateLine}.`,
      });
      setStatus(outcome === "cancelled" ? "idle" : outcome);
    } catch {
      setStatus("failed");
    }
  }

  return (
    <>
      <div className="sent-sketch" aria-hidden="true">
        <AnimatedReplay strokes={strokes} play={play} />
      </div>
      <div className="sent-replay">
        <button
          type="button"
          className="btn btn-ghost"
          aria-label="Replay your sketch"
          onClick={() => setPlay((count) => count + 1)}
        >
          <ArrowCounterClockwise size={18} aria-hidden="true" />
          <span>Replay</span>
        </button>
        <button
          type="button"
          className="btn btn-ghost"
          aria-label="Save the replay as a GIF"
          disabled={busy}
          onClick={() =>
            void save(() => renderReplayGif(strokes), "making-gif")
          }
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
            status === "failed"
              ? "share-status share-status-bad"
              : "share-status"
          }
          role="status"
          aria-live="polite"
        >
          {STATUS_TEXT[status]}
        </span>
      </div>
    </>
  );
}
