// @ts-check
import { satteri } from "@astrojs/markdown-satteri";
import { defineConfig } from "astro/config";
import { assuntos, comentarios, DOSE, doseAviso, feed, feedback, fixtureMode, indexacao, indexavel } from "./src/config/site.ts";
import { marcarDoses } from "./src/lib/feed.ts";
import { categorizeItems } from "./src/markdown/categorize-items.ts";
import { escapeHtml } from "./src/markdown/escape-html.ts";
import { feedbackLinks } from "./src/markdown/feedback-links.ts";
import { markDoses } from "./src/markdown/mark-doses.ts";
import { readerComments } from "./src/markdown/reader-comments.ts";
import { searchText } from "./src/markdown/search-text.ts";
import { shareButtons } from "./src/markdown/share-buttons.ts";

// `astro build --mode fixtures` (make fixture-check). The config has no other
// way to see the mode, so it reads the CLI arguments.
function cliMode() {
  // The project has no Node type definitions, so `process` is read untyped.
  /** @type {string[]} */
  const args = /** @type {any} */ (globalThis).process?.argv ?? [];
  const inline = args.find((a) => a.startsWith("--mode="));
  if (inline) return inline.slice("--mode=".length);
  const i = args.indexOf("--mode");
  return i >= 0 ? args[i + 1] : undefined;
}

// The <Calculator> fixture pages (PDL-54), only in the fixture build: the
// production build gets no test page and no script from them.
/** @type {import("astro").AstroIntegration} */
const calculatorFixtures = {
  name: "pedsletter-calculator-fixtures",
  hooks: {
    "astro:config:setup": ({ injectRoute }) => {
      injectRoute({ pattern: "/teste/calculadoras/[id]", entrypoint: "./tests/fixtures/calc/pagina/[id].astro" });
    },
  },
};

// The sitemap (PDL-86), only while the indexing switch is on: with it off the
// build has no sitemap file. Our own endpoint, no sitemap package.
/** @type {import("astro").AstroIntegration} */
const sitemap = {
  name: "pedsletter-sitemap",
  hooks: {
    "astro:config:setup": ({ injectRoute }) => {
      injectRoute({ pattern: `/${indexacao.sitemap}`, entrypoint: "./src/indexacao/sitemap.xml.ts" });
    },
  },
};

// Static output only.
// Edition bodies are the only Markdown: raw HTML is shown as text, and each
// dose gets the "confira no artigo" mark (F1-04). Each level-2 section becomes
// an item with its category badge (F3-10) and subjects (PDL-180); it runs before
// markDoses, which would otherwise change the heading text it matches against the frontmatter. The
// search takes each item's own text there, before anything is added to it (PDL-93). Each
// item then gets its share icons (PDL-162), the reader comments of its entry
// (PDL-160) and a link to the feedback form (PDL-158). Sätteri is Astro 7's default
// processor; raw HTML stays off (rawHtml: false is its default). Footnotes are
// off: editions have none, and their labels would render in English.
// Scripts are never inlined (PDL-54): Astro inlines a script under Vite's
// assetsInlineLimit (4 096 B) into the HTML, which a calculator page's
// `script-src 'self'` policy would block. Returning undefined for other files
// keeps Vite's default for them.
/** @param {string} texto */
const marcar = (texto) => marcarDoses(texto, DOSE, doseAviso);
const categorizar = categorizeItems(assuntos);
const linksDeFeedback = feedbackLinks({ feedback, siteUrl: feed.siteUrl, marcar });
const comentariosDeLeitores = readerComments(comentarios);
const compartilhar = shareButtons({ siteUrl: feed.siteUrl, marcar });

export default defineConfig({
  output: "static",
  integrations: [...(cliMode() === fixtureMode ? [calculatorFixtures] : []), ...(indexavel ? [sitemap] : [])],
  markdown: {
    processor: satteri({
      mdastPlugins: [escapeHtml],
      hastPlugins: [categorizar, searchText, compartilhar, comentariosDeLeitores, linksDeFeedback, markDoses],
      features: { gfm: { footnotes: false } },
    }),
  },
  vite: {
    build: {
      assetsInlineLimit: (file) => (/\.[cm]?js$/.test(file) ? false : undefined),
    },
  },
});
