// Unit tests of the body surface area (PDL-61, PDL-172) and BMI (PDL-61) calculators, run by
// `make test`. The published cases run in calc-cases.test.mjs; here are the
// limits Filipe approved, the confirmation, the shape of the output and the
// cited sources. Every value goes through evaluate(), as on the page.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, test } from "node:test";
import imc from "../src/calc/imc/definition.ts";
import { runCase } from "../src/calc/cases.ts";
import { evaluate } from "../src/calc/runtime.ts";
import sc from "../src/calc/superficie-corporal/definition.ts";

const NONE = new Set();
const run = (def, peso, altura, confirmed = NONE, formula = "mosteller") =>
  evaluate(def, { peso, altura }, confirmed, def.choices ? { formula } : undefined);
const casesOf = (id) => JSON.parse(readFileSync(new URL(`../src/calc/${id}/cases.json`, import.meta.url), "utf8")).cases;

for (const def of [sc, imc]) {
  describe(def.id, () => {
    test("weight in kg and height in cm, with the approved limits", () => {
      assert.deepEqual(
        def.fields.map(({ id, unit, hardLimits, plausible }) => ({ id, unit, hardLimits: { ...hardLimits }, plausible: { ...plausible } })),
        [
          { id: "peso", unit: "kg", hardLimits: { min: 0.2, max: 350 }, plausible: { min: 0.4, max: 200 } },
          { id: "altura", unit: "cm", hardLimits: { min: 20, max: 250 }, plausible: { min: 30, max: 210 } },
        ],
      );
    });

    test("outside a hard limit there is no result, even when confirmed", () => {
      const all = new Set(["peso", "altura"]);
      for (const [peso, altura] of [[0.19, 100], [350.1, 100], [20, 19.9], [20, 250.1], [0, 100], [-5, 100], [20, 0]]) {
        assert.equal(run(def, peso, altura, all).kind, "invalid", `${peso} kg, ${altura} cm`);
      }
    });

    test("on a hard limit the value is implausible: it asks first, then computes", () => {
      for (const [peso, altura, field] of [[0.2, 50, "peso"], [350, 170, "peso"], [2, 20, "altura"], [80, 250, "altura"]]) {
        assert.equal(run(def, peso, altura).kind, "confirm", `${peso} kg, ${altura} cm`);
        assert.equal(run(def, peso, altura, new Set([field])).kind, "result", `${peso} kg, ${altura} cm`);
      }
    });

    test("on the edges of the usual range it computes without asking", () => {
      for (const [peso, altura] of [[0.4, 30], [200, 210]]) assert.equal(run(def, peso, altura).kind, "result");
      for (const [peso, altura] of [[0.39, 30], [200.1, 210], [0.4, 29.9], [200, 210.1]]) {
        assert.equal(run(def, peso, altura).kind, "confirm", `${peso} kg, ${altura} cm`);
      }
    });

    test("the last step shows the same number as the result", () => {
      const r = run(def, 16.9, 105.4);
      assert.equal(r.kind, "result");
      assert.equal(r.steps.at(-1).text, r.outputs[0].text);
    });

    test("at least 5 published cases, 2 of them under 20 kg", () => {
      const cases = casesOf(def.id);
      assert.ok(cases.length >= 5);
      assert.ok(cases.filter((c) => c.inputs.peso < 20).length >= 2);
    });
  });
}

test("body surface area: one output, in m² with 2 decimals, and the Mosteller and INCA sources", () => {
  assert.deepEqual(sc.outputs.map(({ id, unit, decimals }) => ({ id, unit, decimals })), [{ id: "sc", unit: "m²", decimals: 2 }]);
  const urls = sc.references.map((r) => r.url);
  assert.ok(urls.includes("https://doi.org/10.1056/NEJM198710223171717"));
  assert.ok(urls.some((u) => u.startsWith("https://ninho.inca.gov.br/")));
});

test("body surface area offers four formulas and starts on Mosteller; Boyd is left out (PDL-172)", () => {
  assert.equal(sc.choices.length, 1);
  const [formula] = sc.choices;
  assert.equal(formula.label, "Fórmula");
  assert.equal(formula.initial, "mosteller");
  assert.deepEqual(formula.options.map((o) => o.label), ["Mosteller", "DuBois", "Haycock", "Gehan-George"]);
});

test("the Mosteller cases of PDL-61 are unchanged", () => {
  const mosteller = casesOf(sc.id).filter((c) => c.choices.formula === "mosteller");
  assert.deepEqual(
    mosteller.map((c) => [c.description, c.reference, c.inputs.peso, c.inputs.altura, c.expected.sc, c.tolerance.sc]),
    [
      ["Lactente de 2 kg e 52 cm", "germanna-2026", 2, 52, 0.17, 0.005],
      ["Pessoa de 18 kg e 106 cm", "germanna-2026", 18, 106, 0.73, 0.005],
      ["Pessoa de 114 kg e 168 cm", "germanna-2026", 114, 168, 2.31, 0.005],
      ["Paciente de 74 kg e 166 cm", "cco-2012", 74, 166, 1.847, 0.005],
      ["Paciente de 50 kg e 1,64 m", "inca-2024", 50, 164, 1.51, 0.005],
    ],
  );
  for (const c of mosteller) assert.equal(runCase(sc, c).kind, "pass", c.description);
});

test("each formula has a published case that every other formula fails, so none can stand in for another", () => {
  const ids = sc.choices[0].options.map((o) => o.id);
  const cases = casesOf(sc.id);
  for (const id of ids) {
    const own = cases.filter((c) => c.choices.formula === id);
    const others = ids.filter((x) => x !== id);
    const telling = own.filter((c) => others.every((formula) => runCase(sc, { ...c, choices: { formula } }).kind === "mismatch"));
    assert.ok(telling.length > 0, id);
  }
});

test("each formula's source is cited, and the math shown is the chosen formula's", () => {
  const ids = sc.references.map((r) => r.id);
  for (const id of ["mosteller-1987", "dubois-1916", "haycock-1978", "cco-2012"]) assert.ok(ids.includes(id), id);
  const steps = sc.choices[0].options.map((o) => run(sc, 18, 106, NONE, o.id).steps.map((s) => s.description));
  assert.deepEqual(steps, [
    ["Superfície corporal = √(altura × peso ÷ 3600)"],
    ["Superfície corporal = 0,007184 × altura^0,725 × peso^0,425"],
    ["Superfície corporal = 0,024265 × altura^0,3964 × peso^0,5378"],
    ["Superfície corporal = 0,0235 × altura^0,42246 × peso^0,51456"],
  ]);
});

test("BMI: one output, in kg/m² with 1 decimal, so no classification can show", () => {
  assert.deepEqual(imc.outputs.map(({ id, unit, decimals }) => ({ id, unit, decimals })), [{ id: "imc", unit: "kg/m²", decimals: 1 }]);
  const hosts = new Set(imc.references.map((r) => new URL(r.url).host));
  assert.ok(hosts.has("www.sbp.com.br") && hosts.has("bvsms.saude.gov.br"));
});

// A result that is exactly a half rounds up (PDL-221). Weight w in 0.01 kg and
// height t in 0.1 cm are whole numbers here, so the expected text comes from
// integers, never from the calculator's own floating point. The full accepted
// range of BMI and of the power formulas is too slow for the suite; it ran once
// for the PR.
describe("a shown half rounds as in exact arithmetic (PDL-221)", () => {
  const BOTH = new Set(["peso", "altura"]);
  const check = (def, w, t, units, formula) => {
    const { decimals, unit } = def.outputs[0];
    const text = `${(units / 10 ** decimals).toFixed(decimals).replace(".", ",")} ${unit}`;
    const r = run(def, w / 100, t / 10, BOTH, formula);
    assert.deepEqual([r.outputs[0].text, r.steps.at(-1).text], [text, text], `${formula ?? ""} ${w / 100} kg, ${t / 10} cm`);
  };

  /** BMI in tenths, rounded half up: 100,000 w ÷ t². */
  const bmiTenths = (w, t) => Math.floor((200_000 * w + t * t) / (2 * t * t));
  /** Mosteller in hundredths, rounded half up: the last n with (2n − 1)² × 90 ≤ t × w. */
  const mostellerHundredths = (w, t) => {
    let n = 0;
    while ((2 * n + 1) ** 2 * 90 <= t * w) n++;
    return n;
  };

  test("BMI: every half of the usual limits, and the weight 0.01 kg below it at whole centimetres", () => {
    const gcd = (a, b) => (b ? gcd(b, a % b) : a);
    let halves = 0;
    for (let t = 300; t <= 2100; t++) {
      // BMI = k ÷ 20 when 200,000 w = k t²; it is a half when k is odd.
      const g = gcd(200_000, t * t);
      if ((200_000 / g) % 2 === 0) continue;
      for (let w = (t * t) / g; w <= 20_000; w += (2 * t * t) / g) {
        if (w < 40) continue;
        halves++;
        check(imc, w, t, bmiTenths(w, t));
        if (t % 10 === 0 && w > 40) check(imc, w - 1, t, bmiTenths(w - 1, t));
      }
    }
    assert.equal(halves, 8572);
  });

  test("Mosteller: every half of the accepted range, and the weight 0.01 kg below it", () => {
    let halves = 0;
    for (let t = 200; t <= 2500; t++) {
      // The area is k ÷ 200 when t w = 90 k²; it is a half when k is odd.
      for (let k = 1; 90 * k * k <= 35_000 * t; k += 2) {
        const w = (90 * k * k) / t;
        if (!Number.isInteger(w) || w < 20) continue;
        halves++;
        check(sc, w, t, mostellerHundredths(w, t), "mosteller");
        if (w > 20) check(sc, w - 1, t, mostellerHundredths(w - 1, t), "mosteller");
      }
    }
    assert.equal(halves, 4489);
  });

  // These three never give exactly a half, so the check is on the two weights
  // around each one. ln with 40 digits: ln(n/d) = 2 atanh((n − d) ÷ (n + d)).
  const ONE = 10n ** 40n;
  const atanhLn = (n, d) => {
    let power = ((n - d) * ONE) / (n + d);
    const square = (power * power) / ONE;
    let sum = 0n;
    for (let i = 1n; power !== 0n; i += 2n) {
      sum += power / i;
      power = (power * square) / ONE;
    }
    return 2n * sum;
  };
  const LN2 = atanhLn(2n, 1n);
  const cache = new Map();
  const ln = (n, d) => {
    const key = `${n}/${d}`;
    if (!cache.has(key)) {
      let [a, b, twos] = [BigInt(n), BigInt(d), 0n];
      for (; a > 2n * b; b *= 2n) twos++;
      for (; 2n * a < b; a *= 2n) twos--;
      cache.set(key, atanhLn(a, b) + twos * LN2);
    }
    return cache.get(key);
  };

  // Constant in millionths, exponents of height and weight in 100,000ths.
  for (const [formula, constant, a, b] of [
    ["dubois", 7184, 72_500, 42_500],
    ["haycock", 24_265, 39_640, 53_780],
    ["gehanGeorge", 23_500, 42_246, 51_456],
  ]) {
    test(`${formula}: the two weights around every shown half, at five heights`, () => {
      let pairs = 0;
      for (let t = 300; t <= 2100; t += 450) {
        for (let k = 1; k < 1010; k += 2) {
          const half = k / 200;
          const below = Math.floor((half / (constant / 1e6) / (t / 10) ** (a / 1e5)) ** (1e5 / b) * 100);
          for (const w of [below, below + 1]) {
            if (w < 20 || w > 35_000) continue;
            pairs++;
            const above = BigInt(a) * ln(t, 10) + BigInt(b) * ln(w, 100) > 100_000n * ln(k * 1e6, 200 * constant);
            check(sc, w, t, above ? (k + 1) / 2 : (k - 1) / 2, formula);
          }
        }
      }
      assert.ok(pairs > 2000, `${pairs} pairs`);
    });
  }

  test("the examples of the issue, and values just below a half that 9 decimals would lift", () => {
    for (const [def, peso, altura, formula, text] of [
      [imc, 12, 80, undefined, "18,8 kg/m²"], // 18.75
      [sc, 33.3, 92.5, "mosteller", "0,93 m²"], // 0.925
      [imc, 56.99, 186.13, undefined, "16,4 kg/m²"], // 16.44999999986
      [sc, 179.723, 162.13, "mosteller", "2,84 m²"], // 2.8449999995
      [sc, 71.23, 150, "dubois", "1,66 m²"], // 1.66499999992
    ]) {
      const r = run(def, peso, altura, BOTH, formula);
      assert.deepEqual([r.outputs[0].text, r.steps.at(-1).text], [text, text], `${peso} kg, ${altura} cm`);
    }
  });
});
