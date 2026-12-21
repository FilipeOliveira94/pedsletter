# ADR-0006: Domain registration and the cost rule

| ADR-0006 | Detail |
| --- | --- |
| State | `approved` |
| Opened | 2026-12-19 |
| Decided | 2026-12-19 (Filipe, in the PDL-80 planning thread) |
| Owner | Repository owner |
| Index ID | ADR-006 |
| Related issues | PDL-80 (#80), PDL-81 (#81), PDL-86 (#86), PDL-49 (#49) |
| Replaces | — |
| Replaced by | — |

## Context and problem

The site lives on `pedsletter.pages.dev`. On 2026-11-26 (D13) the domain moved to the public release; on 2026-12-19 Filipe lifted PDL-80's dependency on PDL-49 and asked for `pedsletter.com.br` now, ahead of the public release, for a stable address.

Two project rules meet here. The cost rule (AGENTS.md §1, ADR-004) allowed no cost other than the Claude API "until the domain is bought". And a `.com.br` registrant is a person or a company whose data registro.br publishes in its public directory (RDAP and WHOIS), while the repository must hold nothing that identifies a health professional (AGENTS.md §4) and no personal data (§8).

## Decision

- **Registrar:** registro.br, the `.br` registry. `pedsletter.com.br` registered on 2026-12-19 for one year (expires 2027-12-19).
- **Registrant:** the repository owner, as an individual (CPF). He is not a health professional. No physician is a registrant or a contact.
- **Cost rule:** two costs are allowed, each with its own limit:
  - the Claude API, up to US$30 a month (ADR-004, unchanged; the Console's spend limit enforces it);
  - the domain, about R$40 (about US$7) a year, paid by the owner to registro.br. It does not count against the API limit, which the Console enforces and which cannot include it.
  - Any other cost needs the owner's decision and an ADR.
- **Registrant data** (name, CPF, contact e-mail, address, phone, the account login) lives only in the registro.br account and the owner's own records. No file, issue, PR, commit, CI log or agent transcript holds it. A check of the public record reports facts (status, dates, nameservers, identifier type) and pass or fail, never the values.
- **DNS:** registro.br's own DNS until PDL-81 moved the zone to Cloudflare's Free plan (2026-12-20), at no cost.
- **Renewal:** yearly, by hand, by the owner in the registro.br panel (`docs/operations.md`, "Renew the domain").

## Alternatives considered

| Option | Pros | Cons | Why not (if rejected) |
| --- | --- | --- | --- |
| Stay on `pedsletter.pages.dev` | No cost, no published registrant | Address tied to the host; changing it later breaks links | Filipe wants a stable address now |
| Registrant: a physician | — | Links a health professional to the site in a public record (§4) | Breaks a hard rule |
| Registrant: a company (CNPJ) | Publishes a company name, not a person's | Needs a company | None exists for this project |
| A reseller instead of registro.br | Sometimes cheaper the first year | The registry publishes the same registrant data; one more account | No privacy gain |
| Dedicated contact e-mail for registro.br | Everyday inbox stays out of the public record | One more inbox to watch for renewal notices | Filipe chose his existing e-mail (2026-12-19) |
| Amend ADR-004 alone | One file fewer | ADR-004 would cover hosting costs and personal data | Filipe chose a new ADR (2026-12-19) |

## Consequences

- AGENTS.md §1 and §8, the README and the architecture overview state the new cost rule and where registrant data lives.
- **Accepted:** registro.br publishes the registrant's name and identifier, reportedly with the CPF partly masked, and the contact's name and e-mail. `noindex` on the site does not hide the domain record. No privacy option exists for an individual. The contact e-mail is the owner's everyday address (his choice, 2026-12-19), so it can be scraped and draw spam.
- **Accepted:** "not a health professional" rests on the owner's statement. The check below proves only that no name on the authorship block list is published.
- A yearly renewal to remember; a lapse takes the address down, and the site comes back on `pedsletter.pages.dev` only once its redirect to the domain is disabled (`docs/operations.md`).
- PDL-81 configures DNS, HTTPS and redirects; PDL-86 covers Search Console.

## Evidence

- 2026-12-19, before the purchase: registro.br's availability API answered `status: 0` (available) and `rdap.registro.br/domain/pedsletter.com.br` answered 404.
- 2026-12-19, after the purchase, from `rdap.registro.br/domain/pedsletter.com.br` (values not recorded): registration 2026-12-19, expiration 2027-12-19, nameservers `a.auto.dns.br` and `b.auto.dns.br` (registro.br DNS), DNSSEC off, status `nicbr waiting activation`; the registrant's identifier type is `cpf`; the record carries the registrant's name and country, and contacts with name and e-mail.
- `scripts/authorship_check.py --text-env` over the full public record: pass; a positive control with a block-listed name in the same variable: fail, as it should.
- 2026-12-20: the owner confirmed in the registro.br panel that the domain is active and that he can edit its DNS zone, with two-factor login on.
- The PDL-80 PR records the checks.
- 2026-12-20, about 17:30 UTC (PDL-81): the public record read status `active`, with nameservers `b.sec.dns.br` and `c.sec.dns.br` (registro.br's editable DNS, an empty zone). After the owner added the Cloudflare zone and changed the nameservers, it read `active` with two `*.ns.cloudflare.com` nameservers, and the apex and `www` resolved to Cloudflare.

## Review when

- A health professional becomes a registrant or a contact, or the site is associated with one (`content-rules` epic, PDL-83 to PDL-86).
- registro.br offers privacy for individuals, or the project gets a company.
- The domain price changes materially, or another paid service is proposed.
- The domain is not renewed by 2027-12-19.

## Notes

- The price is from public price reports (registro.br's own price page did not render for a script); the owner approved a spend of about R$40 a year before the purchase.
- The public record still read `nicbr waiting activation` on 2026-12-20, after the owner saw the domain active in the panel and started the nameserver change for PDL-81 (the record then listed `b.sec.dns.br` and `c.sec.dns.br`). PDL-81 checked the status and the delegation once the change settled (Evidence above).
