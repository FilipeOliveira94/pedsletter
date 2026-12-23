// "Relacionadas" at the end of an edition (PDL-92). Pure (no Astro or JSON
// imports), so tests/relacionadas.test.mjs runs it under plain Node. An edition's
// subjects are those of its items (PDL-180).
import { categoriaValida } from "./categorias.ts";

const MAXIMO = 3;

export interface EdicaoRelacionavel {
  id: string;
  data: {
    data: Date;
    status: string;
    artigos: readonly { categoria: unknown; assuntos: readonly string[] }[];
  };
}

function comuns<T>(a: ReadonlySet<T>, b: ReadonlySet<T>): number {
  return [...a].filter((x) => b.has(x)).length;
}

const assuntosDe = (e: EdicaoRelacionavel) => new Set(e.data.artigos.flatMap((a) => a.assuntos));
const categoriasDe = (e: EdicaoRelacionavel) =>
  new Set(e.data.artigos.map((a) => categoriaValida(a.categoria)).filter((c) => c !== undefined));

// Up to three other published editions that share a subject or a category: more
// shared subjects first, then more shared categories, then the newest.
export function relacionadas<E extends EdicaoRelacionavel>(atual: E, todas: readonly E[]): E[] {
  const assuntos = assuntosDe(atual);
  const categorias = categoriasDe(atual);
  return todas
    .filter((e) => e.id !== atual.id && e.data.status === "publicado")
    .map((e) => ({ e, s: comuns(assuntos, assuntosDe(e)), c: comuns(categorias, categoriasDe(e)) }))
    .filter(({ s, c }) => s + c > 0)
    .sort((a, b) => b.s - a.s || b.c - a.c || b.e.data.data.getTime() - a.e.data.data.getTime())
    .slice(0, MAXIMO)
    .map(({ e }) => e);
}
