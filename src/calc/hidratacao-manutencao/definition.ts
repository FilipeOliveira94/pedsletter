// Maintenance fluids by Holliday-Segar (PDL-58): 100 mL/kg a day for the first
// 10 kg, 50 for the next 10 and 20 above 20 kg. The hour is the day ÷ 24, not
// the 4-2-1 shortcut (Filipe), so the two numbers shown always agree.
// Limits approved by Filipe; they are ours, derived from published numbers:
//   - 45 and 70 kg are where the formula reaches the 2,000 and 2,500 mL that
//     NICE NG29 says females and males rarely exceed in 24 hours;
//   - below 6 kg a baby may still be a newborn: the WHO 99th percentile of
//     weight at 28 days is 5.91 kg (boys) and 5.60 kg (girls);
//   - 3 kg is the lowest weight the issue asks for.
import { defineCalculator } from "../contract.ts";
import { formatEcho } from "../runtime.ts";

const NEWBORN = "Esta fórmula não vale para recém-nascidos (até 28 dias) nem para prematuros.";

/** Weight above `from`, up to `to`, at `rate` mL/kg a day. */
const BANDS = [
  { label: "Primeiros 10 kg", from: 0, to: 10, rate: 100 },
  { label: "De 10 a 20 kg", from: 10, to: 20, rate: 50 },
  { label: "Acima de 20 kg", from: 20, to: Infinity, rate: 20 },
];

/**
 * Drops floating-point error (10.09 − 10 = 0.0899…), which would round a shown
 * half the wrong way. The form takes up to 6 decimals, so 9 lose nothing.
 */
const exact = (value: number) => Math.round(value * 1e9) / 1e9;

export default defineCalculator({
  id: "hidratacao-manutencao",
  title: "Hidratação de manutenção (Holliday-Segar)",
  status: "ativa",
  fields: [
    {
      id: "peso",
      label: "Peso",
      unit: "kg",
      hardLimits: { min: 3, max: 70 },
      plausible: { min: 6, max: 45 },
      notes: {
        belowMin: NEWBORN,
        belowPlausible: `${NEWBORN} Confirme só se não for o caso.`,
        abovePlausible:
          "Acima de 45 kg, a fórmula passa de 2000 mL por dia, volume de que pacientes do sexo feminino raramente precisam (NICE).",
        aboveMax:
          "Acima de 70 kg, a fórmula passa de 2500 mL por dia, volume de que pacientes do sexo masculino raramente precisam (NICE).",
      },
    },
  ],
  outputs: [
    { id: "dia", label: "Volume estimado por dia", unit: "mL/dia", decimals: 0 },
    { id: "hora", label: "Volume estimado por hora", unit: "mL/h", decimals: 0 },
  ],
  references: [
    {
      id: "holliday-segar-1957",
      citation:
        "Holliday MA, Segar WE. The maintenance need for water in parenteral fluid therapy. Pediatrics. 1957;19(5):823-832 (registro no PubMed).",
      url: "https://pubmed.ncbi.nlm.nih.gov/13431307/",
      consulted: "2026-12-24",
    },
    {
      id: "nice-ng29",
      citation:
        "National Institute for Health and Care Excellence (NICE). Intravenous fluid therapy in children and young people in hospital (NG29). Recomendações 1.4.1, 1.4.2, 1.4.9 e 1.5.1.",
      url: "https://www.nice.org.uk/guidance/ng29/chapter/recommendations",
      consulted: "2026-12-24",
    },
    {
      id: "sepho-2018",
      citation:
        "Sociedad Española de Pediatría Hospitalaria (SEPHO). Fluidoterapia de mantenimiento en el niño hospitalizado. Junho de 2018.",
      url: "https://sepih.es/wp-content/uploads/Protocolo-SEPHO-Fluidoterapia-mantenimiento-en-el-nino-hospitalizado-2.pdf",
      consulted: "2026-12-24",
    },
    {
      id: "oms-peso-idade",
      citation:
        "Organização Mundial da Saúde (OMS). Child growth standards: weight-for-age, tabelas de percentis por dia de vida.",
      url: "https://www.who.int/tools/child-growth-standards/standards/weight-for-age",
      consulted: "2026-12-24",
    },
  ],
  compute: ({ peso }) => {
    const bands = BANDS.filter((b) => b.from === 0 || peso > b.from).map((b) => {
      const kg = exact(Math.min(peso, b.to) - b.from);
      return { ...b, kg, volume: exact(kg * b.rate) };
    });
    const dia = exact(bands.reduce((sum, b) => sum + b.volume, 0));
    const hora = exact(dia / 24);
    return {
      values: { dia, hora },
      steps: [
        ...bands.map((b) => ({
          description: `${b.label} = ${formatEcho(b.kg, "kg")} × ${b.rate}`,
          value: b.volume,
          unit: "mL/dia" as const,
          decimals: 0,
        })),
        { description: "Volume por dia = soma das faixas", value: dia, unit: "mL/dia", decimals: 0 },
        { description: "Volume por hora = volume por dia ÷ 24", value: hora, unit: "mL/h", decimals: 1 },
      ],
    };
  },
});
