// Fictional calculator for the engine tests and the island size check (PDL-53).
// Plain arithmetic, not a clinical formula; it lives under tests/ and never
// ships. A real calculator has the same shape in src/calc/<id>/definition.ts.
import { defineCalculator } from "../../../../src/calc/contract.ts";

export default defineCalculator({
  id: "demo",
  title: "Demonstração (fictícia)",
  status: "ativa",
  fields: [
    { id: "a", label: "Comprimento A", unit: "cm", hardLimits: { min: 1, max: 300 }, plausible: { min: 10, max: 200 } },
    { id: "b", label: "Comprimento B", unit: "cm", hardLimits: { min: 1, max: 300 }, plausible: { min: 10, max: 200 } },
  ],
  outputs: [
    { id: "soma", label: "Soma", unit: "cm", decimals: 1 },
    { id: "media", label: "Média", unit: "cm", decimals: 2 },
  ],
  references: [
    { id: "ficticia", citation: "Referência fictícia para os testes do motor.", url: "https://example.org/", consulted: "2026-12-19" },
  ],
  compute: ({ a, b }) => {
    const soma = a + b;
    const media = soma / 2;
    return {
      values: { soma, media },
      steps: [
        { description: "Soma = A + B", value: soma, unit: "cm", decimals: 1 },
        { description: "Média = Soma ÷ 2", value: media, unit: "cm", decimals: 2 },
      ],
    };
  },
});
