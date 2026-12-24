// Unit tests of the calculator page helpers (PDL-56, src/calc/page.ts), run by
// `make test`. The page's example comes from a case in cases.json, never from
// hand-typed numbers, and its references merge the definition's and the
// cases'. Each failure path throws, which fails the build of a page that hits it.
import assert from "node:assert/strict";
import { test } from "node:test";
import { defineCalculator } from "../src/calc/contract.ts";
import { formatConsulted, pageExample, pageReferences, pageText } from "../src/calc/page.ts";
import escolhaCases from "./fixtures/calc/escolha/cases.json" with { type: "json" };
import escolha from "./fixtures/calc/escolha/definition.ts";
import avisos from "../src/config/avisos.json" with { type: "json" };

const REF = { id: "ficticia", citation: "Referência fictícia.", url: "https://example.org/", consulted: "2026-12-19" };
const OTHER = { id: "outra", citation: "Outra referência fictícia.", url: "https://example.org/b", consulted: "2026-01-05" };

const def = defineCalculator({
  id: "pagina-teste",
  title: "Página de teste (fictícia)",
  status: "ativa",
  fields: [
    { id: "a", label: "Comprimento A", unit: "cm", hardLimits: { min: 1, max: 300 }, plausible: { min: 10, max: 200 } },
    { id: "b", label: "Massa B", unit: "kg", hardLimits: { min: 1, max: 300 }, plausible: { min: 10, max: 200 } },
  ],
  outputs: [
    { id: "soma", label: "Soma", unit: "cm", decimals: 1 },
    { id: "razao", label: "Razão", unit: "cm", decimals: 2 },
  ],
  references: [REF],
  compute: ({ a, b }) => ({ values: { soma: a + b, razao: a / b }, steps: [] }),
});

function cases(overrides = {}) {
  return {
    calculator: "pagina-teste",
    references: [REF, OTHER],
    cases: [
      {
        description: "Caso com decimais",
        reference: "outra",
        location: "Tabela 2",
        inputs: { a: 12.5, b: 4 },
        expected: { soma: 16.5, razao: 3.125 },
        tolerance: { soma: 0.05, razao: 0.005 },
      },
    ],
    ...overrides,
  };
}

test("the example of a calculator with a choice names the case's option first (PDL-172)", () => {
  assert.deepEqual(pageExample(escolha, escolhaCases, "Triplo de um comprimento").inputs, [
    { label: "Fator", text: "Triplo" },
    { label: "Comprimento X", text: "12,5 cm" },
  ]);
});

test("the example shows the case's inputs as typed and its outputs at their decimals", () => {
  const ex = pageExample(def, cases(), "Caso com decimais");
  assert.deepEqual(ex.inputs, [
    { label: "Comprimento A", text: "12,5 cm" },
    { label: "Massa B", text: "4 kg" },
  ]);
  // 3.125 at 2 decimals rounds half away from zero, as the result does.
  assert.deepEqual(ex.outputs, [
    { label: "Soma", text: "16,5 cm" },
    { label: "Razão", text: "3,13 cm" },
  ]);
  assert.equal(ex.location, "Tabela 2");
  assert.deepEqual(ex.reference, OTHER);
});

test("an example naming no case fails", () => {
  assert.throws(() => pageExample(def, cases(), "Caso inexistente"), /no case "Caso inexistente"/);
});

test("an example from an invalid cases.json fails with the case runner's message", () => {
  assert.throws(() => pageExample(def, cases({ calculator: "outra" }), "Caso com decimais"), /calculator is "outra"/);
  assert.throws(() => pageExample(def, cases({ cases: [] }), "Caso com decimais"), /no cases/);
});

test("references merge the definition's and the cases', once each, definition first", () => {
  assert.deepEqual(pageReferences(def, cases()), [REF, OTHER]);
});

test("one reference id with two different contents fails", () => {
  const clash = { ...REF, url: "https://example.org/outra" };
  assert.throws(() => pageReferences(def, cases({ references: [clash, OTHER] })), /reference "ficticia" differs/);
});

test("the date consulted reads as DD/MM/AAAA", () => {
  assert.equal(formatConsulted("2026-01-05"), "05/01/2026");
  assert.throws(() => formatConsulted("05/01/2026"), /YYYY-MM-DD/);
});

test("the page notice is the badge text and the clinical-judgement line, verbatim", () => {
  assert.equal(pageText.notice, `Não validada clinicamente. ${avisos.julgamentoClinico}`);
});
