// Subjects of edition items (PDL-180) as the site browses them (PDL-181): their
// pages, how many items each has and which items those are. The list of
// subjects is src/config/posts.json, passed in as id → name. Pure, like
// categorias.ts, so tests/assuntos.test.mjs runs it under plain Node.
import { itensPublicados, type EdicaoLista, type ItemCorpo, type ItemLista } from "./categorias.ts";

/** The page of a subject. `id` comes from the list, never from a file. */
export const enderecoAssunto = (id: string): string => `/assuntos/${id}/`;

export interface ContagemAssunto {
  id: string;
  nome: string;
  n: number;
}

/** Items per subject, for the subjects that have one, in the names' pt-BR order. */
export function contagemAssuntos(
  artigos: readonly { assuntos: readonly string[] }[],
  lista: ReadonlyMap<string, string>,
): ContagemAssunto[] {
  const n = new Map<string, number>();
  for (const a of artigos) {
    for (const id of new Set(a.assuntos)) if (lista.has(id)) n.set(id, (n.get(id) ?? 0) + 1);
  }
  return [...n]
    .map(([id, total]) => ({ id, nome: lista.get(id) ?? id, n: total }))
    .sort((a, b) => a.nome.localeCompare(b.nome, "pt-BR"));
}

/** Items of one subject from published editions, newest edition first. */
export function itensDoAssunto<E extends EdicaoLista<{ assuntos: readonly string[] }>>(
  assunto: string,
  edicoes: readonly { edicao: E; itens: readonly ItemCorpo[] }[],
): ItemLista<E>[] {
  return itensPublicados<{ assuntos: readonly string[] }, E>((a) => a.assuntos.includes(assunto), edicoes);
}
