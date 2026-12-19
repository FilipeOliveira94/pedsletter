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
- AGENTS.md §6: every calculator has a `cases.json` from a published source, and a calculator without cases fails CI. A numeric field always has a unit; a decimal comma is accepted.
- AGENTS.md §5: the calculators run in the browser, no typed value leaves it, and each island stays within 30 kB gzip.
- Every calculator page and reference page shows the "Não validada clinicamente" (not clinically validated) badge until the clinical review (PDL-83).
- No drug dose here: drug tools are the `drug-dosing` epic.

## Contributing factors

- Gate G3 decides whether this epic stays at all.
- Reference values come from published sources, each with its source, edition and date consulted.

## Risks

- A wrong formula or reference value reaches a physician with no review (`hi:clinical-math`).
- A typed value leaving the browser would expose patient data; the privacy test (PDL-57) guards it.
