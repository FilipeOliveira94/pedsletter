# Publishing

Epic issue: [PDL-102](https://github.com/FilipeOliveira94/pedsletter/issues/102) · Slug: `publishing`
Its issues are the epic issue's sub-issues on GitHub; this doc does not list them.

## Definition

Runs the path from a validated edition file to the live site: App PR, auto-merge, schedule, withdrawal and run reports.

## Decisions

- 2026-11-27: editions are published by a PR that the project's GitHub App opens and GitHub's auto-merge merges once the `main` ruleset's required checks pass; no workflow merges ([ADR-003](../decisions/0003-publishing-format-and-path.md), `proposed` until F2-09).
- 2026-11-26: waiver W1 let phase 2 issues start before phase 1 closed, with Filipe merging the first editions by hand. It ended on 2026-11-30, when the first App PR (#37) merged by itself ([`docs/history/waivers.md`](../history/waivers.md)).
- 2026-11-30: the App has contents, pull requests and issues access, the last only for the drop report. Its private key is a secret of the `publishing` environment, read only by the generation workflow's `publish` and `report` jobs (F2-05 PRs #36 and #38, F2-19 PR #95).
- 2026-11-30: the schedule is Monday, Wednesday and Friday at 06:17 Brasília, with a backup at 08:47 that stops when the day's edition exists (F2-09, PR #89).
- 2026-11-30: Filipe accepted GitHub's documented notice rules for App PR checks and scheduled runs.
- 2026-12-02: the upload page (F7-06, #71) is not planned: the App publishes every edition by itself.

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

## Limitations

- A failed scheduled run is not retried: the backup stops when a scheduled run already ran that day, so Filipe dispatches by hand after a failure.
- GitHub starts this workflow's scheduled runs late or not at all (F2-09 trial above). A late run still publishes that day's edition; when both slots are dropped there is none, and Filipe dispatches by hand.
- A failing check notifies the PR author, which is the App. The owner assignment notifies Filipe when the PR opens.

## Risks

- Anything that publishes reaches readers without review (`hi:deploy`).
- The App private key and the API key: rotation in [`docs/operations.md`](../operations.md) (`hi:secrets`).
- Each scheduled run is paid (`hi:spend`).
