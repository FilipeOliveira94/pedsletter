// Unit tests for the RSS feed builder (F1-08), run by `make test` with
// Node's built-in runner; Node strips the types from src/lib/feed.ts.
// Validity is checked again on real build output by scripts/site_check.py.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { escaparXml, marcarDoses, montarFeed } from "../src/lib/feed.ts";

const config = (name) => JSON.parse(readFileSync(new URL(`../src/config/${name}`, import.meta.url), "utf8"));
const avisos = config("avisos.json");
const feed = config("feed.json");
const doses = config("dose-patterns.json");
const DOSE = new RegExp(doses.patterns.map((p) => `(?:${p})`).join("|"), `g${doses.flags}`);
const MARCA = doses.mark;

const opcoes = {
  siteUrl: feed.siteUrl,
  path: feed.path,
  limite: feed.limite,
  titulo: "PedsLetter",
  lang: "pt-BR",
  avisoIA: avisos.curadoriaIA,
  avisoPublico: avisos.publico,
  dose: DOSE,
  doseAviso: MARCA,
};

const edicao = (dia, extra = {}) => ({
  id: `2026-10-${String(dia).padStart(2, "0")}-resumo`,
  titulo: `Edição ${dia}`,
  data: new Date(Date.UTC(2026, 9, dia)),
  resumo: `Resumo ${dia}.`,
  status: "publicado",
  ...extra,
});

const items = (xml) => [...xml.matchAll(/<item>([\s\S]*?)<\/item>/g)].map((m) => m[1]);
const field = (item, tag) => item.match(new RegExp(`<${tag}[^>]*>([^<]*)</${tag}>`))?.[1];

test("keeps the last 20 published editions, newest first, and no withdrawn one", () => {
  const publicadas = Array.from({ length: 21 }, (_, i) => edicao(i + 1));
  const retiradas = [edicao(25, { status: "retirado", titulo: "Retirada A" }), edicao(26, { status: "retirado", titulo: "Retirada B" })];
  const xml = montarFeed([...retiradas, ...publicadas], opcoes);
  const titulos = items(xml).map((i) => field(i, "title"));
  assert.equal(feed.limite, 20);
  assert.equal(titulos.length, 20);
  assert.deepEqual(titulos, Array.from({ length: 20 }, (_, i) => `Edição ${21 - i}`));
  assert.ok(!xml.includes("Retirada"));
});

test("each item has title, absolute https link, guid, pubDate and the exact AI notice", () => {
  const [item] = items(montarFeed([edicao(16)], opcoes));
  const link = `${feed.siteUrl}/edicoes/2026-10-16-resumo/`;
  assert.ok(link.startsWith("https://"));
  assert.equal(field(item, "title"), "Edição 16");
  assert.equal(field(item, "link"), link);
  assert.equal(field(item, "guid"), link);
  assert.equal(field(item, "pubDate"), "Fri, 16 Oct 2026 00:00:00 GMT");
  assert.equal(field(item, "description"), `Resumo 16. ${avisos.curadoriaIA}`);
});

test("the channel carries both notices once and a self link", () => {
  const xml = montarFeed([], opcoes);
  assert.equal(items(xml).length, 0);
  const canal = xml.slice(0, xml.indexOf("<item>") === -1 ? undefined : xml.indexOf("<item>"));
  assert.equal(field(canal, "description"), `${avisos.curadoriaIA} ${avisos.publico}`);
  assert.equal(field(canal, "link"), `${feed.siteUrl}/`);
  assert.ok(canal.includes(`<atom:link href="${feed.siteUrl}/${feed.path}" rel="self"`));
  assert.ok(xml.startsWith('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"'));
});

test("markup and forbidden characters in AI text come out escaped or dropped", () => {
  const xml = montarFeed(
    [edicao(3, { titulo: 'A <b>&</b> "B"', resumo: "x ]]> <script>alert(1)</script> \u0001fim \uD800" })],
    opcoes,
  );
  const [item] = items(xml);
  assert.equal(field(item, "title"), "A &lt;b&gt;&amp;&lt;/b&gt; &quot;B&quot;");
  assert.ok(field(item, "description").startsWith("x ]]&gt; &lt;script&gt;alert(1)&lt;/script&gt; fim "));
  assert.ok(!xml.includes("<script") && !xml.includes("<b>") && !xml.includes("\u0001") && !xml.includes("\uD800"));
  assert.equal(escaparXml("a'b"), "a&apos;b");
});

test("a dose in the summary gets the visible mark; a lab value does not", () => {
  const [item] = items(montarFeed([edicao(4, { resumo: "Usou 50 mg/kg/dia; hemoglobina de 10 g/dL." })], opcoes));
  assert.equal(field(item, "description"), `Usou 50 mg/kg/dia (${MARCA}); hemoglobina de 10 g/dL. ${avisos.curadoriaIA}`);
  assert.equal(marcarDoses("de 5 a 10 mg/kg e 1 g/dia", DOSE, MARCA), `de 5 a 10 mg/kg (${MARCA}) e 1 g/dia (${MARCA})`);
  // A character the XML step drops cannot hide a dose from the mark.
  assert.equal(marcarDoses("10\u0001 mg/kg e 5\u0000 mg", DOSE, MARCA), `10 mg/kg (${MARCA}) e 5 mg (${MARCA})`);
  assert.throws(() => marcarDoses("1 mg", new RegExp(doses.patterns[0], "i"), MARCA));
});

test("a dose in the title gets the visible mark once; the date beside it does not (PDL-107)", () => {
  const [item] = items(montarFeed([edicao(5, { titulo: "Edição de 05/10/2026: 20 mg/kg/dia <b>&</b>" })], opcoes));
  assert.equal(field(item, "title"), `Edição de 05/10/2026: 20 mg/kg/dia (${MARCA}) &lt;b&gt;&amp;&lt;/b&gt;`);
});

test("a dose with no leading zero gets the mark in the title and the summary (PDL-193)", () => {
  const [item] = items(montarFeed([edicao(5, { titulo: "Dose de .5 mg/kg", resumo: "Usou .5-.8 mg; albumina de .5 g/dL. No fim.5 mg" })], opcoes));
  assert.equal(field(item, "title"), `Dose de .5 mg/kg (${MARCA})`);
  assert.equal(field(item, "description"), `Usou .5-.8 mg (${MARCA}); albumina de .5 g/dL. No fim.5 mg ${avisos.curadoriaIA}`);
});

test("same-day editions sort by id, so the order is stable", () => {
  const xml = montarFeed([edicao(5, { id: "a" }), edicao(5, { id: "b" })], opcoes);
  assert.deepEqual(items(xml).map((i) => field(i, "link").split("/").at(-2)), ["b", "a"]);
});
