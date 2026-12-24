// pt-BR text of the <Calculator> component (PDL-54). Site content is pt-BR
// (AGENTS.md §2); code stays in English. The component (Calculator.astro) and
// its DOM layer (mount.ts) read every visible and announced string from here.

export const messages = {
  /** Shown until the script mounts; the form stays disabled without it. */
  needsJs: "A calculadora precisa de JavaScript ativado. As contas são feitas só no seu navegador.",
  suspended: "Calculadora suspensa: os cálculos estão desativados até nova revisão.",
  failed: "Não foi possível calcular. Nenhum resultado foi mostrado.",
  submit: "Calcular",
  /** Shown in a choice that starts unselected (PDL-69). */
  choosePrompt: "Escolha…",
  confirmIntro: "Há valores fora da faixa usual. Confira cada um antes de ver o resultado:",
  confirmButton: "Confirmar e calcular",
  resultHeading: "Resultado",
  /** Opens the values used and the math, closed by default (PDL-61). */
  detailsSummary: "Ver valores e contas",
  inputsHeading: "Valores usados",
  stepsHeading: "Contas",
  /** Screen-reader text after the label: "Peso, em quilogramas". */
  unitSpoken: (spoken: string) => `, em ${spoken}`,
  field: {
    missing: "Preencha este campo.",
    notChosen: "Escolha uma opção.",
    invalid: "Digite só o número, com vírgula ou ponto para decimais (ex.: 12,5).",
    missingDate: "Preencha a data completa: dia, mês e ano.",
    invalidDate: "Data inválida.",
    ambiguous: "Separador ambíguo: use vírgula para decimais (ex.: 3,45) e não use separador de milhar.",
    belowMin: (limit: string) => `Abaixo do mínimo aceito (${limit}).`,
    aboveMax: (limit: string) => `Acima do máximo aceito (${limit}).`,
  },
  warning: (label: string, value: string, min: string, max: string) =>
    `${label}: ${value} está fora da faixa usual (${min} a ${max}). Confira o valor.`,
  status: {
    errors: (n: number) => (n === 1 ? "1 campo precisa de correção." : `${n} campos precisam de correção.`),
    confirm: "Há valores fora da faixa usual. Confirme para ver o resultado.",
    result: (parts: readonly string[]) => `Resultado: ${parts.join("; ")}.`,
  },
} as const;
