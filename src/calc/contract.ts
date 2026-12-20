// Calculator definition contract (PDL-53). A calculator is three files and no
// engine change: src/calc/<id>/definition.ts (a defineCalculator call),
// src/calc/<id>/cases.json (a CaseFile from a published source, AGENTS.md §6)
// and its page. The types refuse a numeric field, output or step without a
// unit from the closed catalog in units.ts; defineCalculator refuses, at
// import, what the types cannot express (ranges, ids, references), so a bad
// definition fails the build and the tests. runtime.ts evaluates a definition.
import { isUnit, type Unit } from "./units.ts";

/** An inclusive range in the field's unit. */
export interface Range {
  readonly min: number;
  readonly max: number;
}

export interface NumericField<F extends string = string> {
  readonly id: F;
  /** pt-BR label, shown next to the unit. */
  readonly label: string;
  readonly unit: Unit;
  /** Outside it: a field error and no result. */
  readonly hardLimits: Range;
  /** Outside it (and inside hardLimits): the result only after confirmation. Inside hardLimits. */
  readonly plausible: Range;
}

export interface OutputSpec<O extends string = string> {
  readonly id: O;
  readonly label: string;
  readonly unit: Unit;
  /** Decimals shown, 0 to 4. Rounding is for display only; compute keeps full precision. */
  readonly decimals: number;
}

/** One line of the visible math. */
export interface Step {
  readonly description: string;
  readonly value: number;
  readonly unit: Unit;
  readonly decimals: number;
}

/** A published source: the formula's in a definition, the cases' in cases.json. */
export interface Reference {
  readonly id: string;
  readonly citation: string;
  /** https only; a DOI goes as https://doi.org/<doi>. */
  readonly url: string;
  /** Date consulted, YYYY-MM-DD. */
  readonly consulted: string;
}

/** "suspensa" disables the calculator: the runtime never computes. */
export type CalculatorStatus = "ativa" | "suspensa";

export interface Computation<O extends string> {
  readonly values: Readonly<Record<O, number>>;
  readonly steps: readonly Step[];
}

export interface CalculatorDefinition<F extends string = string, O extends string = string> {
  /** kebab-case; the folder under src/calc/ and the page slug. */
  readonly id: string;
  readonly title: string;
  readonly status: CalculatorStatus;
  readonly fields: readonly NumericField<F>[];
  readonly outputs: readonly OutputSpec<O>[];
  readonly references: readonly Reference[];
  /** Called only with every field present, finite, inside its hard limits and confirmed when implausible. */
  compute(values: Readonly<Record<F, number>>): Computation<O>;
}

/** One reference case; inputs, expected and tolerance use the definition's units. */
export interface Case<F extends string = string, O extends string = string> {
  readonly description: string;
  /** Id of an entry in the file's references. */
  readonly reference: string;
  /** Where in the source: table, page or worked example. */
  readonly location: string;
  readonly inputs: Readonly<Record<F, number>>;
  readonly expected: Readonly<Record<O, number>>;
  readonly tolerance: Readonly<Record<O, number>>;
}

/** The shape of src/calc/<id>/cases.json. */
export interface CaseFile<F extends string = string, O extends string = string> {
  readonly calculator: string;
  readonly references: readonly Reference[];
  readonly cases: readonly Case<F, O>[];
}

export const MAX_DECIMALS = 4;
const STATUSES: readonly string[] = ["ativa", "suspensa"] satisfies CalculatorStatus[];
const KEBAB = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
const ISO_DATE = /^(\d{4})-(\d{2})-(\d{2})$/;

export function validDecimals(decimals: unknown): decimals is number {
  return Number.isInteger(decimals) && (decimals as number) >= 0 && (decimals as number) <= MAX_DECIMALS;
}

function realDate(text: string): boolean {
  const m = ISO_DATE.exec(text);
  if (!m) return false;
  const d = new Date(Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3])));
  return d.toISOString().slice(0, 10) === text;
}

function nonEmpty(text: unknown): boolean {
  return typeof text === "string" && text.trim() !== "";
}

function range(value: unknown): value is Range {
  const r = value as Range | undefined;
  return !!r && Number.isFinite(r.min) && Number.isFinite(r.max) && r.min < r.max;
}

// Field and output ids key plain objects (the values passed to compute and the
// ones it returns), so an Object.prototype name such as "__proto__" is refused.
const VALUE_ID = /^[a-z][a-zA-Z0-9]*$/;

function unique(ids: readonly string[], what: string, fail: (msg: string) => never, pattern?: RegExp): void {
  const seen = new Set<string>();
  for (const id of ids) {
    if (!nonEmpty(id)) fail(`${what} with an empty id`);
    if (pattern && (!pattern.test(id) || id in Object.prototype)) fail(`${what} id "${id}" must be camelCase and not an Object.prototype name`);
    if (seen.has(id)) fail(`duplicate ${what} id "${id}"`);
    seen.add(id);
  }
}

/**
 * The rules for a list of published sources, shared by a definition and its
 * cases.json (cases.ts): at least one, unique ids, a citation, an https url and
 * a real date consulted. `fail` throws with the caller's context.
 */
export function checkReferences(refs: unknown, fail: (msg: string) => never): asserts refs is readonly Reference[] {
  if (!Array.isArray(refs) || refs.length === 0) fail("needs at least one reference");
  const list = refs as readonly Reference[];
  // A null entry has no id, so unique() fails on it before the loop reads it.
  unique(list.map((r) => r?.id as string), "reference", fail);
  for (const r of list) {
    if (!nonEmpty(r.citation)) fail(`reference "${r.id}": empty citation`);
    if (typeof r.url !== "string" || !r.url.startsWith("https://")) fail(`reference "${r.id}": url must be https`);
    if (typeof r.consulted !== "string" || !realDate(r.consulted)) {
      fail(`reference "${r.id}": consulted must be a real YYYY-MM-DD date`);
    }
  }
}

declare const checkedBrand: unique symbol;

/** A definition that passed defineCalculator: the only kind evaluate() takes. */
export type Calculator<F extends string = string, O extends string = string> = CalculatorDefinition<F, O> & {
  readonly [checkedBrand]: true;
};

// The brand is type-only; this set is its run-time twin, so a plain object that
// skipped defineCalculator never reaches compute.
const DEFINED = new WeakSet<object>();

export function isDefined(def: unknown): boolean {
  return typeof def === "object" && def !== null && DEFINED.has(def);
}

// Frozen after the checks, so no later edit can break an invariant they proved.
// It walks into objects that were already frozen, whose children may not be.
function deepFreeze(value: unknown, seen = new Set<object>()): void {
  if (typeof value !== "object" || value === null || seen.has(value)) return;
  seen.add(value);
  Object.freeze(value);
  for (const v of Object.values(value)) deepFreeze(v, seen);
}

/**
 * Checks a definition, freezes it and returns it as a Calculator. `const` type
 * parameters keep the field and output ids literal, so compute's argument and
 * return are typed.
 */
export function defineCalculator<const F extends string, const O extends string>(
  def: CalculatorDefinition<F, O>,
): Calculator<F, O> {
  const fail = (msg: string): never => {
    throw new Error(`calculator "${String(def.id)}": ${msg}`);
  };
  if (typeof def.id !== "string" || !KEBAB.test(def.id)) fail("id must be kebab-case");
  if (!nonEmpty(def.title)) fail("empty title");
  if (!STATUSES.includes(def.status)) fail(`unknown status "${String(def.status)}"`);
  if (typeof def.compute !== "function") fail("compute must be a function");

  if (!Array.isArray(def.fields) || def.fields.length === 0) fail("needs at least one field");
  unique(def.fields.map((f) => f.id), "field", fail, VALUE_ID);
  for (const f of def.fields) {
    if (!nonEmpty(f.label)) fail(`field "${f.id}": empty label`);
    if (!isUnit(f.unit)) fail(`field "${f.id}": unit "${String(f.unit)}" is not in the catalog`);
    if (!range(f.hardLimits)) fail(`field "${f.id}": hardLimits need finite min < max`);
    if (!range(f.plausible)) fail(`field "${f.id}": plausible needs finite min < max`);
    if (f.plausible.min < f.hardLimits.min || f.plausible.max > f.hardLimits.max) {
      fail(`field "${f.id}": plausible must lie inside hardLimits`);
    }
  }

  if (!Array.isArray(def.outputs) || def.outputs.length === 0) fail("needs at least one output");
  unique(def.outputs.map((o) => o.id), "output", fail, VALUE_ID);
  for (const o of def.outputs) {
    if (!nonEmpty(o.label)) fail(`output "${o.id}": empty label`);
    if (!isUnit(o.unit)) fail(`output "${o.id}": unit "${String(o.unit)}" is not in the catalog`);
    if (!validDecimals(o.decimals)) fail(`output "${o.id}": decimals must be an integer from 0 to ${MAX_DECIMALS}`);
  }

  checkReferences(def.references, fail);
  deepFreeze(def);
  DEFINED.add(def);
  return def as Calculator<F, O>;
}
