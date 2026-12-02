# Use validation

Epic issue: [PDL-103](https://github.com/FilipeOliveira94/pedsletter/issues/103) · Slug: `validation`
Its issues are the epic issue's sub-issues on GitHub; this doc does not list them.

## Definition

Measures whether the editions help the main user, which decides what continues (gates G2 and G3).

## Decisions

- 2026-11-26 (D1): the main user is asked only once the MVP is live, with no per-edition ratings before F3-03 (PDL-49).
- 2026-11-26 (D12): project metrics and gates, below.

## Metrics

| Metric | Target | Measured by |
| --- | --- | --- |
| Cadence | At most 2 missed scheduled dates a month (12 to 14 dates a month) | Editions merged on `main` |
| Automation | At least 80% of editions published without Filipe stepping in, from F2-09 | Who merged each edition PR |
| Quality | Zero broken links published; zero misleading errors past the checks; withdrawals counted per month | F3-02 log |
| Use | The main user reads the summaries at least 3 times a week and says whether they help | F3-03 |
| Cost | Claude API under US$30 a month for every run, development and eval included | Job summary, Anthropic Console |
| Technical | The page walker passes on every page; Lighthouse 95 or higher once the calculators bring JavaScript | CI |

## Gates

| Gate | State | Evidence | Decision |
| --- | --- | --- | --- |
| G0 | Passed 2026-11-27 | F0-08 trial edition, cost, replay counts | Proceed with Sonnet 5.5 (later Haiku search, ADR-004) |
| G1 | Met 2026-11-30 | First edition published through the F2-13 gate (PR #37) | Continue; F5-07 can be asked |
| G2 | Open | Two weeks of operation (F3-02, PDL-48) and the main user's answer (F3-03, PDL-49) | Continue, adjust or stop. Pause after one misleading error past the checks; after a second, Filipe chooses between stopping and the clinical review |
| G3 | Open | A calculator the main user would use every week that their current tool lacks (F5-07, PDL-59) | Without one, Filipe decides whether the reference tools stay |

## Risks

- Until F3-03, only Filipe's read catches an error that got past the checks.
