# Site

Epic issue: [PDL-98](https://github.com/FilipeOliveira94/pedsletter/issues/98) · Slug: `site`
Its issues are the epic issue's sub-issues on GitHub; this doc does not list them.

## Definition

The static site readers open: its build, pages, look, navigation and hosting.

## Decisions

- 2026-11-28: Astro with strict TypeScript on Cloudflare Pages, actions pinned by SHA, previews per branch (F1-01, PR #19). Markdown goes through Sätteri, and editions are plain Markdown, never MDX (AGENTS.md §5, §6).
- 2026-11-28: zero JavaScript outside the calculators, with a CSP of `script-src 'none'` (F1-03, PR #22). Replaced on 2026-12-22 by ADR-0008 (below).
- 2026-11-30: visual identity chosen with Filipe through `/impeccable`. The product brief is in [`PRODUCT.md`](../../PRODUCT.md) and the design system in [`DESIGN.md`](../../DESIGN.md) (F3-10, PR #96).
- 2026-11-26 (D13): the domain moves to the public release, unless the main user asks for a stable address sooner.
- 2026-12-19: Filipe lifted the dependency on PDL-49 and bought `pedsletter.com.br` at registro.br ahead of the public release. The registrant is the repository owner as an individual, not a health professional; the domain is the one allowed cost besides the API ([ADR-006](../decisions/0006-domain-registration.md), PDL-80).
- 2026-12-20: `pedsletter.com.br` is the site's address (PDL-81). The zone moved to Cloudflare's Free plan, with the apex and `www` as custom domains of the Pages project. `siteUrl` in `src/config/feed.json` is the one place the address lives: the feed, the link-preview tags and the new canonical link on every page read it. HSTS (one year, `includeSubDomains`, no preload) comes from `public/_headers`, not the dashboard, so it is versioned and `site_check.py` checks it; lowering `max-age` undoes it. Dashboard redirects send `http://`, `www.` and `pedsletter.pages.dev` to the apex with a 301. Branch previews stay readable on their own `pages.dev` names, as Filipe chose, so a preview can still be checked before a merge. `noindex` stays everywhere, and the canonical link does not change it: `indexavel` remains the only switch (PDL-86). `make domain-check` probes the live result ("Check the domain" in `docs/operations.md`).
- 2026-12-07: every page carries link-preview tags (Open Graph and a Twitter card) with one static image, `public/og.png`, rendered by hand from `scripts/og_image.html`. URLs are absolute under the feed's `siteUrl`, so the domain change moves them too. An edition's description is "Gerado por IA, sem revisão." and then its `resumo` with each dose marked, as Filipe chose; a withdrawn edition keeps the default text. `scripts/site_check.py` checks the tags (PDL-121). Checked on a phone after the merge: on WhatsApp for Android, the production home and the 2026-12-07 edition both show the card, and the edition's description opens with the AI warning ([#121 comment](https://github.com/FilipeOliveira94/pedsletter/issues/121#issuecomment-7500578870)).
- 2026-12-22, Filipe: each of an item's four parts is a card of equal weight, and each source is linked once, by its name, at the end of its item. The edition-level "Fontes" list shows only a source that no item carries; no published edition has one. The page builds the block from the frontmatter, so the generated file format did not change (PDL-156).
- 2026-12-22: `npm run build` passes `--force`. Astro keeps rendered Markdown in `node_modules/.astro` and does not notice a change in `src/markdown/`, so a cached build kept the old item bodies (PDL-156).
- 2026-12-22, Filipe: the site stays static (no backend, database, server-side code or paid service), and JavaScript is fine for what a reader does on the page ([ADR-0008](../decisions/0008-static-site-with-javascript-for-reading.md)). `site_check.py` passes a `<script>` only when it is a file of the build with no inline body. `/*` sends `script-src 'self'; script-src-attr 'none'; connect-src 'self'`; the calculators keep their stricter policy.
- 2026-12-22: a light, system and dark switch in the header of every page (PDL-173). `public/tema.js` is a plain file loaded in `<head>` without `defer`: Astro turns its own scripts into deferred modules, which would show the wrong theme first. The choice is the localStorage key `tema`; "system" removes it. The control is buttons, not radio inputs, because a calculator page has no input with a `name`.
- 2026-12-22, Filipe: no page shows a tag for now. An edition's tags are free text about 5 or 6 unrelated items, so tag pages would list items off the subject. Tags move to the items, from a fixed list (PDL-180), and the subject pages and the home's subject filter come after that (PDL-181). Editions themselves never show tags.
- 2026-12-22: a page per category, `/categorias/<categoria>/`, lists its items from published editions; the home links those that have items. All four are always built, so an address never disappears. They stay `noindex` and out of the sitemap: they repeat titles the edition pages already have (PDL-92).
- 2026-12-23, Filipe: the editions lead the home's first screen, and the filter is there for a reader who looks for something. The filter stays closed on the "Edições" line, with no category colour until it opens (PDL-92).
- 2026-12-23: "Relacionadas" ranks by the subjects the two editions' items share, each counted once, then shared categories, then date (`src/lib/relacionadas.ts`; PDL-92, PDL-180).
- 2026-12-23: an item's subjects show beside its category badge on the edition page only, as plain text, because the site's pills are links. They become links with the subject pages (PDL-181).
- 2027-01-01, Filipe: a page per subject of the list, `/assuntos/<id>/`, all always built, `noindex` and out of the sitemap like the category pages. The filter on the home, the search page and the subject pages offers the subjects that have items, and an item's subjects on its edition page are links. The search finds an item by its subjects' names, which the build adds to the index (PDL-181).
- 2026-12-26, Filipe: the search is a small script of our own, not Pagefind. On 62 items it is 2.5 kB gzip plus a 16 kB index, under today's CSP. Pagefind 1.6.0 has an 85 kB engine that needs `'wasm-unsafe-eval'`, and it fetches a file per result, which tells the host what a search found. The price is that a misspelled word finds nothing (PDL-93).
- 2026-12-26, Filipe: the search opens from a magnifier in the header, as a bar over the faded page. It does not look into reader comments. A calculator page's policy allows no connection, so there the icon leads to `/busca/` (PDL-93).
- 2027-01-01, Filipe: on the 404 page too the magnifier links to `/busca/`. Cloudflare sends that one page with the policy of the missing address, and under `/calculadoras/` the popup could never load its index. The popup is gone from every missing page, so that no script has to copy the path rule of `_headers` (PDL-229).

## User feedback

- 2026-11-30, Filipe: the site read as too bland. That request opened F3-10 to F3-12.
- 2026-12-21, Filipe: an item's parts ran together, each source was cited twice, and the source list was awkward on a phone. That opened PDL-156.

## Limitations

- Dependabot skips TypeScript major versions because `@astrojs/check` accepts only TypeScript 5 or 6. The comment in `.github/dependabot.yml` says when to remove the skip; nothing reminds anyone to (PDL-231).
- One manual Lighthouse run is recorded (F1-04). Lighthouse CI waits for the first calculator island (F3-04, PDL-60).
- The redirects live in the Cloudflare dashboard, outside the repository; `make domain-check` is the only record that they still hold, and it runs by hand, not in CI. A lapsed domain takes the site down until the `pages.dev` Bulk Redirect is disabled (`docs/operations.md`).
- The 404 page's canonical and `og:url` name `/404/`, a path that itself answers 404. Harmless while every page is `noindex`; PDL-86 should drop the canonical there before indexing.
- registro.br publishes the registrant's name and the contact's e-mail on the domain record; `noindex` does not hide it (ADR-006).
- The theme switch is tested in Chromium only. `make calc-browser` does not run Safari or a screen reader (PDL-173).
- Cloudflare serves a calculator page at a percent-encoded address such as `/%63alculadoras/imc/` with the `/*` policy, because `_headers` matches the address as typed (read on the PDL-173 preview, 2026-12-22). There the page may connect to the site itself, still to no other host; its script makes no request, so no typed value leaves the browser. A double slash gets the calculator policy.
- An edition's preview title is its AI-written `titulo`, the same text as the page `<title>`, and its doses are not marked until PDL-107. Branch previews point their tags at production, so a preview card shows only for merged pages (PDL-121).
- A category page has no pagination. "Artigos" had 39 items on 2026-12-22 and grows about 12 a week; revisit at a few hundred (PDL-92).
- The search index is one file that grows about 0.2 kB gzip per item: about 180 kB after a year (estimate of 2026-12-25). Past 300 kB, split it by year or weigh Pagefind again (PDL-93).
- CI tests the search in Chromium only; Firefox and WebKit were checked by hand (PDL-228, PDL-230), which `SEARCH_BROWSER=firefox` or `webkit` does for `tests/search.browser.mjs` (in Firefox the slow-index test fails, before PDL-230 too). It is not tested in Safari or a screen reader (PDL-93).
- A same-page result gives the item a temporary focus of its own, because Firefox otherwise skips the item's first link on the next Tab (PDL-230).
- The search matches a number as it is written (`1,3` does not find `1,30`), reads a bare digit as a whole number (`asma 2` does not yet find `2,5`), reads digits joined by a dot or comma as one number (`4` does not find `2,4,6`, nor `2026` `30.11.2026`), and reads `país` as `pais`, since accents are dropped (PDL-228).
- The search popup's "nothing found" and error messages offer the category pages only, not the subjects. A subject page has no pagination, like a category page (PDL-181).
- Most editions share the `artigo` category, so an edition with no subject in common still shows three related ones, picked mostly by date (PDL-92). Broad subjects such as "Infectologia" weigh the same as rare ones, so an edition with many of them ranks high for most others (PDL-180).

## Risks

- A CSP change, a calculator script or a third-party request on the site (`hi:site-security`).
- The §4 notices must keep their wording and place through any redesign (`hi:content-rules`).
