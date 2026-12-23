// Unit tests for "Relacionadas" and the category lists (PDL-92), run by
// `make test`. Tags are free text the model wrote, so case, accents, spacing
// and repeats must not change the result.
import assert from "node:assert/strict";
import { test } from "node:test";
import { itensDaCategoria, lerItensCorpo } from "../src/lib/categorias.ts";
import { chaveTag, relacionadas } from "../src/lib/relacionadas.ts";

const ed = (id, tags, categorias, status = "publicado") => ({
  id,
  data: { data: new Date(`${id}T00:00:00Z`), status, tags, artigos: categorias.map((categoria, i) => ({ categoria, titulo: `${id}/${i}` })) },
});
const ids = (atual, todas) => relacionadas(atual, todas).map((e) => e.id);

test("a tag compares without case, accents, Unicode form or spacing", () => {
  assert.equal(chaveTag("Cólica  infantil "), "colica infantil");
  assert.equal(chaveTag("co\u0301lica infantil"), chaveTag("cólica infantil"));
  assert.notEqual(chaveTag("anestesia"), chaveTag("anestesia pediátrica"));
});

test("shared tags come before shared categories, and those before the date", () => {
  const atual = ed("2026-12-20", ["vsr", "asma"], ["artigo", "alerta"]);
  const todas = [
    ed("2026-12-18", [], ["artigo", "alerta"]),
    ed("2026-12-16", ["vsr"], ["artigo"]),
    ed("2026-12-14", ["VSR"], ["artigo", "alerta"]),
    ed("2026-12-12", ["asma", "vsr"], ["noticia"]),
    atual,
  ];
  assert.deepEqual(ids(atual, todas), ["2026-12-12", "2026-12-14", "2026-12-16"]);
});

test("equal scores put the newest first, whatever the input order, three at most", () => {
  const atual = ed("2026-12-20", ["vsr"], ["artigo"]);
  const outras = ["2026-12-01", "2026-12-21", "2026-12-09", "2026-12-11"].map((d) => ed(d, ["vsr"], ["artigo"]));
  const certo = ["2026-12-21", "2026-12-11", "2026-12-09"];
  assert.deepEqual(ids(atual, outras), certo);
  assert.deepEqual(ids(atual, outras.toReversed()), certo);
});

test("the edition itself, withdrawn editions and unrelated ones are left out", () => {
  const atual = ed("2026-12-20", ["vsr"], ["artigo"]);
  const todas = [atual, ed("2026-12-18", ["vsr"], ["artigo"], "retirado"), ed("2026-12-16", ["asma"], ["noticia"])];
  assert.deepEqual(ids(atual, todas), []);
});

test("repeats, blank tags and unknown categories do not count", () => {
  const atual = ed("2026-12-20", ["vsr", "asma", " "], ["outro"]);
  const todas = [
    ed("2026-12-18", ["vsr", "VSR", "vsr"], ["noticia"]),
    ed("2026-12-16", ["vsr", "asma"], ["noticia"]),
    ed("2026-12-14", ["", "  "], ["outro"]),
  ];
  assert.deepEqual(ids(atual, todas), ["2026-12-16", "2026-12-18"]);
});

test("the body's items are read only when well formed", () => {
  const bom = { id: "Item-1", titulo: "A", categoria: "artigo", artigo: 0 };
  assert.deepEqual(lerItensCorpo([bom]), [bom]);
  assert.deepEqual(lerItensCorpo([{ ...bom, categoria: "outro", artigo: -1 }]), [{ ...bom, categoria: null, artigo: null }]);
  for (const ruim of [undefined, null, "x", [null], [{ ...bom, id: 'Item-1" x' }], [{ ...bom, titulo: 3 }]]) {
    assert.deepEqual(lerItensCorpo(ruim), []);
  }
});

test("a category lists its items newest edition first, in edition order, with anchors", () => {
  const nova = ed("2026-12-20", [], ["artigo", "alerta", "artigo"]);
  const velha = ed("2026-12-18", [], ["artigo"]);
  const corpo = (id, artigo) => ({ id, titulo: "t", categoria: "artigo", artigo });
  const todas = [
    { edicao: velha, itens: [] },
    { edicao: nova, itens: [corpo("Item-1", 2), corpo("Item-2", 0)] },
    { edicao: ed("2026-12-22", [], ["artigo"], "retirado"), itens: [] },
  ];
  assert.deepEqual(
    itensDaCategoria("artigo", todas).map((i) => [i.edicao.id, i.titulo, i.href]),
    [
      ["2026-12-20", "2026-12-20/0", "/edicoes/2026-12-20/#Item-2"],
      ["2026-12-20", "2026-12-20/2", "/edicoes/2026-12-20/#Item-1"],
      ["2026-12-18", "2026-12-18/0", "/edicoes/2026-12-18/"],
    ],
  );
  assert.deepEqual(itensDaCategoria("noticia", todas), []);
});
