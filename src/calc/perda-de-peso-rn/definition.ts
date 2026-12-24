// Newborn weight loss (PDL-68): the loss as a percentage of the birth weight,
// and the published threshold for the baby's age. Thresholds chosen by Filipe:
//   - 0 to 4 completed days: NICE NG75 (1.1.2), more than 10%;
//   - 5 completed days or more: SBP 2024 (p. 16), 8% or more. SBP says "entre 8%
//     e 10%" from the fifth day and asks the same careful assessment above 10%.
//     The 2017 SBP document writes the fifth day as 120 hours.
// Below the threshold the result says nothing: a smaller loss does not prove
// the baby is well. The limits are ours, approved with the plan; the age stops
// at 21 days because NICE says most babies are back at birth weight by then.
import { defineCalculator } from "../contract.ts";

/** Kilograms to whole milligrams: the form takes up to 6 decimals, and 3.5 − 3.15 is not exact in kg. */
const toMg = (kg: number) => Math.round(kg * 1e6);

/** The percentage in tenths, rounded half up: the number the result shows. */
const shownTenths = (loss: number, birth: number) => Math.floor((2000 * loss + birth) / (2 * birth));

export default defineCalculator({
  id: "perda-de-peso-rn",
  title: "Perda de peso do recém-nascido",
  status: "ativa",
  fields: [
    {
      id: "nascimento",
      label: "Peso de nascimento",
      unit: "kg",
      hardLimits: { min: 0.5, max: 6.5 },
      plausible: { min: 2.5, max: 4.5 },
      notes: {
        belowPlausible:
          "Abaixo de 2,5 kg, o bebê pode ser prematuro, e a idade gestacional influi na perda de peso (Ministério da Saúde).",
      },
    },
    { id: "atual", label: "Peso atual", unit: "kg", hardLimits: { min: 0.3, max: 6.5 }, plausible: { min: 2, max: 4.5 } },
    {
      id: "idade",
      label: "Idade em dias completos (5 dias = 120 horas)",
      unit: "dias",
      hardLimits: { min: 0, max: 21 },
      plausible: { min: 0, max: 21 },
    },
  ],
  outputs: [{ id: "perda", label: "Perda de peso", unit: "%", decimals: 1 }],
  references: [
    {
      id: "nice-ng75",
      citation:
        "National Institute for Health and Care Excellence (NICE). Faltering growth: recognition and management of faltering growth in children (NG75). Recomendações 1.1.1, 1.1.2 e 1.1.4.",
      url: "https://www.nice.org.uk/guidance/ng75/chapter/recommendations",
      consulted: "2026-12-24",
    },
    {
      id: "sbp-guia-2024",
      citation: "Sociedade Brasileira de Pediatria. Guia Prático de Aleitamento Materno, atualizado. 2024. p. 16.",
      url: "https://www.sbp.com.br/fileadmin/user_upload/24585d-GPRATICO-GuiaPratico_de_AM-Atualizacao.pdf",
      consulted: "2026-12-24",
    },
    {
      id: "sbp-dc-2017",
      citation:
        "Sociedade Brasileira de Pediatria, Departamento Científico de Aleitamento Materno. Uso e abuso de fórmula infantil na maternidade em recém-nascidos sadios a termo. Documento Científico nº 5, agosto de 2017. p. 5.",
      url: "https://www.sbp.com.br/fileadmin/user_upload/Aleitamento_-_UsoAbuso_FI_Maternid_RN_Sadios.pdf",
      consulted: "2026-12-24",
    },
    {
      id: "ms-recem-nascido-2014",
      citation:
        "Ministério da Saúde. Atenção à saúde do recém-nascido: guia para os profissionais de saúde. Volume 1, Cuidados gerais. 2ª ed. atual. Brasília; 2014. p. 89 e 181.",
      url: "https://bvsms.saude.gov.br/bvs/publicacoes/atencao_saude_recem_nascido_v1.pdf",
      consulted: "2026-12-24",
    },
  ],
  refuse: ({ nascimento, atual, idade }) => {
    if (!Number.isInteger(idade)) return { field: "idade", message: "Digite a idade em dias completos, sem decimais." };
    if (toMg(atual) > toMg(nascimento)) {
      return {
        field: "atual",
        message: "O peso atual é maior que o de nascimento: não há perda a calcular. Confira se os valores não estão trocados.",
      };
    }
    return null;
  },
  compute: ({ nascimento, atual, idade }) => {
    const birth = toMg(nascimento);
    const loss = birth - toMg(atual);
    const perda = (loss * 100) / birth;
    // Compared as shown, so the number and the text never disagree.
    const tenths = shownTenths(loss, birth);
    const threshold =
      idade < 5
        ? {
            text: "Limiar da NICE (NG75) nos primeiros dias de vida: perda de mais de 10% do peso de nascimento, para avaliação clínica.",
            reached: tenths > 100,
          }
        : {
            text: "Limiar da SBP (2024) a partir do quinto dia: perda de 8% ou mais do peso de nascimento, para avaliação cuidadosa.",
            reached: tenths >= 80,
          };
    return {
      values: { perda },
      steps: [
        { description: "Diferença = peso de nascimento − peso atual", value: loss / 1e6, unit: "kg", decimals: 3 },
        { description: "Perda de peso = diferença × 100 ÷ peso de nascimento", value: perda, unit: "%", decimals: 2 },
      ],
      notes: [threshold.text, ...(threshold.reached ? ["A perda calculada atinge esse limiar."] : [])],
    };
  },
});
