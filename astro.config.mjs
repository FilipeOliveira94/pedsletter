// @ts-check
import { satteri } from "@astrojs/markdown-satteri";
import { defineConfig } from "astro/config";
import { categorizeItems } from "./src/markdown/categorize-items.ts";
import { escapeHtml } from "./src/markdown/escape-html.ts";
import { markDoses } from "./src/markdown/mark-doses.ts";

// Static output only. No integrations: no sitemap until phase 9 (AGENTS.md §4).
// Edition bodies are the only Markdown: raw HTML is shown as text, and each
// dose gets the "confira no artigo" mark (F1-04). Each level-2 section becomes
// an item with its category badge (F3-10); it runs before markDoses, which
// would otherwise change the heading text it matches against the frontmatter. Sätteri is Astro 7's default
// processor; raw HTML stays off (rawHtml: false is its default). Footnotes are
// off: editions have none, and their labels would render in English.
export default defineConfig({
  output: "static",
  markdown: {
    processor: satteri({
      mdastPlugins: [escapeHtml],
      hastPlugins: [categorizeItems, markDoses],
      features: { gfm: { footnotes: false } },
    }),
  },
});
