# Site

Epic issue: [PDL-98](https://github.com/FilipeOliveira94/pedsletter/issues/98) · Slug: `site`
Its issues are the epic issue's sub-issues on GitHub; this doc does not list them.

## Definition

The static site readers open: its build, pages, look, navigation and hosting.

## Decisions

- 2026-11-28: Astro with strict TypeScript on Cloudflare Pages, actions pinned by SHA, previews per branch (F1-01, PR #19). Markdown goes through Sätteri, and editions are plain Markdown, never MDX (AGENTS.md §5, §6).
- 2026-11-28: zero JavaScript outside the calculators, with a CSP of `script-src 'none'` (F1-03, PR #22). A static search island and a theme toggle need an ADR amending AGENTS.md §5 first (F3-12, PDL-93).
- 2026-11-30: visual identity chosen with Filipe through `/impeccable`. The product brief is in [`PRODUCT.md`](../../PRODUCT.md) and the design system in [`DESIGN.md`](../../DESIGN.md) (F3-10, PR #96).
- 2026-11-26 (D13): the domain moves to the public release, unless the main user asks for a stable address sooner.

## User feedback

- 2026-11-30, Filipe: the site read as too bland. That request opened F3-10 to F3-12.

## Limitations

- One manual Lighthouse run is recorded (F1-04). Lighthouse CI waits for the first calculator island (F3-04, PDL-60).
- The site lives on `pedsletter.pages.dev` until the domain (PDL-80, PDL-81).

## Risks

- Any script or third-party request on the site (`hi:site-security`).
- The §4 notices must keep their wording and place through any redesign (`hi:content-rules`).
