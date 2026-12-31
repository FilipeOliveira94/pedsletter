// Unit tests for the corrections log (PDL-163), run by `make test`.
import assert from "node:assert/strict";
import { test } from "node:test";
import { correcoes, retiradas } from "../src/lib/correcoes.ts";

const dia = (d) => new Date(`${d}T00:00:00Z`);
const ed = (id, corrigida = [], motivoRetirada) => ({
  id,
  data: {
    data: dia(id),
    status: motivoRetirada ? "retirado" : "publicado",
    motivoRetirada,
    correcoes: corrigida.map((d) => ({ data: dia(d), motivo: `${id} em ${d}` })),
  },
});

test("a withdrawn edition shows its reason and none of its earlier corrections", () => {
  const todas = [ed("2026-12-02", ["2026-12-03"], "Erro A."), ed("2026-12-09", [], "Erro B."), ed("2026-12-11")];
  assert.deepEqual(retiradas(todas), [
    { edicao: dia("2026-12-09"), motivo: "Erro B." },
    { edicao: dia("2026-12-02"), motivo: "Erro A." },
  ]);
  assert.deepEqual(correcoes(todas), []);
});

test("every correction is listed, the latest first, then the newest edition", () => {
  const todas = [ed("2026-12-02", ["2026-12-05", "2026-12-20"]), ed("2026-12-04", ["2026-12-05"]), ed("2026-12-11")];
  const certo = ["2026-12-02 em 2026-12-20", "2026-12-04 em 2026-12-05", "2026-12-02 em 2026-12-05"];
  assert.deepEqual(correcoes(todas).map((c) => c.motivo), certo);
  assert.deepEqual(correcoes(todas.toReversed()).map((c) => c.motivo), certo);
  assert.deepEqual(retiradas(todas), []);
});
