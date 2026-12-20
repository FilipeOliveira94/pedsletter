// RSS 2.0 feed of the published editions (F1-08). Pure: no Astro or JSON
// imports, so tests/feed.test.mjs runs it under plain Node. The endpoint
// (src/pages/rss.xml.ts) passes the collection and the config in.

export interface EdicaoFeed {
  id: string;
  titulo: string;
  data: Date;
  resumo: string;
  status: string;
}

export interface OpcoesFeed {
  siteUrl: string;
  path: string;
  limite: number;
  titulo: string;
  lang: string;
  avisoIA: string;
  avisoPublico: string;
  // Global regex of the doses to mark, and the mark's text (AGENTS.md §4).
  dose: RegExp;
  doseAviso: string;
}

const ESCAPES: Record<string, string> = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&apos;" };
// Characters XML 1.0 forbids, and lone surrogates: dropped, or the feed fails to parse.
const INVALIDOS = /[\u0000-\u0008\u000B\u000C\u000E-\u001F￾￿]|[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?<![\uD800-\uDBFF])[\uDC00-\uDFFF]/g;

export function limparXml(texto: string): string {
  return texto.replace(INVALIDOS, "");
}

export function escaparXml(texto: string): string {
  return limparXml(texto).replace(/[&<>"']/g, (c) => ESCAPES[c] ?? c);
}

// A title or summary is AI text: each dose gets the visible mark as plain text
// (F1-08; the feed title and the page <title>, PDL-107). The text is cleaned
// first, so a character dropped later cannot hide a dose.
export function marcarDoses(texto: string, dose: RegExp, aviso: string): string {
  if (!dose.global) throw new Error("the dose regex must be global");
  return limparXml(texto).replace(dose, (m) => `${m} (${aviso})`);
}

// Published editions only, newest first (ties by id), at most `limite`.
export function selecionar(edicoes: readonly EdicaoFeed[], limite: number): EdicaoFeed[] {
  return edicoes
    .filter((e) => e.status === "publicado")
    .sort((a, b) => b.data.getTime() - a.data.getTime() || (a.id < b.id ? 1 : a.id > b.id ? -1 : 0))
    .slice(0, limite);
}

export function montarFeed(edicoes: readonly EdicaoFeed[], o: OpcoesFeed): string {
  const base = o.siteUrl.replace(/\/+$/, "");
  const x = escaparXml;
  const itens = selecionar(edicoes, o.limite).map((e) => {
    const link = `${base}/edicoes/${encodeURIComponent(e.id)}/`;
    const descricao = `${marcarDoses(e.resumo, o.dose, o.doseAviso)} ${o.avisoIA}`;
    return [
      "    <item>",
      `      <title>${x(marcarDoses(e.titulo, o.dose, o.doseAviso))}</title>`,
      `      <link>${x(link)}</link>`,
      `      <guid isPermaLink="true">${x(link)}</guid>`,
      `      <pubDate>${e.data.toUTCString()}</pubDate>`,
      `      <description>${x(descricao)}</description>`,
      "    </item>",
    ].join("\n");
  });
  return [
    '<?xml version="1.0" encoding="UTF-8"?>',
    '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">',
    "  <channel>",
    `    <title>${x(o.titulo)}</title>`,
    `    <link>${x(`${base}/`)}</link>`,
    `    <description>${x(`${o.avisoIA} ${o.avisoPublico}`)}</description>`,
    `    <language>${x(o.lang)}</language>`,
    `    <atom:link href="${x(`${base}/${o.path}`)}" rel="self" type="application/rss+xml" />`,
    ...itens,
    "  </channel>",
    "</rss>",
    "",
  ].join("\n");
}
