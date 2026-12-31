// Unit tests for defineCalculator (PDL-53), run by `make test` with Node's
// built-in runner; Node strips the types from the .ts sources. A definition
// that breaks an invariant throws at import, so the build and the tests fail
// before a page can show it. The type-level cases are in calc-contract.types.ts.
import assert from "node:assert/strict";
import { test } from "node:test";
import { defineCalculator, isDefined } from "../src/calc/contract.ts";
import { UNITS } from "../src/calc/units.ts";
import demo from "./fixtures/calc/demo/definition.ts";

const base = () => ({
  id: "exemplo",
  title: "Exemplo",
  status: "ativa",
  fields: [{ id: "peso", label: "Peso", unit: "kg", hardLimits: { min: 0.3, max: 150 }, plausible: { min: 1, max: 120 } }],
  outputs: [{ id: "dobro", label: "Dobro", unit: "kg", decimals: 1 }],
  references: [{ id: "r1", citation: "Fonte fictícia.", url: "https://example.org/", consulted: "2026-12-19" }],
  compute: ({ peso }) => ({ values: { dobro: peso * 2 }, steps: [] }),
});

const field = (over) => ({ ...base().fields[0], ...over });
const output = (over) => ({ ...base().outputs[0], ...over });
const ref = (over) => ({ ...base().references[0], ...over });

test("a valid definition and the fixture pass and come back as the same object", () => {
  const def = base();
  assert.equal(defineCalculator(def), def);
  assert.equal(def.fields[0].unit, "kg");
  assert.equal(demo.id, "demo");
});

test("the unit catalog holds the units of the shipped calculators, each with a spoken name, and no dose unit", () => {
  assert.deepEqual(Object.keys(UNITS).sort(), ["%", "cm", "data", "dias", "kg", "kg/m²", "mL/dia", "mL/h", "mL/min/1,73 m²", "meses", "mg/dL", "m²", "semanas"]);
  for (const [symbol, { spoken }] of Object.entries(UNITS)) assert.ok(spoken.trim(), symbol);
  // mg/dL is a lab concentration (PDL-70), the only symbol with "mg" allowed.
  for (const symbol of Object.keys(UNITS)) if (symbol !== "mg/dL") assert.doesNotMatch(symbol, /mg|mcg|µg|UI|mEq|mmol/i);
});

const invalid = [
  ["an empty id", { id: "" }, /id/],
  ["an id that is not kebab-case", { id: "Peso_Altura" }, /id/],
  ["an empty title", { title: " " }, /title/],
  ["an unknown status", { status: "rascunho" }, /status/],
  ["no fields", { fields: [] }, /field/],
  ["no outputs", { outputs: [] }, /output/],
  ["no references", { references: [] }, /reference/],
  ["a compute that is not a function", { compute: 1 }, /compute/],
  ["a field without a unit", { fields: [field({ unit: undefined })] }, /unit/],
  ["a field with a unit outside the catalog", { fields: [field({ unit: "mg/kg" })] }, /unit/],
  ["a field with an empty label", { fields: [field({ label: "" })] }, /label/],
  ["duplicate field ids", { fields: [field(), field()] }, /duplicate/],
  ["a field id __proto__", { fields: [field({ id: "__proto__" })] }, /Object\.prototype/],
  ["a field id constructor", { fields: [field({ id: "constructor" })] }, /Object\.prototype/],
  ["a field id that is not camelCase", { fields: [field({ id: "Peso-kg" })] }, /camelCase/],
  ["an output id toString", { outputs: [output({ id: "toString" })] }, /Object\.prototype/],
  ["a field without hard limits", { fields: [field({ hardLimits: undefined })] }, /hardLimits/],
  ["hard min equal to max", { fields: [field({ hardLimits: { min: 5, max: 5 } })] }, /hardLimits/],
  ["hard min above max", { fields: [field({ hardLimits: { min: 150, max: 0.3 } })] }, /hardLimits/],
  ["an infinite hard limit", { fields: [field({ hardLimits: { min: 0, max: Infinity } })] }, /hardLimits/],
  ["a NaN plausible limit", { fields: [field({ plausible: { min: NaN, max: 120 } })] }, /plausible/],
  ["plausible below the hard min", { fields: [field({ plausible: { min: 0.1, max: 120 } })] }, /plausible/],
  ["plausible above the hard max", { fields: [field({ plausible: { min: 1, max: 200 } })] }, /plausible/],
  ["a note for a limit that does not exist", { fields: [field({ notes: { above: "Texto." } })] }, /unknown note/],
  ["a refuse that is not a function", { refuse: "nunca" }, /refuse/],
  ["an empty note", { fields: [field({ notes: { aboveMax: " " } })] }, /empty note/],
  ["an output without a unit", { outputs: [output({ unit: undefined })] }, /unit/],
  ["duplicate output ids", { outputs: [output(), output()] }, /duplicate/],
  ["non-integer decimals", { outputs: [output({ decimals: 1.5 })] }, /decimals/],
  ["negative decimals", { outputs: [output({ decimals: -1 })] }, /decimals/],
  ["decimals above 4", { outputs: [output({ decimals: 5 })] }, /decimals/],
  ["a reference with an empty citation", { references: [ref({ citation: "" })] }, /citation/],
  ["a reference URL that is not https", { references: [ref({ url: "http://example.org/" })] }, /url/],
  ["a javascript: reference URL", { references: [ref({ url: "javascript:alert(1)" })] }, /url/],
  ["a consulted date that is not ISO", { references: [ref({ consulted: "19/12/2026" })] }, /consulted/],
  ["a consulted date that does not exist", { references: [ref({ consulted: "2026-02-30" })] }, /consulted/],
  ["duplicate reference ids", { references: [ref(), ref()] }, /duplicate/],
];

const option = (id, label = id) => ({ id, label });
const choice = (over) => ({ id: "modo", label: "Modo", options: [option("um"), option("dois")], initial: "um", ...over });
invalid.push(
  ["choices that are not a list", { choices: choice() }, /choices/],
  ["a choice with an empty label", { choices: [choice({ label: " " })] }, /label/],
  ["a choice without options", { choices: [choice({ options: undefined })] }, /two options/],
  ["a choice with a single option", { choices: [choice({ options: [option("um")] })] }, /two options/],
  ["duplicate option ids", { choices: [choice({ options: [option("um"), option("um", "Outro")] })] }, /duplicate/],
  ["duplicate option labels", { choices: [choice({ options: [option("um", "Igual"), option("dois", "Igual")] })] }, /duplicate/],
  ["an option with an empty label", { choices: [choice({ options: [option("um", ""), option("dois")] })] }, /label/],
  ["an option id toString", { choices: [choice({ options: [option("um"), option("toString")] })] }, /Object\.prototype/],
  ["an initial option outside the list", { choices: [choice({ initial: "tres" })] }, /initial/],
  ["a choice whose initial option is null", { choices: [choice({ initial: null })] }, /initial/],
  ["a choice whose initial option is empty", { choices: [choice({ initial: "" })] }, /initial/],
  ["a choice id __proto__", { choices: [choice({ id: "__proto__" })] }, /Object\.prototype/],
  ["duplicate choice ids", { choices: [choice(), choice()] }, /duplicate/],
  ["a field for an option that does not exist", { choices: [choice()], fields: [field({ when: { choice: "modo", option: "tres" } })] }, /when names no option/],
  ["a field for a choice that does not exist", { choices: [choice()], fields: [field({ when: { choice: "outro", option: "um" } })] }, /when names no option/],
  ["a field for an option when there are no choices", { fields: [field({ when: { choice: "modo", option: "um" } })] }, /when names no option/],
  ["a number that starts today", { fields: [field({ startsToday: true })] }, /only a date/],
  ["a choice with the id of a field", { choices: [choice({ id: "peso" })] }, /duplicate/],
);

test("a choice may have no initial option: the form then starts unselected (PDL-69)", () => {
  const { initial, ...unselected } = choice();
  assert.equal(initial, "um");
  assert.equal(defineCalculator({ ...base(), choices: [unselected] }).choices[0].initial, undefined);
});

test("a definition with a choice passes, and its options are frozen", () => {
  const def = defineCalculator({ ...base(), choices: [choice()] });
  assert.equal(def.choices[0].initial, "um");
  assert.throws(() => { def.choices[0].options.push(option("tres")); }, TypeError);
});

for (const [name, over, message] of invalid) {
  test(`defineCalculator refuses ${name}`, () => {
    assert.throws(() => defineCalculator({ ...base(), ...over }), message);
  });
}

test("a checked definition is frozen, so no later edit undoes a check", () => {
  const def = defineCalculator(base());
  assert.throws(() => { def.fields[0].hardLimits.min = NaN; }, TypeError);
  assert.throws(() => { def.fields.push(field({ id: "altura" })); }, TypeError);
  assert.throws(() => { def.status = "ativa"; }, TypeError);
  assert.equal(def.fields[0].hardLimits.min, 0.3);
});

test("a shallow-frozen fields list still gets its fields frozen", () => {
  const def = defineCalculator({ ...base(), fields: Object.freeze([field()]) });
  assert.throws(() => { def.fields[0].hardLimits.min = NaN; }, TypeError);
});

test("isDefined is true only for what defineCalculator returned", () => {
  assert.equal(isDefined(defineCalculator(base())), true);
  assert.equal(isDefined(base()), false);
  assert.equal(isDefined(null), false);
  assert.equal(isDefined("demo"), false);
});

test("the error names the calculator", () => {
  assert.throws(() => defineCalculator({ ...base(), outputs: [] }), /calculator "exemplo"/);
});
