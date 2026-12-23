// The lists of the Fontes page (PDL-159), from src/config/sources.json. Pure:
// no Astro or JSON imports, so tests/fontes.test.mjs runs it under plain Node.

export interface Fonte {
  nome: string;
  escopo: string;
  // Empty for a journal: the generator reads journals through PubMed.
  dominios: string[];
}

export interface ConfigFontes {
  tier1: { journals: readonly { name: string; escopo?: string }[] };
  tier2: readonly { domain: string; nome?: string; escopo?: string }[];
}

function texto(valor: string | undefined, campo: string, fonte: string): string {
  if (!valor?.trim()) throw new Error(`sources.json: ${fonte} has no ${campo}, which the Fontes page shows`);
  return valor;
}

export function periodicos(c: ConfigFontes): Fonte[] {
  return c.tier1.journals.map((j) => ({ nome: j.name, escopo: texto(j.escopo, "escopo", j.name), dominios: [] }));
}

// Entries with the same nome are one organization with several domains.
export function organizacoes(c: ConfigFontes): Fonte[] {
  const porNome = new Map<string, Fonte>();
  for (const e of c.tier2) {
    const nome = texto(e.nome, "nome", e.domain);
    const escopo = texto(e.escopo, "escopo", e.domain);
    const fonte = porNome.get(nome);
    if (!fonte) porNome.set(nome, { nome, escopo, dominios: [e.domain] });
    else if (fonte.escopo !== escopo) throw new Error(`sources.json: ${nome} has two different escopo texts`);
    else fonte.dominios.push(e.domain);
  }
  return [...porNome.values()];
}
