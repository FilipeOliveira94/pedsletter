# Product

<!-- impeccable:product-schema 1 -->

Product record for design work (impeccable `init`, F3-10). `AGENTS.md` prevails on every rule; this file only restates what design work must respect.

## Platform

web

## Users

- Physicians and other health professionals who follow pediatric literature (`AGENTS.md` §1). Today the site is for personal use; the audience notice addresses health professionals.
- They read an edition mostly on a phone, in short gaps: a commute, between patients. Desktop reading is occasional. The mobile layout leads; desktop must not regress.
- The job: in a few minutes, see what is new in pediatric articles, guidelines, alerts and news, decide what deserves the original source, and open it.

## Product Purpose

PedsLetter publishes AI-generated summaries of pediatric literature, guidelines, alerts and news, and of general medicine that affects pediatrics, three times a week (Monday, Wednesday and Friday). Each edition is one page with a short summary per item and a link to its source. Success: a reader scans an edition on a phone, tells the kinds of item apart at a glance, and reaches the sources they want.

## Positioning

A short, scheduled digest in Brazilian Portuguese, written by AI from a fixed source list and checked by automated gates before it publishes, with every item linked to its original. It states openly that no health professional reviews it.

## Operating Context

- Editions come from a scheduled job and publish through a pull request merged by auto-merge (ADR-003, ADR-004). No one edits an edition by hand before it goes live.
- An edition can be withdrawn: its page then shows only "Edição retirada", the date and the reason (F2-07).
- Readers also follow the RSS feed (F1-08).

## Capabilities and Constraints

- Static Astro site on Cloudflare Pages; no server, no sign-up, no e-mail, no ads, no analytics.
- JavaScript only for what a reader does on the page, served by the site itself, and the content reads without it (§5, ADR-0008). The CSP allows no inline script and no other host.
- No third-party requests: fonts self-hosted or system.
- Indexed since PDL-86, without review (ADR-0007): the home, published editions and the Sobre, Aviso and Privacidade pages are in the sitemap; everything else carries `noindex`.
- Content is in Brazilian Portuguese; edition bodies are plain Markdown written by AI and rendered through Sätteri with raw HTML off.
- Item categories, fixed in `src/config/posts.json`: `artigo` (article), `diretriz` (guideline), `alerta` (alert), `noticia` (news). Each item also carries a free-text `tipo` (study design or notice type), a source name and an access level.
- Light and dark themes follow the system setting until the reader picks one in the header; the choice stays in their browser (PDL-173).
- Reading comfort comes from defaults that scale with the browser's own font size and zoom.
- Search over the published editions, from the magnifier in every header (PDL-93). It runs in the reader's browser, and what is typed is never sent. Reader comments and withdrawn editions are not searched; a misspelled word finds nothing.
- A page per category and per subject lists its items, linked from the home's filter; an item is also found by its subjects' names in the search (PDL-92, PDL-181).
- Out of scope until later issues: calculators and growth charts (phase 5).

## Brand Commitments

- Name: PedsLetter.
- One palette with a light and a dark theme, built on a violet ink and accent base that Filipe supplied (values recorded in `DESIGN.md`).
- Mandatory notices, exact wording, on the pages `AGENTS.md` §4 names: "Curadoria e resumos gerados por IA, sem revisão por profissional de saúde. Confira sempre a fonte original." and "Conteúdo destinado a médicos e demais profissionais de saúde."
- No authorship: no logo, figure, name, monogram, signature or portrait may suggest a person, a clinical lead or a reviewer (§4). Brand figures stay abstract or object-based.
- Voice: plain, factual pt-BR; no promotional claims; no dose recommendation.

## Evidence on Hand

- Real editions in `src/content/posts/` and fixture editions in `tests/fixtures/posts/` (one withdrawn).
- No testimonials, reader counts, endorsements or reviews exist; none may be invented.

## Product Principles

1. The source is the destination: every item leads to its original, and the design never makes the summary look more authoritative than the article.
2. Honest about AI: the notices are part of the reading, not small print to hide.
3. Scan first on a phone: item kind, title and why it matters are readable at a glance at 360 px.
4. Static and private: nothing runs in the browser and nothing leaves it.

## Accessibility & Inclusion

- WCAG 2.2 AA contrast for every text and badge in both themes.
- Categories are told apart without color (icon and label as well).
- At 360 px: no horizontal scroll, body text at least 16 px, tap targets at least 44 px.
- Respect `prefers-color-scheme` and `prefers-reduced-motion`.
