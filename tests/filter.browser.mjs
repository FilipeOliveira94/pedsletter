// Browser test of the category filter under forced colours (PDL-186), run by
// `make calc-browser` after `make build` and `make fixture-check`. It drives a
// category page in Chromium: the system's colours replace the site's, so the
// current pill needs a mark of its own, and every pill keeps its focus ring.
import assert from "node:assert/strict";
import { after, before, describe, test } from "node:test";
import { chromium } from "playwright";
import { serve, site } from "./browser-site.mjs";

let server;
let origin;
let browser;
before(async () => {
  server = await serve(site);
  origin = `http://127.0.0.1:${server.address().port}`;
  browser = await chromium.launch();
});
after(async () => {
  await browser?.close();
  server?.close();
});

/** The colours a pill shows, and the system colours they are compared with. */
const look = (pill) =>
  pill.evaluate((a) => {
    const probe = document.body.appendChild(document.createElement("i"));
    probe.style.cssText = "forced-color-adjust: none; color: HighlightText; background: Highlight; outline: 1px solid CanvasText; border: 1px solid Canvas";
    const { color, backgroundColor, outlineColor, borderTopColor } = getComputedStyle(probe);
    probe.remove();
    const is = getComputedStyle(a);
    return {
      text: is.color,
      glyph: getComputedStyle(a.querySelector("svg")).fill,
      background: is.backgroundColor,
      ring: { color: is.outlineColor, style: is.outlineStyle, width: parseFloat(is.outlineWidth), offset: parseFloat(is.outlineOffset) },
      system: { highlightText: color, highlight: backgroundColor, canvasText: outlineColor, canvas: borderTopColor },
    };
  });

describe("category filter under forced colours", () => {
  for (const colorScheme of ["light", "dark"]) {
    test(`the current pill stands out and every pill shows its focus ring (${colorScheme})`, async () => {
      const context = await browser.newContext({ locale: "pt-BR", colorScheme, forcedColors: "active" });
      const page = await context.newPage();
      await page.goto(`${origin}/categorias/diretriz/`);
      const pills = page.locator(".filtro a");
      const count = await pills.count();
      assert.ok(count > 1);
      assert.equal(await page.locator('.filtro a[aria-current="page"]').count(), 1);

      // Tab reaches the pills in order, so :focus-visible applies.
      for (let i = 0; i < 30 && !(await pills.first().evaluate((a) => a === document.activeElement)); i += 1) {
        await page.keyboard.press("Tab");
      }
      for (let i = 0; i < count; i += 1) {
        const pill = pills.nth(i);
        const name = await pill.innerText();
        assert.ok(await pill.evaluate((a) => a === document.activeElement), `${name}: Tab reaches it`);
        const { text, glyph, background, ring, system } = await look(pill);
        const current = (await pill.getAttribute("aria-current")) === "page";
        assert.notEqual(system.highlight, system.canvas);
        assert.equal(background === system.highlight, current, `${name}: background ${background}`);
        if (current) assert.deepEqual([text, glyph], [system.highlightText, system.highlightText], name);
        // The ring sits outside the pill, on the page's Canvas.
        assert.ok(ring.style === "solid" && ring.width >= 2 && ring.offset >= 0, `${name}: ${JSON.stringify(ring)}`);
        assert.notEqual(ring.color, system.canvas, `${name}: the ring shows on the page`);
        if (current) assert.equal(ring.color, system.canvasText, `${name}: ring`);
        await page.keyboard.press("Tab");
      }
      await context.close();
    });
  }
});
