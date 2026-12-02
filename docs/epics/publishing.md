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

## Limitations

- A failed scheduled run is not retried: the backup stops when a scheduled run already ran that day, so Filipe dispatches by hand after a failure.
- A failing check notifies the PR author, which is the App. The owner assignment notifies Filipe when the PR opens.

## Risks

- Anything that publishes reaches readers without review (`hi:deploy`).
- The App private key and the API key: rotation in [`docs/operations.md`](../operations.md) (`hi:secrets`).
- Each scheduled run is paid (`hi:spend`).
