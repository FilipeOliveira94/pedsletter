// Unit tests for the calculator runtime (PDL-53), run by `make test` with
// Node's built-in runner; Node strips the types from the .ts sources. Every
// path that must not show a result also asserts that compute never ran.
import assert from "node:assert/strict";
import { test } from "node:test";
import { defineCalculator } from "../src/calc/contract.ts";
import { evaluate, formatNumber, formatValue } from "../src/calc/runtime.ts";
import demo from "./fixtures/calc/demo/definition.ts";

// weight: hard 0.3–150 kg, plausible 1–120 kg; height: hard 20–250 cm, plausible 40–220 cm.
function calc({ status = "ativa", compute, refuse } = {}) {
  const calls = [];
  const def = defineCalculator({
    id: "teste",
    title: "Teste",
    status,
    fields: [
      { id: "peso", label: "Peso", unit: "kg", hardLimits: { min: 0.3, max: 150 }, plausible: { min: 1, max: 120 } },
      { id: "altura", label: "Altura", unit: "cm", hardLimits: { min: 20, max: 250 }, plausible: { min: 40, max: 220 } },
    ],
    outputs: [{ id: "razao", label: "Razão", unit: "kg/m²", decimals: 1 }],
    references: [{ id: "r1", citation: "Fonte fictícia.", url: "https://example.org/", consulted: "2026-12-19" }],
    ...(refuse && { refuse }),
    compute: (values) => {
      calls.push(values);
      if (compute) return compute(values);
      const m = values.altura / 100;
      const razao = values.peso / (m * m);
      return { values: { razao }, steps: [{ description: "Altura ao quadrado", value: m * m, unit: "m²", decimals: 2 }] };
    },
  });
  return { def, calls };
}

const ok = { peso: 70, altura: 175 };

test("valid values give a result with each output, step and input echoed with its unit", () => {
  const { def, calls } = calc();
  const r = evaluate(def, ok);
  assert.equal(r.kind, "result");
  assert.equal(calls.length, 1);
  assert.deepEqual(r.outputs, [{ id: "razao", label: "Razão", value: 70 / 1.75 ** 2, unit: "kg/m²", text: "22,9 kg/m²" }]);
  assert.deepEqual(r.inputs, [
    { field: "peso", label: "Peso", value: 70, unit: "kg", text: "70 kg" },
    { field: "altura", label: "Altura", value: 175, unit: "cm", text: "175 cm" },
  ]);
  assert.deepEqual(r.steps, [{ description: "Altura ao quadrado", value: 1.75 ** 2, unit: "m²", text: "3,06 m²" }]);
});

test("the input echo keeps the decimals that were typed", () => {
  const { def } = calc();
  const r = evaluate(def, { peso: 12.5, altura: 88.25 });
  assert.deepEqual(r.inputs.map((i) => i.text), ["12,5 kg", "88,25 cm"]);
});

test("hard limits are inclusive", () => {
  const { def, calls } = calc();
  assert.equal(evaluate(def, { peso: 0.3, altura: 250 }, new Set(["peso", "altura"])).kind, "result");
  assert.equal(evaluate(def, { peso: 150, altura: 20 }, new Set(["peso", "altura"])).kind, "result");
  assert.equal(calls.length, 2);
});

const blocked = [
  ["below the hard min", { peso: 0.29, altura: 175 }, [{ field: "peso", reason: "belowMin", limit: 0.3 }]],
  ["above the hard max", { peso: 150.01, altura: 175 }, [{ field: "peso", reason: "aboveMax", limit: 150 }]],
  ["zero", { peso: 0, altura: 175 }, [{ field: "peso", reason: "belowMin", limit: 0.3 }]],
  ["a negative value", { peso: -70, altura: 175 }, [{ field: "peso", reason: "belowMin", limit: 0.3 }]],
  ["NaN", { peso: NaN, altura: 175 }, [{ field: "peso", reason: "notFinite" }]],
  ["Infinity", { peso: 70, altura: Infinity }, [{ field: "altura", reason: "notFinite" }]],
  ["a missing field", { peso: 70 }, [{ field: "altura", reason: "missing" }]],
  ["a string instead of a number", { peso: "70", altura: 175 }, [{ field: "peso", reason: "notFinite" }]],
  [
    "two bad fields at once",
    { peso: 151, altura: 10 },
    [
      { field: "peso", reason: "aboveMax", limit: 150 },
      { field: "altura", reason: "belowMin", limit: 20 },
    ],
  ],
];

for (const [name, values, errors] of blocked) {
  test(`a value ${name} gives field errors, no result, and compute never runs`, () => {
    const { def, calls } = calc();
    const r = evaluate(def, values, new Set(["peso", "altura"]));
    assert.deepEqual(r, { kind: "invalid", errors });
    assert.equal(calls.length, 0);
  });
}

test("a hard-limit error wins over an implausible value in another field", () => {
  const { def, calls } = calc();
  const r = evaluate(def, { peso: 130, altura: 300 });
  assert.deepEqual(r, { kind: "invalid", errors: [{ field: "altura", reason: "aboveMax", limit: 250 }] });
  assert.equal(calls.length, 0);
});

test("an implausible value asks for confirmation, and compute does not run", () => {
  const { def, calls } = calc();
  const r = evaluate(def, { peso: 130, altura: 175 });
  assert.deepEqual(r, { kind: "confirm", warnings: [{ field: "peso", reason: "abovePlausible", limit: 120 }] });
  assert.equal(calls.length, 0);
});

test("plausible limits are inclusive", () => {
  const { def } = calc();
  assert.equal(evaluate(def, { peso: 1, altura: 220 }).kind, "result");
  assert.equal(evaluate(def, { peso: 120, altura: 40 }).kind, "result");
});

test("confirming only some implausible fields still asks for the rest", () => {
  const { def, calls } = calc();
  const values = { peso: 0.5, altura: 230 };
  const r = evaluate(def, values, new Set(["peso"]));
  assert.deepEqual(r, { kind: "confirm", warnings: [{ field: "altura", reason: "abovePlausible", limit: 220 }] });
  assert.equal(calls.length, 0);
  assert.equal(evaluate(def, values, new Set(["peso", "altura"])).kind, "result");
  assert.equal(calls.length, 1);
});

test("a confirmation for a field that is plausible changes nothing", () => {
  const { def } = calc();
  assert.equal(evaluate(def, ok, new Set(["peso"])).kind, "result");
});

test("a suspended calculator never computes, even with valid values", () => {
  const { def, calls } = calc({ status: "suspensa" });
  assert.deepEqual(evaluate(def, ok), { kind: "suspended" });
  assert.deepEqual(evaluate(def, { peso: -1 }), { kind: "suspended" });
  assert.equal(calls.length, 0);
});

const broken = [
  ["NaN", () => ({ values: { razao: NaN }, steps: [] })],
  ["Infinity", () => ({ values: { razao: Infinity }, steps: [] })],
  ["a missing output", () => ({ values: {}, steps: [] })],
  ["a non-finite step", () => ({ values: { razao: 20 }, steps: [{ description: "x", value: NaN, unit: "kg", decimals: 1 }] })],
  ["a step unit outside the catalog", () => ({ values: { razao: 20 }, steps: [{ description: "x", value: 1, unit: "mg", decimals: 1 }] })],
  ["a step with bad decimals", () => ({ values: { razao: 20 }, steps: [{ description: "x", value: 1, unit: "kg", decimals: 9 }] })],
  ["a throw", () => { throw new Error("bug"); }],
];

for (const [name, compute] of broken) {
  test(`a compute that returns ${name} fails with no partial result`, () => {
    const { def, calls } = calc({ compute });
    assert.deepEqual(evaluate(def, ok), { kind: "failed" });
    assert.equal(calls.length, 1);
  });
}

test("compute gets a frozen copy, so it cannot change the echoed inputs", () => {
  const { def, calls } = calc({
    compute: (values) => {
      values.peso = 999; // throws: ES modules are strict and the copy is frozen
      return { values: { razao: 1 }, steps: [] };
    },
  });
  assert.deepEqual(evaluate(def, ok), { kind: "failed" });
  assert.equal(calls.length, 1);
  assert.ok(Object.isFrozen(calls[0]));
});

test("a definition that skipped defineCalculator never computes, even with NaN limits", () => {
  const calls = [];
  const raw = {
    id: "cru",
    title: "Cru",
    status: "ativa",
    fields: [{ id: "a", label: "A", unit: "kg", hardLimits: { min: NaN, max: NaN }, plausible: { min: NaN, max: NaN } }],
    outputs: [{ id: "x", label: "X", unit: "kg", decimals: 1 }],
    references: [],
    compute: (v) => (calls.push(v), { values: { x: v.a }, steps: [] }),
  };
  assert.deepEqual(evaluate(raw, { a: 1e9 }), { kind: "failed" });
  assert.equal(calls.length, 0);
});

test("the fixture calculator runs through the engine with no engine change", () => {
  const r = evaluate(demo, { a: 12.5, b: 33.3 });
  assert.equal(r.kind, "result");
  assert.deepEqual(r.outputs.map((o) => o.text), ["45,8 cm", "22,90 cm"]);
});

test("formatValue uses the decimal comma, fixed decimals and the unit", () => {
  assert.equal(formatValue(1.8125, 2, "m²"), "1,81 m²");
  assert.equal(formatValue(22.857, 1, "kg/m²"), "22,9 kg/m²");
  assert.equal(formatValue(60, 2, "cm"), "60,00 cm");
});

test("formatNumber never groups thousands, so no result reads as an ambiguous 1.500", () => {
  assert.equal(formatNumber(1500, 0), "1500");
  assert.equal(formatNumber(1234567.891, 1), "1234567,9");
});

test("formatNumber rounds half away from zero on the decimal shown", () => {
  assert.equal(formatNumber(2.345, 2), "2,35");
  assert.equal(formatNumber(1.005, 2), "1,01");
  assert.equal(formatNumber(0.125, 2), "0,13");
  assert.equal(formatNumber(2.5, 0), "3");
  assert.equal(formatNumber(-2.5, 0), "-3");
});

test("formatNumber never shows a negative zero", () => {
  assert.equal(formatNumber(-0, 1), "0,0");
  assert.equal(formatNumber(-0.001, 2), "0,00");
});

test("formatNumber refuses decimals outside 0–4 and non-finite values", () => {
  assert.throws(() => formatNumber(1, 5), /decimals/);
  assert.throws(() => formatNumber(1, -1), /decimals/);
  assert.throws(() => formatNumber(NaN, 1), /finite/);
});

// ---- Choices (PDL-172) -----------------------------------------------------

function withChoice() {
  const calls = [];
  const def = defineCalculator({
    id: "teste-escolha",
    title: "Teste",
    status: "ativa",
    choices: [
      { id: "modo", label: "Modo", options: [{ id: "um", label: "Vezes um" }, { id: "dois", label: "Vezes dois" }], initial: "um" },
    ],
    fields: [{ id: "peso", label: "Peso", unit: "kg", hardLimits: { min: 1, max: 150 }, plausible: { min: 2, max: 120 } }],
    outputs: [{ id: "total", label: "Total", unit: "kg", decimals: 1 }],
    references: [{ id: "r1", citation: "Fonte fictícia.", url: "https://example.org/", consulted: "2026-12-24" }],
    compute: (values, choices) => {
      calls.push(choices);
      return { values: { total: values.peso * (choices.modo === "dois" ? 2 : 1) }, steps: [] };
    },
  });
  return { def, calls };
}

test("the chosen option reaches compute, frozen, and the result names it", () => {
  const { def, calls } = withChoice();
  const r = evaluate(def, { peso: 10 }, new Set(), { modo: "dois" });
  assert.equal(r.kind, "result");
  assert.equal(r.outputs[0].text, "20,0 kg");
  assert.deepEqual(r.choices, [{ choice: "modo", label: "Modo", option: "dois", text: "Vezes dois" }]);
  assert.deepEqual({ ...calls[0] }, { modo: "dois" });
  assert.ok(Object.isFrozen(calls[0]));
});

for (const [name, choices, reason] of [
  ["no choices at all", undefined, "missing"],
  ["an empty choices object", {}, "missing"],
  ["a null choice", { modo: null }, "missing"],
  ["an empty string", { modo: "" }, "notAnOption"],
  ["an unknown option", { modo: "tres" }, "notAnOption"],
  ["an option's label instead of its id", { modo: "Vezes dois" }, "notAnOption"],
  ["an Object.prototype name", { modo: "constructor" }, "notAnOption"],
  ["a value that is not a string", { modo: ["dois"] }, "notAnOption"],
]) {
  test(`${name}: invalid, never the initial option, and compute never runs`, () => {
    const { def, calls } = withChoice();
    const r = evaluate(def, { peso: 10 }, new Set(["peso"]), choices);
    assert.deepEqual(r, { kind: "invalid", errors: [{ field: "modo", reason }] });
    assert.equal(calls.length, 0);
  });
}

test("a valid choice does not skip the limits or the confirmation", () => {
  const { def, calls } = withChoice();
  assert.equal(evaluate(def, { peso: 151 }, new Set(["peso"]), { modo: "um" }).kind, "invalid");
  assert.equal(evaluate(def, { peso: 1.5 }, new Set(), { modo: "um" }).kind, "confirm");
  assert.equal(calls.length, 0);
});

test("a numeric-only calculator has no choices in its result", () => {
  const { def } = calc();
  assert.deepEqual(evaluate(def, ok).choices, []);
});

// ---- Fields of one option and dates (PDL-67) --------------------------------

function withModes({ refuse } = {}) {
  const calls = [];
  const def = defineCalculator({
    id: "teste",
    title: "Teste",
    status: "ativa",
    choices: [{ id: "modo", label: "Modo", options: [{ id: "peso", label: "Peso" }, { id: "dia", label: "Dia" }], initial: "peso" }],
    fields: [
      { id: "kg", label: "Peso", unit: "kg", when: { choice: "modo", option: "peso" }, hardLimits: { min: 1, max: 150 }, plausible: { min: 2, max: 120 } },
      { id: "quando", label: "Quando", unit: "data", when: { choice: "modo", option: "dia" }, hardLimits: { min: 0, max: 30000 }, plausible: { min: 0, max: 30000 } },
      { id: "dias", label: "Dias", unit: "dias", hardLimits: { min: 0, max: 40 }, plausible: { min: 0, max: 30 } },
    ],
    outputs: [{ id: "total", label: "Total", unit: "dias", decimals: 0 }],
    references: [{ id: "r1", citation: "Fonte fictícia.", url: "https://example.org/", consulted: "2026-12-24" }],
    ...(refuse ? { refuse: (values, choices) => (calls.push("refuse"), refuse(values, choices)) } : {}),
    compute: (values, { modo }) => {
      calls.push(values);
      const total = modo === "dia" ? values.quando + values.dias : values.kg;
      return { values: { total }, steps: [{ description: "Data", value: modo === "dia" ? total : 0, unit: "data", decimals: 0 }] };
    },
  });
  return { def, calls };
}

test("only the fields of the chosen option are needed, checked and echoed; compute gets NaN for the others", () => {
  const { def, calls } = withModes();
  const r = evaluate(def, { quando: 20301, dias: 1, kg: 9999 }, new Set(), { modo: "dia" });
  assert.equal(r.kind, "result");
  assert.deepEqual(r.inputs.map((i) => i.text), ["01/08/2025", "1 dia"]);
  assert.deepEqual(r.steps.map((s) => s.text), ["02/08/2025"]);
  assert.deepEqual({ ...calls[0] }, { kg: NaN, quando: 20301, dias: 1 });
  assert.deepEqual(evaluate(def, { dias: 1 }, new Set(), { modo: "dia" }).errors, [{ field: "quando", reason: "missing" }]);
});

test("a compute that reads a field of the other option gives no result", () => {
  const def = defineCalculator({ ...withModes().def, compute: ({ kg }) => ({ values: { total: kg }, steps: [] }) });
  assert.deepEqual(evaluate(def, { quando: 1, dias: 1 }, new Set(), { modo: "dia" }), { kind: "failed" });
});

test("refuse gets the choices and may refuse several fields; an empty list accepts the values", () => {
  const { def, calls } = withModes({
    refuse: ({ kg, dias }, { modo }) => (modo === "peso" && dias > kg ? ["kg", "dias"].map((field) => ({ field, message: `${field}: não.` })) : []),
  });
  const errors = ["kg", "dias"].map((field) => ({ field, reason: "refused", message: `${field}: não.` }));
  assert.deepEqual(evaluate(def, { kg: 10, dias: 35 }, new Set(), { modo: "peso" }), { kind: "invalid", errors });
  assert.deepEqual(calls, ["refuse"]);
  assert.equal(evaluate(def, { kg: 40, dias: 35 }, new Set(), { modo: "peso" }).kind, "confirm");
  assert.equal(evaluate(def, { kg: 40, dias: 35 }, new Set(["dias"]), { modo: "peso" }).kind, "result");
  assert.equal(evaluate(def, { quando: 1, dias: 1 }, new Set(), { modo: "dia" }).kind, "result");
});

test("a refusal on a field the form does not show gives no result", () => {
  const { def, calls } = withModes({ refuse: () => ({ field: "quando", message: "x" }) });
  assert.deepEqual(evaluate(def, { kg: 10, dias: 1 }, new Set(), { modo: "peso" }), { kind: "failed" });
  assert.deepEqual(calls, ["refuse"]);
});

test("a unit that is a word takes the singular after 1 alone", () => {
  assert.equal(formatValue(1, 0, "meses"), "1 mês");
  assert.equal(formatValue(0, 0, "meses"), "0 meses");
  assert.equal(formatValue(2, 0, "semanas"), "2 semanas");
  assert.equal(formatValue(1, 1, "dias"), "1,0 dias");
  assert.equal(formatValue(1, 0, "kg"), "1 kg");
});

// PDL-68: values that are fine one by one but not together.
const REFUSAL = { field: "altura", message: "Não combinam." };

test("a refusal gives its field error before any confirmation, and compute never runs", () => {
  const seen = [];
  const { def, calls } = calc({ refuse: (v) => (seen.push(v), REFUSAL) });
  const errors = [{ field: "altura", reason: "refused", message: "Não combinam." }];
  assert.deepEqual(evaluate(def, ok), { kind: "invalid", errors });
  assert.deepEqual(evaluate(def, { peso: 130, altura: 175 }), { kind: "invalid", errors });
  assert.deepEqual(seen, [ok, { peso: 130, altura: 175 }]);
  assert.equal(calls.length, 0);
});

test("refuse sees only values inside the hard limits, and null accepts them", () => {
  const seen = [];
  const { def } = calc({ refuse: (v) => (seen.push(v), null) });
  assert.equal(evaluate(def, { peso: 151, altura: 175 }).errors[0].reason, "aboveMax");
  assert.equal(evaluate(def, { peso: 70 }).errors[0].reason, "missing");
  assert.equal(seen.length, 0);
  assert.equal(evaluate(def, { peso: 130, altura: 175 }).kind, "confirm");
  assert.equal(evaluate(def, ok).kind, "result");
  assert.equal(seen.length, 2);
});

for (const [name, refuse] of [
  ["throws", () => { throw new Error("x"); }],
  ["names an unknown field", () => ({ field: "idade", message: "Texto." })],
  ["has an empty message", () => ({ field: "peso", message: " " })],
]) {
  test(`a refuse that ${name} fails with no value, and compute never runs`, () => {
    let ran = 0;
    const { def, calls } = calc({ refuse: () => (ran += 1, refuse()) });
    assert.deepEqual(evaluate(def, ok), { kind: "failed" });
    assert.deepEqual([ran, calls.length], [1, 0]);
  });
}

test("compute's own notes come with the result; without them the list is empty", () => {
  const compute = () => ({ values: { razao: 1 }, steps: [], notes: ["Limiar."] });
  assert.deepEqual(evaluate(calc({ compute }).def, ok).notes, ["Limiar."]);
  assert.deepEqual(evaluate(calc().def, ok).notes, []);
});
