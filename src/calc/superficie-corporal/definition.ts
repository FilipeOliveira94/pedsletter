// Body surface area by Mosteller (PDL-61): √(height in cm × weight in kg ÷ 3600).
// Limits approved by Filipe with the plan; no published source gives them.
import { defineCalculator } from "../contract.ts";

export default defineCalculator({
  id: "superficie-corporal",
  title: "Superfície corporal (Mosteller)",
  status: "ativa",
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
  ],
  compute: ({ peso, altura }) => {
    const sc = Math.sqrt((altura * peso) / 3600);
    return {
      values: { sc },
      steps: [{ description: "Superfície corporal = √(altura × peso ÷ 3600)", value: sc, unit: "m²", decimals: 2 }],
    };
  },
});
