# F2-17 — Three recorded windows through the gate

| F2-17 | Detail |
| --- | --- |
| State | Run on 2026-11-29. Acceptance **not met**: one false block (a shortened year range), proposed as its own issue |
| Rating | Risk Hi (expected Hi), Size Md (expected Sm: about 550 lines with tests) |
| Runner | [`pipeline/batch_windows.py`](../../pipeline/batch_windows.py), `make batch-windows BATCH_ARGS=…`: `import`, `window`, `submit`, `results`, `gate` |
| Spend | US$0.303 counted by the script: one search call US$0.067, one Message Batch of three write calls US$0.236 at the batch rate. Filipe's go-ahead was about US$0.40 |
| Evidence | Local and git-ignored, `pipeline/out/F2-17/`: each window's inputs, the model output, `selection.json`, `metrics.json` and the editions that passed. This page carries the counts |

## How it ran

- **Windows.** F0-08 run 3 (2026-11-27, 37 candidates, 75 search results, Sonnet 5.5 search), the F2-12 live run (2026-11-29, 40 candidates after the fictional injected candidate was left out on Filipe's decision, 48 results), and a new window (2026-11-29, 40 candidates, 56 results, Haiku 5.5 search with 6 billed searches and 2 search errors, US$0.067).
- **Batch.** The three write requests were built by `generate.build_write_request`, so they had the production model, effort, `max_tokens` and schema. Their worst case at the batch rate, US$0.717, was reserved against the US$1.00 per-run cap before the batch was sent. At the standard rate the same three bounds would pass the cap. The batch discount is 50% on input and output tokens (pricing page, read 2026-11-29; Sonnet 5.5 batch input US$1, output US$5 per MTok).
- **Batch time.** Submitted 21:43:32 UTC and ended 21:45:48 UTC, 2 min 16 s. Structured output and effort were accepted inside a batch request.
- **Gate.** `edition.build` ran on each saved output with live links: the F2-13 grounding, numbers, doses, names and raw HTML checks, then the links, the slots and the edition fields.

## Per window

| Window | Input tokens | Output tokens | Cost (batch) | Ranked | Placed | Dropped | Outcome |
| --- | --- | --- | --- | --- | --- | --- | --- |
| F0-08 run 3 | 45,338 | 6,831 | US$0.0795 | 9 | 6 | 1 | Edition written |
| F2-12 live | 49,832 | 5,485 | US$0.0773 | 7 | 6 | 1 | Edition written |
| New window | 49,782 | 5,897 | US$0.0793 | 8 | 6 | 1 | No edition: edition summary |

The F0-08 run 3 write call cost US$0.150 at the standard rate on 2026-11-27, with 37,206 input tokens. At the batch rate it now costs US$0.0795 with 45,338; the request now also carries the run's search results (F2-13).

Message IDs: `msg_011ChXx2v9gqbiEJGXcPRZJr` (F0-08 run 3), `msg_011ChXx2v5De6ak8DeUYqNRk` (F2-12 live), `msg_011ChXx2v6TcJfuaeoBBQ8mu` (new window); batch `msgbatch_01T1U6PkCr26uNFa5v3TAYTb`; search `msg_011ChXwgtrzM9frNbW4JK2Ya`.

## What dropped, and why

| Window | Item | Reason | Judged |
| --- | --- | --- | --- |
| All three | Article `10.1136/bmj-2026-101236` (prenatal ADHD drugs, Scandinavian cohort) | `content: N number(s) in oQueFoiFeito not in the abstract` | **False block** for 2021: the abstract writes the birth years as "2000-21", and the summary wrote them out as 2000 and 2021. The number check does not expand a shortened year range |
| F0-08 run 3 | Same item | The second number is "3,6 milhões" | True block: a rounding of the abstract's 3 643 376, so a number not in the article. The other two windows wrote 3 643 376 or 3.643.376, and both passed |
| New window | Edition summary (`resumo`) | `edition fields: 1 number(s) in resumo neither a date nor in a placed article` | True block: the summary wrote "6 a 11 anos" for a trial whose title and abstract say "6 to <12 years". The 11 is derived, not in the article |

Nothing else dropped. No dose, name or raw HTML was found. Every tier 2 item matched one of the run's search results by URL and title; the title check (a risk named in F2-13) dropped nothing. One link note: `publications.aap.org` refused the script (403) and passed as refused, as F2-13 decided. No link failed, so no drop was put down to the network.

## Verdict

The acceptance asks that every item pass the gate without manual correction. Two of the three blocks are right under the content rule, and one is not. The false block repeats in all three windows, since the model always writes the year range out. The new window's summary block is right, but it cost a whole edition for one derived number in the summary.

Proposed follow-up, for Filipe to open:

1. The number check reads a shortened year range ("2000-21", "2000–21") as both full years. A fixture from this item: "nascidas entre 2000 e 2021" passes against "born in 2000-21", and the saved batch outputs are re-gated with `make batch-windows BATCH_ARGS=gate` at no cost.
2. Optionally, the write prompt tells the model to copy ranges and counts as the article writes them ("6 a <12 anos", never "6 a 11"; no rounding). This is a prompt change, so it is measured on an eval run.

F2-17 stays open until the first fix passes the saved outputs again with no new paid call, as the plan says.

## Operational notes

- The `pedsletter` workspace's Message Batches rate limit was 0 requests per minute, so the first `submit` got a 429 and no batch was created. Filipe raised it. The limit also counts status reads and the results download, so `results` waits and retries on a 429 (reads are free).
- `submit` refuses to send a second batch from the same folder, and a failed create leaves a note in `batch.json` to check the Console first.
