// Search over the published editions (PDL-93): the word index and the matching.
// Pure (no Astro or JSON imports), so tests/busca.test.mjs runs it under plain
// Node. The build writes the index (src/pages/busca/indice.json.ts) and the
// reader's browser searches it (src/lib/busca-caixa.ts): what is typed goes
// nowhere. A withdrawn edition is never in it, and neither is a reader comment.
import { categoriaValida, itemId, type Categoria, type ItemCorpo } from "./categorias.ts";
import { marcarDoses } from "./feed.ts";
import { formatarData } from "./format.ts";

// n of "Item-n" (0: no section of the body matched), category, source, title
// with each dose marked, and the sorted words of the rest.
type ItemBruto = [n: number, categoria: Categoria | null, fonte: string, titulo: string, palavras: string];

export interface IndiceBruto {
  // The text of the dose mark, so its words do not count as the title's.
  aviso: string;
  edicoes: { id: string; data: string; itens: ItemBruto[] }[];
}

export interface EdicaoBusca {
  id: string;
  data: Date;
  status: string;
  artigos: readonly { titulo: string; fonte: string; tipo: string; categoria: unknown }[];
  // The body's items, and the text of each by its id (src/markdown/search-text.ts).
  itens: readonly ItemCorpo[];
  textos: Readonly<Record<string, string>>;
}

export interface ItemBusca {
  edicao: string;
  data: string;
  n: number;
  categoria: Categoria | null;
  fonte: string;
  titulo: string;
  palavrasTitulo: string[];
  palavras: string[];
}

// An edition id is the name of its file. Only this shape reaches an address.
const ID = /^\d{4}-\d{2}-\d{2}[\w-]*$/;
// Longer than any real query; keeps a pasted page from stalling the browser.
const MAX_CONSULTA = 200;

const normalizar = (texto: string): string => texto.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();

/** The words of a text: letters and digits, without accents, in lower case. */
export const palavras = (texto: string): string[] => normalizar(texto).match(/[\p{L}\p{N}]+/gu) ?? [];

/** Letters and digits of a query, which decide whether a search starts. */
export const contarLetras = (consulta: string): number => palavras(consulta).join("").length;

/** Published editions only, newest first (ties by id). */
export function montarIndice(edicoes: readonly EdicaoBusca[], o: { dose: RegExp; doseAviso: string }): IndiceBruto {
  return {
    aviso: o.doseAviso,
    edicoes: edicoes
      .filter((e) => e.status === "publicado")
      .sort((a, b) => b.data.getTime() - a.data.getTime() || (a.id < b.id ? 1 : -1))
      .map((e) => ({
        id: e.id,
        data: formatarData(e.data),
        itens: e.artigos.map((a, i): ItemBruto => {
          const n = e.itens.findIndex((item) => item.artigo === i) + 1;
          const titulo = new Set(palavras(a.titulo));
          const texto = new Set(palavras(`${a.fonte} ${a.tipo} ${n ? (e.textos[itemId(n)] ?? "") : ""}`));
          return [
            n,
            categoriaValida(a.categoria) ?? null,
            a.fonte,
            marcarDoses(a.titulo, o.dose, o.doseAviso),
            [...texto].filter((p) => !titulo.has(p)).sort().join(" "),
          ];
        }),
      })),
  };
}

/**
 * The index as the browser got it. A file that is not an index throws, so the
 * reader sees an error and not "nothing found"; a malformed item is dropped.
 */
export function lerIndice(bruto: unknown): ItemBusca[] {
  const { aviso, edicoes } = (bruto ?? {}) as Partial<IndiceBruto>;
  if (typeof aviso !== "string" || !Array.isArray(edicoes)) throw new Error("not a search index");
  return edicoes.flatMap((e) => {
    if (typeof e?.id !== "string" || !ID.test(e.id) || typeof e.data !== "string" || !Array.isArray(e.itens)) throw new Error("not a search index");
    return e.itens.flatMap((item: unknown): ItemBusca[] => {
      const [n, categoria, fonte, titulo, texto] = Array.isArray(item) ? (item as unknown[]) : [];
      if (!Number.isInteger(n) || (n as number) < 0) return [];
      if (typeof fonte !== "string" || typeof titulo !== "string" || typeof texto !== "string") return [];
      return [
        {
          edicao: e.id,
          data: e.data,
          n: n as number,
          categoria: categoriaValida(categoria) ?? null,
          fonte,
          titulo,
          palavrasTitulo: palavras(titulo.replaceAll(` (${aviso})`, "")),
          palavras: texto.split(" "),
        },
      ];
    });
  });
}

/** The item in its edition; the edition's page when no body section matched it. */
export const enderecoItem = (i: Pick<ItemBusca, "edicao" | "n">): string => `/edicoes/${i.edicao}/${i.n ? `#${itemId(i.n)}` : ""}`;

// What a word of the item may start with to match a query word (already without
// accents): the word's singular and plural, and either gender for a long one.
function inicios(p: string): string[] {
  if (p.length < 4) return [p];
  let m = /^(.+)(?:ao|oes)$/.exec(p);
  if (m?.[1]) {
    // "infecção" also finds "infeccioso"; a short stem ("vis-ão") would find "visita".
    return /[cs]$/.test(m[1]) && m[1].length >= 5 ? [m[1]] : [`${m[1]}ao`, `${m[1]}oes`];
  }
  if (p.length >= 5) {
    if ((m = /^(.*[aeou])(?:l|is)$/.exec(p))) return [`${m[1]}l`, `${m[1]}is`]; // neonatal, neonatais
    if ((m = /^(.+)i(?:l|s)$/.exec(p))) return [`${m[1]}il`, `${m[1]}is`]; // febril, febris
  }
  if ((m = /^(.+)(?:m|ns)$/.exec(p))) return [`${m[1]}m`, `${m[1]}ns`]; // imagem, imagens
  if (/(?:[rz]|es)es$/.test(p)) return [p.slice(0, -2)]; // tumores, vezes, meses
  const singular = p.replace(/s$/, "");
  return [singular.length >= 7 ? singular.replace(/[aeo]$/, "") : singular]; // respiratória, asmáticas
}

/**
 * The items that hold every word of the query. More query words in the title
 * come first; the rest keeps the index's order, newest edition first.
 */
export function buscar(indice: readonly ItemBusca[], consulta: string): ItemBusca[] {
  // A number must be whole ("15" is not "150"); a word may be cut short.
  const testes = [...new Set(palavras(consulta.slice(0, MAX_CONSULTA)))].map((p) => {
    if (/^\d+$/.test(p)) return (w: string) => w === p;
    const comeco = inicios(p);
    return (w: string) => comeco.some((c) => w.startsWith(c));
  });
  if (testes.length === 0) return [];
  return indice
    .flatMap((item) => {
      const noTitulo = testes.filter((t) => item.palavrasTitulo.some(t));
      const todas = testes.every((t) => noTitulo.includes(t) || item.palavras.some(t));
      return todas ? [{ item, pontos: noTitulo.length }] : [];
    })
    .sort((a, b) => b.pontos - a.pontos)
    .map((r) => r.item);
}
