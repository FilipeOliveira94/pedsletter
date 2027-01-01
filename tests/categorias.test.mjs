// Unit tests for the category branding of edition items (F3-10), run by
// `make test` with Node's built-in runner; Node strips the types from the .ts
// sources. The edition body is AI-written Markdown, so these cases cover the
// untrusted paths: escaped markup, unmatched headings, unknown categories,
// duplicate titles, smart punctuation and the summary fields.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { markdownToHtml } from "satteri";
import { CATEGORIAS, categoriaValida, contagem, itemId, normalizarTitulo } from "../src/lib/categorias.ts";
import { categorizeItems } from "../src/markdown/categorize-items.ts";
import { escapeHtml } from "../src/markdown/escape-html.ts";

const posts = JSON.parse(readFileSync(new URL("../src/config/posts.json", import.meta.url), "utf8"));

const ASSUNTOS = new Map(posts.assuntos.map((a) => [a.id, a.nome]));

// The pipeline of astro.config.mjs minus markDoses (it imports JSON config, which
// plain Node cannot); the fixture build checks the two together. Smart
// punctuation is on, as in Astro.
function render(md, artigos) {
  const astro = { frontmatter: artigos === undefined ? {} : { artigos }, headings: [] };
  const { html, data } = markdownToHtml(md, {
    mdastPlugins: [escapeHtml],
    hastPlugins: [categorizeItems(ASSUNTOS)],
    features: { gfm: true, smartPunctuation: true },
    data: { astro },
  });
  return { html, itens: data.astro.frontmatter.itensCorpo };
}

const art = (titulo, categoria) => ({ titulo, categoria });

test("astro.config.mjs runs categorizeItems before markDoses", () => {
  // markDoses adds the dose mark to heading text; matching after it would miss titles with a dose.
  const config = readFileSync(new URL("../astro.config.mjs", import.meta.url), "utf8");
  assert.match(config, /const categorizar = categorizeItems\(assuntos\);/);
  assert.match(config, /hastPlugins:\s*\[categorizar,\s*searchText,\s*compartilhar,\s*comentariosDeLeitores,\s*linksDeFeedback,\s*markDoses\]/);
});

test("the category map holds exactly the categories in posts.json", () => {
  assert.deepEqual(Object.keys(CATEGORIAS).sort(), [...posts.categorias].sort());
  for (const c of posts.categorias) assert.equal(categoriaValida(c), c);
  for (const bad of ["Artigo", "artigo ", "outro", "", "x\" onload=\"", null, 3, {}]) {
    assert.equal(categoriaValida(bad), undefined, String(bad));
  }
});

test("a heading that matches an item title gets its badge, class and id", () => {
  const { html, itens } = render("Abertura.\n\n## Primeiro\n\nTexto um.\n\n## Segundo\n\nTexto dois.\n", [
    art("Primeiro", "artigo"),
    art("Segundo", "alerta"),
  ]);
  assert.match(html, /^<p>Abertura.<\/p>/);
  assert.match(html, /<section class="item cat-artigo" id="Item-1"><a class="voltar-lista" href="#Lista">Voltar para a lista<\/a><header class="item-cab"><span class="cat cat-artigo">/);
  assert.match(html, /<section class="item cat-alerta" id="Item-2"><a class="voltar-lista" href="#Lista">/);
  assert.match(html, /<span class="cat-rotulo">Artigo<\/span>/);
  assert.match(html, /<span class="cat-rotulo">Alerta<\/span>/);
  assert.match(html, /<\/h2><\/header>\s*<p>Texto um.<\/p>\s*<\/section>/);
  assert.deepEqual(itens, [
    { id: "Item-1", titulo: "Primeiro", categoria: "artigo", artigo: 0 },
    { id: "Item-2", titulo: "Segundo", categoria: "alerta", artigo: 1 },
  ]);
});

test("an item shows its subjects beside the badge, by name and in order (PDL-180)", () => {
  const cab = (assuntos, categoria = "artigo") => {
    const { html } = render("## T\n\nx\n", [{ ...art("T", categoria), assuntos }]);
    return /<header class="item-cab">(.*?)<h2/s.exec(html)[1].replace(/<svg.*?<\/svg>/s, "");
  };
  const badge = '<span class="cat cat-artigo"><span class="cat-rotulo">Artigo</span></span>';
  const idDe = new Map(posts.assuntos.map((a) => [a.nome, a.id]));
  const lista = (...nomes) =>
    `<ul class="assuntos" aria-label="Assuntos">${nomes.map((n) => `<li><a href="/assuntos/${idDe.get(n)}/">${n}</a></li>`).join("")}</ul>`;
  assert.equal(cab(["sono"]), badge + lista("Sono"));
  assert.equal(cab(["saude-mental", "adolescencia", "sono"]), badge + lista("Saúde mental", "Adolescência", "Sono"));
  assert.equal(cab(["sono"], "outra"), lista("Sono"));
  // None, malformed or not in the list: the item keeps the markup it had, and the raw value never shows.
  for (const ruim of [undefined, null, [], "sono", 3, {}, ["marcador"], ["Sono"], [null, 3, {}], ["constructor"], ["<b>x</b>"], ["../sono"], ['sono" onclick="x'], ["/assuntos/sono/"], [["sono"]]]) {
    assert.equal(cab(ruim), badge, JSON.stringify(ruim));
  }
  assert.equal(cab(["marcador", "sono", "sono"]), badge + lista("Sono"));
  for (const { id, nome } of posts.assuntos) assert.equal(cab([id]), badge + lista(nome));
});

test("a study done in Brazil shows it between the badge and the subjects (PDL-154)", () => {
  const cab = (campos) => {
    const { html } = render("## T\n\nx\n\n## U\n\ny\n", [{ ...art("T", "artigo"), ...campos }, art("U", "artigo")]);
    assert.ok((html.match(/class="origem"/g) ?? []).length <= 1);
    return /<header class="item-cab">(.*?)<h2/s.exec(html)[1].replace(/<svg.*?<\/svg>/s, "");
  };
  const badge = '<span class="cat cat-artigo"><span class="cat-rotulo">Artigo</span></span>';
  const origem = '<span class="origem">Brasil</span>';
  const sono = '<ul class="assuntos" aria-label="Assuntos"><li><a href="/assuntos/sono/">Sono</a></li></ul>';
  assert.equal(cab({ brasil: true, assuntos: ["sono"] }), badge + origem + sono);
  assert.equal(cab({ brasil: true }), badge + origem);
  for (const ruim of [undefined, null, false, "true", "sim", 1, [true], {}, "<b>x</b>"]) {
    assert.equal(cab({ brasil: ruim, assuntos: ["sono"] }), badge + sono, JSON.stringify(ruim));
  }
});

test("a heading that matches no item gets a section but no badge", () => {
  const { html, itens } = render("## Fontes\n\nSeção do corpo.\n", [art("Outro", "artigo")]);
  assert.match(html, /<section class="item" id="Item-1"><a class="voltar-lista" href="#Lista">Voltar para a lista<\/a><header class="item-cab"><h2/);
  assert.doesNotMatch(html, /class="cat /);
  assert.deepEqual(itens, [{ id: "Item-1", titulo: "Fontes", categoria: null, artigo: null }]);
});

test("an unknown categoria gives no badge and never reaches a class name", () => {
  const { html, itens } = render("## Título\n\nx\n", [art("Título", 'artigo" onclick="x')]);
  assert.doesNotMatch(html, /onclick/);
  assert.doesNotMatch(html, /class="cat /);
  assert.match(html, /<section class="item" id="Item-1">/);
  assert.equal(itens[0].categoria, null);
  assert.equal(itens[0].artigo, 0);
});

test("escaped markup in a heading still matches the literal title and stays text", () => {
  const { html, itens } = render("## Uso de <b>X</b> & Y\n\nx\n", [art("Uso de <b>X</b> & Y", "noticia")]);
  assert.doesNotMatch(html, /<b>/);
  assert.match(html, /&lt;b&gt;X&lt;\/b&gt; &amp; Y<\/h2>/);
  assert.equal(itens[0].categoria, "noticia");
});

test("smart punctuation in the heading does not break the match", () => {
  const titulo = `Estudo "PROSpect" -- o 'efeito'... e mais`;
  const { itens } = render(`## ${titulo}\n\nx\n`, [art(titulo, "artigo")]);
  assert.equal(itens[0].categoria, "artigo");
  assert.equal(itens[0].titulo, titulo);
  assert.equal(normalizarTitulo("“a” – ‘b’ … c"), normalizarTitulo(`"a" -- 'b' ... c`));
});

test("generator escapes (md()) still match the title", () => {
  // pipeline/edition.py escapes Markdown specials in the heading.
  const { itens } = render("## Ensaio \\*duplo\\* \\[cego\\] 1\\. fase\n\nx\n", [art("Ensaio *duplo* [cego] 1. fase", "artigo")]);
  assert.equal(itens[0].categoria, "artigo");
});

test("duplicate titles map in order and every section id is unique", () => {
  const { html, itens } = render("## Igual\n\na\n\n## Igual\n\nb\n\n## Igual\n\nc\n", [
    art("Igual", "artigo"),
    art("Igual", "diretriz"),
  ]);
  assert.deepEqual(
    itens.map((i) => [i.id, i.categoria, i.artigo]),
    [["Item-1", "artigo", 0], ["Item-2", "diretriz", 1], ["Item-3", null, null]],
  );
  const ids = [...html.matchAll(/\sid="([^"]+)"/g)].map((m) => m[1]);
  assert.equal(new Set(ids).size, ids.length, ids.join(","));
  assert.ok(!ids.includes("fontes-da-edicao") && !ids.includes("Lista"));
});

test("section ids cannot collide with heading slugs", () => {
  const { html } = render("## Item-1\n\na\n\n## Fontes da edição\n\nb\n", []);
  assert.match(html, /<section class="item" id="Item-1">/);
  assert.equal(itemId(1), "Item-1");
  // Heading slugs are lower case, so "Item-n" never equals one.
  assert.doesNotMatch(html, /<h2 id="Item-/);
});

test("missing or malformed artigos never throw and give no badge", () => {
  for (const artigos of [undefined, null, "x", [null, 3, { titulo: 5, categoria: "artigo" }]]) {
    const { html, itens } = render("## A\n\nx\n", artigos);
    assert.doesNotMatch(html, /class="cat /);
    assert.equal(itens.length, 1);
  }
});

test("a body with no level-2 heading is left as it is", () => {
  const { html, itens } = render("Só um parágrafo.\n\n### Subtítulo\n", [art("A", "artigo")]);
  assert.doesNotMatch(html, /<section/);
  assert.deepEqual(itens, []);
});

// pipeline/edition.py writes the four fields as lines of one paragraph.
const CAMPOS = [
  "**Por que importa:** Motivo.",
  "**O que foi feito:** Ensaio com 120 crianças.",
  "**Resultado:** Houve <b>melhora</b>.",
  "**Limitações:** Amostra pequena.",
].join("\n");

test("the summary fields become a list, one field per item", () => {
  const { html } = render(`## A\n\n${CAMPOS}\n\nFonte: <https://doi.org/x>\n`, [art("A", "artigo")]);
  assert.match(html, /<ul class="campos"><li><strong>Por que importa:<\/strong> Motivo.<\/li><li><strong>O que foi feito:<\/strong> Ensaio com 120 crianças.<\/li>/);
  assert.match(html, /<li><strong>Resultado:<\/strong> Houve &lt;b&gt;melhora&lt;\/b&gt;.<\/li><li><strong>Limitações:<\/strong> Amostra pequena.<\/li><\/ul>/);
  assert.doesNotMatch(html, /<b>/);
  assert.match(html, /<p>Fonte: <a href="https:\/\/doi.org\/x">/);
});

test("a paragraph is a list only when every line opens with a bold label", () => {
  for (const md of [
    "**Só um:** campo.",
    "**Primeiro:** a.\nsegunda linha sem rótulo.",
    "Texto antes **Rótulo:** a.\n**Outro:** b.",
  ]) {
    const { html } = render(`## A\n\n${md}\n`, [art("A", "artigo")]);
    assert.doesNotMatch(html, /<ul/, md);
  }
});

test("the opening paragraph before the first item is never a list", () => {
  const { html } = render(`${CAMPOS}\n\n## A\n\nx\n`, [art("A", "artigo")]);
  assert.match(html, /^<p><strong>Por que importa:/);
});

// The source block of a matched item (PDL-156).
const URL_X = "https://doi.org/10.1016/S2352-4642(26)00245-2";
const comFonte = (titulo, extra = {}) => ({
  ...art(titulo, "artigo"),
  fonte: "Revista X",
  url: URL_X,
  tipo: "coorte",
  acesso: "apenas resumo",
  publicadoEm: new Date("2026-12-14"),
  ...extra,
});
const links = (html) => [...html.matchAll(/href="(https?:[^"]*)"/g)].map((m) => m[1]);

test("the source block replaces the item's own Fonte line, linked once", () => {
  const { html } = render(`## A\n\n${CAMPOS}\n\nFonte: <${URL_X}>\n`, [comFonte("A")]);
  assert.deepEqual(links(html), [URL_X]);
  assert.doesNotMatch(html, /<p>Fonte:/);
  assert.match(html, /<a href="[^"]+"><span class="item-fonte-nome">Revista X<\/span><svg/);
  assert.match(html, /<span class="meta">coorte · apenas resumo · publicado em 14\/12\/2026<\/span><\/div><\/section>/);
});

test("an address that Markdown percent-encodes is still the item's own", () => {
  for (const url of ["https://x.invalid/atualização", "https://x.invalid/a|b[1]", "https://x.invalid/a%20b", "https://x.invalid/%E0"]) {
    const { html } = render(`## A\n\nFonte: <${url}>\n`, [comFonte("A", { url })]);
    assert.equal(links(html).length, 1, url);
    assert.doesNotMatch(html, /<p>Fonte:/, url);
  }
});

test("an address that cannot be decoded keeps its line and never breaks the build", () => {
  const url = "https://x.invalid/%E0á";
  const { html } = render(`## A\n\nFonte: <${url}>\n`, [comFonte("A", { url })]);
  assert.match(html, /<p>Fonte:/);
  assert.match(html, /item-fonte/);
});

test("a quoted publication day shows like an unquoted one", () => {
  const { html } = render("## A\n\nx\n", [comFonte("A", { publicadoEm: "2026-12-14" })]);
  assert.match(html, /publicado em 14\/12\/2026/);
});

test("a Fonte line with another address, or more text, stays", () => {
  for (const linha of ["Fonte: <https://doi.org/outro>", `Fonte: <${URL_X}> e mais`, `Veja: <${URL_X}>`]) {
    const { html } = render(`## A\n\n${linha}\n`, [comFonte("A")]);
    assert.equal(links(html).length, 2, linha);
    assert.match(html, /<p>(Fonte|Veja):/, linha);
  }
});

test("a source that is not https is named without a link", () => {
  for (const url of ["http://x.invalid/a", "javascript:alert(1)", "data:text/html,x", "", 5, undefined]) {
    const { html } = render("## A\n\nx\n", [comFonte("A", { url })]);
    assert.match(html, /<\/span><span class="item-fonte-nome">Revista X<\/span>/, String(url));
    assert.deepEqual(links(html), []);
    assert.doesNotMatch(html, /javascript:|data:text/);
  }
});

test("source fields are inert text and malformed ones are left out", () => {
  const { html } = render("## A\n\nx\n", [
    comFonte("A", { fonte: "<b>R</b>", tipo: "<img src=x>", acesso: 3, publicadoEm: new Date("x") }),
  ]);
  assert.doesNotMatch(html, /<b>|<img|publicado em|Invalid/);
  assert.match(html, /<span class="meta">&lt;img src=x(>|&gt;)<\/span>/);
  for (const fonte of [undefined, "  ", 7]) {
    assert.doesNotMatch(render("## A\n\nx\n", [comFonte("A", { fonte })]).html, /item-fonte/);
  }
});

test("each item gets its own source, and an unmatched section none", () => {
  const { html } = render("## Igual\n\na\n\n## Outro\n\nb\n\n## Igual\n\nc\n", [
    comFonte("Igual", { url: "https://a.invalid/1" }),
    comFonte("Igual", { url: "https://a.invalid/2" }),
  ]);
  const secoes = html.split("<section").slice(1);
  assert.deepEqual(secoes.map(links), [["https://a.invalid/1"], [], ["https://a.invalid/2"]]);
  assert.doesNotMatch(secoes[1], /item-fonte/);
});

test("contagem counts known categories in the fixed order and skips unknown ones", () => {
  assert.deepEqual(
    contagem([art("a", "noticia"), art("b", "artigo"), art("c", "artigo"), art("d", "outro"), art("e", "alerta")]),
    [
      { categoria: "artigo", n: 2, rotulo: "2 artigos" },
      { categoria: "alerta", n: 1, rotulo: "1 alerta" },
      { categoria: "noticia", n: 1, rotulo: "1 notícia" },
    ],
  );
  assert.deepEqual(contagem([]), []);
});
