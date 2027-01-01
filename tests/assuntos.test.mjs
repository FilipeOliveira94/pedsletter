// Subject pages and counts (PDL-181): src/lib/assuntos.ts. Every edition here
// is invented.
import assert from "node:assert/strict";
import { test } from "node:test";
import { contagemAssuntos, enderecoAssunto, itensDoAssunto } from "../src/lib/assuntos.ts";

const artigo = (titulo, assuntos, categoria = "artigo") => ({ titulo, categoria, assuntos });
const edicao = (id, artigos, status = "publicado", itens = []) => ({
  edicao: { id, data: { data: new Date(`${id.slice(0, 10)}T00:00:00Z`), status, artigos } },
  itens,
});

const todas = [
  edicao("2026-12-01-resumo", [artigo("Antiga", ["sono"])]),
  edicao("2026-12-03-resumo", [artigo("Nova um", ["sono", "saude-mental"], "alerta"), artigo("Fora", []), artigo("Nova dois", ["sono"])], "publicado", [
    { id: "Item-1", artigo: 0 },
  ]),
  edicao("2026-12-05-resumo", [artigo("Retirada", ["sono", "nutricao"])], "retirado"),
];

test("a subject's items come newest first, in edition order, without withdrawn editions", () => {
  assert.deepEqual(
    itensDoAssunto("sono", todas).map((i) => [i.titulo, i.categoria, i.href]),
    [
      ["Nova um", "alerta", "/edicoes/2026-12-03-resumo/#Item-1"],
      ["Nova dois", "artigo", "/edicoes/2026-12-03-resumo/"],
      ["Antiga", "artigo", "/edicoes/2026-12-01-resumo/"],
    ],
  );
  assert.deepEqual(itensDoAssunto("saude-mental", todas).map((i) => i.titulo), ["Nova um"]);
  assert.deepEqual(itensDoAssunto("nutricao", todas), []);
});

test("counts hold the listed subjects that have an item, by name", () => {
  const lista = new Map([["sono", "Sono"], ["saude-mental", "Saúde mental"], ["saude-digital", "Saúde digital"], ["nutricao", "Nutrição"]]);
  const artigos = [artigo("a", ["sono", "sono", "saude-mental"]), artigo("b", ["sono", "marcador", "saude-digital"])];
  assert.deepEqual(contagemAssuntos(artigos, lista), [
    { id: "saude-digital", nome: "Saúde digital", n: 1 },
    { id: "saude-mental", nome: "Saúde mental", n: 1 },
    { id: "sono", nome: "Sono", n: 2 },
  ]);
  assert.equal(enderecoAssunto("sono"), "/assuntos/sono/");
});
