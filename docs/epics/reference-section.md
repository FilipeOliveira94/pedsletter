# Reference section

Epic issue: [PDL-104](https://github.com/FilipeOliveira94/pedsletter/issues/104) · Slug: `reference-section`
Its issues are the epic issue's sub-issues on GitHub; this doc does not list them.

## Definition

Gives pediatricians non-drug reference tools on the site: the calculator engine, formula calculators and reference pages.

## Decisions

- 2026-11-26: the calculators start after gate G3 (F5-07, PDL-59). The engine pieces (contract, component, case runner, page template, privacy test) are built for the fluids calculator, and the shared engine is extracted when the second calculator arrives.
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
