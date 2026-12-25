// Unit tests of the calculators' shared rounding correction (PDL-213), run by
// `make test`. The sweeps against integer arithmetic, in each calculator's own
// test file, prove that the calculators call it where they need it.
import assert from "node:assert/strict";
import { describe, test } from "node:test";
import { exact } from "../src/calc/exact.ts";

describe("a half that floating point stores just below comes back as the half", () => {
  for (const [decimals, name, stored, half] of [
    [9, "target height (150.07 + 152.23 + 13) ÷ 2", (150.07 + 152.23 + 13) / 2, 157.65],
    [11, "eGFR 0.413 × 60 ÷ 0.28", (0.413 * 60) / 0.28, 88.5],
  ]) {
    test(`${decimals} decimals: ${name}`, () => {
      assert.ok(stored < half, `${stored} is not below ${half}, so this pair tests nothing`);
      assert.equal(exact(stored, decimals), half);
    });
  }
});

test("a value that is already exact does not change", () => {
  for (const decimals of [9, 11]) {
    for (const v of [0, 0.1, 14.5, 69.999999, 157.65, 2500, -157.65]) assert.equal(exact(v, decimals), v, `${v}, ${decimals}`);
  }
});

test("11 decimals keep a value just below a half that 9 would round up to it", () => {
  // Inputs of 6 decimals: the true quotient is 14.4999999995, shown as 14.
  const stored = (0.413 * 70.218023) / 2.000003;
  assert.equal(exact(stored, 11), 14.4999999995);
  assert.equal(exact(stored, 9), 14.5);
});

test("a value that is not finite stays so, and the runtime then gives no result", () => {
  for (const decimals of [9, 11]) {
    for (const v of [NaN, Infinity, -Infinity]) assert.ok(Object.is(exact(v, decimals), v), `${v}, ${decimals}`);
  }
});
