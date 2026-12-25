// Calculator definition contract (PDL-53). A calculator is three files and no
// engine change: src/calc/<id>/definition.ts (a defineCalculator call),
// src/calc/<id>/cases.json (a CaseFile from a published source, AGENTS.md §6)
// and its page. The types refuse a numeric field, output or step without a
// unit from the closed catalog in units.ts; defineCalculator refuses, at
// import, what the types cannot express (ranges, ids, references), so a bad
// definition fails the build and the tests. runtime.ts evaluates a definition.
// A calculator may also offer choices, such as the formula (PDL-172). They are
// a list of their own, so `fields` stays numeric and always has a unit.
// A field may belong to one option of a choice (`when`), and a date is a number
// too: a day number whose unit is "data" (PDL-67).
import { isUnit, type Unit } from "./units.ts";

/** An inclusive range in the field's unit. */
export interface Range {
  readonly min: number;
  readonly max: number;
}

/** The limits of a field that may carry an alert of its own, by the reason runtime.ts gives. */
export const NOTE_REASONS = ["belowMin", "belowPlausible", "abovePlausible", "aboveMax"] as const;
export type NoteReason = (typeof NOTE_REASONS)[number];

export interface NumericField<F extends string = string> {
  readonly id: F;
  /** pt-BR label, shown next to the unit. */
  readonly label: string;
  readonly unit: Unit;
  /** Outside it: a field error and no result. */
  readonly hardLimits: Range;
  /** Outside it (and inside hardLimits): the result only after confirmation. Inside hardLimits. */
  readonly plausible: Range;
  /**
   * pt-BR text the form adds after its own message when a value crosses that
   * limit (PDL-58). A plausible limit's note also stays under the result.
   */
  readonly notes?: Readonly<Partial<Record<NoteReason, string>>>;
  /**
   * The field exists only while this choice has this option (PDL-67). The form
   * hides it otherwise, and the runtime neither checks nor echoes it: compute
   * and refuse get NaN for it, so using it by mistake gives no result.
   */
  readonly when?: { readonly choice: string; readonly option: string };
  /** A date field that the form starts on today's date (PDL-67). */
  readonly startsToday?: true;
}

export interface ChoiceOption<V extends string = string> {
  readonly id: V;
  /** pt-BR label, shown in the form and next to the result. */
  readonly label: string;
}

/** A choice among fixed options, shown above the numeric fields (PDL-172). */
export interface ChoiceField<C extends string = string, V extends string = string> {
  readonly id: C;
  readonly label: string;
  /** At least two. */
  readonly options: readonly ChoiceOption<V>[];
  /**
   * The option the form starts on. Without it the form starts unselected and
   * asks (PDL-69), for a choice whose wrong option gives a plausible number.
   * Only the form uses it: evaluate() refuses a missing choice.
   */
  readonly initial?: NoInfer<V>;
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
  /** pt-BR lines shown under the result, before the fields' own notes: a published threshold, for example (PDL-68). */
  readonly notes?: readonly string[];
}

/** Values that are fine one by one but not together (PDL-68). */
export interface Refusal<F extends string = string> {
  /** The field that carries the message. */
  readonly field: F;
  readonly message: string;
}

export interface CalculatorDefinition<
  F extends string = string,
  O extends string = string,
  C extends string = string,
  V extends string = string,
> {
  /** kebab-case; the folder under src/calc/ and the page slug. */
  readonly id: string;
  readonly title: string;
  readonly status: CalculatorStatus;
  readonly choices?: readonly ChoiceField<C, V>[];
  readonly fields: readonly NumericField<F>[];
  readonly outputs: readonly OutputSpec<O>[];
  readonly references: readonly Reference[];
  /**
   * Refuses values that do not fit together, such as a current weight above the
   * birth weight (PDL-68): a field error and no result, or one error per field
   * when it returns a list (PDL-67). Called with what compute would get, every
   * field inside its hard limits, before any confirmation; null accepts them.
   */
  refuse?(
    values: Readonly<Record<F, number>>,
    choices: Readonly<Record<C, V>>,
  ): Refusal<NoInfer<F>> | readonly Refusal<NoInfer<F>>[] | null;
  /**
   * Called only with every field present, finite, inside its hard limits and
   * confirmed when implausible, and with one valid option id per choice.
   */
  compute(values: Readonly<Record<F, number>>, choices: Readonly<Record<C, V>>): Computation<O>;
}

/** One reference case; inputs, expected and tolerance use the definition's units. */
export interface Case<F extends string = string, O extends string = string> {
  readonly description: string;
  /** Id of an entry in the file's references. */
  readonly reference: string;
  /** Where in the source: table, page or worked example. */
  readonly location: string;
  /** The option id of each of the definition's choices; absent when it has none. */
  readonly choices?: Readonly<Record<string, string>>;
  /** The fields the chosen options show. A date is "YYYY-MM-DD". */
  readonly inputs: Readonly<Partial<Record<F, number | string>>>;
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

/** The fields that exist under these options: those without `when`, and those whose option is chosen. */
export function activeFields<F extends string>(
  def: { readonly fields: readonly NumericField<F>[] },
  chosen: Readonly<Partial<Record<string, unknown>>>,
): readonly NumericField<F>[] {
  return def.fields.filter((f) => !f.when || chosen[f.when.choice] === f.when.option);
}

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
export type Calculator<
  F extends string = string,
  O extends string = string,
  C extends string = string,
  V extends string = string,
> = CalculatorDefinition<F, O, C, V> & {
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
 * parameters keep the field, output, choice and option ids literal, so
 * compute's arguments and return are typed.
 */
export function defineCalculator<
  const F extends string,
  const O extends string,
  const C extends string = string,
  const V extends string = string,
>(def: CalculatorDefinition<F, O, C, V>): Calculator<F, O, C, V> {
  const fail = (msg: string): never => {
    throw new Error(`calculator "${String(def.id)}": ${msg}`);
  };
  if (typeof def.id !== "string" || !KEBAB.test(def.id)) fail("id must be kebab-case");
  if (!nonEmpty(def.title)) fail("empty title");
  if (!STATUSES.includes(def.status)) fail(`unknown status "${String(def.status)}"`);
  if (typeof def.compute !== "function") fail("compute must be a function");
  if (def.refuse !== undefined && typeof def.refuse !== "function") fail("refuse must be a function");

  if (!Array.isArray(def.fields) || def.fields.length === 0) fail("needs at least one field");
  if (def.choices !== undefined && !Array.isArray(def.choices)) fail("choices must be a list");
  const choices = def.choices ?? [];
  // One namespace: an error or a case names a field or a choice by its id alone.
  unique([...choices.map((c) => c.id), ...def.fields.map((f) => f.id)], "field", fail, VALUE_ID);
  for (const c of choices) {
    if (!nonEmpty(c.label)) fail(`choice "${c.id}": empty label`);
    if (!Array.isArray(c.options) || c.options.length < 2) fail(`choice "${c.id}": needs at least two options`);
    const options: readonly ChoiceOption[] = c.options;
    unique(options.map((o) => o.id), `choice "${c.id}" option`, fail, VALUE_ID);
    unique(options.map((o) => o.label), `choice "${c.id}" option label`, fail);
    if (c.initial !== undefined && !options.some((o) => o.id === c.initial)) fail(`choice "${c.id}": initial "${String(c.initial)}" is not one of its options`);
  }
  for (const f of def.fields) {
    if (!nonEmpty(f.label)) fail(`field "${f.id}": empty label`);
    if (!isUnit(f.unit)) fail(`field "${f.id}": unit "${String(f.unit)}" is not in the catalog`);
    if (!range(f.hardLimits)) fail(`field "${f.id}": hardLimits need finite min < max`);
    if (!range(f.plausible)) fail(`field "${f.id}": plausible needs finite min < max`);
    if (f.plausible.min < f.hardLimits.min || f.plausible.max > f.hardLimits.max) {
      fail(`field "${f.id}": plausible must lie inside hardLimits`);
    }
    const when = f.when;
    if (when && !choices.some((c) => c.id === when.choice && (c.options as readonly ChoiceOption[]).some((o) => o.id === when.option))) {
      fail(`field "${f.id}": when names no option of a choice`);
    }
    if (f.startsToday && f.unit !== "data") fail(`field "${f.id}": only a date starts today`);
    for (const [reason, text] of Object.entries(f.notes ?? {})) {
      if (!(NOTE_REASONS as readonly string[]).includes(reason)) fail(`field "${f.id}": unknown note "${reason}"`);
      if (!nonEmpty(text)) fail(`field "${f.id}": empty note "${reason}"`);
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
  return def as Calculator<F, O, C, V>;
}
