// Fictional calculator with a choice (PDL-172), for the engine and browser
// tests. Plain arithmetic, not a clinical formula; it lives under tests/ and
// never ships.
import { defineCalculator } from "../../../../src/calc/contract.ts";

export default defineCalculator({
  id: "escolha",
  title: "Escolha (fictícia)",
  status: "ativa",
  choices: [
    {
      id: "fator",
      label: "Fator",
      options: [
        { id: "dobro", label: "Dobro" },
        { id: "triplo", label: "Triplo" },
      ],
      initial: "dobro",
    },
  ],
  fields: [{ id: "x", label: "Comprimento X", unit: "cm", hardLimits: { min: 1, max: 300 }, plausible: { min: 10, max: 200 } }],
  outputs: [{ id: "total", label: "Total", unit: "cm", decimals: 1 }],
  references: [
    { id: "ficticia", citation: "Referência fictícia para os testes do motor.", url: "https://example.org/", consulted: "2026-12-24" },
  ],
  compute: ({ x }, { fator }) => {
    const total = x * { dobro: 2, triplo: 3 }[fator];
    return { values: { total }, steps: [{ description: "Total = fator × X", value: total, unit: "cm", decimals: 1 }] };
  },
});
