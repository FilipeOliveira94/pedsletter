// The lists of the Fontes page (PDL-159), from src/config/sources.json. Pure:
// no Astro or JSON imports, so tests/fontes.test.mjs runs it under plain Node.

export interface Fonte {
  nome: string;
  escopo: string;
  // The source's own home page, when the config has one.
  site: string | undefined;
  // Empty for a journal: the generator reads journals through PubMed.
  dominios: string[];
}

export interface ConfigFontes {
  tier1: { journals: readonly { name: string; escopo?: string; site?: string }[] };
  tier2: readonly { domain: string; nome?: string; escopo?: string; site?: string }[];
}

function texto(valor: string | undefined, campo: string, fonte: string): string {
  if (!valor?.trim()) throw new Error(`sources.json: ${fonte} has no ${campo}, which the Fontes page shows`);
  return valor;
}

function endereco(site: string | undefined, fonte: string): string | undefined {
  if (site !== undefined && !site.startsWith("https://")) throw new Error(`sources.json: ${fonte} has a site that is not https`);
  return site;
}

export function periodicos(c: ConfigFontes): Fonte[] {
  return c.tier1.journals.map((j) => ({
    nome: j.name,
    escopo: texto(j.escopo, "escopo", j.name),
    site: endereco(j.site, j.name),
    dominios: [],
  }));
}

// Entries with the same nome are one organization with several domains.
export function organizacoes(c: ConfigFontes): Fonte[] {
  const porNome = new Map<string, Fonte>();
  for (const e of c.tier2) {
    const nome = texto(e.nome, "nome", e.domain);
    const escopo = texto(e.escopo, "escopo", e.domain);
    const site = endereco(e.site, e.domain);
    const fonte = porNome.get(nome);
    if (!fonte) porNome.set(nome, { nome, escopo, site, dominios: [e.domain] });
    else if (fonte.escopo !== escopo || fonte.site !== site) throw new Error(`sources.json: ${nome} has two different escopo or site values`);
    else fonte.dominios.push(e.domain);
  }
  return [...porNome.values()];
}
