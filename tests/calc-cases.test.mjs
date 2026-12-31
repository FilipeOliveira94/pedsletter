// Reference case runner (PDL-55, AGENTS.md §6), run by `make test`, which CI
// runs in the required `authorship` job. Two parts:
//   1. Every calculator (src/calc/<id>/ and the fixtures under
//      tests/fixtures/calc/<id>/) needs a definition.ts and a cases.json that
//      passes checkCaseFile; a missing or orphan file fails. Then every case
//      becomes one test, named after its source and the place in it, that runs
//      through evaluate() as the page does.
//   2. Unit tests of checkCaseFile, runCase and the discovery, on in-memory
//      calculators and a temporary folder, for each failure path.
// Deterministic: no network, no clock; it reads only the repository's files.
import assert from "node:assert/strict";
import { existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { fileURLToPath, pathToFileURL } from "node:url";
import { checkCaseFile, maxTolerance, runCase } from "../src/calc/cases.ts";
import { defineCalculator } from "../src/calc/contract.ts";
import { evaluate } from "../src/calc/runtime.ts";
import { findDefinitions, SOURCES } from "../scripts/island_size.mjs";

const ROOT = fileURLToPath(new URL("..", import.meta.url));

/** Every calculator folder: one with a definition.ts, a cases.json or both. */
function discover(root) {
  const found = new Map(findDefinitions(root).map((d) => [`${d.fixture}:${d.id}`, { ...d, cases: null }]));
  for (const { dir, fixture } of SOURCES) {
    const base = join(root, dir);
    if (!existsSync(base)) continue;
    for (const entry of readdirSync(base, { withFileTypes: true })) {
      const cases = join(base, entry.name, "cases.json");
      if (!entry.isDirectory() || !existsSync(cases)) continue;
      const key = `${fixture}:${entry.name}`;
      found.set(key, { id: entry.name, file: null, fixture, ...found.get(key), cases });
    }
  }
  return [...found.values()];
}

/** Why a discovered folder is not a complete calculator, or null. */
function missing(entry) {
  if (!entry.cases) return `calculator "${entry.id}" has no cases.json (AGENTS.md §6)`;
  if (!entry.file) return `cases.json of "${entry.id}" has no definition.ts next to it`;
  return null;
}

function source(file, c) {
  const ref = file.references.find((r) => r.id === c.reference);
  return `${ref.citation} ${ref.url} (consultada em ${ref.consulted}), ${c.location}`;
}

function report(checks) {
  return checks
    .map(
      (k) =>
        `${k.output}: got ${k.value} (shown "${k.shown}"), expected ${k.expected} (shown "${k.expectedShown}"), difference ${k.difference}, tolerance ${k.tolerance}`,
    )
    .join("; ");
}

// ---- 1. The repository's calculators --------------------------------------

const calculators = discover(ROOT);

test("the runner finds at least the demo fixture, so it never runs empty", () => {
  assert.ok(calculators.some((c) => c.id === "demo" && c.fixture && c.file && c.cases));
});

for (const entry of calculators) {
  const label = `${entry.id}${entry.fixture ? " (fixture)" : ""}`;
  let def;
  let file;
  let error = missing(entry) ? new Error(missing(entry)) : null;
  if (!error) {
    try {
      def = (await import(pathToFileURL(entry.file).href)).default;
      if (def?.id !== entry.id) throw new Error(`definition in folder "${entry.id}" has id "${def?.id}"`);
      file = checkCaseFile(def, JSON.parse(readFileSync(entry.cases, "utf8")));
    } catch (e) {
      error = e;
      file = undefined;
    }
  }
  test(`${label}: definition.ts and a valid cases.json`, () => {
    if (error) throw error;
  });
  for (const c of file?.cases ?? []) {
    const suspended = def.status !== "ativa";
    const name = `${label} › ${suspended ? "(suspensa) " : ""}${c.description} [${c.reference}: ${c.location}]`;
    test(name, (t) => {
      const run = runCase(def, c);
      if (suspended) {
        // Suspended: no values reach the page. The numbers are still printed,
        // but do not fail, so a suspension can merge before the fix.
        assert.deepEqual(evaluate(def, c.inputs, new Set(def.fields.map((f) => f.id))), { kind: "suspended" });
        if (run.kind === "blocked") t.diagnostic(`suspensa, ${run.detail}; source: ${source(file, c)}`);
        else if (run.checks.some((k) => !k.ok)) t.diagnostic(`suspensa, does not match ${source(file, c)}: ${report(run.checks)}`);
        return;
      }
      if (run.kind === "blocked") assert.fail(`${run.detail}; source: ${source(file, c)}`);
      assert.equal(run.kind, "pass", `does not match ${source(file, c)}: ${report(run.checks)}`);
    });
  }
}

// ---- 2. Unit tests ---------------------------------------------------------

// weight: hard 0.3–150 kg, plausible 1–120 kg; height: hard 20–250 cm, plausible 40–220 cm.
function calc(status = "ativa", compute) {
  return defineCalculator({
    id: "teste",
    title: "Teste",
    status,
    fields: [
      { id: "peso", label: "Peso", unit: "kg", hardLimits: { min: 0.3, max: 150 }, plausible: { min: 1, max: 120 } },
      { id: "altura", label: "Altura", unit: "cm", hardLimits: { min: 20, max: 250 }, plausible: { min: 40, max: 220 } },
    ],
    outputs: [{ id: "razao", label: "Razão", unit: "kg/m²", decimals: 1 }],
    references: [{ id: "f1", citation: "Fonte fictícia.", url: "https://example.org/", consulted: "2026-12-20" }],
    compute:
      compute ??
      (({ peso, altura }) => {
        const m = altura / 100;
        return { values: { razao: peso / (m * m) }, steps: [] };
      }),
  });
}

const okCase = () => ({
  description: "Caso fictício",
  reference: "r1",
  location: "Tabela 1 (fictícia)",
  inputs: { peso: 70, altura: 175 },
  expected: { razao: 22.9 },
  tolerance: { razao: 0.05 },
});

const okFile = () => ({
  calculator: "teste",
  references: [{ id: "r1", citation: "Referência fictícia.", url: "https://example.org/r1", consulted: "2026-12-20" }],
  cases: [okCase()],
});

function rejects(mutate, pattern) {
  const raw = okFile();
  mutate(raw);
  assert.throws(() => checkCaseFile(calc(), raw), (e) => {
    assert.match(e.message, /"teste"/, "the error names the calculator");
    assert.match(e.message, pattern);
    return true;
  });
}

test("a valid case file passes and comes back with its cases", () => {
  const file = checkCaseFile(calc(), okFile());
  assert.equal(file.cases.length, 1);
  assert.equal(file.cases[0].reference, "r1");
});

test("the file must be an object for this calculator, with cases", () => {
  for (const raw of [null, [], "x", 1]) assert.throws(() => checkCaseFile(calc(), raw), /"teste"/);
  rejects((f) => (f.calculator = "outra"), /calculator/);
  rejects((f) => (f.cases = []), /no cases/);
  rejects((f) => delete f.cases, /no cases/);
  rejects((f) => (f.cases = [null]), /case 1/);
});

test("its references follow the definition's rules", () => {
  rejects((f) => (f.references = []), /at least one reference/);
  rejects((f) => (f.references[0].url = "http://example.org/"), /https/);
  rejects((f) => (f.references[0].consulted = "2026-02-30"), /real YYYY-MM-DD/);
  rejects((f) => (f.references[0].citation = " "), /empty citation/);
  rejects((f) => f.references.push({ ...f.references[0] }), /duplicate reference/);
});

test("each case names a reference of the file, a location and a unique description", () => {
  rejects((f) => (f.cases[0].reference = "r2"), /reference "r2"/);
  rejects((f) => (f.cases[0].location = ""), /location/);
  rejects((f) => (f.cases[0].description = ""), /description/);
  rejects((f) => f.cases.push(okCase()), /duplicate/);
});

test("inputs, expected and tolerance have exactly the definition's ids", () => {
  rejects((f) => delete f.cases[0].inputs.altura, /inputs.*altura/);
  rejects((f) => (f.cases[0].inputs.idade = 3), /inputs.*idade/);
  rejects((f) => (f.cases[0].inputs = JSON.parse('{"peso":70,"altura":175,"__proto__":1}')), /inputs.*__proto__/);
  rejects((f) => delete f.cases[0].expected.razao, /expected.*razao/);
  rejects((f) => (f.cases[0].tolerance.outra = 1), /tolerance.*outra/);
});

test("every value is a finite number", () => {
  rejects((f) => (f.cases[0].inputs.peso = "12,5"), /peso.*finite number/);
  rejects((f) => (f.cases[0].inputs.peso = null), /peso.*finite number/);
  rejects((f) => (f.cases[0].expected.razao = Number.NaN), /razao.*finite number/);
  rejects((f) => (f.cases[0].expected.razao = Infinity), /razao.*finite number/);
  rejects((f) => (f.cases[0].tolerance.razao = "0,05"), /razao.*finite number/);
});

test("a tolerance is at least 0 and at most half a unit of the last shown decimal", () => {
  assert.equal(maxTolerance(0), 0.5);
  assert.equal(maxTolerance(1), 0.05);
  assert.equal(maxTolerance(2), 0.005);
  assert.equal(maxTolerance(4), 0.00005);
  rejects((f) => (f.cases[0].tolerance.razao = -0.01), /tolerance.*razao/);
  rejects((f) => (f.cases[0].tolerance.razao = 0.051), /tolerance.*razao.*0\.05/);
  for (const ok of [0, 0.05]) {
    const raw = okFile();
    raw.cases[0].tolerance.razao = ok;
    assert.doesNotThrow(() => checkCaseFile(calc(), raw));
  }
});

test("a matching case passes, through evaluate() with its values", () => {
  const run = runCase(calc(), okCase());
  assert.equal(run.kind, "pass");
  const [k] = run.checks;
  assert.equal(k.output, "razao");
  assert.ok(Math.abs(k.value - 22.857142857142858) < 1e-12);
  assert.ok(k.ok);
});

test("a value outside the tolerance fails, with value, expected, difference and tolerance", () => {
  const c = { ...okCase(), expected: { razao: 23 } };
  const run = runCase(calc(), c);
  assert.equal(run.kind, "mismatch");
  const [k] = run.checks;
  assert.equal(k.ok, false);
  assert.equal(k.expected, 23);
  assert.equal(k.tolerance, 0.05);
  assert.ok(Math.abs(k.difference - (k.value - 23)) < 1e-12);
});

test("a value within the tolerance that the page shows as another number fails", () => {
  // 0.35 - 0.3 is 0.04999… in floating point, inside 0.05, but 0.35 shows "0,4".
  const def = calc("ativa", () => ({ values: { razao: 0.35 }, steps: [] }));
  const run = runCase(def, { ...okCase(), expected: { razao: 0.3 } });
  assert.equal(run.kind, "mismatch");
  const [k] = run.checks;
  assert.ok(Math.abs(k.difference) <= k.tolerance);
  assert.equal(k.shown, "0,4");
  assert.equal(k.expectedShown, "0,3");
});

test("an input outside the hard limits blocks the case", () => {
  const run = runCase(calc(), { ...okCase(), inputs: { peso: 200, altura: 175 } });
  assert.equal(run.kind, "blocked");
  assert.match(run.detail, /invalid.*peso/);
});

test("an implausible input inside the hard limits still computes (every field confirmed)", () => {
  const c = { ...okCase(), inputs: { peso: 130, altura: 175 }, expected: { razao: 42.4 } };
  assert.equal(runCase(calc(), c).kind, "pass");
});

test("a compute that throws or returns a non-finite value blocks the case", () => {
  const throws = calc("ativa", () => {
    throw new Error("boom");
  });
  assert.equal(runCase(throws, okCase()).kind, "blocked");
  const nan = calc("ativa", () => ({ values: { razao: Number.NaN }, steps: [] }));
  assert.equal(runCase(nan, okCase()).kind, "blocked");
});

test("a suspended calculator gives no values through evaluate(); its numbers are checked on compute only", () => {
  const def = calc("suspensa");
  assert.deepEqual(evaluate(def, okCase().inputs, new Set(["peso", "altura"])), { kind: "suspended" });
  const run = runCase(def, okCase());
  assert.equal(run.kind, "suspended");
  assert.equal(run.checks[0].ok, true);
  const off = runCase(def, { ...okCase(), expected: { razao: 23 } });
  assert.equal(off.kind, "suspended");
  assert.equal(off.checks[0].ok, false);
  // A suspended calculator still needs a valid case file.
  assert.throws(() => checkCaseFile(def, { ...okFile(), cases: [] }), /no cases/);
});

test("discovery reports a calculator with no cases.json and a cases.json with no definition", () => {
  const root = mkdtempSync(join(tmpdir(), "pdl55-"));
  try {
    mkdirSync(join(root, "src/calc/sem-casos"), { recursive: true });
    writeFileSync(join(root, "src/calc/sem-casos/definition.ts"), "");
    mkdirSync(join(root, "tests/fixtures/calc/orfa"), { recursive: true });
    writeFileSync(join(root, "tests/fixtures/calc/orfa/cases.json"), "{}");
    mkdirSync(join(root, "src/calc/completa"), { recursive: true });
    writeFileSync(join(root, "src/calc/completa/definition.ts"), "");
    writeFileSync(join(root, "src/calc/completa/cases.json"), "{}");
    mkdirSync(join(root, "tests/fixtures/calc/pagina"), { recursive: true });
    writeFileSync(join(root, "tests/fixtures/calc/pagina/outra.ts"), "");
    const found = Object.fromEntries(discover(root).map((e) => [e.id, missing(e)]));
    assert.deepEqual(Object.keys(found).sort(), ["completa", "orfa", "sem-casos"]);
    assert.equal(found["sem-casos"], 'calculator "sem-casos" has no cases.json (AGENTS.md §6)');
    assert.equal(found.orfa, 'cases.json of "orfa" has no definition.ts next to it');
    assert.equal(found.completa, null);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

// ---- Choices (PDL-172) -----------------------------------------------------

function choiceCalc(status = "ativa") {
  return defineCalculator({
    id: "teste",
    title: "Teste",
    status,
    choices: [
      { id: "modo", label: "Modo", options: [{ id: "um", label: "Um" }, { id: "dois", label: "Dois" }], initial: "um" },
    ],
    fields: [{ id: "peso", label: "Peso", unit: "kg", hardLimits: { min: 1, max: 150 }, plausible: { min: 2, max: 120 } }],
    outputs: [{ id: "total", label: "Total", unit: "kg", decimals: 1 }],
    references: [{ id: "f1", citation: "Fonte fictícia.", url: "https://example.org/", consulted: "2026-12-24" }],
    compute: ({ peso }, { modo }) => ({ values: { total: modo === "dois" ? peso * 2 : peso }, steps: [] }),
  });
}

const choiceFile = () => ({
  ...okFile(),
  cases: ["um", "dois"].map((modo, i) => ({
    description: `Caso ${modo}`,
    reference: "r1",
    location: "Tabela 1 (fictícia)",
    choices: { modo },
    inputs: { peso: 10 },
    expected: { total: 10 * (i + 1) },
    tolerance: { total: 0.05 },
  })),
});

function rejectsChoice(mutate, pattern) {
  const raw = choiceFile();
  mutate(raw);
  assert.throws(() => checkCaseFile(choiceCalc(), raw), pattern);
}

test("cases that cover every option pass, each run with its own option", () => {
  const def = choiceCalc();
  const file = checkCaseFile(def, choiceFile());
  assert.deepEqual(file.cases.map((c) => runCase(def, c).checks[0].value), [10, 20]);
  assert.deepEqual(file.cases.map((c) => runCase(def, c).kind), ["pass", "pass"]);
  const suspended = choiceCalc("suspensa");
  assert.deepEqual(file.cases.map((c) => runCase(suspended, c).checks[0].ok), [true, true]);
});

test("an option that no case covers fails the file, the initial one included", () => {
  rejectsChoice((f) => f.cases.pop(), /no case covers.*"dois".*"modo"/);
  rejectsChoice((f) => f.cases.shift(), /no case covers.*"um".*"modo"/);
});

test("a case names one option of each choice, and nothing else", () => {
  rejectsChoice((f) => delete f.cases[0].choices, /case 1 .*choices/);
  rejectsChoice((f) => (f.cases[0].choices = {}), /choices lacks "modo"/);
  rejectsChoice((f) => (f.cases[0].choices = { modo: "tres" }), /"tres" is not an option/);
  rejectsChoice((f) => (f.cases[0].choices = { modo: "toString" }), /not an option/);
  rejectsChoice((f) => (f.cases[0].choices.outra = "um"), /unknown key "outra"/);
});

test("a numeric-only calculator's case takes no choices", () => {
  rejects((f) => (f.cases[0].choices = { modo: "um" }), /unknown key "modo"/);
});

// ---- Dates and the fields of one option (PDL-67) ---------------------------

const dateCalc = () =>
  defineCalculator({
    id: "teste",
    title: "Teste",
    status: "ativa",
    choices: [{ id: "modo", label: "Modo", options: [{ id: "data", label: "Data" }, { id: "dias", label: "Dias" }], initial: "data" }],
    fields: [
      { id: "ate", label: "Até", unit: "data", when: { choice: "modo", option: "data" }, hardLimits: { min: 0, max: 30000 }, plausible: { min: 0, max: 30000 } },
      { id: "dias", label: "Dias", unit: "dias", when: { choice: "modo", option: "dias" }, hardLimits: { min: 0, max: 30000 }, plausible: { min: 0, max: 30000 } },
    ],
    outputs: [{ id: "total", label: "Total", unit: "dias", decimals: 0 }],
    references: [{ id: "f1", citation: "Fonte fictícia.", url: "https://example.org/", consulted: "2026-12-24" }],
    compute: ({ ate, dias }, { modo }) => ({ values: { total: modo === "data" ? ate : dias }, steps: [] }),
  });

const dateFile = () => ({
  ...okFile(),
  cases: [["data", { ate: "1970-01-11" }], ["dias", { dias: 10 }]].map(([modo, inputs]) => ({
    description: `Caso ${modo}`,
    reference: "r1",
    location: "Tabela 1 (fictícia)",
    choices: { modo },
    inputs,
    expected: { total: 10 },
    tolerance: { total: 0 },
  })),
});

test("a case gives a date as YYYY-MM-DD and only the fields of its option", () => {
  const def = dateCalc();
  const file = checkCaseFile(def, dateFile());
  assert.deepEqual(file.cases.map((c) => runCase(def, c).kind), ["pass", "pass"]);
});

test("a date that does not exist, a day number, or a field of the other option fails the file", () => {
  for (const [mutate, pattern] of [
    [(f) => (f.cases[0].inputs.ate = "2026-02-30"), /inputs "ate"/],
    [(f) => (f.cases[0].inputs.ate = "11/01/1970"), /inputs "ate"/],
    [(f) => (f.cases[0].inputs.ate = 10), /inputs "ate"/],
    [(f) => (f.cases[1].inputs.dias = "1970-01-11"), /inputs "dias"/],
    [(f) => (f.cases[0].inputs.dias = 10), /unknown key "dias"/],
    [(f) => delete f.cases[0].inputs.ate, /lacks "ate"/],
    [(f) => (f.cases[0].inputs = null), /inputs must be an object/],
  ]) {
    const raw = dateFile();
    mutate(raw);
    assert.throws(() => checkCaseFile(dateCalc(), raw), pattern);
  }
});
