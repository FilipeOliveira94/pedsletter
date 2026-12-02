# Drug dosing

Epic issue: [PDL-106](https://github.com/FilipeOliveira94/pedsletter/issues/106) · Slug: `drug-dosing`
Its issues are the epic issue's sub-issues on GitHub; this doc does not list them.

## Definition

Weight-based drug dose tools, which wait for clinical review.

## Decisions

- 2026-11-26 (D13): the generic weight-based dose calculator moved to the public release, because a dose ceiling needs drug data.
- 2026-11-27 (F0-11): calculator doses come from resolutions, guidelines and other public sources, with SBP as the default and a divergence block. No dose of our own.
- Nothing here starts before the clinical review step (PDL-83).

## Contributing factors

- Regulatory check before the first drug table: ANVISA's RDC 657/2022 and RDC 96/2008.

## Risks

- A dose recommendation without review breaks the §4 no-dose rule (`hi:content-rules`).
- A wrong ceiling or unit (`hi:clinical-math`); the regulatory rules (`hi:legal`).
