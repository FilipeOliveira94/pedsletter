// The published editions with the item sections of each body, for the pages
// that list items across editions (category and subject pages).
import { getCollection, render, type CollectionEntry } from "astro:content";
import { lerItensCorpo, type ItemCorpo } from "./categorias.ts";

export async function edicoesPublicadas(): Promise<{ edicao: CollectionEntry<"posts">; itens: ItemCorpo[] }[]> {
  const publicadas = await getCollection("posts", ({ data }) => data.status === "publicado");
  return Promise.all(
    publicadas.map(async (edicao) => ({
      edicao,
      itens: lerItensCorpo((await render(edicao)).remarkPluginFrontmatter["itensCorpo"]),
    })),
  );
}
