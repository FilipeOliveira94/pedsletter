// Unit tests of the estimated GFR calculator (PDL-70), run by `make test`. The
// published cases run in calc-cases.test.mjs. Here are the arithmetic sweep,
// the unit trap (µmol/L typed as mg/dL), the limits and the alerts Filipe
// approved. Every value goes through evaluate(), as on the page.
import assert from "node:assert/strict";
import { describe, test } from "node:test";
import def from "../src/calc/tfg-schwartz/definition.ts";
import { evaluate } from "../src/calc/runtime.ts";

const ALL = new Set(["altura", "creatinina"]);
const run = (altura, creatinina, confirmed = ALL) => evaluate(def, { altura, creatinina }, confirmed);
const [altura, creatinina] = def.fields;
const UMOL = 88.4; // µmol/L in 1 mg/dL
const RANGE = "Os autores consideram a fórmula útil de 15 a 75 mL/min/1,73 m². Este resultado está fora dessa faixa.";

/** 0.413 × height ÷ creatinine in whole numbers (mm and hundredths of mg/dL), rounded half up. */
const whole = (mm, hundredths) => Math.floor((2 * 413 * mm + 100 * hundredths) / (200 * hundredths));

test("no floating-point error shows: every height and creatinine step matches integer arithmetic", () => {
  const check = (mm, hundredths) => {
    const r = run(mm / 10, hundredths / 100);
    const text = `${whole(mm, hundredths)} mL/min/1,73 m²`;
    assert.deepEqual([r.outputs[0].text, r.steps[0].text], [text, text], `${mm} mm, ${hundredths}`);
  };
  for (let mm = 600; mm <= 2100; mm++) for (const h of [10, 25, 30, 47, 69, 100, 180, 350, 870]) check(mm, h);
  for (let h = 10; h <= 870; h++) for (const mm of [600, 820, 1000, 1355, 1500, 1733, 2100]) check(mm, h);
});

test("inputs with 6 decimals round right on both sides of a shown half", () => {
  // Heights and creatinines as whole millionths, so the quotient is compared exactly.
  const wholeMicro = (h, c) => Number((2n * 413n * h + 1000n * c) / (2000n * c));
  let near = 0;
  for (const target of [8n, 14n, 20n, 75n, 300n]) {
    for (let c = 200_003n; c <= 8_700_000n; c += 9_973n) {
      const half = ((2n * target + 1n) * 1000n * c) / (2n * 413n); // the height that gives target + 0.5
      for (const h of [half, half + 1n]) {
        if (h < 60_000_000n || h > 210_000_000n) continue;
        near++;
        assert.equal(run(Number(h) / 1e6, Number(c) / 1e6).outputs[0].text, `${wholeMicro(h, c)} mL/min/1,73 m²`, `${h}, ${c}`);
      }
    }
  }
  assert.ok(near > 1000, `${near} pairs`);
  // 14.4999999995: shown as 14, with the range line.
  const r = run(70.218023, 2.000003);
  assert.deepEqual([r.outputs[0].text, r.notes.at(-1)], ["14 mL/min/1,73 m²", RANGE]);
});

test("the math names the constant and both values with their units", () => {
  const r = run(117, 0.69);
  assert.deepEqual(r.steps.map((s) => `${s.description}: ${s.text}`), ["TFG estimada = 0,413 × 117 cm ÷ 0,69 mg/dL: 70 mL/min/1,73 m²"]);
  assert.deepEqual(r.inputs.map((i) => i.text), ["117 cm", "0,69 mg/dL"]);
});

describe("a creatinine in µmol/L never gives a result", () => {
  const refused = (umol) => {
    const r = run(120, umol);
    assert.equal(r.kind, "invalid", `${umol} µmol/L`);
    assert.deepEqual(r.errors, [{ field: "creatinina", reason: "aboveMax", limit: 8.7 }]);
  };

  test("the lowest accepted mg/dL, in µmol/L with one decimal, is above the maximum", () => {
    assert.ok(Math.round(creatinina.hardLimits.min * UMOL * 10) / 10 > creatinina.hardLimits.max);
  });

  test("every accepted value is refused when typed in µmol/L, even confirmed, also with one decimal", () => {
    for (let h = 10; h <= 870; h++) {
      refused((h / 100) * UMOL);
      refused(Math.round((h / 100) * UMOL * 10) / 10);
    }
  });

  test("whole µmol/L numbers as a lab prints them are refused, and the message says how to convert", () => {
    for (const v of [8.8, 9, 18, 44, 53, 100, 185, 380, 778]) refused(v);
    assert.equal(creatinina.notes.aboveMax, "Se o laudo está em µmol/L, divida o valor por 88,4 para ter mg/dL.");
  });
});

describe("limits and alerts approved by Filipe", () => {
  test("height in cm and creatinine in mg/dL, with the assay in the label and the ages in the title", () => {
    assert.deepEqual(def.fields.map((f) => [f.label, f.unit]), [["Altura", "cm"], ["Creatinina sérica (rastreável a IDMS)", "mg/dL"]]);
    assert.deepEqual([{ ...altura.hardLimits }, { ...altura.plausible }], [{ min: 60, max: 210 }, { min: 82, max: 190 }]);
    assert.deepEqual([{ ...creatinina.hardLimits }, { ...creatinina.plausible }], [{ min: 0.1, max: 8.7 }, { min: 0.2, max: 1.8 }]);
    assert.equal(def.title, "TFG estimada (Schwartz, 1 a 16 anos)");
  });

  test("inside the usual limits there is no question; just outside, one; past the hard limits, no result", () => {
    const none = new Set();
    for (const [h, c] of [[82, 0.5], [190, 0.5], [120, 0.2], [120, 1.8]]) assert.equal(run(h, c, none).kind, "result", `${h}, ${c}`);
    for (const [h, c] of [[60, 0.5], [81.9, 0.5], [190.1, 0.5], [210, 0.5], [120, 0.1], [120, 0.19], [120, 1.81], [120, 8.7]]) {
      assert.equal(run(h, c, none).kind, "confirm", `${h}, ${c}`);
      assert.equal(run(h, c).kind, "result", `${h}, ${c}`);
    }
    for (const [h, c] of [[59.9, 0.5], [210.1, 0.5], [120, 0.09], [120, 0], [120, -1], [120, 8.71]]) assert.equal(run(h, c).kind, "invalid", `${h}, ${c}`);
  });

  test("a tenfold slip of a usual creatinine asks first", () => {
    for (const c of [0.2, 0.3, 0.5, 0.8]) assert.equal(run(120, c * 10, new Set()).kind, "confirm", `${c * 10}`);
  });

  test("a height in metres is refused and told to use cm; a low height names the age under 1", () => {
    assert.deepEqual(run(1.35, 0.5).errors, [{ field: "altura", reason: "belowMin", limit: 60 }]);
    assert.match(altura.notes.belowMin, /centímetros \(1,35 m = 135 cm\)/);
    assert.match(altura.notes.belowPlausible, /menos de 1 ano\. A fórmula não vale para menores de 1 ano\.$/);
    assert.equal(run(70, 0.5).notes[0], altura.notes.belowPlausible);
  });
});

test("the result carries the range line only when the number shown is below 15 or above 75", () => {
  // 100 cm: 41.3 ÷ creatinine. The shown number decides, so 75 never has the line.
  for (const [c, shown, notes] of [
    [2.85, "14", [RANGE]], // 14.49
    [2.84, "15", []], // 14.54
    [1, "41", []],
    [0.55, "75", []], // 75.09
    [0.548, "75", []], // 75.36
    [0.546, "76", [RANGE]], // 75.64
    [0.3, "138", [RANGE]],
  ]) {
    const r = run(100, c);
    assert.equal(r.outputs[0].text, `${shown} mL/min/1,73 m²`, `${c}`);
    assert.deepEqual(r.notes, notes, `${c}`);
  }
  assert.deepEqual(run(70, 0.3).notes, [altura.notes.belowPlausible, RANGE]);
});

test("one output, a whole number that says estimate", () => {
  assert.deepEqual(def.outputs.map(({ label, unit, decimals }) => [label, unit, decimals]), [["TFG estimada", "mL/min/1,73 m²", 0]]);
});
