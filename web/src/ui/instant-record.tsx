/**
 * The instant record of an owner, in one line (spec IM1 §9). The
 * instant screen and Your results say it with the same words. The
 * record is the one statistic of the instant trials, and it reads no
 * day (spec IM1 §4).
 */

import type { InstantRecord } from "../api/types";
import { percentBeaten } from "./format";

export function RecordLine(props: {
  record: InstantRecord;
}): React.JSX.Element | null {
  const { record } = props;
  if (record.sent === 0) {
    return null;
  }
  const waiting = record.sent - record.settled;
  return (
    <p className="muted small instant-record">
      Your record: {record.sent} {record.sent === 1 ? "trial" : "trials"}
      {record.mean_p === null
        ? ""
        : `, ${percentBeaten(record.mean_p)}% on average`}
      {waiting > 0 ? `, ${waiting} waiting for a photo` : ""}. Chance is 50%.
    </p>
  );
}
