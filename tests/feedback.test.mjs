// Unit tests for the feedback form links (PDL-158): src/lib/feedback.ts and the
// item links of src/markdown/feedback-links.ts, through the real Sätteri.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { markdownToHtml } from "satteri";
import { regexDoses } from "../src/lib/dose.ts";
import { enderecoEdicao, linkFeedback, TEXTO_FEEDBACK_EDICAO, TEXTO_FEEDBACK_ITEM } from "../src/lib/feedback.ts";
import { marcarDoses } from "../src/lib/feed.ts";
import { categorizeItems } from "../src/markdown/categorize-items.ts";
import { feedbackLinks } from "../src/markdown/feedback-links.ts";

const config = (name) => JSON.parse(readFileSync(new URL(`../src/config/${name}`, import.meta.url), "utf8"));
const feedback = config("feedback.json");
const doses = config("dose-patterns.json");
const SITE = "https://pedsletter.com.br";
const PAGINA = `${SITE}/edicoes/2026-12-21-resumo/`;
const { assunto, paginas, itens, fonte } = feedback.campos;
const todos = (url, campos) => campos.map((c) => url.searchParams.get(c));
const repetido = (campos, valor) => campos.map(() => valor);

const plugin = feedbackLinks({ feedback, siteUrl: `${SITE}/`, marcar: (t) => marcarDoses(t, regexDoses(doses), doses.mark) });
const render = (md, titulos = [], fileURL = new URL("file:///x/2026-12-21-resumo.md")) =>
  markdownToHtml(md, {
    hastPlugins: [categorizeItems(), plugin],
    data: { astro: { frontmatter: { artigos: titulos.map((titulo) => ({ titulo })) } } },
    fileURL,
  }).html;
const decode = (s) => s.replace(/&quot;|&#34;|&#x22;/g, '"').replace(/&#x26;|&#38;|&amp;/g, "&");
const links = (html) => [...html.matchAll(/<p class="item-feedback"><a href="([^"]*)"/g)].map((m) => new URL(decode(m[1])));

test("the config names the public form address, distinct fields and the form's topics", () => {
  assert.match(feedback.formUrl, /^https:\/\/docs\.google\.com\/forms\/d\/e\/[\w-]{40,}\/viewform$/);
  assert.deepEqual(Object.keys(feedback.campos), ["assunto", "paginas", "itens", "fonte"]);
  const ids = Object.values(feedback.campos).flat();
  assert.deepEqual([paginas.length, itens.length], [4, 2]);
  assert.equal(new Set(ids).size, 8);
  for (const id of ids) assert.match(id, /^entry\.\d+$/);
  for (const t of ["Erro em um resumo", "Comentário sobre um resumo", "Sugerir artigo", "Comentar ou sugerir uma fonte"]) {
    assert.ok(Object.values(feedback.assuntos).includes(t), t);
  }
});

test("an edition link fills in the page alone, for every topic that asks it", () => {
  const url = new URL(linkFeedback(feedback, { pagina: enderecoEdicao(`${SITE}/`, "2026-12-21-resumo") }));
  assert.equal(`${url.origin}${url.pathname}`, feedback.formUrl);
  assert.deepEqual([...url.searchParams], [["usp", "pp_url"], ...paginas.map((p) => [p, PAGINA])]);
});

test("a topic and a source are filled in; an unknown topic is refused", () => {
  const url = new URL(linkFeedback(feedback, { pagina: PAGINA, assunto: "artigo", fonte: "10.1000/x" }));
  assert.equal(url.searchParams.get(assunto), "Sugerir artigo");
  assert.equal(url.searchParams.get(fonte), "10.1000/x");
  assert.deepEqual(todos(url, itens), repetido(itens, null));
  for (const t of ["Sugerir artigo", "toString", ""]) {
    assert.throws(() => linkFeedback(feedback, { pagina: PAGINA, assunto: t }), /unknown feedback topic/);
  }
});

test("special characters survive the round trip and add no parameter", () => {
  const texto = `Sífilis & "HIV" + 95% <b>#1</b>? a=b;&${assunto}=x é`;
  const url = new URL(linkFeedback(feedback, { pagina: PAGINA, item: texto }));
  assert.deepEqual(todos(url, itens), repetido(itens, texto));
  assert.equal(url.hash, "");
  assert.deepEqual([...url.searchParams.keys()], ["usp", ...paginas, ...itens]);
});

test("each item ends with one link that names it, matched to the frontmatter or not", () => {
  const html = render("Abertura.\n\n## Um & \"dois\"\n\nTexto.\n\n## Sem par\n\nOutro.", ['Um & "dois"']);
  const [um, dois, ...resto] = links(html);
  assert.equal(resto.length, 0);
  assert.deepEqual(todos(um, paginas), repetido(paginas, PAGINA));
  assert.deepEqual(todos(um, itens), repetido(itens, 'Item 1: Um & "dois"'));
  assert.deepEqual(todos(dois, itens), repetido(itens, "Item 2: Sem par"));
  assert.equal(um.searchParams.get(assunto), null);
  assert.equal(html.split(`>${TEXTO_FEEDBACK_ITEM}</a></p></section>`).length - 1, 2);
  for (const n of [1, 2]) assert.ok(html.includes(`aria-label="${TEXTO_FEEDBACK_ITEM} (item ${n})"`), `item ${n}`);
  assert.notEqual(TEXTO_FEEDBACK_ITEM, TEXTO_FEEDBACK_EDICAO);
});

test("a dose in an item title goes to the form with its mark", () => {
  const [url] = links(render("## Amoxicilina 50 mg/kg/dia\n\nTexto.", ["Amoxicilina 50 mg/kg/dia"]));
  assert.deepEqual(todos(url, itens), repetido(itens, `Item 1: Amoxicilina 50 mg/kg/dia (${doses.mark})`));
});

test("a body with no items gets no link, and an item with no file name stops the build", () => {
  assert.equal(links(render("Só um parágrafo.")).length, 0);
  assert.throws(() => render("## Um\n\nTexto.", [], null), /no file name/);
});
