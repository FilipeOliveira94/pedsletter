// Estimated GFR by the 2009 "bedside" Schwartz formula (PDL-70): 0.413 × height
// (cm) ÷ serum creatinine (mg/dL), from children of 1 to 16 years, with an
// enzymatic creatinine traceable to IDMS. Not the 1976 formula, whose constants
// are for the Jaffe method. Limits approved by Filipe:
//   - creatinine 0.1 to 8.7 mg/dL: 0.1 mg/dL is 8.84 µmol/L (8,8 on a report),
//     so any accepted value typed in µmol/L is above the maximum and never
//     computes. Keep hardLimits.max below 88.4 × hardLimits.min, rounded;
//   - above 1.8 mg/dL, the 75th percentile of the study's children, it asks
//     first; that also catches a tenfold slip (0,5 typed as 5);
//   - height below 82 cm may be a baby under 1 year, and below 60 cm a newborn:
//     the WHO 99th percentiles are 81.3 cm at 1 year and 58.9 cm at 28 days (boys);
//   - 0.2 mg/dL, 190 and 210 cm are ours, with no published source.
import { defineCalculator } from "../contract.ts";
import { formatEcho, formatNumber } from "../runtime.ts";

const K = 0.413;
/** The GFR range, in mL/min/1.73 m², in which the 2009 authors call the formula useful. */
const USEFUL = { min: 15, max: 75 };

/**
 * Drops floating-point error, which could round a shown half the wrong way. 11
 * decimals, because inputs of 6 decimals can give a true 14.4999999995.
 */
const exact = (value: number) => Math.round(value * 1e11) / 1e11;

export default defineCalculator({
  id: "tfg-schwartz",
  title: "TFG estimada (Schwartz, 1 a 16 anos)",
  status: "ativa",
  fields: [
    {
      id: "altura",
      label: "Altura",
      unit: "cm",
      hardLimits: { min: 60, max: 210 },
      plausible: { min: 82, max: 190 },
      notes: {
        belowMin: "Digite a altura em centímetros (1,35 m = 135 cm). A fórmula não vale para menores de 1 ano.",
        belowPlausible: "Com esta altura, a criança pode ter menos de 1 ano. A fórmula não vale para menores de 1 ano.",
      },
    },
    {
      id: "creatinina",
      label: "Creatinina sérica (rastreável a IDMS)",
      unit: "mg/dL",
      hardLimits: { min: 0.1, max: 8.7 },
      plausible: { min: 0.2, max: 1.8 },
      notes: { aboveMax: "Se o laudo está em µmol/L, divida o valor por 88,4 para ter mg/dL." },
    },
  ],
  outputs: [{ id: "tfg", label: "TFG estimada", unit: "mL/min/1,73 m²", decimals: 0 }],
  references: [
    {
      id: "schwartz-2009",
      citation:
        "Schwartz GJ, Muñoz A, Schneider MF, et al. New equations to estimate GFR in children with CKD. J Am Soc Nephrol. 2009;20(3):629-637.",
      url: "https://pmc.ncbi.nlm.nih.gov/articles/PMC2653687/",
      consulted: "2026-12-24",
    },
    {
      id: "sbp-drc-2020",
      citation:
        "Sociedade Brasileira de Pediatria (SBP), Departamento Científico de Nefrologia. Doença renal crônica em pediatria: diagnóstico e prevenção. Documento Científico nº 4, maio de 2020. Quadro 1.",
      url: "https://www.sbp.com.br/fileadmin/user_upload/22484c-DC_-_DoenRenal_Cronica-_Diag_e_Prevencao.pdf",
      consulted: "2026-12-24",
    },
    {
      id: "kdigo-2024",
      citation:
        "Kidney Disease: Improving Global Outcomes (KDIGO). KDIGO 2024 clinical practice guideline for the evaluation and management of chronic kidney disease. Kidney Int. 2024;105(4S):S117-S314.",
      url: "https://kdigo.org/wp-content/uploads/2024/03/KDIGO-2024-CKD-Guideline.pdf",
      consulted: "2026-12-24",
    },
    {
      id: "niddk-criancas",
      citation:
        "National Institute of Diabetes and Digestive and Kidney Diseases (NIDDK). eGFR equations for children, adolescents, and young adults. Revisão de maio de 2025.",
      url: "https://www.niddk.nih.gov/research-funding/research-programs/kidney-clinical-research-epidemiology/laboratory/glomerular-filtration-rate-equations/children-adolescents-young-adults",
      consulted: "2026-12-24",
    },
    {
      id: "oms-estatura-idade",
      citation:
        "Organização Mundial da Saúde (OMS). Child growth standards: length/height-for-age, tabelas de percentis por dia de vida.",
      url: "https://www.who.int/tools/child-growth-standards/standards/length-height-for-age",
      consulted: "2026-12-24",
    },
  ],
  compute: ({ altura, creatinina }) => {
    const tfg = exact((K * altura) / creatinina);
    // The number shown decides, so a result shown as 75 never reads as above 75.
    const shown = Number(formatNumber(tfg, 0));
    return {
      values: { tfg },
      steps: [
        {
          description: `TFG estimada = 0,413 × ${formatEcho(altura, "cm")} ÷ ${formatEcho(creatinina, "mg/dL")}`,
          value: tfg,
          unit: "mL/min/1,73 m²",
          decimals: 0,
        },
      ],
      notes:
        shown < USEFUL.min || shown > USEFUL.max
          ? ["Os autores consideram a fórmula útil de 15 a 75 mL/min/1,73 m². Este resultado está fora dessa faixa."]
          : [],
    };
  },
});
