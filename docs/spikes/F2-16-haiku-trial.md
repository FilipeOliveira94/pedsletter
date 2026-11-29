# F2-16 — Haiku 5.5 trial

| F2-16 | Detail |
| --- | --- |
| State | Paid calls run on 2026-11-29 (UTC); Portuguese quality waits on Filipe's read |
| Rating | Risk Hi, Size Sm |
| Script | [`spikes/F0-08/trial.py`](../../spikes/F0-08/trial.py), with the model as a flag per call (`--search-model`, `--write-model`), `--replay-write`, `--candidates-from`, and its own spend file and cap (`--spend-file`, `--cap-usd`) |
| Baseline | F0-08 run 3 (`out/20261127T221301Z`), Sonnet 5.5 for both calls ([`F0-08-api-trial.md`](F0-08-api-trial.md)) |
| Spend | Filipe authorized a US$1.25 cap for the three calls on 2026-11-28; spent US$0.303 (computed), in `out/f2-16-spend.json`. F0-08's ledger stays at US$0.494 |

## Checked before any paid call

| Question | Answer | Source |
| --- | --- | --- |
| Model ID and limits | `claude-haiku-5-5`, 1M input tokens, 128K output | Models API `GET /v1/models/claude-haiku-5-5`, models overview page |
| Structured output | Supported (`structured_outputs`) | Models API capabilities; structured outputs page |
| Effort | `low` to `max`, default `medium`; the trial sets `high`, as F0-08 did with Sonnet | Models API capabilities; effort page |
| Web search | Supported. `count_tokens` accepted `web_search_20260209` with the same `allowed_domains` list on Haiku, so the search tool is unchanged; the web search page allows a path in a domain entry (`gov.br/saude`) | Models API capabilities; web search tool page; `count_tokens` (free) |
| Prices, prompt up to 100K tokens | Input US$0.10, output US$0.50, 5-minute cache write US$0.125, cache read US$0.01 per MTok | Pricing page, read 2026-11-28 |
| Prices, prompt above 100K tokens | Input US$0.50, output US$2.50, cache write US$0.625, cache read US$0.05 per MTok. "A request's prompt length counts all of its input tokens, including cache reads and cache writes. Each request is priced on its own." | Pricing page |
| Web search | US$10 per 1,000 searches, the same as for Sonnet | Pricing page |
| Tokenizer | The run 3 write request counts 37,206 tokens on both models | `count_tokens` (free) |

The bound before each request now prices Haiku at its dearest card and estimates input as characters ÷ 2 for every model; run 3's write call had 98,584 characters and 37,206 tokens, so ÷ 3 undercounted. Bounds: US$0.111 for a Haiku write call, US$0.348 for a Haiku search call, US$0.443 for a Sonnet write call.

## Calls run

| Call | Out dir | Search | Write | Inputs |
| --- | --- | --- | --- | --- |
| Run 3 (baseline, 2026-11-27) | `20261127T221301Z` | Sonnet | Sonnet | 37 candidates, live search |
| a. Write replay | `20261129T020517Z-replay-write` | Run 3's notes | Haiku | Run 3's 37 candidates and search notes; the rebuilt request had run 3's 98,584 characters |
| b. Live run | `20261129T020634Z` | Haiku | Haiku | Run 3's 37 candidates, dated 2026-11-27; the search saw the web on 2026-11-29 |
| c. Write replay | `20261129T020924Z-replay-write` | b's notes | Sonnet | b's candidates and search notes |

Every call ended with `end_turn` and gave a valid 6-item edition. No call was refused.

## Tokens and cost per call

| Call | Model | Input tokens | Output tokens | Searches | Cost | Time |
| --- | --- | --- | --- | --- | --- | --- |
| Run 3 search | Sonnet | 14 + 28,347 cache write + 67,751 cache read | 4,025 | 8 (75 results) | US$0.198 | 94.5 s for both calls |
| Run 3 write | Sonnet | 37,206 | 7,520 | 0 | US$0.150 | (in the 94.5 s) |
| a. write | Haiku | 37,206 | 14,766 | 0 | US$0.011 | 57.4 s |
| b. search | Haiku | 12 + 63,429 cache write + 119,437 cache read | 12,108 | 6 (57 results) | US$0.136 | 133.4 s for both calls |
| b. write | Haiku | 37,110 | 20,637 | 0 | US$0.014 | (in the 133.4 s) |
| c. write | Sonnet | 37,110 | 6,775 | 0 | US$0.142 | 39.5 s |

- Haiku's write calls bill about twice Sonnet's output tokens (thinking included) and still cost a tenth as much.
- **The search call's rate card is open.** Its usage sums the server-side search loop: 182,878 input tokens, above 100K, so the script priced the whole call at the higher card (US$0.136). If each loop step is billed as its own request, every step stays under 100K and the call costs about US$0.075. The Console's billed figure for 2026-11-29 settles it: about US$0.30 for the three calls means the higher card, about US$0.24 the lower.
- Haiku's search loop re-read more context than Sonnet's (183K against 96K input tokens) with fewer searches; at Haiku's rates the searches themselves (US$0.06) are most of the call.

## Monthly cost by mix (one run × 13)

| Mix | Per run | Month | Basis |
| --- | --- | --- | --- |
| Sonnet search, Sonnet write | US$0.348 | US$4.52 | Run 3 |
| Sonnet search, Haiku write | US$0.209 | US$2.72 | Run 3's search + call a |
| Haiku search, Sonnet write | US$0.278 (US$0.217 at the lower card) | US$3.61 (US$2.82) | b's search + call c |
| Haiku search, Haiku write | US$0.150 (US$0.089 at the lower card) | US$1.95 (US$1.16) | Call b |

Every mix stays well inside the G0 band (≤ US$10) and the US$30 monthly limit. All four were run end to end, each once.

## Items ranked and placed

| Call | Ranked | Placed | Articles shared with run 3 | Tier 2 items shared with run 3 |
| --- | --- | --- | --- | --- |
| Run 3 | 10 | 3 articles, 1 guideline, 2 news, no alert | 3 of 3 | 3 of 3 |
| a. Haiku on run 3's notes | 11 | 3 articles, 1 guideline, 2 news, no alert | 2 of 3 | 3 of 3 |
| b. Haiku, both calls | 6 | 3 articles, 1 guideline, 1 alert, 1 news | 2 of 3 | 1 of 3 |
| c. Sonnet on b's notes | 10 | 3 articles, 1 guideline, 1 alert, 1 news | 2 of 3 | 1 of 3 |

- Given the same notes, Haiku placed the same tier 2 items as Sonnet and two of its three articles (a against run 3), and Sonnet placed five of Haiku's six items (c against b). The two models rank alike.
- Haiku's search found an alert (24 days old) and a guideline one day old; run 3 found no alert and a guideline at the 60-day edge. The search ran two days later than run 3's, so its tier 2 results are not strictly comparable.
- Haiku's write call in b ranked only 6 items, exactly the edition's size. A dropped item would leave the edition short; F2-12's prompt or the minimum of 3 covers it.
- Run 3's and b's search results came mostly from `sbp.com.br` and `gov.br`. b had fewer FDA and AAP results (1 and 0, against 8 and 8). Both runs returned some state and city `gov.br` hosts outside the `gov.br/saude` and `gov.br/anvisa` paths. None of them was placed, and F2-11 pins tier 2 domains to one host.

## Pre-checks

| Check | Run 3 | a | b | c |
| --- | --- | --- | --- | --- |
| Links from the run and on the allow list | 6 of 6 | 6 of 6 | 6 of 6 | 6 of 6 |
| Links that answered | 5; AAP News 403 | 5; the same AAP page 403 | 6 | 6 |
| Tier 1 numbers not found in the abstract | 6 in one article, all decimals the abstract writes with a middle dot (F0-08's known false positive) | 0 | 4 in the same article, the same false positive | 6, the same |
| Tier 2 numbers other than dates | 0 | 0 | 0 | 0 |
| Dose screen | The word "dose" with no number, unattributed | The word "dose" with no number ("dose única"), unattributed | None | "dose" with no number, attributed |
| Block-list terms, editions and run files (`scripts/authorship_check.py --html`) | Passed | Passed | 1 finding in `search_notes.txt`, none in the edition | Passed |

- `AUTHORSHIP_BLOCKED_NAMES` was not set locally, so the check ran with a placeholder value: the term list ran and the blocked names did not.
- **b's finding:** Haiku's search notes name a physician with a title, taken from an SBP news page on a training webinar. The notes are git-ignored and never committed, and neither b's edition nor c's carries the name. Sonnet's run 3 notes had none. F2-13's names check runs on every field of the edition, not on the notes, so a name in the notes reaches a PR only if the write call copies it into an item.
- No pre-check found a problem Haiku added. a's 0 missing numbers mean Haiku's summary of that article left out the decimals Sonnet carried, not that the middle-dot reading is fixed (F2-13).

## Portuguese quality

Waits on Filipe's read of the three new editions (`edition.md` in the a, b and c out dirs) beside run 3's. This report quotes no edition text.

| Edition | Filipe's read |
| --- | --- |
| a. Haiku write, run 3's notes | Pending |
| b. Haiku, both calls | Pending |
| c. Sonnet write, Haiku's notes | Pending |

## Recommendation (pending the read)

- On cost, Haiku for both calls is cheapest (US$1.95 a month, or US$1.16 at the lower card), and Haiku writing is the bigger saving: the write call drops from US$0.150 to about US$0.012 on the same input.
- On ranking and pre-checks, one run each shows no loss. Haiku's search found the only alert of the four editions, and also put a named physician into its notes.
- If Filipe's read finds Haiku's Portuguese as good as Sonnet's, the trial supports Haiku for both calls. If only the search holds up, Haiku search with Sonnet writing is next. If neither holds up, Sonnet stays.
- Every option is a saving of US$0.9 to US$3.4 a month against a US$30 limit. Quality decides it, not cost.
- A switch follows ADR-004: Filipe amends it, and F2-12 sets the model in `src/config/`. F3-02 measures two weeks of runs on the chosen model.

## Limitations

- One call per mix is one data point.
- b's search ran two days after run 3's, so its tier 2 results differ for two reasons: the model and the web.
- The search call's rate card rests on the Console's billed figure (see above).
- The blocked names did not run; the term list did.
