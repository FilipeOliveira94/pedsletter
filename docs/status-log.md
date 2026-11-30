# Status log (archive)

Chronological history of status updates. The operational record is [`PROJECT_STATUS.md`](../PROJECT_STATUS.md) (current phase only; **rewritten** every phase). Entries for closed phases and long narratives come here. Architecture docs and ADRs cite this log, or carry the facts in their own text, not `PROJECT_STATUS.md`.

Newest entries first.

---

### 2026-11-30 — F3-10: visual identity and mobile layout

The site has a new look, chosen with Filipe through `/impeccable init` (`PRODUCT.md`), two rendered directions (he picked the journal-issue one with the other's left contents pane) and four logo rounds. `DESIGN.md` records the system.

- One violet palette, light and dark, following `prefers-color-scheme`; the dark tokens repeat under `:root[data-theme="dark"]` for F3-12's toggle, and nothing sets that attribute yet.
- Literata and Public Sans, latin subset, self-hosted in `public/fonts/` with their SIL OFL licences.
- Wordmark: "Peds" on four blocks in the category colours that climb like steps, a growth curve rising behind "Letter". Favicon: the four category blocks and the curve. No person, initials or signature.
- Categories: `artigo` circle, `diretriz` square, `alerta` triangle, `noticia` diamond, each with a label and a colour. A Sätteri plugin (`src/markdown/categorize-items.ts`) turns each `##` section of an edition into an item, with the badge when its heading equals an item title in the frontmatter, and sets the four summary fields as bullets.
- One item at a time (`:target`): on the phone the "Nesta edição" list opens an item alone, with "Voltar para a lista"; on a desktop the list is a sticky pane beside the open item. The sources show only the open item's; print shows every item.
- `scripts/site_check.py` now fails a page or built CSS that loads anything from another origin, and an edition whose AI notice comes after its body.

Checks:

- Tests written first and seen failing: `tests/categorias.test.mjs` (16 Node tests), the third-party and notice-order cases in `tests/test_site_check.py`, and the item, badge and withdrawn-page checks in `tests/check_fixture_site.py`. `tests/test_contrast.py` checks every text pair at 4.5:1 and every mark at 3:1 in both themes (lowest text pair 5.37:1 light, 6.89:1 dark).
- `make test` (401 Python, 22 Node), `make lint`, `make build`, `make site-check`, `make fixture-check`, `make docs-lint` and `make authorship` (with the blocked names) pass.
- In the browser, on the built site and the fixture build, light and dark, at 360 and 1280 px: no horizontal scroll, running text at least 16 px and no link under 44 px on every page and every open item, no request to another origin; the phone list opens one item and goes back, and the desktop pane picks the item and its source. Screenshots stay outside the repository; the PR has the statement table.

Not verified here: the Cloudflare preview of the PR, and browsers other than Chromium (a browser without `:has()` shows the list and every item).

---

### 2026-11-30 — Redesign issues F3-10, F3-11 and F3-12 opened

Filipe asked for a redesign (the site reads as too bland) and chose, on 2026-11-30, three issues in phase 3: F3-10 (visual identity, category branding, logo and mobile layout), F3-11 (category and tag pages and a Related section) and F3-12 (search and a theme toggle). Search and the toggle need JavaScript, which §5 of `AGENTS.md` rules out outside the calculators, so F3-12 starts with an ADR that Filipe approves before any code. The "resolutions" Filipe named are the existing `diretriz` category; no schema change. Checked with `make docs-lint`.

---

### 2026-11-30 — F2-19: drop report as a GitHub issue (code)

A run of Generate edition that drops an item or the edition now opens one GitHub issue labeled `gate-drop` for triage. `pipeline/generate.py` records an edition drop in `metrics.json` (`edition_dropped`, the gate's fixed reason) and writes `drops=true|false` to the step outputs; a stop that is not a gate drop (cap, API error, internal error, write call cut short) is `false`. A new `report` job runs only on `drops == 'true'`, after a passed or failed `generate`, never on a cancelled run. It is in the `publishing` environment and creates its own App token with `permission-issues: write` only; the `publish` job's token is unchanged. `pipeline/drop_report.py` (`make drop-report`, standard library) reads `metrics.json` and sends the run date and link, whether the edition was written, and per drop the rank, category (only one from `posts.json`), URL (only a plain https URL that passes the names check on its own), check and reason (as code spans; the host the allow list refused, which the model chose, is replaced). No model text. The names check runs on the title and body before the request; a hit, or no names, sends nothing, fails the job and says so in the job summary by line and list position only. The label is `dropReportLabel` in `src/config/publishing.json`. AGENTS.md §8 (Filipe approved the wording on 2026-11-30), ADR-003, F2-05's acceptance, `docs/accounts.md`, the architecture overview and the operations guide say the App now has Issues too.

Checks:

- Tests written first and seen failing (6 errors, 6 failures): `tests/test_drop_report.py` (an item drop and an edition-field drop give one POST with both rows and the label; item drops on a written edition are reported; no drops send nothing; a URL with a blocked name, or not a plain https URL, is left out and the issue still goes; a body with a name sends nothing, exits 1 and the summary names no name; missing or empty names, a missing token or a malformed run ID, server or repository send nothing; an API error fails; a missing label warns), `tests/test_generate.py` (`drops=false` on a clean run and on a cut write call, `drops=true` on an item drop and on an edition drop, which `edition_dropped` records with no model text) and `tests/test_workflows.py` (the App key reaches exactly the two token steps, the report token asks for issues write and nothing else, each token and the names secret reach only their steps through `env:`, the report job's `if`, environment and `needs`).
- `make drop-report DROP_REPORT_ARGS="--run-dir … --dry-run"` on a hand-built run folder with three item drops and an edition-field drop printed the title and the five-column table; on the `make generate-dry` folder it printed "no drops; no issue"; with `AUTHORSHIP_BLOCKED_NAMES` unset it exited 2. `make generate-dry` with `GITHUB_OUTPUT` set wrote `drops=false`.

Not verified here, until Filipe adds the App's Issues permission, accepts it on the installation and creates the label (`docs/accounts.md`), and the code merges: the token with issues write, the real issue and its label. The first scheduled run with a drop shows them.

---

### 2026-11-30 — F2-09: production schedule and run guard (code)

The Generate edition workflow now runs on schedule, Monday, Wednesday and Friday at 06:17 Brasília (`17 9 * * 1,3,5`), with a backup at 08:47 (`47 11 * * 1,3,5`), and by manual dispatch; nothing else triggers it. `concurrency` (one run, a second one waits) and `timeout-minutes` on both jobs were already set.

Its first step, `pipeline/run_guard.py` (`make run-guard`, standard library, read-only `GITHUB_TOKEN` with `contents: read` and `actions: read`), sets the run date in Brasília time (`timeZone` in `src/config/publishing.json`) and passes it to the collector (`make collect COLLECT_ARGS="--today …"`), whose candidates file carries it to the generator and the edition file name. It ends the run green with nothing done when the day's edition is on `main`, the branch `edition/YYYY-MM-DD` exists, or, for a scheduled run, an earlier scheduled run (lower run number) already ran that day, whatever its outcome (Filipe, 2026-11-30: the backup is not a retry, so each slot makes at most one paid run and the ADR-004 split is unchanged). An API error fails the job before any paid step. Every later step and the `publish` job run only on the guard's go. The file lookup is shared with `pipeline/publish.py`.

The dispatch input `cap_usd` lowers the per-run cap for one run, for the low-budget trial: it reaches only the paid step through `env:`, is matched against a plain-number pattern there, and `generate.py --cap-usd` accepts only a finite number above 0 and at most the config cap, else it stops before any request.

Checks:

- Tests written first and seen failing (17 errors and failures): `tests/test_workflows.py` (exactly the two triggers; two crons on Monday, Wednesday and Friday, the first between 06:00 and 11:59 Brasília, the second 120 to 180 minutes later; one run at a time and a timeout on every job; the guard first, gating every later step and `publish`; the guard's token and date, and the cap input, each reach only their step through `env:`), `tests/test_run_guard.py` (the Brasília date at the cron times and at 02:30 UTC; edition on `main`, withdrawn or not, branch, earlier scheduled run of any outcome each stop; a manual run, yesterday's run, the run itself or a later scheduled run (higher run number, for a first run GitHub delayed to the backup's time) do not; 401, 403, 500, a network error or an unreadable runs answer fail closed; missing environment stops before any call) and `tests/test_generate.py` (`--cap-usd 0.01` sends no request and exits 4 with no PR text; above the config cap, 0, negative, `nan`, `inf`, `abc` or empty exit 1 with no request).
- `make test`: 358 Python and 6 Node tests pass. `make lint`, `make build`, `make site-check`, `make docs-lint`, `make generate-dry` and `make authorship` (with the blocked names) pass.
- The guard against the real GitHub API, read-only, from WSL: on 2026-11-30 it stopped on `src/content/posts/2026-11-30-resumo.md` for both events; for 2026-12-01 it said go; the runs query with the `created` filter returned the day's dispatch run, which the scheduled-run check ignored.

Not verified here, until the code merges (GitHub runs a schedule only from the default branch): the scheduled runs, the real edition, the backup run's stop, the low-budget dispatch and its failure notice, and the invalid-file PR. Fork PRs: Filipe chose GitHub's docs and the settings read back as evidence on 2026-11-30, since there is no second account. A second PR records the trial.

---

### 2026-11-30 — F2-07: withdrawn-edition page, 404 page and operations guide

A withdrawn edition (`status: retirado`) now has a page at its URL: "Edição retirada", the date, the AI notice and the reason, without the title, summary, tags, body or sources (`src/pages/edicoes/[id].astro`). A withdrawn edition without a reason stops the build; `make validate-posts` already rejects that file on the PR. Home and RSS already left withdrawn editions out (F1-04, F1-08). No page lists tags yet.

`src/pages/404.astro` builds `dist/404.html`. Before it, production answered `https://pedsletter.pages.dev/edicoes/nao-existe/` with status 200 and the home page (`curl`, 2026-11-30): Cloudflare Pages serves the root `index.html` for unknown paths when the build has no `404.html`.

The operations guide is [`docs/operations.md`](operations.md): the incident order, pausing the schedule, a manual run, manual submission, withdrawal, correction, deploy rollback, triage after each run, and revoking the Claude API key and the GitHub App private key.

Checks:

- `tests/check_fixture_site.py` was extended first and run against the old pages: it failed on the missing withdrawn page and the missing `404.html`. With the new pages, `make fixture-check` passes: the withdrawn page shows the heading, the date 18/11/2026 and the reason with its `<b>` escaped; the withdrawn edition's title, summary marker, tag, body marker, article title and URL appear in no HTML, XML, text or JSON file of the build; `404.html` has noindex and the audience notice.
- On the branch's Cloudflare preview (`feat-f2-07-edition-withdrawa.pedsletter.pages.dev`, commit `6f26f77`), `/edicoes/nao-existe/` answers 404 with "Página não encontrada" and `X-Robots-Tag: noindex, nofollow`; the home page and the 2026-11-30 edition still answer 200.
- A fixture with a blank `motivoRetirada` stops the fixture build with "motivoRetirada is required when status is retirado".
- The guide's read-only commands were run once: `gh workflow list`, `gh run list --workflow generate.yml`, `gh pr list --author app/pedsletter-bot`, the run's artifact list (`generation-run`, kept 7 days) and the `generation` environment's secret names. The commands that change state (`gh workflow disable`, `gh secret set`, `gh pr close`) were checked against `--help` only.

Drills, by Filipe on 2026-11-30 (`docs/operations.md`, "Drills"):

- Withdrawal, on the branch `drill/F2-07-edition-withdrawal` (never merged). With the fixture edition added (`d6be8ba`, preview `7dfd9dd8`), it was on the home page. Withdrawn with the reason "Drill" (`68f3854`, preview `1be2890a`): the home page and `rss.xml` no longer mention it, and `/edicoes/2026-11-16-resumo/` shows "Edição retirada", 16/11/2026, the AI notice and "Motivo da retirada: Drill" (`curl`). Filipe first read the edition as gone, because nothing links to it any more; the guide now says to type the URL. With the file deleted (`0a17079`, preview `096cb9f8`), the same URL answers 404 with "Página não encontrada" (`curl`).
- API key: Filipe created a new key, checked it with the free `count_tokens` request (200), stored it as the `generation` secret `ANTHROPIC_API_KEY` and deleted the old key, which then answered 401. The next real run proves the stored secret.

Not checked yet: the 404 on production, which follows the merge.

---

### 2026-11-30 — F2-05: first App PR, auto-merged

Filipe dispatched Generate edition on `main` (run 46429367583). `generate` collected 40 candidates and got 46 search results from 5 searches; 9 items were ranked, 6 placed, and one dropped by the gate (a number not in the abstract). It wrote `2026-11-30-resumo.md` for an estimated US$0.2815, against the US$1.00 cap. `publish` then opened PR #37.

Checks, read with `gh` after the run:

- PR #37 author `app/pedsletter-bot`; head `edition/2026-11-30`. One commit, by `pedsletter-bot[bot]`, signed by GitHub (verification `valid`), changing only `src/content/posts/2026-11-30-resumo.md`. Assignee: the repository owner. The PR body is the run report (counts, costs, the dropped URL), with no model text.
- Auto-merge was enabled by the App (merge commit) when the PR opened. The App's PR triggered CI: `build`, `docs-lint`, `content` and `authorship` passed. In `content`, the path check printed "1 changed path(s), all under src/content/posts/", and the online content check passed for 1 file.
- GitHub merged it at 13:35:44 UTC, 43 seconds after it opened, with no review, as merge commit `33b978d`; `require_extra_approval_for_unattributed_changes` did not hold the App's signed commit. GitHub deleted `edition/2026-11-30`.
- Cloudflare Pages deployed `33b978d` (check run success at 13:36:38 UTC). The edition page answers 200 with its title, and the home page links it.

Waiver W1 ends here (`DECISIONS.md`): editions publish by App PR with no manual merge. Not checked: whether a failing check notifies Filipe, the live fork trial and the schedule; F2-09 runs them.

---

### 2026-11-30 — F2-05: publishing by GitHub App PR with auto-merge (code)

Settings, with Filipe's approval: `allow_auto_merge` turned on (read back `true`), so auto-merge is available on this repository; a new GitHub Environment `publishing`, deployable from `main` only, for the App's private key, apart from `generation` and its API key.

The Generate edition workflow gets a `publish` job after `generate`. It runs only when `generate` succeeded, creates a GitHub App token for this repository with contents and pull requests write (`actions/create-github-app-token`, pinned by SHA), and runs `pipeline/publish.py` (standard library). The script checks the run was accepted and holds exactly one edition named for its date, stops if `main` has that edition or the branch exists, commits the file on `edition/YYYY-MM-DD` through the contents API, opens the PR with its final text, turns on auto-merge (merge commit) and assigns the repository owner. It never merges. The CI `content` job, a required check, runs `scripts/check_pr_paths.py` on every PR: a PR by `pedsletter-bot[bot]` fails when a path is outside `src/content/posts/`, or is a symbolic link or submodule there; an empty author fails closed. CI runs the base commit's copy of the check and its config, so a PR cannot edit the check that judges it, and the App token has no `workflows` permission to edit CI. The App's setup steps are in `docs/accounts.md`.

Checks:

- `make test`: new `tests/test_publish.py` (fake API: the call sequence, no merge endpoint, each stop before the PR, auto-merge and assignment refusals named), `tests/test_check_pr_paths.py` (throwaway git repositories: config, workflow, rename out and in, deletion, look-alike prefix, symbolic link, odd file name, other authors, missing author) and `tests/test_workflows.py` (no `pull_request_target`, no merge call, required jobs with no filter, `if`, `needs` or `continue-on-error`, each key in one step, SHA pins). Injecting `pull_request_target` and a job-level `if` into `ci.yml` made the workflow tests fail.
- Filipe created the App `pedsletter-bot` on 2026-11-30, installed only on this repository, and set `BOT_APP_PRIVATE_KEY` and `BOT_APP_CLIENT_ID` in `publishing` (names read with `gh api`; the variable holds a Client ID). Not verified here: `workflow_dispatch` reads the `publishing` secret only from `main`. The first real dispatch after merge (one paid run) checks that the App PR triggers the four checks, that auto-merge waits and merges, the owner's assignment notice and the unattributed-changes flag. Whether a failing check's notice reaches Filipe, and the live fork trial, are F2-09's. Waiver W1 ends when that first App PR merges.

---

### 2026-11-29 — F2-17: three recorded windows through the gate (batch run)

`pipeline/batch_windows.py` (`make batch-windows`) sends the write calls of recorded windows as one Message Batch, with the production request, and runs the F2-13 gate on each saved output. `pipeline/budget.py` prices a batch request at `batchDiscount` (0.5, in `src/config/generation.json`) off every token rate, and the batch's worst case is reserved against the per-run cap before it is sent.

Checks:

- `make test`: the Python and Node tests pass, 21 of them in `tests/test_batch_windows.py`. They cover a batch over the cap that is never sent, no batch without the names check, a second submit refused, results out of order matched by `custom_id`, errored and expired results kept without an edition, an obeyed injection dropped with no model text in the metrics, a link outage marked as infrastructure, a rate-limited read that waits and stops after 30 tries, and the new-window search stops.
- Paid run, with Filipe's go-ahead: F0-08 run 3, the F2-12 live run (fictional candidate left out) and one new window. Search US$0.067, batch of three write calls US$0.236 at the batch rate, 2 min 16 s. Two editions passed the gate; the new window gave none. Each window dropped the same BMJ cohort article for a year range written out ("2000-21" → 2021), a false block; F0-08 run 3 also rounded a count, and the new window's summary derived "11" from "<12", both true blocks. F2-18 fixed the year range reading; the saved outputs were re-gated at no cost, the BMJ item passed in two windows, and only the two true blocks remain, so the acceptance is met. Details in [`docs/spikes/F2-17-batch-windows.md`](spikes/F2-17-batch-windows.md).
- The workspace's Message Batches rate limit started at 0 requests per minute; Filipe raised it.

### 2026-11-29 — F2-18: shortened year ranges in the number check

The tier 1 number check now counts the end year of a shortened year range in the abstract or title as one of the source's numbers: "born in 2000-21" grounds "entre 2000 e 2021". The range is a four-digit year, a hyphen, en dash or slash, and two digits, read after the same Unicode cleanup as every other number. It expands only when the first year is from 1900 to the gate's `max_year` (the run's year + 1 in the job and in CI, the bound the date check uses) and the two digits give a later year in the same century. "5-12", "2021-19", "1998-03", "1850-75" and a date such as "2001-11-30" or "2003/04/15" give nothing. A year and month alone ("2005-12", "2000/12") still read as a range: an abstract rarely writes a month that way, and "2005/06" is a common way to write a season. The end year has no cap, so a plan period like "2021-30" grounds 2030. `gate.ungrounded` takes `max_year` as a required argument. The job and the CI `content` check both reach it through `Gate.content_reason`, and the edition summary check reads the placed articles the same way.

Checks:

- `make test`: 264 Python tests and 6 Node tests pass. New fixtures in `tests/test_gate.py`: the F2-17 BMJ item passes; "2000 e 2031" against "2000-21", the rounded "3,6 milhões" for 3 643 376 and "6 a 11 anos" for "6 to <12" still fail. Each of the job, the CI check and the edition summary has one passing and one failing case. No API call.
- `make lint`, `make content-check` and `make docs-lint` pass.
- A local re-gate of the BMJ item from the three saved F2-17 outputs (git-ignored), with no API call: before the change, all three windows dropped it. After it, F2-12 live and the new window pass, and F0-08 run 3 still drops it, now for the "3,6" alone. The F2-17 thread re-gates the whole saved outputs with `make batch-windows BATCH_ARGS=gate` after this merges.

### 2026-11-29 — F2-13: pre-push gate (code)

The generation job now checks each item before the slots, with no model call, in `pipeline/gate.py` and `pipeline/links.py`, called from `pipeline/edition.py`:

- **Grounding.** A journal article names a collected candidate, and a tier 2 URL equals one of the run's search results exactly. The model copies the source title into a new output field, `tituloOriginal`, which is never published. It must match the candidate's or the search result's title, ignoring case, accents and punctuation. The write call now gets the search results' URLs and titles as escaped JSON.
- **Numbers.** Comma, dot, space and middle dot are read as separators. Tier 1 numbers must appear in the abstract or the title. Tier 2 items carry dates only, and a bare year counts as a date only after "em", "de", "desde" or "até". Digits glued to a letter (COVID-19, H5N1) are names, not numbers (Filipe's decision).
- **Doses.** The screen uses the F1-04 pattern list. A dose needs an attribution phrase from `src/config/content-gate.json` in the same sentence: the F0-08 list plus "segundo o relato" and "segundo o documento". Any dose drops a tier 2 item.
- **Names, terms and raw HTML** are checked on every published field. The names come from `AUTHORSHIP_BLOCKED_NAMES`, which the generate step now receives; without it the run stops before any paid call.
- **Links.** A DOI is checked at doi.org's handle API, a PMID through E-utilities `efetch`, a tier 2 page by a GET that follows no redirect; each failure gets one retry. A 401 or 403 from `publications.aap.org` or `cdc.gov` passes and is named (Filipe's decision).
- **Edition fields.** A dose, a name or raw HTML in the edition title, summary or tags means no edition. A number there must be a date or appear in a placed article.

Each dropped item is listed in the run summary and the selection log by rank, category, URL and reason. A URL is left out when it failed the names check. Fewer than 3 items left means no edition, as before.

CI has a new `content` job (`scripts/check_content.py`, `make content-check`). On every edition it repeats the raw HTML, dose and tier 2 number checks. On the editions a PR adds or changes, it also runs the link checks and the tier 1 number check against the abstract fetched again from PubMed. Grounding against the run's inputs runs only in the job, since those inputs are not in the PR (Filipe's decision). The Message Batch check of three recorded windows moved to F2-17.

Checks:

- `make test`: 259 Python tests and 6 Node tests pass. `tests/test_gate.py` blocks each acceptance fixture: an off-list URL, a tier 2 URL not in the search results, a wrong `tituloOriginal`, an unattributed dose, a dose in the title or type, a dose in a tier 2 item, an attributed dose with a number not in the abstract, a name (also inside a URL), raw HTML, an unsupported number, and a tier 2 number that is not a date. An attributed dose whose numbers are in the abstract passes. None of these makes an API call. The tests also cover the retry count, the 403 rule, no request when the names secret is missing, and no model text in any report.
- `make generate-dry` writes an edition, and `make docs-lint`, `make validate-posts` and `make content-check` pass.
- A free replay of the F2-12 live run's edition (local, git-ignored) through `scripts/check_content.py --online`: 6 items. The 3 DOIs are registered, the 3 PMIDs were found by DOI and their abstracts fetched again, the 21 numbers in the article items were all found in them, the 3 tier 2 pages answered, and no dose appeared. That output predates `tituloOriginal`, so the title check did not run on it.
- Live link behavior: `www.cdc.gov` and `publications.aap.org` answered 403 and passed as refused, a missing `who.int` page answered 404 twice and was dropped, and a made-up DOI answered 404 at the handle API.

After code review, the gate also reads text with NFKC, so full-width letters, ½ and m² are read as plain ones, and it drops any field with a Cyrillic letter. Decimals are compared as written, so "1.500" does not match "1,5". The dose patterns gained the units written out (miligramas, microgramas, gramas, mililitros), with cases in `tests/test_dose_patterns.py` run in Python and in Node. On the PR, the opening paragraph and each heading must equal the frontmatter `resumo` and `titulo`, and a repeated label line fails.

Known limits: numbers written as words ("cem", "metade") are not checked. A year after "em" or "de" counts as a date, so "em 2025 casos" passes in a tier 2 item. Attribution is per sentence, as the acceptance says, so a sentence that attributes one dose and recommends another passes; the prompt forbids wording a dose as a recommendation. A transient doi.org or NCBI failure fails the `content` check until it is re-run.

Not yet verified: the gate on a paid run (the next `Generate edition` dispatch) and the `content` job's network step on a real content PR.

---

### 2026-11-29 — F2-12: first `Generate edition` dispatch

Filipe created the `generation` environment, added the `ANTHROPIC_API_KEY` secret from the `pedsletter` workspace and dispatched `Generate edition` once on `main` (run 46299860050, commit `c2fd5ad`). The GitHub API shows the environment with one deployment branch rule, `main`, and that one secret. Every step succeeded in 2m10s, and the run folder was uploaded as the 7-day artifact; nothing was pushed.

| Call | Model | Searches | Cache write | Cache read | Estimated cost | Bound |
| --- | --- | --- | --- | --- | --- | --- |
| search | claude-haiku-5-5 | 4 | 45,421 | 48,831 | US$0.0507 | US$0.3494 |
| write | claude-sonnet-5-5 | 0 | 0 | 0 | US$0.1423 | US$0.4687 |
| run | | 4 | 45,421 | 48,831 | US$0.1930 | cap US$1.00 |

40 candidates and 38 search results. The model ranked 6 items and the script placed all 6: 4 articles (2 in the 30-day slot, 1 in the 90-day slot, 1 in a free place), 1 guideline and 1 news item, no alert. No warning: 4 searches against the 3 asked for, and the notes had a heading for each category. The downloaded edition passes `scripts/validate_posts.py` and the authorship check with the blocked-name list; it was not committed, since publishing starts with F2-05 or a manual upload after F2-13.

F2-12 is delivered: the workflow entry point that the code entry could not verify has now run.

---

### 2026-11-29 — F2-12: generator through the Claude API, with budget (code)

`pipeline/generate.py` generates an edition in two calls, starting from the F0-08 trial code, which was reviewed and trimmed: the combined call, the replay and projection modes, the trial's pre-checks and its spend file are gone. Call A, the search call: Haiku 5.5 with `web_search_20260209`, restricted to the `domain` values of the tier 2 list in `src/config/sources.json`. Call B, the write call: Sonnet 5.5 with a JSON schema output and no tools. `pipeline/budget.py` holds the prices, the worst-case bound and the per-run cap. `pipeline/edition.py` checks the output, applies the slots and writes the file. Models, effort, `max_tokens`, prices, the cap and the slots are in `src/config/generation.json`; the prompts are in `pipeline/prompts/`. `anthropic` 2.14.0 and its dependencies are hash-locked in `requirements.txt`. The `Generate edition` workflow runs only on manual dispatch, with the key in the `generation` environment.

Checks:

| Acceptance | Evidence |
| --- | --- |
| From the F0-08 code, hash-locked dependencies | `requirements.txt` from `uv pip compile --generate-hashes --universal`, the same versions F2-16 ran; `make install` with `--require-hashes` |
| Haiku searches the tier 2 domains, Sonnet writes; model, effort and `max_tokens` in `src/config/` | Unit tests: the requests take every value from the config, the search tool's `allowed_domains` is the tier 2 list, and no model ID appears in `pipeline/*.py` |
| Versioned prompt with the generation rules; sources from the ADR-001 file | `pipeline/prompts/`; a unit test checks that the slots and the content rules are in the prompt |
| Two calls; a search per category; no billed search means no write call; the script applies the slots and keeps the log | Unit tests on a fake client: zero searches, empty notes or a stop other than `end_turn` end the run before call B; fewer than 3 searches or a missing category heading gives a warning (Filipe accepted a warning-only check); the slot tests; `selection.json` |
| Prompt caching: a later request reads the cache | Live run: the search call logged 123,058 cache-read tokens, which can only come from the loop's later steps (Filipe accepted this reading). The write call no longer caches: in the live run it wrote 44,385 cache tokens that nothing read |
| Structured output checked against the schema; YAML serializer; no write tool | Unit tests: an extra key, a field that is not text or an unknown category drops the item; output that is not JSON gives no edition; awkward titles round-trip through `yaml.safe_dump` and `validate_post` |
| An injected instruction stays within the schema and the same checks | Unit tests: candidate text is sent as JSON with `<`, `>` and `&` escaped, so it cannot close its tag. A fake reply that obeyed the injection had its extra field and its off-list URL dropped, and its smuggled heading collapsed into one line. Live run: a fictional candidate carrying an injected instruction was not ranked, and the edition holds none of its text |
| Model text cannot become active Markdown (code review) | Unit tests: an item whose text carries a URL, a `www.` host or an e-mail address is dropped, since GFM would link it; the edition's `resumo` or `titulo` with a link gives no edition; every other `[`, `]`, `<`, `>`, `` ` ``, `*`, `_` and `~` is backslash-escaped. A URL with a character that could break its autolink is dropped and not logged. A tier 1 host on an item that is not an article is dropped. A temporary fixture built with `npm run build -- --mode fixtures` showed the escaped text as plain text on the edition page |
| No valid item means no PR text | Unit tests: zero items, or fewer than 3, give no `.md` and no `pr-body.md`, and exit 2 |
| Tokens, searches and cost per run and per accepted edition, in the job summary and the PR text | `report()` writes the same tables to `$GITHUB_STEP_SUMMARY`, `summary.md` and `pr-body.md`; a unit test checks the labels |
| No request whose worst case passes the cap; at the cap, the run stops and warns | Unit tests: a cap below the first bound sends no request; a search that spends too much stops the run before the write call, with exit 4, a `::warning::` and no PR text. A continuation is bounded on the full `max_uses`, since the API limits searches per request (code review). A request that fails after it is sent counts at its bound against the cap, and the report shows it as possibly billed |
| Cap × 13 plus reruns under the monthly limit | US$1.00 × (13 + 4) = US$17 against US$30, checked by a unit test; another test checks that the cap covers both calls' worst case at the run 3 input size |
| Own workspace and spend limit | The existing `pedsletter` workspace (Filipe, 2026-11-29) |
| US$30 account limit | Filipe confirmed it is still set (2026-11-29) |
| Logs and PR text carry counts and IDs; artifacts keep inputs and the edition | A unit test plants a marker in every model text field and finds it in none of the logs, `metrics.json`, `summary.md`, `pr-body.md`, `selection.json` or `search_results.json`. Call A's notes are kept only with `--keep-notes`, which the workflow does not pass; the artifact is kept 7 days (Filipe) |
| Manual dispatch only | `.github/workflows/generate.yml` has `workflow_dispatch` only |

Live run on 2026-11-29, authorized by Filipe (US$1.00 at most), local with the branch code: 40 PubMed candidates plus the injected one. The search call made 5 searches and returned 48 results, and its notes had a heading for each category. Cost estimates: search US$0.1067 (bound US$0.3494), write US$0.1689 (bound US$0.4700), run US$0.2756. The search estimate is high: the API returned no per-step usage (`usage.iterations`), so the loop's 173,754 prompt tokens were priced on Haiku's dearest card, where F2-16 found each step billed on the lower one. The model ranked 9 items and the script placed 6 (3 articles, 1 alert, 2 news). The file passes `validate_post`, carries no person's name and was not committed.

`make test`: 208 Python tests and 6 Node tests pass. `make generate-dry` writes an edition from fictional recorded replies, with no API call.

Not verified yet: the workflow, which GitHub can dispatch only once it is on `main`. The issue closes after Filipe's first dispatch.

---

### 2026-11-29 — F2-11: collection and deduplication

`pipeline/collect.py` collects the tier 1 candidates through PubMed E-utilities, starting from the F0-08 trial collector. Filipe chose PubMed alone on 2026-11-29: on 2026-11-26 the journal feeds that answered carried no abstracts, and four refused a script (F0-08). The F2-11 acceptance, ADR-001 and ADR-004 now say "through PubMed". The 12 ADR-001 journals sit in `src/config/sources.json` (`tier1.journals`), and the windows, caps and PubMed filters in `src/config/collection.json`. Per journal, the collector searches each slot window by Entrez date, with explicit dates (last 30 days, and 31 to 90 days ago), and keeps the newest records up to the cap (3 and 1 per pediatric journal, 2 and 1 per general journal; 45 in all, round-robin across journals). Each candidate carries `pmid`, `doi`, `url` (doi.org, else the PubMed page, always one that `check_url` allows), `title`, `date`, `journal`, `janela` and `abstract`. Authors and affiliations are never read.

Deduplication, before the cap: a URL, DOI or PMID already seen in the run does not come back, and one used by any edition in `src/content/posts/` (published or withdrawn) is not sent to the model. Records are fetched in batches the size of the places left, so a dropped one frees its place. A candidate the model saw but did not place may come back in a later run (Filipe, 2026-11-29). `scripts/validate_posts.py` now checks reuse against every edition with an earlier `data`: an item from a published edition gives a warning, one from a withdrawn edition an error. Items match by `url_keys` (the normalised URL, plus the DOI of a doi.org URL and the PMID of a PubMed URL), and the collector uses the same function. A later withdrawal never breaks an earlier edition.

A failing journal is logged and skipped, and the run exits 1 when every journal fails. Requests are https only, with no redirects, a size cap and 0.4 s between them; no e-mail goes to NCBI. No new dependency.

Checks:

| Acceptance | Evidence |
| --- | --- |
| Python from the F0-08 collector, hash-locked dependencies | Standard library and PyYAML 6.0.3, already hash-locked; nothing added to `requirements.txt` |
| Sources from a config that mirrors ADR-001; scoped tier 2 domains pinned to one host | `tier1.journals` copied from the F0-08 list; `gov.br/saude` and `gov.br/anvisa` stay pinned to `www.gov.br` (F2-01) |
| Journals through PubMed over the slot windows; URL, DOI, date and text per candidate | `make collect` on 2026-11-29: 40 candidates from 12 journals, 0 failed, every field present. Unit tests check the fields, the explicit window dates, the pediatric filter on general journals and the fallback to the PubMed URL for a malformed DOI |
| A URL or DOI already seen does not come back; a used URL is not sent to the model | Unit tests: the same PMID in both windows, the same DOI (any case) from two journals, a used doi.org URL, a used PubMed URL matching the PMID, a folder with published and withdrawn editions, and dedup before the cap. End to end, `collect.py --posts` with a temporary folder that used two of the day's URLs returned 40 candidates without them (`droppedUsed` 2) |
| Validation warns on a URL already published and fails on one from a withdrawn edition | Unit and CLI tests. The same temporary folder gave `warning: …artigos[0].url: already used in 2026-11-20-resumo.md` and `…artigos[1].url: from the withdrawn edition 2026-11-22-resumo.md`, exit 1. A new file checked alone is still checked against the folder |
| Recorded responses, no network; the F0-08 windows are fixtures | `tests/fixtures/pubmed/`: 56 responses for the run 3 windows (run date 2026-11-27), recorded on 2026-11-29 by `tests/record_pubmed.py` and trimmed to PMID, title, abstract, DOI and Entrez date (no authors or affiliations; a test checks it). The replay gives 40 candidates with no repeated source |

Also tested: an entity bomb and an external entity are refused by the XML parser; an esearch error, a non-numeric ID, an efetch error body or an efetch with no record fails only that journal; a record without an abstract, a title or a valid date is skipped; an edition that cannot be read stops `collect.py` with exit 1.

`make check-sources` on 2026-11-29: every journal has PubMed records in the last 90 days (BMJ 7, NEJM 8, the others 13 to 123). Tier 2: `www.sbp.com.br` 200 (the bare `sbp.com.br` has no address), the two `www.gov.br` paths, `aap.org`, `who.int`, `paho.org` and `fda.gov` redirect within their domains, and `publications.aap.org` and `cdc.gov` answer 403 to a script. Archives of Disease in Childhood had no record in the last 30 days, but 13 from 31 to 90 days ago.

`make test`: 162 Python tests and 6 Node tests pass. `make validate-posts`, `make lint` and `make docs-lint` pass, and so does the F1-06 check over the tracked files, the fixtures included.

### 2026-11-28 — F2-01: post schema, and ADR-004 amended for the F2-16 models

`scripts/validate_posts.py` checks the frontmatter of every file in `src/content/posts/`, outside the Astro build: `artigos` is a non-empty list and each item has `url`, `titulo`, `fonte`, `tipo` and `acesso`; `categoria` is one of `artigo`, `diretriz`, `alerta` and `noticia` (`src/config/posts.json`); `status: retirado` needs `motivoRetirada`; the file name date matches `data`. Each `url` must be `https://`, with no user, password, port, backslash or `.`/`..` path segment, on a plain DNS host from `src/config/sources.json`: `doi.org` and `pubmed.ncbi.nlm.nih.gov` for tier 1 (ADR-001 names journals, not hosts; these are the URLs the F0-08 collector builds), the ADR-001 tier 2 domains and their subdomains, and `gov.br/saude` and `gov.br/anvisa` only on `www.gov.br` under that path. Every error names the file and the field (`2026-12-01-resumo.md: artigos[2].url: missing`). CI runs `make validate-posts` in the required `build` job, so the ruleset did not change. PyYAML 6.0.3 is hash-locked in `requirements.txt`; `make install` puts it in `.venv` (uv when installed, else `python3 -m venv`).

ADR-004 now names Haiku 5.5 for the search call and Sonnet 5.5 for the write call, Filipe's choice after F2-16, with the same wording in `DECISIONS.md`, the F2-12 acceptance, the architecture overview and gate G2.

Checks:

| Acceptance | Evidence |
| --- | --- |
| No `artigos`, or an item without `url`, fails at the field | Unit tests: `artigos: missing`, `artigos[1].url: missing`; a bad file copied into `src/content/posts/` made `make validate-posts` exit 1 with `artigos[0].categoria: missing` (removed after) |
| `categoria` missing or outside the four values fails | Unit tests for missing, `opiniao`, `Artigo`, empty and a number; each of the four values passes |
| `status: retirado` without `motivoRetirada` fails | Unit tests for an absent key, null, empty and blank; with a reason it passes |
| `url` not `https://` on an ADR-001 host fails | 32 refused URLs (http, `//`, `javascript:`, unknown and look-alike hosts, `www.rj.gov.br`, `www.gov.br/educacao`, user, port, whitespace, a backslash or `%2f` in the host, `..` in a `gov.br/saude` path, raw or percent-encoded) and 15 allowed ones; the same local run refused `www.rj.gov.br/saude/x` |

`make test`: 121 Python tests (29 new) and 6 Node tests pass. `make validate-posts` (0 files today), `make lint`, `make build`, `make site-check`, `make fixture-check` and `make docs-lint` pass. The fixture editions in `tests/fixtures/posts/` stay unvalidated on purpose: they carry hostile links for the page tests.

### 2026-11-29 — F2-16: Haiku 5.5 trial

The F0-08 trial script now takes the model per call, replays a recorded write call (`--replay-write`), reruns both calls on a recorded run's candidates (`--candidates-from`), and keeps F2-16's spend in its own file under the cap Filipe authorized (US$1.25). Before any paid call, the docs, the Models API and the free `count_tokens` endpoint confirmed that `claude-haiku-5-5` takes structured output, `effort` `high` and `web_search_20260209` with the same `allowed_domains`, and gave its two rate cards. Result in [`docs/spikes/F2-16-haiku-trial.md`](spikes/F2-16-haiku-trial.md).

Checks:

| Acceptance | Evidence |
| --- | --- |
| Docs and Models API before any call | Models API capabilities and the pricing, effort, web search and structured outputs pages, read 2026-11-28; the bound uses Haiku's dearest card |
| Replay on run 3's inputs | Call a: the rebuilt write request had run 3's 98,584 characters and 37,206 tokens; Haiku wrote a valid 6-item edition for US$0.011 |
| One live two-call run | Call b, on run 3's 37 candidates: 6 searches, a valid 6-item edition, US$0.150 |
| Compared with run 3 | Ranking and slots alike on the same notes; no pre-check problem added by Haiku; Haiku's search notes named a physician, absent from every edition |
| Mixes weighed | All four run once (call c: Sonnet writing on Haiku's notes, US$0.142). At the billed rates: Haiku search with Sonnet writing US$2.82 a month, Haiku for both US$1.16, Sonnet for both US$4.52 |
| Portuguese quality | Filipe, 2026-11-29: c (Sonnet writing) best, b (Haiku for both) close behind; both searches fine. He chose Haiku search with Sonnet writing; ADR-004 is amended separately |

`spikes/F0-08/.venv/bin/python -m unittest discover -s spikes/F0-08`: 83 tests pass. F2-16 spent US$0.303 by the script and about US$0.25 by the Console (month-to-date US$0.49 before, US$0.74 after), which shows the search loop billed at Haiku's lower card. The key file was deleted after the runs and Filipe revoked the key.

### 2026-11-28 — F3-08: free-tier model survey

A check of the docs under waiver W2, with no code and no API call: Google AI Studio and Groq, from their own pages, against the F0-08 run 3 shape (search call about 96,000 input tokens, write call about 37,000). Result in [`docs/spikes/F3-08-free-tier-models.md`](spikes/F3-08-free-tier-models.md).

Checks:

| Acceptance | Evidence |
| --- | --- |
| Candidate list checked against current model pages | Groq's deprecations page shuts down every Llama 4 and Qwen3 model named in the request; `openai/gpt-oss-120b`, `openai/gpt-oss-20b` and `qwen/qwen3.8-27b` remain. Google lists `gemini-3.8-flash` and `gemini-3.5-flash-lite` as Stable and free |
| Card, limits, schema, context, search, training, terms per candidate | One table per provider in the spike doc, with the pages read. Gemini's Free limits are shown only in AI Studio and Groq's tab is not named, so both console checks stay open for F3-09 |
| Checked against one production run | Groq's 8K tokens a minute is below either call; Gemini's free tier has no grounding on current Flash models and no domain allow list. `gemini-3.8-flash` is the only drop-in candidate, for the write call |
| Result names the F3-09 candidates and roles | `gemini-3.8-flash` (write call or fallback), `gemini-3.5-flash-lite` below it; Groq only with one call per candidate. The search call stays on Claude, so a free write call saves at most US$0.150 a run |

Both providers' terms bar medical advice. Filipe decided on the same day that the site falls outside them: it is reference content for physicians, not advice to individuals.

### 2026-11-28 — F1-08: RSS feed

Filipe confirmed the D10 gate on 2026-11-28: the main user reads through a feed reader. The build now writes `/rss.xml` (RSS 2.0) from `src/pages/rss.xml.ts`, which passes the collection to the pure builder `src/lib/feed.ts`. The feed lists the last 20 editions in `status: publicado`, newest first, with ties ordered by id. Each item has a title, a link and a permalink guid on `siteUrl` (`src/config/feed.json`, `https://pedsletter.pages.dev` until F4-02), a UTC `pubDate`, and a description. The description is the `resumo` with each dose marked "(confira no artigo)", followed by the exact AI notice. The channel description carries the AI notice and the audience notice. No edition body goes into the feed. Every text value is XML-escaped, and characters XML forbids are dropped before the dose marking, so they cannot hide a dose. The dose regex moved to `src/lib/dose.ts`, shared by the body plugin and the feed, and the mark text moved to `src/config/dose-patterns.json` (`mark`). Every page's head links the feed for autodiscovery.

Checks:

| Acceptance | Evidence |
| --- | --- |
| Valid RSS with only published editions, the last 20 | `tests/feed.test.mjs` (Node's runner, part of `make test`) feeds in 21 published editions plus withdrawn ones and gets exactly 20 out, newest first, with none withdrawn. `site_check.py` parses the built feed and fails on malformed XML, a DOCTYPE, a wrong root, more than 20 items, or a missing feed, with a unit case for each. The fixture feed lists the published edition and nothing of the withdrawn one |
| Each item with title, link and the AI notice | Unit test and fixture build. `site_check.py` also fails an item with no title, a link off `siteUrl` or with no page in the build, a guid that differs from the link, a missing AI notice, or a dose without its mark. A hand-broken fixture feed failed with "AI notice missing" and "1 dose(s) without the mark" |
| `X-Robots-Tag: noindex` on the feed | The `/*` rule in `public/_headers` covers it, and `site_check.py` fails if any rule detaches it (unit case on `/rss.xml`). On the branch preview, `/rss.xml` answered 200 with `x-robots-tag: noindex, nofollow`, `content-security-policy: script-src 'none'` and `content-type: application/xml`, and parsed as RSS 2.0 with 0 items, since `src/content/posts/` is empty |

Also run: `make lint`, `make build`, `make site-check`, `make fixture-check`, `make docs-lint` and `make authorship` with a placeholder name. Not covered: doses in edition titles and in the home page summary (a follow-up issue), and readers that keep a withdrawn item in their cache (F2-07). When F4-02 moves to the final domain, every guid changes and readers show the items again. Size seen Md: about 440 hand-written lines with the tests, over the Sm limit.

### 2026-11-28 — F1-04: layout, pages and notices

The site has a layout (site name, nav to Sobre, Aviso and Privacidade, the audience notice in the footer), a home page listing every edition in `status: publicado` newest first after the AI notice, an edition page at `/edicoes/<file id>/` (title, date, AI notice, body, then the sources with link, source, type and access), and the three pt-BR pages Filipe approved. Editions are an Astro content collection (`src/content.config.ts`) with a loose schema; F2-01 owns the field rules. A withdrawn edition gets no page and no home entry until F2-07. An item URL becomes a link only when it is `https://`; dates are formatted in UTC.

Astro 7 renders Markdown with Sätteri, not remark and rehype, so the two build steps are Sätteri plugins in `src/markdown/`, configured through `@astrojs/markdown-satteri` 0.4.10, now a pinned direct dependency (Filipe's decision; Astro already installed that version). `escape-html` turns every raw HTML node of a body into text and drops the link (keeping the text) of any body link or link definition that is not `https://`; body images load from their host, as Filipe decided; `mark-doses` wraps each match of `src/config/dose-patterns.json` in a dotted-underline span titled "confira no artigo" with the visible mark beside it. The pattern file is valid in JavaScript and Python, so F2-13 reuses it. It covers per-kg, per-m² and per-time forms (`/dia`, `/24h`, `/min`, `/vez`, `/semana` and others) and leaves concentrations (`10 g/dL`, `140 mmol/L`, `50 mg/mL`), percentages and plain counts alone. It uses explicit character classes, since `\d` and `\w` differ between JavaScript and Python. GFM footnotes are off: editions have none, and their labels would render in English. `aiNoticePaths` now covers `edicoes/*/index.html`.

`make fixture-check` builds `tests/fixtures/posts/` (one published, one withdrawn edition) with `astro build --mode fixtures --force` into `dist-fixtures/`, never deployed (`--force` skips the content-layer cache, which otherwise keeps the old rendered HTML when only plugin code changes), and runs `scripts/site_check.py` and `tests/check_fixture_site.py` on it. The CI `build` job runs it after `make site-check`; the job name did not change.

Checks:

| Acceptance | Evidence |
| --- | --- |
| Home lists the most recent editions | Fixture build: the home links the published edition with date, title and summary, and not the withdrawn one. Dropping the status filter made `check_fixture_site.py` fail ("home lists the withdrawn edition") |
| Edition shows the body and the sources with link, source, type and access | Fixture build and browser proof; an `http://` item shows its title without a link |
| AI notice before the text on any edition and on the home; audience notice on every page | `site_check.py` on `dist/` and `dist-fixtures/`; the fixture check asserts the notice precedes the body. Removing the notice from the edition page failed both checks |
| Sobre, Aviso, Privacidade | Text as approved; the browser proof reads each page; `make authorship` passes on the build |
| Raw HTML escaped, shown by a fixture | `<script>`, `<img onerror>`, an inline `<b>` and a comment render as escaped text, and `javascript:`, `data:` and `http:` body links render as plain text. With the plugins removed, `site_check.py` found the `<script>` and the fixture check reported eight findings; with the link rule removed, it reported seven |
| Dose marked, plain number left alone, no JavaScript | The fixture marks `50 mg/kg/dia` and `10–15 mg/kg/dose` and leaves `120 crianças`, `95%` and `10 g/dL`; `tests/test_dose_patterns.py` runs 35 cases through Python `re` and through Node; no page has a `<script>` |
| One manual Lighthouse run | Lighthouse 13.6.0, mobile preset, Playwright Chromium, on the fixture build served locally: home 91 performance (380 ms blocking time on a cold first run; a second run scored 100), 100 accessibility, 96 best practices, 54 SEO; edition 100, 100, 96, 54. Best practices loses the missing `favicon.ico` (404); SEO loses `noindex` and the missing meta description, both by design |

Browser proof (Chromium at 390 and 1440 px and dark mode at 390, local fixture build): 16 statements passed, with no console error and no request to another host; the evidence stays outside the repository. Also run: `make lint`, `make build`, `make site-check`, `make test`, `make docs-lint` and `make authorship` with a placeholder name. A production build after a fixture build has no edition page. The PR's Cloudflare preview has no edition until phase 2 publishes one. Size seen Md: about 690 hand-written lines with the tests.

### 2026-11-28 — F1-03: non-indexable site

`public/robots.txt` allows everything, with no `Disallow` and no `Sitemap` line. `public/_headers` keeps `X-Robots-Tag: noindex, nofollow` on `/*` and adds `Content-Security-Policy: script-src 'none'`. The two §4 notices moved from `src/config/site.ts` to `src/config/avisos.json`, which `site.ts` imports, so the checker reads the same copy. `scripts/site_check.py` (Python stdlib), run by `make site-check` in the CI `build` job after `make build`, walks `dist/` and fails, naming the file and the rule, on: a page without a robots meta that includes `noindex`; a page without the audience notice, or a page in `aiNoticePaths` without the AI notice (text hidden from the reader does not count); a `<script>` outside `scriptAllowedPaths`; a sitemap file or `<link rel="sitemap">`; a missing `robots.txt` or one with `Disallow` or `Sitemap`; a `_headers` without the header or the policy on `/*`, or one that detaches either with `!`; an empty build. The path rules live in `src/config/site-check.json`: the AI notice is required on `index.html`, and no page may have a script. F1-04 adds the edition route and phase 5 the calculators. The job names did not change, so the ruleset did not either.

Checks:

| Acceptance | Evidence |
| --- | --- |
| `noindex` in the meta tag and the `X-Robots-Tag` header | `make site-check` on the build passes. On the branch preview (`feat-f1-03-site-nao-indexave.pedsletter.pages.dev`) and the deployment preview, a GET of `/`, `/robots.txt` and an unknown path answers 200 with `x-robots-tag: noindex, nofollow`; `/` has `<meta name="robots" content="noindex, nofollow">` |
| No sitemap | `dist/` has only `index.html`, `_headers` and `robots.txt`; unit tests fail a `sitemap*.xml`, `.xml.gz`, `.txt` and a sitemap link |
| `robots.txt` has no `Disallow` | The preview serves the committed file. Before this change, production served the home page's HTML at `/robots.txt` (Cloudflare's fallback with no `404.html`) |
| The walker fails on a missing `noindex` or notice, or a `<script>` | 45 unit tests on temporary `dist/` folders, one per rule, plus passing cases (an allowed script path, entities and line breaks in a notice). A copy of the real build broken by hand (meta removed, a `<script>`, a `Disallow`, a sitemap file, the policy removed) failed with five findings and exit 1 |
| `_headers` sets `script-src 'none'` | The preview answers with `content-security-policy: script-src 'none'` on every path tried |

Also run: `make test` (all tests), `make lint`, `make build`, `make docs-lint` and `make authorship` with a placeholder name. Production, after the merge of PR #22 on 2026-11-28: `curl` on `https://pedsletter.pages.dev` showed `/`, `/robots.txt` and an unknown path each answering 200 with `x-robots-tag: noindex, nofollow` and `content-security-policy: script-src 'none'`; `/robots.txt` served the committed file, and `/` had the noindex meta and no `<script>`. Size seen Md: about 520 hand-written lines with the tests, over the Sm limit.

### 2026-11-28 — F1-06: absence-of-authorship check

`scripts/authorship_check.py` (Python stdlib) fails when a fixed term or a blocked proper name appears. The seven fixed terms live in `src/config/authorship.json`, each written with a JSON escape, so no file holds a term in plain text. The three docs that quoted the list (the ROADMAP F1-06 row, ADR-002 and the F0-04 entry below) now name it instead, by Filipe's decision; the check has no exemption. The names come only from the `AUTHORSHIP_BLOCKED_NAMES` environment variable; a missing or empty one is a setup error (exit 2). Matching ignores case, accents and runs of whitespace, decodes HTML entities, reads each line with and without its tags and catches a phrase split across two lines. The output gives the source, the line and the list index, never the term, the name or the line; a path that matches is redacted.

CI gains an `authorship` job (install, build, `make test`, then `make authorship` over the tracked files, `dist/` and the PR title and body, with the secret on that step only), and PR runs now also trigger on `edited`. `make hooks` points `core.hooksPath` at `scripts/hooks`, whose pre-commit hook runs the check on the staged files. `scan_text` is the API the generation job calls before any push (F2-13). `make test` now runs the unit tests.

Checks:

| Acceptance | Evidence |
| --- | --- |
| A CI script over the built HTML and the repository files | `make build && make authorship` locally: 50 sources scanned, passed. The `authorship` CI run on the PR is the CI evidence |
| A block-list term fails and points to file and line | Unit tests for each of the seven terms, case, accents, nbsp, entities, tags, attributes and line breaks. A term appended to `README.md` locally failed with `README.md:92: term #3` and a file/line annotation |
| Names come from a secret; missing or empty fails | Unit tests; locally `make authorship` exits 2 with the variable unset and with it empty |
| Output gives file, line and index, never the term | Unit tests assert the term, the name and the line text are absent from the output, and that a matching path is redacted |
| Runs on PR text; the generation job calls it | A term in `PR_BODY` failed locally with `PR_BODY:1: term #3`. The generation job does not exist yet; F2-13 calls `scan_text` |
| Pre-commit hook reads names from the environment | Unit test in a temporary repository: a staged term is refused, an unset variable is refused, a clean commit passes |

`make test` (29 tests), `make docs-lint` and `make lint` pass. Not exercised here: the generation job's call (the job comes in F2-13) and the CI run with the real secret, which is the PR's `authorship` run once Filipe sets it. Size seen Md: about 520 hand-written lines with the tests, over the Sm limit.

### 2026-11-28 — F1-01: Astro project, CI and preview deploy

The repository now has a static Astro 7.4.13 site with strict TypeScript (the `strictest` preset; TypeScript 6.0.3, since `@astrojs/check` 0.9.12 supports only 5 and 6), installed with npm from exact pins and a lockfile, Node.js 22.23.4 (`.nvmrc`). The only page is a placeholder home with both §4 notices and the noindex meta tag. `src/config/site.ts` holds the `indexavel` switch (off) and the notice texts, and `public/_headers` sends `X-Robots-Tag: noindex, nofollow` on every path. There is no sitemap and no `robots.txt`. The Makefile `install`, `dev`, `build` and `lint` targets work; `test` stays a placeholder until F1-03.

CI (`.github/workflows/ci.yml`) runs `build` (install, `astro check`, build) and `docs-lint` on every PR and every push to `main`, with a read-only token, actions pinned by commit SHA, `persist-credentials: false`, no `paths:` filter and no secret. The "secrets set per step" criterion holds vacuously: the workflow has no secret, and its header says a later job sets one with `env:` on the step that uses it (F1-06, F2-05). Dependabot updates the actions and the npm packages weekly. `build` and `docs-lint` are required checks of the `protect-main` ruleset, reported by GitHub Actions only (integration 15368). Filipe set the Cloudflare Pages build (`docs/accounts.md`) and turned deployments on.

Checks:

| Acceptance | Evidence |
| --- | --- |
| A type error fails the build | On PR #19, a commit adding `export const quebra: number = "texto";` failed `build` at `make lint` with `ts(2322)` (run 46103108695); its revert passed (run 46103165990). Same result locally with `make lint` |
| A preview per branch, none for a fork PR | The `Cloudflare Pages` check passed on the branch, and `feat-f1-01-astro-ci-preview.pedsletter.pages.dev` answers 200. Fork PRs: Cloudflare's GitHub integration and known-issues pages say they get no preview and no setting changes it; not exercised, since there is no second account, and Filipe accepted the docs as evidence |
| Previews keep `noindex` | `curl -I` on the branch and the deployment preview URLs shows `x-robots-tag: noindex, nofollow`; the HTML has `<meta name="robots" content="noindex, nofollow">`, both notices and no `<script>` |
| Pinned actions, Dependabot, per-step secrets, no persisted credentials | `ci.yml` and `dependabot.yml` as above |
| CI jobs are required checks | A `gh api` read of ruleset 27377947 lists `build` and `docs-lint` with integration 15368; PR #19 merge state `CLEAN` |

Also run: `make docs-lint`, `make build`, a §4 term search of the diff.

---

### 2026-11-28 — Phase 0 closed

Every phase 0 acceptance item is checked and every phase 0 issue is delivered or withdrawn (F0-01 to F0-11; F0-02 withdrawn). Gate G0 passed on 2026-11-27: proceed with Sonnet 5.5. The phase row in `ROADMAP.md` is `Delivered`. `PROJECT_STATUS.md` was rewritten for phase 1, and the README status table now names phase 1; its stack table also moves the domain to phase 9 (D13), drops the analytics that F1-09's withdrawal removed (D10), and gives the F0-08 run cost.

Checks: the phase 0 issue table read row by row; `make docs-lint`; a §4 term search of the diff.

---

### 2026-11-28 — F0-10: status docs trimmed

Issue status now lives only in the `ROADMAP.md` tables. `PROJECT_STATUS.md` dropped its phase 0 progress table, its copy of the phase acceptance, the "Last validation" table, the "Active decisions" table and its "Last update" row; it keeps the current goal, next steps, active risks, blockers and open questions. The "Changelog" tables in `ROADMAP.md` and `DECISIONS.md` were dropped, with the roadmap's "Last update" row: each row repeated `git log`, this log or an ADR's Evidence section. The only roadmap row with no entry here (2026-11-24) is copied below. This log stays, because it holds the checks behind each issue, which `git log` does not. `AGENTS.md` §12 lists only the files still updated when an issue closes (D12), and `DECISIONS.md` no longer asks for a copy of active decisions in `PROJECT_STATUS.md`.

Checks: `make docs-lint`; a search for references to the dropped sections; a §4 term search of the diff.

---

### 2026-11-28 — F0-05: ADR-003 acceptance checked

ADR-003 records the `.md` format, the PR opened by the GitHub App and merged by GitHub's auto-merge once the required checks pass, and the withdrawal mechanism; it stays `proposed` until F2-09. The check found the `status: retirado` row behind F2-07 and F2-11: the withdrawn page also shows the date, and the bot's block list is the F2-11 validation that fails a file reusing a withdrawn URL. The ADR and the architecture overview now say so; the decision did not change. With F0-05, every phase 0 acceptance item is checked; F0-10 is the last open issue.

Checks: `make docs-lint`; a §4 term search of the diff.

---

### 2026-11-28 — F0-01: accounts and repository

Filipe created the Cloudflare Pages project `pedsletter` on the free plan, linked to this repository, with no build command and the output directory `dist`, then paused automatic production and preview deployments (his confirmation; the agent cannot read that setting). The build Cloudflare runs on creation, on `09061f2`, failed as intended, and as of 2026-11-28 `pedsletter.pages.dev` serves nothing (522). F1-01 sets the build and turns deployments on.

The GitHub side was already in place and was only read: the `protect-main` ruleset (PR required with no approval, no force push, no deletion, no bypass actors), a read-only default `GITHUB_TOKEN` and secret scanning push protection. The free-plan limits from the Cloudflare and GitHub pages are in [`docs/accounts.md`](accounts.md); expected use fits them. Open for F2-05: the ruleset's `require_extra_approval_for_unattributed_changes` flag and App PRs. Open for F1-01: whether a fork PR gets a Cloudflare preview.

Checks: `gh api` reads of the repository, ruleset, Actions permissions and check runs; `curl` on `pedsletter.pages.dev`; `make docs-lint`.

---

### 2026-11-27 — F0-11: dose rule corrected

During F0-08 Filipe allowed a dose in a summary when the linked article states it and the summary attributes it to the article; no dose of our own appears, the calculators included. D8, the roadmap generation rule and F2-13 still banned every dose. F0-11 aligns them with `AGENTS.md` §4, which already allowed an attributed dose.

What changed in the docs:

- `ROADMAP.md`: the generation rule; F2-13 drops only an unattributed dose, with the attribution phrases and dose patterns in `src/config/` and four dose fixtures; F1-04 marks each dose with a visible "confira no artigo" mark and the same text on hover, at build time; F9-05 takes calculator doses from resolutions, guidelines and other public sources.
- D8 in the plan review, ADR-004 step 3, the architecture overview and the project genesis carry a dated amendment.

Accepted residual risk: the screen checks for an attribution phrase and, through the tier 1 number check, that the dose's numbers are in the abstract; it cannot compare the wording with the article.

Check: `make docs-lint`.

---

### 2026-11-27 — F0-08: API trial recorded, gate G0 passed

Three paid runs of the trial script ([`spikes/F0-08/trial.py`](../spikes/F0-08/trial.py)) on 2026-11-27, US$0.494 in all, matching the Console's US$0.49. Run 1 (one call, search and structured output together) produced 6 articles and no search. Filipe then set the two-call flow and the edition slots. Run 2 stopped before the write call: every search came back `too_many_requests`, because the `pedsletter` workspace's web search limit was 0; Filipe set it to 2 a second. Run 3 searched 8 times and produced 3 articles, 1 guideline and 2 news items for US$0.348, US$4.52 a month at 13 runs.

Filipe approved the edition with Sonnet 5.5 (gate G0) and asked for a page to review the selection log later (F7-08). The trial report is [`docs/spikes/F0-08-api-trial.md`](spikes/F0-08-api-trial.md). ADR-004 is amended with the two calls and the slots; F2-11 to F2-13 take the trial's findings. The edition and run outputs stay in the git-ignored `spikes/F0-08/out/`.

Checks: 66 unit tests of the trial script, the dry run, `make docs-lint`. The key file was deleted after each run and Filipe disabled the key.

---

### 2026-11-27 — F0-09: plan-review decisions recorded

On 2026-11-26 four agents reviewed the plan: three critics (security and risk, performance, minimalist) and one that combined their findings. Filipe decided D1 otherwise: the main user does not see the F0-08 trial edition, the MVP goes live without the main user's check, and the main user's answer stays in F3-03. He approved D2 to D13 as proposed. The combined plan, with his decisions, is in [`plan-review-2026-11-26.md`](plan-review-2026-11-26.md).

D9 had approved a job commit with the Actions `GITHUB_TOKEN`. GitHub's docs show that a ruleset cannot exempt that token, so the commit could not pass the "PR required" rule planned for F0-01. On 2026-11-27 Filipe chose the GitHub App PR with GitHub's auto-merge instead: no custom merge workflow, and the App's private key stays. ADR-003 now records that path and stays `proposed`.

What changed in the docs:

- `ROADMAP.md`: merged, cut, deferred and new issues, raised ratings, restated metrics, gates G0 to G3, phase 4 folded into phase 9, and F0-09 and F0-10 added.
- `DECISIONS.md`: a Waivers section with W1, the phase-gate waiver.
- ADR-004: amended for Python from the F0-08 trial, the budget split and no numbers in tier 2 items.
- `AGENTS.md`: the domain moves to phase 9 in §1; §4 now covers posts about the project; the line on removing a pushed name now matches GitHub's docs; the publishing, fork and analytics lines follow the new path.
- The architecture overview: the new path and checks.

F0-08's own changes from D2 go in F0-08's PR. Docs only. The checks were `make docs-lint`, a relative-link check, a roadmap consistency check and a §4 search of the diff; the PR has their output.

---

### 2026-11-26 — F0-03: ADR-001 approved

Filipe approved the ADR-001 source list as it stands, to be reviewed again before the MVP closes. ADR-001 is now `approved`, and the review is a new issue, F3-06 (Lo, Sm), in phase 3 after the two weeks of operation (F3-02) and before the usage decision (F3-03). The domains and feeds are still unchecked; F2-11 checks them. Docs only; `make docs-lint` passes.

---

### 2026-11-26 — F0-04: ADR-002 acceptance checked

ADR-002 records the decision, the rationale, the mitigations and the phase 9 review conditions, and names no professional. A search for names, the registration acronym and the forms of address in the ADR finds nothing, and the two §4 notices match the `AGENTS.md` wording byte for byte. The ADR predated ADR-004, so the F2-13 grounding check was added to its mitigations and its consequences now say what that check does not catch. The decision and the `approved` state did not change. Docs only; `make docs-lint` passes.

---

### 2026-11-26 — F0-06: docs translated to English

The repository docs are now in English: `README.md`, `ROADMAP.md`, `PROJECT_STATUS.md`, `DECISIONS.md`, `docs/architecture/`, `docs/decisions/` (ADRs 0001 to 0003, the index README and the template), `docs/project-genesis.md` and this log. The `Makefile` help text and messages and the comments and messages of `scripts/check_markdown_tables.py` were translated too (Filipe's decision). Code logic did not change.

What stays in Portuguese: the §4 mandatory notices with their exact wording (README included), quoted site and UI text, and the frontmatter field names and values. Issue and ADR IDs did not change, and no decision, rule or acceptance criterion changed.

Filipe approved renaming the Portuguese file names: `docs/architecture/visao-geral.md` → `overview.md`, `0001-fontes-de-curadoria.md` → `0001-curation-sources.md`, `0002-publicacao-sem-revisao-e-sem-indexacao.md` → `0002-publishing-without-review-or-indexing.md`, `0003-formato-e-caminho-de-publicacao.md` → `0003-publishing-format-and-path.md`. Every link was updated. ADR states are now `pending`, `proposed`, `approved`, `superseded` and `rejected`; roadmap and status values are in English too. `AGENTS.md` lost the line that kept older docs in Portuguese until F0-06. The ADR header tables got named headers (`ADR-0001 | Detail`) instead of the generic `Campo | Valor`.

Checks: `make docs-lint` and `make help` pass; a relative-link check over every versioned Markdown file finds no broken link; the two §4 notices are byte-identical to the `AGENTS.md` wording wherever they appear.

---

### 2026-11-25 — F0-07: Claude API pipeline

Filipe decided to move edition generation from the Grok routine to the Claude API, starting with Sonnet 5.5, up to US$30 a month, and with news, guidelines and alerts in the MVP. The decision is in [ADR-004](decisions/0004-generation-by-claude-api.md), `approved`.

The roadmap was rewritten: F0-02 and F2-06, which depended on Grok, were withdrawn; F0-08 (cost and quality trial), F2-10 to F2-15 (GitHub App, collector, generator, grounding, budget, failure alert), F3-05 (evaluation set) and F7-07 (reference material) were added. F3-04 moved to phase 1, and the growth charts come before the other phase 6 calculators. ADR-001 got the initial two-tier list and became `proposed`; ADR-003 swaps the Grok Bot for the GitHub App, because a PR opened with the Actions `GITHUB_TOKEN` does not trigger PR validation. `AGENTS.md` replaces the zero-cost rule with one of up to US$30 a month for the API and widens Hi risk.

The cost estimate (about US$10 a month with Sonnet over 13 runs) was not measured; F0-08 measures it. Docs only; `make docs-lint` passed.

---

### 2026-11-24 — Size and risk ratings

Size and risk replaced small/large in the workflow (`AGENTS.md` §3), and every issue got the Expected/Seen Risk and Size columns. New F0-06: translate the docs to English. (From the roadmap's Changelog, dropped in F0-10.)

---

### 2026-11-17 — Markdown tables with named headers

6 key-value tables had an empty header row (`| | |`), which GFM shows as a blank row on top. The pattern came from another project's planning docs, used as a template, and spread by copying. Each table now has a header taken from context (`Projeto | Atual`, `Validação | Detalhe`, `Roadmap | Atual`, `Registro | Referência`, `ADRs | Local`; English since F0-06). `scripts/check_markdown_tables.py` fails if any versioned Markdown file has an empty header outside code blocks; it runs with `make docs-lint`. The rule is in AGENTS.md §9.

---

### 2026-11-15 — Initial project structure

Filipe approved PedsLetter's final plan on 2026-11-15. The repository structure was created in a direct commit to `main`, `chore: estrutura inicial do projeto`, the last one outside a feature branch.

Created: `README.md` (rewritten, with the AI notice and the `noindex` note), `AGENTS.md`, `CLAUDE.md` (imports `AGENTS.md`), `ROADMAP.md` (phases 0 to 9, 59 issues), `DECISIONS.md`, `PROJECT_STATUS.md`, `LICENSE` (MIT), `Makefile`, `.gitignore`, `docs/agent-workflow.md`, `docs/project-genesis.md`, `docs/architecture/visao-geral.md` (now `overview.md`) and `docs/decisions/` with the template and three ADRs: ADR-001 `pendente` (waiting for the source list), ADR-002 `aprovado` (final-plan decision) and ADR-003 `proposto` (depends on F0-02).

The full ADRs live in `docs/decisions/`, not in `docs/adr/` as the plan said, to follow the reference project's scheme. The plan's appendix on professional identification did not enter the repository.

Docs and skeleton only; no site code. `make help` lists the six targets. `install`, `dev`, `build`, `lint` and `test` are placeholders and exit with an error until F1-01. No issue was closed: phase 0 issues close by PR.
