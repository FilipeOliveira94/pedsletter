// Preterm corrected age (PDL-67): the age counted from the date the baby would
// have completed 40 weeks. It counts days and does not use the shortcut "4 weeks
// = 1 month", which takes off up to 11 days too many (Filipe, Q1).
//   - From dates, months are calendar months.
//   - From an age in months and days the calendar is unknown, so a month is
//     365.25 ÷ 12 = 30.4375 days = 487/16. The math runs in sixteenths of a day,
//     whole numbers, so no floating-point error can turn a month.
// Until what age: the Caderneta da Criança says 2 years, or 3 when born before
// 28 weeks; the AAP says up to 3 years. So past 2 years there is a result with an
// alert (Filipe, Q2), and past 3 years none. The other limits are ours.
import { defineCalculator } from "../contract.ts";
import { addMonths, formatDate, monthsAndDays, parseIsoDate } from "../dates.ts";

const TERM_DAYS = 280;
const MONTH_16THS = 487;
const ALERT_MONTHS = 24;
const MAX_MONTHS = 36;
/** From this gestational age on, the Caderneta stops at 2 years. */
const LATER_PRETERM_DAYS = 28 * 7;

const WHOLE = "Use só números inteiros. Ex.: 28 semanas e 5 dias, não 28,5.";
const TOO_OLD = "A idade corrigida é usada no máximo até 3 anos (36 meses) de idade cronológica.";
const PAST_TWO_YEARS =
  "Mais de 2 anos de idade cronológica: a Caderneta da Criança usa a idade corrigida só até 2 anos, ou até 3 anos para quem nasceu com menos de 28 semanas.";

const count = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;
const monthsText = (months: number, days: number) => `${count(months, "mês", "meses")} e ${count(days, "dia", "dias")}`;
const weeksText = (days: number) => `${count(Math.floor(days / 7), "semana", "semanas")} e ${count(days % 7, "dia", "dias")}`;

interface Values {
  readonly semanas: number;
  readonly diasGestacao: number;
  readonly nascimento: number;
  readonly avaliacao: number;
  readonly meses: number;
  readonly dias: number;
}

const gestation = (v: Values) => v.semanas * 7 + v.diasGestacao;

/** Age since birth and since the 40-week date, in sixteenths of a day. */
function ages(v: Values, modo: "datas" | "idade") {
  const chronological = modo === "datas" ? (v.avaliacao - v.nascimento) * 16 : v.meses * MONTH_16THS + v.dias * 16;
  return { chronological, corrected: chronological - (TERM_DAYS - gestation(v)) * 16 };
}

function olderThan(v: Values, modo: "datas" | "idade", months: number): boolean {
  if (modo === "datas") return v.avaliacao > addMonths(v.nascimento, months);
  return ages(v, modo).chronological > months * MONTH_16THS;
}

export default defineCalculator({
  id: "idade-corrigida",
  title: "Idade corrigida do prematuro",
  status: "ativa",
  choices: [
    {
      id: "modo",
      label: "Calcular a partir de",
      options: [
        { id: "datas", label: "Datas" },
        { id: "idade", label: "Idade em meses e dias" },
      ],
      initial: "datas",
    },
  ],
  fields: [
    {
      id: "semanas",
      label: "Idade gestacional ao nascer",
      unit: "semanas",
      hardLimits: { min: 22, max: 36 },
      plausible: { min: 23, max: 36 },
      notes: { aboveMax: "A idade corrigida é só para quem nasceu antes de 37 semanas. Digite semanas completas e use o campo de dias." },
    },
    {
      id: "diasGestacao",
      label: "Dias além das semanas (0 a 6)",
      unit: "dias",
      hardLimits: { min: 0, max: 6 },
      plausible: { min: 0, max: 6 },
    },
    {
      id: "nascimento",
      label: "Nascimento",
      unit: "data",
      when: { choice: "modo", option: "datas" },
      hardLimits: { min: parseIsoDate("2000-01-01")!, max: parseIsoDate("2099-12-31")! },
      plausible: { min: parseIsoDate("2000-01-01")!, max: parseIsoDate("2099-12-31")! },
    },
    {
      id: "avaliacao",
      label: "Avaliação",
      unit: "data",
      when: { choice: "modo", option: "datas" },
      startsToday: true,
      hardLimits: { min: parseIsoDate("2000-01-01")!, max: parseIsoDate("2099-12-31")! },
      plausible: { min: parseIsoDate("2000-01-01")!, max: parseIsoDate("2099-12-31")! },
    },
    {
      id: "meses",
      label: "Idade cronológica",
      unit: "meses",
      when: { choice: "modo", option: "idade" },
      hardLimits: { min: 0, max: MAX_MONTHS },
      plausible: { min: 0, max: MAX_MONTHS },
      notes: { aboveMax: TOO_OLD },
    },
    {
      id: "dias",
      // Short: a second line would push the button off a phone's first screen.
      label: "Dias a mais",
      unit: "dias",
      when: { choice: "modo", option: "idade" },
      // Up to 180 for a baby known by days of life, with 0 months (refuse).
      hardLimits: { min: 0, max: 180 },
      plausible: { min: 0, max: 180 },
    },
  ],
  outputs: [{ id: "idadeCorrigida", label: "Idade corrigida (meses completos)", unit: "meses", decimals: 0 }],
  references: [
    {
      id: "caderneta-2025",
      citation: "Ministério da Saúde. Caderneta da Criança: menina, passaporte da cidadania. 7ª ed. rev. Brasília; 2025. p. 90.",
      url: "https://bvsms.saude.gov.br/bvs/publicacoes/caderneta_crianca_menina_passaporte_cidadania_7edrev.pdf",
      consulted: "2026-12-24",
    },
    {
      id: "aap-2004",
      citation:
        "American Academy of Pediatrics (AAP), Committee on Fetus and Newborn. Age terminology during the perinatal period. Pediatrics. 2004;114(5):1362-1364 (cópia no Internet Archive).",
      url: "https://web.archive.org/web/20180609043856/http://pediatrics.aappublications.org/content/pediatrics/114/5/1362.full.pdf",
      consulted: "2026-12-24",
    },
    {
      id: "rcpch-0-4",
      citation: "Royal College of Paediatrics and Child Health (RCPCH). UK-WHO growth chart 0-4 years. 2009. Gestational correction.",
      url: "https://www.rcpch.ac.uk/sites/default/files/Boys_0-4_years_growth_chart.pdf",
      consulted: "2026-12-24",
    },
    {
      id: "rcpch-nicm",
      citation:
        "Royal College of Paediatrics and Child Health (RCPCH). Neonatal and Infant Close Monitoring Growth Chart (NICM). Fact Sheet 7.",
      url: "https://www.rcpch.ac.uk/sites/default/files/Plotting_neonatal_and_infant_close_monitoring.pdf",
      consulted: "2026-12-24",
    },
    {
      id: "cps-2022",
      citation:
        "Canadian Paediatric Society. Follow-up care of the extremely preterm infant after discharge from the neonatal intensive care unit. Paediatr Child Health. 2022;27(6):359-364.",
      url: "https://cps.ca/documents/position/follow-up-care",
      consulted: "2026-12-24",
    },
  ],
  refuse: (v, { modo }) => {
    // Without this, "28,3" (28 weeks and 3 days) would count as 28 weeks and 2 days.
    const whole = (["semanas", "diasGestacao", "meses", "dias"] as const).filter((id) => !Number.isNaN(v[id]) && !Number.isInteger(v[id]));
    if (whole.length > 0) return whole.map((field) => ({ field, message: WHOLE }));

    const last = modo === "datas" ? "avaliacao" : "dias";
    if (modo === "datas" && v.avaliacao < v.nascimento) return { field: last, message: "A avaliação está antes do nascimento." };
    if (modo === "idade" && v.meses > 0 && v.dias > 30) {
      return { field: last, message: "Com meses, use de 0 a 30 dias. Se só souber os dias de vida, deixe 0 em meses." };
    }
    if (olderThan(v, modo, MAX_MONTHS)) return { field: last, message: TOO_OLD };
    const { chronological, corrected } = ages(v, modo);
    if (corrected < 0) {
      const postmenstrual = gestation(v) + Math.floor(chronological / 16);
      const about = modo === "idade" && v.meses > 0 ? "cerca de " : "";
      return { field: last, message: `Ainda não completou 40 semanas. Idade pós-menstrual: ${about}${weeksText(postmenstrual)}.` };
    }
    return null;
  },
  compute: (v, { modo }) => {
    const missing = TERM_DAYS - gestation(v);
    const { chronological, corrected } = ages(v, modo);
    const first = {
      description: `Faltaram para 40 semanas = 280 dias − ${gestation(v)} dias de gestação`,
      value: missing,
      unit: "dias" as const,
      decimals: 0,
    };
    const alerts = gestation(v) >= LATER_PRETERM_DAYS && olderThan(v, modo, ALERT_MONTHS) ? [PAST_TWO_YEARS] : [];

    if (modo === "datas") {
      const term = v.nascimento + missing;
      const { months, days } = monthsAndDays(term, v.avaliacao);
      return {
        values: { idadeCorrigida: months },
        steps: [
          first,
          { description: `Data em que completaria 40 semanas = nascimento + ${count(missing, "dia", "dias")}`, value: term, unit: "data", decimals: 0 },
          { description: "Dessa data até a avaliação", value: v.avaliacao - term, unit: "dias", decimals: 0 },
          { description: "Meses completos no calendário", value: months, unit: "meses", decimals: 0 },
        ],
        notes: [`${monthsText(months, days)}, contados de ${formatDate(term)}, quando completaria 40 semanas.`, ...alerts],
      };
    }
    const months = Math.floor(corrected / MONTH_16THS);
    const days = Math.floor((corrected % MONTH_16THS) / 16);
    return {
      values: { idadeCorrigida: months },
      steps: [
        first,
        { description: "Idade cronológica = meses × 30,4375 + dias", value: chronological / 16, unit: "dias", decimals: 1 },
        { description: "Idade corrigida = idade cronológica − dias que faltaram", value: corrected / 16, unit: "dias", decimals: 1 },
        { description: "Meses completos = parte inteira de dias ÷ 30,4375", value: months, unit: "meses", decimals: 0 },
      ],
      notes: [`Cerca de ${monthsText(months, days)}. Com as datas, a conta é exata.`, ...alerts],
    };
  },
});
