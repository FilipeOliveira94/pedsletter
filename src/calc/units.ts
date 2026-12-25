// Unit catalog of the calculators (PDL-53). Closed on purpose: a field, output
// or step can only name a unit listed here, so a typo or an undeclared unit
// fails the type check (AGENTS.md §6). Each unit has its spoken pt-BR name for
// screen readers. A calculator that needs a new unit adds one line here, in its
// own PR. No drug-dose unit (mg/kg, mg/kg/dia and the like) belongs here before
// the drug-dosing epic and the clinical review (AGENTS.md §4, PDL-83). mL/dia
// and mL/h are water volumes (PDL-58), not drug doses. "%" and "dias" came with
// the newborn weight loss (PDL-68). mg/dL is a lab concentration (PDL-70).
export const UNITS = {
  kg: { spoken: "quilogramas" },
  cm: { spoken: "centímetros" },
  "m²": { spoken: "metros quadrados" },
  "kg/m²": { spoken: "quilogramas por metro quadrado" },
  "mL/dia": { spoken: "mililitros por dia" },
  "mL/h": { spoken: "mililitros por hora" },
  "mg/dL": { spoken: "miligramas por decilitro" },
  "mL/min/1,73 m²": { spoken: "mililitros por minuto por 1,73 metro quadrado" },
  "%": { spoken: "por cento" },
  /** `one` is the form after a shown 1: "1 dia". */
  dias: { spoken: "dias", one: "dia" },
  semanas: { spoken: "semanas", one: "semana" },
  meses: { spoken: "meses", one: "mês" },
  // A calendar date as a day number (dates.ts, PDL-67). The form asks for it
  // with a date field, and it is always shown as "01/08/2026", without a unit.
  data: { spoken: "data" },
} as const satisfies Record<string, { readonly spoken: string; readonly one?: string }>;

export type Unit = keyof typeof UNITS;

/** The unit after a number as shown: "1 mês", "2 meses", "1,0 dias". */
export function unitAfter(shown: string, unit: Unit): string {
  const names: { readonly spoken: string; readonly one?: string } = UNITS[unit];
  return shown === "1" ? (names.one ?? unit) : unit;
}

export function isUnit(value: unknown): value is Unit {
  return typeof value === "string" && Object.hasOwn(UNITS, value);
}
