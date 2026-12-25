// Unit tests of the target height calculator (PDL-69), run by `make test`. The
// published cases that print the target and both limits run in
// calc-cases.test.mjs. Here are the published ones that print only the target,
// a sweep against integer arithmetic (derived, not published), and the limits
// and alerts Filipe approved. Every value goes through evaluate(), as on the page.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, test } from "node:test";
import def from "../src/calc/altura-alvo/definition.ts";
import { runCase } from "../src/calc/cases.ts";
import { evaluate } from "../src/calc/runtime.ts";

const ALL = new Set(["pai", "mae"]);
const run = (sexo, pai, mae, confirmed = ALL) => evaluate(def, { pai, mae }, confirmed, { sexo });
const shown = (sexo, pai, mae) => {
  const r = run(sexo, pai, mae);
  assert.equal(r.kind, "result", `${sexo} ${pai} ${mae}`);
  return r.outputs.map((o) => o.text);
};

test("published targets whose source prints no limits", () => {
  // SBP, Manual de Orientação nº 64 (2023), p. 9.
  assert.equal(shown("menino", 160, 150)[0], "161,5 cm");
  // Children (Basel) 2024;11(8):916, Discussion: "157 cm (after the father's height is reduced by 13 cm)".
  assert.equal(shown("menina", 170, 157)[0], "157,0 cm");
});

test("every published case fails with the other sex", () => {
  const { cases } = JSON.parse(readFileSync(new URL("../src/calc/altura-alvo/cases.json", import.meta.url), "utf8"));
  for (const c of cases) {
    const other = c.choices.sexo === "menino" ? "menina" : "menino";
    assert.equal(runCase(def, c).kind, "pass", c.description);
    assert.equal(runCase(def, { ...c, choices: { sexo: other } }).kind, "mismatch", c.description);
  }
});

describe("the child's sex", () => {
  test("starts unselected: the definition has no initial option", () => {
    assert.equal(def.choices.length, 1);
    const [sexo] = def.choices;
    assert.equal(sexo.initial, undefined);
    assert.deepEqual(sexo.options.map((o) => [o.id, o.label]), [["menino", "Menino"], ["menina", "Menina"]]);
  });

  test("without it there is no result, whatever the heights", () => {
    for (const sexo of [undefined, null, "", "outro"]) {
      const r = run(sexo, 175, 165);
      assert.equal(r.kind, "invalid");
      assert.deepEqual(r.errors.map((e) => e.field), ["sexo"]);
    }
  });

  test("the result names it, and swapping it moves the target by 13 cm", () => {
    assert.deepEqual(run("menina", 175, 165).choices.map((c) => `${c.label}: ${c.text}`), ["Sexo da criança: Menina"]);
    const value = (sexo) => run(sexo, 175, 165).outputs[0].value;
    assert.equal(value("menino") - value("menina"), 13);
  });
});

test("the math shows the heights and the sex adjustment in one line, then each limit", () => {
  const steps = (...a) => run(...a).steps.map((s) => `${s.description}: ${s.text}`);
  assert.deepEqual(steps("menino", 175, 165), [
    "Altura-alvo = (175 cm + 165 cm + 13 cm) ÷ 2: 176,5 cm",
    "Limite inferior = altura-alvo − 5 cm: 171,5 cm",
    "Limite superior = altura-alvo + 5 cm: 181,5 cm",
  ]);
  assert.equal(steps("menina", 172.5, 160)[0], "Altura-alvo = (172,5 cm + 160 cm − 13 cm) ÷ 2: 159,8 cm");
});

test("no floating-point error shows: two-decimal heights match integer arithmetic", () => {
  // The target in 1/200 cm is a whole number; a tenth is 20 of them, a half rounds up.
  const text = (n) => {
    const tenths = Math.floor((n + 10) / 20);
    return `${Math.floor(tenths / 10)},${tenths % 10} cm`;
  };
  const plain = (n) => new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 }).format(n);
  const digits = [new Set(), new Set()];
  const caught = { menino: 0, menina: 0 };
  // Steps of 1.51 and 1.49 cm, coprime with 100, so the last two digits of each height all come up.
  for (let pai = 10000; pai <= 25000; pai += 151) {
    for (let mae = 10000; mae <= 25000; mae += 149) {
      digits[0].add(pai % 100);
      digits[1].add(mae % 100);
      for (const [sexo, adjustment] of [["menino", 13], ["menina", -13]]) {
        const n = pai + mae + adjustment * 100;
        const got = shown(sexo, pai / 100, mae / 100);
        if (got[0] !== text(n) || got[1] !== text(n - 1000) || got[2] !== text(n + 1000)) {
          assert.fail(`${sexo} ${pai / 100} ${mae / 100}: ${got}`);
        }
        if (`${plain((pai / 100 + mae / 100 + adjustment) / 2)} cm` !== text(n)) caught[sexo] += 1;
      }
    }
  }
  assert.deepEqual(digits.map((d) => d.size), [100, 100]);
  // The sweep holds pairs that plain floating point gets wrong, so it can fail.
  assert.ok(caught.menino > 0 && caught.menina > 0, JSON.stringify(caught));
  // Pairs that plain floating point rounds the wrong way, for both sexes.
  assert.equal(shown("menino", 150.07, 152.23)[0], "157,7 cm");
  assert.equal(shown("menina", 150.07, 152.23)[0], "144,7 cm");
});

describe("limits and alerts approved by Filipe", () => {
  const [pai, mae] = def.fields;

  test("both heights in cm: usual ranges from WHO 2007 at 19 years, accepted from 100 to 250", () => {
    assert.deepEqual(def.fields.map((f) => [f.id, f.unit]), [["pai", "cm"], ["mae", "cm"]]);
    assert.deepEqual({ ...pai.plausible }, { min: 155, max: 198 });
    assert.deepEqual({ ...mae.plausible }, { min: 144, max: 183 });
    for (const f of def.fields) assert.deepEqual({ ...f.hardLimits }, { min: 100, max: 250 });
  });

  for (const [id, usual] of [["pai", [155, 198]], ["mae", [144, 183]]]) {
    const at = (h, confirmed) => (id === "pai" ? run("menino", h, 160, confirmed) : run("menino", 175, h, confirmed));
    const f = def.fields.find((x) => x.id === id);

    test(`${id}: a result at the usual limits, a confirmation outside, no result past 100 and 250`, () => {
      for (const h of usual) assert.equal(at(h, new Set()).kind, "result", `${h} cm`);
      for (const h of [100, usual[0] - 0.1, usual[1] + 0.1, 250]) assert.equal(at(h, new Set()).kind, "confirm", `${h} cm`);
      for (const h of [1.75, 99.9, 250.1, 0, -175]) assert.equal(at(h).kind, "invalid", `${h} cm`);
    });

    test(`${id}: the alert stays with a confirmed result, and a usual height has none`, () => {
      assert.deepEqual(at(usual[0] - 0.1).notes, [f.notes.belowPlausible]);
      assert.deepEqual(at(usual[1] + 0.1).notes, [f.notes.abovePlausible]);
      for (const h of usual) assert.deepEqual(at(h).notes, []);
      assert.match(f.notes.belowMin, /em centímetros/);
    });
  }

  test("no alert text repeats, so both parents out of range show two different ones", () => {
    const notes = def.fields.flatMap((f) => Object.values(f.notes));
    assert.equal(new Set(notes).size, notes.length);
    assert.equal(run("menina", 120, 120).notes.length, 2);
  });
});

test("swapping the parents gives the same result", () => {
  assert.deepEqual(shown("menino", 180, 160), shown("menino", 160, 180));
});

test("the outputs: the target and its two limits, in cm with 1 decimal", () => {
  assert.deepEqual(
    def.outputs.map(({ label, unit, decimals }) => [label, unit, decimals]),
    [["Altura-alvo", "cm", 1], ["Limite inferior (− 5 cm)", "cm", 1], ["Limite superior (+ 5 cm)", "cm", 1]],
  );
});
