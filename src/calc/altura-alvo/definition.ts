// Mid-parental target height (PDL-69), as the SBP prints it (Manual de
// Orientação nº 64, 2023, p. 9): the parents' mean height with 13 cm added for
// a boy or taken off for a girl, ± 5 cm. Filipe chose SBP's range; other
// sources use ± 8.5 or ± 10 cm, which the page's limitations say.
// The child's sex starts unselected: the wrong one moves the target by 13 cm
// and still looks plausible.
// Limits approved by Filipe:
//   - usual: the WHO 2007 heights at 19 years from −3 to +3 SD, in whole cm
//     (men 154.6 to 198.4, women 143.5 to 182.8);
//   - accepted: 100 to 250 cm, ours, with no published source. The lower one
//     stops a height typed in metres.
import { defineCalculator } from "../contract.ts";
import { formatEcho } from "../runtime.ts";

/** Added to the sum of the parents' heights, in cm. */
const ADJUSTMENT = { menino: 13, menina: -13 };
/** SBP's range on each side of the target, in cm. */
const RANGE = 5;
const hardLimits = { min: 100, max: 250 };

/**
 * Drops floating-point error, which would round a shown half the wrong way
 * ((150.07 + 152.23 + 13) ÷ 2 = 157.6499…). The form takes up to 6 decimals,
 * so 9 lose nothing.
 */
const exact = (value: number) => Math.round(value * 1e9) / 1e9;

export default defineCalculator({
  id: "altura-alvo",
  title: "Altura-alvo",
  status: "ativa",
  choices: [
    {
      id: "sexo",
      label: "Sexo da criança",
      options: [
        { id: "menino", label: "Menino" },
        { id: "menina", label: "Menina" },
      ],
    },
  ],
  fields: [
    {
      id: "pai",
      label: "Altura do pai",
      unit: "cm",
      hardLimits,
      plausible: { min: 155, max: 198 },
      notes: {
        belowMin: "Digite a altura do pai em centímetros, por exemplo 175.",
        belowPlausible: "A estimativa é menos confiável quando o pai é muito baixo.",
        abovePlausible: "A estimativa é menos confiável quando o pai é muito alto.",
      },
    },
    {
      id: "mae",
      label: "Altura da mãe",
      unit: "cm",
      hardLimits,
      plausible: { min: 144, max: 183 },
      notes: {
        belowMin: "Digite a altura da mãe em centímetros, por exemplo 165.",
        belowPlausible: "A estimativa é menos confiável quando a mãe é muito baixa.",
        abovePlausible: "A estimativa é menos confiável quando a mãe é muito alta.",
      },
    },
  ],
  outputs: [
    { id: "alvo", label: "Altura-alvo", unit: "cm", decimals: 1 },
    { id: "inferior", label: "Limite inferior (− 5 cm)", unit: "cm", decimals: 1 },
    { id: "superior", label: "Limite superior (+ 5 cm)", unit: "cm", decimals: 1 },
  ],
  references: [
    {
      id: "sbp-2023",
      citation:
        "Sociedade Brasileira de Pediatria (SBP), Departamento Científico de Endocrinologia. Avaliação do crescimento: o quê o pediatra precisa saber. Manual de Orientação nº 64, 8 de maio de 2023.",
      url: "https://www.sbp.com.br/fileadmin/user_upload/24038c-ManOrient_-_AvalCrescim_o_que_PediatraPrecisaSaber.pdf",
      consulted: "2026-12-24",
    },
    {
      id: "msd-altura-alvo",
      citation: "Manual MSD. Height Potential: A Child's Target Height Based on Midparental Height (calculadora).",
      url: "https://www.msdmanuals.com/medical-calculators/HeightPotential.htm",
      consulted: "2026-12-24",
    },
    {
      id: "aap-eqipp",
      citation: "American Academy of Pediatrics (AAP). EQIPP, Clinical Guide: Mid-parental Height.",
      url: "https://eqipp.aap.org/courses/growth2/mn/clinical-guide/popups/mid-parental-height",
      consulted: "2026-12-24",
    },
    {
      id: "zeevi-2024",
      citation:
        "Zeevi D, Ben Yehuda A, Nathan D, Zangen D, Kruglyak L. Accurate Prediction of Children's Target Height from Their Mid-Parental Height. Children (Basel). 2024;11(8):916.",
      url: "https://doi.org/10.3390/children11080916",
      consulted: "2026-12-24",
    },
    {
      id: "oms-2007-meninos",
      citation: "Organização Mundial da Saúde (OMS). Growth reference 5-19 years: height-for-age, meninos, escores z.",
      url: "https://cdn.who.int/media/docs/default-source/child-growth/growth-reference-5-19-years/height-for-age-(5-19-years)/sft-hfa-boys-z-5-19years.pdf",
      consulted: "2026-12-24",
    },
    {
      id: "oms-2007-meninas",
      citation: "Organização Mundial da Saúde (OMS). Growth reference 5-19 years: height-for-age, meninas, escores z.",
      url: "https://cdn.who.int/media/docs/default-source/child-growth/growth-reference-5-19-years/height-for-age-(5-19-years)/sft-hfa-girls-z-5-19years.pdf",
      consulted: "2026-12-24",
    },
  ],
  compute: ({ pai, mae }, { sexo }) => {
    const adjustment = ADJUSTMENT[sexo];
    const alvo = exact((pai + mae + adjustment) / 2);
    const inferior = exact(alvo - RANGE);
    const superior = exact(alvo + RANGE);
    const sum = `${formatEcho(pai, "cm")} + ${formatEcho(mae, "cm")} ${adjustment < 0 ? "−" : "+"} ${formatEcho(Math.abs(adjustment), "cm")}`;
    return {
      values: { alvo, inferior, superior },
      steps: [
        { description: `Altura-alvo = (${sum}) ÷ 2`, value: alvo, unit: "cm", decimals: 1 },
        { description: "Limite inferior = altura-alvo − 5 cm", value: inferior, unit: "cm", decimals: 1 },
        { description: "Limite superior = altura-alvo + 5 cm", value: superior, unit: "cm", decimals: 1 },
      ],
    };
  },
});
