# Architecture overview

PedsLetter's architecture, from the final plan approved on 2026-11-15 and the plan review of 2026-11-26 ([`docs/history/plan-review-2026-11-26.md`](../history/plan-review-2026-11-26.md)). The site, the content pipeline and publishing exist since phase 2 (2026-11-30); the calculator sections describe later work (the `reference-section`, `growth-charts` and `drug-dosing` epics). This document is updated with what actually exists.

Decisions: [ADR-0001](../decisions/0001-curation-sources.md) (sources), [ADR-0002](../decisions/0002-publishing-without-review-or-indexing.md) (no review, no indexing), [ADR-0003](../decisions/0003-publishing-format-and-path.md) (publishing format and path) and [ADR-0004](../decisions/0004-generation-by-claude-api.md) (generation by the Claude API). Accounts, repository settings and free-plan limits: [`docs/accounts.md`](../accounts.md).

## Components

| Component | Choice | Role | Issue |
| --- | --- | --- | --- |
| Site | Astro + Markdown, strict TypeScript | Builds static HTML; a `.md` file in the folder is already an edition | F1-01, F1-04 |
| Hosting | Cloudflare Pages | Publishes `main`; builds a preview per branch | F1-01 |
| Repository and CI | Public GitHub, GitHub Actions | Build, tests and content validation. The `main` ruleset requires a PR and names the checks that GitHub's auto-merge waits for | F0-01, F1-01, F2-05 |
| Collection | Python script (`pipeline/collect.py`) in GitHub Actions | Fetches tier 1 candidates from PubMed for the ADR-001 journals (`src/config/sources.json`, `src/config/collection.json`) and drops those seen earlier in the run or used by any edition | F2-11 |
| Generation | Claude API (Haiku 5.5 searches, Sonnet 5.5 writes; ADR-004), called by the same script | Triages the candidates and writes the summaries as structured output, Monday, Wednesday and Friday mornings; up to US$30 a month | F2-12, F2-09 |
| Pre-push gate | Python, in the generation job | Checks each item before any push and drops the ones that fail | F2-13 |
| Bot | GitHub App installed only on this repository | Opens the edition PR with a token created on each run and turns on auto-merge | F2-05 |
| Domain | `pedsletter.com.br`, registered at registro.br (ADR-006), DNS on a Cloudflare Free zone | The site's address since 2026-12-20: apex and `www` are custom domains of the Pages project; `http://`, `www.` and `pedsletter.pages.dev` redirect to `https://pedsletter.com.br` with a 301; HSTS from `public/_headers`; `siteUrl` in `src/config/feed.json` feeds the canonical link, link previews and RSS; `make domain-check` probes it | PDL-80, PDL-81 |

Astro was chosen over Hugo or Eleventy because TypeScript calculators with tests are simpler there, and over a hosted blog because that would have neither calculators nor file validation. The pipeline is Python because the F0-08 trial code is Python and tested, and the site toolchain validates the file anyway (ADR-004).

## Directory layout

```
src/config/           site switch (site.ts) and the JSON configuration of sources, generation, gate, doses and notices
src/content/posts/    one .md file per edition
src/components/       AI notice, wordmark, category badge and counts
src/pages/            home, edition, about, notice, privacy, RSS, 404 (category and tag pages come with F3-11)
src/markdown/         Sätteri plugins: HTML escape, dose marks, edition items
src/calc/             calculator contract, unit catalog, runtime (PDL-53), parser and DOM layer (PDL-54), rounding correction (PDL-213); one folder per calculator
scripts/              format, content, link, authorship and site checks
pipeline/             collector, generator, gate, publisher and run guard (Python)
workers/              the Cloudflare Worker that dispatches the generation schedule (PDL-117); deployed by Filipe
docs/decisions/       recorded decisions
docs/epics/           one doc per epic
.github/workflows/    CI, the PR-text check and the generation job
```

The calculator engine is in `src/calc/` (PDL-53); each calculator's folder (`src/calc/<id>/` with its `cases.json`) and the WHO LMS tables (`src/data/who/`) arrive with their issues. The plan called for `docs/adr/`; the repository uses `docs/decisions/`.

## Content pipeline

```mermaid
flowchart LR
    S[ADR-001 sources] --> K[Collection and dedup]
    K --> A[Claude API<br>Mon, Wed and Fri]
    A -->|structured output| V[Script writes the .md<br>and checks each item<br>before any push]
    V -->|.md file| B[Submission<br>PR by the GitHub App, auto-merge on,<br>or Filipe via upload]
    B -->|PR in src/content/posts/| C{Required checks<br>format, links, duplicates,<br>names, paths}
    C -->|pass| D[GitHub auto-merge]
    C -->|fail| E[PR stays open<br>GitHub notifies Filipe]
    D -->|main| F[Cloudflare Pages]
    F --> G[Edition live]
```

| Step | Who | Output |
| --- | --- | --- |
| 1. Collection | Script, without the model | Candidates with URL, DOI, date and accessible text |
| 2. Generation | Claude API, called by the script | Structured output, turned into a `.md` file within the spend cap |
| 3. Pre-push gate | Script, without the model | Each item checked (links, numbers, dose, names); failing items dropped and named; under the minimum, no edition (F2-13) |
| 4. Submission | Bot via the GitHub App, or Filipe via "Upload files" | PR with the file in `src/content/posts/`; the job turns on auto-merge for its own PRs |
| 5. Validation | CI, as the ruleset's required checks | Format, links, duplicates and names checked again; an App PR outside `src/content/posts/` fails |
| 6. Merge | GitHub's auto-merge, once every required check passes | File on `main`. Filipe merges his own uploads. The first App PR merged by itself on 2026-11-30 (PR #37), which ended waiver W1 |
| 7. Publishing | Cloudflare Pages | Edition live |
| 8. Failure | GitHub notifies Filipe (F2-09 tests that the notice arrives) | An open PR or no PR, nothing published |

The model has no tool that writes to the repository; fetched text is treated as data. If generation fails, Filipe can upload a file by hand at step 4 and nothing else changes.

Generation (F2-12) is `pipeline/generate.py`, run by the `Generate edition` workflow on its schedule (F2-09) or by manual dispatch. A Cloudflare Worker (`workers/schedule-trigger/`, PDL-117, ADR-005) dispatches it at the schedule's slots with `trigger=schedule`, the only schedule (GitHub's crons were removed on 2026-12-12); the run guard (`pipeline/run_guard.py`) lets one scheduled run go per day. It makes two calls. Call A, the search call, runs Haiku 5.5 with web search restricted to the tier 2 domains and returns notes; when it makes fewer than `minSearches` searches, one more search request per category follows (PDL-252). Call B, the write call, runs Sonnet 5.5 with no tools and returns structured output, with the candidates and the notes sent as escaped JSON data. Models, effort, `max_tokens`, prices, the per-run cap (US$1.00) and the slots live in `src/config/generation.json`; the prompts are in `pipeline/prompts/`. `pipeline/budget.py` checks each request's worst case against the cap before sending it, and `pipeline/edition.py` checks each item, applies the slots and writes the file with a YAML serializer. The file is written only if `validate_posts.validate_post` passes. The run uploads its inputs, selection log, metrics and edition as a 7-day artifact; logs, the job summary and `pr-body.md` carry counts, IDs and costs only.

### Edition format

Markdown with YAML frontmatter, one file per edition, named `YYYY-MM-DD-resumo.md`. Field names, values and the sample text stay in Portuguese: they are identifiers and site content.

```markdown
---
titulo: "Resumo de 16/11/2026"
data: 2026-11-16
resumo: "Uma frase sobre a edição."
status: publicado         # publicado | retirado
motivoRetirada:           # required when retirado
correcoes:                # optional, by hand: corrections after publication, for /correcoes/
  - data: 2026-11-30
    motivo: "..."
artigos:
  - titulo: "Título original do artigo"
    fonte: "Nome do periódico ou entidade"
    url: "https://doi.org/..."
    publicadoEm: 2026-11-10
    tipo: "ensaio clínico randomizado"
    categoria: artigo          # artigo | diretriz | alerta | noticia
    acesso: "texto completo"   # or "apenas resumo"
    brasil: true               # optional, on an artigo only: the study was done in Brazil (PDL-154)
    assuntos: [neonatologia, infectologia]   # optional; 1 to 3 from src/config/posts.json
    comentarios:               # optional, by hand: reader comments Filipe approved (PDL-160)
      - texto: "..."           # plain text, one paragraph
        uf: SP                 # only when the reader gave a state
pergunta:                      # optional: the discussion question (PDL-165)
  texto: "Como ...?"
  url: "https://doi.org/..."   # the item it is about, one of artigos
  comentarios: []              # optional, by hand: approved answers, shaped as an item's (leave out when empty)
---

## Título original do artigo

**Por que importa:** ...
**O que foi feito:** ...
**Resultado:** ...
**Limitações:** ...
```

An item's `assuntos` (PDL-180) come from the fixed list in `src/config/posts.json`, which the write prompt, the output schema, the script, `validate_posts.py` and the site all read. An edition has no subjects of its own; a leftover edition-level `tags` is ignored.

An article's `brasil` (PDL-154) is `true` or absent. The collector counts, in memory, how many of a candidate's authors have an affiliation in Brazil and keeps only whether they are the majority (`autoresBrasil`); the model says whether the study was done in Brazil; the script keeps that answer only when the authors or the abstract support it. The edition page shows it beside the badge, and no other page or feed does.

The edition's `pergunta` (PDL-165) is one AI-written question for readers to discuss. The model writes one per ranked item, and the script publishes the one of the best-ranked published item whose question passes `pipeline/question.py`, so it is never about an item that was left out. The edition page shows it after the items (`src/components/Pergunta.astro`) with a link to the feedback form. It is not in the Markdown body, the feed, the search index or the link preview.

It is not MDX because a stray `<` or `{` in AI-generated text breaks the build. The build shows raw HTML in a body as text, and `make fixture-check` proves it on the fixture editions in `tests/fixtures/posts/` (F1-04).

### Checks before the push and on the PR

The generation job checks each item before any push (F2-13: `pipeline/gate.py` and `pipeline/links.py`, called from `pipeline/edition.py`), and the format, link and duplicate checks run again on the PR as required checks. The `content` CI job (`scripts/check_content.py`, `make content-check`) repeats the raw HTML, dose and tier 2 number checks on every edition and, for the editions a PR adds or changes, the links and the tier 1 number check against the abstract fetched again from PubMed. Grounding against the run's candidates and search results runs only in the job, and so does the check of a number in a tier 2 `titulo` (the PR job prints a note), except the year its address ends in: those inputs are not in the PR. Only valid files reach `main`, so a bad file does not block later deploys.

| Check | Rule | Issue |
| --- | --- | --- |
| Schema | Required fields; `motivoRetirada` required when `status: retirado`; every `url` is `https://` on an ADR-001 host | F2-01 |
| Subjects | The job keeps an item's listed subjects, up to three, and records in the run report how many it dropped; the item still publishes. On the PR, `assuntos` with a value outside the list, a repeat, none or more than three fails | PDL-180 |
| Brasil | In the job, a `brasil` flag on a tier 2 item, or that neither `autoresBrasil` nor the title or abstract supports, or that is not a boolean, is left out and noted in the run report; the item still publishes. A study beyond `maxBrasil` (`src/config/generation.json`) is not placed, unless the edition would have fewer than `minItems`. On the PR, any value but `true`, or the field outside an `artigo`, fails | PDL-154 |
| Links | The DOI is registered at doi.org's handle API, the PMID resolves through E-utilities, an allow-listed tier 2 page answers 2xx after its redirects; one retry. Each redirect target is checked before it is fetched: a login page (`links.loginSegments`), an address off the source list or not valid, or more than `links.maxRedirects` redirects drops the item (PDL-176). A 401 or 403 from a host on `links.refusesScripts` in `src/config/content-gate.json` (`publications.aap.org`, `cdc.gov`) passes and is named in the run summary; so does a page whose host redirects it to its own block page on `links.refusalPages` (`www.fda.gov`), named as not verified (PDL-219) | F2-13 |
| List pages | In the job only: a tier 2 item whose address is a source's home page, or ends in a name on `listPages` in `src/config/content-gate.json`, drops. Pages with other addresses depend on the prompts | PDL-220 |
| Duplicates | An item already used by an earlier published edition raises a warning; one from an earlier withdrawn edition fails validation. Items match by URL, DOI or PMID | F2-11 |
| Authorship | The fixed terms in `src/config/authorship.json` and the names in the `AUTHORSHIP_BLOCKED_NAMES` secret fail the `authorship` job, in the tracked files, the built site and the PR title and body; the output gives file, line and list index only; a missing or empty secret fails. The generation job calls `scripts/authorship_check.py`'s `scan_text` before any push (F2-13), and `make hooks` turns on a pre-commit hook that reads the names from the environment | F1-06 |
| Grounding | A journal article names a collected candidate; a tier 2 URL equals a search result of the same run. The model copies the source title into `tituloOriginal` (never published), which must match the candidate's or the search result's title, ignoring case, accents and punctuation; the write call gets the search results' URLs and titles for that. Every number in a tier 1 item's text appears in its abstract or title, read with comma, dot, space and middle dot as separators; tier 2 items carry no numbers except dates and, in `titulo`, the numbers of the source's own title, where a date gives only its year (PDL-153), and the year that ends its address as `atualizacao-<year>` (PDL-236). Digits glued to a letter (COVID-19, H5N1) are names, not numbers. A shortened year range in the source ("2000-21", "2000–21", "2000/21") also gives its end year when the first year is from 1900 to the run's year and the end year is later; a date such as 2001-11-30 is not a range | F2-13, F2-18, PDL-153, PDL-236 |
| Dose | A dose screen on every field; a dose with no attribution phrase from `src/config/content-gate.json` in the same sentence drops the item, and any dose drops a tier 2 item; a dose in the edition title or summary means no edition. The site marks each dose in a body and in an RSS summary with "confira no artigo" at build time. Both use the pattern list in `src/config/dose-patterns.json` | F2-13, F1-04 |
| Reader comments | Optional, on an item, in the frontmatter (PDL-160). `validate_posts.py` checks the shape: `texto` and `uf` only, one paragraph, one of the 27 states, and no key that looks like a misspelled `comentarios`. `pipeline/comments.py` checks the text, in withdrawn editions too: no dose, no sensitive number (a date with its day, a contact, a document or record number, one patient's age), no link, no term of `authorship.json`, no word that looks like a name. Its lists are in `src/config/comments.json`. The pre-commit hook runs it on the staged edition, before the text is public, and the `content` job runs it again. `src/markdown/reader-comments.ts` shows a comment as text only | PDL-160 |
| Discussion question | In the job, a question that breaks a rule is passed over for the next item's and noted in the run report by rank and reason; with none left the edition publishes without one. `pipeline/question.py` takes one sentence with a listed opener, up to 200 characters, and no number in digits or words, no dose or dose word, no advice word, no link, no markup and no name. Its lists are in `src/config/question.json`. On the PR, `validate_posts.py` checks the shape and that `url` is one of `artigos`, and the `content` job runs the same text check and the reader-comment check on the answers | PDL-165 |
| Raw HTML | A `<` that could open a tag, comment or declaration in any field drops the item (the site shows raw HTML as text anyway, F1-04) | F2-13 |

### Auto-merge

The repository is public, so anyone can open a PR. Only the App's PRs merge by themselves (F2-05):

- the generation job opens the PR with the App token and turns on GitHub's auto-merge;
- GitHub merges once every required check in the `main` ruleset passes: validation, the F1-06 names check, and a path check that fails an App PR touching anything outside `src/content/posts/`;
- a PR with a skipped or missing check does not merge;
- a PR from a fork cannot turn on auto-merge, and the validation workflows run on `pull_request`, so it gets no secret. No workflow runs on `pull_request_target`.

The App token is created on each run, lasts one hour and grants access only to this repository's contents and pull requests. The App's private key is a secret of the `publishing` environment, which only `main` may deploy to and only the generation workflow's `publish` job declares; the Anthropic API key sits in `generation`, so no job holds both. `pipeline/publish.py` commits the edition through the contents API, opens the PR, turns on auto-merge and assigns the repository owner; it never merges. The path check is `scripts/check_pr_paths.py` in the required `content` job. The workflow rules (no `pull_request_target`, no merge call, no skippable required job, each key in one step) are tested in `tests/test_workflows.py`. The first App PR (#37, 2026-11-30) merged by itself 43 seconds after it opened, once the four required checks passed, which ended waiver W1 (`DECISIONS.md`).

### Withdrawal

| Method | When to use it | Effect |
| --- | --- | --- |
| `status: retirado` (default) | An edition with an error or poor content | It disappears from the home page and the RSS (and from "Relacionadas" and the category pages); the URL shows "Edição retirada", the date and the reason, without the title or the content (`src/pages/edicoes/[id].astro`, F2-07); its URLs go onto the bot's block list, and validation fails a file that reuses one (F2-11) |
| Delete the file | Content that must not stay visible on the site | The URL returns 404 from `dist/404.html` (`src/pages/404.astro`). Without that file, Cloudflare Pages answers an unknown path with the home page and status 200 |
| Revert the deploy in Cloudflare Pages | Emergency | Back to the previous version in seconds, without touching the repository; the next merge to `main` deploys again |

Withdrawn or deleted text stays in the Git history. The steps, the incident order and the key revocation are in the operations guide, [`docs/operations.md`](../operations.md).

## Indexing

- `src/config/site.ts` exports the `indexavel` switch from `src/config/indexing.json`; it is on since PDL-86 ([ADR-0007](../decisions/0007-indexing-without-review.md)).
- A page is indexed only when the switch is on and the page opts in with `indexar` on `Base.astro`: the home, published editions, `/sobre/`, `/aviso/` and `/privacidade/`. Indexed pages send `<meta name="robots" content="noarchive">`; every other page sends `noindex, nofollow`.
- With the switch on, `astro.config.mjs` injects `/sitemap.xml` (`src/indexacao/sitemap.xml.ts`, built by `src/lib/indexacao.ts`), which lists the opted-in pages and the published editions; `robots.txt` (`src/pages/robots.txt.ts`) adds its `Sitemap` line. `public/_headers` sends `X-Robots-Tag: noindex` on `/rss.xml` and `/busca/indice.json` only.
- With it off, every page carries `noindex`, there is no sitemap and no `Sitemap` line, and `public/_headers` must send `X-Robots-Tag: noindex` on `/*` again.
- `robots.txt` never has a `Disallow`: a crawler blocked by `robots.txt` never gets to read the `noindex`.
- `make site-check` (`scripts/site_check.py`, in the CI `build` job) walks every page of the build and fails if a §4 notice is missing or a `<script>` is anything but a file of the site itself (ADR-0008), and, by the switch's mode, if the sitemap and the `noindex` pages disagree, `robots.txt` has the wrong `Sitemap` line or a `Disallow`, or `_headers` disagrees with the switch (F1-03, PDL-86). Its path rules are in `src/config/site-check.json`, the notice text in `src/config/avisos.json`, the switch in `src/config/indexing.json`.

## No authorship

No component, page, metadata or repository file names a professional or states a registration or training. Two notices are fixed:

- On every edition, on the home page and in the README: "Curadoria e resumos gerados por IA, sem revisão por profissional de saúde. Confira sempre a fonte original."
- On every page: "Conteúdo destinado a médicos e demais profissionais de saúde."

## Search

The search runs in the reader's browser, with no dependency and no service (PDL-93).

- **Text.** `src/markdown/search-text.ts` takes each item's own body text right after `categorizeItems` cuts the items. The template's text, the bold labels, the source block and the reader comments are not in it. The index also takes the names of the item's subjects, from the frontmatter (PDL-181).
- **Index.** `src/pages/busca/indice.json.ts` writes `/busca/indice.json` from published editions only: per item, its title with each dose marked, its source, its category, its section number and the sorted unique words of the rest. `make site-check` compares it with the edition pages of the build.
- **Matching.** `src/lib/busca.ts`, pure and tested under Node: every query word must start a word of the item, in the singular or the plural, without accents. A number, decimals included, and a single letter must be whole; a lone last letter that matches nothing lists, under its own line, the words it starts (`buscarComeco`). Gender matches for long words and for a listed set of short ones, and the dose mark is dropped from the query. Items with more query words in the title come first, then the newest.
- **Popup.** `src/components/Busca.astro` and `src/lib/busca-caixa.ts`. The index is fetched once, on the first search. What is typed goes into no request, address or storage, and edition text only becomes text nodes. The calculator pages get the icon without the popup or its script: their policy allows no connection, so the icon links to `/busca/`. The 404 page does the same, because under `/calculadoras/` it is sent with that policy (PDL-229).

The settings are in `src/config/search.json`.

## Calculators (phase 5 on, after gate G3)

Each calculator is a definition in `src/calc/<id>/` with a `cases.json`, rendered by the `<Calculator>` component. The only other JavaScript in the browser is the theme switch, `public/tema.js`, on every page (PDL-173), the search popup on every page but the calculators' and the 404 page ("Search" above), and the share icons of each item, `public/compartilhar.js`, on published editions (PDL-162; `src/markdown/share-buttons.ts` writes them into the body).

A calculator is three files and no engine change (PDL-53): `src/calc/<id>/definition.ts` (a `defineCalculator` call), `src/calc/<id>/cases.json` (a `CaseFile`) and its page under `src/pages/calculadoras/`. There is no central list. The contract (`src/calc/contract.ts`) requires a unit from the closed catalog in `src/calc/units.ts` on every field, output and step, plus hard limits and a plausible range on every field. A definition may also list `choices`, such as the formula (PDL-172), apart from the numeric `fields`; one without an `initial` option starts unselected (PDL-69). A field may exist only under one option (`when`), and a date is a number whose unit is `data` (`src/calc/dates.ts`, PDL-67). An optional `refuse` gets the values and the choices and refuses values that do not go together, on one field or on several (PDL-68). `defineCalculator` refuses at import what the types cannot express: ranges, ids, decimals and references. A `compute` whose result can fall on a shown half passes it through `exact` (`src/calc/exact.ts`, PDL-213), which drops floating-point error. The runtime (`src/calc/runtime.ts`) is DOM-free and takes numbers. It returns one of these outcomes:

- `suspended`: the calculator is suspended, and `compute` never runs.
- `invalid`: a field is missing or outside its hard limits, a choice has no valid option, or `refuse` refused the values.
- `confirm`: a field is implausible and not yet confirmed.
- `failed`: `compute` threw or returned a non-finite value.
- `result`: the full result. It is the only outcome that carries values.

It formats with the decimal comma and never groups thousands. `make island-size` (CI `build` job) bundles each island (the DOM layer, the runtime and one definition) with Vite and fails above 30 000 bytes of gzip (`src/config/calculators.json`). The case runner (`tests/calc-cases.test.mjs`, PDL-55, in `make test`) fails a calculator without a valid `cases.json` or with an option that no case covers, and turns each case into a test that runs through `evaluate()` and names its source.

The `<Calculator>` component (`src/components/Calculator.astro`, PDL-54) renders the form from the definition at build time: label, unit, field, error slot, the confirmation box and the result region. It has no script of its own. The page adds a module script that imports the definition module and calls `mountCalculator` (`src/calc/mount.ts`). That DOM layer parses each field (`src/calc/parse.ts`: `12,5` and `12.5` alike, `3.450` refused as ambiguous, a comma always decimal), hands the numbers to `evaluate()` and shows its outcome. The fields stay disabled until it mounts, and inputs have no `name`. `astro.config.mjs` never inlines a script, so a calculator page only loads its own `/_astro/*.js` and the theme script, and works under `script-src 'self'`. `make calc-browser` (CI `build` job) drives the fixture pages that only `--mode fixtures` builds (`tests/fixtures/calc/pagina/`) in Chromium, with the keyboard only, axe and that policy. It also drives the production calculator pages from `dist/` (PDL-61) and the theme switch on every kind of page, the items' share icons (PDL-162), the category filter under forced colours (PDL-186) and the edition list with a long word in a title (PDL-183), and checks that every other page loads the theme script alone (PDL-173).

A calculator page uses the template `src/layouts/CalculatorPage.astro` (PDL-56): the switcher between calculators (`CalculadorasNav.astro`), the title, the form, one small "Não validada clinicamente" line, then Como usar, Fórmula, Exemplo, Limitações and Referências as static `<details>`, closed by default. The page writes the first, second and fourth sections (required slots); the example is one case of its `cases.json` and the references come from the definition and the cases (`src/calc/page.ts`), so the page holds no hand-typed number. The result region shows the outputs large and keeps the values used and the math in a closed `<details>`. The template never opts in to indexing, so calculator pages stay `noindex`. `tests/check_fixture_site.py` checks the template on the demo fixture page.

| Aspect | Rule |
| --- | --- |
| Inputs | Unit always visible, no silent conversion; decimal comma accepted; an ambiguous separator ("3.450") is an error; age by date of birth or with an explicit unit; drug concentration never prefilled |
| Hard limit | Blocks the result (weight of 0 or above 150 kg, age outside the table) |
| Plausibility | Warns and asks for confirmation (weight-for-age z-score beyond ±5) |
| Output | Step-by-step math and documented rounding; each value echoed with its unit; invalid input yields no partial result |
| Verification | `cases.json` with cases from a published source and the reference noted; comparison with the WHO `anthro` package on about a thousand random cases |
| Notice | "Não validada clinicamente" (not clinically validated), once on every calculator page, until the clinical review (PDL-83) |
| Suspension | `status: suspensa` disables the form and shows a notice |
| Privacy | The math runs in the browser; no network request, nothing in the URL or in local storage; `connect-src 'none'` on calculator pages (F5-05) |

Drug calculators come only in phase 9, and so does the generic weight-based dose calculator (F6-02). The full catalog is in [`docs/history/project-genesis.md`](../history/project-genesis.md).

## Budgets

| Area | Rule |
| --- | --- |
| Privacy | No personal data collected: no sign-up, form, comment or e-mail; no analytics for now |
| Accessibility | WCAG 2.2 AA: 4.5:1 contrast, keyboard use, 44 px touch targets. In the calculators: labels, errors via `aria-describedby`, result in `aria-live` and `inputmode="decimal"` |
| Performance | A few small scripts of the site's own (ADR-0008), checked by the page walker (F1-03) and a `script-src 'self'` policy; 30 kB gzip per calculator island and for the search script; system fonts; from phase 5, Lighthouse CI blocks merge below 95, except for the SEO category (F3-04) |
| Cost | The Claude API, up to US$30 a month for every run, split between scheduled runs, development and eval runs and a reserve (ADR-004), and the domain, about R$40 a year (ADR-006). Any other cost needs an ADR |
