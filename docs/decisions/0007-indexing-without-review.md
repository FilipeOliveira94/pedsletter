# ADR-0007: Indexing without review

| ADR-0007 | Detail |
| --- | --- |
| State | `approved` |
| Opened | 2026-12-21 |
| Decided | 2026-12-21 (Filipe, comment on #86; plan approved in the PDL-86 thread) |
| Owner | Filipe (product owner) |
| Index ID | ADR-007 |
| Related issues | PDL-86 (#86), PDL-150 (#150), PDL-241 (#241), PDL-83 to PDL-85 |
| Replaces | The indexing part of [ADR-0002](0002-publishing-without-review-or-indexing.md) |
| Replaced by | — |

## Context and problem

ADR-0002 kept the site out of search engines until clinical review (PDL-83) and association with a physician (PDL-84) were in place, and the old PDL-86 acceptance asked for a compliance audit against the physician-association appendix. Neither exists, and neither is planned soon. On 2026-12-21 Filipe decided to index the site without them: the site is useful only if readers can find it, and #84 and #85 stay open as later work. The content stays AI-generated with no professional review, so wider reach needs other mitigations.

## Decision

The site is indexed. The switch `indexavel` (`src/config/indexing.json`, exported by `src/config/site.ts`) is on. A page is indexed only when the switch is on and the page opts in (`indexar` on `Base.astro`): the home, the published editions, `/sobre/`, `/aviso/` and `/privacidade/`. Every other page carries `noindex, nofollow`: withdrawn editions, `404.html`, the calculator and reference pages (until each has its own review) and the fixture test pages. `/sitemap.xml` lists exactly the indexed pages; `robots.txt` points to it and still has no `Disallow`; `/rss.xml` keeps `X-Robots-Tag: noindex`. Indexed pages send `noarchive`, not `nosnippet`. Search Console comes in PDL-150.

## Mitigations

- **Notices.** Both mandatory notices stay word for word. Each edition and the home add "Não substitui o julgamento clínico." (`avisos.json`, `julgamentoClinico`). Every edition page shows its date.
- **Withdrawal and takedown.** A withdrawn edition (`status: retirado`, F2-07) leaves the sitemap and carries `noindex`; a deleted one answers 404. `docs/operations.md` "Takedown" sets the target times. No 410: Cloudflare Pages sends one only through Pages Functions, a new runtime the site does not otherwise need.
- **Error reports.** Each published edition and each of its items links to a Google Form with its address, and the item, filled in. The site sends nothing, the form asks for no name or contact, and the responses are private to Filipe (`docs/operations.md`, "Reader feedback"). Amended on 2026-12-22 (PDL-158, Filipe's decision): until then the link opened a public GitHub issue form, which showed the reporter's username.
- **Sobre / Como funciona.** The page says the content is AI-generated with no professional review, what the site is not, where it reads, how corrections and withdrawals work, and that summaries are in their own words with no figures, tables or full text.
- **Editions only.** The opt-in keeps calculators and any reference page out of the index until their own review.
- **No dose recommendation.** The §4 rule, the dose marks and the gate's dose screen stay as they are.
- **Reader reports and a monthly review.** A reader's error report is handled within 24 hours, and once a month Filipe reviews the process and reads one edition against its sources (`docs/operations.md`, "Takedown" and "Monthly review"). Neither is a clinical review, and the site does not claim one. Amended on 2026-12-31 (PDL-241, Filipe's decision, after two weeks of operation with no error found, PDL-48): until then he skimmed each new edition within 24 to 48 hours of publication.
- **Single switch back.** Turning `indexavel` off restores full `noindex`, removes the sitemap and the `Sitemap` line, and `site_check` fails the build until `public/_headers` sends `noindex` on `/*` again.

## Alternatives considered

| Option | Pros | Cons | Why not (if rejected) |
| --- | --- | --- | --- |
| Index after review and association (ADR-0002 order) | Errors are caught before reach widens | Needs a physician and recurring work; no date | Filipe decided not to wait (2026-12-21) |
| Index without review, with mitigations (chosen) | The site can be found; no recurring work | Unreviewed errors reach search results | — |
| Hold each new edition `noindex` for some days | An error can be withdrawn before it is crawled | A date rule in the sitemap and the page; editions are found later | Filipe accepted the exposure (Q6 of the PDL-86 plan) |
| Send `nosnippet` too | Less text in search results | Blank results defeat indexing | Not worth it |
| Answer 410 for withdrawn editions | Faster removal | Pages Functions: a runtime for one status code | `noindex` and sitemap removal are enough |

## Consequences

- Unreviewed AI summaries reach search results. An edition is crawlable as soon as auto-merge publishes it, and nobody reads each one. An error that passes the gate stays up until a reader reports it or the monthly review happens to read that edition.
- A withdrawn edition stays in search results until the engine recrawls it; the removal request in Search Console (PDL-150) speeds that up. `noarchive` does not reach the Wayback Machine or other archives, and copies made before a withdrawal stay where they are.
- Error reports are private form responses since PDL-158, so no public record of them exists. A reporter may still type a name or patient data, which Filipe deletes.
- ANVISA restricts drug advertising aimed at the public. The site names drugs as the articles do; a check against brand-name promotion is an option, not part of this decision.
- `scripts/site_check.py` checks both modes; `scripts/domain_check.py` checks the live site in the mode the switch says.

## Evidence

PDL-86's PR: `make site-check` and `make fixture-check` pass on builds with the switch on; `tests/test_site_check.py`, `tests/test_domain_check.py` and `tests/indexacao.test.mjs` cover both modes. The live `make domain-check` after the deploy is recorded on the PR and in the `content-rules` epic doc.

## Review when

- An indexed edition is withdrawn for a clinical error (a wrong number, dose or claim).
- Error reports show a pattern the gate should catch.
- Clinical review (PDL-83) or association with a physician (PDL-84) starts.
- A calculator or reference page is ready to be indexed.
