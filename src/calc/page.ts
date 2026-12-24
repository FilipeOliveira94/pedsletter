// Build-time helpers of the calculator page template (PDL-56,
// src/layouts/CalculatorPage.astro). Nothing here ships to the browser: the
// island imports runtime.ts and mount.ts, not this module.
//   - pageExample: the page's worked example comes from one case of the
//     calculator's cases.json, so every number in it is a published value the
//     case runner (PDL-55) already checks. An unknown case or an invalid file
//     throws, which fails the build.
//   - pageReferences: the definition's references, then the cases' ones not
//     already listed; one id with two different contents throws.
//   - pageText: the pt-BR headings and the one notice of the page.
import avisos from "../config/avisos.json" with { type: "json" };
import { caseValues, checkCaseFile } from "./cases.ts";
import { activeFields, type Calculator, type Reference } from "./contract.ts";
import { formatEcho, formatValue } from "./runtime.ts";

export const pageText = {
  /**
   * Once on every calculator page, under the calculator, until the clinical
   * review (PDL-83); ends with the clinical-judgement line (AGENTS.md §4).
   */
  notice: `Não validada clinicamente. ${avisos.julgamentoClinico}`,
  sections: {
    uso: "Como usar",
    formula: "Fórmula",
    exemplo: "Exemplo",
    limitacoes: "Limitações",
    referencias: "Referências",
  },
  exampleInputs: "Valores",
  exampleOutputs: "Resultado",
  source: "Fonte",
  consulted: (date: string) => `consultado em ${date}`,
} as const;

export interface ExampleLine {
  readonly label: string;
  readonly text: string;
}

export interface Example {
  readonly description: string;
  readonly inputs: readonly ExampleLine[];
  readonly outputs: readonly ExampleLine[];
  readonly reference: Reference;
  readonly location: string;
}

/** The case named `description` in a cases.json, formatted as the page shows it. */
export function pageExample(def: Calculator, rawCases: unknown, description: string): Example {
  const file = checkCaseFile(def, rawCases);
  const c = file.cases.find((x) => x.description === description);
  if (!c) throw new Error(`page of "${def.id}": no case "${description}" in its cases.json`);
  // checkCaseFile proved the reference exists and every value is a finite number, and each choice an option.
  const values = caseValues(def, c);
  const reference = file.references.find((r) => r.id === c.reference) as Reference;
  return {
    description: c.description,
    inputs: [
      ...(def.choices ?? []).map((x) => ({ label: x.label, text: x.options.find((o) => o.id === c.choices?.[x.id])?.label as string })),
      ...activeFields(def, c.choices ?? {}).map((f) => ({ label: f.label, text: formatEcho(values[f.id] as number, f.unit) })),
    ],
    outputs: def.outputs.map((o) => ({ label: o.label, text: formatValue(c.expected[o.id] as number, o.decimals, o.unit) })),
    reference,
    location: c.location,
  };
}

/** The definition's references, then those of cases.json not already listed. */
export function pageReferences(def: Calculator, rawCases: unknown): Reference[] {
  const file = checkCaseFile(def, rawCases);
  const out: Reference[] = [];
  for (const r of [...def.references, ...file.references]) {
    const seen = out.find((x) => x.id === r.id);
    if (!seen) out.push(r);
    else if (seen.citation !== r.citation || seen.url !== r.url || seen.consulted !== r.consulted) {
      throw new Error(`page of "${def.id}": reference "${r.id}" differs between definition.ts and cases.json`);
    }
  }
  return out;
}

/** "2026-12-19" → "19/12/2026". */
export function formatConsulted(iso: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  if (!m) throw new Error(`date consulted must be YYYY-MM-DD, got "${iso}"`);
  return `${m[3]}/${m[2]}/${m[1]}`;
}
