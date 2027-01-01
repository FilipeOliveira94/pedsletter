# Publishing

Epic issue: [PDL-102](https://github.com/FilipeOliveira94/pedsletter/issues/102) · Slug: `publishing`
Its issues are the epic issue's sub-issues on GitHub; this doc does not list them.

## Definition

Runs the path from a validated edition file to the live site: App PR, auto-merge, schedule, withdrawal and the monthly review.

## Decisions

- 2026-11-27: editions are published by a PR that the project's GitHub App opens and GitHub's auto-merge merges once the `main` ruleset's required checks pass; no workflow merges ([ADR-003](../decisions/0003-publishing-format-and-path.md), approved 2026-12-19 after the F2-09 trial).
- 2026-11-26: waiver W1 let phase 2 issues start before phase 1 closed, with Filipe merging the first editions by hand. It ended on 2026-11-30, when the first App PR (#37) merged by itself ([`docs/history/waivers.md`](../history/waivers.md)).
- 2026-11-30: the App has contents, pull requests and issues access, the last only for the drop report. Its private key is a secret of the `publishing` environment, read only by the generation workflow's `publish` and `report` jobs (F2-05 PRs #36 and #38, F2-19 PR #95). The issues part ended with PDL-241 (2026-12-31, below).
- 2026-11-30: the schedule is Monday, Wednesday and Friday at 06:17 Brasília, with a backup at 08:47 that stops when the day's edition exists (F2-09, PR #89).
- 2026-11-30: Filipe accepted GitHub's documented notice rules for App PR checks and scheduled runs.
- 2026-12-02: the upload page (F7-06, #71) is not planned: the App publishes every edition by itself.
- 2026-12-07: a Cloudflare Worker cron starts the scheduled runs, because GitHub's scheduler started few of them in the F2-09 trial. It dispatches `generate.yml` on `main` at 06:17 and 08:47 Brasília with `trigger=schedule`, which the run guard counts as a scheduled run; GitHub's crons stay as the fallback. Its token is fine-grained, this repository and Actions read and write only, and lives only as a Worker secret. Cost none, on the Workers Free plan ([ADR-005](../decisions/0005-external-schedule-trigger.md), approved 2026-12-09 after its first slot; PDL-117). Operation: [`docs/operations.md`](../operations.md), "External trigger".
- 2026-12-12: GitHub's crons are removed from `generate.yml`; the Worker is the only schedule (Filipe). Friday 2026-12-11's cron started at 01:31 Brasília on Saturday, the guard took it as a new day, and it published an extra 2026-12-12 edition (App PR #130), deleted in the same PR as the crons.
- 2026-12-19: the F2-09 trial closes (PDL-42) and ADR-003 is approved (Filipe). The acceptance's "runs on schedule" is met by the Worker's dispatches (ADR-005), which replaced the cron inside `generate.yml`; the workflow's only trigger is `workflow_dispatch`, from the Worker or by hand.
- 2026-12-24: the backup moves from 08:47 to 07:17 Brasília, and Dependabot to Saturday (Filipe). It takes effect when Filipe deploys the Worker.
- 2026-12-31: one monthly review replaces the check of each edition and of each dropped item (Filipe, PDL-241). A run opens no issue for its drops, and the `report` job is gone, so the App needs contents and pull requests only. The review counts failed runs, missed dates, drops by reason, withdrawals and cost, and reads one edition against its sources ([`docs/operations.md`](../operations.md), "Monthly review"). A failed run still reaches Filipe by GitHub's e-mail; an edition the gate drops whole is a failed run.

## Reports

- 2026-11-30, first App PR (#37): opened by `pedsletter-bot`, signed by GitHub, auto-merged 43 seconds after it opened, and deployed by Cloudflare Pages.
- 2026-11-30 drills (F2-07): an edition withdrawn by following only the operations guide, and the API key revoked and replaced.
- 2026-12-01 to 2026-12-04, F2-09 trial (PRs #89, #90, #111 and #112):
  - A low-budget dispatch (`cap_usd=0.01`) stopped before its first request, cost US$0 and opened no PR; GitHub e-mailed Filipe the failure notice.
  - An edition with no `artigos`, in a PR with auto-merge on, failed `content` (and `build`, which `authorship` and Cloudflare Pages build on) and stayed open; nothing reached the site, and GitHub e-mailed Filipe the failure notice.
  - GitHub started 1 of the 4 production slots on Wednesday 2026-12-02 and Friday 2026-12-04 (Friday's, at 14:56 Brasília, about 6 to 9 hours late), 1 of 2 one-off crons on Friday afternoon (17 to 47 minutes late) and none of about 24 runs of a 10-minute probe. GitHub's status page showed no incident at those times, and the owner's other repositories' schedules ran.
  - The late Friday run stopped at its first request with HTTP 401: the new `generation` key had been stored wrong. Cost US$0. The later scheduled run stopped in the guard ("scheduled run #4 already ran"), as designed.
  - After Filipe stored the key again, a manual run wrote the 2026-12-04 edition for US$0.2723, and its App PR (#113) merged by itself 4 minutes after the run started.
  - Fork PRs, from GitHub's documentation and the repository's settings: a fork PR's workflows get no secret ("With the exception of `GITHUB_TOKEN`, secrets are not passed to the runner when a workflow is triggered from a forked repository") and a read-only `GITHUB_TOKEN`; only people with write permission can turn on auto-merge, and Filipe is the only collaborator; no workflow runs on `pull_request_target`; the `generation` and `publishing` environments accept only `main`; first-time contributors' workflows wait for approval; the `main` ruleset has no bypass and requires `build`, `docs-lint`, `authorship` and `content`.
- 2026-12-07 (Monday), before the external trigger: GitHub's crons started neither morning slot. A manual dispatch at 15:00 Brasília (run 47885576295) published the edition, and its App PR (#119) merged by itself 4 minutes later. GitHub's crons then started about 13 hours late, at 19:50 and 21:47 Brasília (runs 47938358924 and 47956959112), and the guard stopped both within 5 to 7 seconds because the day's edition existed; `publish` and `report` were skipped.
- 2026-12-09 (Wednesday), first slot of the external trigger (PDL-117), with the Worker on the Workers Free plan:
  - The Worker's 06:17 Brasília cron dispatched run 48269224873, "Generate edition (external schedule)", at 06:17. It generated and published the edition, and its App PR (#125) merged by itself at 06:22.
  - The Worker's 08:47 backup dispatched run 48294884990 at 08:47. The guard stopped it in 5 seconds, with no paid call; `publish` and `report` were skipped.
- 2026-12-11 to 2026-12-18, the Worker's next four slots (PDL-42), each "Generate edition (external schedule)" at 06:17 and 08:47 Brasília:

  | Slot | 06:17 run → App PR (merged by itself) | 08:47 backup |
  | --- | --- | --- |
  | Fri 2026-12-11 | 48752698095 → #128, merged 06:21 | 48776280655, stopped in the guard |
  | Mon 2026-12-14 | 49252593820 → #133, merged 06:22 | 49279011285, stopped in the guard |
  | Wed 2026-12-16 | 49762200007 → #135, merged 06:21 | 49789253219, stopped in the guard |
  | Fri 2026-12-18 | 50264742311 → #136, merged 06:21 | 50288783456, stopped in the guard |

  Each backup ended in 10 to 18 seconds with `publish` and `report` skipped; the 12-18 log reads "run guard: src/content/posts/2026-12-18-resumo.md is already on main; nothing to do". The 2026-12-12 edition (#130) came from a late GitHub cron, not the Worker, and was deleted with the crons (#131, "Decisions").
- 2026-12-19, F2-09 acceptance (PDL-42), each line against its evidence: schedule and manual dispatch only, the Worker slots above and run 47885576295; `concurrency` group `generate` without cancelling and `timeout-minutes` on every job, `generate.yml`; the backup exits, the runs above; a real edition with no manual edit, App PRs #125, #128, #133, #135 and #136; invalid file parked, low budget, fork and forced-failure notice, the 2026-12-01 to 12-04 entry above. The fork line rests on GitHub's documented rules and the repository's settings, not on a live fork PR.

## Limitations

- A failed scheduled run is not retried: the backup stops when a scheduled run already ran that day, so Filipe dispatches by hand after a failure.
- The external trigger (PDL-117) is the only schedule: the workflow has no GitHub cron. When both Worker dispatches of a slot fail, there is no edition until Filipe dispatches by hand.
- External trigger: a failed run it started still counts as the day's scheduled run, so the backup stops in the guard and Filipe dispatches by hand, as after any failed scheduled run. A failed dispatch starts nothing and sends no alert: it shows as a missing "Generate edition (external schedule)" run and an error in Workers Logs. The token expires (about a year) and needs renewing; until it is, no scheduled run starts.
- The slots live in the Worker's `wrangler.toml` (`tests/test_workflows.py` checks them), and a merged change to the Worker reaches Cloudflare only when Filipe deploys it.
- A failing check notifies the PR author, which is the App. The owner assignment notifies Filipe when the PR opens.

## Risks

- Anything that publishes reaches readers without review (`hi:deploy`).
- The App private key, the API key and the external trigger's token: rotation in [`docs/operations.md`](../operations.md) (`hi:secrets`).
- Each scheduled run is paid (`hi:spend`).
