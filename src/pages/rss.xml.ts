import type { APIRoute } from "astro";
import { getCollection } from "astro:content";
import { avisos, doseAviso, feed, site } from "../config/site";
import { DOSE } from "../lib/dose";
import { montarFeed } from "../lib/feed";

// RSS feed (F1-08): the last published editions, each with the AI notice.
// public/_headers sends X-Robots-Tag: noindex on /*, which covers this file.
export const GET: APIRoute = async () => {
  const edicoes = (await getCollection("posts")).map((e) => ({ id: e.id, ...e.data }));
  const xml = montarFeed(edicoes, {
    siteUrl: feed.siteUrl,
    path: feed.path,
    limite: feed.limite,
    titulo: site.title,
    lang: site.lang,
    avisoIA: avisos.curadoriaIA,
    avisoPublico: avisos.publico,
    dose: DOSE,
    doseAviso,
  });
  return new Response(xml, { headers: { "Content-Type": "application/rss+xml; charset=utf-8" } });
};
