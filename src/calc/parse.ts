// Text to number for one calculator field (PDL-54, AGENTS.md §6). It accepts
// the decimal comma and the decimal point alike ("12,5" and "12.5" are the
// same number) and refuses everything else rather than guess:
//   - plain ASCII digits, an optional leading "-", at most one separator with
//     digits on both sides and at most 6 after it; no grouping, exponent, "+",
//     unit or other script;
//   - a point followed by exactly three digits after a 1-to-3-digit integer
//     part other than 0 ("3.450", "1.500") is ambiguous: it may be a thousands
//     separator, so the field asks again instead of guessing;
//   - a comma is always the decimal separator: "3,450" is 3,45 (Filipe's
//     decision on PDL-54, 2026-12-20; the site's convention is pt-BR).
// parseDate does the same for a date field (PDL-67), whose value is ISO text.
// No DOM and no I/O: the component (mount.ts) calls it, and so do the tests.
import { parseIsoDate } from "./dates.ts";

export type ParseResult =
  | { readonly ok: true; readonly value: number }
  | { readonly ok: false; readonly reason: "missing" | "ambiguous" | "invalid" };

/** Longest text a field takes, after trimming; past it, "invalid" instead of a rounded number. */
export const MAX_INPUT_LENGTH = 20;

// At most 6 decimals: the result echoes each input with up to 6 (runtime.ts),
// so the value computed is always the value echoed.
const NUMBER = /^-?[0-9]+(?:[.,][0-9]{1,6})?$/;
const AMBIGUOUS = /^-?[1-9][0-9]{0,2}\.[0-9]{3}$/;

export function parseDecimal(text: unknown): ParseResult {
  if (typeof text !== "string") return { ok: false, reason: "invalid" };
  const t = text.trim();
  if (t === "") return { ok: false, reason: "missing" };
  if (t.length > MAX_INPUT_LENGTH || !NUMBER.test(t)) return { ok: false, reason: "invalid" };
  if (AMBIGUOUS.test(t)) return { ok: false, reason: "ambiguous" };
  const value = Number(t.replace(",", "."));
  // The pattern only lets finite decimals through; this keeps the promise if it changes.
  if (!Number.isFinite(value)) return { ok: false, reason: "invalid" };
  return { ok: true, value };
}

/** The value of a date field ("2026-08-01") as a day number (dates.ts). The browser gives "" for an incomplete date. */
export function parseDate(text: unknown): ParseResult {
  if (text === "") return { ok: false, reason: "missing" };
  const value = parseIsoDate(text);
  return value === null ? { ok: false, reason: "invalid" } : { ok: true, value };
}
