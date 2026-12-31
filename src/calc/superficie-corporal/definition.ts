// Body surface area by a chosen formula: Mosteller by default (PDL-61), DuBois,
// Haycock or Gehan-George (PDL-172). Boyd is left out: no clinical document or
// textbook found prints a case for it. Limits approved by Filipe with the
// PDL-61 plan; no published source gives them.
import { defineCalculator } from "../contract.ts";
import { exact } from "../exact.ts";

// Weight in kg and height in cm, area in m². The constants are those of the
// Cancer Care Ontario appendix (cco-2012), which prints the four formulas. Only
// Mosteller can give exactly a half, so only it needs `exact` (PDL-221).
const FORMULAS = {
  mosteller: {
    text: "√(altura × peso ÷ 3600)",
    area: (peso: number, altura: number) => exact(Math.sqrt((altura * peso) / 3600), 11),
  },
  dubois: {
    text: "0,007184 × altura^0,725 × peso^0,425",
    area: (peso: number, altura: number) => 0.007184 * altura ** 0.725 * peso ** 0.425,
  },
  haycock: {
    text: "0,024265 × altura^0,3964 × peso^0,5378",
    area: (peso: number, altura: number) => 0.024265 * altura ** 0.3964 * peso ** 0.5378,
  },
  gehanGeorge: {
    text: "0,0235 × altura^0,42246 × peso^0,51456",
    area: (peso: number, altura: number) => 0.0235 * altura ** 0.42246 * peso ** 0.51456,
  },
};

export default defineCalculator({
  id: "superficie-corporal",
  title: "Superfície corporal",
  status: "ativa",
  choices: [
    {
      id: "formula",
      label: "Fórmula",
      options: [
        { id: "mosteller", label: "Mosteller" },
        { id: "dubois", label: "DuBois" },
        { id: "haycock", label: "Haycock" },
        { id: "gehanGeorge", label: "Gehan-George" },
      ],
      initial: "mosteller",
    },
  ],
  fields: [
    { id: "peso", label: "Peso", unit: "kg", hardLimits: { min: 0.2, max: 350 }, plausible: { min: 0.4, max: 200 } },
    { id: "altura", label: "Altura", unit: "cm", hardLimits: { min: 20, max: 250 }, plausible: { min: 30, max: 210 } },
  ],
  outputs: [{ id: "sc", label: "Superfície corporal", unit: "m²", decimals: 2 }],
  references: [
    {
      id: "mosteller-1987",
      citation: "Mosteller RD. Simplified calculation of body-surface area. N Engl J Med. 1987;317(17):1098.",
      url: "https://doi.org/10.1056/NEJM198710223171717",
      consulted: "2026-12-22",
    },
    {
      id: "inca-2024",
      citation:
        "Instituto Nacional de Câncer (INCA). Ações de enfermagem para o controle do câncer: uma proposta de integração ensino-serviço. 4ª ed. rev., atual. e ampl. Rio de Janeiro: INCA; 2024.",
      url: "https://ninho.inca.gov.br/jspui/bitstream/123456789/17181/1/Acoes%20de%20Enfermagem%20-%20Livro%20Eletronico.pdf",
      consulted: "2026-12-22",
    },
    {
      id: "dubois-1916",
      citation:
        "Du Bois D, Du Bois EF. Clinical calorimetry: tenth paper. A formula to estimate the approximate surface area if height and weight be known. Arch Intern Med. 1916;17:863-871.",
      url: "https://zenodo.org/records/1423319",
      consulted: "2026-12-24",
    },
    {
      id: "haycock-1978",
      citation:
        "Haycock GB, Schwartz GJ, Wisotsky DH. Geometric method for measuring body surface area: a height-weight formula validated in infants, children, and adults. J Pediatr. 1978;93(1):62-66 (resumo no PubMed).",
      url: "https://pubmed.ncbi.nlm.nih.gov/650346/",
      consulted: "2026-12-24",
    },
    {
      id: "cco-2012",
      citation:
        "Cancer Care Ontario. Position statement to address use of height and weight in the best equation to calculate body surface area in order to minimize calculation errors. Novembro de 2012 (cópia no Internet Archive).",
      url: "https://web.archive.org/web/20250809081636/https://www.cancercareontario.ca/sites/ccocancercare/files/assets/CCOBodyCalculation.pdf",
      consulted: "2026-12-22",
    },
  ],
  compute: ({ peso, altura }, { formula }) => {
    const { text, area } = FORMULAS[formula];
    const sc = area(peso, altura);
    return {
      values: { sc },
      steps: [{ description: `Superfície corporal = ${text}`, value: sc, unit: "m²", decimals: 2 }],
    };
  },
});
