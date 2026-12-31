// Unit tests of the newborn weight loss calculator (PDL-68), run by `make test`.
// The published cases that print both weights, the age and the percentage run in
// calc-cases.test.mjs. Here are the published percentages that need an age of
// ours, plus the thresholds, limits and refusals Filipe approved. Every value
// goes through evaluate(), as on the page.
import assert from "node:assert/strict";
import { describe, test } from "node:test";
import def from "../src/calc/perda-de-peso-rn/definition.ts";
import { evaluate } from "../src/calc/runtime.ts";

const ALL = new Set(["nascimento", "atual", "idade"]);
const run = (nascimento, atual, idade, confirmed = ALL) => evaluate(def, { nascimento, atual, idade }, confirmed);
const result = (...args) => {
  const r = run(...args);
  assert.equal(r.kind, "result", args.join(", "));
  return r;
};
const NICE = "Limiar da NICE (NG75) nos primeiros dias de vida: perda de mais de 10% do peso de nascimento, para avaliação clínica.";
const SBP = "Limiar da SBP (2024) a partir do quinto dia: perda de 8% ou mais do peso de nascimento, para avaliação cuidadosa.";
const REACHED = "A perda calculada atinge esse limiar.";

describe("published percentages; the age is ours where the source gives none", () => {
  test("RCEMLearning: 3650 g to 3350 g is 8.2%", () => {
    // https://www.rcemlearning.co.uk/foamed/when-weight-loss-isnt-a-good-thing-neonates-in-the-ed-growth-feeding/
    assert.equal(result(3.65, 3.35, 3).outputs[0].text, "8,2 %");
  });
  test("New Zealand Fact Sheet 4, p. 2: 2.900 kg to 2.700 kg is 6.9%", () => {
    assert.equal(result(2.9, 2.7, 3).outputs[0].text, "6,9 %");
  });
  test("New Zealand Fact Sheet 4, p. 2, Example 1: 3500 g to 3040 g at 5 days is 13%, printed whole", () => {
    assert.equal(Math.round(result(3.5, 3.04, 5).outputs[0].value), 13);
  });
});

test("the math shows the difference and the percentage with 2 decimals", () => {
  assert.deepEqual(result(3.5, 3.15, 5).steps.map((s) => `${s.description}: ${s.text}`), [
    "Diferença = peso de nascimento − peso atual: 0,350 kg",
    "Perda de peso = diferença × 100 ÷ peso de nascimento: 10,00 %",
  ]);
});

test("the values used say 1 dia, and the plural otherwise", () => {
  for (const [idade, text] of [[0, "0 dias"], [1, "1 dia"], [2, "2 dias"]]) assert.equal(result(3, 2.9, idade).inputs[2].text, text);
  assert.equal(result(2.5, 2.3, 1).inputs[0].text, "2,5 kg");
});

describe("the threshold follows the age and the percentage shown (derived, not published)", () => {
  // Birth weight 2.5 kg, so 1 g is 0.04%.
  for (const [atual, idade, shown, notes] of [
    [2.25, 4, "10,0 %", [NICE]],
    [2.249, 4, "10,0 %", [NICE]], // 10.04%
    [2.2475, 4, "10,1 %", [NICE, REACHED]],
    [2.3025, 5, "7,9 %", [SBP]],
    [2.301, 5, "8,0 %", [SBP, REACHED]], // 7.96%
    [2.3, 5, "8,0 %", [SBP, REACHED]],
    [2.275, 4, "9,0 %", [NICE]],
    [2.275, 5, "9,0 %", [SBP, REACHED]],
    [2.2, 0, "12,0 %", [NICE, REACHED]],
    [2.2, 21, "12,0 %", [SBP, REACHED]],
    [2.5, 3, "0,0 %", [NICE]],
  ]) {
    test(`2,5 kg to ${atual} kg at ${idade} days: ${shown}, ${notes.length === 2 ? "reached" : "not reached"}`, () => {
      const r = result(2.5, atual, idade);
      assert.equal(r.outputs[0].text, shown);
      assert.deepEqual(r.notes, notes);
    });
  }
});

test("an exact half of a tenth rounds up in the number and in the comparison", () => {
  for (const [atual, idade, shown] of [[3.598, 4, "10,1 %"], [3.682, 5, "8,0 %"]]) { // 10.05% and 7.95%
    const r = result(4, atual, idade);
    assert.equal(r.outputs[0].text, shown);
    assert.equal(r.notes.at(-1), REACHED);
  }
});

test("the number and the text always agree: whole-gram pairs match integer arithmetic", () => {
  let n = 0;
  for (let b = 500; b <= 6500; b += 37) {
    for (let c = 300; c <= b; c += 41) {
      const tenths = Math.floor((2000 * (b - c) + b) / (2 * b)); // half up
      for (const [idade, reached] of [[4, tenths > 100], [5, tenths >= 80]]) {
        const r = run(b / 1000, c / 1000, idade);
        assert.equal(r.outputs[0].text, `${Math.floor(tenths / 10)},${tenths % 10} %`, `${b} g, ${c} g`);
        assert.equal(r.notes.includes(REACHED), reached, `${b} g, ${c} g, ${idade} days`);
        n += 1;
      }
    }
  }
  assert.ok(n > 10000, `${n} pairs`);
});

describe("limits and refusals", () => {
  const [nascimento, atual, idade] = def.fields;

  test("the approved limits, in kg and days", () => {
    assert.deepEqual(def.fields.map((f) => [f.id, f.unit]), [["nascimento", "kg"], ["atual", "kg"], ["idade", "dias"]]);
    assert.deepEqual([nascimento.hardLimits, nascimento.plausible], [{ min: 0.5, max: 6.5 }, { min: 2.5, max: 4.5 }]);
    assert.deepEqual([atual.hardLimits, atual.plausible], [{ min: 0.3, max: 6.5 }, { min: 2, max: 4.5 }]);
    assert.deepEqual(idade.hardLimits, { min: 0, max: 21 });
    for (const [n, a] of [[2.5, 2.5], [2.5, 2], [4.5, 4.5]]) assert.equal(run(n, a, 3, new Set()).kind, "result");
    for (const [n, a] of [[2.49, 2.3], [4.6, 4.4], [2.5, 1.99]]) assert.equal(run(n, a, 3, new Set()).kind, "confirm");
    for (const args of [[0.49, 0.4, 3], [6.6, 6, 3], [3, 0.29, 3], [3, 2.9, -1], [3, 2.9, 22], [3500, 3150, 3]]) {
      assert.equal(run(...args).kind, "invalid", args.join(", "));
    }
  });

  test("a low birth weight keeps its note about gestational age after the threshold", () => {
    assert.match(nascimento.notes.belowPlausible, /prematuro.*idade gestacional.*Ministério da Saúde/);
    assert.deepEqual(result(2.4, 2.35, 3).notes, [NICE, nascimento.notes.belowPlausible]);
  });

  test("a current weight above the birth weight is refused, even by 1 g and even confirmed", () => {
    for (const [n, a] of [[3.15, 3.5], [3.5, 3.501]]) {
      const r = run(n, a, 5);
      assert.equal(r.kind, "invalid");
      assert.deepEqual(r.errors.map((e) => [e.field, e.reason]), [["atual", "refused"]]);
      assert.match(r.errors[0].message, /não há perda.*trocados/);
      assert.equal("outputs" in r, false);
    }
  });

  test("an age that is not a whole number is refused", () => {
    const r = run(3.5, 3.15, 4.5);
    assert.deepEqual([r.kind, r.errors[0].field, r.errors[0].reason], ["invalid", "idade", "refused"]);
  });
});
