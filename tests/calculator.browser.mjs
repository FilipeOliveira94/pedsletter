// Browser test of the <Calculator> component (PDL-54), run by
// `make calc-browser` after `make build` and `make fixture-check`. Not named
// *.test.mjs, so `make test` (which runs before any build) skips it.
//
// It serves dist-fixtures/ from a local server that sends the calculator
// page policy below and drives Chromium (Playwright) with the keyboard only.
// axe-core checks each state. The production build (dist/) is checked too:
// no fixture page and no script reach it.
import assert from "node:assert/strict";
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

// The policy a calculator page needs (PDL-57 ships it in _headers): scripts
// from the site only, no inline script, no connection, no form submission.
const CSP = "script-src 'self'; connect-src 'none'; form-action 'none'";
const TYPES = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript",
  ".css": "text/css",
  ".svg": "image/svg+xml",
  ".woff2": "font/woff2",
  ".png": "image/png",
  ".xml": "application/xml",
};

function serve() {
  const server = createServer((req, res) => {
    const path = decodeURIComponent(new URL(req.url ?? "/", "http://x").pathname);
    let file = normalize(join(site, path));
    if (file !== site && !file.startsWith(site + sep)) {
      res.writeHead(403).end();
      return;
    }
    if (existsSync(file) && statSync(file).isDirectory()) file = join(file, "index.html");
    if (!existsSync(file)) {
      res.writeHead(404).end();
      return;
    }
    res.writeHead(200, { "Content-Type": TYPES[extname(file)] ?? "application/octet-stream", "Content-Security-Policy": CSP });
    res.end(readFileSync(file));
  });
  return new Promise((ok) => server.listen(0, "127.0.0.1", () => ok(server)));
}

let server;
let origin;
let browser;

before(async () => {
  assert.ok(existsSync(join(site, "teste/calculadoras/demo/index.html")), "run make fixture-check first");
  server = await serve();
  origin = `http://127.0.0.1:${server.address().port}`;
  browser = await chromium.launch();
});

after(async () => {
  await browser?.close();
  server?.close();
});

/** A fresh page with the CSP violation and request recorders. */
async function open(id, options = {}) {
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
  await page.goto(`${origin}/teste/calculadoras/${id}/`);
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
  assert.deepEqual(await page.evaluate(() => window.__violations), [], "CSP violations");
  for (const r of requests) {
    assert.ok(r.url.startsWith(`${origin}/`), `request to another origin: ${r.url}`);
    assert.equal(r.method, "GET", `non-GET request: ${r.url}`);
    assert.ok(!r.url.includes("?"), `request with a query: ${r.url}`);
  }
  assert.deepEqual(dialogs, []);
  assert.equal(new URL(page.url()).search, "");
  assert.equal(new URL(page.url()).hash, "");
  assert.equal(await page.evaluate(() => localStorage.length + sessionStorage.length), 0);
}

describe("built pages", () => {
  test("production build: no fixture page and no script", () => {
    assert.ok(existsSync(join(prod, "index.html")), "run make build first");
    assert.ok(!existsSync(join(prod, "teste")));
    const astro = join(prod, "_astro");
    const scripts = existsSync(astro) ? readdirSync(astro).filter((f) => /\.m?js$/.test(f)) : [];
    assert.deepEqual(scripts, []);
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
