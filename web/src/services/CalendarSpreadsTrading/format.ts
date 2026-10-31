// Presentation only. Every number here arrives computed by the API; nothing is derived.
import type { Action, Playbook } from "./api/types";

export type StatusLevel = "good" | "warning" | "serious" | "critical";

function sentence(code: string): string {
  const words = code.toLowerCase().replaceAll("_", " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

export function regimeLabel(code: string): string {
  return sentence(code);
}

export function playbookLine(playbook: Playbook): string {
  return playbook === "NONE" ? "No playbook: stand aside" : `Playbook ${playbook}`;
}

export function actionLabel(action: Action): string {
  return sentence(action);
}

const ACTION_STATUS: Record<Action, StatusLevel> = {
  HOLD: "good",
  HEDGE: "warning",
  WING_OR_REDUCE: "warning",
  CLOSE_OR_SCALE: "serious",
  CLOSE: "critical",
};

export function actionStatus(action: Action): StatusLevel {
  return ACTION_STATUS[action];
}

export function pct(
  x: number | null | undefined,
  digits = 1,
  opts: { signed?: boolean } = {},
): string {
  if (x === null || x === undefined) return "unknown";
  const text = `${(x * 100).toFixed(digits)}%`;
  return opts.signed && x > 0 ? `+${text}` : text;
}

const ET_TIME = new Intl.DateTimeFormat("en-US", {
  timeZone: "America/New_York",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

const ET_DATE = new Intl.DateTimeFormat("en-US", {
  timeZone: "America/New_York",
  weekday: "short",
  month: "short",
  day: "numeric",
});

/** "12:30 ET"; "Fri Oct 30, 15:30 ET" when it isn't on the Eastern date of `today`, so a run
 *  from before the weekend never reads as this afternoon's. */
export function et(isoUtc: string, today?: string): string {
  const when = new Date(isoUtc);
  const time = `${ET_TIME.format(when)} ET`;
  if (today === undefined) return time;
  const date = ET_DATE.format(when);
  return date === ET_DATE.format(new Date(today)) ? time : `${date.replace(",", "")}, ${time}`;
}

const GATES: Record<string, string> = {
  spread: "spread",
  open_interest: "open interest",
  forward_var: "forward var",
  rv10_below_front_iv: "RV10 below front IV",
  debit_within_nav: "debit within NAV",
  ex_dividend: "ex-dividend",
};

export function gateLabel(key: string): string {
  return GATES[key] ?? key.replaceAll("_", " ");
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "2026-11-27" → "Nov 27". Read from the string: Date would shift a bare date across zones. */
export function shortDate(isoDate: string): string {
  const [, month = 1, day = 1] = isoDate.split("-").map(Number);
  return `${MONTHS[month - 1]} ${day}`;
}
