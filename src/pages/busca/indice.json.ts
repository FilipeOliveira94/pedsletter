import type { APIRoute } from "astro";
import { getCollection, render } from "astro:content";
import { assuntos, DOSE, doseAviso } from "../../config/site";
import { montarIndice } from "../../lib/busca";
import { lerItensCorpo } from "../../lib/categorias";

// The search index (PDL-93), which only the search script fetches. A withdrawn
// edition is dropped before its body is rendered, so its text cannot reach the
// file. public/_headers sends X-Robots-Tag: noindex on it.
export const GET: APIRoute = async () => {
  const publicadas = await getCollection("posts", ({ data }) => data.status === "publicado");
  const edicoes = await Promise.all(
    publicadas.map(async (e) => {
      const { itensCorpo, textosBusca } = (await render(e)).remarkPluginFrontmatter;
      if (!textosBusca) throw new Error(`${e.id}: no search text; is searchText in astro.config.mjs?`);
      return { id: e.id, ...e.data, itens: lerItensCorpo(itensCorpo), textos: textosBusca as Record<string, string> };
    }),
  );
  return new Response(JSON.stringify(montarIndice(edicoes, { dose: DOSE, doseAviso, assuntos })), {
    headers: { "Content-Type": "application/json; charset=utf-8" },
  });
};
