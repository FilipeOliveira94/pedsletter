// Reference case runner (PDL-55, AGENTS.md §6). checkCaseFile proves that a
// cases.json fits its calculator: every case cites a source of the file and a
// place in it, and has exactly the definition's choices, inputs and outputs, and
// every option of a choice has a case (PDL-172). runCase
// sends one case through evaluate(), the path the page takes, and compares each
// output with the source's value. tests/calc-cases.test.mjs turns every case
// into a test. Only the tests import this file, so it never reaches a page.
import { activeFields, checkReferences, MAX_DECIMALS, type Calculator, type Case, type CaseFile } from "./contract.ts";
import { parseIsoDate } from "./dates.ts";
import { evaluate, formatNumber } from "./runtime.ts";

export interface OutputCheck {
  readonly output: string;
  readonly value: number | undefined;
  readonly expected: number;
  readonly difference: number;
  readonly tolerance: number;
  /** The value and the expected value as the page shows them, at the output's decimals. */
  readonly shown: string;
  readonly expectedShown: string;
  readonly ok: boolean;
}

export type CaseRun =
  | { readonly kind: "pass" | "mismatch" | "suspended"; readonly checks: readonly OutputCheck[] }
  | { readonly kind: "blocked"; readonly detail: string };

/**
 * The loosest tolerance a case may use: half a unit of the output's last shown
 * decimal (0.05 at 1 decimal). With the shown-text check in compare(), a
 * passing case proves that the number the page shows is the source's value
 * rounded to the shown decimals (Filipe, PDL-55 Q2).
 */
export function maxTolerance(decimals: number): number {
  if (!Number.isInteger(decimals) || decimals < 0 || decimals > MAX_DECIMALS) {
    throw new Error(`decimals must be an integer from 0 to ${MAX_DECIMALS}`);
  }
  // Division is correctly rounded, so 0.5 / 10 is the same double as 0.05.
  return 0.5 / 10 ** decimals;
}

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function nonEmpty(text: unknown): text is string {
  return typeof text === "string" && text.trim() !== "";
}

/** Exactly these own keys, each a finite number. */
function numbers(value: unknown, ids: readonly string[], what: string, fail: (msg: string) => never): Record<string, number> {
  if (!isObject(value)) fail(`${what} must be an object`);
  const obj = value as Record<string, unknown>;
  for (const key of Object.keys(obj)) if (!ids.includes(key)) fail(`${what} has the unknown key "${key}"`);
  for (const id of ids) {
    if (!Object.hasOwn(obj, id)) fail(`${what} lacks "${id}"`);
    if (typeof obj[id] !== "number" || !Number.isFinite(obj[id])) fail(`${what} "${id}" must be a finite number`);
  }
  return obj as Record<string, number>;
}

/** One valid option id for each of the definition's choices, and no other key. */
function checkChoices(def: Calculator, value: unknown, fail: (msg: string) => never): void {
  const choices = def.choices ?? [];
  if (value === undefined && choices.length === 0) return;
  if (!isObject(value)) fail("choices must be an object naming the option of each choice");
  const obj = value as Record<string, unknown>;
  for (const key of Object.keys(obj)) if (!choices.some((c) => c.id === key)) fail(`choices has the unknown key "${key}"`);
  for (const c of choices) {
    if (!Object.hasOwn(obj, c.id)) fail(`choices lacks "${c.id}"`);
    if (!c.options.some((o) => o.id === obj[c.id])) fail(`choices "${c.id}": "${String(obj[c.id])}" is not an option`);
  }
}

/** The inputs as evaluate() takes them: a date field's "YYYY-MM-DD" becomes a day number (PDL-67). */
export function caseValues(def: Calculator, c: { readonly inputs: Readonly<Partial<Record<string, unknown>>> }): Record<string, unknown> {
  const isDate = (id: string) => def.fields.some((f) => f.id === id && f.unit === "data");
  return Object.fromEntries(Object.entries(c.inputs).map(([id, v]) => [id, isDate(id) ? parseIsoDate(v) : v]));
}

/** Checks a parsed cases.json against its definition; throws naming the calculator and the item. */
export function checkCaseFile(def: Calculator, raw: unknown): CaseFile {
  const fail = (msg: string): never => {
    throw new Error(`cases.json of "${def.id}": ${msg}`);
  };
  if (!isObject(raw)) fail("must be a JSON object");
  const file = raw as Record<string, unknown>;
  if (file.calculator !== def.id) fail(`calculator is "${String(file.calculator)}", not "${def.id}"`);
  checkReferences(file.references, fail);
  const refIds = new Set((file.references as CaseFile["references"]).map((r) => r.id));
  if (!Array.isArray(file.cases) || file.cases.length === 0) fail("no cases (AGENTS.md §6: every calculator has them)");

  const outputIds = def.outputs.map((o) => o.id);
  const descriptions = new Set<string>();
  (file.cases as unknown[]).forEach((c, i) => {
    const where = (msg: string): never => fail(`case ${i + 1}: ${msg}`);
    if (!isObject(c)) where("must be an object");
    const item = c as Record<string, unknown>;
    if (!nonEmpty(item.description)) where("empty description");
    const name = item.description as string;
    const at = (msg: string): never => fail(`case ${i + 1} "${name}": ${msg}`);
    if (descriptions.has(name)) at("duplicate description");
    descriptions.add(name);
    if (typeof item.reference !== "string" || !refIds.has(item.reference)) {
      at(`reference "${String(item.reference)}" is not in the file's references`);
    }
    if (!nonEmpty(item.location)) at("empty location (table, page or worked example in the source)");
    checkChoices(def, item.choices, at);
    if (!isObject(item.inputs)) at("inputs must be an object");
    // A date that is not a real "YYYY-MM-DD" becomes null, which numbers() refuses.
    const inputs = caseValues(def, item as { inputs: Record<string, unknown> });
    const active = activeFields(def, (item.choices ?? {}) as Record<string, unknown>);
    numbers(inputs, active.map((f) => f.id), "inputs", at);
    numbers(item.expected, outputIds, "expected", at);
    const tolerance = numbers(item.tolerance, outputIds, "tolerance", at);
    for (const o of def.outputs) {
      const t = tolerance[o.id] as number;
      const cap = maxTolerance(o.decimals);
      if (t < 0 || t > cap) at(`tolerance "${o.id}" is ${t}; it must be from 0 to ${cap} (half a unit of its ${o.decimals} shown decimals)`);
    }
  });
  const checked = file as unknown as CaseFile;
  for (const c of def.choices ?? []) {
    for (const o of c.options) {
      if (!checked.cases.some((x) => x.choices?.[c.id] === o.id)) {
        fail(`no case covers the option "${o.id}" of the choice "${c.id}" (AGENTS.md §6)`);
      }
    }
  }
  return checked;
}

// Within the tolerance and shown the same: at the tolerance's edge a value can
// pass the difference and still round to another shown number (0.35 against
// 0.3 at 1 decimal shows "0,4"), so the shown text is compared too.
function compare(def: Calculator, c: Case, values: Readonly<Record<string, number | undefined>>): OutputCheck[] {
  return def.outputs.map((o) => {
    const value = values[o.id];
    const expected = c.expected[o.id] as number;
    const tolerance = c.tolerance[o.id] as number;
    const finite = typeof value === "number" && Number.isFinite(value);
    const difference = finite ? value - expected : Number.NaN;
    const shown = finite ? formatNumber(value, o.decimals) : "";
    const expectedShown = formatNumber(expected, o.decimals);
    const ok = Math.abs(difference) <= tolerance && shown === expectedShown;
    return { output: o.id, value, expected, difference, tolerance, shown, expectedShown, ok };
  });
}

/**
 * Runs one case of a file checkCaseFile accepted. Every field is confirmed, so
 * an implausible input inside the hard limits computes; an input outside them
 * blocks the case. A suspended calculator gives no values through evaluate(),
 * so its numbers are compared on compute alone and the run says "suspended".
 */
export function runCase(def: Calculator, c: Case): CaseRun {
  if (def.status !== "ativa") {
    try {
      return { kind: "suspended", checks: compare(def, c, def.compute(Object.freeze(caseValues(def, c) as Record<string, number>), Object.freeze({ ...c.choices })).values) };
    } catch (e) {
      return { kind: "blocked", detail: `suspended, and compute threw: ${(e as Error).message}` };
    }
  }
  const r = evaluate(def, caseValues(def, c), new Set(def.fields.map((f) => f.id)), c.choices);
  if (r.kind === "invalid") {
    return { kind: "blocked", detail: `invalid: ${r.errors.map((e) => `${e.field} ${e.reason}`).join(", ")}` };
  }
  if (r.kind !== "result") return { kind: "blocked", detail: r.kind };
  const checks = compare(def, c, Object.fromEntries(r.outputs.map((o) => [o.id, o.value])));
  return { kind: checks.every((k) => k.ok) ? "pass" : "mismatch", checks };
}
