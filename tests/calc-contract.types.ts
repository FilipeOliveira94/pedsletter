// Type-level tests of the calculator contract (PDL-53), checked by `make lint`
// (astro check). Each @ts-expect-error marks a definition the types must
// refuse; if the contract ever accepts it, the directive is unused and lint
// fails (ts2578). Nothing here runs.
import { defineCalculator, type CaseFile, type NumericField, type OutputSpec, type Step } from "../src/calc/contract.ts";
import { exact } from "../src/calc/exact.ts";
import { evaluate } from "../src/calc/runtime.ts";
import type { Unit } from "../src/calc/units.ts";
import demoCases from "./fixtures/calc/demo/cases.json";
import demo from "./fixtures/calc/demo/definition.ts";

const limits = { hardLimits: { min: 1, max: 300 }, plausible: { min: 10, max: 200 } } as const;

// A numeric field always has a unit (AGENTS.md §6).
// @ts-expect-error no unit
const noUnit: NumericField = { id: "a", label: "A", ...limits };
// @ts-expect-error empty unit
const emptyUnit: NumericField = { id: "a", label: "A", unit: "", ...limits };
// @ts-expect-error a unit outside the catalog (typo)
const typoUnit: NumericField = { id: "a", label: "A", unit: "kgg", ...limits };
// @ts-expect-error a drug-dose unit is not in the catalog (AGENTS.md §4)
const doseUnit: NumericField = { id: "a", label: "A", unit: "mg/kg", ...limits };
const anyString: string = "kg";
// @ts-expect-error a plain string is not a unit
const stringUnit: NumericField = { id: "a", label: "A", unit: anyString, ...limits };
// @ts-expect-error a field without hard limits
const noHardLimits: NumericField = { id: "a", label: "A", unit: "kg", plausible: { min: 10, max: 200 } };
// @ts-expect-error a field without a plausible range
const noPlausible: NumericField = { id: "a", label: "A", unit: "kg", hardLimits: { min: 1, max: 300 } };

// Outputs and steps carry a unit too.
// @ts-expect-error an output without a unit
const outputNoUnit: OutputSpec = { id: "x", label: "X", decimals: 1 };
// @ts-expect-error a step without a unit
const stepNoUnit: Step = { description: "x", value: 1, decimals: 1 };

// The values compute receives and returns are typed by the field and output ids.
const typed = defineCalculator({
  id: "tipos",
  title: "Tipos",
  status: "ativa",
  fields: [{ id: "peso", label: "Peso", unit: "kg", ...limits }],
  outputs: [{ id: "dobro", label: "Dobro", unit: "kg", decimals: 1 }],
  references: [{ id: "r", citation: "Fictícia.", url: "https://example.org/", consulted: "2026-12-19" }],
  // @ts-expect-error "altura" is not a field of this calculator
  compute: ({ peso, altura }) => ({ values: { dobro: peso * 2 + altura }, steps: [] }),
});
defineCalculator({
  id: "tipos-saida",
  title: "Tipos",
  status: "ativa",
  fields: [{ id: "peso", label: "Peso", unit: "kg", ...limits }],
  outputs: [{ id: "dobro", label: "Dobro", unit: "kg", decimals: 1 }],
  references: [{ id: "r", citation: "Fictícia.", url: "https://example.org/", consulted: "2026-12-19" }],
  // @ts-expect-error the output "dobro" is missing from the values
  compute: ({ peso }) => ({ values: { triplo: peso * 3 }, steps: [] }),
});
defineCalculator({
  id: "tipos-status",
  title: "Tipos",
  // @ts-expect-error status is "ativa" or "suspensa"
  status: "rascunho",
  fields: [{ id: "peso", label: "Peso", unit: "kg", ...limits }],
  outputs: [{ id: "dobro", label: "Dobro", unit: "kg", decimals: 1 }],
  references: [{ id: "r", citation: "Fictícia.", url: "https://example.org/", consulted: "2026-12-19" }],
  compute: ({ peso }) => ({ values: { dobro: peso * 2 }, steps: [] }),
});

// The chosen option ids are typed too (PDL-172).
defineCalculator({
  id: "tipos-escolha",
  title: "Tipos",
  status: "ativa",
  choices: [{ id: "modo", label: "Modo", options: [{ id: "um", label: "Um" }, { id: "dois", label: "Dois" }], initial: "um" }],
  fields: [{ id: "peso", label: "Peso", unit: "kg", ...limits }],
  outputs: [{ id: "dobro", label: "Dobro", unit: "kg", decimals: 1 }],
  references: [{ id: "r", citation: "Fictícia.", url: "https://example.org/", consulted: "2026-12-24" }],
  compute: ({ peso }, { modo }) => {
    // @ts-expect-error "tres" is not an option of this choice
    if (modo === "tres") return { values: { dobro: 0 }, steps: [] };
    return { values: { dobro: peso * { um: 1, dois: 2 }[modo] }, steps: [] };
  },
});
defineCalculator({
  id: "tipos-inicial",
  title: "Tipos",
  status: "ativa",
  // @ts-expect-error the initial option is not in the list
  choices: [{ id: "modo", label: "Modo", options: [{ id: "um", label: "Um" }, { id: "dois", label: "Dois" }], initial: "tres" }],
  fields: [{ id: "peso", label: "Peso", unit: "kg", ...limits }],
  outputs: [{ id: "dobro", label: "Dobro", unit: "kg", decimals: 1 }],
  references: [{ id: "r", citation: "Fictícia.", url: "https://example.org/", consulted: "2026-12-24" }],
  compute: ({ peso }) => ({ values: { dobro: peso * 2 }, steps: [] }),
});

defineCalculator({
  id: "tipos-recusa",
  title: "Tipos",
  status: "ativa",
  fields: [{ id: "peso", label: "Peso", unit: "kg", ...limits }],
  outputs: [{ id: "dobro", label: "Dobro", unit: "kg", decimals: 1 }],
  references: [{ id: "r", citation: "Fictícia.", url: "https://example.org/", consulted: "2026-12-24" }],
  // @ts-expect-error a refusal names one of the definition's fields
  refuse: () => ({ field: "altura", message: "Texto." }),
  compute: ({ peso }) => ({ values: { dobro: peso * 2 }, steps: [] }),
});

// A choice may start unselected (PDL-69); compute still gets one of its options.
defineCalculator({
  id: "tipos-sem-inicial",
  title: "Tipos",
  status: "ativa",
  choices: [{ id: "modo", label: "Modo", options: [{ id: "um", label: "Um" }, { id: "dois", label: "Dois" }] }],
  fields: [{ id: "peso", label: "Peso", unit: "kg", ...limits }],
  outputs: [{ id: "dobro", label: "Dobro", unit: "kg", decimals: 1 }],
  references: [{ id: "r", citation: "Fictícia.", url: "https://example.org/", consulted: "2026-12-24" }],
  compute: ({ peso }, { modo }) => ({ values: { dobro: peso * { um: 1, dois: 2 }[modo] }, steps: [] }),
});

// evaluate() takes only what defineCalculator returned.
const plain = {
  id: "cru",
  title: "Cru",
  status: "ativa",
  fields: [{ id: "peso", label: "Peso", unit: "kg", ...limits }],
  outputs: [{ id: "dobro", label: "Dobro", unit: "kg", decimals: 1 }],
  references: [],
  compute: ({ peso }: { peso: number }) => ({ values: { dobro: peso * 2 }, steps: [] }),
} as const;
// @ts-expect-error a plain object skipped defineCalculator's checks
evaluate(plain, { peso: 70 });
evaluate(typed, { peso: 70 });

// The rounding correction takes only the decimals its unit tests cover (PDL-213).
// @ts-expect-error neither 9 nor 11
exact(1, 10);

// The fixture's cases.json matches the cases contract.
const cases: CaseFile = demoCases;
const unit: Unit = demo.fields[0]?.unit ?? "cm";

export { cases, emptyUnit, noHardLimits, noPlausible, noUnit, outputNoUnit, doseUnit, stepNoUnit, stringUnit, typed, typoUnit, unit };
