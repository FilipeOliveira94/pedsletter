// Calendar dates of the calculators (PDL-67). A date is a day number: whole days
// since 1970-01-01, always in UTC, so no time zone or daylight-saving change can
// move it. It travels through the engine as a number whose unit is "data".
// No clock and no I/O here: the form (mount.ts) reads today's date.

const DAY_MS = 86_400_000;
const ISO = /^(\d{4})-(\d{2})-(\d{2})$/;

/** "2026-08-01" as a day number; null when it is not a real date in that form. */
export function parseIsoDate(text: unknown): number | null {
  const m = typeof text === "string" ? ISO.exec(text) : null;
  if (!m) return null;
  const day = Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3])) / DAY_MS;
  return isoDate(day) === text ? day : null;
}

/** A day number as "2026-08-01". Throws when it is not a whole, representable day. */
export function isoDate(day: number): string {
  if (!Number.isInteger(day)) throw new Error("a date must be a whole day number");
  return new Date(day * DAY_MS).toISOString().slice(0, 10);
}

/** A day number as "01/08/2026". */
export function formatDate(day: number): string {
  return isoDate(day).split("-").reverse().join("/");
}

/** The same day of the month, `months` later, or that month's last day when it has no such day (31/01 + 1 = 28/02). */
export function addMonths(day: number, months: number): number {
  const d = new Date(day * DAY_MS);
  const [year, month] = [d.getUTCFullYear(), d.getUTCMonth() + months];
  const lastDay = new Date(Date.UTC(year, month + 1, 0)).getUTCDate();
  return Date.UTC(year, month, Math.min(d.getUTCDate(), lastDay)) / DAY_MS;
}

/** Completed calendar months from one date to a later one, and the days left over. */
export function monthsAndDays(from: number, to: number): { readonly months: number; readonly days: number } {
  const [a, b] = [new Date(from * DAY_MS), new Date(to * DAY_MS)];
  let months = (b.getUTCFullYear() - a.getUTCFullYear()) * 12 + b.getUTCMonth() - a.getUTCMonth();
  if (addMonths(from, months) > to) months -= 1;
  return { months, days: to - addMonths(from, months) };
}
