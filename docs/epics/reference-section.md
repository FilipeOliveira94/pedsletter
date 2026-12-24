# Reference section

Epic issue: [PDL-104](https://github.com/FilipeOliveira94/pedsletter/issues/104) · Slug: `reference-section`
Its issues are the epic issue's sub-issues on GitHub; this doc does not list them.

## Definition

Gives pediatricians non-drug reference tools on the site: the calculator engine, formula calculators and reference pages.

## Decisions

- 2026-11-26: the calculators start after gate G3 (F5-07, PDL-59). The engine pieces (contract, component, case runner, page template, privacy test) are built for the first calculator, and the shared engine is extracted when the second calculator arrives.
- 2026-12-19, gate G3 (Filipe, on PDL-59): the first calculator is body surface area and BMI (PDL-61), not maintenance fluids. Order: PDL-53 contract, then PDL-54 component and PDL-55 case runner, then PDL-56 page template, then PDL-61.
- 2026-12-19, PDL-53, the calculator contract:
  - A calculator is `src/calc/<id>/definition.ts`, `src/calc/<id>/cases.json` and its page, with no central list.
  - The unit catalog (`src/calc/units.ts`) is closed (Filipe's choice). A typo'd or undeclared unit fails the type check, and each unit has a spoken pt-BR name. A calculator that needs a new unit adds one line there.
  - The catalog holds no drug-dose unit until the drug-dosing epic and the clinical review (PDL-83).
  - The runtime (`src/calc/runtime.ts`) owns the gates: suspension, hard limits, plausibility with confirmation, and a failed computation. It returns values only on a full result. PDL-54 calls `evaluate()` and does not re-implement the gates; its tests still prove the behavior through the component. Text parsing (decimal comma, the ambiguous "3.450") is PDL-54's.
  - Results show the decimal comma with no thousands grouping, so no result reads as "1.500". Intl rounds the shortest decimal form half away from zero.
  - `make island-size` (CI) bundles runtime plus definition per calculator with Vite, as Astro's build does, and fails above 30 000 bytes of gzip. The fictional fixture under `tests/fixtures/calc/demo/` keeps the check from running empty. On 2026-12-19 it measured 2 181 B. PDL-54 adds its DOM layer to the same entry, and the budget is checked again then.
  - `vite` 8.4.0 is a declared devDependency for that script (Filipe's choice). It is the same package Astro bundles with. Bump it together with Astro, so the script measures with Astro's own bundler.
  - `defineCalculator` freezes the definition and marks it. `evaluate()` takes only a marked definition, so a plain object that skipped the checks never computes. `compute` gets a frozen copy of the values. The mark does not survive a copy (props, `structuredClone`). The island imports the definition module directly, or `evaluate()` returns `failed`; PDL-54 tests that path. Shared constants in a definition, such as a common limits object, are frozen with it.
  - Limit: the rounding tests run on Node only. Intl's half-away-from-zero on the shortest decimal ("1,005" to "1,01") is ICU behaviour, which V8, SpiderMonkey and JavaScriptCore share. PDL-54 checks it in a browser.
- 2026-12-20, PDL-54, the `<Calculator>` component:
  - Parsing (`src/calc/parse.ts`): plain ASCII digits, an optional `-`, at most one separator with digits on both sides. `12,5` and `12.5` are the same number. A point after a 1-to-3-digit integer part other than 0, followed by exactly three digits (`3.450`, `1.500`), is refused as ambiguous. A comma is always decimal, so `3,450` is 3,45 (Filipe's choice; the site is pt-BR). At most 6 decimals, the most the result echoes, so the value computed is the value shown. No grouping, exponent, `+`, unit or other script; over 20 characters is refused.
  - A page mounts its calculator with a module script that imports the definition module and calls `mountCalculator` (`src/calc/mount.ts`); the component has no script. The fields stay disabled until then, without JavaScript, and when the calculator is suspended or `evaluate()` refuses the definition. PDL-55's "Given `status: suspensa`, then the form is disabled, with a notice" is built and browser-tested here.
  - A confirmation belongs to the value it confirmed; editing the field voids it. Editing any field clears the result, so a result never sits next to values it was not computed from.
  - Inputs have no `name`, and every string goes in with `textContent`.
  - `astro.config.mjs` never inlines a script (Astro inlines one under 4 096 B by default), so a calculator page only loads `/_astro/*.js` (and, since PDL-173, `/tema.js`).
  - `make calc-browser` (CI) drives the fixture pages, built only by `--mode fixtures`, in Chromium with Playwright: keyboard only, axe-core in each state and in dark mode, under `script-src 'self'; connect-src 'none'; form-action 'none'`. It also fails when a page of `dist/` other than a calculator has a script (relaxed by PDL-61; before it, any script failed). With the DOM layer, the fixture island measured 4 141 B gzip.
  - Production CSP (finding, 2026-12-20): Cloudflare joins the values of a header set by several matching `_headers` rules with a comma, and the browser enforces each policy. A `/calculadoras/*` policy next to `/*`'s `script-src 'none'` would still block the script. PDL-57's acceptance was widened to split or detach the `/*` rule and update `site_check.py`, and PDL-61 is blocked by PDL-57. PDL-57 detaches it (below).
  - Limit: only Chromium runs the browser test; Firefox and WebKit share ICU but are not exercised.
- 2026-12-21, PDL-57, the calculator policy and the privacy test:
  - `public/_headers` keeps `script-src 'none'` and HSTS on `/*`. A `/calculadoras/*` rule after it detaches the `/*` CSP with `! Content-Security-Policy` and then sets the calculator policy: `script-src 'self'; script-src-attr 'none'; connect-src 'none'; form-action 'none'`. HSTS is not detached. The detach was chosen over splitting `/*` by path: a split leaves a new path that no rule lists with no CSP at all.
  - `scripts/site_check.py` reads `_headers` the way Cloudflare's docs describe it: rules in file order, a header from several matching rules joined with a comma, and `!` removing only what earlier rules and earlier lines added. It checks the CSP and HSTS that each built page gets. A page in `scriptAllowedPaths` gets only the calculator policy, with no violation-report directive. Every other page gets `script-src 'none'`. Only a `calcHeaderPaths` rule (`src/config/site-check.json`) may detach the CSP, and it must come after `/*`, detach first and set the policy once. Every `scriptAllowedPaths` entry must sit under a `calcHeaderPaths` rule, or the config fails to load. The fixture pages take the headers of their `/calculadoras/` path (`fixtureHeaderAlias`), so `make fixture-check` checks the shipped header on real calculator pages before any calculator ships. `calculadoras/*/index.html` is already in `scriptAllowedPaths` for PDL-61.
  - `make calc-browser` serves each path with the CSP that `site_check.py --csp-for` gives from the built `_headers`, so the browser runs under the shipped policy. The privacy tests type marker values through a full calculation, a confirmation and a recalculation, then assert:
    - no request, socket, worker or CSP violation after the page loads;
    - no localStorage, sessionStorage, cookie, IndexedDB, Cache Storage or service-worker registration, and an empty Playwright `storageState`;
    - the URL and history length unchanged;
    - the markers in no request, storage, URL or title;
    - no typed value back after a reload.

    Each check has a positive control: a fetch blocked by `connect-src`, an image request carrying a marker, each kind of storage, and a `pushState`.
  - Limits:
    - The emulation covers path patterns with at most one splat. A placeholder, a second splat or a host pattern is a finding, not modelled.
    - Checked live on the branch preview (2026-12-21, `curl -sI`): `/` and `/sobre/` get `script-src 'none'`. `/calculadoras/x/` and `/calculadoras/` (404s) get the calculator policy alone, so the detach works and Cloudflare applies `_headers` to a 404. All of them get HSTS. A real calculator page is first served on PDL-61's preview.
    - The service-worker check has no positive control, because the fixture site has no worker script to register.
    - `connect-src 'none'` blocks fetch, XHR, beacons and sockets, but not image or other resource loads. "No request" rests on the island code and the browser test, not on the CSP alone.
    - `/calculadoras/*` also matches a hub page such as `calculadoras/index.html`, which `calcPagePaths` does not list. That page gets the calculator policy and fails the site-policy check (`connect-src 'self'`), so it fails closed. A calculator index joins `calcPagePaths` or lives elsewhere.
- 2026-12-20, PDL-55, the reference case runner (`tests/calc-cases.test.mjs`, logic in `src/calc/cases.ts`; `make test`, which CI runs in the required `authorship` job):
  - Every folder under `src/calc/` and `tests/fixtures/calc/` that has a `definition.ts` or a `cases.json` must have both, or the test fails. A definition outside such a folder (the page fixtures in `tests/fixtures/calc/pagina/`) is no calculator.
  - A `cases.json` has at least one case. Its references follow the definition's rules (`checkReferences`, shared). Each case names one of them, a location in the source and a unique description, with exactly the definition's inputs and outputs as finite numbers.
  - Each case is one test, named `<id> › <description> [<reference>: <location>]`. It runs through `evaluate()` with every field confirmed, the path the page takes. A failure prints the citation, the url, and each output's value, expected value, difference and tolerance. An input outside the hard limits fails the case.
  - Tolerance (Filipe's choice): from 0 to half a unit of the output's last shown decimal (0.05 at 1 decimal). The value is also compared as the page shows it: at the tolerance's edge a value can pass the difference and still show another number (0.35 against 0.3 shows "0,4"). A passing case proves the number shown is the source's value rounded to the shown decimals. Not checked by the runner: that the cited source holds the expected value, that the cases match the definition's own references, and that there are enough cases at the edges of the range. Each calculator's review checks these. When a source prints fewer decimals than the page shows, the calculator shows fewer or finds a more precise source. When it prints more, `expected` keeps the source's unrounded value: a source's 17.25 shows "17,3" at 1 decimal, so a computed 17.2468 ("17,2") fails, and no tolerance fixes that.
  - A suspended calculator still needs its cases, and each case asserts that `evaluate()` gives no values. Its numbers are compared on `compute` alone and printed as a test diagnostic, without failing, so a suspension can merge before the fix. They fail CI again once it is reactivated.
- 2026-12-21, PDL-56, the calculator page template (`src/layouts/CalculatorPage.astro`, helpers in `src/calc/page.ts`):
  - A page passes its definition, its parsed `cases.json` and the description of one case, fills the required slots `uso`, `formula` and `limitacoes`, and adds the module script that mounts the form (the PDL-54 contract). A missing slot or an unknown case fails the build.
  - Sections in order, all static HTML that opens without JavaScript (closed `<details>` since PDL-61): Como usar, Fórmula, Exemplo, Limitações, Referências. The example is that case of `cases.json`, formatted as the result shows it (inputs as typed, outputs at their decimals), with its source and location; so the page holds no hand-typed number and the case runner (PDL-55) checks every number in it. References are the definition's, then the cases' ones not already listed, with the date consulted; one id with two different contents fails the build.
  - Text: one small line under the calculator, "Não validada clinicamente. Não substitui o julgamento clínico." (`src/components/SeloNaoValidada.astro`; the last sentence is `avisos.json`'s `julgamentoClinico`). It is static, so it shows without JavaScript. Filipe's choice in PDL-61; it replaces the badge, the page notice and the decision notice of PDL-56 Q1 and Q2.
  - The template never passes `indexar` to `Base.astro`, so a calculator page stays `noindex, nofollow` and out of the sitemap (PDL-86, ADR-0007) until the calculators have their own review. The audience notice is Base's footer. The AI curation notice stays on editions and the home only (§4).
  - The fixture pages (`/teste/calculadoras/<id>/`) use the template, so `make calc-browser` (axe, keyboard, dark mode, CSP) runs over it, and `tests/check_fixture_site.py` checks the demo page's built HTML.
- 2026-12-22, PDL-61, body surface area and BMI (plan and sources approved by Filipe):
  - Two calculators, not one. A case carries every output of its calculator (PDL-55), and no source found prints both numbers for the same person.
  - Body surface area uses Mosteller (PDL-172 adds three formulas), √(height cm × weight kg ÷ 3600), which INCA (2024, p. 200) prints with a worked case. Its limitations tell the reader to use the formula the protocol names.
  - The BMI page shows one number and no classification at any age. It says that adult cut-offs do not apply to children and adolescents. SBP's Nota de Alerta nº 80 (November 2026) reads overweight by weight-for-height under 5 years and by BMI-for-age from 5 to 19, while the Caderneta da Criança (2025) uses BMI-for-age under 5 too. The page states both. PDL-63 will offer both readings under 5, BMI-for-age by default (`growth-charts` epic).
  - Limits, a project decision with no published source: weight accepted 0.2 to 350 kg, usual 0.4 to 200; height accepted 20 to 250 cm, usual 30 to 210.
  - Cases: five per calculator. The Brazilian sources give the formulas, but only INCA prints a worked case that matches (an adult), so the other body surface area cases come from Cancer Care Ontario and a Germanna Community College handout, and the BMI cases from the CDC and WHO Europe.
  - Two case studies in the same INCA book (p. 207 and 208, 1.49 m²) do not match its own formula, so they are not cases.
  - Layout (Filipe's review of the PR): the calculator comes first, with large fields and a large result. The values used, the math and every section below are closed until the reader opens them, the limitations included.
  - The calculator pages link to each other: a left pane on a desktop, a row of pills on a phone (`src/components/CalculadorasNav.astro`, list in `calculadoras` of `src/config/site.ts`). A new calculator joins that list; `make calc-browser` compares it with the calculators it tests. No other page links to them until the reference section (PDL-72).
  - `make calc-browser` now also serves `dist/` and drives both production pages: a published case, out-of-range values, axe in light and dark, and the PDL-57 privacy run. Scripts may appear only on those two pages. Since PDL-173 every page also loads the theme script, and the other pages' policy is `script-src 'self'`; `scriptAllowedPaths` is now `calcPagePaths` and only picks the policy. The islands measured 4 487 B and 4 689 B gzip.
  - Limits accepted:
    - The Germanna handout prints questions and answers without naming the formula. Its 114 kg, 168 cm case (2.31 m²) fits Mosteller and not DuBois or Haycock.
    - The Cancer Care Ontario statement and the four BMI case pages are cited from the Internet Archive, because the live pages are gone or refused the download.
    - Mosteller's 1987 paper is paywalled. The formula was read in INCA and Cancer Care Ontario, not in the paper.
- 2026-12-24, PDL-172, the choice of formula for body surface area (plan approved by Filipe):
  - A definition may have `choices`, a list apart from `fields`, so a field is still always a number with a unit and a numeric-only calculator needs no change. Each choice has at least two options and an `initial` one for the form. A sex field for BMI (PDL-63, PDL-66) is another entry; if it must start empty, that issue relaxes `initial`. All choices of one calculator share one option type, so a calculator with two of them needs that type split first; none has two.
  - `evaluate()` refuses a missing or unknown option and never falls back to `initial`. The result carries the chosen option's label, and the page shows and announces it.
  - The control is a native `<select>`. Radio buttons need a `name` to work as a group, and no input here has one. Changing it clears the result and an open confirmation. A value already confirmed stays confirmed.
  - The case runner fails a case that does not name its option, and an option that no case covers.
  - Formulas offered: Mosteller (default), DuBois, Haycock and Gehan-George. Each has a case from a clinical document or a textbook, and one that every other formula fails.
  - Boyd is left out (Filipe). Its only printed areas found are adult values in the test files of two R packages. It comes back when a clinical document or textbook with a case is found.
  - The test values of released R packages (clinPK, admiral) count as a second source only, for a formula that already has a case from a document.
  - Limits accepted: no DuBois or Gehan-George case for a child was found, only for adults. The Haycock case under 20 kg is one. The 1970 Gehan-George paper was not read, so the page cites Cancer Care Ontario's print of it; Haycock was read in its abstract. The page says that DuBois underestimates the area of small children.
- 2026-12-24, PDL-58, maintenance fluids by Holliday-Segar (plan approved by Filipe):
  - A maintenance water volume may show on a calculator (Filipe). The page calls it an estimate, names no solution and recommends no treatment. This does not open drug doses, which stay out until PDL-83 (`content-rules` epic). `mL/dia` and `mL/h` joined the unit catalog. `make calc-browser` still refuses any `mg/`, `/kg` or `/dia` on a calculator page, except this page's "N mL/kg por dia" and "N mL/dia".
  - mL/h is the day ÷ 24, not the 4-2-1 shortcut, so the two numbers shown agree. The page says that 4-2-1, which the MSD Manual in Portuguese prints, gives 50 instead of 52 mL/h at 15 kg.
  - Limits, derived by the project from published numbers: a result from 3 to 70 kg, with an alert and a confirmation below 6 and above 45. At 45 and 70 kg the formula reaches the 2,000 and 2,500 mL a day that NICE NG29 says females and males rarely exceed. Below 6 kg the alert names newborns up to 28 days and preterm babies: the WHO 99th percentile at 28 days is 5.91 kg for boys. From 6 kg on, newborns are named only in the limitations.
  - A field may carry `notes`, one alert text per limit (`belowMin`, `belowPlausible`, `abovePlausible`, `aboveMax`). The form adds it after its own message and announces it. After the confirmation, the note stays under the result in smaller, muted text (Filipe). A note changes no gate.
  - Cases: four, whose sources print both the daily and the hourly volume. No reliable source found prints 3, 10, 15, 20 and 35 kg with the day ÷ 24, so those are unit tests with the arithmetic written out, labelled as derived. SEPHO's daily volumes at 8, 16 and 32 kg are checked there too.
  - Limits accepted: the 23 kg worked example is from an NHS trust guideline that expired in February 2021, and two cases are from a pharmacy exam-prep site. No published case under 10 kg has the hourly volume as day ÷ 24. The 1957 paper is paywalled and was not read; the formula was read in NICE NG29.
- 2026-12-24, PDL-67, preterm corrected age (plan approved by Filipe):
  - The reader gives dates or an age in months and days (Filipe). Dates come first, because they are exact. An age in months does not say which months: the result can be up to 3 days off the calendar, and the completed months differ in about 3% of the combinations, always by one. The page says so and calls that result approximate.
  - It counts days, with a month of 30.4375 days when the calendar is unknown (Filipe). The shortcut "4 weeks = 1 month", which the AAP and the Caderneta da Criança print, takes off up to about 10 days too many: 28 weeks at 11 months and 25 days gives 9 months by days and 8 by the shortcut. The published cases give the same completed months under both rules, so only a derived test tells them apart.
  - Until what age: the Caderneta (2025, p. 90) says 2 years of chronological age, or 3 when born before 28 weeks. The AAP says up to 3 years. Past 2 years there is a result with an alert, and past 3 years none (Filipe).
  - Before 40 weeks there is no corrected age. The refusal gives the postmenstrual age, the AAP's term for that period.
  - Accepted from 22 to 36 weeks, with a confirmation at 22 (the UK preterm chart starts at 23). Only whole numbers: "28,3" for 28 weeks and 3 days would count as 2 days.
  - The engine gained four things, all optional, so the other calculators did not change. A field may exist under one option of a choice (`when`). A date is a day number whose unit is `data`, asked with the browser's date field, and `startsToday` starts it on the device's date. `check` refuses values that do not go together, in one field's error. `compute` may return `notes`, shown under the result. A field that the option hides reaches `compute` as NaN, so using it by mistake gives no result.
  - A case writes a date as "YYYY-MM-DD" and gives only the fields of its option.
  - Limits accepted: only SBP prints a case with birth date, gestational age and assessment date, and it gives no year. No published case in months has gestational days; a trial protocol (NCT04126031) has one in days. Emory's example disagrees by 7 days, because it uses the shortcut. The 2004 AAP statement was read in the Internet Archive.
- AGENTS.md §6: every calculator has a `cases.json` from a published source, and a calculator without cases fails CI. A numeric field always has a unit; a decimal comma is accepted.
- AGENTS.md §5: the calculators run in the browser, no typed value leaves it, and each island stays within 30 kB gzip.
- Every calculator page and reference page shows "Não validada clinicamente" (not clinically validated), once and in small text, until the clinical review (PDL-83).
- No drug dose here: drug tools are the `drug-dosing` epic.

## Contributing factors

- Gate G3 decides whether this epic stays at all.
- Reference values come from published sources, each with its source, edition and date consulted.

## Risks

- A wrong formula or reference value reaches a physician with no review (`hi:clinical-math`).
- A typed value leaving the browser would expose patient data; the privacy test (PDL-57) guards it.
