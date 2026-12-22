// Unit tests of the body surface area and BMI calculators (PDL-61), run by
// `make test`. The published cases run in calc-cases.test.mjs; here are the
// limits Filipe approved, the confirmation, the shape of the output and the
// cited sources. Every value goes through evaluate(), as on the page.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, test } from "node:test";
import imc from "../src/calc/imc/definition.ts";
import { evaluate } from "../src/calc/runtime.ts";
import sc from "../src/calc/superficie-corporal/definition.ts";

const NONE = new Set();
const run = (def, peso, altura, confirmed = NONE) => evaluate(def, { peso, altura }, confirmed);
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

test("body surface area is Mosteller, not DuBois or Haycock", () => {
  // 114 kg and 168 cm: DuBois gives about 2.21 and Haycock about 2.36.
  assert.equal(run(sc, 114, 168).outputs[0].text, "2,31 m²");
});

test("BMI: one output, in kg/m² with 1 decimal, so no classification can show", () => {
  assert.deepEqual(imc.outputs.map(({ id, unit, decimals }) => ({ id, unit, decimals })), [{ id: "imc", unit: "kg/m²", decimals: 1 }]);
  const hosts = new Set(imc.references.map((r) => new URL(r.url).host));
  assert.ok(hosts.has("www.sbp.com.br") && hosts.has("bvsms.saude.gov.br"));
});
