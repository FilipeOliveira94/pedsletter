// Unit tests for the lists of the Fontes page (PDL-159): src/lib/fontes.ts and
// the display text of src/config/sources.json.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { linkFeedback } from "../src/lib/feedback.ts";
import { organizacoes, periodicos } from "../src/lib/fontes.ts";

const config = (name) => JSON.parse(readFileSync(new URL(`../src/config/${name}`, import.meta.url), "utf8"));
const sources = config("sources.json");
const feedback = config("feedback.json");
const tier2 = (...entradas) => ({ tier1: { journals: [] }, tier2: entradas });

test("every journal and every domain of the config is listed once, in order", () => {
  assert.deepEqual(periodicos(sources).map((f) => f.nome), sources.tier1.journals.map((j) => j.name));
  const orgs = organizacoes(sources);
  assert.deepEqual(orgs.flatMap((f) => f.dominios), sources.tier2.map((e) => e.domain));
  assert.equal(new Set(orgs.map((f) => f.nome)).size, orgs.length);
});

test("entries with the same nome become one organization with both domains", () => {
  const aap = organizacoes(sources).filter((f) => f.dominios.includes("aap.org"));
  assert.deepEqual(aap.map((f) => f.dominios), [["aap.org", "publications.aap.org"]]);
});

test("a source without its text, or with two texts, stops the build", () => {
  assert.throws(() => periodicos({ tier1: { journals: [{ name: "Revista X" }] }, tier2: [] }), /Revista X has no escopo/);
  assert.throws(() => organizacoes(tier2({ domain: "x.org", escopo: "Alertas" })), /x\.org has no nome/);
  assert.throws(() => organizacoes(tier2({ domain: "x.org", nome: "X", escopo: " " })), /x\.org has no escopo/);
  assert.throws(
    () => organizacoes(tier2({ domain: "x.org", nome: "X", escopo: "A" }, { domain: "y.org", nome: "X", escopo: "B" })),
    /X has two different escopo or site/,
  );
  assert.throws(() => organizacoes(tier2({ domain: "x.org", nome: "X", escopo: "A", site: "javascript:alert(1)" })), /not https/);
});

test("a source without a site is listed with none", () => {
  assert.equal(organizacoes(tier2({ domain: "x.org", nome: "X", escopo: "A" }))[0].site, undefined);
});

test("a link carries the source's name through & and accents; a suggestion carries none", () => {
  const pagina = "https://pedsletter.com.br/fontes/";
  for (const { nome } of [...periodicos(sources), ...organizacoes(sources)]) {
    const url = new URL(linkFeedback(feedback, { pagina, assunto: "fonte", fonte: nome }));
    assert.equal(url.searchParams.get(feedback.campos.fonte), nome);
    assert.equal(url.searchParams.get(feedback.campos.assunto), "Comentar ou sugerir uma fonte");
  }
  const sugestao = new URL(linkFeedback(feedback, { pagina, assunto: "fonte" }));
  assert.equal(sugestao.searchParams.has(feedback.campos.fonte), false);
});
