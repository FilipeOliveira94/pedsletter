// Unit tests for the calculator text parser (PDL-54), run by `make test`.
// One row per input form; the browser test (tests/calculator.browser.mjs)
// checks the same rules through the component.
import assert from "node:assert/strict";
import { test } from "node:test";
import { parseDecimal } from "../src/calc/parse.ts";

const NBSP = " ";

const values = [
  ["12,5", 12.5],
  ["12.5", 12.5],
  [" 12,5 ", 12.5],
  [`${NBSP}12,5${NBSP}`, 12.5],
  ["\t12.5\n", 12.5],
  ["0.450", 0.45],
  ["0,450", 0.45],
  ["12.50", 12.5],
  ["12.5000", 12.5],
  ["1000.000", 1000],
  ["007", 7],
  ["70", 70],
  ["-5", -5],
  ["-0,5", -0.5],
  // Q1 (Filipe, 2026-12-20): a comma is always the decimal separator.
  ["3,450", 3.45],
  ["100,000", 100],
  ["3,125", 3.125],
  ["0,123456", 0.123456],
];

for (const [text, expected] of values) {
  test(`"${text}" reads as ${expected}`, () => {
    assert.deepEqual(parseDecimal(text), { ok: true, value: expected });
  });
}

test('"12,5" and "12.5" give the identical number', () => {
  assert.equal(parseDecimal("12,5").value, parseDecimal("12.5").value);
});

for (const text of ["3.450", "1.500", "12.500", "100.000", "-3.450"]) {
  test(`"${text}" is ambiguous, never guessed`, () => {
    assert.deepEqual(parseDecimal(text), { ok: false, reason: "ambiguous" });
  });
}

for (const text of ["", "   ", NBSP, "\t"]) {
  test(`${JSON.stringify(text)} is missing`, () => {
    assert.deepEqual(parseDecimal(text), { ok: false, reason: "missing" });
  });
}

const invalid = [
  "1.234,5",
  "1,234.5",
  "1.2.3",
  "1,2,3",
  "12,",
  "12.",
  ",5",
  ".5",
  "+5",
  "--5",
  "1e3",
  "1E3",
  "0x10",
  "Infinity",
  "-Infinity",
  "NaN",
  "12 5",
  "12,5 kg",
  "kg",
  "١٢", // Arabic-Indic digits
  "１２", // full-width digits
  "12٫5", // Arabic decimal separator
  "<img src=x onerror=alert(1)>",
  "12,5​", // zero-width space, which trim() keeps
  "0,1234567", // a 7th decimal would be computed but echoed rounded
];

for (const text of invalid) {
  test(`${JSON.stringify(text)} is invalid`, () => {
    assert.deepEqual(parseDecimal(text), { ok: false, reason: "invalid" });
  });
}

test("a value too long for a field is invalid, not rounded", () => {
  assert.deepEqual(parseDecimal("1".repeat(40)), { ok: false, reason: "invalid" });
  assert.deepEqual(parseDecimal(`1,${"1".repeat(40)}`), { ok: false, reason: "invalid" });
});

test("a non-string is invalid", () => {
  for (const v of [undefined, null, 12, {}]) assert.deepEqual(parseDecimal(v), { ok: false, reason: "invalid" });
});
