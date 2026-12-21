// Suspended fictional calculator for the <Calculator> browser test (PDL-54).
// Not in a <id>/definition.ts folder on purpose: it is no calculator, so the
// island size check and the case runner (PDL-55) never pick it up.
import { defineCalculator } from "../../../../src/calc/contract.ts";

export default defineCalculator({
  id: "suspensa",
  title: "Suspensa (fictícia)",
  status: "suspensa",
  fields: [{ id: "x", label: "Comprimento X", unit: "cm", hardLimits: { min: 1, max: 300 }, plausible: { min: 10, max: 200 } }],
  outputs: [{ id: "dobro", label: "Dobro", unit: "cm", decimals: 0 }],
  references: [
    { id: "ficticia", citation: "Referência fictícia para os testes do motor.", url: "https://example.org/", consulted: "2026-12-20" },
  ],
  compute: ({ x }) => ({ values: { dobro: 2 * x }, steps: [] }),
});
