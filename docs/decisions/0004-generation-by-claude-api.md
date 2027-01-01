# ADR-0004: Edition generation by the Claude API

| ADR-0004 | Detail |
| --- | --- |
| State | `approved` |
| Opened | 2026-11-25 |
| Decided | 2026-11-25 (Filipe, in the F0-07 planning thread) |
| Amended | 2026-11-26 (Filipe's decisions D3, D6 and D7 on the plan review; recorded in F0-09); 2026-11-27 (gate G0: two calls and the edition slots; recorded in F0-08); 2026-11-28 (Filipe's choice after F2-16: Haiku 5.5 searches, Sonnet 5.5 writes; recorded in F2-01); 2026-12-19 (the cost rule moves to ADR-006 once the domain is bought; recorded in PDL-80); 2026-12-22 (a tier 2 title may carry the source title's numbers; recorded in PDL-153); 2027-01-01 (a tier 2 title may also carry the year its address ends in; recorded in PDL-236) |
| Owner | Filipe (product owner) |
| Index ID | ADR-004 |
| Related issues | F0-07, F0-08, F0-09, F2-05, F2-09, F2-11 to F2-13, F2-16, F3-02, F3-05, F3-07, F7-08 |
| Replaces | The Grok scheduled routine from the final plan (F0-02, F2-06) |
| Replaced by | — |

## Context and problem

The final plan had a Grok scheduled routine write each edition, with an unverified ability to reach the GitHub API (F0-02). Filipe is moving the whole workflow to Claude and accepts paying for the Claude API, up to US$30 a month. The scope also grew: besides journal articles, an edition carries guidelines, alerts and news that affect pediatrics, and news is part of the MVP.

The site publishes without review (ADR-002), so whatever generates the edition must be reproducible, cheap to rerun and constrained by checks the project owns.

## Decision

- **Who writes:** a Python script in this repository calls the Claude API. It starts from the F0-08 trial code, which F2-11 to F2-13 review, and its dependencies are hash-locked (amended 2026-11-26, D6). The starting models (amended 2026-11-28, F2-16): Claude Haiku 5.5 (`claude-haiku-5-5`) for the search call and Claude Sonnet 5.5 (`claude-sonnet-5-5`) for the write call, each set in `src/config/` (F2-12). Changing a model is a config change, measured against the eval set (F3-05) before it is merged; the set is built before the first model or prompt change after F3-03.
- **Where it runs:** a scheduled GitHub Actions workflow, Monday, Wednesday and Friday morning (F2-09). The Anthropic API key exists only as a secret of that workflow.
- **What it does:**
  1. Collect candidates from the ADR-001 sources: journals through PubMed (feeds dropped on 2026-11-29, F2-11), and bodies and news through web search restricted to the ADR-001 domains. Collection is deterministic, drops a URL, DOI or PMID seen earlier in the run or used by any edition in `src/content/posts/`, and runs without the model (F2-11).
  2. Send the candidates to the model, which triages them and writes the summaries. It returns structured output only, never a file or a command (F2-12). Two calls (amended 2026-11-27, G0): the first searches the tier 2 domains and returns notes; the second ranks the candidates and the search items and writes the summaries. The script, not the model, fills the edition slots from the ranking and keeps the selection log.
  3. Turn that output into the edition's `.md` file and check each item before any push (F2-13): the link matches a candidate of the run and resolves, tier 1 numbers appear in the abstract or fetched text, tier 2 items carry no numbers except dates and, in `titulo`, those of the source's own title (amended 2026-12-22, PDL-153) and the year its address ends in (amended 2027-01-01, PDL-236), a dose screen (a dose passes only when attributed to the article; amended 2026-11-27, F0-11) and the F1-06 names check pass. A failing item is dropped and named.
  4. Open the PR through the project's GitHub App and turn on GitHub's auto-merge (F2-05). From there, the ADR-003 path applies: required checks on the PR, then Cloudflare Pages.
- **Budget:** at most US$30 a month on the API, for every run: scheduled, development, eval and reruns. Split (amended 2026-11-26, D7):

  | Share | Rule |
  | --- | --- |
  | Scheduled runs | The measured run cost × 13: F0-08, then F2-16 for the chosen models, until F3-02 measures two weeks |
  | Development and eval runs | Message Batches API on recorded inputs |
  | Reserve | The rest; reruns come out of it |

  Three limits back it. The per-run cap in the script checks each request's worst case (input, `max_tokens` and the search `max_uses`) before sending it, and stops the run without opening a PR (F2-12). The API account has a monthly spend limit (F0-08). The production key gets its own workspace spend limit if the Console offers one; otherwise the script checks the month-to-date spend before each run. Every run records its tokens, searches and estimated cost, per run and per accepted edition.
- **Tier 2 items:** guidelines, alerts and news found by search carry no numbers except dates until F3-07 grounds them in fetched page text (amended 2026-11-26, D3). One exception (amended 2026-12-22, PDL-153): `titulo` may carry a number that the source's own title has, as the run's search result gives it. ADR-002's rule that every number is grounded still holds: a title's number comes from the source's title, and the other fields carry none. The exception accepts that a dose the pattern list does not know ("2 jatos", "1 comprimido") passes in a `titulo` when the source's title has it. A second exception (amended 2027-01-01, PDL-236): `titulo` may carry the year that ends the item's own address after the word "atualizacao" (`…-atualizacao-2026/`), because a search result's title can leave out the year the document's headline has. The address is source data too: it must equal a search result of the same run. ADR-001's tier 2 sources do not change.
- **Untrusted input:** fetched pages and search results are data. The model has no tool that writes to the repository, and the script accepts only the fields of the output schema.

## Alternatives considered

| Option | Pros | Cons | Why not (if rejected) |
| --- | --- | --- | --- |
| Script calling the Claude API from GitHub Actions (chosen) | Reproducible, testable and versioned; the prompt and checks live in the repo; the cost is measured per run | Code to write and maintain; costs money | — |
| Grok scheduled routine (final plan) | Plan already paid for; no code | Unverified ability to reach GitHub; prompt and output outside the repo; hard to test | Replaced by Filipe's decision to move to Claude |
| Claude Code cloud scheduled task | No API cost on the subscription | Harder to pin, test and run in CI; tied to a personal account | Rejected for the pipeline; can still help during development |
| Sonnet 5.5 for both calls (the starting choice until F2-16) | One model to configure; the only model F0-08 measured | US$0.348 a run, US$4.52 a month; F2-16's Haiku search matched it for less | Replaced on 2026-11-28 by Haiku search with Sonnet writing (F2-16) |
| Haiku 5.5 for both calls | Cheapest: US$0.089 a run, US$1.16 a month (F2-16) | Filipe judged Sonnet's writing better, and he values its figures from quantitative studies | Rejected on 2026-11-28 (F2-16) |
| Sonnet 5.5 search, Haiku 5.5 writing | US$0.209 a run, US$2.72 a month (F2-16) | Pays for the stronger model on the call where Haiku did as well, and the weaker one where it did worse | Rejected on 2026-11-28 (F2-16) |
| Claude Opus 5.5 as the starting model | Strongest summaries | About twice Sonnet's cost | Filipe chose to try Sonnet first; Opus remains the fallback for the write call if the eval shows a gap |
| Open web search without a source list | No list to maintain | Weak sources and invented articles become more likely in an unreviewed site | Rejected (ADR-001) |

## Consequences

- The cost rule changes: from "zero until the domain" to "only the Claude API, up to US$30 a month, until the domain" (AGENTS.md §1 and §8). Since the domain was bought (2026-12-19), [ADR-006](0006-domain-registration.md) holds the cost rule: the API limit here is unchanged, and the domain is a separate yearly cost.
- New issues: F0-08 (cost and quality spike), F2-10 to F2-15 (App, collection, generator, grounding, budget, failure alert) and F3-05 (eval set). F0-02 and F2-06 are withdrawn. The 2026-11-26 review merged or cut several of these; each withdrawn row in `ROADMAP.md` names where its acceptance went.
- The Anthropic API key and the GitHub App private key are new secrets. Both appear in the operations guide (F2-07), with how to revoke them.
- The generation prompt and its validators are Hi-risk areas in the project's "Agent workflow" block.
- Every real API call costs money. F0-08 and any rerun outside the schedule need Filipe's go-ahead.

## Evidence

Filipe's decision in the F0-07 planning thread on 2026-11-25: Claude via the API, Sonnet first, news in the MVP, up to US$30 a month. The cost estimate in the plan (about US$10 a month on Sonnet for 13 runs) is an estimate from token assumptions, not a measurement; F0-08 replaces it with a measured figure.

The amendment comes from Filipe's decisions of 2026-11-26 on the plan review (D3, D6 and D7 in [`docs/history/plan-review-2026-11-26.md`](../history/plan-review-2026-11-26.md)): Python from the F0-08 trial, because tested code exists and the site toolchain validates the file anyway; the budget split; tier 2 items without numbers.

F0-08 measured the cost on 2026-11-27 ([`docs/spikes/F0-08-api-trial.md`](../spikes/F0-08-api-trial.md)). A two-call run with 37 candidates and 8 searches cost US$0.348, US$4.52 a month at 13 runs, and the Console billed what the script computed (US$0.49 over three runs). Filipe approved the trial edition with Sonnet 5.5 and set the edition slots; gate G0 passed. The API accepted search and structured output in one call, but the workspace's web search limit was 0 at the time, so no search ran in it; Filipe chose two calls, and how one call behaves with working search is unmeasured.

The 2026-11-28 amendment comes from F2-16 ([`docs/spikes/F2-16-haiku-trial.md`](../spikes/F2-16-haiku-trial.md)). Every mix of Haiku 5.5 and Sonnet 5.5 ran once on F0-08 run 3's candidates. Haiku's search did as well as Sonnet's (US$0.075 against US$0.198 a call), and Filipe judged Sonnet's writing better. Haiku search with Sonnet writing costs about US$0.22 a run, US$2.82 a month at 13 runs. One run per mix is one data point.

## Revisit when

- F0-08 or F3-02 measures a monthly cost above US$30, or gate G0 projects more than US$20 a month (its redesign band).
- G0 or F3-03 shows that tier 2 items need figures (F3-07).
- The eval set (F3-05) shows Sonnet falls short of what the main user needs.
- F3-02 or F3-05 shows Haiku's search missing items that Sonnet's search finds.
- Anthropic changes the price or retires either model.
