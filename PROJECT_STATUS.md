# Project status

Current state only; no history (that is in PRs, release notes and `docs/history/`). Updated by the PR that changes the state.

## Now

- **Open milestones:** [v0.4.0 First calculator on its own domain](https://github.com/FilipeOliveira94/pedsletter/milestone/4) (current), [v0.5.0 Browse, search and proven use](https://github.com/FilipeOliveira94/pedsletter/milestone/5), [v0.6.0 More bedside calculators](https://github.com/FilipeOliveira94/pedsletter/milestone/6).
- **Live:** the site on `pedsletter.com.br` (`http://`, `www.` and `pedsletter.pages.dev` redirect there), deployed by Cloudflare Pages on each merge to `main`, not indexable. Eight editions so far (2026-11-30 to 12-18), each published by the GitHub App's PR with auto-merge (ADR-003, `approved`).
- **Schedule live:** a Cloudflare Worker cron on the Workers Free plan dispatches the scheduled runs (ADR-005, `approved`). Its five slots from 2026-12-09 to 12-18 each published the edition at 06:17 Brasília, and each 08:47 backup stopped in the guard ([publishing](docs/epics/publishing.md), "Reports").

## Health

| Area | State | Note |
| --- | --- | --- |
| CI | green | `build`, `docs-lint`, `content`, `authorship` and `pr-text` on every PR |
| Deploy | automatic | Cloudflare Pages on merge to `main`; rollback in `docs/operations.md` |
| Generation | scheduled, verified on five slots | Monday, Wednesday and Friday at 06:17 Brasília, backup at 08:47, started by the Cloudflare Worker, the only schedule (GitHub's crons removed 2026-12-12); manual dispatch works |
| Spend | within cap | About US$0.19–0.28 a run measured; per-run cap US$1.00; US$30 a month for every API run (ADR-004); the domain, about R$40 a year (ADR-006) |
| Domain | in use | `pedsletter.com.br` at registro.br, expires 2027-12-19; DNS on Cloudflare's Free plan; HTTPS with HSTS; `make domain-check` probes the redirects (PDL-81) |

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
