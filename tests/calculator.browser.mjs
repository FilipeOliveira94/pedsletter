// Browser test of the <Calculator> component (PDL-54), run by
// `make calc-browser` after `make build` and `make fixture-check`. Not named
// *.test.mjs, so `make test` (which runs before any build) skips it.
//
// It serves dist-fixtures/ from a local server that sends, for each path, the
// Content-Security-Policy the built _headers gives it as Cloudflare applies it
// (scripts/site_check.py --csp-for, PDL-57; a fixture page takes the policy of
// its /calculadoras/ path), and drives Chromium (Playwright) with the keyboard
// only. axe-core checks each state. The production build (dist/) is served and
// checked too: no fixture page reaches it, a calculator page loads the theme
// script (PDL-173) and its own, and each real calculator gives its published
// example (PDL-61). The privacy tests (PDL-57) prove that no typed value
// leaves the browser: no request, no storage, nothing in the URL, each check
// with a positive control.
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { after, before, describe, test } from "node:test";
import { chromium } from "playwright";
import { axe, cspFor, prod, scriptsOf, serve, site } from "./browser-site.mjs";

// The policy a calculator page needs: scripts from the site only, no inline
// script, no connection, no form submission (public/_headers, PDL-57).
const CALC_CSP = "script-src 'self'; script-src-attr 'none'; connect-src 'none'; form-action 'none'";

// The calculators of the production build (PDL-61), each with a published case
// of its cases.json typed with a decimal comma where it has one.
const REAL = [
  {
    id: "superficie-corporal",
    title: "Superfície corporal",
    chosen: ["Fórmula: Mosteller"],
    peso: "18",
    altura: "106",
    outputs: ["0,73 m²"],
    steps: ["Superfície corporal = √(altura × peso ÷ 3600): 0,73 m²"],
  },
  {
    id: "imc",
    title: "Índice de massa corporal (IMC)",
    peso: "16,9",
    altura: "105,4",
    outputs: ["15,2 kg/m²"],
    steps: ["Altura² = (altura ÷ 100)²: 1,1109 m²", "IMC = peso ÷ altura²: 15,2 kg/m²"],
  },
  {
    id: "hidratacao-manutencao",
    title: "Hidratação de manutenção (Holliday-Segar)",
    peso: "23",
    outputs: ["1560 mL/dia", "65 mL/h"],
    steps: [
      "Primeiros 10 kg = 10 kg × 100: 1000 mL/dia",
      "De 10 a 20 kg = 10 kg × 50: 500 mL/dia",
      "Acima de 20 kg = 3 kg × 20: 60 mL/dia",
      "Volume por dia = soma das faixas: 1560 mL/dia",
      "Volume por hora = volume por dia ÷ 24: 65,0 mL/h",
    ],
    // Water volumes, the only per-kg or per-day text a calculator page may show (Filipe, PDL-58).
    volumes: /\d+ mL\/kg por dia|\d+ mL\/dia/g,
  },
  {
    id: "idade-corrigida",
    title: "Idade corrigida do prematuro",
    chosen: ["Calcular a partir de: Datas"],
    fill: { semanas: "32", diasGestacao: "0", nascimento: "2026-08-01", avaliacao: "2026-11-01" },
    outputs: ["1 mês"],
    inputs: [
      "Idade gestacional ao nascer: 32 semanas",
      "Dias além das semanas (0 a 6): 0 dias",
      "Nascimento: 01/08/2026",
      "Avaliação: 01/11/2026",
    ],
    steps: [
      "Faltaram para 40 semanas = 280 dias − 224 dias de gestação: 56 dias",
      "Data em que completaria 40 semanas = nascimento + 56 dias: 26/09/2026",
      "Dessa data até a avaliação: 36 dias",
      "Meses completos no calendário: 1 mês",
    ],
  },
  {
    id: "perda-de-peso-rn",
    title: "Perda de peso do recém-nascido",
    // Field id, label, text typed and unit, for a calculator without "peso" and "altura".
    fields: [
      ["nascimento", "Peso de nascimento", "3,5", "kg"],
      ["atual", "Peso atual", "3,15", "kg"],
      ["idade", "Idade em dias completos (5 dias = 120 horas)", "5", "dias"],
    ],
    outputs: ["10,0 %"],
    steps: [
      "Diferença = peso de nascimento − peso atual: 0,350 kg",
      "Perda de peso = diferença × 100 ÷ peso de nascimento: 10,00 %",
    ],
  },
  {
    id: "tfg-schwartz",
    title: "TFG estimada (Schwartz, 1 a 16 anos)",
    fields: [
      ["altura", "Altura", "117", "cm"],
      ["creatinina", "Creatinina sérica (rastreável a IDMS)", "0,69", "mg/dL"],
    ],
    outputs: ["70 mL/min/1,73 m²"],
    steps: ["TFG estimada = 0,413 × 117 cm ÷ 0,69 mg/dL: 70 mL/min/1,73 m²"],
    // The creatinine unit, a lab concentration and not a dose (PDL-70).
    volumes: /mg\/dL/g,
  },
];
/** The target height page (PDL-69): the child's sex and two heights, so it has its own tests below. */
const ALVO = { id: "altura-alvo", title: "Altura-alvo" };
/** Every calculator page of the production build. */
const PAGES = [...REAL, ALVO];
/** The calculators that take weight and height, with the same limits. */
const WEIGHT_HEIGHT = REAL.filter((c) => c.altura !== undefined);
/** A published case of each formula, as typed and as shown (PDL-172). */
const FORMULAS = [
  { id: "mosteller", label: "Mosteller", peso: "18", altura: "106", output: "0,73 m²" },
  { id: "dubois", label: "DuBois", peso: "74", altura: "166", output: "1,82 m²" },
  { id: "haycock", label: "Haycock", peso: "14,2", altura: "92", output: "0,61 m²" },
  { id: "gehanGeorge", label: "Gehan-George", peso: "74", altura: "166", output: "1,87 m²" },
];
/** BMI category names, which no calculator page or result may show (PDL-61). */
const CATEGORY = /sobrepeso|obesidade|obeso|magreza|eutr[oó]fi|baixo peso|abaixo do peso|acima do peso|peso (?:normal|adequado|saudável)/i;
const realUrl = (id) => `${prodOrigin}/calculadoras/${id}/`;

let server;
let prodServer;
let origin;
let prodOrigin;
let browser;

before(async () => {
  assert.ok(existsSync(join(site, "teste/calculadoras/demo/index.html")), "run make fixture-check first");
  // The fixture pages run under exactly the shipped calculator policy.
  assert.equal(cspFor("/teste/calculadoras/demo/"), CALC_CSP);
  server = await serve(site);
  prodServer = await serve(prod);
  origin = `http://127.0.0.1:${server.address().port}`;
  prodOrigin = `http://127.0.0.1:${prodServer.address().port}`;
  browser = await chromium.launch();
});

after(async () => {
  await browser?.close();
  server?.close();
  prodServer?.close();
});

/** A fresh page with the CSP violation and request recorders. */
async function open(id, options = {}, url = `${origin}/teste/calculadoras/${id}/`) {
  const context = await browser.newContext({ locale: "pt-BR", ...options });
  const page = await context.newPage();
  const requests = [];
  page.on("request", (r) => requests.push({ url: r.url(), method: r.method() }));
  const dialogs = [];
  page.on("dialog", (d) => {
    dialogs.push(d.message());
    d.dismiss();
  });
  await page.addInitScript(() => {
    window.__violations = [];
    document.addEventListener("securitypolicyviolation", (e) => window.__violations.push(e.violatedDirective));
  });
  await page.goto(url);
  if (options.javaScriptEnabled !== false) await page.waitForFunction(() => document.readyState === "complete");
  return { page, context, requests, dialogs };
}

const root$ = (page, id = "demo") => page.locator(`[data-calculator="${id}"]`);
const field = (page, f) => page.locator(`input[data-field="${f}"]`);

/** Every field and the submit button are disabled (by their fieldset); the confirmation stays hidden. */
async function assertDisabled(r) {
  const controls = r.locator("fieldset input, fieldset button");
  assert.ok((await controls.count()) > 1);
  for (const c of await controls.all()) assert.equal(await c.isDisabled(), true);
  assert.equal(await r.locator('[data-role="confirm"]').isHidden(), true);
  assert.equal(await r.locator('[data-role="result"]').isHidden(), true);
}

/** Moves focus with Tab only, until the element matching `selector` has it. */
async function tabTo(page, selector, max = 30) {
  for (let i = 0; i < max; i += 1) {
    if (await page.evaluate((s) => document.activeElement?.matches(s) ?? false, selector)) return;
    await page.keyboard.press("Tab");
  }
  throw new Error(`Tab never reached ${selector}`);
}

/** Types into a field by keyboard: Tab to it, select all, type. */
async function typeIn(page, f, text) {
  await tabTo(page, `input[data-field="${f}"]`);
  await page.keyboard.press("ControlOrMeta+A");
  await page.keyboard.press("Delete");
  if (text) await page.keyboard.type(text);
}

/** Picks an option by keyboard: Tab to the select, Home, then the down arrow. */
async function pick(page, choice, label) {
  const selector = `select[data-choice="${choice}"]`;
  const current = () => page.locator(selector).evaluate((s) => s.selectedOptions[0].textContent.trim());
  await tabTo(page, selector);
  await page.keyboard.press("Home");
  for (let i = 0; (await current()) !== label; i += 1) {
    assert.ok(i < 10, `the down arrow never reached ${label}`);
    await page.keyboard.press("ArrowDown");
  }
}

async function fill(page, a, b) {
  await typeIn(page, "a", a);
  await typeIn(page, "b", b);
  await page.keyboard.press("Enter");
}

const state = (page) =>
  page.evaluate(() => {
    const r = document.querySelector('[data-calculator="demo"]');
    const q = (s) => r.querySelector(s);
    const texts = (s) => [...r.querySelectorAll(s)].map((n) => n.textContent);
    return {
      resultShown: !q('[data-role="result"]').hidden,
      outputs: texts('[data-role="outputs"] dd'),
      inputs: texts('[data-role="inputs"] li'),
      steps: texts('[data-role="steps"] li'),
      confirmShown: !q('[data-role="confirm"]').hidden,
      warnings: texts('[data-role="warnings"] li'),
      messageA: q('[data-for="a"]').hidden ? null : q('[data-for="a"]').textContent,
      messageB: q('[data-for="b"]').hidden ? null : q('[data-for="b"]').textContent,
      invalidA: q('input[data-field="a"]').getAttribute("aria-invalid"),
      describedA: q('input[data-field="a"]').getAttribute("aria-describedby"),
      // A repeated announcement ends in a no-break space (mount.ts); statusRaw keeps it.
      status: q('[data-role="status"]').textContent.replace(/ $/, ""),
      statusRaw: q('[data-role="status"]').textContent,
      focus: document.activeElement?.getAttribute("data-field") ?? document.activeElement?.getAttribute("data-role") ?? document.activeElement?.tagName,
    };
  });

async function checkClean(ctx) {
  const { page, requests, dialogs } = ctx;
  const from = new URL(page.url()).origin;
  assert.deepEqual(await page.evaluate(() => window.__violations), [], "CSP violations");
  for (const r of requests) {
    assert.ok(r.url.startsWith(`${from}/`), `request to another origin: ${r.url}`);
    assert.equal(r.method, "GET", `non-GET request: ${r.url}`);
    assert.ok(!r.url.includes("?"), `request with a query: ${r.url}`);
  }
  assert.deepEqual(dialogs, []);
  assert.equal(new URL(page.url()).search, "");
  assert.equal(new URL(page.url()).hash, "");
  assert.equal(await page.evaluate(() => localStorage.length + sessionStorage.length), 0);
}

describe("built pages", () => {
  test("production build: no fixture page", () => {
    assert.ok(existsSync(join(prod, "index.html")), "run make build first");
    assert.ok(!existsSync(join(prod, "teste")));
  });

  /** The theme script, then the page's own island; neither has an inline body. */
  const assertScripts = (html, id) => {
    const scripts = scriptsOf(html);
    assert.deepEqual(scripts.map(([, body]) => body.trim()), ["", ""], `${id}: inline script body`);
    assert.equal(scripts[0][0].trim(), 'src="/tema.js"', id);
    assert.match(scripts[1][0], /\bsrc="\/_astro\/[^"]+\.js"/, `${id}: script without a same-site src`);
  };

  for (const { id, title, volumes } of PAGES) {
    test(`${id}: noindex, out of the sitemap, badge and notices, no inline script, no named input`, () => {
      const html = readFileSync(join(prod, "calculadoras", id, "index.html"), "utf8");
      const text = html.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ");
      assert.match(html, /<meta name="robots" content="noindex, nofollow"/);
      assert.ok(!readFileSync(join(prod, "sitemap.xml"), "utf8").includes("calculadoras"));
      assert.ok(text.includes(title));
      // Once, in one line (Filipe, PDL-61).
      assert.equal(text.split("Não validada clinicamente").length - 1, 1);
      assert.ok(text.includes("Não validada clinicamente. Não substitui o julgamento clínico."));
      assert.ok(text.includes("Conteúdo destinado a médicos e demais profissionais de saúde."));
      assert.doesNotMatch(volumes ? text.replace(volumes, "") : text, /mg\/|\/kg|\/dia/, "a dose unit");
      assertScripts(html, id);
      assert.doesNotMatch(html, /<(?:input|select)\b[^>]*\bname=/i);
      assert.doesNotMatch(html, /\son[a-z]+=/i);
    });
  }

  test("imc: the limitations say how a child's BMI is read, and nothing else classifies", () => {
    const html = readFileSync(join(prod, "calculadoras/imc/index.html"), "utf8");
    const plain = (s) => s.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ");
    const limits = /<details\b[^>]*\bid="limitacoes"[\s\S]*?<\/details>/.exec(html)?.[0] ?? "";
    for (const sentence of [
      "A calculadora mostra só o número, sem classificação, em qualquer idade.",
      "Os pontos de corte de adultos não se aplicam a crianças e adolescentes.",
      "Dos 5 aos 19 anos, o IMC é lido por idade e sexo",
      "a Nota de Alerta nº 80 da Sociedade Brasileira de Pediatria (2026), pelo peso para estatura.",
    ]) {
      assert.ok(plain(limits).includes(sentence), sentence);
    }
    // Outside the limitations and the titles of the sources, no category name.
    const rest = plain(html.replace(limits, "").replace(/<details\b[^>]*\bid="referencias"[\s\S]*?<\/details>/, ""));
    assert.doesNotMatch(rest, CATEGORY);
  });

  test("fixture pages: no inline script, no input with a name", () => {
    for (const id of ["demo", "escolha", "suspensa", "nao-definida"]) {
      const html = readFileSync(join(site, "teste/calculadoras", id, "index.html"), "utf8");
      assertScripts(html, id);
      assert.doesNotMatch(html, /<(?:input|select)\b[^>]*\bname=/i, `${id}: input or select with a name`);
      assert.doesNotMatch(html, /\son[a-z]+=/i, `${id}: inline event handler`);
    }
  });
});

describe("<Calculator> in Chromium", () => {
  test("the CSP recorder catches a violation (positive control)", async () => {
    const ctx = await open("demo");
    await ctx.page.evaluate(() => {
      const s = document.createElement("script");
      s.textContent = "window.__ran = true";
      document.body.append(s);
    });
    await ctx.page.waitForFunction(() => window.__violations.length > 0);
    assert.equal(await ctx.page.evaluate(() => window.__ran), undefined);
    await ctx.context.close();
  });

  test("axe reports a field without a label (positive control)", async () => {
    const ctx = await open("demo");
    await ctx.page.evaluate(() => {
      document.querySelector('label[for="calc-demo-a"]').remove();
    });
    assert.ok((await axe(ctx.page)).some((v) => v.startsWith("label:")));
    await ctx.context.close();
  });

  test('"12,5" and "12.5" give the identical result, echoed with units', async () => {
    const ctx = await open("demo");
    const { page } = ctx;
    await fill(page, "12,5", "20");
    const comma = await state(page);
    assert.equal(comma.resultShown, true);
    assert.deepEqual(comma.outputs, ["32,5 cm", "16,25 cm"]);
    assert.deepEqual(comma.inputs, ["Comprimento A: 12,5 cm", "Comprimento B: 20 cm"]);
    assert.deepEqual(comma.steps, ["Soma = A + B: 32,5 cm", "Média = Soma ÷ 2: 16,25 cm"]);
    assert.equal(comma.status, "Resultado: Soma 32,5 cm; Média 16,25 cm.");
    assert.deepEqual(await axe(page), []);

    await fill(page, "12.5", "20");
    const { statusRaw: pointRaw, ...point } = await state(page);
    const { statusRaw: commaRaw, ...sameAsComma } = comma;
    assert.deepEqual(point, sameAsComma);
    // The same announcement twice still changes the live region's text.
    assert.notEqual(pointRaw, commaRaw);
    await checkClean(ctx);
    await ctx.context.close();
  });

  test('an ambiguous "3.450" is a field error, focused, with no result', async () => {
    const ctx = await open("demo");
    const { page } = ctx;
    await fill(page, "3.450", "20");
    const s = await state(page);
    assert.equal(s.resultShown, false);
    assert.equal(s.messageA, "Separador ambíguo: use vírgula para decimais (ex.: 3,45) e não use separador de milhar.");
    assert.equal(s.invalidA, "true");
    assert.equal(s.describedA, "calc-demo-a-msg");
    assert.equal(s.focus, "a");
    assert.equal(s.status, "1 campo precisa de correção.");
    assert.deepEqual(await axe(page), []);
    // "3,450" is 3,45 (Q1, a comma is always decimal): inside the hard limits, below the plausible range.
    await fill(page, "3,450", "20");
    assert.deepEqual((await state(page)).warnings, ["Comprimento A: 3,45 cm está fora da faixa usual (10 cm a 200 cm). Confira o valor."]);
    await checkClean(ctx);
    await ctx.context.close();
  });

  test("outside the hard limit: a field error and no result; text and empty fields too", async () => {
    const ctx = await open("demo");
    const { page } = ctx;
    await fill(page, "500", "0,5");
    let s = await state(page);
    assert.equal(s.resultShown, false);
    assert.equal(s.confirmShown, false);
    assert.equal(s.messageA, "Acima do máximo aceito (300 cm).");
    assert.equal(s.messageB, "Abaixo do mínimo aceito (1 cm).");
    assert.equal(s.status, "2 campos precisam de correção.");
    assert.equal(s.focus, "a");

    await fill(page, "<img src=x onerror=alert(1)>", "");
    s = await state(page);
    assert.equal(s.resultShown, false);
    assert.equal(s.messageA, "Digite só o número, com vírgula ou ponto para decimais (ex.: 12,5).");
    assert.equal(s.messageB, "Preencha este campo.");
    assert.equal(await root$(page).locator("img").count(), 0);
    assert.deepEqual(await axe(page), []);
    await checkClean(ctx);
    await ctx.context.close();
  });

  test("an implausible value gives a result only after confirmation, and asks again after an edit", async () => {
    const ctx = await open("demo");
    const { page } = ctx;
    await fill(page, "5", "20");
    let s = await state(page);
    assert.equal(s.resultShown, false);
    assert.equal(s.confirmShown, true);
    assert.deepEqual(s.warnings, ["Comprimento A: 5 cm está fora da faixa usual (10 cm a 200 cm). Confira o valor."]);
    assert.equal(s.focus, "confirm-button");
    assert.deepEqual(await axe(page), []);

    await page.keyboard.press("Enter");
    s = await state(page);
    assert.equal(s.resultShown, true);
    assert.deepEqual(s.inputs, ["Comprimento A: 5 cm", "Comprimento B: 20 cm"]);
    // The confirmation box is gone; focus goes to the result, not the page.
    assert.equal(s.focus, "result-heading");

    // Recalculating the confirmed value does not ask again.
    await tabTo(page, 'button[type="submit"]');
    await page.keyboard.press("Space");
    assert.equal((await state(page)).resultShown, true);

    // An edit clears the result and voids the confirmation, even back to 5.
    await typeIn(page, "a", "6");
    s = await state(page);
    assert.equal(s.resultShown, false);
    assert.deepEqual(s.outputs, []);
    await page.keyboard.press("Enter");
    assert.equal((await state(page)).confirmShown, true);
    await typeIn(page, "a", "5");
    assert.equal((await state(page)).confirmShown, false);
    await page.keyboard.press("Enter");
    s = await state(page);
    assert.equal(s.confirmShown, true);
    assert.equal(s.resultShown, false);
    await checkClean(ctx);
    await ctx.context.close();
  });

  test("Intl rounds half away from zero in the browser (PDL-53 limit)", async () => {
    const ctx = await open("demo");
    // Exact binary ties: 20.25 and 10.125 (half-even would give 20,2 and 10,12).
    await fill(ctx.page, "10,25", "10");
    assert.deepEqual((await state(ctx.page)).outputs, ["20,3 cm", "10,13 cm"]);
    // The shortest decimal form: (1 + 1.01) / 2 is the double of 1.005, which
    // lies just below 1.005; Intl rounds the shortest form "1.005" to 1,01.
    await fill(ctx.page, "1", "1,01");
    await ctx.page.keyboard.press("Enter");
    assert.deepEqual((await state(ctx.page)).outputs, ["2,0 cm", "1,01 cm"]);
    await ctx.context.close();
  });

  test("the result passes axe in dark mode", async () => {
    const ctx = await open("demo", { colorScheme: "dark" });
    await fill(ctx.page, "12,5", "20");
    assert.equal((await state(ctx.page)).resultShown, true);
    assert.deepEqual(await axe(ctx.page), []);
    await ctx.context.close();
  });

  test("suspended: the form is disabled, with its notice", async () => {
    const ctx = await open("suspensa");
    const { page } = ctx;
    const r = root$(page, "suspensa");
    await assertDisabled(r);
    assert.equal(await r.locator('[data-role="notice"]').textContent(), "Calculadora suspensa: os cálculos estão desativados até nova revisão.");
    await assert.rejects(tabTo(page, 'input[data-field="x"]', 12));
    assert.deepEqual(await axe(page), []);
    await checkClean(ctx);
    await ctx.context.close();
  });

  test("a definition that skipped defineCalculator stays disabled", async () => {
    const ctx = await open("nao-definida");
    const r = root$(ctx.page, "nao-definida");
    await assertDisabled(r);
    assert.equal(await r.locator('[data-role="notice"]').textContent(), "Não foi possível calcular. Nenhum resultado foi mostrado.");
    await ctx.context.close();
  });

  test("without JavaScript: disabled, with the notice", async () => {
    const ctx = await open("demo", { javaScriptEnabled: false });
    const r = root$(ctx.page);
    await assertDisabled(r);
    assert.match(await r.locator('[data-role="notice"]').textContent(), /precisa de JavaScript/);
    await ctx.context.close();
  });
});

// PDL-57: no typed value leaves the browser (AGENTS.md §5). The typed values
// carry marker digits that no fixture text holds, so a leak anywhere shows them.
// Also the chosen options (PDL-172, PDL-69), by id and by label, and the dates (PDL-67).
const MARKERS = ["3291", "6017", "gehanGeorge", "Gehan-George", "2026-03-17", "17/03/2026", "2026-11-29", "29/11/2026", "menina", "Menina"];
const A = "187,3291";
const B = "54,6017";
const LOW_A = "5,3291"; // inside the hard limits, below the plausible range: asks for confirmation

/** A page (the demo by default) with every recorder on: requests (page and workers), sockets, workers, CSP violations. */
async function openPrivate(url = `${origin}/teste/calculadoras/demo/`) {
  const context = await browser.newContext({ locale: "pt-BR" });
  const page = await context.newPage();
  const requests = [];
  const sockets = [];
  const workers = [];
  context.on("request", (r) => requests.push({ url: r.url(), method: r.method(), body: r.postData() ?? "" }));
  context.on("serviceworker", (w) => workers.push(w.url()));
  page.on("websocket", (w) => sockets.push(w.url()));
  page.on("worker", (w) => workers.push(w.url()));
  await page.addInitScript(() => {
    window.__violations = [];
    document.addEventListener("securitypolicyviolation", (e) => window.__violations.push(e.violatedDirective));
  });
  await page.goto(url);
  await page.waitForLoadState("networkidle");
  const start = {
    requests: requests.length,
    url: page.url(),
    history: await page.evaluate(() => history.length),
  };
  return { context, page, requests, sockets, workers, start };
}

/** Everything the browser keeps for the origin that outlives the page. */
async function storage(ctx) {
  const inPage = await ctx.page.evaluate(async () => ({
    localStorage: Object.keys(localStorage),
    sessionStorage: Object.keys(sessionStorage),
    cookie: document.cookie,
    indexedDB: (await indexedDB.databases()).map((d) => d.name),
    caches: await caches.keys(),
    serviceWorkers: (await navigator.serviceWorker.getRegistrations()).map((r) => r.scope),
  }));
  const state = await ctx.context.storageState();
  return { ...inPage, cookies: state.cookies.map((c) => c.name), origins: state.origins.map((o) => o.origin) };
}

/** What left, or could leave, the page since it loaded; empty fields mean nothing did. */
async function privacyReport(ctx) {
  const { page, requests, sockets, workers, start } = ctx;
  // Let any queued request, beacon or timer fire before reading the recorders.
  await page.waitForLoadState("networkidle");
  const after = requests.slice(start.requests);
  const url = page.url();
  const title = await page.title();
  const stored = await storage(ctx);
  // The random port of the test server can hold a marker's digits.
  const noOrigin = (s) => s.replaceAll(new URL(start.url).origin, "");
  const sent = noOrigin(JSON.stringify(requests));
  const kept = noOrigin(JSON.stringify(stored));
  return {
    requests: after.map((r) => `${r.method} ${r.url}`),
    sockets,
    workers,
    violations: await page.evaluate(() => window.__violations),
    stored: Object.entries(stored).filter(([, v]) => v.length > 0).map(([k]) => k),
    urlChanged: url !== start.url,
    historyAdded: (await page.evaluate(() => history.length)) - start.history,
    markers: MARKERS.filter((m) => sent.includes(m) || kept.includes(m) || decodeURIComponent(noOrigin(url)).includes(m) || title.includes(m)),
  };
}

const CLEAN = { requests: [], sockets: [], workers: [], violations: [], stored: [], urlChanged: false, historyAdded: 0, markers: [] };

describe("privacy: no typed value leaves the browser (PDL-57)", () => {
  test("a full calculation, a confirmation and a recalculation: no request, no storage, nothing in the URL", async () => {
    const ctx = await openPrivate();
    const { page } = ctx;
    // The page load itself fetched only same-site files, with no query.
    for (const r of ctx.requests) {
      assert.ok(r.url.startsWith(`${origin}/`) && !r.url.includes("?") && r.method === "GET", r.url);
    }

    await fill(page, A, B);
    assert.equal((await state(page)).resultShown, true);
    await fill(page, LOW_A, B);
    assert.equal((await state(page)).confirmShown, true);
    await page.keyboard.press("Enter");
    assert.equal((await state(page)).resultShown, true);
    await tabTo(page, 'button[type="submit"]');
    await page.keyboard.press("Space");
    const s = await state(page);
    assert.equal(s.resultShown, true);
    assert.deepEqual(s.inputs, ["Comprimento A: 5,3291 cm", "Comprimento B: 54,6017 cm"]);

    assert.deepEqual(await privacyReport(ctx), CLEAN);
    await ctx.context.close();
  });

  test("with a theme chosen, storage holds the theme and no typed value (PDL-173)", async () => {
    const ctx = await openPrivate();
    const { page } = ctx;
    await page.getByRole("button", { name: "Tema escuro" }).click();
    await fill(page, A, B);
    assert.equal((await state(page)).resultShown, true);
    assert.deepEqual(await privacyReport(ctx), { ...CLEAN, stored: ["localStorage", "origins"] });
    assert.deepEqual(await page.evaluate(() => ({ ...localStorage })), { tema: "dark" });
    await ctx.context.close();
  });

  test("a reload brings back no typed value", async () => {
    const ctx = await openPrivate();
    const { page } = ctx;
    await fill(page, A, B);
    assert.equal((await state(page)).resultShown, true);
    for (const f of ["a", "b"]) assert.equal(await field(page, f).getAttribute("autocomplete"), "off");
    await page.reload();
    await page.waitForLoadState("networkidle");
    assert.deepEqual(await Promise.all(["a", "b"].map((f) => field(page, f).inputValue())), ["", ""]);
    assert.equal((await state(page)).resultShown, false);
    const report = await privacyReport({ ...ctx, start: { ...ctx.start, requests: ctx.requests.length } });
    assert.deepEqual(report, CLEAN);
    await ctx.context.close();
  });

  test("positive control: a fetch is blocked by connect-src and recorded", async () => {
    const ctx = await openPrivate();
    const outcome = await ctx.page.evaluate((m) => fetch(`/x?v=${m}`).then(() => "sent", () => "blocked"), MARKERS[0]);
    assert.equal(outcome, "blocked");
    const report = await privacyReport(ctx);
    assert.ok(report.violations.includes("connect-src"), JSON.stringify(report));
    await ctx.context.close();
  });

  test("positive control: a request carrying a typed value is recorded", async () => {
    const ctx = await openPrivate();
    // Listen first: the request can fire before evaluate() returns.
    const sent = ctx.page.waitForRequest(/x\.png/);
    await ctx.page.evaluate((m) => {
      window.__img = new Image();
      window.__img.src = `/x.png?v=${m}`;
    }, MARKERS[0]);
    await sent;
    const report = await privacyReport(ctx);
    assert.equal(report.requests.length, 1, JSON.stringify(report));
    assert.deepEqual(report.markers, [MARKERS[0]]);
    await ctx.context.close();
  });

  test("positive control: each kind of storage is recorded", async () => {
    const ctx = await openPrivate();
    await ctx.page.evaluate(async (m) => {
      localStorage.setItem("v", m);
      sessionStorage.setItem("v", m);
      document.cookie = `v=${m}`;
      await new Promise((ok, fail) => {
        const r = indexedDB.open(`v${m}`);
        r.onsuccess = () => {
          r.result.close();
          ok();
        };
        r.onerror = fail;
      });
      await caches.open(`v${m}`);
    }, MARKERS[1]);
    const report = await privacyReport(ctx);
    assert.deepEqual(report.stored.sort(), ["caches", "cookie", "cookies", "indexedDB", "localStorage", "origins", "sessionStorage"]);
    assert.deepEqual(report.markers, [MARKERS[1]]);
    await ctx.context.close();
  });

  test("positive control: a typed value in the URL is recorded", async () => {
    const ctx = await openPrivate();
    await ctx.page.evaluate((m) => history.pushState(null, "", `?v=${m}`), MARKERS[0]);
    const report = await privacyReport(ctx);
    assert.equal(report.urlChanged, true);
    assert.equal(report.historyAdded, 1);
    assert.deepEqual(report.markers, [MARKERS[0]]);
    await ctx.context.close();
  });
});

describe("a calculator with a choice (PDL-172), on the fictional fixture", () => {
  const read = (page) =>
    page.evaluate(() => {
      const q = (role) => document.querySelector(`[data-calculator="escolha"] [data-role="${role}"]`);
      const items = (role, s) => [...q(role).querySelectorAll(s)].map((n) => n.textContent);
      return {
        resultShown: !q("result").hidden,
        confirmShown: !q("confirm").hidden,
        outputs: items("outputs", "dd"),
        chosen: items("chosen", "li"),
        inputs: items("inputs", "li"),
        status: q("status").textContent,
      };
    });
  const calculate = async (page, x) => {
    await typeIn(page, "x", x);
    await page.keyboard.press("Enter");
  };

  test("starts on the initial option; the result and its announcement name the option chosen by keyboard", async () => {
    const ctx = await open("escolha");
    const { page } = ctx;
    const select = page.getByRole("combobox", { name: "Fator", exact: true });
    assert.equal(await select.inputValue(), "dobro");
    await calculate(page, "12,5");
    assert.deepEqual(await read(page), {
      resultShown: true,
      confirmShown: false,
      outputs: ["25,0 cm"],
      chosen: ["Fator: Dobro"],
      inputs: ["Fator: Dobro", "Comprimento X: 12,5 cm"],
      status: "Resultado: Total 25,0 cm; Fator: Dobro.",
    });

    // Changing the option clears the result, everywhere it was shown.
    await pick(page, "fator", "Triplo");
    assert.deepEqual(await read(page), { resultShown: false, confirmShown: false, outputs: [], chosen: [], inputs: [], status: "" });
    assert.equal(await field(page, "x").inputValue(), "12,5");
    await tabTo(page, 'button[type="submit"]');
    await page.keyboard.press("Enter");
    const s = await read(page);
    assert.deepEqual([s.outputs, s.chosen, s.status], [["37,5 cm"], ["Fator: Triplo"], "Resultado: Total 37,5 cm; Fator: Triplo."]);
    assert.deepEqual(await axe(page), []);
    await checkClean(ctx);
    await ctx.context.close();
  });

  test("changing the option closes an open confirmation; a value already confirmed stays confirmed", async () => {
    const ctx = await open("escolha");
    const { page } = ctx;
    await calculate(page, "5");
    assert.equal((await read(page)).confirmShown, true);
    await pick(page, "fator", "Triplo");
    let s = await read(page);
    assert.deepEqual([s.confirmShown, s.resultShown], [false, false]);
    // Not confirmed yet: it asks again.
    await tabTo(page, 'button[type="submit"]');
    await page.keyboard.press("Enter");
    assert.equal((await read(page)).confirmShown, true);
    await page.keyboard.press("Enter");
    assert.deepEqual((await read(page)).outputs, ["15,0 cm"]);
    // Confirmed at 5 cm: the other option does not ask again.
    await pick(page, "fator", "Dobro");
    await tabTo(page, 'button[type="submit"]');
    await page.keyboard.press("Enter");
    s = await read(page);
    assert.deepEqual([s.confirmShown, s.outputs], [false, ["10,0 cm"]]);
    await checkClean(ctx);
    await ctx.context.close();
  });

  test("an option the definition does not have gives no result", async () => {
    const ctx = await open("escolha");
    const { page } = ctx;
    await page.locator('select[data-choice="fator"] option[value="triplo"]').evaluate((o) => {
      o.value = "quadruplo";
      o.selected = true;
    });
    await calculate(page, "12,5");
    const s = await read(page);
    assert.deepEqual([s.resultShown, s.outputs, s.status], [false, [], "Não foi possível calcular. Nenhum resultado foi mostrado."]);
    await ctx.context.close();
  });

  test("without JavaScript the choice is disabled with the fields", async () => {
    const ctx = await open("escolha", { javaScriptEnabled: false });
    assert.equal(await ctx.page.locator('select[data-choice="fator"]').isDisabled(), true);
    await ctx.context.close();
  });
});

describe("the real calculators, from the production build (PDL-61)", () => {
  const typed = async (page, peso, altura) => {
    await typeIn(page, "peso", peso);
    if (altura !== undefined) await typeIn(page, "altura", altura);
    await page.keyboard.press("Enter");
  };
  /** Fills the fields by id, a date as ISO text, and submits by keyboard. */
  const enter = async (page, values) => {
    for (const [f, v] of Object.entries(values)) await field(page, f).fill(v);
    await tabTo(page, 'button[type="submit"]');
    await page.keyboard.press("Enter");
  };
  /** Types each [field, text] and submits. */
  const typedIn = async (page, pairs) => {
    for (const [f, text] of pairs) await typeIn(page, f, text);
    await page.keyboard.press("Enter");
  };
  const texts = (page, id, role) => root$(page, id).locator(`[data-role="${role}"]`).locator("dd, li").allTextContents();
  const hidden = (page, id, role) => root$(page, id).locator(`[data-role="${role}"]`).isHidden();
  const message = (page, id, f) => root$(page, id).locator(`[data-for="${f}"]`).textContent();

  for (const viewport of [{ width: 1280, height: 800 }, { width: 360, height: 740 }]) {
    test(`the switcher links every calculator and marks the current one (${viewport.width} px)`, async () => {
      const ctx = await open("imc", { viewport }, realUrl("imc"));
      const { page } = ctx;
      const links = page.locator(".calc-nav a:visible");
      const hrefs = await links.evaluateAll((all) => all.map((a) => a.getAttribute("href")));
      assert.deepEqual(hrefs.sort(), PAGES.map((c) => `/calculadoras/${c.id}/`).sort());
      assert.deepEqual(await page.locator('.calc-nav a[aria-current="page"]:visible').allInnerTexts(), ["IMC"]);
      // On the left of the calculator on a desktop, above it on a phone.
      assert.ok((await page.locator(".calc-nav-titulo").boundingBox()).height > 10);
      const nav = await page.getByRole("navigation", { name: "Calculadoras", exact: true }).boundingBox();
      const calc = await root$(page, "imc").boundingBox();
      if (viewport.width > 960) assert.ok(nav.x + nav.width <= calc.x);
      else assert.ok(nav.y + nav.height <= calc.y);
      // The form fits the first screen, and the page never scrolls sideways.
      const button = await page.locator('button[type="submit"]').boundingBox();
      assert.ok(button.y + button.height <= viewport.height, `submit button ends at ${button.y + button.height}`);
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));

      await links.filter({ hasText: "Superfície corporal" }).click();
      await page.waitForURL(realUrl("superficie-corporal"));
      assert.equal(await field(page, "peso").isEnabled(), true);
      await checkClean(ctx);
      await ctx.context.close();
    });
  }

  // The first-screen height each calculator is held to elsewhere in this file.
  const FIRST_SCREEN = { imc: 740, "superficie-corporal": 740, "idade-corrigida": 800 };
  /** Brings the switcher to at least nine calculators, more than the site has. */
  const lengthen = (page) =>
    page.evaluate(() => {
      const ul = document.querySelector(".calc-nav ul");
      const model = ul.querySelector("li:not([class]) a").parentElement;
      for (let n = 1; ul.querySelectorAll("li:not(.so-painel)").length < 9; n++) {
        const li = model.cloneNode(true);
        li.querySelector("a").textContent = `Calculadora com nome comprido ${n}`;
        ul.append(li);
      }
    });
  /** The visible links, and the part of the row that the arrow at its end leaves clear. */
  const row = (page) =>
    page.evaluate(() => {
      const ul = document.querySelector(".calc-nav ul");
      const r = ul.getBoundingClientRect();
      const css = getComputedStyle(ul);
      return {
        left: r.left,
        right: r.right,
        clear: r.right - parseFloat(css.scrollPaddingRight),
        scrolls: ul.scrollWidth > ul.clientWidth,
        pageFits: document.documentElement.scrollWidth <= innerWidth,
        links: [...ul.querySelectorAll("a")]
          .filter((a) => a.offsetParent !== null)
          .map((a) => {
            const { left, right, top } = a.getBoundingClientRect();
            return { text: a.textContent.trim(), left, right, top, current: a.hasAttribute("aria-current"), focused: a === document.activeElement };
          }),
      };
    });

  /** Whether the arrow is painted at the row's right edge: hiding it changes the pixels there. */
  const arrowShows = async (page) => {
    const box = await page.locator(".calc-nav ul").boundingBox();
    const clip = { x: box.x + box.width - 24, y: box.y, width: 24, height: box.height };
    const shown = await page.screenshot({ clip });
    const style = await page.addStyleTag({ content: ".calc-nav ul::after { visibility: hidden !important; }" });
    const without = await page.screenshot({ clip });
    await style.evaluate((el) => el.remove());
    return !shown.equals(without);
  };

  for (const { id } of PAGES) {
    for (const width of [360, 320]) {
      test(`${id}: with nine calculators the switcher is one row that scrolls, opens on the current one and follows the keyboard (${width} px)`, async () => {
        const height = FIRST_SCREEN[id] ?? 740;
        const ctx = await open(id, { viewport: { width, height } }, realUrl(id));
        const { page } = ctx;
        await lengthen(page);
        const start = await row(page);
        assert.ok(start.links.length >= 9);
        assert.equal(new Set(start.links.map((l) => l.top)).size, 1, "one row");
        assert.ok(start.scrolls && start.pageFits);
        const current = start.links.filter((l) => l.current);
        assert.equal(current.length, 1);
        assert.ok(current[0].left >= start.left && current[0].right <= start.clear, "the current link is in view");
        assert.equal(await arrowShows(page), true, "an arrow says there are more");
        if (FIRST_SCREEN[id] && (width === 360 || id === "superficie-corporal")) {
          const button = await page.locator('button[type="submit"]').boundingBox();
          assert.ok(button.y + button.height <= height, `submit button ends at ${button.y + button.height}`);
        }
        // The row itself is no Tab stop (Firefox adds one to a scrolling box).
        assert.equal(await page.locator(".calc-nav ul").getAttribute("tabindex"), "-1");
        // Tab goes through the links in the order shown, each one clear of both
        // edges, with its ring inside the pill, where the row cannot cut it.
        await tabTo(page, ".calc-nav a");
        for (const { text } of start.links) {
          const now = await row(page);
          const l = now.links.find((x) => x.focused);
          assert.equal(l?.text, text);
          assert.ok(l.left >= now.left - 0.5 && l.right <= now.clear + 0.5, `${text}: ${l.left} to ${l.right}`);
          const ring = await page.evaluate(() => {
            const s = getComputedStyle(document.activeElement);
            return { style: s.outlineStyle, reach: parseFloat(s.outlineWidth) + parseFloat(s.outlineOffset) };
          });
          assert.deepEqual(ring, { style: "solid", reach: 0 });
          await page.keyboard.press("Tab");
        }
        assert.ok(!(await row(page)).links.some((l) => l.focused), "Tab leaves the row after the last link");
        for (const { text } of [...start.links].reverse()) {
          await page.keyboard.press("Shift+Tab");
          const now = await row(page);
          const l = now.links.find((x) => x.focused);
          assert.equal(l?.text, text);
          assert.ok(l.left >= now.left - 0.5 && l.right <= now.clear + 0.5, `back to ${text}: ${l.left} to ${l.right}`);
        }
        await ctx.context.close();
      });
    }

    test(`${id}: without JavaScript the current calculator's link is in view on a phone`, async () => {
      const ctx = await open(id, { javaScriptEnabled: false, viewport: { width: 360, height: 740 } }, realUrl(id));
      const current = ctx.page.locator('.calc-nav a[aria-current="page"]:visible');
      assert.equal(await current.count(), 1);
      const box = await current.boundingBox();
      assert.ok(box.x >= 0 && box.x + box.width <= 360 - 40, `from ${box.x} to ${box.x + box.width}`);
      await ctx.context.close();
    });
  }

  test("the switcher's arrow goes away at the end of the row, and when every link fits", async () => {
    const ctx = await open("imc", { viewport: { width: 360, height: 740 } }, realUrl("imc"));
    const { page } = ctx;
    assert.equal(await arrowShows(page), true);
    const edge = await page.locator(".calc-nav ul").boundingBox();
    await page.mouse.click(edge.x + edge.width - 6, edge.y + edge.height / 2);
    await page.waitForTimeout(200);
    assert.equal(page.url(), realUrl("imc"), "a tap on the arrow opens nothing");
    const scrollTo = (x) => page.locator(".calc-nav ul").evaluate((ul, left) => (ul.scrollLeft = left), x);
    assert.equal(await scrollTo(90), 90, "with nothing focused, the row stays where it is scrolled");
    assert.equal(await arrowShows(page), true);
    await scrollTo(1e6);
    assert.equal(await arrowShows(page), false);
    const end = await row(page);
    assert.ok(end.links.at(-1).right <= end.clear + 0.5, "the last link is clear of the arrow");
    await scrollTo(0);
    await page.evaluate(() => document.querySelectorAll(".calc-nav li:not([class])").forEach((li, i) => i > 0 && li.remove()));
    assert.equal((await row(page)).scrolls, false);
    assert.equal(await arrowShows(page), false);
    await ctx.context.close();
  });

  test("on a desktop the switcher keeps the list's own order, by keyboard too", async () => {
    const LATER = "idade-corrigida"; // not the first of the list
    const ctx = await open(LATER, { viewport: { width: 1280, height: 800 } }, realUrl(LATER));
    const { page } = ctx;
    await tabTo(page, ".calc-nav a");
    const order = [];
    for (const _ of PAGES) {
      order.push(await page.evaluate(() => document.activeElement.getAttribute("href")));
      await page.keyboard.press("Tab");
    }
    assert.deepEqual(order, await page.locator(".calc-nav a:visible").evaluateAll((all) => all.map((a) => a.getAttribute("href"))));
    const tops = await page.locator(".calc-nav a:visible").evaluateAll((all) => all.map((a) => a.getBoundingClientRect().top));
    assert.deepEqual(tops, [...tops].sort((a, b) => a - b));
    assert.ok(order.indexOf(`/calculadoras/${LATER}/`) > 0, "the current one is not moved to the top");
    await ctx.context.close();
  });

  test("sections and math are closed until opened, and pass axe open", async () => {
    const ctx = await open("imc", {}, realUrl("imc"));
    const { page } = ctx;
    assert.equal(await page.locator("details").count(), 6);
    assert.equal(await page.locator("details[open]").count(), 0);
    await typed(page, "16,9", "105,4");
    assert.equal(await root$(page, "imc").locator('[data-role="outputs"]').isVisible(), true);
    assert.equal(await root$(page, "imc").locator('[data-role="steps"]').isVisible(), false);
    // The result is the largest text on the page: the style reaches the dd that mount.ts creates.
    const size = (s) => page.locator(s).first().evaluate((n) => parseFloat(getComputedStyle(n).fontSize));
    assert.ok((await size('[data-role="outputs"] dd')) > (await size("h1")));
    // Print shows the math and the limitations even while they are closed.
    await page.emulateMedia({ media: "print" });
    const checkable = (s) => page.locator(s).evaluate((n) => n.checkVisibility({ contentVisibilityAuto: true }) && n.getBoundingClientRect().height > 0);
    assert.equal(await checkable('[data-role="steps"]'), true);
    assert.equal(await checkable("#limitacoes ul"), true);
    await page.emulateMedia({ media: "screen" });
    assert.equal(await checkable('[data-role="steps"]'), false);
    for (const s of await page.locator("summary").all()) {
      await s.focus();
      await page.keyboard.press("Enter");
    }
    assert.equal(await page.locator("details[open]").count(), 6);
    assert.equal(await root$(page, "imc").locator('[data-role="steps"]').isVisible(), true);
    assert.deepEqual(await axe(page), []);
    await checkClean(ctx);
    await ctx.context.close();
  });

  for (const c of REAL) {
    for (const colorScheme of ["light", "dark"]) {
      test(`${c.id}: the published example gives the printed result and passes axe (${colorScheme})`, async () => {
        const ctx = await open(c.id, { colorScheme }, realUrl(c.id));
        const { page } = ctx;
        if (c.fill) await enter(page, c.fill);
        else if (c.fields) await typedIn(page, c.fields.map(([id, , text]) => [id, text]));
        else await typed(page, c.peso, c.altura);
        assert.equal(await hidden(page, c.id, "result"), false);
        assert.deepEqual(await texts(page, c.id, "outputs"), c.outputs);
        assert.deepEqual(await texts(page, c.id, "inputs"), [
          ...(c.chosen ?? []),
          ...(c.inputs ??
            c.fields?.map(([, label, text, unit]) => `${label}: ${text} ${unit}`) ??
            [`Peso: ${c.peso} kg`, ...(c.altura === undefined ? [] : [`Altura: ${c.altura} cm`])]),
        ]);
        assert.deepEqual(await texts(page, c.id, "steps"), c.steps);
        assert.doesNotMatch(await root$(page, c.id).innerText(), CATEGORY);
        assert.deepEqual(await axe(page), []);
        await checkClean(ctx);
        await ctx.context.close();
      });
    }
  }

  for (const c of WEIGHT_HEIGHT) {
    test(`${c.id}: outside the limits, no result; an unusual weight asks first`, async () => {
      const ctx = await open(c.id, {}, realUrl(c.id));
      const { page } = ctx;
      await typed(page, "350,1", "19,9");
      assert.equal(await hidden(page, c.id, "result"), true);
      assert.equal(await message(page, c.id, "peso"), "Acima do máximo aceito (350 kg).");
      assert.equal(await message(page, c.id, "altura"), "Abaixo do mínimo aceito (20 cm).");
      assert.deepEqual(await axe(page), []);

      await typed(page, "3.450", "105,4");
      assert.equal(await hidden(page, c.id, "result"), true);
      assert.match(await message(page, c.id, "peso"), /^Separador ambíguo/);

      await typed(page, "0,3", "31");
      assert.equal(await hidden(page, c.id, "result"), true);
      assert.deepEqual(await texts(page, c.id, "warnings"), ["Peso: 0,3 kg está fora da faixa usual (0,4 kg a 200 kg). Confira o valor."]);
      await page.keyboard.press("Enter");
      assert.equal(await hidden(page, c.id, "result"), false);
      await checkClean(ctx);
      await ctx.context.close();
    });

    test(`${c.id}: no typed value leaves the browser or survives a reload`, async () => {
      const ctx = await openPrivate(realUrl(c.id));
      const { page } = ctx;
      await typed(page, B, A);
      assert.equal(await hidden(page, c.id, "result"), false);
      await typed(page, B, "25,3291"); // below the usual height: asks for confirmation
      assert.equal(await hidden(page, c.id, "confirm"), false);
      await page.keyboard.press("Enter");
      assert.equal(await hidden(page, c.id, "result"), false);
      assert.deepEqual(await privacyReport(ctx), CLEAN);

      await page.reload();
      await page.waitForLoadState("networkidle");
      assert.deepEqual(await Promise.all(["peso", "altura"].map((f) => field(page, f).inputValue())), ["", ""]);
      const report = await privacyReport({ ...ctx, start: { ...ctx.start, requests: ctx.requests.length } });
      assert.deepEqual(report, CLEAN);
      await ctx.context.close();
    });
  }

  // PDL-58: the alerts of the maintenance fluids page.
  const HM = "hidratacao-manutencao";
  const NEWBORN = "Esta fórmula não vale para recém-nascidos (até 28 dias) nem para prematuros.";
  const FEMALE = "Acima de 45 kg, a fórmula passa de 2000 mL por dia, volume de que pacientes do sexo feminino raramente precisam (NICE).";
  const MALE = "Acima de 70 kg, a fórmula passa de 2500 mL por dia, volume de que pacientes do sexo masculino raramente precisam (NICE).";

  for (const colorScheme of ["light", "dark"]) {
    test(`${HM}: a low weight shows the newborn alert, a high one NICE's volume, each before the result (${colorScheme})`, async () => {
      const ctx = await open(HM, { colorScheme, viewport: { width: 360, height: 740 } }, realUrl(HM));
      const { page } = ctx;
      for (const [peso, note, outputs] of [
        ["3", NEWBORN, ["300 mL/dia", "13 mL/h"]],
        ["5,9", NEWBORN, ["590 mL/dia", "25 mL/h"]],
        ["45,1", FEMALE, ["2002 mL/dia", "83 mL/h"]],
        ["70", FEMALE, ["2500 mL/dia", "104 mL/h"]],
      ]) {
        await typed(page, peso);
        assert.equal(await hidden(page, HM, "result"), true, peso);
        assert.deepEqual(await texts(page, HM, "warnings"), [`Peso: ${peso} kg está fora da faixa usual (6 kg a 45 kg). Confira o valor. ${note}`]);
        const status = await root$(page, HM).locator('[data-role="status"]').textContent();
        assert.equal(status, `Há valores fora da faixa usual. Confirme para ver o resultado. ${note}`);
        assert.deepEqual(await axe(page), [], peso);
        await page.keyboard.press("Enter");
        assert.deepEqual(await texts(page, HM, "outputs"), outputs);
        // The alert stays under the result, in smaller and muted text (Filipe, PDL-58).
        assert.deepEqual(await texts(page, HM, "notes"), [note]);
        const kept = root$(page, HM).locator('[data-role="notes"] li');
        assert.equal(await kept.isVisible(), true);
        const style = (l) => l.evaluate((n) => [parseFloat(getComputedStyle(n).fontSize), getComputedStyle(n).color]);
        const [size, color] = await style(kept);
        const [labelSize, labelColor] = await style(root$(page, HM).locator('[data-role="outputs"] dt').first());
        assert.ok(size < labelSize && color !== labelColor, `${size} px, ${color}`);
        const said = await root$(page, HM).locator('[data-role="status"]').textContent();
        assert.equal(said, `Resultado: Volume estimado por dia ${outputs[0]}; Volume estimado por hora ${outputs[1]}. ${note}`);
        assert.deepEqual(await axe(page), [], peso);
      }
      for (const [peso, limit, note] of [["2,9", "Abaixo do mínimo aceito (3 kg).", NEWBORN], ["70,1", "Acima do máximo aceito (70 kg).", MALE]]) {
        await typed(page, peso);
        assert.equal(await hidden(page, HM, "result"), true, peso);
        assert.equal(await hidden(page, HM, "confirm"), true, peso);
        assert.equal(await message(page, HM, "peso"), `${limit} ${note}`);
        const status = await root$(page, HM).locator('[data-role="status"]').textContent();
        assert.equal(status, `1 campo precisa de correção. ${note}`);
        assert.deepEqual(await axe(page), [], peso);
      }
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      await checkClean(ctx);
      await ctx.context.close();
    });
  }

  test(`${HM}: from 6 to 45 kg there is no alert; newborns stay in the closed limitations`, async () => {
    const ctx = await open(HM, {}, realUrl(HM));
    const { page } = ctx;
    for (const [peso, outputs] of [["6", ["600 mL/dia", "25 mL/h"]], ["45", ["2000 mL/dia", "83 mL/h"]]]) {
      await typed(page, peso);
      assert.equal(await hidden(page, HM, "confirm"), true, peso);
      assert.deepEqual(await texts(page, HM, "outputs"), outputs);
      assert.deepEqual(await texts(page, HM, "notes"), []);
      assert.doesNotMatch(await page.locator("article").innerText(), /recém-nascid/);
    }
    assert.match(await page.locator("#limitacoes").textContent(), /recém-nascidos/);
    await checkClean(ctx);
    await ctx.context.close();
  });

  test(`${HM}: no typed value leaves the browser or survives a reload`, async () => {
    const ctx = await openPrivate(realUrl(HM));
    const { page } = ctx;
    await typed(page, B); // above the usual weight: asks for confirmation
    assert.equal(await hidden(page, HM, "confirm"), false);
    await page.keyboard.press("Enter");
    assert.equal(await hidden(page, HM, "result"), false);
    assert.deepEqual(await privacyReport(ctx), CLEAN);
    await page.reload();
    await page.waitForLoadState("networkidle");
    assert.equal(await field(page, "peso").inputValue(), "");
    const report = await privacyReport({ ...ctx, start: { ...ctx.start, requests: ctx.requests.length } });
    assert.deepEqual(report, CLEAN);
    await ctx.context.close();
  });

  // PDL-68: the threshold for the age, and the refusal of a weight gain.
  const PP = "perda-de-peso-rn";
  const NICE = "Limiar da NICE (NG75) nos primeiros dias de vida: perda de mais de 10% do peso de nascimento, para avaliação clínica.";
  const SBP = "Limiar da SBP (2024) a partir do quinto dia: perda de 8% ou mais do peso de nascimento, para avaliação cuidadosa.";
  const REACHED = "A perda calculada atinge esse limiar.";
  const PRETERM = "Abaixo de 2,5 kg, o bebê pode ser prematuro, e a idade gestacional influi na perda de peso (Ministério da Saúde).";
  const SWAPPED = "O peso atual é maior que o de nascimento: não há perda a calcular. Confira se os valores não estão trocados.";
  const loss = (page, nascimento, atual, idade) => typedIn(page, [["nascimento", nascimento], ["atual", atual], ["idade", idade]]);
  const said = (page) => root$(page, PP).locator('[data-role="status"]').textContent();

  for (const colorScheme of ["light", "dark"]) {
    test(`${PP}: the threshold for the age shows and is announced, and the text says when it is reached (${colorScheme})`, async () => {
      const ctx = await open(PP, { colorScheme, viewport: { width: 360, height: 740 } }, realUrl(PP));
      const { page } = ctx;
      for (const [weights, idade, output, notes] of [
        [["2,5", "2,275"], "4", "9,0 %", [NICE]],
        [["2,5", "2,275"], "5", "9,0 %", [SBP, REACHED]],
        [["3,5", "3,08"], "3", "12,0 %", [NICE, REACHED]],
        [["2,5", "2,5"], "0", "0,0 %", [NICE]],
      ]) {
        await loss(page, ...weights, idade);
        assert.deepEqual(await texts(page, PP, "outputs"), [output]);
        assert.deepEqual(await texts(page, PP, "notes"), notes);
        for (const li of await root$(page, PP).locator('[data-role="notes"] li').all()) assert.equal(await li.isVisible(), true);
        assert.equal(await said(page), `Resultado: Perda de peso ${output}. ${notes.join(" ")}`);
        assert.doesNotMatch(await root$(page, PP).innerText(), /normal|excessiv/i);
        assert.deepEqual(await axe(page), []);
      }
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      await checkClean(ctx);
      await ctx.context.close();
    });
  }

  test(`${PP}: swapped weights, a wrong age and a value outside the limits give no result`, async () => {
    const ctx = await open(PP, {}, realUrl(PP));
    const { page } = ctx;
    for (const [weights, idade, f, text, status] of [
      [["3,15", "3,5"], "5", "atual", SWAPPED, SWAPPED],
      [["3,5", "3,15"], "4,5", "idade", "Digite a idade em dias completos, sem decimais.", "Digite a idade em dias completos, sem decimais."],
      [["3,5", "3,15"], "22", "idade", "Acima do máximo aceito (21 dias).", ""],
      [["3500", "3,15"], "5", "nascimento", "Acima do máximo aceito (6,5 kg).", ""],
      [["3.450", "3,15"], "5", "nascimento", "Separador ambíguo: use vírgula para decimais (ex.: 3,45) e não use separador de milhar.", ""],
    ]) {
      await loss(page, ...weights, idade);
      assert.equal(await hidden(page, PP, "result"), true, text);
      assert.equal(await hidden(page, PP, "confirm"), true, text);
      assert.deepEqual(await texts(page, PP, "outputs"), []);
      assert.equal(await message(page, PP, f), text);
      assert.equal((await said(page)).trim(), `1 campo precisa de correção. ${status}`.trim());
      assert.equal(await field(page, f).getAttribute("aria-invalid"), "true");
      assert.equal(await field(page, f).evaluate((n) => n === document.activeElement), true);
      assert.deepEqual(await axe(page), [], text);
    }
    // The refusal is about both weights, so editing either clears it.
    await loss(page, "3,15", "3,5", "5");
    assert.equal(await message(page, PP, "atual"), SWAPPED);
    await field(page, "nascimento").focus();
    await page.keyboard.type("1");
    assert.equal(await message(page, PP, "atual"), "");
    assert.equal(await field(page, "atual").getAttribute("aria-invalid"), null);
    // A low birth weight asks first, and its note stays after the threshold.
    await loss(page, "2,4", "2,3", "3");
    assert.equal(await hidden(page, PP, "result"), true);
    assert.deepEqual(await texts(page, PP, "warnings"), [`Peso de nascimento: 2,4 kg está fora da faixa usual (2,5 kg a 4,5 kg). Confira o valor. ${PRETERM}`]);
    await page.keyboard.press("Enter");
    assert.deepEqual(await texts(page, PP, "notes"), [NICE, PRETERM]);
    await checkClean(ctx);
    await ctx.context.close();
  });

  test(`${PP}: the page names no feed, supplement, volume or dose, and says what the thresholds do not cover`, () => {
    const html = readFileSync(join(prod, "calculadoras", PP, "index.html"), "utf8");
    const plain = (s) => s.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ");
    const section = (id) => new RegExp(`<details\\b[^>]*\\bid="${id}"[\\s\\S]*?</details>`).exec(html)?.[0] ?? "";
    // The title of a source may name what it is about; the page's own text may not.
    const refs = section("referencias");
    for (const source of ["(NG75)", "Guia Prático de Aleitamento Materno, atualizado. 2024", "Documento Científico nº 5", "Atenção à saúde do recém-nascido"]) {
      assert.ok(plain(refs).includes(source), source);
    }
    assert.equal(plain(refs).split("consultado em 24/12/2026").length - 1, 6);
    const main = /<main\b[\s\S]*<\/main>/.exec(html)?.[0] ?? "";
    const own = plain(main.replace(refs, ""));
    assert.ok(own.includes("Perda de peso (%)"));
    assert.doesNotMatch(own, /fórmula infantil|suplement|complement|(?<!\p{L})(?:mL|mg)(?!\p{L})/iu);
    for (const sentence of [
      "ainda pode ser normal se não houver outros achados e o exame físico for normal",
      "adaptado de um protocolo para recém-nascidos a termo, saudáveis e amamentados",
      "não voltou ao peso de nascimento em 3 semanas",
      "Uma perda abaixo do limiar não descarta problema.",
      "perdas maiores que 7% a 10%",
      "idade gestacional influi na perda de peso",
    ]) {
      assert.ok(plain(section("limitacoes")).includes(sentence), sentence);
    }
  });

  test(`${PP}: no typed value leaves the browser or survives a reload`, async () => {
    const ctx = await openPrivate(realUrl(PP));
    const { page } = ctx;
    await loss(page, "3,6017", "3,3291", "5"); // the decimals are the markers
    assert.equal(await hidden(page, PP, "result"), false);
    assert.deepEqual(await privacyReport(ctx), CLEAN);
    await page.reload();
    await page.waitForLoadState("networkidle");
    assert.deepEqual(await Promise.all(["nascimento", "atual", "idade"].map((f) => field(page, f).inputValue())), ["", "", ""]);
    const report = await privacyReport({ ...ctx, start: { ...ctx.start, requests: ctx.requests.length } });
    assert.deepEqual(report, CLEAN);
    await ctx.context.close();
  });

  // PDL-67: the corrected age page.
  const IC = "idade-corrigida";
  const statusOf = (page) => root$(page, IC).locator('[data-role="status"]').textContent();
  const BY_AGE = "Idade em meses e dias";
  const PAST_TWO =
    "Mais de 2 anos de idade cronológica: a Caderneta da Criança usa a idade corrigida só até 2 anos, ou até 3 anos para quem nasceu com menos de 28 semanas.";

  for (const colorScheme of ["light", "dark"]) {
    test(`${IC}: from an age, its published case; the alert after 2 years; each kind of refusal (${colorScheme})`, async () => {
      const ctx = await open(IC, { colorScheme, viewport: { width: 360, height: 740 } }, realUrl(IC));
      const { page } = ctx;
      const visible = async () => page.locator("[data-field-box]:visible").evaluateAll((all) => all.map((b) => b.dataset.fieldBox));
      assert.deepEqual(await visible(), ["semanas", "diasGestacao", "nascimento", "avaliacao"]);
      await pick(page, "modo", BY_AGE);
      assert.deepEqual(await visible(), ["semanas", "diasGestacao", "meses", "dias"]);

      // Caderneta da Criança 2025, p. 90.
      await enter(page, { semanas: "28", diasGestacao: "0", meses: "6", dias: "0" });
      assert.deepEqual(await texts(page, IC, "outputs"), ["3 meses"]);
      const note = "Cerca de 3 meses e 7 dias. Com as datas, a conta é exata.";
      assert.deepEqual(await texts(page, IC, "notes"), [note]);
      assert.equal(await root$(page, IC).locator('[data-role="notes"] li').isVisible(), true);
      assert.equal(await statusOf(page), `Resultado: Idade corrigida (meses completos) 3 meses; Calcular a partir de: ${BY_AGE}. ${note}`);
      assert.deepEqual(await axe(page), []);

      await enter(page, { semanas: "32", meses: "30" });
      assert.deepEqual(await texts(page, IC, "outputs"), ["28 meses"]);
      assert.deepEqual(await texts(page, IC, "notes"), ["Cerca de 28 meses e 4 dias. Com as datas, a conta é exata.", PAST_TWO]);
      assert.deepEqual(await axe(page), []);

      const eve = "Ainda não completou 40 semanas. Idade pós-menstrual: 35 semanas e 0 dias.";
      for (const [values, f, text] of [
        [{ semanas: "28,5", meses: "6" }, "semanas", "Use só números inteiros. Ex.: 28 semanas e 5 dias, não 28,5."],
        [{ semanas: "37" }, "semanas", "Acima do máximo aceito (36 semanas). A idade corrigida é só para quem nasceu antes de 37 semanas. Digite semanas completas e use o campo de dias."],
        [{ semanas: "32", meses: "4", dias: "31" }, "dias", "Com meses, use de 0 a 30 dias. Se só souber os dias de vida, deixe 0 em meses."],
        [{ meses: "36", dias: "1" }, "dias", "A idade corrigida é usada no máximo até 3 anos (36 meses) de idade cronológica."],
        [{ meses: "0", dias: "21" }, "dias", eve],
      ]) {
        await enter(page, values);
        assert.equal(await hidden(page, IC, "result"), true, text);
        assert.equal(await message(page, IC, f), text);
        assert.equal(await field(page, f).getAttribute("aria-invalid"), "true");
        assert.equal(await field(page, f).evaluate((n) => n === document.activeElement), true);
        assert.ok((await statusOf(page)).startsWith("1 campo precisa de correção."), text);
        assert.deepEqual(await axe(page), [], text);
      }
      // The reason is announced too, since focus may already be in the field.
      assert.equal(await statusOf(page), `1 campo precisa de correção. ${eve}`);

      // Changing the option clears the error of a field it hides.
      await pick(page, "modo", "Datas");
      assert.equal(await message(page, IC, "dias"), "");
      await pick(page, "modo", BY_AGE);
      assert.equal(await field(page, "dias").getAttribute("aria-invalid"), null);

      await enter(page, { semanas: "22", meses: "12", dias: "0" });
      assert.deepEqual(await texts(page, IC, "warnings"), [
        "Idade gestacional ao nascer: 22 semanas está fora da faixa usual (23 semanas a 36 semanas). Confira o valor.",
      ]);
      await page.keyboard.press("Enter");
      assert.equal(await hidden(page, IC, "result"), false);
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      await checkClean(ctx);
      await ctx.context.close();
    });
  }

  test(`${IC}: an empty or impossible date, an assessment before birth or before 40 weeks give no result`, async () => {
    const ctx = await open(IC, {}, realUrl(IC));
    const { page } = ctx;
    await enter(page, { semanas: "32", diasGestacao: "0", avaliacao: "2026-11-01" });
    assert.equal(await message(page, IC, "nascimento"), "Preencha a data completa: dia, mês e ano.");
    assert.equal(await hidden(page, IC, "result"), true);
    for (const [values, text] of [
      [{ nascimento: "2026-11-02" }, "A avaliação está antes do nascimento."],
      [{ nascimento: "2026-08-01", avaliacao: "2026-08-22" }, "Ainda não completou 40 semanas. Idade pós-menstrual: 35 semanas e 0 dias."],
      [{ nascimento: "2023-08-01", avaliacao: "2026-08-02" }, "A idade corrigida é usada no máximo até 3 anos (36 meses) de idade cronológica."],
    ]) {
      await enter(page, values);
      assert.equal(await hidden(page, IC, "result"), true, text);
      assert.equal(await message(page, IC, "avaliacao"), text);
    }
    assert.deepEqual(await axe(page), []);
    // The reason comes from several values, so a change in any of them clears it.
    const postmenstrual = { semanas: "32", nascimento: "2026-08-01", avaliacao: "2026-08-22" };
    for (const [f, v] of [["semanas", "24"], ["diasGestacao", "3"], ["nascimento", "2026-01-01"], ["avaliacao", "2026-08-23"]]) {
      await enter(page, { diasGestacao: "0", ...postmenstrual });
      assert.match(await message(page, IC, "avaliacao"), /35 semanas e 0 dias/);
      await field(page, f).fill(v);
      assert.equal(await message(page, IC, "avaliacao"), "", f);
      assert.equal(await field(page, "avaliacao").getAttribute("aria-invalid"), null, f);
    }
    await enter(page, { diasGestacao: "0", ...postmenstrual });
    await pick(page, "modo", BY_AGE);
    await pick(page, "modo", "Datas");
    assert.equal(await message(page, IC, "avaliacao"), "");
    // A field's own limit does not depend on the others, so it stays until that field changes.
    await enter(page, { semanas: "37" });
    await field(page, "nascimento").fill("2026-01-01");
    assert.match(await message(page, IC, "semanas"), /^Acima do máximo aceito/);
    await field(page, "semanas").fill("32");
    // A corrected date clears the error and gives the result.
    await enter(page, { nascimento: "2026-01-01", avaliacao: "2026-12-26" });
    assert.deepEqual(await texts(page, IC, "outputs"), ["10 meses"]);
    await checkClean(ctx);
    await ctx.context.close();
  });

  test(`${IC}: the assessment starts on the device's own date, near midnight too, and the birth date is typed by keyboard`, async () => {
    // 01:30 on the 25th in UTC is still the 24th in Brasília.
    const context = await browser.newContext({ locale: "pt-BR", timezoneId: "America/Sao_Paulo" });
    const page = await context.newPage();
    await page.clock.setFixedTime(new Date("2026-12-25T01:30:00Z"));
    await page.goto(realUrl(IC));
    assert.equal(await field(page, "avaliacao").inputValue(), "2026-12-24");
    assert.equal(await field(page, "nascimento").inputValue(), "");
    await tabTo(page, 'input[data-field="semanas"]');
    await page.keyboard.type("30");
    await tabTo(page, 'input[data-field="diasGestacao"]');
    await page.keyboard.type("0");
    await tabTo(page, 'input[data-field="nascimento"]');
    // The same digits for day and month, so the browser's date order does not matter.
    await page.keyboard.type("06062026");
    assert.equal(await field(page, "nascimento").inputValue(), "2026-06-06");
    await page.keyboard.press("Enter");
    assert.deepEqual(await texts(page, IC, "outputs"), ["4 meses"]);
    await context.close();
  });

  test(`${IC}: the form fits a phone's first screen, with labels tied to each field`, async () => {
    const ctx = await open(IC, { viewport: { width: 360, height: 800 } }, realUrl(IC));
    const { page } = ctx;
    for (const name of ["Datas", BY_AGE]) {
      await pick(page, "modo", name);
      const button = await page.locator('button[type="submit"]').boundingBox();
      assert.ok(button.y + button.height <= 800, `${name}: submit button ends at ${button.y + button.height}`);
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      for (const box of await page.locator("[data-field-box]:visible input").all()) assert.ok((await box.boundingBox()).height >= 44);
    }
    // The two dates sit side by side, aligned, and the label names each one.
    await pick(page, "modo", "Datas");
    const [birth, on] = await Promise.all(["Nascimento", "Avaliação"].map((l) => page.getByLabel(l, { exact: true }).boundingBox()));
    assert.ok(birth.y === on.y && birth.x + birth.width <= on.x);
    await ctx.context.close();
  });

  test(`${IC}: no typed date leaves the browser or survives a reload`, async () => {
    const ctx = await openPrivate(realUrl(IC));
    const { page } = ctx;
    await enter(page, { semanas: "30", diasGestacao: "5", nascimento: "2026-03-17", avaliacao: "2026-11-29" });
    assert.equal(await hidden(page, IC, "result"), false);
    await enter(page, { avaliacao: "2026-03-18" }); // before 40 weeks: refused
    assert.equal(await hidden(page, IC, "result"), true);
    await enter(page, { avaliacao: "2026-11-29" });
    assert.deepEqual(await privacyReport(ctx), CLEAN);
    await page.reload();
    await page.waitForLoadState("networkidle");
    assert.equal(await field(page, "nascimento").inputValue(), "");
    assert.equal(await field(page, "semanas").inputValue(), "");
    assert.notEqual(await field(page, "avaliacao").inputValue(), "2026-11-29");
    const report = await privacyReport({ ...ctx, start: { ...ctx.start, requests: ctx.requests.length } });
    assert.deepEqual(report, CLEAN);
    await ctx.context.close();
  });

  test("positive control: a request carrying a typed date is recorded", async () => {
    const ctx = await openPrivate(realUrl(IC));
    const { page } = ctx;
    await field(page, "nascimento").fill("2026-03-17");
    const sent = page.waitForRequest(/x\.png/);
    await page.evaluate(() => {
      window.__img = new Image();
      window.__img.src = `/x.png?d=${document.querySelector('input[data-field="nascimento"]').value}`;
    });
    await sent;
    assert.deepEqual((await privacyReport(ctx)).markers, ["2026-03-17"]);
    await ctx.context.close();
  });

  test(`${IC}: the page says until when to correct, by which source, and what an age in months costs`, () => {
    const text = readFileSync(join(prod, "calculadoras", IC, "index.html"), "utf8").replace(/<[^>]+>/g, " ").replace(/\s+/g, " ");
    for (const sentence of [
      "Idade corrigida = idade cronológica − (40 semanas − idade gestacional ao nascer).",
      "a Caderneta da Criança usa a idade corrigida até 2 anos de idade cronológica, ou até 3 anos para quem nasceu com menos de 28 semanas.",
      "A AAP usa o termo até 3 anos.",
      "4 semanas valem 1 mês.",
      "o resultado pode ficar até 3 dias distante do calendário",
      "As vacinas seguem a idade cronológica, e não a corrigida",
    ]) {
      assert.ok(text.includes(sentence), sentence);
    }
  });

  // PDL-70: the unit trap and the alerts of the estimated GFR page.
  const GFR = "tfg-schwartz";
  const IN_UMOL = "Se o laudo está em µmol/L, divida o valor por 88,4 para ter mg/dL.";
  const UNDER_1 = "Com esta altura, a criança pode ter menos de 1 ano. A fórmula não vale para menores de 1 ano.";
  const OUT_OF_RANGE = "Os autores consideram a fórmula útil de 15 a 75 mL/min/1,73 m². Este resultado está fora dessa faixa.";
  // A repeated announcement ends in a space of its own, so it is read again.
  const typedGfr = (page, altura, creatinina) => typedIn(page, [["altura", altura], ["creatinina", creatinina]]);
  const spoken = async (page) => (await root$(page, GFR).locator('[data-role="status"]').textContent()).trimEnd();

  for (const colorScheme of ["light", "dark"]) {
    test(`${GFR}: a creatinine in µmol/L or a height in metres gives no result and says why (${colorScheme})`, async () => {
      const ctx = await open(GFR, { colorScheme, viewport: { width: 360, height: 740 } }, realUrl(GFR));
      const { page } = ctx;
      for (const umol of ["61", "18", "8,8"]) {
        await typedGfr(page, "117", umol);
        assert.deepEqual([await hidden(page, GFR, "result"), await hidden(page, GFR, "confirm")], [true, true], umol);
        assert.equal(await message(page, GFR, "creatinina"), `Acima do máximo aceito (8,7 mg/dL). ${IN_UMOL}`);
        assert.equal(await spoken(page), `1 campo precisa de correção. ${IN_UMOL}`);
      }
      assert.deepEqual(await axe(page), []);
      await typedGfr(page, "1,17", "0,69");
      assert.equal(await hidden(page, GFR, "result"), true);
      assert.match(await message(page, GFR, "altura"), /^Abaixo do mínimo aceito \(60 cm\)\. Digite a altura em centímetros/);
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      await checkClean(ctx);
      await ctx.context.close();
    });

    test(`${GFR}: the range line shows only outside 15 to 75, and a low height asks first (${colorScheme})`, async () => {
      const ctx = await open(GFR, { colorScheme, viewport: { width: 360, height: 740 } }, realUrl(GFR));
      const { page } = ctx;
      for (const [altura, creatinina, output, notes] of [
        ["117", "0,69", "70", []],
        ["117", "0,64", "76", [OUT_OF_RANGE]], // no confirmation: the line comes from the result alone
        ["165", "0,6", "114", [OUT_OF_RANGE]],
      ]) {
        await typedGfr(page, altura, creatinina);
        assert.equal(await hidden(page, GFR, "confirm"), true);
        assert.deepEqual(await texts(page, GFR, "outputs"), [`${output} mL/min/1,73 m²`]);
        assert.deepEqual(await texts(page, GFR, "notes"), notes);
        assert.equal(await spoken(page), [`Resultado: TFG estimada ${output} mL/min/1,73 m².`, ...notes].join(" "));
        assert.deepEqual(await axe(page), []);
      }
      assert.equal(await root$(page, GFR).locator('[data-role="notes"] li').isVisible(), true);
      await typedGfr(page, "81", "0,3");
      assert.equal(await hidden(page, GFR, "result"), true);
      assert.deepEqual(await texts(page, GFR, "warnings"), [`Altura: 81 cm está fora da faixa usual (82 cm a 190 cm). Confira o valor. ${UNDER_1}`]);
      assert.deepEqual(await axe(page), []);
      await page.keyboard.press("Enter");
      assert.deepEqual(await texts(page, GFR, "notes"), [OUT_OF_RANGE, UNDER_1]);
      // Editing a value clears the result and its notes.
      await typeIn(page, "creatinina", "0,4");
      assert.deepEqual([await hidden(page, GFR, "result"), await texts(page, GFR, "notes")], [true, []]);
      await checkClean(ctx);
      await ctx.context.close();
    });
  }

  test(`${GFR}: the page names the version, the assay, the ages and the range, and gives no stage or dose advice`, () => {
    const html = readFileSync(join(prod, "calculadoras", GFR, "index.html"), "utf8");
    const text = html.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ");
    for (const s of ["É a versão de 2009", "rastreável a IDMS", "de 1 a 16 anos", "de 15 a 75 mL/min/1,73 m²", "não orienta ajuste de dose de medicamentos", IN_UMOL.slice(-25)]) {
      assert.ok(text.includes(s), s);
    }
    assert.doesNotMatch(text, /\bG[1-5][ab]?\b|estágio [1-5]|TFG (?:baixa|normal|reduzida)\b(?! demais)/i);
  });

  test(`${GFR}: no typed value leaves the browser or survives a reload`, async () => {
    const ctx = await openPrivate(realUrl(GFR));
    const { page } = ctx;
    await typedGfr(page, A, LOW_A); // an unusual creatinine: asks for confirmation
    assert.equal(await hidden(page, GFR, "confirm"), false);
    await page.keyboard.press("Enter");
    assert.equal(await hidden(page, GFR, "result"), false);
    assert.deepEqual(await privacyReport(ctx), CLEAN);
    await page.reload();
    await page.waitForLoadState("networkidle");
    assert.deepEqual(await Promise.all(["altura", "creatinina"].map((f) => field(page, f).inputValue())), ["", ""]);
    const report = await privacyReport({ ...ctx, start: { ...ctx.start, requests: ctx.requests.length } });
    assert.deepEqual(report, CLEAN);
    await ctx.context.close();
  });

  test("on every calculator the fields fill the form's width, on a phone and on a desktop", async () => {
    for (const { id } of PAGES) for (const width of [360, 1280]) {
      const ctx = await open(id, { viewport: { width, height: 740 } }, realUrl(id));
      const edges = await root$(ctx.page, id).evaluate((root) => {
        const box = (n) => n.getBoundingClientRect();
        const fields = [...root.querySelectorAll(".calc-campo:not(.calc-escolha, [hidden]) input")].map(box);
        const form = box(root.querySelector("fieldset"));
        return [Math.min(...fields.map((f) => f.left)) - form.left, form.right - fields.at(-1).right];
      });
      assert.ok(edges.every((e) => Math.abs(e) < 0.5), `${id}, ${width} px: ${edges}`);
      await ctx.context.close();
    }
  });

  for (const width of [320, 360, 390, 1280]) {
    test(`${GFR}: the inputs line up, with or without a message, and the result stays on one line (${width} px)`, async () => {
      const ctx = await open(GFR, { viewport: { width, height: 740 } }, realUrl(GFR));
      const { page } = ctx;
      const boxes = () => Promise.all(["altura", "creatinina"].map((f) => field(page, f).boundingBox()));
      const aligned = async (when) => {
        const [a, c] = await boxes();
        // At 320 px each field has its own row.
        if (width === 320) assert.ok(a.y + a.height <= c.y && a.width === c.width, when);
        else assert.ok(Math.abs(a.y - c.y) < 0.5 && Math.abs(a.width - c.width) < 0.5, `${when}: ${a.y} and ${c.y}`);
      };
      await aligned("empty");
      await typedGfr(page, "117", "61");
      await aligned("message on creatinine");
      await typedGfr(page, "1,17", "0,69");
      await aligned("message on height");
      await typedGfr(page, "208", "0,1"); // 859, as wide as a result gets
      await page.keyboard.press("Enter");
      assert.deepEqual(await texts(page, GFR, "outputs"), ["859 mL/min/1,73 m²"]);
      const [height, line] = await root$(page, GFR).locator('[data-role="outputs"] dd').evaluate((n) => [n.offsetHeight, parseFloat(getComputedStyle(n).lineHeight)]);
      assert.ok(height < 1.5 * line, `${height} px high, lines of ${line} px`);
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      await checkClean(ctx);
      await ctx.context.close();
    });
  }

  // PDL-172: the choice of formula on the production page.
  const scUrl = () => realUrl("superficie-corporal");
  const formula = (page) => page.getByRole("combobox", { name: "Fórmula", exact: true });

  for (const colorScheme of ["light", "dark"]) {
    test(`superficie-corporal: each formula, chosen by keyboard, gives its published case and passes axe (${colorScheme})`, async () => {
      const ctx = await open("superficie-corporal", { colorScheme }, scUrl());
      const { page } = ctx;
      assert.equal(await formula(page).inputValue(), "mosteller");
      assert.deepEqual(await formula(page).locator("option").allInnerTexts(), FORMULAS.map((f) => f.label));
      for (const f of FORMULAS) {
        // From the last formula's result: the change clears it before anything is typed.
        await pick(page, "formula", f.label);
        if (f.id !== "mosteller") {
          assert.equal(await hidden(page, "superficie-corporal", "result"), true, f.label);
          assert.deepEqual(await texts(page, "superficie-corporal", "outputs"), []);
        }
        assert.equal(await formula(page).inputValue(), f.id);
        await typed(page, f.peso, f.altura);
        assert.deepEqual(await texts(page, "superficie-corporal", "outputs"), [f.output]);
        const named = root$(page, "superficie-corporal").locator('[data-role="chosen"]');
        assert.equal(await named.innerText(), `Fórmula: ${f.label}`);
        assert.equal(await named.isVisible(), true);
        const status = await root$(page, "superficie-corporal").locator('[data-role="status"]').textContent();
        assert.equal(status, `Resultado: Superfície corporal ${f.output}; Fórmula: ${f.label}.`);
        assert.deepEqual(await axe(page), [], f.label);
      }
      await checkClean(ctx);
      await ctx.context.close();
    });
  }

  test("superficie-corporal: the formula sits above weight and height, and the form fits a phone's first screen", async () => {
    for (const viewport of [{ width: 360, height: 740 }, { width: 320, height: 740 }]) {
      const ctx = await open("superficie-corporal", { viewport }, scUrl());
      const { page } = ctx;
      const box = await formula(page).boundingBox();
      assert.ok(box.height >= 44, `select is ${box.height} px high`);
      for (const f of ["peso", "altura"]) assert.ok(box.y + box.height <= (await field(page, f).boundingBox()).y, f);
      const button = await page.locator('button[type="submit"]').boundingBox();
      assert.ok(button.y + button.height <= viewport.height, `submit button ends at ${button.y + button.height}`);
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      await ctx.context.close();
    }
  });

  test("superficie-corporal: the chosen formula never leaves the browser, and a reload returns to Mosteller", async () => {
    const ctx = await openPrivate(scUrl());
    const { page } = ctx;
    await pick(page, "formula", "Gehan-George");
    await typed(page, B, A);
    assert.equal(await hidden(page, "superficie-corporal", "result"), false);
    assert.deepEqual(await privacyReport(ctx), CLEAN);
    await page.reload();
    await page.waitForLoadState("networkidle");
    assert.equal(await formula(page).inputValue(), "mosteller");
    const report = await privacyReport({ ...ctx, start: { ...ctx.start, requests: ctx.requests.length } });
    assert.deepEqual(report, CLEAN);
    await ctx.context.close();
  });

  test("positive control: a request carrying the chosen formula is recorded", async () => {
    const ctx = await openPrivate(scUrl());
    const { page } = ctx;
    await pick(page, "formula", "Gehan-George");
    const sent = page.waitForRequest(/x\.png/);
    await page.evaluate(() => {
      window.__img = new Image();
      window.__img.src = `/x.png?f=${document.querySelector("select").value}`;
    });
    await sent;
    assert.deepEqual((await privacyReport(ctx)).markers, ["gehanGeorge"]);
    await ctx.context.close();
  });

  // PDL-69: the target height, whose child's sex starts unselected.
  const AA = ALVO.id;
  const sex = (page) => page.getByRole("combobox", { name: "Sexo da criança", exact: true });
  const parents = async (page, pai, mae) => {
    await typeIn(page, "pai", pai);
    await typeIn(page, "mae", mae);
    await page.keyboard.press("Enter");
  };
  const status = (page) => root$(page, AA).locator('[data-role="status"]').textContent();
  /** In this state, axe finds nothing and the page does not scroll sideways on either phone width. */
  const sound = async (page, state) => {
    assert.deepEqual(await axe(page), [], state);
    const { width, height } = page.viewportSize();
    for (const w of [360, 320]) {
      await page.setViewportSize({ width: w, height });
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `${state} at ${w} px`);
    }
    await page.setViewportSize({ width, height });
  };

  for (const colorScheme of ["light", "dark"]) {
    test(`${AA}: no result until the sex is chosen, then the published cases, by keyboard (${colorScheme})`, async () => {
      const ctx = await open(AA, { colorScheme, viewport: { width: 360, height: 740 } }, realUrl(AA));
      const { page } = ctx;
      assert.equal(await sex(page).inputValue(), "");
      assert.equal(await sex(page).evaluate((s) => s.selectedOptions[0].textContent.trim()), "Escolha…");
      await sound(page, "empty");

      await parents(page, "175", "165");
      assert.equal(await hidden(page, AA, "result"), true);
      assert.deepEqual(await texts(page, AA, "outputs"), []);
      assert.equal(await message(page, AA, "sexo"), "Escolha uma opção.");
      assert.equal(await root$(page, AA).locator('[data-for="sexo"]').isVisible(), true);
      assert.equal(await status(page), "1 campo precisa de correção.");
      assert.equal(await sex(page).evaluate((s) => s === document.activeElement), true);
      assert.equal(await sex(page).getAttribute("aria-invalid"), "true");
      assert.equal(await sex(page).getAttribute("aria-describedby"), `calc-${AA}-sexo-msg`);
      await sound(page, "choice error");

      for (const [label, pai, mae, outputs] of [
        ["Menino", "175", "165", ["176,5 cm", "171,5 cm", "181,5 cm"]],
        ["Menina", "184", "163", ["167,0 cm", "162,0 cm", "172,0 cm"]],
        ["Menino", "184", "163", ["180,0 cm", "175,0 cm", "185,0 cm"]],
        ["Menina", "173", "160", ["160,0 cm", "155,0 cm", "165,0 cm"]],
      ]) {
        // Choosing clears the error or the last result before anything is typed.
        await pick(page, "sexo", label);
        assert.equal(await root$(page, AA).locator('[data-for="sexo"]').isHidden(), true);
        assert.equal(await sex(page).getAttribute("aria-invalid"), null);
        assert.equal(await hidden(page, AA, "result"), true);
        assert.deepEqual(await texts(page, AA, "outputs"), []);
        await parents(page, pai, mae);
        assert.deepEqual(await texts(page, AA, "outputs"), outputs);
        assert.equal(await root$(page, AA).locator('[data-role="chosen"]').innerText(), `Sexo da criança: ${label}`);
        assert.deepEqual(await texts(page, AA, "inputs"), [`Sexo da criança: ${label}`, `Altura do pai: ${pai} cm`, `Altura da mãe: ${mae} cm`]);
        assert.equal(
          await status(page),
          `Resultado: Altura-alvo ${outputs[0]}; Limite inferior (− 5 cm) ${outputs[1]}; Limite superior (+ 5 cm) ${outputs[2]}; Sexo da criança: ${label}.`,
        );
        await sound(page, label);
      }

      // Editing a height clears the result too.
      await typeIn(page, "pai", "180");
      assert.equal(await hidden(page, AA, "result"), true);
      await checkClean(ctx);
      await ctx.context.close();
    });

    test(`${AA}: a height in metres is refused, and an unusual parent asks first (${colorScheme})`, async () => {
      const ctx = await open(AA, { colorScheme, viewport: { width: 320, height: 740 } }, realUrl(AA));
      const { page } = ctx;
      // Nothing filled in: every field is asked for, and focus goes to the first, the sex.
      await parents(page, "", "");
      assert.equal(await status(page), "3 campos precisam de correção.");
      assert.equal(await sex(page).evaluate((s) => s === document.activeElement), true);
      await pick(page, "sexo", "Menina");

      await parents(page, "1,75", "1,65");
      assert.equal(await hidden(page, AA, "result"), true);
      const metres = ["Digite a altura do pai em centímetros, por exemplo 175.", "Digite a altura da mãe em centímetros, por exemplo 165."];
      assert.equal(await message(page, AA, "pai"), `Abaixo do mínimo aceito (100 cm). ${metres[0]}`);
      assert.equal(await message(page, AA, "mae"), `Abaixo do mínimo aceito (100 cm). ${metres[1]}`);
      assert.equal(await status(page), `2 campos precisam de correção. ${metres.join(" ")}`);
      await sound(page, "error");

      const notes = ["A estimativa é menos confiável quando o pai é muito alto.", "A estimativa é menos confiável quando a mãe é muito baixa."];
      await parents(page, "198,1", "143,9");
      assert.equal(await hidden(page, AA, "result"), true);
      assert.deepEqual(await texts(page, AA, "warnings"), [
        `Altura do pai: 198,1 cm está fora da faixa usual (155 cm a 198 cm). Confira o valor. ${notes[0]}`,
        `Altura da mãe: 143,9 cm está fora da faixa usual (144 cm a 183 cm). Confira o valor. ${notes[1]}`,
      ]);
      await sound(page, "confirmation");
      await page.keyboard.press("Enter");
      // (198.1 + 143.9 − 13) ÷ 2, derived.
      assert.deepEqual(await texts(page, AA, "outputs"), ["164,5 cm", "159,5 cm", "169,5 cm"]);
      assert.deepEqual(await texts(page, AA, "notes"), notes);
      await sound(page, "result");
      await checkClean(ctx);
      await ctx.context.close();
    });
  }

  test(`${AA}: the page gives the source, the range's meaning and the limits, and classifies no child`, async () => {
    const ctx = await open(AA, {}, realUrl(AA));
    const { page } = ctx;
    const section = async (id) => (await page.locator(`#${id}`).textContent()).replace(/\s+/g, " ");
    assert.match(await section("formula"), /Sociedade Brasileira de Pediatria \(SBP\), no Manual de Orientação nº 64, de 2023/);
    const limits = await section("limitacoes");
    for (const sentence of [
      "não uma previsão da altura final",
      "Uma altura fora da faixa de ± 5 cm não é, por si só, anormal.",
      "o Manual MSD usa ± 8,5 cm",
      "usa ± 10,2 cm, dois desvios-padrão",
      "quando os pais também tiveram problemas de crescimento",
      "nem indica quando encaminhar",
    ]) {
      assert.ok(limits.includes(sentence), sentence);
    }
    assert.doesNotMatch(await page.locator("article").textContent(), /baixa estatura|alta estatura|estatura normal/i);
    await ctx.context.close();
  });

  test(`${AA}: neither the heights nor the chosen sex leave the browser, and a reload starts unselected`, async () => {
    const ctx = await openPrivate(realUrl(AA));
    const { page } = ctx;
    await pick(page, "sexo", "Menina");
    await parents(page, A, "143,6017"); // below the mother's usual height: asks for confirmation
    assert.equal(await hidden(page, AA, "confirm"), false);
    await page.keyboard.press("Enter");
    assert.equal(await hidden(page, AA, "result"), false);
    assert.deepEqual(await privacyReport(ctx), CLEAN);
    await page.reload();
    await page.waitForLoadState("networkidle");
    assert.equal(await sex(page).inputValue(), "");
    assert.deepEqual(await Promise.all(["pai", "mae"].map((f) => field(page, f).inputValue())), ["", ""]);
    const report = await privacyReport({ ...ctx, start: { ...ctx.start, requests: ctx.requests.length } });
    assert.deepEqual(report, CLEAN);
    await ctx.context.close();
  });

  test("positive control: a request carrying the chosen sex is recorded", async () => {
    const ctx = await openPrivate(realUrl(AA));
    const { page } = ctx;
    await pick(page, "sexo", "Menina");
    const sent = page.waitForRequest(/x\.png/);
    await page.evaluate(() => {
      window.__img = new Image();
      window.__img.src = `/x.png?s=${document.querySelector("select").value}`;
    });
    await sent;
    assert.deepEqual((await privacyReport(ctx)).markers, ["menina"]);
    await ctx.context.close();
  });
});
