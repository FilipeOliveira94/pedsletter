// DOM layer of the <Calculator> component (PDL-54). It reads the text of each
// field (parse.ts), hands the numbers to evaluate() (runtime.ts, PDL-53, which
// owns every gate) and shows its outcome. It never computes, rounds or checks a
// limit by itself.
//   - Nothing leaves the browser: no request, no storage, no URL change; the
//     inputs have no name and every submit is cancelled (AGENTS.md §5).
//   - Every string goes in with textContent; typed text is never written back.
//   - A confirmation belongs to the value it confirmed: editing the field asks
//     again. Editing any field clears the result, so a result never sits next
//     to values it was not computed from.
//   - A choice (PDL-172) is a <select>. Changing it clears the result and any
//     open confirmation. A value already confirmed stays confirmed: the warning
//     was about the value, not the option. The result names the option.
//     One without an initial option starts unselected and asks for it (PDL-69).
//   - A field of another option (PDL-67) is hidden and never read. Its text stays
//     for when the reader goes back to that option.
//   - A date uses the browser's date field, which always gives ISO text.
import { activeFields, type Calculator, type ChoiceField, type NoteReason, type NumericField } from "./contract.ts";
import { isoDate } from "./dates.ts";
import { messages } from "./messages.ts";
import { parseDate, parseDecimal, type ParseResult } from "./parse.ts";
import { evaluate, formatEcho, type FieldError, type FieldWarning } from "./runtime.ts";

/** Today on this device's calendar, as a day number. */
function today(): number {
  const now = new Date();
  return Date.UTC(now.getFullYear(), now.getMonth(), now.getDate()) / 86_400_000;
}

/** The form's message, then the definition's own alert for that limit, if any (PDL-58). */
function withNote(text: string, note: string | undefined): string {
  return note ? `${text} ${note}` : text;
}

function el<K extends keyof HTMLElementTagNameMap>(tag: K, text?: string): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  return node;
}

interface Parts {
  readonly notice: HTMLElement;
  readonly form: HTMLFormElement;
  readonly fieldset: HTMLFieldSetElement;
  readonly inputs: ReadonlyMap<string, HTMLInputElement>;
  /** The label, input and message of each field, hidden together. */
  readonly boxes: ReadonlyMap<string, HTMLElement>;
  readonly selects: ReadonlyMap<string, HTMLSelectElement>;
  /** The error line of each field and each choice, by its id. */
  readonly errorLines: ReadonlyMap<string, HTMLElement>;
  /** Where the result names the chosen options; only a calculator with choices has it. */
  readonly chosen: HTMLElement | null;
  /** Under the result: the calculator's own lines and each confirmed alert. */
  readonly notes: HTMLElement;
  readonly confirm: HTMLElement;
  readonly warnings: HTMLElement;
  readonly confirmButton: HTMLButtonElement;
  readonly status: HTMLElement;
  readonly result: HTMLElement;
  readonly outputs: HTMLElement;
  readonly echo: HTMLElement;
  readonly steps: HTMLElement;
  readonly resultHeading: HTMLElement;
}

function find(root: HTMLElement, fields: readonly NumericField[], choices: readonly ChoiceField[]): Parts | null {
  const role = (name: string) => root.querySelector<HTMLElement>(`[data-role="${name}"]`);
  const inputs = new Map<string, HTMLInputElement>();
  const boxes = new Map<string, HTMLElement>();
  const errorLines = new Map<string, HTMLElement>();
  for (const { id } of [...choices, ...fields]) {
    const message = root.querySelector<HTMLElement>(`[data-role="message"][data-for="${id}"]`);
    if (!message) return null;
    errorLines.set(id, message);
  }
  for (const f of fields) {
    const input = root.querySelector<HTMLInputElement>(`input[data-field="${f.id}"]`);
    const box = root.querySelector<HTMLElement>(`[data-field-box="${f.id}"]`);
    if (!input || !box) return null;
    inputs.set(f.id, input);
    boxes.set(f.id, box);
  }
  // Every input must belong to a field of this definition.
  if (root.querySelectorAll("input").length !== fields.length) return null;
  // The same for the choices, with the definition's options in its order, after
  // the empty prompt of one that starts unselected.
  const selects = new Map<string, HTMLSelectElement>();
  for (const c of choices) {
    const select = root.querySelector<HTMLSelectElement>(`select[data-choice="${c.id}"]`);
    const expected = [...(c.initial === undefined ? [""] : []), ...c.options.map((o) => o.id)];
    if (!select || [...select.options].map((o) => o.value).join() !== expected.join()) return null;
    selects.set(c.id, select);
  }
  if (root.querySelectorAll("select").length !== choices.length) return null;
  const chosen = role("chosen");
  if (choices.length > 0 && !chosen) return null;
  const notes = role("notes");
  const form = role("form");
  const fieldset = role("fields");
  const confirmButton = role("confirm-button");
  if (!(form instanceof HTMLFormElement) || !(fieldset instanceof HTMLFieldSetElement)) return null;
  if (!(confirmButton instanceof HTMLButtonElement)) return null;
  const notice = role("notice");
  const confirm = role("confirm");
  const warnings = role("warnings");
  const status = role("status");
  const result = role("result");
  const outputs = role("outputs");
  const echo = role("inputs");
  const steps = role("steps");
  const resultHeading = role("result-heading");
  if (!notes || !notice || !confirm || !warnings || !status || !result || !outputs || !echo || !steps || !resultHeading) return null;
  return { notice, form, fieldset, inputs, boxes, selects, errorLines, chosen, notes, confirm, warnings, confirmButton, status, result, outputs, echo, steps, resultHeading };
}

/**
 * Mounts every <Calculator> of `def` on the page (those whose data-calculator is
 * def.id). Returns how many it mounted. A suspended calculator, or one that
 * evaluate() would refuse, stays disabled with its notice.
 */
export function mountCalculator<F extends string, O extends string, C extends string, V extends string>(
  def: Calculator<F, O, C, V>,
): number {
  let mounted = 0;
  for (const root of document.querySelectorAll<HTMLElement>("[data-calculator]")) {
    if (root.dataset.calculator !== def.id) continue;
    mount(root, def);
    mounted += 1;
  }
  return mounted;
}

function mount<F extends string, O extends string, C extends string, V extends string>(
  root: HTMLElement,
  def: Calculator<F, O, C, V>,
): void {
  const fields = def.fields as readonly NumericField<F>[];
  const choices = (def.choices ?? []) as readonly ChoiceField<C, V>[];
  const parts = find(root, fields, choices);
  const notice = root.querySelector<HTMLElement>('[data-role="notice"]');
  if (!parts) {
    if (notice) notice.textContent = messages.failed;
    return;
  }
  // Empty values: an active, checked definition answers "invalid"; a suspended
  // one "suspended"; one that skipped defineCalculator "failed".
  const probe = evaluate(def, {} as Partial<Record<F, number>>);
  if (probe.kind === "suspended") {
    parts.notice.textContent = messages.suspended;
    return;
  }
  if (probe.kind === "failed") {
    parts.notice.textContent = messages.failed;
    return;
  }

  const confirmed = new Map<F, number>();
  /** The fields that carry a refusal (PDL-68). It is about several values, so a change in any of them clears it. */
  const refused = new Set<F>();
  let pending: readonly FieldWarning<F>[] = [];
  let lastStatus = "";

  // A live region may stay silent when it gets the same text again (a second
  // submit with the same error), so a repeat gets a trailing no-break space.
  const announce = (text: string) => {
    parts.status.textContent = text === lastStatus ? `${text} ` : text;
    lastStatus = parts.status.textContent;
  };

  const control = (id: F | C) => parts.inputs.get(id) ?? parts.selects.get(id)!;

  const setMessage = (id: F | C, text: string | null) => {
    const input = control(id);
    const message = parts.errorLines.get(id)!;
    if (text === null) {
      message.textContent = "";
      message.hidden = true;
      input.removeAttribute("aria-invalid");
      input.removeAttribute("aria-describedby");
    } else {
      message.textContent = text;
      message.hidden = false;
      input.setAttribute("aria-invalid", "true");
      input.setAttribute("aria-describedby", message.id);
    }
  };

  const clearOutcome = () => {
    parts.result.hidden = true;
    parts.outputs.replaceChildren();
    parts.chosen?.replaceChildren();
    parts.notes.replaceChildren();
    parts.echo.replaceChildren();
    parts.steps.replaceChildren();
    parts.confirm.hidden = true;
    parts.warnings.replaceChildren();
    parts.status.textContent = "";
    pending = [];
    for (const id of refused) setMessage(id, null);
    refused.clear();
  };

  const chosenOptions = () => {
    const options: Partial<Record<C, string>> = {};
    // The prompt's empty value is no option: evaluate() then says "missing".
    for (const c of choices) options[c.id] = parts.selects.get(c.id)!.value || undefined;
    return options;
  };
  const active = () => activeFields({ fields }, chosenOptions());
  const showActive = () => {
    const shown = active();
    for (const f of fields) parts.boxes.get(f.id)!.hidden = !shown.includes(f);
  };

  const read = (f: NumericField<F>): ParseResult => {
    const text = parts.inputs.get(f.id)!.value;
    return f.unit === "data" ? parseDate(text) : parseDecimal(text);
  };
  const parseErrorText = (f: NumericField<F>, reason: "missing" | "ambiguous" | "invalid"): string => {
    if (f.unit !== "data") return messages.field[reason];
    return reason === "missing" ? messages.field.missingDate : messages.field.invalidDate;
  };

  const fieldOf = (id: F) => fields.find((f) => f.id === id)!;

  const errorText = (e: FieldError<F>): string => {
    const f = fieldOf(e.field);
    if (e.reason === "belowMin") return withNote(messages.field.belowMin(formatEcho(e.limit!, f.unit)), f.notes?.belowMin);
    if (e.reason === "aboveMax") return withNote(messages.field.aboveMax(formatEcho(e.limit!, f.unit)), f.notes?.aboveMax);
    if (e.reason === "refused") return e.message!;
    return e.reason === "missing" ? messages.field.missing : messages.field.invalid;
  };

  // fromConfirm: the confirmation box hides below, so focus must not fall to
  // the page. A flag, not activeElement: some browsers do not focus a clicked button.
  const run = (fromConfirm = false) => {
    clearOutcome();
    const values: Partial<Record<F, number>> = {};
    const parseErrors: [F, string][] = [];
    const shown = active();
    for (const f of shown) {
      const parsed = read(f);
      if (parsed.ok) {
        values[f.id] = parsed.value;
        setMessage(f.id, null);
      } else {
        parseErrors.push([f.id, parseErrorText(f, parsed.reason)]);
      }
    }
    // Text that is not a number never reaches evaluate(): its message wins.
    const errors = new Map<F | C, string>(parseErrors);
    const confirmedNow = new Set<F>();
    for (const [id, value] of confirmed) if (values[id] === value) confirmedNow.add(id);
    const outcome = evaluate(def, values, confirmedNow, chosenOptions());

    let choiceRefused = false;
    const notes: string[] = [];
    if (outcome.kind === "invalid") {
      for (const e of outcome.errors) {
        if (choices.some((c) => c.id === e.field)) {
          if (e.reason === "missing") errors.set(e.field, messages.field.notChosen);
          else choiceRefused = true;
        } else if (!errors.has(e.field as F)) {
          errors.set(e.field as F, errorText(e as FieldError<F>));
          if (e.reason === "refused") refused.add(e.field as F);
          const note = fieldOf(e.field as F).notes?.[e.reason as NoteReason] ?? e.message;
          if (note) notes.push(note);
        }
      }
    }
    if (errors.size > 0) {
      // In the page's order: the choices sit above the fields.
      const controls = [...choices, ...shown].map((x) => x.id);
      for (const id of controls) setMessage(id, errors.get(id) ?? null);
      // Focus may already be in the field, which then reads nothing: announce the note.
      announce([messages.status.errors(errors.size), ...notes].join(" "));
      control(controls.find((id) => errors.has(id))!).focus();
      return;
    }
    // find() matched the options, so only an edited page gets here.
    if (choiceRefused) {
      announce(messages.failed);
      parts.notice.textContent = messages.failed;
      return;
    }
    if (outcome.kind === "confirm") {
      pending = outcome.warnings;
      for (const w of outcome.warnings) {
        const f = fieldOf(w.field);
        const text = messages.warning(f.label, formatEcho(values[w.field]!, f.unit), formatEcho(f.plausible.min, f.unit), formatEcho(f.plausible.max, f.unit));
        const note = f.notes?.[w.reason];
        if (note) notes.push(note);
        parts.warnings.append(el("li", withNote(text, note)));
      }
      parts.confirm.hidden = false;
      // Focus moves past the list to the button, so a note is announced too.
      announce([messages.status.confirm, ...notes].join(" "));
      parts.confirmButton.focus();
      return;
    }
    if (outcome.kind === "result") {
      for (const o of outcome.outputs) parts.outputs.append(el("dt", o.label), el("dd", o.text));
      const chosen = outcome.choices.map((c) => `${c.label}: ${c.text}`);
      for (const text of chosen) {
        parts.chosen?.append(el("li", text));
        parts.echo.append(el("li", text));
      }
      for (const i of outcome.inputs) parts.echo.append(el("li", `${i.label}: ${i.text}`));
      for (const s of outcome.steps) parts.steps.append(el("li", `${s.description}: ${s.text}`));
      parts.result.hidden = false;
      for (const note of outcome.notes) parts.notes.append(el("li", note));
      announce([messages.status.result([...outcome.outputs.map((o) => `${o.label} ${o.text}`), ...chosen]), ...outcome.notes].join(" "));
      if (fromConfirm) parts.resultHeading.focus();
      return;
    }
    // "suspended" cannot happen after the probe; "failed" shows no value.
    announce(messages.failed);
    parts.notice.textContent = messages.failed;
    if (fromConfirm) parts.form.querySelector<HTMLButtonElement>('button[type="submit"]')?.focus();
  };

  parts.form.addEventListener("submit", (event) => {
    event.preventDefault();
    run();
  });
  parts.confirmButton.addEventListener("click", () => {
    // Confirm only what was warned about, at the value still in the field.
    for (const w of pending) {
      const parsed = read(fieldOf(w.field));
      if (parsed.ok) confirmed.set(w.field, parsed.value);
    }
    run(true);
  });
  for (const f of fields) {
    // Also replaces what a browser restores on a reload.
    if (f.startsToday) parts.inputs.get(f.id)!.value = isoDate(today());
    parts.inputs.get(f.id)!.addEventListener("input", () => {
      clearOutcome();
      confirmed.delete(f.id);
      setMessage(f.id, null);
      parts.notice.textContent = "";
    });
  }

  for (const c of choices) {
    const select = parts.selects.get(c.id)!;
    // A browser may restore the last option on a reload; the form starts on
    // `initial`, or on the prompt.
    select.value = c.initial ?? "";
    select.addEventListener("change", () => {
      clearOutcome();
      setMessage(c.id, null);
      parts.notice.textContent = "";
      const shown = active();
      for (const f of fields) if (!shown.includes(f)) setMessage(f.id, null);
      showActive();
    });
  }
  showActive();

  parts.notice.textContent = "";
  parts.fieldset.disabled = false;
}
