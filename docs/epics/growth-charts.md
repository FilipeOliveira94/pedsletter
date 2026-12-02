# Growth charts

Epic issue: [PDL-105](https://github.com/FilipeOliveira94/pedsletter/issues/105) · Slug: `growth-charts`
Its issues are the epic issue's sub-issues on GitHub; this doc does not list them.

## Definition

Plots growth charts and z-scores from published LMS reference tables.

## Decisions

- 2026-11-26: the charts come before the other initial calculators, because they are the most valuable reference material. The WHO 0–5 tables (PDL-62) depend only on the site and gate G3, and can start before the calculator engine is done.
- The preterm chart starts by validating the choice between Intergrowth-21st and Fenton (PDL-76).

## Contributing factors

- Each table's terms of use are checked before its data goes into this public repository.
- Agreement tests run against the reference implementations (`anthro`, the WHO package, the CDC LMS files).

## Risks

- A wrong LMS value or z-score is silent to the reader (`hi:clinical-math`).
