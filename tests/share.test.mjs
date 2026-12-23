// Unit tests for the share icons (PDL-162): the WhatsApp link of
// src/lib/compartilhar.ts, the rows of src/markdown/share-buttons.ts through
// the real Sätteri, and the size of public/compartilhar.js.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { gzipSync } from "node:zlib";
import { markdownToHtml } from "satteri";
import { linkWhatsApp } from "../src/lib/compartilhar.ts";
import { regexDoses } from "../src/lib/dose.ts";
import { marcarDoses } from "../src/lib/feed.ts";
import { feedbackLinks } from "../src/markdown/feedback-links.ts";
import { categorizeItems } from "../src/markdown/categorize-items.ts";
import { shareButtons } from "../src/markdown/share-buttons.ts";

const read = (path) => readFileSync(new URL(`../${path}`, import.meta.url));
const doses = JSON.parse(read("src/config/dose-patterns.json"));
const URL_EDICAO = "https://pedsletter.com.br/edicoes/2026-12-23-resumo/";
const marcar = (titulo) => marcarDoses(titulo, regexDoses(doses), doses.mark);

test("the WhatsApp link carries exactly the title and the address, and no other parameter", () => {
  for (const titulo of [
    "Edição de 23/12/2026: vacinação, anafilaxia e pré-eclâmpsia",
    "A & B&text=outro&utm_source=x",
    "Item #2?x=1",
    "100% de adesão, %20 e 5+5",
    `"Aspas" e 'apóstrofo' <b>x</b>`,
    "Bebês 👶🏽 e 日本",
  ]) {
    const link = new URL(linkWhatsApp(titulo, URL_EDICAO));
    assert.equal(link.origin + link.pathname + link.hash, "https://wa.me/", titulo);
    assert.deepEqual([...link.searchParams.keys()], ["text"], titulo);
    assert.equal(link.searchParams.get("text"), `${titulo}\n${URL_EDICAO}`);
  }
});

test("a title is shared with its dose marked, and a broken character does not break the link", () => {
  const text = (titulo) => new URL(linkWhatsApp(marcar(titulo), URL_EDICAO)).searchParams.get("text");
  assert.equal(text("Amoxicilina 90 mg/kg/dia em 120 crianças"), `Amoxicilina 90 mg/kg/dia (${doses.mark}) em 120 crianças\n${URL_EDICAO}`);
  assert.equal(text("Edição\ud800 de teste"), `Edição de teste\n${URL_EDICAO}`);
});

const feedback = JSON.parse(read("src/config/feedback.json"));
const render = (md, artigos = [], fileURL = new URL("file:///x/2026-12-23-resumo.md")) =>
  markdownToHtml(md, {
    hastPlugins: [
      categorizeItems(),
      shareButtons({ siteUrl: "https://pedsletter.com.br/", marcar }),
      feedbackLinks({ feedback, siteUrl: "https://pedsletter.com.br/", marcar }),
    ],
    data: { astro: { frontmatter: { artigos } } },
    fileURL,
  }).html;
const decode = (s) => s.replace(/&quot;|&#34;|&#x22;/g, '"').replace(/&lt;|&#x3C;/g, "<").replace(/&gt;/g, ">").replace(/&#x26;|&#38;|&amp;/g, "&");
const rows = (html) =>
  [...html.matchAll(/<div class="compartilhar"(?: [\w-]+="[^"]*")*>/g)].map(({ 0: tag, index }) => ({
    titulo: decode(/data-titulo="([^"]*)"/.exec(tag)[1]),
    endereco: decode(/data-endereco="([^"]*)"/.exec(tag)[1]),
    texto: new URL(decode(/href="(https:\/\/wa\.me[^"]*)"/.exec(html.slice(index))[1])).searchParams.get("text"),
  }));

test("each item shares its own title, dose marked, and its own anchor", () => {
  const titulo = 'Um & "dois" <b>: 50 mg/kg/dia';
  const got = rows(render(`Abertura.\n\n## Um & "dois" \\<b>: 50 mg/kg/dia\n\nTexto.\n\n## Sem par\n\nOutro.`, [{ titulo }]));
  const want = [[`Um & "dois" <b>: 50 mg/kg/dia (${doses.mark})`, 1], ["Sem par", 2]].map(([t, n]) => ({
    titulo: t,
    endereco: `${URL_EDICAO}#Item-${n}`,
    texto: `${t}\n${URL_EDICAO}#Item-${n}`,
  }));
  assert.deepEqual(got, want);
});

test("the icons sit after the item's text and before its source, or before the feedback link without one", () => {
  const fonte = { titulo: "Um", fonte: "Revista", url: "https://doi.org/10.1000/x" };
  const com = render("## Um\n\nTexto do item.", [fonte]);
  const sem = render("## Um\n\nTexto do item.");
  const order = (html, marks) => marks.map((m) => html.indexOf(m));
  for (const [html, marks] of [
    [com, ["Texto do item.", 'class="compartilhar"', 'class="item-fonte"', 'class="item-feedback"']],
    [sem, ["Texto do item.", 'class="compartilhar"', 'class="item-feedback"']],
  ]) {
    const at = order(html, marks);
    assert.ok(at.every((i) => i !== -1), `${at}`);
    assert.deepEqual(at, [...at].sort((a, b) => a - b));
  }
});

test("a body with no items gets no icons, and an item with no file name stops the build", () => {
  assert.equal(rows(render("Só um parágrafo.")).length, 0);
  const only = [categorizeItems(), shareButtons({ siteUrl: "https://pedsletter.com.br", marcar })];
  assert.throws(() => markdownToHtml("## Um\n\nTexto.", { hastPlugins: only, data: {} }), /share-buttons: no file name/);
});

test("the share script is under 1 kB gzip", () => {
  const size = gzipSync(read("public/compartilhar.js")).length;
  assert.ok(size > 100 && size < 1000, `${size} B gzip`);
});
