// Browser test of the <Calculator> component (PDL-54), run by
// `make calc-browser` after `make build` and `make fixture-check`. Not named
// *.test.mjs, so `make test` (which runs before any build) skips it.
//
// It serves dist-fixtures/ from a local server that sends, for each path, the
// Content-Security-Policy the built _headers gives it as Cloudflare applies it
// (scripts/site_check.py --csp-for, PDL-57; a fixture page takes the policy of
// its /calculadoras/ path), and drives Chromium (Playwright) with the keyboard
// only. axe-core checks each state. The production build (dist/) is served and
// checked too: no fixture page reaches it, only the calculator pages load a
// script, and each real calculator gives its published example (PDL-61). The privacy tests (PDL-57)
// prove that no typed value leaves the browser: no request, no storage, nothing
// in the URL, each check with a positive control.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { createServer } from "node:http";
import { createRequire } from "node:module";
import { extname, join, normalize, resolve, sep } from "node:path";
import { after, before, describe, test } from "node:test";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const root = fileURLToPath(new URL("..", import.meta.url));
const site = join(root, "dist-fixtures");
const prod = join(root, "dist");
const axeSource = readFileSync(createRequire(import.meta.url).resolve("axe-core/axe.min.js"), "utf8");

// The policy a calculator page needs: scripts from the site only, no inline
// script, no connection, no form submission (public/_headers, PDL-57).
const CALC_CSP = "script-src 'self'; script-src-attr 'none'; connect-src 'none'; form-action 'none'";
const cspCache = new Map();

/** The CSP the built _headers gives `path` (site_check.py emulates Cloudflare's rules). */
function cspFor(path) {
  if (!cspCache.has(path)) {
    const r = spawnSync("python3", [join(root, "scripts/site_check.py"), "--csp-for", path, join(site, "_headers")], {
      cwd: root,
      encoding: "utf8",
    });
    assert.equal(r.status, 0, `--csp-for ${path}: ${r.stderr}`);
    cspCache.set(path, r.stdout.trim());
  }
  return cspCache.get(path);
}
const TYPES = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript",
  ".css": "text/css",
  ".svg": "image/svg+xml",
  ".woff2": "font/woff2",
  ".png": "image/png",
  ".xml": "application/xml",
};

function serve(dir) {
  const server = createServer((req, res) => {
    const path = decodeURIComponent(new URL(req.url ?? "/", "http://x").pathname);
    let file = normalize(join(dir, path));
    if (file !== dir && !file.startsWith(dir + sep)) {
      res.writeHead(403).end();
      return;
    }
    if (existsSync(file) && statSync(file).isDirectory()) file = join(file, "index.html");
    if (!existsSync(file)) {
      res.writeHead(404).end();
      return;
    }
    res.writeHead(200, { "Content-Type": TYPES[extname(file)] ?? "application/octet-stream", "Content-Security-Policy": cspFor(path) });
    res.end(readFileSync(file));
  });
  return new Promise((ok) => server.listen(0, "127.0.0.1", () => ok(server)));
}

// The calculators of the production build (PDL-61), each with a published case
// of its cases.json typed with a decimal comma where it has one.
const REAL = [
  {
    id: "superficie-corporal",
    title: "Superfície corporal (Mosteller)",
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
  // The fixture pages run under exactly the shipped calculator policy, and every other path under script-src 'none'.
  assert.equal(cspFor("/teste/calculadoras/demo/"), CALC_CSP);
  assert.equal(cspFor("/"), "script-src 'none'");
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

async function axe(page) {
  await page.evaluate(axeSource);
  const { violations } = await page.evaluate(() => window.axe.run(document));
  return violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`);
}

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
  test("production build: no fixture page, and scripts only on the calculator pages", () => {
    assert.ok(existsSync(join(prod, "index.html")), "run make build first");
    assert.ok(!existsSync(join(prod, "teste")));
    const pages = readdirSync(prod, { recursive: true }).filter((f) => f.endsWith(".html"));
    const withScript = pages.filter((f) => /<script\b/i.test(readFileSync(join(prod, f), "utf8")));
    assert.deepEqual(withScript.sort(), REAL.map((c) => join("calculadoras", c.id, "index.html")).sort());
  });

  for (const { id, title } of REAL) {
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
      assert.doesNotMatch(text, /mg\/|\/kg|\/dia/, "a dose unit");
      for (const [, attrs, body] of html.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script>/gi)) {
        assert.match(attrs, /\bsrc="\/_astro\/[^"]+\.js"/);
        assert.equal(body.trim(), "");
      }
      assert.doesNotMatch(html, /<input\b[^>]*\bname=/i);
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
    for (const id of ["demo", "suspensa", "nao-definida"]) {
      const html = readFileSync(join(site, "teste/calculadoras", id, "index.html"), "utf8");
      const tags = [...html.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script>/gi)];
      assert.ok(tags.length > 0, id);
      for (const [, attrs, body] of tags) {
        assert.match(attrs, /\bsrc="\/_astro\/[^"]+\.js"/, `${id}: script without a same-site src`);
        assert.equal(body.trim(), "", `${id}: inline script body`);
      }
      assert.doesNotMatch(html, /<input\b[^>]*\bname=/i, `${id}: input with a name`);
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
const MARKERS = ["3291", "6017"];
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

describe("the real calculators, from the production build (PDL-61)", () => {
  const typed = async (page, peso, altura) => {
    await typeIn(page, "peso", peso);
    await typeIn(page, "altura", altura);
    await page.keyboard.press("Enter");
  };
  const texts = (page, id, role) => root$(page, id).locator(`[data-role="${role}"]`).locator("dd, li").allTextContents();
  const hidden = (page, id, role) => root$(page, id).locator(`[data-role="${role}"]`).isHidden();
  const message = (page, id, f) => root$(page, id).locator(`[data-for="${f}"]`).textContent();

  for (const viewport of [{ width: 1280, height: 800 }, { width: 360, height: 740 }]) {
    test(`the switcher links every calculator and marks the current one (${viewport.width} px)`, async () => {
      const ctx = await open("imc", { viewport }, realUrl("imc"));
      const { page } = ctx;
      const links = page.locator(".calc-nav a");
      const hrefs = await links.evaluateAll((all) => all.map((a) => a.getAttribute("href")));
      assert.deepEqual(hrefs.sort(), REAL.map((c) => `/calculadoras/${c.id}/`).sort());
      assert.deepEqual(await page.locator('.calc-nav a[aria-current="page"]').allInnerTexts(), ["IMC"]);
      // On the left of the calculator on a desktop, above it on a phone.
      const nav = await page.locator(".calc-nav").boundingBox();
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
        await typed(page, c.peso, c.altura);
        assert.equal(await hidden(page, c.id, "result"), false);
        assert.deepEqual(await texts(page, c.id, "outputs"), c.outputs);
        assert.deepEqual(await texts(page, c.id, "inputs"), [`Peso: ${c.peso} kg`, `Altura: ${c.altura} cm`]);
        assert.deepEqual(await texts(page, c.id, "steps"), c.steps);
        assert.doesNotMatch(await root$(page, c.id).innerText(), CATEGORY);
        assert.deepEqual(await axe(page), []);
        await checkClean(ctx);
        await ctx.context.close();
      });
    }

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
});
