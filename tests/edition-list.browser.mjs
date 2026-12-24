// Browser test of the "Nesta edição" list (PDL-183), run by `make calc-browser`
// after `make build` and `make fixture-check`. A word wider than the screen has
// to break inside the title, not push the chevron past the edge.
import assert from "node:assert/strict";
import { readdirSync } from "node:fs";
import { join } from "node:path";
import { after, before, describe, test } from "node:test";
import { chromium } from "playwright";
import { serve, site } from "./browser-site.mjs";

// The title that overflowed at 320 px, and a word no phone can hold.
const TITLES = [
  "Experiência com elexacaftor/tezacaftor/ivacaftor em pacientes pediátricos",
  `Uso de ${"pneumoultramicroscopico".repeat(3)} em lactentes`,
];

let server;
let browser;
let edition;
before(async () => {
  server = await serve(site);
  browser = await chromium.launch();
  const [first] = readdirSync(join(site, "edicoes")).sort();
  edition = `http://127.0.0.1:${server.address().port}/edicoes/${first}/`;
});
after(async () => {
  await browser?.close();
  server?.close();
});

/** Page overflow, and where the first row's badge and columns sit. */
const measure = (page) =>
  page.evaluate(() => {
    const row = document.querySelector(".indice a");
    const badge = row.querySelector(".cat").getBoundingClientRect();
    return {
      page: document.documentElement.scrollWidth - document.documentElement.clientWidth,
      row: row.scrollWidth - row.clientWidth,
      place: [badge.left, badge.top, badge.width, getComputedStyle(row).gridTemplateColumns],
    };
  });

describe("edition list with a long word in a title", () => {
  for (const width of [320, 360, 390, 1440]) {
    test(`${width} px: no sideways scroll, the badge and the chevron column stay`, async () => {
      const page = await browser.newPage({ viewport: { width, height: 800 } });
      await page.goto(edition);
      const title = page.locator(".indice-titulo").first();
      await title.evaluate((el) => (el.textContent = "Título curto"));
      const short = await measure(page);
      for (const text of TITLES) {
        await title.evaluate((el, t) => (el.textContent = t), text);
        assert.deepEqual(await measure(page), { page: 0, row: 0, place: short.place }, text);
      }
      await page.close();
    });
  }
});
