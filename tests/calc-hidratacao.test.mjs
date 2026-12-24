// Unit tests of the maintenance fluids calculator (PDL-58), run by `make test`.
// The published cases (daily and hourly volume printed by the source) run in
// calc-cases.test.mjs. Here are the weights the issue asks for, derived from
// the formula, plus the limits and alerts Filipe approved. Every value goes
// through evaluate(), as on the page.
import assert from "node:assert/strict";
import { describe, test } from "node:test";
import def from "../src/calc/hidratacao-manutencao/definition.ts";
import { evaluate } from "../src/calc/runtime.ts";

const CONFIRMED = new Set(["peso"]);
const run = (peso, confirmed = CONFIRMED) => evaluate(def, { peso }, confirmed);
const shown = (peso) => {
  const r = run(peso);
  assert.equal(r.kind, "result", `${peso} kg`);
  return r.outputs.map((o) => o.text);
};
const daily = (peso) => run(peso).outputs[0].value;

describe("the issue's weights, derived from the formula and not published", () => {
  // No source found prints these with the hour as the day ÷ 24, so the
  // arithmetic is written out. 12.5 and 62.5 round half away from zero.
  for (const [peso, math, day, hour] of [
    [3, 3 * 100, "300 mL/dia", "13 mL/h"], // 300 ÷ 24 = 12.5
    [10, 10 * 100, "1000 mL/dia", "42 mL/h"], // 1000 ÷ 24 = 41.67
    [15, 10 * 100 + 5 * 50, "1250 mL/dia", "52 mL/h"], // 1250 ÷ 24 = 52.08
    [20, 10 * 100 + 10 * 50, "1500 mL/dia", "63 mL/h"], // 1500 ÷ 24 = 62.5
    [35, 10 * 100 + 10 * 50 + 15 * 20, "1800 mL/dia", "75 mL/h"], // 1800 ÷ 24 = 75
  ]) {
    test(`${peso} kg: ${day}, ${hour}`, () => {
      assert.equal(daily(peso), math);
      assert.deepEqual(shown(peso), [day, hour]);
    });
  }
});

test("published daily volumes: SEPHO protocol (June 2018), Table 3", () => {
  // Daily only: its hourly column uses the 4-2-1 shortcut, not the day ÷ 24.
  // https://sepih.es/wp-content/uploads/Protocolo-SEPHO-Fluidoterapia-mantenimiento-en-el-nino-hospitalizado-2.pdf
  for (const [peso, day] of [[8, 800], [16, 1300], [32, 1740]]) assert.equal(daily(peso), day, `${peso} kg`);
});

test("the bands meet at 10 and 20 kg, with no jump", () => {
  for (const [peso, day] of [[9.9, 990], [10.1, 1005], [19.9, 1495], [20.1, 1502]]) {
    assert.ok(Math.abs(daily(peso) - day) < 1e-9, `${peso} kg`);
  }
});

test("the math shows one line per band reached, the sum, then the hour with 1 decimal", () => {
  const steps = (peso) => run(peso).steps.map((s) => `${s.description}: ${s.text}`);
  assert.deepEqual(steps(8), [
    "Primeiros 10 kg = 8 kg × 100: 800 mL/dia",
    "Volume por dia = soma das faixas: 800 mL/dia",
    "Volume por hora = volume por dia ÷ 24: 33,3 mL/h",
  ]);
  assert.deepEqual(steps(14.1), [
    "Primeiros 10 kg = 10 kg × 100: 1000 mL/dia",
    "De 10 a 20 kg = 4,1 kg × 50: 205 mL/dia",
    "Volume por dia = soma das faixas: 1205 mL/dia",
    "Volume por hora = volume por dia ÷ 24: 50,2 mL/h",
  ]);
  assert.deepEqual(steps(23), [
    "Primeiros 10 kg = 10 kg × 100: 1000 mL/dia",
    "De 10 a 20 kg = 10 kg × 50: 500 mL/dia",
    "Acima de 20 kg = 3 kg × 20: 60 mL/dia",
    "Volume por dia = soma das faixas: 1560 mL/dia",
    "Volume por hora = volume por dia ÷ 24: 65,0 mL/h",
  ]);
});

test("no floating-point error shows: every weight with 2 decimals matches integer arithmetic", () => {
  // In thousandths of a kg, every daily volume is a whole number of µL.
  const half = (n, d) => Math.floor((2 * n + d) / (2 * d)); // n ÷ d, half up
  const comma = (tenths) => `${Math.floor(tenths / 10)},${tenths % 10} mL/h`;
  const weights = [3012, 4015, 10015]; // 3 decimals: a half in the hour, then in the day
  for (let g = 3000; g <= 70000; g += 10) weights.push(g);
  for (const g of weights) {
    const bands = [Math.min(g, 10000) * 100, Math.max(Math.min(g, 20000) - 10000, 0) * 50, Math.max(g - 20000, 0) * 20].filter((v) => v > 0);
    const day = bands.reduce((a, b) => a + b, 0);
    const r = run(g / 1000);
    const lines = r.steps.map((s) => s.text);
    assert.deepEqual(lines, [...bands.map((v) => `${half(v, 1000)} mL/dia`), `${half(day, 1000)} mL/dia`, comma(half(day * 10, 24000))], `${g} g`);
    assert.deepEqual(r.outputs.map((o) => o.text), [`${half(day, 1000)} mL/dia`, `${half(day, 24000)} mL/h`], `${g} g`);
    // The lines shown add up to the sum shown.
    assert.equal(bands.reduce((a, v) => a + half(v, 1000), 0), half(day, 1000), `${g} g`);
  }
});

describe("limits and alerts approved by Filipe", () => {
  const [peso] = def.fields;

  test("weight only, in kg: result from 3 to 70 kg, without an alert from 6 to 45 kg", () => {
    assert.equal(def.fields.length, 1);
    assert.equal(peso.unit, "kg");
    assert.deepEqual({ ...peso.hardLimits }, { min: 3, max: 70 });
    assert.deepEqual({ ...peso.plausible }, { min: 6, max: 45 });
    for (const w of [6, 45]) assert.equal(run(w, new Set()).kind, "result", `${w} kg`);
    for (const w of [3, 5.99, 45.1, 70]) assert.equal(run(w, new Set()).kind, "confirm", `${w} kg`);
  });

  test("outside 3 to 70 kg there is no result, even when confirmed", () => {
    for (const w of [2.99, 70.1, 0, -5]) assert.equal(run(w).kind, "invalid", `${w} kg`);
  });

  test("the upper limits are the weights where the formula reaches NICE's 2,000 and 2,500 mL", () => {
    assert.equal(daily(peso.plausible.max), 2000);
    assert.equal(daily(peso.hardLimits.max), 2500);
  });

  test("a low weight names newborns; a high one names NICE's volume", () => {
    for (const k of ["belowMin", "belowPlausible"]) assert.match(peso.notes[k], /recém-nascidos \(até 28 dias\) nem para prematuros/);
    // A confirmed value keeps its alert in the result; a usual one has none.
    assert.deepEqual(run(3).notes, [peso.notes.belowPlausible]);
    assert.deepEqual(run(70).notes, [peso.notes.abovePlausible]);
    for (const w of [6, 45]) assert.deepEqual(run(w).notes, []);
    assert.match(peso.notes.abovePlausible, /2000 mL por dia.*feminino.*NICE/);
    assert.match(peso.notes.aboveMax, /2500 mL por dia.*masculino.*NICE/);
  });
});

test("the outputs say estimate, whole mL per day and per hour", () => {
  assert.deepEqual(
    def.outputs.map(({ label, unit, decimals }) => [label, unit, decimals]),
    [["Volume estimado por dia", "mL/dia", 0], ["Volume estimado por hora", "mL/h", 0]],
  );
});
