// The dose mechanic (F1-04, PDL-107). Pure: no Astro or JSON imports, so
// tests/dose.test.mjs runs it under plain Node. src/config/site.ts builds the
// site's regex from src/config/dose-patterns.json, which F2-13's Python screen
// reads too. The edition body (src/markdown/mark-doses.ts), the titles and
// summaries (src/components/ComDoses.astro) and the feed (src/lib/feed.ts)
// mark its matches.

export interface PadroesDose {
  patterns: readonly string[];
  flags: string;
}

export interface ParteDose {
  texto: string;
  dose: boolean;
}

export function regexDoses(cfg: PadroesDose): RegExp {
  return new RegExp(cfg.patterns.map((p) => `(?:${p})`).join("|"), `g${cfg.flags}`);
}

// The text split around each dose, in order; the parts join back to the text.
export function partirDoses(texto: string, dose: RegExp): ParteDose[] {
  if (!dose.global) throw new Error("the dose regex must be global");
  const partes: ParteDose[] = [];
  let ultimo = 0;
  for (const m of texto.matchAll(dose)) {
    if (m.index > ultimo) partes.push({ texto: texto.slice(ultimo, m.index), dose: false });
    partes.push({ texto: m[0], dose: true });
    ultimo = m.index + m[0].length;
  }
  if (ultimo < texto.length) partes.push({ texto: texto.slice(ultimo), dose: false });
  return partes;
}
