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
| Quality | Zero broken links published; zero misleading errors past the checks; withdrawals counted per month | F3-02 log, then the monthly review (`docs/operations.md`) |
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

## Reports

### Two weeks of operation (PDL-48)

The six scheduled dates from 2026-12-18 to 12-30, written 2026-12-31. All six editions were published, each merged by the GitHub App with nobody stepping in. No edition was withdrawn.

| Edition | Ranked | Placed | Dropped | Run cost (US$) | Errors found |
| --- | --- | --- | --- | --- | --- |
| 2026-12-18 (PR #136) | 7 | 6 | 0 | 0.1988 | none |
| 2026-12-21 (PR #148) | 6 | 5 | 1 | 0.2183 | none |
| 2026-12-23 (PR #185) | 7 | 6 | 0 | 0.3571 | none |
| 2026-12-25 (PR #218) | 6 | 5 | 1 | 0.1872 | none |
| 2026-12-28 (PR #234) | 7 | 5 | 2 | 0.3062 | none |
| 2026-12-30 (PR #235) | 5 | 5 | 0 | 0.1735 | none |

**Errors.** Filipe read the six editions and found none, so there is no prompt adjustment from this read. Before it, the openings of 12-18 and 12-21 named items that were not in the edition; they were corrected on 12-23 (PDL-174).

**Drops.** 4 of 38 ranked items. On 12-18 and 12-23 one more ranked item was left out by the six-item maximum.

| Drop | Check and reason | Verdict | Follow-up |
| --- | --- | --- | --- |
| 12-21, article (#147) | link: DOI not registered | correct block | none |
| 12-25, FDA alert (#217) | link: page answered 404 | wrong block: the page opens in a browser | PDL-219, fixture in the issue |
| 12-28, SBP guideline (#233) | content: number in `titulo` | wrong block, inferred: the page's headline says "Atualização 2026", the search result's title does not; the run does not keep the dropped title | PDL-236, fixture in the issue |
| 12-28, SBP guideline (#233) | selection: used by an earlier edition | correct block | none |

**Fuller article results (PDL-155), first three editions after the merge.** 12-25, 12-28 and 12-30 had no "number not in the abstract" drop (three or more would have opened a fix issue and a proposed revert). Of their 14 article results, 10 give one interval, 4 give none and none gives more than one.

**Spend.** Per run and per accepted edition the six editions averaged US$0.24 (US$1.44 in all), from each run's summary; each date made one paid run.

| December 2026 | US$ |
| --- | --- |
| Actual total in the Claude Console, `pedsletter` workspace (tokens 3.59, web search 0.61), read 2026-12-31 | 4.20 |
| Run summaries' estimate, 13 edition runs from 12-04 | 3.23 |
| Recorded development runs on 12-23 (PDL-155 and PDL-47, PDL-174, PDL-180) | 1.36 |
| Estimates in all, 0.39 above the Console | 4.59 |

January 2027 has 13 scheduled dates: about US$3.12 for editions at the six-run average, US$4.64 if each cost as much as the dearest (12-23), against the US$30 limit. Development runs come on top.

## Risks

- Nobody reads each edition since PDL-241: only a reader's report, or the one edition the monthly review reads, catches an error that got past the checks.
