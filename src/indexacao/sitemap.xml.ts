import type { APIRoute } from "astro";
import { getCollection } from "astro:content";
import { feed, indexacao } from "../config/site";
import { montarSitemap } from "../lib/indexacao";

// The sitemap (PDL-86): the opted-in pages and the published editions.
// astro.config.mjs injects this route only while indexavel is true, so with
// the switch off the build has no sitemap file (AGENTS.md §4).
export const GET: APIRoute = async () => {
  const edicoes = (await getCollection("posts")).map((e) => ({ id: e.id, data: e.data.data, status: e.data.status }));
  const xml = montarSitemap(edicoes, { siteUrl: feed.siteUrl, paginas: indexacao.paginas });
  return new Response(xml, { headers: { "Content-Type": "application/xml; charset=utf-8" } });
};
