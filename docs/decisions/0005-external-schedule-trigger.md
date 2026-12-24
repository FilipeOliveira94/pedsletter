# ADR-0005: External trigger for the generation schedule

| ADR-0005 | Detail |
| --- | --- |
| State | `approved` |
| Opened | 2026-12-07 |
| Decided | 2026-12-09 (Filipe, after the first Worker-started slot) |
| Owner | Repository owner |
| Index ID | ADR-005 |
| Related issues | PDL-117 (#117), PDL-42 (F2-09) |
| Replaces | — |
| Replaced by | — |

## Context and problem

The Generate edition workflow runs on GitHub's scheduler: Monday, Wednesday and Friday at 06:17 Brasília, with a backup at 08:47 (F2-09). In the F2-09 trial GitHub started 2 of the 6 production slots, both 6 to 9 hours late, and neither 2026-12-07 slot had started by 11:30 Brasília. GitHub documents that scheduled runs may be delayed or dropped under load. An edition that depends on GitHub's cron does not come out on schedule.

## Decision

A Cloudflare Worker with two cron triggers (`workers/schedule-trigger/`) dispatches `generate.yml` on `main` at the same slots through GitHub's workflow dispatch API, with the input `trigger=schedule`. The run takes the run-name "Generate edition (external schedule)", and the run guard counts it as a scheduled run: it stops when an earlier scheduled run of either kind started that day, and a later GitHub cron run that day stops because of it. A plain manual dispatch (`trigger=manual`, the default) keeps skipping that check. GitHub's crons stayed as the fallback until 2026-12-12 (see Notes).

The Worker authenticates with a fine-grained personal access token, limited to this repository and to Actions read and write (plus the Metadata read-only that GitHub adds to every token), stored only as the Worker secret `GITHUB_TOKEN`. The owner creates the token and deploys the Worker; agents never deploy. Operation, renewal and removal: [`docs/operations.md`](../operations.md), "External trigger".

New technology (AGENTS.md §5):

- **Cloudflare Workers:** what it is for is to run a few lines of JavaScript on a cron, outside GitHub. Cost: none. The site is already on Cloudflare Pages, so the account exists, and the Workers Free plan covers the use: 5 cron triggers per account (this uses 2), 100,000 requests a day (this makes 6 a week), 10 ms of CPU per cron invocation (the dispatch waits on the network, which is not CPU time). The Free plan never bills: over a limit, Cloudflare refuses the request. Workers Logs is included on the Free plan (0.5 GB a day, 7 days' retention; extra ingestion is not available, so it cannot bill either).
- **Wrangler:** Cloudflare's CLI, used by the owner to deploy, set the secret and read logs. It is not a project dependency: `npx --yes wrangler@4.166.0`, pinned, run by hand. Cost: none.

## Alternatives considered

| Option | Pros | Cons | Why not (if rejected) |
| --- | --- | --- | --- |
| Cloudflare Worker cron + dispatch (chosen) | Free; account already exists; a scheduler outside GitHub's; the source lives in the repository | A second platform to watch; a long-lived token outside GitHub | — |
| Keep GitHub's crons only | Nothing new | 2 of 6 slots started in the trial, 6 to 9 h late | Does not meet the schedule |
| More GitHub crons at other minutes | Nothing new | The trial's 10-minute probe started 0 of about 24 runs; same scheduler, same drops | Does not fix the cause |
| The GitHub App's key in the Worker, minting a token per call | Short-lived token per dispatch | Puts the App's private key, which can publish, on a second platform; more code (JWT signing) | Wider blast radius than an Actions-only token |
| A paid scheduler or a VPS cron | Reliable | Costs money (ADR-004: no cost beyond the Claude API) | Cost |

## Consequences

- Scheduled runs start at the slot, as long as Cloudflare's cron and GitHub's dispatch API answer.
- A failed dispatch starts nothing: the backup Worker cron tries again; when both fail, the owner dispatches by hand. The owner sees the failure as a missing "(external schedule)" run in the Actions list and the error in Workers Logs; the Worker sends no alert of its own.
- A failed run started by the Worker still counts as the day's scheduled run, as a failed GitHub cron run did before: later scheduled runs stop in the guard, and the owner dispatches by hand.
- The token expires (the owner sets about one year) and must be renewed before then; an expired token makes the dispatches fail with HTTP 401, and no scheduled run starts until it is renewed.
- A leaked token can dispatch this repository's workflows, manual runs included, and cancel or disable them; each run is bounded by the guard, the per-run cap and the API account's monthly limit. Revocation is in the operations guide.
- `gh workflow disable generate.yml` still pauses everything: the Worker's dispatch then fails with HTTP 422.

## Evidence

- Guard, workflow and Worker tests: `tests/test_run_guard.py` (`ExternalTrigger`), `tests/test_workflows.py` (trigger input, run-name, Worker crons equal to the workflow's), `tests/schedule-trigger.test.mjs` (the request, errors without the token, no HTTP handler). PDL-117 PR.
- `npx wrangler@4.166.0 deploy --dry-run` bundled the Worker with the four variables and no warning.
- Cloudflare's limits and pricing pages (cron triggers per account, Free plan request and CPU limits, Workers Logs allowance), read on 2026-12-07.
- First slot after the owner's deploy, Wednesday 2026-12-09: the Worker's 06:17 Brasília cron dispatched run 48269224873, which published the edition (App PR #125 merged by itself at 06:22); the 08:47 backup dispatch (run 48294884990) stopped in the guard in 5 seconds with no paid call. [Publishing epic](../epics/publishing.md), "Reports".

## Review when

- A Worker-started slot fails to appear, or GitHub's scheduler proves reliable again.
- Cloudflare changes the Free plan's cron or logs terms.
- The slots change (the Worker's crons must change with the workflow's; a test checks they are equal).

## Notes

Becomes `approved` with the owner's decision once a Worker-started slot has been observed.

2026-12-12 (Filipe): GitHub's crons are removed from `generate.yml`, so the Worker is the only schedule. Friday 2026-12-11's cron started at 01:31 Brasília on Saturday; the guard dates a run by its start, took it as a new day, and it published an extra edition. Since then a failed dispatch is retried only by the 08:47 backup, an expired token starts no scheduled run, and the slots live only in `wrangler.toml`.

2026-12-24 (Filipe): the backup cron moves from 08:47 to 07:17 Brasília (10:17 UTC).
