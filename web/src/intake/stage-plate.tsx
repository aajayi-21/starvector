/**
 * The plate that stands in the place of the canvas while a view of
 * Play has no canvas to draw on: before an instant trial has its code,
 * and on each view that holds a message (owner ruling of 2026-12-07,
 * spec IM1 §16). It has the size and the look of the canvas, and the
 * rail of tools stands dim on its edge, so the screen keeps one shape
 * from the plate to the canvas and nothing on it moves.
 *
 * The plate holds no canvas and no sketch. Its rail is a picture of
 * the tools: a reader of the page does not get it, and nothing in it
 * can be pressed.
 */

import {
  ArrowClockwise,
  ArrowCounterClockwise,
  Eraser,
  PencilSimple,
  Trash,
} from "@phosphor-icons/react";

import { PALETTE } from "../sketch/palette";

/** The tools of the canvas panel, as a dim picture with no control. */
function StageRail(): React.JSX.Element {
  return (
    <div className="tool-rail stage-rail" aria-hidden="true">
      <div className="tools">
        {[
          PencilSimple,
          Eraser,
          ArrowCounterClockwise,
          ArrowClockwise,
          Trash,
        ].map((Icon, index) => (
          // biome-ignore lint/suspicious/noArrayIndexKey: a fixed row of five icons.
          <span key={index} className="btn btn-icon tool">
            <Icon size={20} aria-hidden="true" />
          </span>
        ))}
      </div>
      <div className="swatches">
        {PALETTE.map((entry) => (
          <span
            key={entry.name}
            className="swatch"
            style={{ background: entry.display }}
          />
        ))}
      </div>
    </div>
  );
}

export function StagePlate(props: {
  /** The name of the plate for a reader of the page. */
  label: string;
  /** True while the view waits for its first read. */
  busy?: boolean;
  /** True for a message to read: its lines start at the left edge. */
  reading?: boolean;
  children: React.ReactNode;
}): React.JSX.Element {
  return (
    <section
      className="canvas-panel stage-plate"
      aria-label={props.label}
      aria-busy={props.busy === true ? true : undefined}
      data-testid="stage-plate"
    >
      <StageRail />
      <div className="canvas-holder stage-surface">
        <div
          className={
            props.reading === true
              ? "stage-content is-reading"
              : "stage-content"
          }
        >
          {props.children}
        </div>
      </div>
      <div className="canvas-foot" />
    </section>
  );
}
