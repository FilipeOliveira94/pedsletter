// "Relacionadas" at the end of an edition (PDL-92). Pure (no Astro or JSON
// imports), so tests/relacionadas.test.mjs runs it under plain Node. Edition
// tags only rank here: no page shows them.
import { categoriaValida } from "./categorias.ts";

const MAXIMO = 3;

export interface EdicaoRelacionavel {
  id: string;
  data: {
    data: Date;
    status: string;
    tags: readonly string[];
    artigos: readonly { categoria: unknown }[];
  };
}

// Tags are free text: "Cólica infantil" and "colica infantil" are the same one.
export function chaveTag(tag: string): string {
  return tag.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase().replace(/\s+/g, " ").trim();
}

function comuns<T>(a: ReadonlySet<T>, b: ReadonlySet<T>): number {
  return [...a].filter((x) => b.has(x)).length;
}

const tagsDe = (e: EdicaoRelacionavel) => new Set(e.data.tags.map(chaveTag).filter(Boolean));
const categoriasDe = (e: EdicaoRelacionavel) =>
  new Set(e.data.artigos.map((a) => categoriaValida(a.categoria)).filter((c) => c !== undefined));

// Up to three other published editions that share a tag or a category: more
// shared tags first, then more shared categories, then the newest.
export function relacionadas<E extends EdicaoRelacionavel>(atual: E, todas: readonly E[]): E[] {
  const tags = tagsDe(atual);
  const categorias = categoriasDe(atual);
  return todas
    .filter((e) => e.id !== atual.id && e.data.status === "publicado")
    .map((e) => ({ e, t: comuns(tags, tagsDe(e)), c: comuns(categorias, categoriasDe(e)) }))
    .filter(({ t, c }) => t + c > 0)
    .sort((a, b) => b.t - a.t || b.c - a.c || b.e.data.data.getTime() - a.e.data.data.getTime())
    .slice(0, MAXIMO)
    .map(({ e }) => e);
}
