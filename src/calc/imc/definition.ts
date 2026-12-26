// Body mass index (PDL-61): weight in kg ÷ (height in m)². One number and no
// classification: a child's BMI is read by age and sex (PDL-63, PDL-66).
// Limits approved by Filipe with the plan; no published source gives them.
import { defineCalculator } from "../contract.ts";
import { exact } from "../exact.ts";

export default defineCalculator({
  id: "imc",
  title: "Índice de massa corporal (IMC)",
  status: "ativa",
  fields: [
    { id: "peso", label: "Peso", unit: "kg", hardLimits: { min: 0.2, max: 350 }, plausible: { min: 0.4, max: 200 } },
    { id: "altura", label: "Altura", unit: "cm", hardLimits: { min: 20, max: 250 }, plausible: { min: 30, max: 210 } },
  ],
  outputs: [{ id: "imc", label: "IMC", unit: "kg/m²", decimals: 1 }],
  references: [
    {
      id: "caderneta-2025",
      citation: "Ministério da Saúde. Caderneta da Criança: menina, passaporte da cidadania. 7ª ed. rev. Brasília; 2025. p. 89.",
      url: "https://bvsms.saude.gov.br/bvs/publicacoes/caderneta_crianca_menina_passaporte_cidadania_7edrev.pdf",
      consulted: "2026-12-22",
    },
    {
      id: "sbp-manual-2019",
      citation:
        "Sociedade Brasileira de Pediatria, Departamento Científico de Nutrologia. Obesidade na infância e adolescência: Manual de Orientação. 3ª ed. São Paulo: SBP; 2019. p. 33.",
      url: "https://www.sbp.com.br/wp-content/uploads/2026/06/Manual-de-Obesidade-3a-Ed-SBP.pdf",
      consulted: "2026-12-22",
    },
    {
      id: "sbp-nota-80",
      citation:
        "Sociedade Brasileira de Pediatria, Departamento Científico de Nutrologia. Obesidade em crianças e adolescentes: o papel do pediatra à luz das novas diretrizes da Organização Mundial da Saúde. Nota de Alerta nº 80, 26 de novembro de 2026.",
      url: "https://www.sbp.com.br/wp-content/uploads/2026/11/25480c-NA-Obesidade-em-crc-e-adl_o-papel-do-pediatra.pdf",
      consulted: "2026-12-22",
    },
    {
      id: "sbp-graficos",
      citation: "Sociedade Brasileira de Pediatria. Gráficos de Crescimento (curvas da OMS por idade e sexo).",
      url: "https://www.sbp.com.br/departamentos/endocrinologia/graficos-de-crescimento/",
      consulted: "2026-12-22",
    },
  ],
  compute: ({ peso, altura }) => {
    const altura2 = (altura / 100) ** 2;
    // 11 decimals: 9 would lift 56.99 kg and 186.13 cm (16.44999999986) to the half.
    const imc = exact(peso / altura2, 11);
    return {
      values: { imc },
      steps: [
        { description: "Altura² = (altura ÷ 100)²", value: altura2, unit: "m²", decimals: 4 },
        { description: "IMC = peso ÷ altura²", value: imc, unit: "kg/m²", decimals: 1 },
      ],
    };
  },
});
