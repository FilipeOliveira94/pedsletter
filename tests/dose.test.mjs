// Unit tests for the dose split (PDL-107), run by `make test` with Node's
// built-in runner on the real src/config/dose-patterns.json. The edition body
// (src/markdown/mark-doses.ts) and the titles and summaries
// (src/components/ComDoses.astro) both render these parts.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { partirDoses, regexDoses } from "../src/lib/dose.ts";

const padroes = JSON.parse(readFileSync(new URL("../src/config/dose-patterns.json", import.meta.url), "utf8"));
const DOSE = regexDoses(padroes);
const doses = (texto) => partirDoses(texto, DOSE).filter((p) => p.dose).map((p) => p.texto);

test("regexDoses builds one global regex with the shared flags", () => {
  assert.ok(DOSE.global);
  assert.ok(DOSE.ignoreCase);
});

test("a dose is its own part; the plain number beside it is not", () => {
  assert.deepEqual(partirDoses("Edição de 16/11/2026: 20 mg/kg/dia em 120 crianças", DOSE), [
    { texto: "Edição de 16/11/2026: ", dose: false },
    { texto: "20 mg/kg/dia", dose: true },
    { texto: " em 120 crianças", dose: false },
  ]);
});

test("ranges and the per-time forms are marked whole", () => {
  assert.deepEqual(doses("usou 10–15 mg/kg/dose"), ["10–15 mg/kg/dose"]);
  for (const forma of ["5 mg/kg/dia", "40 mg/kg/24h", "0,1 mcg/kg/min", "2 g/semana"]) {
    assert.deepEqual(doses(`dose de ${forma} no estudo`), [forma], forma);
  }
});

test("a dose with no leading zero is marked once and whole; a full stop before a dose is not a decimal mark (PDL-193)", () => {
  assert.deepEqual(partirDoses("um grupo recebeu .5 mg/kg/dia e outro .5-.8 mg.", DOSE), [
    { texto: "um grupo recebeu ", dose: false },
    { texto: ".5 mg/kg/dia", dose: true },
    { texto: " e outro ", dose: false },
    { texto: ".5-.8 mg", dose: true },
    { texto: ".", dose: false },
  ]);
  for (const texto of ["0,5 mg/kg", "0.5 mg/kg", "12.5 mg"]) assert.deepEqual(doses(texto), [texto], texto);
  for (const texto of ["No fim.5 mg", "albumina de .5 g/dL"]) {
    assert.deepEqual(partirDoses(texto, DOSE), [{ texto, dose: false }], texto);
  }
});

test("lab values, dates, percentages and counts are left plain", () => {
  for (const texto of ["Hb 10 g/dL", "sódio 140 mmol/L", "em 16/11/2026", "em 2026-11-30", "em 2026/11/30",
    "95% dos casos", "120 crianças", "5 mg/mL"]) {
    assert.deepEqual(partirDoses(texto, DOSE), [{ texto, dose: false }], texto);
  }
});

test("text with no dose is one plain part; empty text has no part", () => {
  assert.deepEqual(partirDoses("Sem doses aqui.", DOSE), [{ texto: "Sem doses aqui.", dose: false }]);
  assert.deepEqual(partirDoses("", DOSE), []);
});

test("a dose at the start or the end leaves no empty part", () => {
  assert.deepEqual(partirDoses("50 mg/kg/dia", DOSE), [{ texto: "50 mg/kg/dia", dose: true }]);
  assert.deepEqual(partirDoses("1 g e 2 g", DOSE).map((p) => p.dose), [true, false, true]);
});

test("the parts join back to the input, markup included", () => {
  for (const texto of ["cita 50 mg/kg/dia & <b>HTML</b>, e 10 g/dL.", "a 1 mg b 2 mg c", "nada", "1 mg"]) {
    assert.equal(partirDoses(texto, DOSE).map((p) => p.texto).join(""), texto);
  }
});

test("the same regex gives the same parts twice (no lastIndex left behind)", () => {
  const texto = "a 1 mg b 2 mg c";
  assert.deepEqual(partirDoses(texto, DOSE), partirDoses(texto, DOSE));
});

test("a regex without the g flag is refused", () => {
  assert.throws(() => partirDoses("1 mg", new RegExp(padroes.patterns[0], "i")), /global/);
});
