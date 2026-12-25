# Project status

Current state only; no history (that is in PRs, release notes and `docs/history/`). Updated by the PR that changes the state.

## Now

- **Open milestone:** [v0.5.0 Better editions that readers help shape](https://github.com/FilipeOliveira94/pedsletter/milestone/5). [v0.6.0 More bedside calculators](https://github.com/FilipeOliveira94/pedsletter/milestone/6) is delivered, ahead of v0.5.0.
- **Live:** the site on `pedsletter.com.br` (`http://`, `www.` and `pedsletter.pages.dev` redirect there), deployed by Cloudflare Pages on each merge to `main`, indexed without review since PDL-86 (ADR-0007), with the domain verified in Google Search Console (PDL-150). Eleven editions so far (2026-11-30 to 12-25), each published by the GitHub App's PR with auto-merge (ADR-003, `approved`).
- **Calculators:** body surface area (`/calculadoras/superficie-corporal/`), BMI (`/calculadoras/imc/`), maintenance fluids (`/calculadoras/hidratacao-manutencao/`), newborn weight loss (`/calculadoras/perda-de-peso-rn/`), preterm corrected age (`/calculadoras/idade-corrigida/`), mid-parental target height (`/calculadoras/altura-alvo/`) and estimated GFR (`/calculadoras/tfg-schwartz/`), `noindex` and linked only from each other until the reference section (PDL-72). None is clinically validated ([reference-section](docs/epics/reference-section.md)).
- **Schedule live:** a Cloudflare Worker cron on the Workers Free plan dispatches the scheduled runs (ADR-005, `approved`). Its five slots from 2026-12-09 to 12-18 each published the edition at 06:17 Brasília, and each 08:47 backup stopped in the guard ([publishing](docs/epics/publishing.md), "Reports").

## Health

| Area | State | Note |
| --- | --- | --- |
| CI | green | `build`, `docs-lint`, `content`, `authorship` and `pr-text` on every PR |
| Deploy | automatic | Cloudflare Pages on merge to `main`; rollback in `docs/operations.md` |
| Generation | scheduled, verified on five slots | Monday, Wednesday and Friday at 06:17 Brasília, backup at 07:17, started by the Cloudflare Worker, the only schedule (GitHub's crons removed 2026-12-12); manual dispatch works |
| Spend | within cap | About US$0.19–0.28 a run measured; per-run cap US$1.00; US$30 a month for every API run (ADR-004); the domain, about R$40 a year (ADR-006) |
| Domain | in use | `pedsletter.com.br` at registro.br, expires 2027-12-19; DNS on Cloudflare's Free plan; HTTPS with HSTS; `make domain-check` probes the redirects (PDL-81) |

## Waiting on Filipe

- Deploy the schedule Worker, so the backup runs at 07:17 instead of 08:47 (`docs/operations.md`, "Deploy").
- [PDL-83](https://github.com/FilipeOliveira94/pedsletter/issues/83) (`needs:filipe`): the clinical review starts the public release, only on Filipe's decision.
- Milestone v0.6.0: close it after PDL-213's PR merges.

## Known limits

- BMI and body surface area can show a result that is exactly a half one digit too low (12 kg and 80 cm shows 18,7 instead of 18,8), until [PDL-221](https://github.com/FilipeOliveira94/pedsletter/issues/221).
- A failed scheduled run is not retried; Filipe dispatches by hand ([publishing](docs/epics/publishing.md)).
- Four gaps in the gate ([gate](docs/epics/gate.md)):
  - It passes a 403 from `publications.aap.org` and `cdc.gov`.
  - It passes an FDA page unverified while FDA blocks GitHub's runners (PDL-219).
  - Its title check is tested offline only.
  - It passes a login page that answers without a redirect, or that has a path name it does not know.
- Until F3-03 (PDL-49), only Filipe's read catches an error that got past the checks ([validation](docs/epics/validation.md)).
