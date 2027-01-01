// Browser test of the search popup (PDL-93), run by `make calc-browser` after
// `make build` and `make fixture-check`. It drives the fixture build in
// Chromium under the shipped CSP: what leaves the browser while someone
// searches, edition text as text, the failure paths, the keyboard, the fade and
// the page without JavaScript. The matching itself is in busca.test.mjs.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { after, before, describe, test } from "node:test";
import { chromium, firefox, webkit } from "playwright";
import { axe, cspFor, pagesOf, prod, scriptsOf, serve, site } from "./browser-site.mjs";

const EDITION = "/edicoes/2026-11-16-resumo/";
const INDEX = "/busca/indice.json";
const NOTHING = "Nenhum item encontrado. Confira a grafia ou veja por categoria.";
const FAILED = "Não foi possível carregar a busca. Digite de novo para tentar outra vez ou veja por categoria.";

let server;
let origin;
let browser;
before(async () => {
  assert.equal(cspFor("/busca/"), "script-src 'self'; script-src-attr 'none'; connect-src 'self'");
  server = await serve(site);
  origin = `http://127.0.0.1:${server.address().port}`;
  // CI installs Chromium only; SEARCH_BROWSER=firefox or webkit runs a test by hand in the others.
  browser = await { chromium, firefox, webkit }[process.env.SEARCH_BROWSER ?? "chromium"].launch();
});
after(async () => {
  await browser?.close();
  server?.close();
});

/** A page with every request and every error it causes; `index` answers the index request. */
async function open(path = "/", options = {}, index) {
  const context = await browser.newContext({ locale: "pt-BR", viewport: { width: 390, height: 780 }, reducedMotion: "reduce", ...options });
  const page = await context.newPage();
  const errors = [];
  const requests = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  page.on("request", (r) => requests.push({ url: r.url(), method: r.method(), body: r.postData(), headers: r.headers(), type: r.resourceType() }));
  if (index) await page.route(`**${INDEX}`, index);
  await page.goto(origin + path);
  const fetched = () => requests.filter((r) => new URL(r.url).pathname === INDEX).length;
  return { context, page, errors, requests, fetched };
}

const icon = (page) => page.getByRole("link", { name: "Buscar", exact: true });
const box = (page) => page.getByRole("dialog", { name: "Busca", exact: true });
const field = (page) => box(page).getByRole("textbox", { name: "Buscar nas edições" });
const status = (page) => box(page).getByRole("status");
const results = (page) => box(page).locator("ol a");
const categories = (page) => box(page).getByRole("navigation", { name: "Itens por categoria" });
const saw = (page, text) => page.waitForFunction((t) => document.querySelector(".busca-estado").textContent === t, text);
const found = (page) => page.waitForFunction(() => /encontrados?[.;]/.test(document.querySelector(".busca-estado").textContent));

/** An index in the shape of src/lib/busca.ts, one edition per list of items. */
const fake = (...editions) => ({
  aviso: "confira no artigo",
  edicoes: editions.map((itens, i) => ({ id: `2026-11-${16 - i}-resumo`, data: `${16 - i}/11/2026`, itens })),
});
const answer = (value) => (route) => route.fulfill({ contentType: "application/json", body: typeof value === "string" ? value : JSON.stringify(value) });

describe("search popup", () => {
  test("every page has the icon; a calculator page and the 404 page have no popup and no search script", () => {
    for (const dir of [prod, site]) {
      for (const f of pagesOf(dir)) {
        const html = readFileSync(join(dir, f), "utf8");
        const plain = f.includes("calculadoras/") || f === "404.html";
        assert.equal(html.split('class="lupa" href="/busca/"').length, 2, f);
        assert.equal(html.includes("<dialog"), !plain, f);
        assert.equal(scriptsOf(html).filter(([attrs]) => attrs.includes("Busca.astro")).length, plain ? 0 : 1, f);
      }
    }
  });

  test("a lone last letter that matches nothing lists the words it starts, and says so", async () => {
    const { context, page, errors } = await open("/", {}, answer(fake([[1, "artigo", "Fonte", "Choque séptico", "coorte"]])));
    await icon(page).click();
    await field(page).pressSequentially("choque s");
    await saw(page, "Mostrando 1 item com palavras que começam com “s”.");
    assert.equal(await results(page).count(), 1);
    await field(page).pressSequentially(" ");
    await saw(page, NOTHING);
    assert.deepEqual(errors, []);
    await context.close();
  });

  test("nothing typed leaves the browser: one fixed request, no address, no storage", async () => {
    const { context, page, errors, requests, fetched } = await open("/");
    await icon(page).click();
    assert.equal(fetched(), 0, "opening the popup fetches nothing");
    const before = requests.length;
    await field(page).pressSequentially("ficticio");
    await found(page);
    await page.keyboard.press("Enter");
    await field(page).fill("periódico alerta");
    await found(page);
    await field(page).fill("zzsemresultado");
    await saw(page, NOTHING);
    await page.waitForLoadState("networkidle");
    assert.deepEqual(requests.slice(before).map((r) => r.url.replace(origin, "")), [INDEX]);
    assert.equal(page.url(), `${origin}/`);
    // Open a result, come back, search again.
    await field(page).fill("ficticio");
    await found(page);
    await results(page).first().click();
    await page.waitForURL(/edicoes/);
    await page.goBack();
    await found(page);
    const typed = /fict[ií]cio(?!-)|peri[oó]dico|alerta|zzsem/i;
    for (const r of requests) {
      assert.equal(r.method, "GET", r.url);
      assert.equal(r.body, null, r.url);
      assert.ok(r.url.startsWith(origin), r.url);
      assert.doesNotMatch(decodeURIComponent(r.url) + JSON.stringify(r.headers), typed);
    }
    assert.deepEqual(await page.evaluate(() => [{ ...localStorage }, { ...sessionStorage }, document.cookie, history.state]), [{}, {}, "", null]);
    assert.deepEqual(await context.cookies(), []);
    assert.deepEqual(errors, []);
    await context.close();
  });

  test("a result shows category, title, date and source, and opens that item", async () => {
    const { context, page } = await open("/sobre/");
    await icon(page).click();
    await field(page).fill("hemoglobina 95");
    await saw(page, "1 item encontrado.");
    assert.equal(await results(page).count(), 1);
    assert.equal((await results(page).textContent()).replace(/\s+/g, " "), "Artigo Artigo fictício A: 5 mg/kg (confira no artigo) em dose única 16/11/2026 · Periódico Fictício");
    assert.equal(await categories(page).isVisible(), false);
    await results(page).click();
    await page.waitForURL(`${origin}${EDITION}#Item-1`);
    assert.equal(await page.locator("#Item-1").isVisible(), true);
    assert.equal(await box(page).isVisible(), false);
    await context.close();
  });

  test("a result on the page already open closes the popup and shows the item", async () => {
    const { context, page } = await open(`${EDITION}#Item-2`);
    await icon(page).click();
    await field(page).fill("hemoglobina");
    await found(page);
    await results(page).click();
    assert.equal(await box(page).isVisible(), false);
    assert.equal(page.url(), `${origin}${EDITION}#Item-1`);
    assert.equal(await page.locator("#Item-1").isVisible(), true);
    await context.close();
  });

  // PDL-230. Without the hash, and with the item's own hash already open.
  test("after a result on the same page, Tab goes to the item's first link", async () => {
    for (const hash of ["", "#Item-1"]) {
      for (const how of ["keyboard", "mouse"]) {
        const { context, page } = await open(EDITION + hash);
        await icon(page).focus();
        await page.keyboard.press("Enter");
        await page.keyboard.type("hemoglobina");
        await found(page);
        if (how === "mouse") await results(page).click();
        else {
          await results(page).focus();
          await page.keyboard.press("Enter");
        }
        await box(page).waitFor({ state: "hidden" });
        const item = page.locator("#Item-1");
        assert.equal(await item.evaluate((s) => s === document.activeElement), true, `${how} ${hash}: the item has the focus`);
        const ring = await item.evaluate((s) => getComputedStyle(s).outlineStyle);
        assert.equal(ring !== "none", how === "keyboard", `${how}: a ring for the keyboard only, got ${ring}`);
        await page.keyboard.press("Tab");
        assert.equal(await item.evaluate((s) => s.querySelector("a[href], button") === document.activeElement), true, `${how} ${hash}: its first link`);
        assert.equal(await item.getAttribute("tabindex"), null);
        assert.equal(page.url(), `${origin}${EDITION}#Item-1`);
        await context.close();
      }
    }
  });

  // PDL-230: here the popup opens by itself, so there is no focus to give back.
  test("closing the popup of /busca/ leaves the focus on the icon", async () => {
    for (const close of [
      (page) => page.keyboard.press("Escape"),
      (page) => box(page).getByRole("button", { name: "Fechar a busca" }).click(),
      async (page) => {
        assert.ok(await page.evaluate(() => document.elementFromPoint(5, 400).matches("dialog.busca")), "the point is on the faded page");
        await page.mouse.click(5, 400);
      },
    ]) {
      const { context, page } = await open("/busca/");
      await field(page).waitFor();
      await close(page);
      await box(page).waitFor({ state: "hidden" });
      await page.waitForFunction(() => document.activeElement.classList.contains("lupa"), null, { timeout: 5000 });
      await context.close();
    }
  });

  test("Back from a result reopens the search with its text and results", async () => {
    for (const path of ["/", "/busca/"]) {
      const { context, page } = await open(path);
      if (path === "/") await icon(page).click();
      await field(page).fill("ficticio");
      await found(page);
      const n = await results(page).count();
      assert.ok(n > 1);
      await results(page).first().click();
      await page.waitForURL(/edicoes/);
      await page.goBack();
      await found(page);
      assert.equal(await box(page).isVisible(), true);
      assert.equal(await field(page).inputValue(), "ficticio");
      assert.equal(await results(page).count(), n);
      // Nothing had the focus before it reopened: closing leaves it on the icon.
      await page.keyboard.press("Escape");
      await page.waitForFunction(() => document.activeElement.classList.contains("lupa"));
      await context.close();
    }
  });

  test("one character, nothing found and too many results each say so", async () => {
    const many = Array.from({ length: 45 }, (_, i) => [i + 1, "artigo", "Fonte", `Asma ${i + 1}`, "x"]);
    const { context, page, fetched } = await open("/", {}, answer(fake(many)));
    await icon(page).click();
    assert.equal(await status(page).textContent(), "");
    await field(page).fill("a");
    await saw(page, "Digite pelo menos 2 letras.");
    assert.equal(fetched(), 0);
    await field(page).fill("as");
    await saw(page, "45 itens encontrados; aqui estão os 30 primeiros.");
    assert.equal(await results(page).count(), 30);
    assert.equal(await results(page).last().locator(".busca-titulo").innerText(), "Asma 30");
    await field(page).fill("asmma");
    await saw(page, NOTHING);
    assert.equal(await results(page).count(), 0);
    assert.deepEqual(await categories(page).getByRole("link").allInnerTexts(), ["Artigos", "Diretrizes", "Alertas", "Notícias"]);
    await categories(page).getByRole("link", { name: "Diretrizes" }).click();
    await page.waitForURL(`${origin}/categorias/diretriz/`);
    await context.close();
  });

  test("edition text is only ever text", async () => {
    const hostile = '<img src=x onerror="document.title=1"><b>zinco</b> & "aspas"';
    const { context, page, errors, requests } = await open("/", {}, answer(fake([[1, 'x" onclick="1', hostile, hostile, "asma"], [2, "alerta", "F", "Asma", "x"]])));
    const title = await page.title();
    await icon(page).click();
    await field(page).fill("asma");
    await saw(page, "2 itens encontrados.");
    assert.equal(await results(page).nth(0).locator(".busca-titulo").textContent(), "Asma");
    assert.equal(await results(page).nth(1).locator(".busca-titulo").textContent(), hostile);
    assert.equal(await box(page).locator("ol img, ol b, ol [onclick]").count(), 0);
    assert.equal(await results(page).nth(1).locator(".cat").count(), 0);
    assert.equal(await page.title(), title);
    assert.ok(!requests.some((r) => r.type === "image" && r.url.endsWith("/x")));
    assert.deepEqual(errors, []);
    await context.close();
  });

  for (const [name, fail] of [
    ["a 404", (route) => route.fulfill({ status: 404, body: "" })],
    ["invalid JSON", answer("{")],
    ["another file", answer('{"a":1}')],
    ["a dead connection", (route) => route.abort()],
  ]) {
    test(`${name} instead of the index shows the error, and the next keystroke tries again`, async () => {
      let calls = 0;
      const { context, page } = await open("/", {}, (route) => (++calls === 1 ? fail(route) : route.fallback()));
      await icon(page).click();
      await field(page).fill("hemoglobin");
      await saw(page, FAILED);
      assert.equal(calls, 1);
      assert.equal(await categories(page).isVisible(), true);
      await field(page).press("a");
      await saw(page, "1 item encontrado.");
      assert.equal(calls, 2);
      await context.close();
    });
  }

  test("an index that never arrives ends in the error", async () => {
    let calls = 0;
    const { context, page } = await open("/", {}, () => void (calls += 1)); // never answered
    await page.clock.install();
    await icon(page).click();
    await field(page).fill("asma");
    await page.clock.runFor(14_000);
    assert.equal(await status(page).textContent(), "Carregando a busca…");
    await page.clock.runFor(1_100);
    await box(page).getByText(FAILED).waitFor();
    assert.equal(calls, 1);
    await context.close();
  });

  test("a slow index answers the last text typed, and nothing once the popup closed", async () => {
    const waiting = [];
    const { context, page } = await open("/", {}, (route) => void waiting.push(route));
    await icon(page).click();
    await field(page).fill("diretriz");
    await saw(page, "Carregando a busca…");
    await field(page).fill("hemoglobina");
    assert.equal(waiting.length, 1);
    await waiting[0].fallback();
    await saw(page, "1 item encontrado.");
    assert.match(await results(page).innerText(), /Artigo fictício A/);
    await page.reload();
    await icon(page).click();
    await field(page).fill("hemoglobina");
    await saw(page, "Carregando a busca…");
    await page.keyboard.press("Escape");
    await waiting[1].fallback();
    await page.waitForLoadState("networkidle");
    assert.equal(await results(page).count(), 0);
    await context.close();
  });

  test("keyboard only: open, search, reach a result, close, and the focus goes back", async () => {
    const { context, page } = await open("/");
    for (let i = 0; i < 5 && !(await icon(page).evaluate((a) => a === document.activeElement)); i += 1) await page.keyboard.press("Tab");
    await page.keyboard.press("Enter");
    assert.ok(await field(page).evaluate((i) => i === document.activeElement));
    await page.keyboard.type("hemoglobina");
    await found(page);
    await page.keyboard.press("Tab");
    assert.ok(await page.evaluate(() => document.activeElement.classList.contains("busca-fechar")));
    await page.keyboard.press("Tab");
    assert.ok(await results(page).evaluate((a) => a === document.activeElement));
    await page.keyboard.press("Escape");
    assert.equal(await box(page).isVisible(), false);
    assert.ok(await icon(page).evaluate((a) => a === document.activeElement));
    // It opens empty again.
    await page.keyboard.press("Enter");
    assert.equal(await field(page).inputValue(), "");
    assert.equal(await results(page).count(), 0);
    await context.close();
  });

  test("the X and a tap on the faded page close it; a drag out of the field does not", async () => {
    const { context, page } = await open("/");
    await icon(page).click();
    await box(page).getByRole("button", { name: "Fechar a busca" }).click();
    assert.equal(await box(page).isVisible(), false);
    await icon(page).click();
    await field(page).fill("texto");
    await found(page);
    // The popup is as tall as its results, so the faded page is only sure to show beside it (PDL-237).
    const beside = [5, 400];
    assert.ok(await page.evaluate(([x, y]) => document.elementFromPoint(x, y).matches("dialog.busca"), beside), "the point is on the faded page");
    const at = await field(page).boundingBox();
    await page.mouse.move(at.x + 5, at.y + 10);
    await page.mouse.down();
    await page.mouse.move(...beside);
    await page.mouse.up();
    assert.equal(await box(page).isVisible(), true);
    await page.mouse.click(...beside);
    await box(page).waitFor({ state: "hidden", timeout: 5000 });
    assert.equal(page.url(), `${origin}/`, "the tap closed the popup and followed no link");
    await context.close();
  });

  test("the page fades behind the bar with a transition, or at once under reduced motion", async () => {
    for (const reducedMotion of ["no-preference", "reduce"]) {
      const { context, page } = await open("/", { reducedMotion });
      const look = await page.evaluate(async () => {
        document.querySelector(".lupa").click();
        const caixa = document.querySelector(".busca");
        const opacity = () => [Number(getComputedStyle(caixa).opacity), Number(getComputedStyle(caixa, "::backdrop").opacity)];
        const frames = [opacity()];
        await new Promise((ok) => setTimeout(ok, 500));
        return { first: frames[0], last: opacity(), fade: getComputedStyle(caixa, "::backdrop").backgroundColor };
      });
      assert.deepEqual(look.last, [1, 1]);
      assert.match(look.fade, /^rgba\(18, 11, 32, 0\.6\)$/);
      for (const o of look.first) assert.ok(reducedMotion === "reduce" ? o === 1 : o < 0.5, `${reducedMotion}: ${o}`);
      await context.close();
    }
  });

  for (const width of [320, 360, 1280]) {
    test(`fits ${width} px, 44 px targets, axe clean in both themes`, async () => {
      for (const colorScheme of ["light", "dark"]) {
        const { context, page } = await open(EDITION, { colorScheme, viewport: { width, height: 740 } });
        const rects = await page.locator(".barra > a, .barra > .tema").evaluateAll((all) => all.map((e) => e.getBoundingClientRect()).map((r) => [Math.round(r.top + r.height / 2), r.right]));
        assert.equal(new Set(rects.map(([middle]) => middle)).size, 1, `${width}: the wordmark, icon and theme switch share a line: ${JSON.stringify(rects)}`);
        assert.ok(rects.every(([, right]) => right <= width - 15), JSON.stringify(rects));
        const target = await icon(page).boundingBox();
        assert.ok(target.width >= 44 && target.height >= 44);
        await icon(page).click();
        for (const q of ["", "ficticio", "zzsem"]) {
          await field(page).fill(q);
          if (q) await (q === "zzsem" ? saw(page, NOTHING) : found(page));
          assert.deepEqual(await axe(page), [], `${colorScheme} "${q}"`);
          assert.ok((await page.evaluate(() => document.documentElement.scrollWidth)) <= width, `${width}: horizontal scroll`);
          for (const b of await box(page).locator("a:visible, button:visible, input").evaluateAll((all) => all.map((e) => e.getBoundingClientRect().height))) assert.ok(b >= 44, `${q}: ${b}`);
        }
        const inner = await box(page).boundingBox();
        assert.ok(inner.x >= 0 && inner.x + inner.width <= width && inner.y >= 0 && inner.y < 100);
        await context.close();
      }
    });
  }

  test("a long result list scrolls inside the popup, under the bar", async () => {
    const { context, page } = await open("/", { viewport: { width: 360, height: 500 } });
    await icon(page).click();
    await field(page).fill("ficticio");
    await found(page);
    await results(page).last().scrollIntoViewIfNeeded();
    assert.equal(await field(page).isVisible(), true);
    const at = await results(page).last().boundingBox();
    assert.ok(at.y + at.height <= 500 && (await field(page).boundingBox()).y < 60);
    await context.close();
  });

  test("/busca/ opens the bar at once, and its button reopens it", async () => {
    const { context, page, fetched } = await open("/busca/");
    await field(page).waitFor();
    assert.ok(await field(page).evaluate((i) => i === document.activeElement));
    assert.equal(fetched(), 0);
    await page.keyboard.press("Escape");
    await page.getByRole("button", { name: "Abrir a busca" }).click();
    assert.equal(await field(page).isVisible(), true);
    await page.keyboard.press("Escape");
    assert.deepEqual(await axe(page), []);
    await context.close();
  });

  test("from a calculator the icon opens /busca/", async () => {
    const { context, page, errors } = await open("/teste/calculadoras/demo/");
    await icon(page).click();
    await page.waitForURL(`${origin}/busca/`);
    await field(page).fill("hemoglobina");
    await saw(page, "1 item encontrado.");
    assert.deepEqual(errors, []);
    await context.close();
  });

  // Cloudflare sends a missing address the policy of its path, and /calculadoras/ has no page of its own (PDL-229).
  for (const [path, connects] of [["/naoexiste/", true], ["/calculadoras/naoexiste/", false], ["/calculadoras/", false]]) {
    test(`from the missing page ${path} the icon opens a search that works`, async () => {
      const { context, page, errors, requests } = await open("/");
      errors.length = 0;
      const response = await page.goto(origin + path);
      assert.equal(response.status(), 404);
      assert.equal(
        response.headers()["content-security-policy"],
        connects
          ? "script-src 'self'; script-src-attr 'none'; connect-src 'self'"
          : "script-src 'self'; script-src-attr 'none'; connect-src 'none'; form-action 'none'",
      );
      assert.equal(await page.getByRole("heading", { level: 1 }).textContent(), "Página não encontrada");
      // The browser's own line about the 404, and nothing else.
      assert.deepEqual(errors.splice(0).filter((e) => !/status of 404/.test(e)), []);

      await icon(page).click();
      await page.waitForURL(`${origin}/busca/`);
      await field(page).waitFor();
      assert.ok(await field(page).evaluate((i) => i === document.activeElement));
      await page.keyboard.type("hemoglobina");
      await saw(page, "1 item encontrado.");
      assert.deepEqual(errors, []);
      for (const r of requests) assert.doesNotMatch(decodeURIComponent(r.url) + JSON.stringify(r.headers) + r.body, /hemoglobina/i);

      await page.goBack();
      assert.equal(page.url(), origin + path);
      assert.equal(await page.getByRole("heading", { level: 1 }).textContent(), "Página não encontrada");
      // The policy is in force: this address may connect, or may not.
      const reached = await page.evaluate((u) => fetch(u).then((r) => r.ok, () => false), INDEX);
      assert.equal(reached, connects);
      await context.close();
    });
  }

  test("without JavaScript the icon leads to the category links, and no field shows", async () => {
    const { context, page } = await open("/", { javaScriptEnabled: false });
    assert.equal(await page.locator("dialog").isVisible(), false);
    await icon(page).click();
    await page.waitForURL(`${origin}/busca/`);
    // getByText() skips <noscript>.
    assert.match(await page.locator("noscript p").innerText(), /^A busca precisa de JavaScript/);
    assert.equal(await page.locator("noscript p").isVisible(), true);
    assert.equal(await page.locator("input").isVisible(), false);
    assert.equal(await page.getByRole("button").count(), 0);
    const filtro = page.getByRole("navigation", { name: "Filtrar" });
    assert.ok(await filtro.getByRole("link", { name: /^Infectologia/ }).isVisible()); // PDL-181
    await filtro.getByRole("link", { name: /diretriz/ }).click();
    await page.waitForURL(`${origin}/categorias/diretriz/`);
    await context.close();
  });

  test("print shows neither the icon nor the popup", async () => {
    const { context, page } = await open("/");
    await icon(page).click();
    await page.emulateMedia({ media: "print" });
    assert.equal(await page.locator(".lupa").isVisible(), false);
    assert.equal(await page.locator(".busca").isVisible(), false);
    await context.close();
  });
});
