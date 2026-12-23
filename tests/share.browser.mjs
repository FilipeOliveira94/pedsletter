// Browser test of each item's share icons (PDL-162), run by `make calc-browser` after
// `make build` and `make fixture-check`. It drives published editions in
// Chromium under the shipped CSP. Chromium on Linux has no share sheet, so
// navigator.share is a stub; the real sheet is checked by hand on a phone.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { after, before, describe, test } from "node:test";
import { chromium } from "playwright";
import { axe, cspFor, pagesOf, prod, serve, site } from "./browser-site.mjs";

const EDITION = "/edicoes/2026-11-16-resumo/";
const ADDRESS = `https://pedsletter.com.br${EDITION}#Item-1`;
const TITLE = "Artigo fictício A: 5 mg/kg (confira no artigo) em dose única";
// What a reader may arrive with: the parameters may not be passed on.
const ARRIVAL = `${EDITION}?utm_source=x&fbclid=y#Item-1`;
const SHEET_ERROR = "Não foi possível abrir o compartilhamento. Copie o link.";
const COPY_ERROR = `Não foi possível copiar. O endereço é ${ADDRESS}`;

let server;
let origin;
let browser;
before(async () => {
  assert.equal(cspFor(EDITION), "script-src 'self'; script-src-attr 'none'; connect-src 'self'");
  server = await serve(site);
  origin = `http://127.0.0.1:${server.address().port}`;
  browser = await chromium.launch();
});
after(async () => {
  await browser?.close();
  server?.close();
});

/** Stub of navigator.share: records what it gets, then rejects with `error` if there is one. */
function stubShare({ error, canShare }) {
  window.__shared = [];
  Navigator.prototype.share = async (data) => {
    window.__shared.push(data);
    if (error) throw new DOMException("stub", error);
  };
  if (canShare !== undefined) Navigator.prototype.canShare = () => canShare;
}

/** `share` is the argument of stubShare; without it the browser has no share sheet. */
async function open(path = ARRIVAL, { share, base = origin, ...options } = {}) {
  const context = await browser.newContext({ locale: "pt-BR", ...options });
  const page = await context.newPage();
  const errors = [];
  const requests = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  context.on("request", (r) => requests.push(r.url()));
  await page.addInitScript(() => {
    window.__violations = [];
    document.addEventListener("securitypolicyviolation", (e) => window.__violations.push(e.violatedDirective));
  });
  if (share) await page.addInitScript(stubShare, share);
  await page.goto(base + path);
  return { context, page, errors, requests };
}

const row = (page, n = 1) => page.getByRole("group", { name: `Compartilhar o item ${n}`, exact: true });
const button = (page, name) => row(page).getByRole("button", { name, exact: true });
const status = (page) => row(page).getByRole("status");
const shared = (page) => page.evaluate(() => window.__shared);
const says = (page, text) => page.waitForFunction((t) => document.querySelector("#Item-1 .compartilhar [role=status]").textContent === t, text);
const CLIPBOARD = ["clipboard-read", "clipboard-write"];

/** Tab until the focused element is `locator`. */
async function tabTo(page, locator) {
  const target = await locator.elementHandle();
  for (let i = 0; i < 60; i += 1) {
    await page.keyboard.press("Tab");
    if (await target.evaluate((el) => el === document.activeElement)) return;
  }
  throw new Error("Tab never reached the control");
}

describe("share icons", () => {
  test("every item of every published edition has the icons, and no other page does", () => {
    for (const dir of [prod, site]) {
      let withRow = 0;
      for (const f of pagesOf(dir)) {
        const html = readFileSync(join(dir, f), "utf8");
        const published = f.startsWith("edicoes/") && !html.includes("<h1>Edição retirada</h1>");
        assert.equal(html.includes('src="/compartilhar.js"'), published, f);
        const items = html.split('<section class="item').length - 1;
        assert.equal(html.split('class="compartilhar"').length - 1, published ? items : 0, f);
        assert.equal(html.includes("wa.me"), published && items > 0, f);
        if (published) withRow += 1;
      }
      assert.ok(withRow > 0, dir);
    }
  });

  for (const [name, share] of [["with canShare", { canShare: true }], ["without canShare", {}]]) {
    test(`by keyboard: the sheet gets the marked title and the clean address (${name})`, async () => {
      const { context, page, errors, requests } = await open(ARRIVAL, { share });
      await tabTo(page, button(page, "Compartilhar"));
      await page.keyboard.press("Enter");
      assert.deepEqual(await shared(page), [{ title: TITLE, url: ADDRESS }]);
      assert.equal(await status(page).textContent(), "");
      assert.deepEqual(errors, []);
      assert.deepEqual(await page.evaluate(() => window.__violations), []);
      assert.deepEqual(requests.filter((u) => !u.startsWith(`${origin}/`)), []);
      await context.close();
    });
  }

  test("the second item shares itself, not the first", async () => {
    const { context, page } = await open(`${EDITION}#Item-2`, { share: { canShare: true }, permissions: CLIPBOARD });
    await row(page, 2).getByRole("button", { name: "Compartilhar", exact: true }).click();
    const address = `https://pedsletter.com.br${EDITION}#Item-2`;
    assert.deepEqual(await shared(page), [{ title: "Fontes", url: address }]);
    await row(page, 2).getByRole("button", { name: "Copiar link" }).click();
    await row(page, 2).getByText("Link copiado.").waitFor();
    assert.equal(await page.evaluate(() => navigator.clipboard.readText()), address);
    assert.equal(await page.locator("#Item-1 [role=status]").textContent(), "");
    await context.close();
  });

  test("a shared address opens on its item, on a phone and on a desktop", async () => {
    for (const width of [390, 1440]) {
      const { context, page } = await open(`${EDITION}#Item-2`, { viewport: { width, height: 800 } });
      assert.equal(await page.locator("#Item-2").isVisible(), true);
      assert.equal(await page.locator("#Item-1").isVisible(), false);
      await context.close();
    }
  });

  // InvalidStateError: a second tap while the sheet is still open.
  for (const [error, message] of [["AbortError", ""], ["InvalidStateError", ""], ["NotAllowedError", SHEET_ERROR], ["DataError", SHEET_ERROR]]) {
    test(`share() rejects with ${error}: ${message || "silent"}`, async () => {
      const { context, page, errors } = await open(ARRIVAL, { share: { canShare: true, error } });
      await button(page, "Compartilhar").click();
      await says(page, message);
      assert.equal((await shared(page)).length, 1);
      assert.deepEqual(errors, []);
      await context.close();
    });
  }

  test("no share sheet, or one that refuses links: no Compartilhar, the rest stays", async () => {
    for (const share of [undefined, { canShare: false }]) {
      const { context, page } = await open(ARRIVAL, { share });
      assert.equal(await page.evaluate(() => "share" in navigator), share !== undefined);
      assert.equal(await button(page, "Copiar link").isVisible(), true);
      assert.equal(await page.locator("#Item-1 [data-acao=compartilhar]").isVisible(), false);
      assert.equal(await row(page).getByRole("link", { name: "Compartilhar no WhatsApp" }).isVisible(), true);
      assert.doesNotMatch(await row(page).innerText(), /Instagram/i);
      await context.close();
    }
  });

  test("Copiar link: the clean address goes to the clipboard, and nothing is stored or sent", async () => {
    const { context, page, errors, requests } = await open(ARRIVAL, { permissions: CLIPBOARD });
    await tabTo(page, button(page, "Copiar link"));
    await page.keyboard.press("Space");
    await says(page, "Link copiado.");
    assert.equal(await page.evaluate(() => navigator.clipboard.readText()), ADDRESS);
    assert.deepEqual(requests.filter((u) => !u.startsWith(`${origin}/`)), []);
    assert.equal(await page.evaluate(() => localStorage.length + sessionStorage.length + document.cookie.length), 0);
    assert.deepEqual(await context.cookies(), []);
    assert.deepEqual(errors, []);
    await context.close();
  });

  test("the clipboard refuses, or is missing: the reader is told to select the address", async () => {
    for (const missing of [false, true]) {
      const { context, page, errors } = await open(ARRIVAL);
      await page.evaluate((gone) => {
        window.__refused = 0;
        const value = gone ? undefined : { writeText: async () => { window.__refused += 1; throw new DOMException("stub", "NotAllowedError"); } };
        Object.defineProperty(navigator, "clipboard", { configurable: true, value });
      }, missing);
      await button(page, "Copiar link").click();
      await says(page, COPY_ERROR);
      assert.equal(await page.evaluate(() => window.__refused), missing ? 0 : 1);
      assert.equal(await status(page).isVisible(), true);
      assert.deepEqual(errors, []);
      await context.close();
    }
  });

  test("without JavaScript: the WhatsApp link and the address, no button", async () => {
    const { context, page } = await open(ARRIVAL, { javaScriptEnabled: false });
    const link = row(page).getByRole("link", { name: "Compartilhar no WhatsApp" });
    assert.equal(await link.isVisible(), true);
    const href = new URL(await link.getAttribute("href"));
    assert.equal(href.origin + href.pathname, "https://wa.me/");
    assert.deepEqual([...href.searchParams], [["text", `${TITLE}\n${ADDRESS}`]]);
    assert.equal(await row(page).getByText(ADDRESS, { exact: true }).isVisible(), true);
    assert.equal(await row(page).getByRole("button").count(), 0);
    // On a phone the address wraps; each of its lines starts at the text's edge.
    await page.setViewportSize({ width: 320, height: 800 });
    const lines = await row(page).locator(".compartilhar-endereco").evaluate((el) => {
      const range = document.createRange();
      range.selectNodeContents(el);
      const edge = el.closest(".item").getBoundingClientRect().left;
      return [...range.getClientRects()].map((r) => Math.round(r.left - edge));
    });
    assert.ok(lines.length > 1 && lines.every((x) => x === 0), `${lines}`);
    await context.close();
  });

  for (const colorScheme of ["light", "dark"]) {
    test(`axe, 44 px targets and no overflow at 320, 390 and 1440 px (${colorScheme})`, async () => {
      for (const width of [320, 390, 1440]) {
        const { context, page } = await open(`${EDITION}#Item-1`, { share: { canShare: true }, colorScheme, viewport: { width, height: 800 } });
        assert.deepEqual(await axe(page), [], `${width}`);
        const boxes = await row(page).locator("a, button").evaluateAll((all) => all.map((el) => el.getBoundingClientRect().toJSON()));
        assert.equal(boxes.length, 3);
        for (const b of boxes) assert.ok(b.height >= 44 && b.width >= 44 && b.left >= 0 && b.right <= width, `${width}: ${JSON.stringify(b)}`);
        const r = await row(page).evaluate((el) => ({ scroll: el.scrollWidth, client: el.clientWidth }));
        assert.ok(r.scroll <= r.client, `${width}: ${JSON.stringify(r)}`);
        await context.close();
      }
    });
  }

  test("each control shows the site's focus ring", async () => {
    const { context, page } = await open(`${EDITION}#Item-1`, { share: { canShare: true } });
    for (const control of await row(page).locator("a, button").all()) {
      await tabTo(page, control);
      const ring = await control.evaluate((el) => {
        const { outlineStyle, outlineWidth, outlineColor } = getComputedStyle(el);
        return { outlineStyle, outlineWidth, outlineColor };
      });
      assert.deepEqual(ring, { outlineStyle: "solid", outlineWidth: "3px", outlineColor: "rgb(240, 55, 127)" });
    }
    await context.close();
  });

  test("print leaves the row out", async () => {
    const { context, page } = await open(`${EDITION}#Item-1`);
    assert.equal(await page.locator("#Item-1 .compartilhar").isVisible(), true);
    await page.emulateMedia({ media: "print" });
    assert.equal(await page.locator("#Item-1 .compartilhar").isVisible(), false);
    await context.close();
  });
});
