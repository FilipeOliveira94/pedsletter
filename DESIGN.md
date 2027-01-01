---
name: PedsLetter
description: Pediatric literature summaries, read like a journal issue on a phone.
colors:
  ground: "#ffffff"
  surface: "#f6f3fb"
  ink: "#241a3d"
  ink-muted: "#5e5470"
  hairline: "#e2d8f6"
  violet: "#5b2bb8"
  cover: "#5b2bb8"
  cover-ink: "#ffffff"
  cover-muted: "#e2d8f6"
  focus: "#f0377f"
  artigo: "#5b2bb8"
  artigo-tint: "#eee7fb"
  diretriz: "#0b6b5f"
  diretriz-tint: "#e1f4f0"
  alerta: "#9a4a00"
  alerta-tint: "#fcebd9"
  noticia: "#a81e58"
  noticia-tint: "#fbe4ee"
  dark-ground: "#120b20"
  dark-surface: "#1a1229"
  dark-ink: "#f1ecfa"
  dark-ink-muted: "#b3a8c9"
  dark-hairline: "#2b1e4a"
  dark-violet: "#c9adff"
  dark-cover: "#2b1e4a"
typography:
  title:
    fontFamily: "Literata, Georgia, serif"
    fontSize: "2.5rem"
    fontWeight: 600
    lineHeight: 1.2
    letterSpacing: "-0.01em"
  item-title:
    fontFamily: "Literata, Georgia, serif"
    fontSize: "1.2rem"
    fontWeight: 600
    lineHeight: 1.3
  body:
    fontFamily: "Literata, Georgia, serif"
    fontSize: "1.0625rem"
    fontWeight: 400
    lineHeight: 1.65
  label:
    fontFamily: "Public Sans, system-ui, sans-serif"
    fontSize: "0.8125rem"
    fontWeight: 600
    letterSpacing: "0.06em"
  ui:
    fontFamily: "Public Sans, system-ui, sans-serif"
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.5
rounded:
  pill: "999px"
  card: "10px"
  notice: "8px"
  list-row: "6px"
  focus: "4px"
spacing:
  gutter: "16px"
  item: "14px"
components:
  category-badge:
    backgroundColor: "{colors.artigo-tint}"
    textColor: "{colors.artigo}"
    typography: "{typography.label}"
    rounded: "{rounded.pill}"
    padding: "2px 10px 2px 7px"
  cover:
    backgroundColor: "{colors.cover}"
    textColor: "{colors.cover-ink}"
  ai-notice:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    typography: "{typography.ui}"
    rounded: "{rounded.notice}"
    padding: "12px 14px"
---

# Design System: PedsLetter

The source of truth is `src/styles/site.css`; this file explains it. Product facts and constraints are in `PRODUCT.md`, and `AGENTS.md` prevails on every rule.

## Overview

**Creative North Star: "the journal issue in your pocket."** Each edition opens like an issue: a violet cover holds the title, the dateline and what kinds of item it carries; below it, a list of the items. On a phone, tapping one opens it alone and "Voltar para a lista" goes back; on a desktop the list stays on the left beside the one open item.

**Key Characteristics:**

- One palette, light and dark, following the system setting until the reader picks a theme in the header. Dark tokens sit under `prefers-color-scheme` and again under `:root[data-theme="dark"]`, which `public/tema.js` sets; a test keeps the two identical. Print is always light.
- Four item categories, each with a shape, a label and a colour. Shape and label carry the meaning; colour only reinforces it.
- Reading first: running text at 17 px in Literata, lines of at most 68 characters, sizes in rem so the browser's font size and zoom scale everything.
- No third-party request: fonts are self-hosted. Reading an edition is HTML and CSS (anchors and `:target`) and works without JavaScript; the site's own small scripts add the theme switch, the search, the share icons and the calculators (ADR-0008).

## Colors

The base is a violet ink and accent family supplied by Filipe. WCAG AA is checked by `tests/test_contrast.py` on the real tokens: every text pair is at least 4.5:1 and every non-text mark at least 3:1, in both themes.

### Primary

- **Violet** (`#5b2bb8`, dark `#c9adff`): links, the cover band in light, the `artigo` category.

### Categories

| Category | Mark | Light text / tint | Dark text / tint |
| --- | --- | --- | --- |
| `artigo` | circle | `#5b2bb8` / `#eee7fb` | `#c9adff` / `#35265c` |
| `diretriz` | square | `#0b6b5f` / `#e1f4f0` | `#6fd8c6` / `#0f2e2b` |
| `alerta` | triangle | `#9a4a00` / `#fcebd9` | `#ffb77a` / `#3a2410` |
| `noticia` | diamond | `#a81e58` / `#fbe4ee` | `#ff8fba` / `#3b1427` |

### Neutral

- **Ground / surface / ink / muted / hairline:** `#ffffff` / `#f6f3fb` / `#241a3d` / `#5e5470` / `#e2d8f6`; dark `#120b20` / `#1a1229` / `#f1ecfa` / `#b3a8c9` / `#2b1e4a`.
- **Focus:** a 3 px ring in `#f0377f` (dark `#ff6fa6`), the colour of the wordmark's plotted point. The theme switch and the search icon use the cover's text colour instead, because the pink reads at 2.2:1 on the light cover.
- **Cover track:** `#46209a` (dark `#1a1131`), the recessed track of the theme switch.

### Named Rules

- **Colour never works alone.** A category is always its shape and its label; a new category needs all three.
- **The cover is the only field of colour.** The page ground stays neutral; colour appears in the cover, the category marks and links.

## Typography

- **Literata** (400, 400 italic, 600) for titles and reading; **Public Sans** (400, 600) for labels, the notices and navigation. Both SIL OFL, latin subset, served from `public/fonts/` (from `@fontsource/literata` and `@fontsource/public-sans` 5.3.0) with their licences.

### Hierarchy

- Edition title 2.5rem desktop, 2.1rem tablet, 1.65rem phone, weight 600.
- Item title 1.2rem (1.5rem when it is the one open item on desktop), weight 600.
- Body 1.0625rem / 1.65. The summary fields ("Por que importa:", "O que foi feito:", "Resultado:", "Limitações:") are a bulleted list, one field per bullet, with the label in Public Sans 600 and the bullet in the category colour.
- Labels (dateline, category badges, counts) 0.8125–0.875rem, Public Sans 600. Running text never goes below 16 px.

## Layout

- Phone first, one column with a 16 px gutter; content max width 76rem; reading column 44rem.
- One item at a time, picked through `:target` (the list links to `#Item-n`). On a phone the list and the open item take turns (an open item hides the list and the edition's opening paragraph; the cover, the AI notice and the footer stay); from 60rem the list is a 19rem sticky pane on the left and the first item shows by default. Each source sits at the end of its own item. A browser without `:has()` shows the list and every item.
- Every link and control is at least 44 px tall, except links inside running text.

## Shapes

Pills (`999px`) for category marks and counts, 10 px cards on the home page, 8 px for the AI notice. The wordmark's blocks are rounded squares that step up 6 px each.

## Components

### Wordmark (`src/components/Marca.astro`)

"Peds" on four toy blocks in the category colours that climb like steps, and a growth curve that rises under the steps and behind "Letter" (Literata, drawn over the curve with a halo in the cover colour, so the curve shows only between the letters) to one plotted point. Chosen with Filipe in four rounds. No person, initials or signature (`AGENTS.md` §4). The favicon (`public/favicon.svg`) is the four category blocks with their glyphs in a 2×2 grid and the growth curve and point across them, in the light or dark palette by the system setting.

### Theme switch (`Tema.astro`)

Three buttons on one pill track, at the right of the wordmark: light, system, dark. The glyphs are one disc drawn three ways (with rays, half filled, as a crescent), so the middle one reads as "both". A thumb in the cover's muted colour sits under the chosen one and slides on a change (220 ms, off under reduced motion). Each target is 44 px and has a name and a tooltip ("Tema claro", "Tema do sistema", "Tema escuro"). It is hidden without JavaScript and in print.

### Search (`Busca.astro`, `src/lib/busca-caixa.ts`)

A magnifier in the cover's text colour, 44 px, at the left of the theme switch on every page. It opens a bar near the top of the screen (40rem at most, 12 px from the edges on a phone) that drops in while the page behind fades under a violet-black veil at 60% (200 ms, off under reduced motion). The field has the focus, and the ring goes around the whole bar. Under it: the number of items, then rows of badge, title, date and source; with nothing to list, links to the four categories. Esc, the X or a tap on the veil closes it. The icon is a link to `/busca/`: without JavaScript that page shows the category filter, and from a calculator or the 404 page it opens with the bar. Below 22.4rem the wordmark shrinks so it, the icon and the theme switch stay on one line. Not printed.

### Share icons (`src/markdown/share-buttons.ts`)

Three quiet glyphs under each item's text and above its source: share, WhatsApp, copy. Muted colour, no border or fill, the accent on hover, in 44 px targets with a name and a tooltip; a status line follows them ("Link copiado."). WhatsApp's glyph is its one-colour logo, the only app logo on the site. The share glyph shows only where the browser has a share sheet. Without JavaScript the WhatsApp link stays and the item's address is written beside it. Not printed.

### Category badge (`Categoria.astro`) and counts (`Contagem.astro`)

Glyph, label and tint pill. Values outside the four categories render nothing.

On the edition page the item's subjects follow the badge on its line (`.assuntos`, PDL-180): muted Public Sans at 0.9375rem, separated by middle dots, wrapping under the badge. They are underlined links to the subject pages (PDL-181), not pills, so the line stays quiet. An item with none has only the badge.

A study done in Brazil has "Brasil" right after the badge, before the subjects (`.origem`, PDL-154): the same size, semi-bold in the text colour, not a pill and not a link. It is a fact about the study, so nothing else uses it.

### Edition item

Each `##` section of an edition body becomes `<section class="item" id="Item-n">` (`src/markdown/categorize-items.ts`): a "Voltar para a lista" link (hidden on a desktop), a header with the badge and the heading, and the body, where a paragraph of labelled lines becomes a field list: one bordered card per field, the label on its own line in the category colour. The four cards carry equal weight, so the result never outranks its limitations; they take the surface colour on a phone and the page background from 60rem, beside the surface-coloured list pane. The badge is added only when the heading equals an item title in the frontmatter; a matched item ends with its source block: "Fonte", the source's name as a bordered, underlined link with an arrow (44 px), then type, access and date; print adds the address. The edition has no source list, except "Fontes" for a source no item carries.

### Discussion question (`Pergunta.astro`)

One block after the items and the loose sources, above the edition's feedback line (PDL-165), so it stays in view whichever item is open. A 2 px accent rule on top, a small muted heading in the style of "Comentários de leitores", the question in the serif at 1.25rem, then the item it is about, a link on the line of "Sobre:" that wraps like text (about 39 px tall), and "Responder", a text link with a 44 px tap target. Approved answers follow in the reader-comment block, under "Respostas de leitores". Print keeps the question and drops "Responder".

### Item list ("Nesta edição", `#Lista`)

Each entry shows the badge and the title. On a phone it is the page's main list, with a chevron; on a desktop a pane where the open item is highlighted with a 3 px inner bar in its category colour.

### Filter (`Filtro.astro`), category and subject pages and "Relacionadas" (`Relacionadas.astro`)

The filter is a row of 44 px category pills with counts, links to `/categorias/<categoria>/`; the current one has a border and `aria-current`, and under forced colours the system's selection colours. On the home it is a closed `<details>`, a muted "Filtrar" at the right of the "Edições" line, so the latest edition leads the first screen; on a category page the pills are always visible. The home, the search page and the subject pages also offer the subjects (`/assuntos/<id>/`) that have items, in a second group named "Assunto": outlined pills with no colour or glyph, each with its count, by name. It is closed on a subject page and open on the search page. A category or subject page is one 44rem column of rows: badge, item title, then the edition's date and title. On an edition page an item's subjects are underlined links beside its badge. "Relacionadas" closes an edition below the list and the reading column with up to three home-style cards without the summary, side by side from 60rem.

### Calculator page (`CalculatorPage.astro`, `Calculator.astro`, `CalculadorasNav.astro`)

The calculator is the page: a surface card with 1.5rem fields (the unit inside each one), a full-width button and the result at 2.5rem in violet. Everything else is opt-in, in closed `<details>` rows. The "Não validada clinicamente" line shows once, muted, at 0.875rem (a label, not running text), under the card. Print shows the closed rows too. The switcher is a 15rem sticky pane on the left from 60rem, and below that one row of 44 px pills above the title. The row scrolls sideways and starts with the current calculator; an arrow over a fade at its right edge says there are more, and goes away at the end of the row.

## Do's and Don'ts

- **Do** keep the §4 notices' wording and place: the AI notice right after the home title, the edition title and dateline, or the withdrawn edition's date; the audience notice in every footer.
- **Do** add a category only with a shape, a label, colour and tint in both themes, and a contrast test pair.
- **Don't** put a label above a heading; the dateline sits below the title.
- **Don't** load anything from another origin; `scripts/site_check.py` fails the build.
- **Don't** hide content behind a script: a page reads without JavaScript, and a control that needs it stays hidden until it runs.
