// Unit tests of the reader comments under an item (PDL-160), through the real
// Sätteri: src/markdown/reader-comments.ts. Every comment is invented.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { markdownToHtml } from "satteri";
import { categorizeItems } from "../src/markdown/categorize-items.ts";
import { readerComments, rotuloComentario } from "../src/markdown/reader-comments.ts";

const config = JSON.parse(readFileSync(new URL("../src/config/comments.json", import.meta.url), "utf8"));
const CORPO = "Abertura.\n\n## Um\n\nTexto.\n\n## Dois\n\nOutro.";
const render = (artigos, resto = {}, md = CORPO) =>
  markdownToHtml(md, {
    hastPlugins: [categorizeItems(), readerComments(config)],
    data: { astro: { frontmatter: { status: "publicado", artigos, ...resto } } },
    fileURL: new URL("file:///x/2026-12-21-resumo.md"),
  }).html;
const item = (html, n) => html.slice(html.indexOf(`id="Item-${n}"`)).split("</section>")[0];

test("a comment shows under its own item, after the source, with the note above and the label below", () => {
  const html = render([
    { titulo: "Dois", fonte: "Fonte B", url: "https://exemplo.invalid/b", comentarios: [{ texto: " Boa. ", uf: "SP" }, { texto: "Outra." }] },
    { titulo: "Um", comentarios: [{ texto: "Do um.", uf: "TO" }] },
  ]);
  const [um, dois] = [item(html, 1), item(html, 2)];
  assert.ok(um.includes("<p>Do um.</p>") && !um.includes("Boa."));
  assert.ok(dois.indexOf("item-fonte") < dois.indexOf('class="comentarios"'));
  assert.ok(dois.indexOf(config.nota) < dois.indexOf("<p>Boa.</p>"));
  assert.deepEqual([...dois.matchAll(/<figcaption>(.*?)<\/figcaption>/g)].map((m) => m[1]), ["Comentário de leitor — médico, SP", "Comentário de leitor"]);
  assert.deepEqual([...html.matchAll(/<h3 id="([^"]*)"/g)].map((m) => m[1]), ["Item-1-comentarios", "Item-2-comentarios"]);
});

test("every state gives its own label", () => {
  assert.equal(config.ufs.length, 27);
  for (const uf of config.ufs) assert.equal(rotuloComentario(uf, config), `Comentário de leitor — médico, ${uf}`);
  assert.equal(rotuloComentario(undefined, config), "Comentário de leitor");
});

test("markup, Markdown and every form of link come out as text", () => {
  for (const texto of [
    "<script>alert(1)</script>", '<img src=x onerror="a()">', "[x](https://exemplo.invalid)", "[x][1] [1]: https://exemplo.invalid",
    "<https://exemplo.invalid>", "https://exemplo.invalid www.exemplo.invalid", "**b** _i_ # t", "</p></section><b>", "&lt;b&gt;",
  ]) {
    const bloco = render([{ titulo: "Um", comentarios: [{ texto }] }]).match(/<blockquote><p>(.*?)<\/p><\/blockquote>/s)?.[1];
    assert.ok(bloco && !bloco.includes("<"), texto);
    const lido = bloco.replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&amp;/g, "&");
    assert.equal(lido, texto);
  }
});

test("an edition without comments, or a withdrawn one, shows no block", () => {
  assert.ok(!render([{ titulo: "Um" }, { titulo: "Dois" }]).includes("comentario"));
  assert.ok(!render([{ titulo: "Um", comentarios: [{ texto: "a" }] }], { status: "retirado" }).includes("comentario"));
});

test("a comment that would be lost, or has a wrong shape, stops the build without its text", () => {
  for (const [artigo, motivo] of [
    [{ titulo: "Sem par", comentarios: [{ texto: "Segredo" }] }, /no section/],
    [{ titulo: "Um", comentarios: [{ texto: "Segredo", uf: "Recife" }] }, /not a state/],
    [{ titulo: "Um", comentarios: [{ texto: "Segredo", uf: null }] }, /not a state/],
    [{ titulo: "Um", comentarios: [{ texto: "Segredo", cidade: "Recife" }] }, /texto and uf only/],
    [{ titulo: "Um", comentarios: [null] }, /texto and uf only/],
    [{ titulo: "Um", comentarios: "Segredo" }, /non-empty list/],
    [{ titulo: "Um", comentarios: [] }, /non-empty list/],
  ]) {
    assert.throws(() => render([artigo]), (e) => motivo.test(e.message) && !/Segredo|Recife/.test(e.message));
  }
});
