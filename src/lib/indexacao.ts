// Sitemap, robots.txt and error-report link (PDL-86, ADR-0007). Pure: no
// Astro or JSON imports, so tests/indexacao.test.mjs runs it under plain Node.
// The endpoints and the edition page pass the collection and the config in.
import { escaparXml } from "./feed.ts";

export interface EdicaoIndice {
  id: string;
  data: Date;
  status: string;
}

export interface OpcoesSitemap {
  siteUrl: string;
  // Opted-in pages other than editions, as paths ("/sobre/").
  paginas: readonly string[];
}

const base = (siteUrl: string) => siteUrl.replace(/\/+$/, "");
const dia = (data: Date) => data.toISOString().slice(0, 10);

// The opted-in pages, then the published editions, newest first. A withdrawn
// edition is left out: its page carries noindex (F2-07).
export function montarSitemap(edicoes: readonly EdicaoIndice[], opcoes: OpcoesSitemap): string {
  const raiz = base(opcoes.siteUrl);
  const paginas = opcoes.paginas.map((p) => `<url><loc>${escaparXml(raiz + p)}</loc></url>`);
  const publicadas = edicoes
    .filter((e) => e.status === "publicado")
    .sort((a, b) => b.data.getTime() - a.data.getTime())
    .map((e) => `<url><loc>${escaparXml(`${raiz}/edicoes/${e.id}/`)}</loc><lastmod>${dia(e.data)}</lastmod></url>`);
  return (
    '<?xml version="1.0" encoding="UTF-8"?>\n' +
    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' +
    [...paginas, ...publicadas].join("") +
    "</urlset>\n"
  );
}

export interface OpcoesRobots {
  siteUrl: string;
  indexavel: boolean;
  sitemap: string;
}

// Never a Disallow: a crawler blocked here never reads a page's noindex.
export function montarRobots(opcoes: OpcoesRobots): string {
  const linhas = "User-agent: *\nAllow: /\n";
  return opcoes.indexavel ? `${linhas}\nSitemap: ${base(opcoes.siteUrl)}/${opcoes.sitemap}\n` : linhas;
}

export interface OpcoesReporte {
  issueUrl: string;
  template: string;
  campo: string;
}

// A plain link to the GitHub issue form with the edition's address filled in.
// The site sends nothing; the reader's GitHub account shows on the issue.
export function linkReporte(opcoes: OpcoesReporte, enderecoEdicao: string): string {
  const id = enderecoEdicao.split("/").filter(Boolean).pop() ?? "";
  const busca = new URLSearchParams({ template: opcoes.template, [opcoes.campo]: enderecoEdicao, title: `Erro na edição ${id}` });
  return `${opcoes.issueUrl}?${busca.toString()}`;
}
