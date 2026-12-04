# Project status

Current state only; no history (that is in PRs, release notes and `docs/history/`). Updated by the PR that changes the state.

## Now

- **Open milestones:** [v0.3.0 Editions publish on schedule](https://github.com/FilipeOliveira94/pedsletter/milestone/3) (current), [v0.4.0 MVP proven in use](https://github.com/FilipeOliveira94/pedsletter/milestone/4), [v0.5.0 Browse and search editions](https://github.com/FilipeOliveira94/pedsletter/milestone/5).
- **Live:** the site on `pedsletter.pages.dev`, deployed by Cloudflare Pages on each merge to `main`, not indexable. One edition so far (2026-11-30), published by the GitHub App's PR with auto-merge.
- **In progress:**
  - [PDL-42](https://github.com/FilipeOliveira94/pedsletter/issues/42), the F2-09 trial of the production schedule. The code is merged (#89), but no scheduled run has started: the Actions history shows no `schedule` event on Wednesday 2026-12-02 or Friday 2026-12-04, at 06:17 or at 08:47 Brasília, though the workflow was turned off and on in between. A temporary `schedule-probe.yml` (every 10 minutes, it only prints the time) tells a GitHub-side fault from one in Generate edition's registration; two temporary crons in `generate.yml` run the scheduled trial on Friday 2026-12-04 at 16:07 Brasília, with its backup at 16:37. The probe and the two crons are removed once the result is recorded.
  - Done in the trial: the low-budget dispatch (stopped at the cap with no request, US$0) and the invalid-file PR (held open by the failing `content` check); GitHub e-mailed Filipe a failure notice for each. Still to do: a scheduled run, the backup run's stop and the fork check. The trial record sets ADR-003 to `approved`.

## Health

| Area | State | Note |
| --- | --- | --- |
| CI | green | `build`, `docs-lint`, `content`, `authorship` and `pr-text` on every PR |
| Deploy | automatic | Cloudflare Pages on merge to `main`; rollback in `docs/operations.md` |
| Generation | scheduled, never started by GitHub so far | Monday, Wednesday and Friday at 06:17 Brasília, backup at 08:47; manual dispatch works |
| Spend | within cap | About US$0.19–0.28 a run measured; per-run cap US$1.00; US$30 a month for everything (ADR-004) |

## Waiting on Filipe

- [PDL-47](https://github.com/FilipeOliveira94/pedsletter/issues/47) (`needs:filipe`): starts only when Filipe says so.
- [PDL-83](https://github.com/FilipeOliveira94/pedsletter/issues/83) (`needs:filipe`): the clinical review starts the public release, only on Filipe's decision.
- Two closes after the epics migration:
  - [#46](https://github.com/FilipeOliveira94/pedsletter/issues/46), done by PR #95;
  - [#71](https://github.com/FilipeOliveira94/pedsletter/issues/71), not planned.

## Known limits

- A failed scheduled run is not retried; Filipe dispatches by hand ([publishing](docs/epics/publishing.md)).
- Two gaps in the gate ([gate](docs/epics/gate.md)):
  - It passes a 403 from `publications.aap.org` and `cdc.gov`.
  - Its title check is tested offline only.
- Doses are marked in edition bodies and the feed, not yet in titles or the home summary ([PDL-107](https://github.com/FilipeOliveira94/pedsletter/issues/107)).
- Until F3-03 (PDL-49), only Filipe's read catches an error that got past the checks ([validation](docs/epics/validation.md)).
