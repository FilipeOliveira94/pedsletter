// Unit tests of the search (PDL-93): the text the index takes from an edition
// body (src/markdown/search-text.ts, through the real Sätteri), the index and
// the matching (src/lib/busca.ts). Every edition here is invented.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { markdownToHtml } from "satteri";
import { buscar, buscarComeco, contarLetras, enderecoItem, lerIndice, montarIndice, palavras } from "../src/lib/busca.ts";
import { regexDoses } from "../src/lib/dose.ts";
import { categorizeItems } from "../src/markdown/categorize-items.ts";
import { readerComments } from "../src/markdown/reader-comments.ts";
import { searchText } from "../src/markdown/search-text.ts";

const json = (rel) => JSON.parse(readFileSync(new URL(rel, import.meta.url), "utf8"));
const doses = json("../src/config/dose-patterns.json");
const AVISO = doses.mark;
const ASSUNTOS = new Map([["idassunto", "Marcadorassunto"]]);
const OPCOES = { dose: regexDoses(doses), doseAviso: AVISO, assuntos: ASSUNTOS };
const artigo = (titulo, resto = {}) => ({ titulo, fonte: "Periódico Fictício", tipo: "coorte", categoria: "artigo", ...resto });

/** An edition as the endpoint hands it over: the body rendered by the site's own plugins. */
function edicao(id, artigos, corpo, resto = {}) {
  const data = { astro: { frontmatter: { status: "publicado", artigos } } };
  let fm = {};
  const ler = { name: "ler", after: (_root, ctx) => void (fm = ctx.data.astro.frontmatter) };
  markdownToHtml(corpo ?? artigos.map((a) => `## ${a.titulo}\n\nTexto.`).join("\n\n"), {
    hastPlugins: [categorizeItems(ASSUNTOS), searchText, readerComments(json("../src/config/comments.json")), ler],
    data,
    fileURL: new URL(`file:///x/${id}.md`),
  });
  return { id, data: new Date(`${id.slice(0, 10)}T00:00:00Z`), status: "publicado", artigos, itens: fm.itensCorpo, textos: fm.textosBusca, ...resto };
}

const indice = (...edicoes) => lerIndice(JSON.parse(JSON.stringify(montarIndice(edicoes, OPCOES))));
/** One item per text, in one edition: item n holds texts[n - 1]. */
const doTexto = (...textos) =>
  indice(edicao("2026-12-01-resumo", textos.map((_, n) => artigo(`Zz${n + 1}`)), textos.map((t, n) => `## Zz${n + 1}\n\n${t}`).join("\n\n")));
const acha = (texto, consulta) => buscar(doTexto(texto), consulta).length === 1;

// ---- Index ---------------------------------------------------------------

test("the index holds an item's title, source, study type and body words, with its place in the edition", () => {
  const [item] = indice(
    edicao("2026-12-01-resumo", [artigo("Vacina em lactentes", { fonte: "Revista Ômega", tipo: "metanálise", categoria: "diretriz" })], "## Vacina em lactentes\n\n**Resultado:** Reduziu a *otite* média."),
  );
  assert.deepEqual({ ...item, palavras: undefined, palavrasTitulo: undefined }, {
    edicao: "2026-12-01-resumo", data: "01/12/2026", n: 1, categoria: "diretriz", fonte: "Revista Ômega", titulo: "Vacina em lactentes", palavras: undefined, palavrasTitulo: undefined, aviso: AVISO,
  });
  for (const q of ["vacina", "omega", "metanalise", "otite", "reduziu"]) assert.equal(buscar([item], q).length, 1, q);
  assert.equal(enderecoItem(item), "/edicoes/2026-12-01-resumo/#Item-1");
});

test("a withdrawn edition is not in the index, neither title nor text", () => {
  const corpo = "## Marcadortitulo\n\nMarcadorcorpo.";
  const retirada = edicao("2026-12-02-resumo", [artigo("Marcadortitulo", { fonte: "Marcadorfonte" })], corpo, { status: "retirado" });
  const publicada = edicao("2026-12-01-resumo", [artigo("Outro")], "## Outro\n\nControlepublicado.");
  const bruto = JSON.stringify(montarIndice([retirada, publicada], OPCOES)).toLowerCase();
  assert.ok(bruto.includes("controlepublicado"));
  assert.ok(!bruto.includes("marcador") && !bruto.includes("2026-12-02"));
  // Any status but "publicado" stays out, a missing one too.
  for (const status of [undefined, "", "rascunho"]) assert.deepEqual(montarIndice([{ ...publicada, status }], OPCOES).edicoes, []);
});

test("an item is found by its subjects' names, not their ids, and a withdrawn edition's are not indexed (PDL-181)", () => {
  const assuntos = new Map([["aaa-id", "Saúde mental"], ["bbb-id", "Nutrição"]]);
  const um = edicao("2026-12-01-resumo", [artigo("Um", { assuntos: ["aaa-id", "fora-da-lista"] })]);
  const retirada = edicao("2026-12-02-resumo", [artigo("Dois", { assuntos: ["bbb-id"] })], undefined, { status: "retirado" });
  const itens = lerIndice(montarIndice([um, retirada], { ...OPCOES, assuntos }));
  for (const q of ["saude mental", "Saúde Mental"]) assert.equal(buscar(itens, q).length, 1, q);
  for (const q of ["aaa", "fora da lista", "nutricao"]) assert.equal(buscar(itens, q).length, 0, q);
});

test("the matching rules apply to subject names too (PDL-228, PDL-181)", () => {
  const assuntos = new Map([["aaa-id", "Doenças raras"], ["bbb-id", "Saúde mental"]]);
  const um = edicao("2026-12-01-resumo", [artigo("Um", { assuntos: ["aaa-id"] }), artigo("Dois", { assuntos: ["bbb-id"] })]);
  const itens = lerIndice(montarIndice([um], { ...OPCOES, assuntos }));
  assert.deepEqual(buscar(itens, "doença raro").map((i) => i.n), [1]);
  assert.equal(buscar(itens, "saude k").length, 0);
  assert.deepEqual(buscarComeco(itens, "saude m")?.itens.map((i) => i.n) ?? buscar(itens, "saude m").map((i) => i.n), [2]);
  assert.equal(buscar(itens, "doenças r").length, 0);
  assert.deepEqual(buscarComeco(itens, "doenças r").itens.map((i) => i.n), [1]);
});

test("reader comments, subject ids, edition tags and the template's own text are not in the index", () => {
  const e = edicao(
    "2026-12-01-resumo",
    [artigo("Um", { url: "https://exemplo.invalid/a", assuntos: ["idassunto"], comentarios: [{ texto: "Marcadorcomentario." }] })],
    "Aberturafora.\n\n## Um\n\n**Por que importa:** Controle.\n**O que foi feito:** Ensaio.\n**Limitações:** Poucos casos.\n\n**Resultado:** Bom.\n\nFonte: <https://exemplo.invalid/a>",
    { tags: ["marcadortag"] },
  );
  const [item] = indice(e);
  assert.ok(item.palavras.includes("controle") && item.palavras.includes("ensaio") && item.palavras.includes("casos"));
  for (const fora of ["marcadorcomentario", "idassunto","marcadortag", "aberturafora", "importa", "resultado", "limitacoes", "voltar", "lista", "fonte", "https", "invalid"]) {
    assert.ok(!item.palavras.includes(fora), fora);
  }
  // The same word in the item's own sentence does count.
  assert.ok(acha("**Resultado:** o resultado foi bom.", "resultado"));
  assert.ok(!acha("**Resultado:** foi bom.", "resultado"));
  // A bold opening that is no label is text.
  assert.ok(acha("**Asma** grave.", "asma"));
});

test("words of neighbouring blocks do not run together, and inline marks do not split one", () => {
  const [item] = indice(edicao("2026-12-01-resumo", [artigo("Um")], "## Um\n\nprimeiro\n\n- segundo\n- ter**ceiro**\n\n| a | b |\n| --- | --- |\n| quarto | quinto |"));
  for (const p of ["primeiro", "segundo", "terceiro", "quarto", "quinto"]) assert.ok(item.palavras.includes(p), p);
});

test("an item with no section in the body is found by its title and links to its edition", () => {
  const [item] = buscar(indice(edicao("2026-12-01-resumo", [artigo("Asma grave")], "## Outro título\n\nTexto.")), "asma");
  assert.equal(enderecoItem(item), "/edicoes/2026-12-01-resumo/");
});

test("each dose in a title is marked, and the mark's words do not match", () => {
  const itens = indice(edicao("2026-12-01-resumo", [artigo("Uso de 5 mg/kg em dose única")]));
  assert.equal(itens[0].titulo, `Uso de 5 mg/kg (${AVISO}) em dose única`);
  assert.equal(buscar(itens, "confira").length, 0);
  assert.equal(buscar(itens, "dose unica").length, 1);
});

test("the words are stored once, sorted, without the title's", () => {
  const { edicoes } = montarIndice([edicao("2026-12-01-resumo", [artigo("Asma")], "## Asma\n\nZinco e asma, zinco e bebê.")], OPCOES);
  assert.equal(edicoes[0].itens[0][4], "bebe coorte e ficticio periodico zinco");
});

test("a damaged or hostile index gives only well-formed items", () => {
  const bom = ["2026-12-01-resumo", "01/12/2026", [[1, "artigo", "Fonte", "Título", "asma"]]];
  const de = ([id, data, itens]) => ({ id, data, itens });
  assert.equal(lerIndice({ aviso: AVISO, edicoes: [de(bom)] }).length, 1);
  for (const ruim of [null, 1, "x", [], {}, { edicoes: 1 }, { edicoes: [] }]) assert.throws(() => lerIndice(ruim), /search index/, JSON.stringify(ruim));
  for (const id of ["../x", "2026-12-01/x", "javascript:alert(1)", "2026-12-01\"x", "", 5, null]) {
    assert.throws(() => lerIndice({ aviso: AVISO, edicoes: [de([id, bom[1], bom[2]])] }), /search index/, String(id));
  }
  const com = (item) => lerIndice({ aviso: AVISO, edicoes: [de([bom[0], bom[1], [item, bom[2][0]]])] });
  for (const item of [null, [], ["1", "artigo", "F", "T", "p"], [-1, "artigo", "F", "T", "p"], [1.5, "artigo", "F", "T", "p"], [1, "artigo", "F", 5, "p"]]) {
    assert.equal(com(item).length, 1, JSON.stringify(item));
  }
  // An unknown category reaches no class name.
  for (const c of ["x onclick=1", "__proto__", "constructor", null]) assert.equal(com([2, c, "F", "T", "p"])[0].categoria, null);
});

// ---- Matching ------------------------------------------------------------

test("everyday words match across plural, ending, accent and capitals", () => {
  const pares = [
    ["vacina", "vacinas"], ["criança", "crianças"], ["infecção", "infecções"], ["lesão", "lesões"], ["pulmão", "pulmões"], ["pressão", "pressões"],
    ["neonatal", "neonatais"], ["viral", "virais"], ["hospital", "hospitais"], ["variável", "variáveis"], ["infantil", "infantis"], ["febril", "febris"],
    ["jovem", "jovens"], ["imagem", "imagens"], ["dor", "dores"], ["tumor", "tumores"], ["mês", "meses"], ["síntese", "sínteses"], ["mãe", "mães"],
    ["respiratório", "respiratória"], ["asmático", "asmáticas"], ["adolescente", "adolescentes"], ["febre", "febres"], ["vez", "vezes"],
  ];
  for (const [um, varios] of pares) {
    for (const [texto, consulta] of [[um, varios], [varios, um], [um, um], [varios, varios]]) assert.ok(acha(`O ${texto} aqui.`, consulta), `${consulta} finds ${texto}`);
  }
  for (const [texto, consulta] of [
    ["Infecção", "infeccao"], ["infeccao", "infecção"], ["ANVISA", "anvisa"], ["asma", "ASMA"], ["recém-nascido", "recem nascido"], ["recém-nascidos", "recém-nascido"],
    ["GLP-1", "glp-1"], ["vitamina D", "vitamina d"], ["hepatite B", "hepatite b"], ["atrofia 5q", "5q"], ["Covid-19", "covid 19"], ["5 mg", "5mg"], ["5mg", "5 mg"], ["um dia", "dias"], ["um bem", "bens"], ["três", "tres"], ["prescrição", "pres"], ["bronquiolite", "bronqui"], ["H5N1", "h5n1"], ["a\u0301cido", "ácido"],
  ]) {
    assert.ok(acha(`Texto ${texto}.`, consulta), `${consulta} finds ${texto}`);
  }
});

test("words that must not match", () => {
  for (const [texto, consulta] of [
    ["meningite", "menina"], ["receptor", "recém"], ["malária", "mais"], ["visita", "visão"], ["150 crianças", "15"], ["2026", "20"],
    ["asma", "asmma"], ["vacina", "acina"],
    ["transversal", "três"], ["treinamento", "três"], ["primeiro", "pres"], ["diagnóstico", "dias"], ["mesmo", "meses"], ["dormir", "dores"], ["50 mg", "5mg"],
    ["vitamina de uso", "vitamina d"], ["3 dias", "3d"], ["5 que", "5q"], ["criança com febre", "criança asma"],
  ]) {
    assert.ok(!acha(`Texto ${texto}.`, consulta), `${consulta} does not find ${texto}`);
  }
});

test("every word must be in the item, in any order, in the title or the text", () => {
  const itens = doTexto("Asma em criança.", "Asma em adulto.", "Febre em criança.");
  assert.deepEqual(buscar(itens, "criança asma").map((i) => i.n), [1]);
  assert.deepEqual(buscar(itens, "asma").map((i) => i.n), [1, 2]);
  assert.deepEqual(buscar(itens, "zz3 febre").map((i) => i.n), [3]);
});

test("title matches come first, then the newest edition, then the edition's order", () => {
  const itens = indice(
    edicao("2026-12-01-resumo", [artigo("Um"), artigo("Asma antiga")], "## Um\n\nAsma.\n\n## Asma antiga\n\nTexto."),
    edicao("2026-12-09-resumo", [artigo("Dois"), artigo("Três")], "## Dois\n\nAsma.\n\n## Três\n\nAsma."),
    edicao("2026-12-05-resumo", [artigo("Asma nova")]),
  );
  assert.deepEqual(buscar(itens, "asma").map((i) => i.titulo), ["Asma nova", "Asma antiga", "Dois", "Três", "Um"]);
});

test("odd queries neither throw nor match everything", () => {
  const itens = doTexto("Texto a+b (c) [d] constructor.", "Outro.");
  for (const q of ["", " ", "...", "-", "🙂", "()", "\\", "*", "\u0301", "\ud800", "__proto__", "<img src=x onerror=alert(1)>", ".*", "[", "a".repeat(10_000), "zq ".repeat(5_000)]) {
    assert.deepEqual(buscar(itens, q), [], JSON.stringify(q.slice(0, 20)));
  }
  assert.equal(buscar(itens, "(texto)").length, 1);
  assert.equal(buscar(itens, "constructor").length, 1);
});

test("letters counted for the minimum are letters and digits only", () => {
  assert.deepEqual(["", " a ", "a-", "ab", "é1", "🙂🙂"].map(contarLetras), [0, 1, 1, 2, 2, 0]);
  assert.deepEqual(palavras("Recém-nascido: 2,5 kg"), ["recem", "nascido", "2.5", "kg"]);
});

test("the search text plugin runs right after the items are cut", () => {
  const config = readFileSync(new URL("../astro.config.mjs", import.meta.url), "utf8");
  assert.match(config, /hastPlugins:\s*\[categorizar,\s*searchText,/);
});

// ---- Decimals, short words, the last letter, the dose mark (PDL-228) -------

test("a decimal finds only items that hold that number, typed with a comma or a dot", () => {
  const itens = doTexto("Razão de 0,5 no grupo.", "Foram 0 casos em 5 dias.", "IC de 0.5 a 2,55.", "Peso de 2,5kg.", "Dose de 2.5 mg.", "Valor 12,5 e 0,50.");
  const achados = (q) => buscar(itens, q).map((i) => i.n);
  assert.deepEqual(achados("0,5"), [1, 3]);
  assert.deepEqual(achados("0.5"), [1, 3]);
  for (const q of ["2,5", "2.5", "2,5mg", "2.5 mg"]) assert.deepEqual(achados(q), q.endsWith("mg") ? [5] : [4, 5], q);
  assert.deepEqual(achados("5"), [2], "a whole number is not half of a decimal");
  // A decimal half typed may still become one.
  assert.deepEqual(achados("2,"), [3, 4, 5]);
  assert.deepEqual(achados("0."), [1, 2, 3, 6]);
  assert.ok(acha("Vírus H1N1pdm.", "h1n1,"), "a comma after a name does not end it");
  assert.equal(buscar(indice(edicao("2026-12-01-resumo", [artigo("Escore 3,5 em lactentes")])), "3.5").length, 1);
  assert.deepEqual(palavras("Recém-nascido: 2,5 kg"), ["recem", "nascido", "2.5", "kg"]);
  assert.equal(contarLetras("2,5"), 2);
});

test("singular and plural of país and of an unstressed -il find the same items", () => {
  for (const [um, varios] of [["país", "países"], ["difícil", "difíceis"], ["útil", "úteis"], ["fácil", "fáceis"]]) {
    for (const [texto, consulta] of [[um, varios], [varios, um], [um, um], [varios, varios]]) assert.ok(acha(`O ${texto} aqui.`, consulta), `${consulta} finds ${texto}`);
  }
  assert.ok(!acha("O pai chegou.", "países") && !acha("O pai chegou.", "país"));
});

test("the listed short words match across gender", () => {
  for (const radical of ["agud", "alt", "baix", "curt", "long", "nov", "rar", "sadi", "mist", "ativ", "médic", "menin"]) {
    for (const a of ["o", "a", "os", "as"]) {
      for (const b of ["o", "a", "os", "as"]) assert.ok(acha(`Um ${radical}${a} aqui.`, radical + b), `${radical}${b} finds ${radical}${a}`);
    }
  }
});

test("short words that must not match", () => {
  for (const [um, outro] of [["caso", "casa"], ["modo", "moda"], ["pele", "pelo"], ["mama", "mamo"], ["tipo", "tipa"], ["rim", "rio"]]) {
    assert.ok(!acha(`O ${um} aqui.`, outro) && !acha(`O ${outro} aqui.`, um), `${um} / ${outro}`);
  }
  for (const [texto, consulta] of [["nove", "novo"], ["novo", "nove"], ["diagnóstico", "dias"], ["dormir", "dores"], ["mesmo", "meses"], ["pai", "pais"], ["altera", "alto"], ["papilomavírus", "papéis"]]) {
    assert.ok(!acha(`Texto ${texto}.`, consulta), `${consulta} does not find ${texto}`);
  }
});

test("a lone last letter that matches nothing is read as the beginning of a word", () => {
  const itens = doTexto("Choque séptico.", "Vitamina D em falta.", "Vitamina de uso.");
  assert.equal(buscar(itens, "choque s").length, 0);
  const comeco = buscarComeco(itens, "choque s");
  assert.equal(comeco.letra, "s");
  assert.deepEqual(comeco.itens.map((i) => i.n), [1]);
  // Typed one letter at a time, something shows at every step.
  for (const q of ["choque septico", "vitamina d"]) {
    for (let i = 2; i <= q.length; i++) {
      const parte = q.slice(0, i);
      assert.ok(buscar(itens, parte).length || buscarComeco(itens, parte), parte);
    }
  }
  // The letter D is a whole word while an item has it.
  assert.deepEqual(buscar(itens, "vitamina d").map((i) => i.n), [2]);
  assert.equal(buscarComeco(itens, "vitamina d"), undefined);
  // A finished word (a space after it), a letter glued to a number, or nothing either way.
  for (const q of ["choque s ", "choque 5s", "choque k", "choque", "s choque"]) assert.equal(buscarComeco(itens, q), undefined, JSON.stringify(q));
});

test("a title copied from a page finds its item, with or without the dose mark", () => {
  const titulo = "Uso de 5 mg/kg em dose única";
  const itens = indice(edicao("2026-12-01-resumo", [artigo(titulo)]));
  // The popup's text has the parentheses; a page draws them with CSS, so a copy of it has none.
  for (const q of [titulo, itens[0].titulo, `Uso de 5 mg/kg ${AVISO} em dose única`, `Uso de 5 mg/kg (${AVISO.toUpperCase()}) em dose única`]) {
    assert.equal(buscar(itens, q).length, 1, q);
  }
  // Marks do not use up the length a query may have.
  assert.equal(buscar(itens, `${`(${AVISO}) `.repeat(20)}dose unica`).length, 1);
});
