/**
 * Plain-language formatting (spec BR1 §6). A day label is a UTC date
 * (spec BR1 §3) and an identifier, not the reader's calendar. A screen
 * names a day through ui/day-names.ts, which gives the local date on
 * which the day started, and names the close of the day in play in the
 * reader's zone (formatCloseClock, formatCloseMoment). formatDay and
 * formatShortDay give the UTC date of a label: the name where the
 * rollover hour is not known.
 */

const DAY_FORMAT = new Intl.DateTimeFormat(undefined, {
  weekday: "short",
  month: "short",
  day: "numeric",
  timeZone: "UTC",
});

const SHORT_DAY_FORMAT = new Intl.DateTimeFormat(undefined, {
  month: "short",
  day: "numeric",
  timeZone: "UTC",
});

/** "2026-09-24" → "Thu, Sep 24". */
export function formatDay(day: string): string {
  const date = new Date(`${day}T12:00:00Z`);
  return Number.isNaN(date.getTime()) ? day : DAY_FORMAT.format(date);
}

/** "2026-09-24" → "Sep 24". */
export function formatShortDay(day: string): string {
  const date = new Date(`${day}T12:00:00Z`);
  return Number.isNaN(date.getTime()) ? day : SHORT_DAY_FORMAT.format(date);
}

/** An ISO instant → "Sep 24", in the reader's own zone. */
export function formatInstantDay(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime())
    ? iso
    : new Intl.DateTimeFormat(undefined, {
        month: "short",
        day: "numeric",
      }).format(date);
}

/** An ISO instant → "Sep 24, 6:00 PM", in the reader's own zone. */
export function formatInstant(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime())
    ? iso
    : new Intl.DateTimeFormat(undefined, {
        month: "short",
        day: "numeric",
        hour: "numeric",
        minute: "2-digit",
      }).format(date);
}

/**
 * A result as a whole percent of the other photos beaten. Rounded
 * down, so a result never reads better than it is: 99.6% shows 99%,
 * and 100% means every other photo was beaten.
 */
export function percentBeaten(p: number): number {
  return Math.max(0, Math.min(100, Math.floor(p * 100 + 1e-9)));
}

/**
 * The home page line for the day's send count (spec H1 §3). While the
 * day is open, zero is an invitation and not a count, so a quiet day
 * does not read as empty. After the close, zero says what happened.
 */
export function sendCountText(sends: number, open: boolean): string {
  if (sends === 0) {
    return open ? "Be the first to send today" : "No one sent today";
  }
  return sends === 1
    ? "1 player has sent today"
    : `${sends.toLocaleString("en-US")} players have sent today`;
}

/**
 * How often a result this high comes by chance (spec IM1 §5.5, owner
 * ruling 2026-12-06): one sentence beside one result, so a high number
 * of one trial does not read as a match.
 *
 * `targetRank` is the place of the photo among `total` photos, 1 for
 * the closest. With no information each place has an equal chance, so
 * a result this high or higher comes in `targetRank` of `total` trials.
 * A rare result reads as "1 trial in N", with N rounded down so the
 * result never reads better than it is. A usual result reads in tenths.
 * The sentence has no cutoff and no mark: it is a function of the rank
 * alone (rule I2).
 */
export function chanceLine(targetRank: number, total: number): string {
  const rank = Math.min(Math.max(targetRank, 1), total);
  const oneIn = Math.floor(total / rank);
  if (oneIn >= 10) {
    return `About 1 trial in ${oneIn.toLocaleString("en-US")} scores this high by chance.`;
  }
  const tenths = Math.round((10 * rank) / total);
  if (tenths >= 10) {
    return "Nearly every trial scores this high by chance.";
  }
  if (tenths <= 1) {
    return "About 1 trial in 10 scores this high by chance.";
  }
  return `About ${tenths} trials in 10 score this high by chance.`;
}

/** 1 → "1st", 22 → "22nd", 113 → "113th". */
export function ordinal(n: number): string {
  const tens = n % 100;
  if (tens >= 11 && tens <= 13) {
    return `${n}th`;
  }
  switch (n % 10) {
    case 1:
      return `${n}st`;
    case 2:
      return `${n}nd`;
    case 3:
      return `${n}rd`;
    default:
      return `${n}th`;
  }
}

const CLOSE_MOMENT_FORMAT = new Intl.DateTimeFormat(undefined, {
  weekday: "short",
  hour: "numeric",
  minute: "2-digit",
});

const CLOCK_FORMAT = new Intl.DateTimeFormat(undefined, {
  hour: "numeric",
  minute: "2-digit",
});

/** An ISO instant → "closes Sat 6:00 PM", or null when there is none. */
export function formatCloseMoment(
  closesAt: string | null | undefined,
): string | null {
  if (typeof closesAt !== "string") {
    return null;
  }
  const date = new Date(closesAt);
  return Number.isNaN(date.getTime())
    ? null
    : `closes ${CLOSE_MOMENT_FORMAT.format(date)}`;
}

/** An ISO instant → "6:00 PM", in the reader's own zone. */
export function formatLocalClock(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? iso : CLOCK_FORMAT.format(date);
}

const WEEKDAY_FORMAT = new Intl.DateTimeFormat(undefined, {
  weekday: "short",
});

function sameLocalDate(a: Date, b: Date): boolean {
  return (
    a.getFullYear() === b.getFullYear() &&
    a.getMonth() === b.getMonth() &&
    a.getDate() === b.getDate()
  );
}

/**
 * The local calendar day of an instant against the reader's clock:
 * null for today, "tomorrow", or the weekday ("Sat").
 */
function dayWord(date: Date, now: number): string | null {
  const today = new Date(now);
  if (sameLocalDate(date, today)) {
    return null;
  }
  const tomorrow = new Date(
    today.getFullYear(),
    today.getMonth(),
    today.getDate() + 1,
  );
  return sameLocalDate(date, tomorrow)
    ? "tomorrow"
    : WEEKDAY_FORMAT.format(date);
}

/**
 * The close of the day in play, in the reader's zone: "6:00 PM" when it
 * is today, "tomorrow 6:00 PM", or "Sat 6:00 PM". The day in play has
 * no calendar date on a screen, so the close says which day it is on.
 */
export function formatCloseClock(iso: string, now: number): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return iso;
  }
  const word = dayWord(date, now);
  const clock = CLOCK_FORMAT.format(date);
  return word === null ? clock : `${word} ${clock}`;
}

/** The same close inside a sentence: "at 6:00 PM", "tomorrow at 6:00 PM". */
export function formatCloseAt(iso: string, now: number): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) {
    return `at ${iso}`;
  }
  const word = dayWord(date, now);
  const clock = CLOCK_FORMAT.format(date);
  return word === null ? `at ${clock}` : `${word} at ${clock}`;
}

/**
 * The skill number as the average result it stands for. With skill s, a
 * result has the density s·p^(s−1) (architecture §17), and its mean is
 * s/(s+1): 1.00 is 50%, the average of pure guessing.
 */
export function skillAsPercent(skill: number): number {
  return Math.round((100 * skill) / (skill + 1));
}

/** Milliseconds → "5 h 12 min", "12 min", or "under a minute". */
export function formatRemaining(ms: number): string {
  if (ms < 60_000) {
    return "under a minute";
  }
  const hours = Math.floor(ms / 3_600_000);
  const minutes = Math.floor((ms % 3_600_000) / 60_000);
  if (hours === 0) {
    return `${minutes} min`;
  }
  return minutes === 0 ? `${hours} h` : `${hours} h ${minutes} min`;
}

/** The median of a list: the mean of the two middle values when even. */
export function median(values: ReadonlyArray<number>): number | undefined {
  if (values.length === 0) {
    return undefined;
  }
  const sorted = [...values].sort((a, b) => a - b);
  const half = Math.floor(sorted.length / 2);
  if (sorted.length % 2 === 1) {
    return sorted[half];
  }
  const low = sorted[half - 1];
  const high = sorted[half];
  return low === undefined || high === undefined ? undefined : (low + high) / 2;
}

/** "22:00" UTC → the same instant in the reader's zone, e.g. "6:00 PM". */
export function localTimeOfUtc(hhmm: string): string {
  const match = /^(\d{2}):(\d{2})$/.exec(hhmm);
  if (match === null) {
    return `${hhmm} UTC`;
  }
  const date = new Date(
    Date.UTC(2026, 0, 1, Number(match[1]), Number(match[2])),
  );
  return new Intl.DateTimeFormat(undefined, {
    hour: "numeric",
    minute: "2-digit",
  }).format(date);
}
