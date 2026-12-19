# Project status

Current state only; no history (that is in PRs, release notes and `docs/history/`). Updated by the PR that changes the state.

## Now

- **Open milestones:** [v0.3.0 Editions publish on schedule](https://github.com/FilipeOliveira94/pedsletter/milestone/3) (current), [v0.4.0 MVP proven in use](https://github.com/FilipeOliveira94/pedsletter/milestone/4), [v0.5.0 Browse and search editions](https://github.com/FilipeOliveira94/pedsletter/milestone/5).
- **Live:** the site on `pedsletter.pages.dev`, deployed by Cloudflare Pages on each merge to `main`, not indexable. Four editions so far (2026-11-30, 12-04, 12-07 and 12-09), each published by the GitHub App's PR with auto-merge.
- **External trigger live:** a Cloudflare Worker cron on the Workers Free plan dispatches the scheduled runs (ADR-005, `approved`). Its first slot, Wednesday 2026-12-09, published the edition at 06:17 Brasília, and its 08:47 backup stopped in the guard ([publishing](docs/epics/publishing.md), "Reports").
- **In progress:** [PDL-42](https://github.com/FilipeOliveira94/pedsletter/issues/42), the F2-09 trial of the production schedule. It stays open until Friday 2026-12-11's slot (Filipe, 2026-12-09). ADR-003 stays `proposed` until it closes.

## Health

| Area | State | Note |
| --- | --- | --- |
| CI | green | `build`, `docs-lint`, `content`, `authorship` and `pr-text` on every PR |
| Deploy | automatic | Cloudflare Pages on merge to `main`; rollback in `docs/operations.md` |
| Generation | scheduled, verified on one slot | Monday, Wednesday and Friday at 06:17 Brasília, backup at 08:47, started by the Cloudflare Worker, the only schedule (GitHub's crons removed 2026-12-12); manual dispatch works |
| Spend | within cap | About US$0.19–0.28 a run measured; per-run cap US$1.00; US$30 a month for every API run (ADR-004); the domain, about R$40 a year (ADR-006) |
| Domain | registered, not in use | `pedsletter.com.br` at registro.br, expires 2027-12-19, DNS on registro.br; PDL-81 points it at the site |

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
