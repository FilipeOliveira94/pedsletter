// Unit tests for the share row (PDL-162): the WhatsApp link of
// src/lib/compartilhar.ts and the size of public/compartilhar.js.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { gzipSync } from "node:zlib";
import { linkWhatsApp } from "../src/lib/compartilhar.ts";
import { regexDoses } from "../src/lib/dose.ts";
import { marcarDoses } from "../src/lib/feed.ts";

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

test("the share script is under 1 kB gzip", () => {
  const size = gzipSync(read("public/compartilhar.js")).length;
  assert.ok(size > 100 && size < 1000, `${size} B gzip`);
});
