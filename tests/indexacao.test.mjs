// Unit tests for the sitemap and robots.txt builders (PDL-86),
// run by `make test` with Node's built-in runner; Node strips the types from
// src/lib/indexacao.ts. scripts/site_check.py checks the built files again.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { montarRobots, montarSitemap } from "../src/lib/indexacao.ts";

const config = (name) => JSON.parse(readFileSync(new URL(`../src/config/${name}`, import.meta.url), "utf8"));
const feed = config("feed.json");
const indexing = config("indexing.json");
const SITE = feed.siteUrl;

const edicao = (dia, status = "publicado") => ({
  id: `2026-12-${String(dia).padStart(2, "0")}-resumo`,
  data: new Date(`2026-12-${String(dia).padStart(2, "0")}T00:00:00Z`),
  status,
});
const locs = (xml) => [...xml.matchAll(/<loc>([^<]*)<\/loc>/g)].map((m) => m[1]);

test("the config turns indexing on with an opt-in page list", () => {
  assert.equal(indexing.indexavel, true);
  assert.deepEqual(indexing.pages, ["/", "/sobre/", "/aviso/", "/privacidade/"]);
  assert.equal(indexing.sitemap, "sitemap.xml");
  assert.deepEqual(indexing.noindexHeaderPaths, ["/rss.xml", "/busca/indice.json"]);
});

test("sitemap lists the pages and the published editions only", () => {
  const xml = montarSitemap([edicao(4), edicao(7, "retirado"), edicao(9)], { siteUrl: SITE, paginas: indexing.pages });
  assert.deepEqual(locs(xml), [
    `${SITE}/`,
    `${SITE}/sobre/`,
    `${SITE}/aviso/`,
    `${SITE}/privacidade/`,
    `${SITE}/edicoes/2026-12-09-resumo/`,
    `${SITE}/edicoes/2026-12-04-resumo/`,
  ]);
  assert.doesNotMatch(xml, /2026-12-07/);
});

test("sitemap is a urlset with each edition's date as lastmod", () => {
  const xml = montarSitemap([edicao(4)], { siteUrl: `${SITE}/`, paginas: [] });
  assert.match(xml, /^<\?xml version="1\.0" encoding="UTF-8"\?>\n<urlset xmlns="http:\/\/www\.sitemaps\.org\/schemas\/sitemap\/0\.9">/);
  assert.match(xml, /<url><loc>https:\/\/pedsletter\.com\.br\/edicoes\/2026-12-04-resumo\/<\/loc><lastmod>2026-12-04<\/lastmod><\/url>/);
  assert.match(xml, /<\/urlset>\n$/);
});

test("sitemap escapes XML in an id or a path", () => {
  const xml = montarSitemap([{ ...edicao(4), id: "a&b<c" }], { siteUrl: SITE, paginas: ["/x?a=1&b=2"] });
  assert.ok(xml.includes(`<loc>${SITE}/x?a=1&amp;b=2</loc>`));
  assert.ok(xml.includes(`<loc>${SITE}/edicoes/a&amp;b&lt;c/</loc>`));
});

test("sitemap with no published edition still lists the pages", () => {
  const xml = montarSitemap([edicao(7, "retirado")], { siteUrl: SITE, paginas: ["/"] });
  assert.deepEqual(locs(xml), [`${SITE}/`]);
});

test("robots.txt points to the sitemap when indexing is on, and never disallows", () => {
  const on = montarRobots({ siteUrl: `${SITE}/`, indexavel: true, sitemap: indexing.sitemap });
  assert.equal(on, `User-agent: *\nAllow: /\n\nSitemap: ${SITE}/sitemap.xml\n`);
  const off = montarRobots({ siteUrl: SITE, indexavel: false, sitemap: indexing.sitemap });
  assert.equal(off, "User-agent: *\nAllow: /\n");
  for (const text of [on, off]) assert.doesNotMatch(text, /disallow/i);
});
