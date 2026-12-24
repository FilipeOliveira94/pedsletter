// Calculator runtime (PDL-53): the DOM-free half of every calculator island.
// It takes numbers (text parsing is the <Calculator> component's, PDL-54),
// applies the gates in a fixed order and returns either a full result or no
// values at all. No I/O: nothing here reads or sends anything (AGENTS.md §5).
//   0. not made by defineCalculator           → failed (compute never runs)
//   1. status "suspensa"                     → suspended (compute never runs)
//   2. a missing, non-finite or out-of-hard-limit value, or a missing or
//      unknown option of a choice (PDL-172)  → invalid, per field
//   3. the definition's refuse() finds that the values do not fit together
//      (PDL-68)                              → invalid, on each field it names
//   4. a value outside plausible, not confirmed → confirm, per field
//   5. compute or refuse throws, or compute returns a non-finite value → failed
//   6. otherwise                              → result, each value with its unit
// A field of an option not chosen is left out of every step (PDL-67).
import { activeFields, isDefined, validDecimals, type Calculator } from "./contract.ts";
import { formatDate } from "./dates.ts";
import { isUnit, unitAfter, type Unit } from "./units.ts";

export interface FieldError<F extends string> {
  /** A field's id, or a choice's. */
  readonly field: F;
  readonly reason: "missing" | "notFinite" | "belowMin" | "aboveMax" | "notAnOption" | "refused";
  /** The hard limit crossed, for belowMin and aboveMax. */
  readonly limit?: number;
  /** The definition's own pt-BR text, for refused. */
  readonly message?: string;
}

export interface FieldWarning<F extends string> {
  readonly field: F;
  readonly reason: "belowPlausible" | "abovePlausible";
  readonly limit: number;
}

export interface Shown {
  readonly label: string;
  readonly value: number;
  readonly unit: Unit;
  /** pt-BR text with the unit, e.g. "1,81 m²". */
  readonly text: string;
}

/** The option a result was computed with, e.g. "Fórmula": "Haycock". */
export interface ShownChoice<C extends string = string> {
  readonly choice: C;
  readonly label: string;
  readonly option: string;
  readonly text: string;
}

export type Evaluation<F extends string, O extends string, C extends string = string> =
  | { readonly kind: "suspended" }
  | { readonly kind: "invalid"; readonly errors: readonly FieldError<F | C>[] }
  | { readonly kind: "confirm"; readonly warnings: readonly FieldWarning<F>[] }
  | { readonly kind: "failed" }
  | {
      readonly kind: "result";
      readonly choices: readonly ShownChoice<C>[];
      readonly inputs: readonly (Shown & { readonly field: F })[];
      readonly outputs: readonly (Shown & { readonly id: O })[];
      readonly steps: readonly (Omit<Shown, "label"> & { readonly description: string })[];
      /** compute's own lines (PDL-68), then the field's alert for each confirmed value outside its plausible range (PDL-58). */
      readonly notes: readonly string[];
    };

/** Most decimals an echoed input keeps; inputs are echoed as typed, not padded. */
const ECHO_DECIMALS = 6;

function format(value: number, min: number, max: number): string {
  if (!Number.isFinite(value)) throw new Error("cannot format a value that is not finite");
  // No grouping: "1.500" would read as 1,5 to a pt-BR eye (PDL-54 treats it as
  // ambiguous). Intl rounds the shortest decimal form half away from zero, and
  // signDisplay "negative" never shows "-0".
  return new Intl.NumberFormat("pt-BR", {
    minimumFractionDigits: min,
    maximumFractionDigits: max,
    useGrouping: false,
    signDisplay: "negative",
  }).format(value);
}

/** A number with exactly `decimals` decimals (0 to 4) and the decimal comma. */
export function formatNumber(value: number, decimals: number): string {
  if (!validDecimals(decimals)) throw new Error("decimals must be an integer from 0 to 4");
  return format(value, decimals, decimals);
}

/** formatNumber plus the unit: "1,81 m²"; a date as "01/08/2026". Throws on a unit outside the catalog. */
export function formatValue(value: number, decimals: number, unit: Unit): string {
  if (!isUnit(unit)) throw new Error("unit outside the catalog");
  if (unit === "data") return formatDate(value);
  const shown = formatNumber(value, decimals);
  return `${shown} ${unitAfter(shown, unit)}`;
}

/** An input or a limit as typed, up to 6 decimals, with its unit: "12,5 cm"; a date as "01/08/2026". */
export function formatEcho(value: number, unit: Unit): string {
  if (!isUnit(unit)) throw new Error("unit outside the catalog");
  if (unit === "data") return formatDate(value);
  const shown = format(value, 0, ECHO_DECIMALS);
  return `${shown} ${unitAfter(shown, unit)}`;
}

export function evaluate<F extends string, O extends string, C extends string = string, V extends string = string>(
  def: Calculator<F, O, C, V>,
  values: Readonly<Partial<Record<F, unknown>>>,
  confirmed: ReadonlySet<F> = new Set(),
  choices: Readonly<Partial<Record<C, unknown>>> = {} as Partial<Record<C, unknown>>,
): Evaluation<F, O, C> {
  // Only a definition defineCalculator checked: its ranges are proven finite.
  if (!isDefined(def)) return { kind: "failed" };
  if (def.status !== "ativa") return { kind: "suspended" };

  const errors: FieldError<F | C>[] = [];
  const warnings: FieldWarning<F>[] = [];
  const notes: string[] = [];
  const checked = {} as Record<F, number>;
  const chosen = {} as Record<C, V>;
  const shownChoices: ShownChoice<C>[] = [];
  for (const c of def.choices ?? []) {
    const v = choices[c.id];
    const option = c.options.find((o) => o.id === v);
    if (option) {
      chosen[c.id] = option.id;
      shownChoices.push({ choice: c.id, label: c.label, option: option.id, text: option.label });
    } else {
      // Never the initial option: a result must name a formula someone chose.
      errors.push({ field: c.id, reason: v === undefined || v === null ? "missing" : "notAnOption" });
    }
  }
  for (const f of def.fields) checked[f.id] = Number.NaN;
  // While a choice has no valid option its fields are unknown; the choice's error is enough.
  const active = activeFields(def, chosen);
  for (const f of active) {
    const v = values[f.id];
    if (v === undefined || v === null) errors.push({ field: f.id, reason: "missing" });
    else if (typeof v !== "number" || !Number.isFinite(v)) errors.push({ field: f.id, reason: "notFinite" });
    else if (v < f.hardLimits.min) errors.push({ field: f.id, reason: "belowMin", limit: f.hardLimits.min });
    else if (v > f.hardLimits.max) errors.push({ field: f.id, reason: "aboveMax", limit: f.hardLimits.max });
    else {
      checked[f.id] = v;
      const reason = v < f.plausible.min ? "belowPlausible" : v > f.plausible.max ? "abovePlausible" : null;
      if (!reason) continue;
      const note = f.notes?.[reason];
      if (!confirmed.has(f.id)) {
        warnings.push({ field: f.id, reason, limit: reason === "belowPlausible" ? f.plausible.min : f.plausible.max });
      } else if (note) notes.push(note);
    }
  }
  if (errors.length > 0) return { kind: "invalid", errors };
  // Frozen copies: neither refuse nor compute can change the values echoed back below.
  const [given, options] = [Object.freeze({ ...checked }), Object.freeze({ ...chosen })];
  try {
    const refusals = [def.refuse?.(given, options) ?? []].flat();
    // A refusal on a field the form does not show, or without a text, could not be read.
    if (refusals.some((r) => !active.some((f) => f.id === r.field) || !r.message.trim())) return { kind: "failed" };
    if (refusals.length > 0) {
      return { kind: "invalid", errors: refusals.map(({ field, message }) => ({ field, reason: "refused", message })) };
    }
  } catch {
    return { kind: "failed" };
  }
  if (warnings.length > 0) return { kind: "confirm", warnings };

  try {
    const { values: out, steps, notes: own = [] } = def.compute(given, options);
    const outputs = def.outputs.map((o) => {
      const value = out[o.id];
      return { id: o.id, label: o.label, value, unit: o.unit, text: formatValue(value, o.decimals, o.unit) };
    });
    const shownSteps = steps.map((s) => ({
      description: s.description,
      value: s.value,
      unit: s.unit,
      text: formatValue(s.value, s.decimals, s.unit),
    }));
    const inputs = active.map((f) => {
      const value = checked[f.id];
      return { field: f.id, label: f.label, value, unit: f.unit, text: formatEcho(value, f.unit) };
    });
    return { kind: "result", choices: shownChoices, inputs, outputs, steps: shownSteps, notes: [...own, ...notes] };
  } catch {
    // A throwing compute, or a missing or non-finite value, bad decimals or an
    // unknown unit in its return: formatValue throws on each, and nothing
    // partial is returned.
    return { kind: "failed" };
  }
}
