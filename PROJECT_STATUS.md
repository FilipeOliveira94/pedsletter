# Project status

Current state only; no history (that is in PRs, release notes and `docs/history/`). Updated by the PR that changes the state.

## Now

- **Open milestones:** [v0.3.0 Editions publish on schedule](https://github.com/FilipeOliveira94/pedsletter/milestone/3) (current), [v0.4.0 MVP proven in use](https://github.com/FilipeOliveira94/pedsletter/milestone/4), [v0.5.0 Browse and search editions](https://github.com/FilipeOliveira94/pedsletter/milestone/5).
- **Live:** the site on `pedsletter.pages.dev`, deployed by Cloudflare Pages on each merge to `main`, not indexable. Two editions so far (2026-11-30 and 2026-12-04), each published by the GitHub App's PR with auto-merge.
- **In progress:**
  - [PDL-42](https://github.com/FilipeOliveira94/pedsletter/issues/42), the F2-09 trial of the production schedule. It stays open until a scheduled run publishes an edition (Filipe, 2026-12-04); the next slots are Monday 2026-12-07 at 06:17 and 08:47 Brasília.
  - [PDL-117](https://github.com/FilipeOliveira94/pedsletter/issues/117), the external trigger: a Cloudflare Worker cron dispatches the scheduled runs (ADR-005, `proposed`). After it merges, Filipe creates the token and deploys the Worker (`docs/operations.md`, "External trigger"), then watches one slot; a Worker-started run that publishes also closes PDL-42.
  - Done in the trial: the low-budget dispatch, the invalid-file PR, the failure notices, the backup's stop, the new API key, an App PR that merged by itself (2026-12-04, from a manual run) and the fork evidence. ADR-003 stays `proposed` until then.

## Health

| Area | State | Note |
| --- | --- | --- |
| CI | green | `build`, `docs-lint`, `content`, `authorship` and `pr-text` on every PR |
| Deploy | automatic | Cloudflare Pages on merge to `main`; rollback in `docs/operations.md` |
| Generation | scheduled, started late or not at all | Monday, Wednesday and Friday at 06:17 Brasília, backup at 08:47; GitHub started 1 of the 4 slots on 2026-12-02 and 2026-12-04, about 6 to 9 hours late; manual dispatch works; the Cloudflare Worker trigger (PDL-117) is built, not yet deployed |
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
