// Unit tests of the calculators' calendar dates (PDL-67), run by `make test`.
import assert from "node:assert/strict";
import { test } from "node:test";
import { addMonths, formatDate, isoDate, monthsAndDays, parseIsoDate } from "../src/calc/dates.ts";
import { parseDate } from "../src/calc/parse.ts";

const D = (iso) => {
  const day = parseIsoDate(iso);
  assert.notEqual(day, null, iso);
  return day;
};

test("a date is a day number, read from and written as ISO text", () => {
  assert.equal(D("1970-01-01"), 0);
  assert.equal(D("2026-11-01") - D("2026-08-01"), 92);
  assert.equal(D("2024-03-01") - D("2024-02-28"), 2);
  assert.equal(D("2026-03-01") - D("2026-02-28"), 1);
  assert.equal(isoDate(D("2026-08-01")), "2026-08-01");
  assert.equal(formatDate(D("2026-08-01")), "01/08/2026");
});

test("a date that does not exist, or in another form, is refused and never rolled over", () => {
  for (const text of ["2026-02-29", "2026-02-30", "2026-13-01", "2026-00-10", "2026-04-31", "01/08/2026", "2026/08/01", "2026-8-1", " 2026-08-01", "20260801", "0026-08-01x", null, 5]) {
    assert.equal(parseIsoDate(text), null, String(text));
  }
  assert.deepEqual(parseDate(""), { ok: false, reason: "missing" });
  assert.deepEqual(parseDate("2026-02-30"), { ok: false, reason: "invalid" });
  assert.deepEqual(parseDate("2026-08-01"), { ok: true, value: D("2026-08-01") });
});

test("a day number that is not whole has no date", () => {
  for (const day of [0.5, NaN, Infinity]) assert.throws(() => isoDate(day), /whole day/);
});

test("adding months keeps the day, or takes the last day of a shorter month", () => {
  for (const [from, months, to] of [
    ["2026-08-15", 1, "2026-09-15"],
    ["2026-01-31", 1, "2026-02-28"],
    ["2024-01-31", 1, "2024-02-29"],
    ["2024-02-29", 24, "2026-02-28"],
    ["2026-11-30", 3, "2027-02-28"],
    ["2026-08-31", 0, "2026-08-31"],
  ]) {
    assert.equal(isoDate(addMonths(D(from), months)), to, `${from} + ${months}`);
  }
});

test("completed months and the days left over", () => {
  for (const [from, to, months, days] of [
    ["2026-09-26", "2026-11-01", 1, 6],
    ["2026-03-26", "2026-12-25", 8, 29],
    ["2026-03-26", "2026-12-26", 9, 0],
    ["2026-01-31", "2026-02-27", 0, 27],
    ["2026-01-31", "2026-02-28", 1, 0],
    ["2026-01-31", "2026-03-01", 1, 1],
    ["2026-05-05", "2026-05-05", 0, 0],
    ["2024-02-29", "2027-02-28", 36, 0],
  ]) {
    assert.deepEqual(monthsAndDays(D(from), D(to)), { months, days }, `${from} to ${to}`);
  }
});

test("months and days add back to the later date, for every pair in a leap cycle's sample", () => {
  const start = D("2023-01-01");
  for (let a = start; a < start + 1461; a += 7) {
    for (let b = a; b < a + 1100; b += 13) {
      const { months, days } = monthsAndDays(a, b);
      assert.ok(months >= 0 && days >= 0 && days <= 30, `${isoDate(a)} to ${isoDate(b)}: ${months}, ${days}`);
      assert.equal(addMonths(a, months) + days, b);
      assert.ok(addMonths(a, months + 1) > b, `${isoDate(a)} to ${isoDate(b)}`);
    }
  }
});
