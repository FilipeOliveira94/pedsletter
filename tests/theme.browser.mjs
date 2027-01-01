// Browser test of the theme switch (PDL-173, ADR-0008), run by
// `make calc-browser` after `make build` and `make fixture-check`. It drives
// dist/ in Chromium under the shipped CSP: the choice, its storage, the first
// paint, the accessible names, and the page without JavaScript.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { after, before, describe, test } from "node:test";
import { chromium } from "playwright";
import { axe, cspFor, pagesOf, prod, scriptsOf, serve, site } from "./browser-site.mjs";

const LIGHT = "rgb(255, 255, 255)";
const DARK = "rgb(18, 11, 32)";
const edition = `/${pagesOf(prod).filter((f) => f.startsWith("edicoes")).sort().at(-1).replace("index.html", "")}`;
const PAGES = ["/", edition, "/privacidade/", "/calculadoras/imc/", "/404.html"];

let server;
let origin;
let browser;
before(async () => {
  assert.equal(cspFor("/"), "script-src 'self'; script-src-attr 'none'; connect-src 'self'");
  server = await serve(prod);
  origin = `http://127.0.0.1:${server.address().port}`;
  browser = await chromium.launch();
});
after(async () => {
  await browser?.close();
  server?.close();
});

async function open(path = "/", options = {}, init) {
  const context = await browser.newContext({ locale: "pt-BR", ...options });
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  if (init) await page.addInitScript(init);
  await page.goto(origin + path);
  return { context, page, errors };
}

const button = (page, name) => page.getByRole("group", { name: "Tema", exact: true }).getByRole("button", { name, exact: true });
const background = (page) => page.evaluate(() => getComputedStyle(document.body).backgroundColor);
const stored = (page) => page.evaluate(() => ({ ...localStorage }));
const pressed = (page) => page.locator('.tema [aria-pressed="true"]').evaluateAll((all) => all.map((b) => b.getAttribute("aria-label")));

/** Tab from the top of the page to the button, then Enter or Space. */
async function choose(page, name, key = "Enter") {
  await page.evaluate(() => document.activeElement?.blur());
  for (let i = 0; i < 9; i += 1) {
    await page.keyboard.press("Tab");
    if ((await page.evaluate(() => document.activeElement?.getAttribute("aria-label"))) === name) {
      await page.keyboard.press(key);
      return;
    }
  }
  throw new Error(`Tab never reached ${name}`);
}

describe("theme switch", () => {
  test("every built page loads the theme script once, in <head>, not deferred", () => {
    for (const dir of [prod, site]) {
      const pages = pagesOf(dir);
      assert.ok(pages.length > 5);
      for (const f of pages) {
        const html = readFileSync(join(dir, f), "utf8");
        const scripts = scriptsOf(html).map(([attrs]) => attrs.trim());
        assert.equal(scripts[0], 'src="/tema.js"', f);
        assert.ok(html.indexOf("/tema.js") < html.indexOf("</head>"), f);
        assert.equal(scripts.filter((a) => a.includes("tema.js")).length, 1, f);
        // Besides it, a calculator loads its island, every other page but the 404
        // page (PDL-229) the search script (PDL-93), and a published edition the
        // share script too (PDL-162).
        const edicao = f.startsWith("edicoes/") && !html.includes("<h1>Edição retirada</h1>");
        assert.equal(scripts.length, f === "404.html" ? 1 : edicao ? 3 : 2, f);
        if (f !== "404.html") assert.equal(scripts[1].includes("/_astro/Busca.astro"), !f.includes("calculadoras"), f);
        if (edicao) assert.equal(scripts[2], 'defer src="/compartilhar.js"', f);
      }
    }
  });

  for (const colorScheme of ["light", "dark"]) {
    test(`by keyboard: each choice applies to every page and is kept (system ${colorScheme})`, async () => {
      const { context, page, errors } = await open("/", { colorScheme });
      const system = colorScheme === "dark" ? DARK : LIGHT;
      assert.equal(await background(page), system);
      assert.deepEqual(await pressed(page), ["Tema do sistema"]);
      for (const [name, value, color, key] of [["Tema escuro", "dark", DARK, "Enter"], ["Tema claro", "light", LIGHT, "Space"]]) {
        await page.goto(`${origin}/`);
        await choose(page, name, key);
        for (const path of PAGES) {
          if (path !== "/") await page.goto(origin + path);
          assert.equal(await background(page), color, `${name} on ${path}`);
          assert.deepEqual(await pressed(page), [name], path);
          assert.deepEqual(await stored(page), { tema: value }, path);
        }
        await page.goBack();
        assert.deepEqual(await pressed(page), [name]);
      }
      await choose(page, "Tema do sistema");
      assert.equal(await background(page), system);
      assert.deepEqual(await stored(page), {});
      // The page follows the system again, live.
      await page.emulateMedia({ colorScheme: colorScheme === "dark" ? "light" : "dark" });
      assert.equal(await background(page), system === DARK ? LIGHT : DARK);
      assert.deepEqual(errors.filter((e) => !e.includes("404")), []);
      await context.close();
    });
  }

  for (const width of [320, 390, 1280]) {
    test(`names, state, 44 px targets and axe in both themes (${width} px)`, async () => {
      const { context, page } = await open("/", { viewport: { width, height: 740 } });
      for (const path of PAGES) {
        await page.goto(origin + path);
        for (const name of ["Tema claro", "Tema escuro"]) {
          await button(page, name).click();
          assert.equal(await button(page, name).getAttribute("aria-pressed"), "true");
          assert.deepEqual(await axe(page), [], `${name} on ${path}`);
        }
        for (const name of ["Tema claro", "Tema do sistema", "Tema escuro"]) {
          const box = await button(page, name).boundingBox();
          assert.ok(box.width >= 44 && box.height >= 44 && box.x >= 0 && box.x + box.width <= width, `${name} on ${path}`);
        }
      }
      await context.close();
    });
  }

  /** The body colours of each frame while /sobre/ loads with "dark" stored, a light system and a slow theme script. */
  async function frames(defer) {
    const { context, page } = await open("/", { colorScheme: "light" });
    await button(page, "Tema escuro").click();
    await page.addInitScript(() => {
      window.__frames = [];
      const look = () => {
        if (document.body) window.__frames.push(getComputedStyle(document.body).backgroundColor);
        requestAnimationFrame(look);
      };
      requestAnimationFrame(look);
    });
    await page.route("**/tema.js", async (route) => {
      await new Promise((ok) => setTimeout(ok, 500));
      await route.continue();
    });
    if (defer) {
      await page.route("**/sobre/", async (route) => {
        const response = await route.fetch();
        const body = (await response.text()).replace('<script src="/tema.js">', '<script defer src="/tema.js">');
        await route.fulfill({ response, body });
      });
    }
    await page.goto(`${origin}/sobre/`);
    await page.waitForFunction(() => document.documentElement.dataset.theme === "dark" && window.__frames.length > 3);
    // The theme can be set between two frames: let look() record what follows it.
    await page.evaluate(() => new Promise((ok) => requestAnimationFrame(() => requestAnimationFrame(ok))));
    const seen = new Set(await page.evaluate(() => window.__frames));
    await context.close();
    return [...seen];
  }

  test("no flash: every frame has the chosen theme, even when the script is slow", async () => {
    assert.deepEqual(await frames(false), [DARK]);
  });

  test("a deferred script flashes the wrong theme (positive control)", async () => {
    assert.deepEqual(await frames(true), [LIGHT, DARK]);
  });

  test("without JavaScript: no control, and the theme follows the system", async () => {
    for (const [colorScheme, color] of [["light", LIGHT], ["dark", DARK]]) {
      const { context, page } = await open("/", { colorScheme, javaScriptEnabled: false });
      assert.equal(await page.locator(".tema").isVisible(), false);
      assert.equal(await page.locator(".principal").isVisible(), true);
      // evaluate() still runs from the test's side.
      assert.equal(await background(page), color);
      await context.close();
    }
  });

  test("a stored value that is not a theme counts as system", async () => {
    const { context, page } = await open("/", { colorScheme: "dark" });
    await page.evaluate(() => localStorage.setItem("tema", '"><img src=x>'));
    await page.reload();
    assert.deepEqual(await pressed(page), ["Tema do sistema"]);
    assert.equal(await background(page), DARK);
    await context.close();
  });

  test("blocked storage: the choice still applies to the page", async () => {
    const { context, page, errors } = await open("/", { colorScheme: "light" }, () => {
      Object.defineProperty(window, "localStorage", {
        get() {
          throw new DOMException("blocked", "SecurityError");
        },
      });
    });
    await button(page, "Tema escuro").click();
    assert.equal(await background(page), DARK);
    // Back from the back/forward cache, the page reads the storage again.
    await page.evaluate(() => dispatchEvent(new PageTransitionEvent("pageshow", { persisted: true })));
    assert.equal(await background(page), DARK);
    assert.deepEqual(await pressed(page), ["Tema escuro"]);
    assert.deepEqual(errors, []);
    await context.close();
  });

  test("another open tab follows the choice", async () => {
    const { context, page } = await open("/", { colorScheme: "light" });
    const other = await context.newPage();
    await other.goto(`${origin}/sobre/`);
    await button(page, "Tema escuro").click();
    await other.waitForFunction(() => document.documentElement.dataset.theme === "dark");
    assert.equal(await background(other), DARK);
    assert.deepEqual(await pressed(other), ["Tema escuro"]);
    await context.close();
  });

  for (const colorScheme of ["light", "dark"]) {
    test(`forced colours: the chosen glyph and its focus ring take the system's colours (${colorScheme})`, async () => {
      const { context, page } = await open("/", { colorScheme, forcedColors: "active", reducedMotion: "reduce" });
      for (const name of ["Tema claro", "Tema do sistema", "Tema escuro"]) {
        await choose(page, name);
        const got = await button(page, name).evaluate((b) => {
          const probe = document.body.appendChild(document.createElement("i"));
          probe.style.cssText = "forced-color-adjust: none; color: HighlightText; background: Highlight; outline: 1px solid CanvasText";
          const want = getComputedStyle(probe);
          const is = getComputedStyle(b);
          const thumb = getComputedStyle(b.parentElement, "::after");
          return { glyph: is.color === want.color, thumb: thumb.backgroundColor === want.backgroundColor, ring: is.outlineColor === want.outlineColor && is.outlineStyle === "solid" };
        });
        assert.deepEqual(got, { glyph: true, thumb: true, ring: true }, name);
      }
      await context.close();
    });
  }

  test("a page chosen dark prints in light colours, without the control", async () => {
    const { context, page } = await open(edition, { colorScheme: "light" });
    await button(page, "Tema escuro").click();
    await page.emulateMedia({ media: "print" });
    assert.equal(await background(page), LIGHT);
    assert.equal(await page.locator(".tema").isVisible(), false);
    await context.close();
  });
});
