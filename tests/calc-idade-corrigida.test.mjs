// Unit tests of the preterm corrected age calculator (PDL-67), run by `make
// test`. The published cases in completed months run in calc-cases.test.mjs.
// Here are the published examples in another form (days, postmenstrual age, due
// date), and then tests derived from the rule, which no source prints. Every
// value goes through evaluate(), as on the page.
import assert from "node:assert/strict";
import { describe, test } from "node:test";
import { addMonths, isoDate, monthsAndDays, parseIsoDate } from "../src/calc/dates.ts";
import def from "../src/calc/idade-corrigida/definition.ts";
import { evaluate } from "../src/calc/runtime.ts";

const ALL = new Set(def.fields.map((f) => f.id));
const D = (d) => (typeof d === "string" ? parseIsoDate(d) : d);
const byAge = (semanas, diasGestacao, meses, dias, confirmed = ALL) =>
  evaluate(def, { semanas, diasGestacao, meses, dias }, confirmed, { modo: "idade" });
const byDates = (semanas, diasGestacao, nascimento, avaliacao, confirmed = ALL) =>
  evaluate(def, { semanas, diasGestacao, nascimento: D(nascimento), avaliacao: D(avaliacao) }, confirmed, { modo: "datas" });
const months = (r) => {
  assert.equal(r.kind, "result", JSON.stringify(r));
  return r.outputs[0].value;
};
/** The corrected age in days: the third line of the math, in both modes. */
const correctedDays = (r) => {
  assert.equal(r.kind, "result", JSON.stringify(r));
  return r.steps[2].value;
};
const refusal = (r) => {
  assert.equal(r.kind, "invalid", JSON.stringify(r));
  return r.errors.map((e) => [e.field, e.reason === "refused" ? e.message : e.reason]);
};
const alerts = (r) => {
  assert.equal(r.kind, "result", JSON.stringify(r));
  return r.notes.slice(1);
};

const TOO_OLD = "A idade corrigida é usada no máximo até 3 anos (36 meses) de idade cronológica.";
const PAST_TWO_YEARS = /^Mais de 2 anos de idade cronológica: a Caderneta da Criança usa a idade corrigida só até 2 anos, ou até 3 anos/;
const WHOLE = "Use só números inteiros. Ex.: 28 semanas e 5 dias, não 28,5.";

describe("published examples that do not print completed months", () => {
  test("in days: trial protocol NCT04126031, amendment 1 (June 2019), Appendix 2", () => {
    // https://cdn.clinicaltrials.gov/large-docs/31/NCT04126031/Prot_000.pdf
    for (const [semanas, diasGestacao, age, corrected] of [[26, 0, 133, 35], [28, 3, 169, 88], [35, 0, 124, 89]]) {
      assert.equal(correctedDays(byAge(semanas, diasGestacao, 0, age)), corrected);
      assert.equal(correctedDays(byDates(semanas, diasGestacao, "2026-01-01", D("2026-01-01") + age)), corrected);
    }
  });

  test("postmenstrual age: AAP (2004), p. 1362, 33 weeks 1 day at 10 weeks 5 days is 43 weeks 6 days", () => {
    assert.equal(correctedDays(byAge(33, 1, 0, 10 * 7 + 5)) + 280, 43 * 7 + 6);
  });

  test("postmenstrual age before 40 weeks: Pregnancy, Birth and Baby (Australia), 32 weeks at 3 weeks is 35 weeks", () => {
    // https://www.pregnancybirthbaby.org.au/babies/premature-baby/corrected-gestational-age-for-premature-babies
    const text = "Ainda não completou 40 semanas. Idade pós-menstrual: 35 semanas e 0 dias.";
    assert.deepEqual(refusal(byAge(32, 0, 0, 21)), [["dias", text]]);
    assert.deepEqual(refusal(byDates(32, 0, "2026-08-01", "2026-08-22")), [["avaliacao", text]]);
  });

  test("from a printed due date: the gestational age typed here is derived from it, the result is published", () => {
    // University of Washington, https://depts.washington.edu/growing/Assess/Grca.htm:
    // due 1 March, born 1 January, on 1 June 3 months. 59 days early is 31w4d.
    assert.equal(months(byDates(31, 4, "2026-01-01", "2026-06-01")), 3);
    // RCPCH Fact Sheet 7: due 24/11/09, corrected age of 6 months on 24/5/10, 7 months on 24/6.
    const born = D("2009-11-24") - (280 - 30 * 7);
    assert.equal(months(byDates(30, 0, born, "2010-05-23")), 5);
    assert.equal(months(byDates(30, 0, born, "2010-05-24")), 6);
    assert.equal(months(byDates(30, 0, born, "2010-06-24")), 7);
  });

  test("SBP's example (1 August to 1 November, 32 weeks) gives 1 month in any year and also as 3 months", () => {
    for (let y = 2020; y <= 2030; y += 1) assert.equal(months(byDates(32, 0, `${y}-08-01`, `${y}-11-01`)), 1);
    assert.equal(months(byAge(32, 0, 3, 0)), 1);
  });
});

describe("derived from the rule, not published", () => {
  test("it counts days: 28 weeks at 11 months 25 days is 9 months, where 4 weeks = 1 month gives 8", () => {
    assert.equal(months(byAge(28, 0, 11, 25)), 9);
    // The same baby on the calendar: born 1 January, 40 weeks on 26 March.
    assert.equal(months(byDates(28, 0, "2026-01-01", "2026-12-26")), 9);
    assert.equal(months(byDates(28, 0, "2026-01-01", "2026-12-25")), 8);
  });

  test("the result, the line under it and the math, from dates", () => {
    const r = byDates(32, 0, "2026-08-01", "2026-11-01");
    assert.deepEqual(r.outputs.map((o) => [o.label, o.text]), [["Idade corrigida (meses completos)", "1 mês"]]);
    assert.deepEqual(r.notes, ["1 mês e 6 dias, contados de 26/09/2026, quando completaria 40 semanas."]);
    assert.deepEqual(r.inputs.map((i) => `${i.label}: ${i.text}`), [
      "Idade gestacional ao nascer: 32 semanas",
      "Dias além das semanas (0 a 6): 0 dias",
      "Nascimento: 01/08/2026",
      "Avaliação: 01/11/2026",
    ]);
    assert.deepEqual(r.steps.map((s) => `${s.description}: ${s.text}`), [
      "Faltaram para 40 semanas = 280 dias − 224 dias de gestação: 56 dias",
      "Data em que completaria 40 semanas = nascimento + 56 dias: 26/09/2026",
      "Dessa data até a avaliação: 36 dias",
      "Meses completos no calendário: 1 mês",
    ]);
  });

  test("the result, the line under it and the math, from an age", () => {
    const r = byAge(30, 2, 7, 1);
    assert.deepEqual(r.outputs.map((o) => o.text), ["4 meses"]);
    // 7 × 30.4375 + 1 = 214.0625; − 68 = 146.0625; − 4 × 30.4375 = 24.3125, rounded down.
    assert.deepEqual(r.notes, ["Cerca de 4 meses e 24 dias. Com as datas, a conta é exata."]);
    assert.deepEqual(r.inputs.map((i) => i.text), ["30 semanas", "2 dias", "7 meses", "1 dia"]);
    assert.deepEqual(r.steps.map((s) => `${s.description}: ${s.text}`), [
      "Faltaram para 40 semanas = 280 dias − 212 dias de gestação: 68 dias",
      "Idade cronológica = meses × 30,4375 + dias: 214,1 dias",
      "Idade corrigida = idade cronológica − dias que faltaram: 146,1 dias",
      "Meses completos = parte inteira de dias ÷ 30,4375: 4 meses",
    ]);
  });

  test("a month turns on its day", () => {
    // Born at 36w6d on 1 January 2026: 40 weeks on 23 January.
    for (const [date, m, d] of [["2026-02-22", 0, 30], ["2026-02-23", 1, 0], ["2026-03-22", 1, 27], ["2026-03-23", 2, 0]]) {
      const r = byDates(36, 6, "2026-01-01", date);
      assert.equal(months(r), m, date);
      assert.match(r.notes[0], new RegExp(`^${m} (mês|meses) e ${d} dias?,`), date);
    }
    // 30.4375 days: 0 months at 30 days, 1 at 31.
    assert.equal(months(byAge(36, 0, 0, 28 + 30)), 0);
    assert.equal(months(byAge(36, 0, 0, 28 + 31)), 1);
  });

  test("at exactly 40 weeks the corrected age is 0 months; the day before, only the postmenstrual age", () => {
    const eve = "Ainda não completou 40 semanas. Idade pós-menstrual: 39 semanas e 6 dias.";
    assert.equal(byDates(32, 0, "2026-08-01", "2026-09-26").outputs[0].text, "0 meses");
    assert.deepEqual(refusal(byDates(32, 0, "2026-08-01", "2026-09-25")), [["avaliacao", eve]]);
    assert.equal(months(byAge(32, 0, 0, 56)), 0);
    assert.deepEqual(refusal(byAge(32, 0, 0, 55)), [["dias", eve]]);
    // Approximate when months are given: 1 month is 30.4375 days, so 224 + 30 = 254 days.
    assert.deepEqual(refusal(byAge(32, 0, 1, 0)), [["dias", "Ainda não completou 40 semanas. Idade pós-menstrual: cerca de 36 semanas e 2 dias."]]);
  });

  test("gestational age: no result under 22 or from 37 weeks on; 22 weeks asks first", () => {
    assert.deepEqual(refusal(byAge(21, 6, 12, 0)), [["semanas", "belowMin"]]);
    assert.deepEqual(refusal(byAge(37, 0, 12, 0)), [["semanas", "aboveMax"]]);
    assert.equal(byAge(22, 0, 12, 0, new Set()).kind, "confirm");
    assert.equal(byAge(22, 0, 12, 0).kind, "result");
    assert.equal(byAge(23, 0, 12, 0, new Set()).kind, "result");
    assert.equal(byAge(36, 6, 12, 0, new Set()).kind, "result");
    assert.match(def.fields[0].notes.aboveMax, /antes de 37 semanas/);
    assert.deepEqual(refusal(byAge(30, 7, 12, 0)), [["diasGestacao", "aboveMax"]]);
    assert.deepEqual(refusal(byAge(30, -1, 12, 0)), [["diasGestacao", "belowMin"]]);
  });

  test("a value that is not whole is refused in its own field, before any confirmation", () => {
    for (const v of [28.5, 28.3, 22.5]) assert.deepEqual(refusal(byAge(v, 0, 12, 0, new Set())), [["semanas", WHOLE]], String(v));
    assert.deepEqual(refusal(byAge(28, 0.5, 6.5, 1.5)), [["diasGestacao", WHOLE], ["meses", WHOLE], ["dias", WHOLE]]);
    assert.deepEqual(refusal(byDates(28.3, 0, "2026-01-01", "2026-12-01")), [["semanas", WHOLE]]);
  });

  test("days: up to 30 with months, up to 180 alone", () => {
    const text = "Com meses, use de 0 a 30 dias. Se só souber os dias de vida, deixe 0 em meses.";
    assert.equal(byAge(32, 0, 4, 30).kind, "result");
    assert.deepEqual(refusal(byAge(32, 0, 4, 31)), [["dias", text]]);
    assert.deepEqual(refusal(byAge(32, 0, 1, 180)), [["dias", text]]);
    assert.equal(byAge(32, 0, 0, 180).kind, "result");
    assert.deepEqual(refusal(byAge(32, 0, 0, 181)), [["dias", "aboveMax"]]);
  });

  test("the 2-year alert starts the day after 24 months, from 28 weeks 0 days on", () => {
    assert.deepEqual(alerts(byAge(28, 0, 24, 0)), []);
    for (const r of [byAge(28, 0, 24, 1), byAge(32, 0, 30, 0), byAge(36, 6, 36, 0)]) {
      assert.equal(alerts(r).length, 1);
      assert.match(alerts(r)[0], PAST_TWO_YEARS);
    }
    assert.deepEqual(alerts(byAge(27, 6, 24, 1)), []);
    assert.deepEqual(alerts(byAge(27, 6, 36, 0)), []);
    assert.deepEqual(alerts(byDates(28, 0, "2024-05-10", "2026-05-10")), []);
    assert.match(alerts(byDates(28, 0, "2024-05-10", "2026-05-11"))[0], PAST_TWO_YEARS);
    assert.deepEqual(alerts(byDates(27, 6, "2024-05-10", "2026-05-11")), []);
  });

  test("past 36 months there is no result", () => {
    assert.equal(byAge(27, 0, 36, 0).kind, "result");
    assert.deepEqual(refusal(byAge(27, 0, 36, 1)), [["dias", TOO_OLD]]);
    assert.deepEqual(refusal(byAge(27, 0, 37, 0)), [["meses", "aboveMax"]]);
    assert.equal(def.fields.find((f) => f.id === "meses").notes.aboveMax, TOO_OLD);
    assert.equal(byDates(27, 0, "2023-05-10", "2026-05-10").kind, "result");
    assert.deepEqual(refusal(byDates(27, 0, "2023-05-10", "2026-05-11")), [["avaliacao", TOO_OLD]]);
  });

  test("an assessment before birth is refused; dates outside 2000 to 2099 too", () => {
    assert.deepEqual(refusal(byDates(32, 0, "2026-08-02", "2026-08-01")), [["avaliacao", "A avaliação está antes do nascimento."]]);
    assert.deepEqual(refusal(byDates(32, 0, "1999-12-31", "2026-08-01")), [["nascimento", "belowMin"]]);
    assert.deepEqual(refusal(byDates(32, 0, "2026-08-01", "2100-01-01")), [["avaliacao", "aboveMax"]]);
  });

  test("the fields of the other option are neither needed nor used", () => {
    const values = { semanas: 32, diasGestacao: 0, meses: 4, dias: 0 };
    const r = evaluate(def, { ...values, nascimento: D("2020-01-01"), avaliacao: D("1980-01-01") }, ALL, { modo: "idade" });
    assert.deepEqual(r, evaluate(def, values, ALL, { modo: "idade" }));
    assert.deepEqual(refusal(evaluate(def, values, ALL, { modo: "datas" })), [["nascimento", "missing"], ["avaliacao", "missing"]]);
    assert.deepEqual(refusal(evaluate(def, values, ALL)), [["modo", "missing"]]);
  });

  test("an age in months and days stays within 3 days and 1 month of the calendar", () => {
    let compared = 0;
    let differ = 0;
    // 37 days apart: births in every month and on most days of the month, leap year included.
    for (let birth = D("2023-01-01"); birth < D("2027-01-01"); birth += 37) {
      for (let gestation = 22 * 7; gestation <= 36 * 7 + 6; gestation += 13) {
        const term = birth + 280 - gestation;
        for (let on = term + 4; on <= addMonths(birth, 36); on += 29) {
          const age = monthsAndDays(birth, on);
          const [w, d] = [Math.floor(gestation / 7), gestation % 7];
          const what = `${w}w${d}d, ${isoDate(birth)} to ${isoDate(on)}`;
          const exact = byDates(w, d, birth, on);
          const approximate = byAge(w, d, age.months, age.days);
          assert.equal(correctedDays(exact), on - term, what);
          assert.ok(Math.abs(correctedDays(approximate) - (on - term)) < 3, what);
          const gap = Math.abs(months(exact) - months(approximate));
          assert.ok(gap <= 1, what);
          compared += 1;
          differ += gap;
        }
      }
    }
    // The page says a month may differ near its turn; it must stay rare.
    assert.ok(compared > 8_000 && differ / compared < 0.05, `${differ} of ${compared}`);
  });
});
