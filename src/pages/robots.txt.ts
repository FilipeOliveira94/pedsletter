import type { APIRoute } from "astro";
import { feed, indexacao, indexavel } from "../config/site";
import { montarRobots } from "../lib/indexacao";

// robots.txt from the indexing switch (PDL-86): a Sitemap line when it is on,
// never a Disallow (a crawler blocked here never reads a page's noindex).
export const GET: APIRoute = () =>
  new Response(montarRobots({ siteUrl: feed.siteUrl, indexavel, sitemap: indexacao.sitemap }), {
    headers: { "Content-Type": "text/plain; charset=utf-8" },
  });
