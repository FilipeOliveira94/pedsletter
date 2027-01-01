# Decision log

Short index of PedsLetter's decisions. **Rationale, alternatives, consequences and evidence live in the ADRs** in [`docs/decisions/`](docs/decisions/).

| Log | Reference |
| --- | --- |
| Contains | Decision index and state |
| Detail | [`docs/decisions/`](docs/decisions/) (one ADR per decision) |
| Related | `PROJECT_STATUS.md`, `ROADMAP.md`, `docs/epics/`, `docs/history/project-genesis.md`, `AGENTS.md` |

**How to use it:** read the table for the direction and what already exists; open the ADR for the why. **Decision** is what was chosen or proposed; **Implemented** is what is verified in the repository, with evidence in the ADR, the architecture doc or the PR that verified it.

## Lifecycle

| State | Meaning |
| --- | --- |
| `pending` | Open decision, waiting for information; the ADR records what is missing |
| `proposed` | Preferred option for planning; not binding until approved |
| `approved` | Accepted by Filipe's decision or with evidence from a verified issue |
| `superseded` | Replaced by a later ADR |
| `rejected` | Turned down; kept for the record |

**Rules:** no ADR names a health professional; when the state or the implementation changes, update this index and the ADR together.

## Index

| ID | Topic | Decision | Implemented | State | ADR |
| --- | --- | --- | --- | --- | --- |
| ADR-001 | Curation sources | Closed list in two tiers: journals by feed and PubMed; organizations and news by domain-restricted search. Approved for now; Filipe reviews it again before the MVP closes (F3-03, which took F3-06) | Sources configuration `src/config/sources.json` and the PubMed collector (F2-11, PR #28) | `approved` | [ADR-0001](docs/decisions/0001-curation-sources.md) |
| ADR-002 | Publishing without review or indexing | What passes automatic validation is published; `noindex` everywhere, no sitemap; AI notice; simple withdrawal. Review and association with a physician wait for the public release (`content-rules` epic); the indexing part is replaced by ADR-007 (2026-12-21) | `noindex` everywhere, no sitemap and the notices (F1-03 PR #22, F1-04 PR #24), until PDL-86 | `approved` (indexing part replaced by ADR-007) | [ADR-0002](docs/decisions/0002-publishing-without-review-or-indexing.md) |
| ADR-003 | Publishing format and path | Markdown with YAML frontmatter, one file per edition; PR opened by the project's GitHub App and merged by GitHub's auto-merge once the `main` ruleset's required checks pass (Filipe's choice of 2026-11-27); no merge workflow; withdrawal by `status: retirado`. Approved 2026-12-19 after the F2-09 trial (PDL-42) | App PR with auto-merge (F2-05, PRs #36 and #38; first auto-merged edition #37); withdrawal (F2-07, PR #39); the F2-09 trial (PR #114; scheduled editions #125, #128, #133, #135 and #136 merged by themselves) | `approved` | [ADR-0003](docs/decisions/0003-publishing-format-and-path.md) |
| ADR-004 | Generation by the Claude API | A Python script in GitHub Actions, started from the F0-08 trial code, calls the Claude API on candidates collected from the ADR-001 sources, Haiku 5.5 for the search call and Sonnet 5.5 for the write call; structured output, each item checked before any push, up to US$30 a month split between scheduled runs, development and eval runs, and a reserve. Tier 2 items carry no numbers until F3-07, except dates and the source title's numbers in `titulo` (amended on 2026-12-22, PDL-153) and the year its address ends in after "atualizacao" (amended on 2027-01-01, PDL-236). Amended on 2026-11-26, and on 2026-11-27 at gate G0 (two calls, edition slots; F0-08 measured US$4.52 a month), and on 2026-11-28 after F2-16 (Haiku search, Sonnet writing, about US$2.82 a month). Replaces the Grok routine | The generator with its per-run cap (F2-12, PR #29), first edition published 2026-11-30 (PR #37) | `approved` | [ADR-0004](docs/decisions/0004-generation-by-claude-api.md) |
| ADR-005 | External trigger for the generation schedule | A Cloudflare Worker cron (Free plan, no cost) dispatches `generate.yml` on `main` at the schedule's slots with `trigger=schedule`; the run guard counts such a run as scheduled; GitHub's crons stayed as the fallback until 2026-12-12, when they were removed. A fine-grained token, this repository and Actions read and write only, lives only as a Worker secret; the owner deploys | The Worker source, the guard and the workflow input (PDL-117); the first Worker-started slot (2026-12-09) published the edition, App PR #125 | `approved` | [ADR-0005](docs/decisions/0005-external-schedule-trigger.md) |
| ADR-006 | Domain registration and the cost rule | `pedsletter.com.br` at registro.br, registered by the repository owner as an individual, not a health professional; allowed costs are the Claude API (US$30 a month, ADR-004) and the domain (about R$40 a year), anything else needs an ADR; registrant data lives only in the registro.br account; registro.br DNS until PDL-81 | Registered 2026-12-19, expires 2027-12-19; public record checked by type and pass or fail only (PDL-80) | `approved` | [ADR-0006](docs/decisions/0006-domain-registration.md) |
| ADR-007 | Indexing without review | Filipe's decision of 2026-12-21: the site is indexed without clinical review or association with a physician. The switch `indexavel` is on; only the home, published editions and the Sobre, Aviso and Privacidade pages opt in; withdrawn editions, 404, calculators and test pages stay `noindex`; sitemap, `robots.txt` pointing to it, `noarchive`; mitigations: clinical-judgement line, error-report form, Sobre / Como funciona, takedown procedure with reader reports handled within 24 hours, monthly review (PDL-241, in place of the check of each edition) | The switch, sitemap, `robots.txt`, opt-in, mitigations and both modes of `site_check` and `domain_check` (PDL-86); Search Console in PDL-150 | `approved` | [ADR-0007](docs/decisions/0007-indexing-without-review.md) |
| ADR-008 | Static site, with JavaScript for reading | Filipe's decision of 2026-12-22: the site stays static (no backend, database, server-side code or paid service); pages may use JavaScript for what a reader does on them, served by the site itself, nothing inline or from a third party, and the content reads without it. Replaces "zero JavaScript outside the calculators" (`AGENTS.md` §5) | The page check, the `/*` policy and the theme switch (PDL-173) | `approved` | [ADR-0008](docs/decisions/0008-static-site-with-javascript-for-reading.md) |

`—` means not implemented yet or not verified in the repository yet.

## Waivers

The phase waivers W1 and W2 ended with the phases (2026-11-28 and 2026-11-30). They are frozen in [`docs/history/waivers.md`](docs/history/waivers.md). The epics framework has no phase gates to waive.

## How to record a new decision

1. Copy [`docs/decisions/_template.md`](docs/decisions/_template.md) to `docs/decisions/NNNN-short-slug.md`.
2. Fill in context, decision, alternatives, consequences, evidence and review triggers.
3. Add a row to the index above.
4. Once the choice is built and verified, fill **Implemented** with what actually exists.
