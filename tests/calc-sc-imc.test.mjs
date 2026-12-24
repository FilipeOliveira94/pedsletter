// Unit tests of the body surface area (PDL-61, PDL-172) and BMI (PDL-61) calculators, run by
// `make test`. The published cases run in calc-cases.test.mjs; here are the
// limits Filipe approved, the confirmation, the shape of the output and the
// cited sources. Every value goes through evaluate(), as on the page.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, test } from "node:test";
import imc from "../src/calc/imc/definition.ts";
import { runCase } from "../src/calc/cases.ts";
import { evaluate } from "../src/calc/runtime.ts";
import sc from "../src/calc/superficie-corporal/definition.ts";

const NONE = new Set();
const run = (def, peso, altura, confirmed = NONE, formula = "mosteller") =>
  evaluate(def, { peso, altura }, confirmed, def.choices ? { formula } : undefined);
const casesOf = (id) => JSON.parse(readFileSync(new URL(`../src/calc/${id}/cases.json`, import.meta.url), "utf8")).cases;

for (const def of [sc, imc]) {
  describe(def.id, () => {
    test("weight in kg and height in cm, with the approved limits", () => {
      assert.deepEqual(
        def.fields.map(({ id, unit, hardLimits, plausible }) => ({ id, unit, hardLimits: { ...hardLimits }, plausible: { ...plausible } })),
        [
          { id: "peso", unit: "kg", hardLimits: { min: 0.2, max: 350 }, plausible: { min: 0.4, max: 200 } },
          { id: "altura", unit: "cm", hardLimits: { min: 20, max: 250 }, plausible: { min: 30, max: 210 } },
        ],
      );
    });

    test("outside a hard limit there is no result, even when confirmed", () => {
      const all = new Set(["peso", "altura"]);
      for (const [peso, altura] of [[0.19, 100], [350.1, 100], [20, 19.9], [20, 250.1], [0, 100], [-5, 100], [20, 0]]) {
        assert.equal(run(def, peso, altura, all).kind, "invalid", `${peso} kg, ${altura} cm`);
      }
    });

    test("on a hard limit the value is implausible: it asks first, then computes", () => {
      for (const [peso, altura, field] of [[0.2, 50, "peso"], [350, 170, "peso"], [2, 20, "altura"], [80, 250, "altura"]]) {
        assert.equal(run(def, peso, altura).kind, "confirm", `${peso} kg, ${altura} cm`);
        assert.equal(run(def, peso, altura, new Set([field])).kind, "result", `${peso} kg, ${altura} cm`);
      }
    });

    test("on the edges of the usual range it computes without asking", () => {
      for (const [peso, altura] of [[0.4, 30], [200, 210]]) assert.equal(run(def, peso, altura).kind, "result");
      for (const [peso, altura] of [[0.39, 30], [200.1, 210], [0.4, 29.9], [200, 210.1]]) {
        assert.equal(run(def, peso, altura).kind, "confirm", `${peso} kg, ${altura} cm`);
      }
    });

    test("the last step shows the same number as the result", () => {
      const r = run(def, 16.9, 105.4);
      assert.equal(r.kind, "result");
      assert.equal(r.steps.at(-1).text, r.outputs[0].text);
    });

    test("at least 5 published cases, 2 of them under 20 kg", () => {
      const cases = casesOf(def.id);
      assert.ok(cases.length >= 5);
      assert.ok(cases.filter((c) => c.inputs.peso < 20).length >= 2);
    });
  });
}

test("body surface area: one output, in m² with 2 decimals, and the Mosteller and INCA sources", () => {
  assert.deepEqual(sc.outputs.map(({ id, unit, decimals }) => ({ id, unit, decimals })), [{ id: "sc", unit: "m²", decimals: 2 }]);
  const urls = sc.references.map((r) => r.url);
  assert.ok(urls.includes("https://doi.org/10.1056/NEJM198710223171717"));
  assert.ok(urls.some((u) => u.startsWith("https://ninho.inca.gov.br/")));
});

test("body surface area offers four formulas and starts on Mosteller; Boyd is left out (PDL-172)", () => {
  assert.equal(sc.choices.length, 1);
  const [formula] = sc.choices;
  assert.equal(formula.label, "Fórmula");
  assert.equal(formula.initial, "mosteller");
  assert.deepEqual(formula.options.map((o) => o.label), ["Mosteller", "DuBois", "Haycock", "Gehan-George"]);
});

test("the Mosteller cases of PDL-61 are unchanged", () => {
  const mosteller = casesOf(sc.id).filter((c) => c.choices.formula === "mosteller");
  assert.deepEqual(
    mosteller.map((c) => [c.description, c.reference, c.inputs.peso, c.inputs.altura, c.expected.sc, c.tolerance.sc]),
    [
      ["Lactente de 2 kg e 52 cm", "germanna-2026", 2, 52, 0.17, 0.005],
      ["Pessoa de 18 kg e 106 cm", "germanna-2026", 18, 106, 0.73, 0.005],
      ["Pessoa de 114 kg e 168 cm", "germanna-2026", 114, 168, 2.31, 0.005],
      ["Paciente de 74 kg e 166 cm", "cco-2012", 74, 166, 1.847, 0.005],
      ["Paciente de 50 kg e 1,64 m", "inca-2024", 50, 164, 1.51, 0.005],
    ],
  );
  for (const c of mosteller) assert.equal(runCase(sc, c).kind, "pass", c.description);
});

test("each formula has a published case that every other formula fails, so none can stand in for another", () => {
  const ids = sc.choices[0].options.map((o) => o.id);
  const cases = casesOf(sc.id);
  for (const id of ids) {
    const own = cases.filter((c) => c.choices.formula === id);
    const others = ids.filter((x) => x !== id);
    const telling = own.filter((c) => others.every((formula) => runCase(sc, { ...c, choices: { formula } }).kind === "mismatch"));
    assert.ok(telling.length > 0, id);
  }
});

test("each formula's source is cited, and the math shown is the chosen formula's", () => {
  const ids = sc.references.map((r) => r.id);
  for (const id of ["mosteller-1987", "dubois-1916", "haycock-1978", "cco-2012"]) assert.ok(ids.includes(id), id);
  const steps = sc.choices[0].options.map((o) => run(sc, 18, 106, NONE, o.id).steps.map((s) => s.description));
  assert.deepEqual(steps, [
    ["Superfície corporal = √(altura × peso ÷ 3600)"],
    ["Superfície corporal = 0,007184 × altura^0,725 × peso^0,425"],
    ["Superfície corporal = 0,024265 × altura^0,3964 × peso^0,5378"],
    ["Superfície corporal = 0,0235 × altura^0,42246 × peso^0,51456"],
  ]);
});

test("BMI: one output, in kg/m² with 1 decimal, so no classification can show", () => {
  assert.deepEqual(imc.outputs.map(({ id, unit, decimals }) => ({ id, unit, decimals })), [{ id: "imc", unit: "kg/m²", decimals: 1 }]);
  const hosts = new Set(imc.references.map((r) => new URL(r.url).host));
  assert.ok(hosts.has("www.sbp.com.br") && hosts.has("bvsms.saude.gov.br"));
});
