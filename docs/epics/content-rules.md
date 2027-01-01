# Content rules

Epic issue: [PDL-99](https://github.com/FilipeOliveira94/pedsletter/issues/99) · Slug: `content-rules`
Its issues are the epic issue's sub-issues on GitHub; this doc does not list them.

## Definition

Keeps everything the site publishes within the AGENTS.md §4 content rules, from automated guards today to clinical review before any public release.

## Decisions

- 2026-11-15: publishing without review or indexing, with an AI notice and simple withdrawal ([ADR-002](../decisions/0002-publishing-without-review-or-indexing.md)).
- 2026-11-27: a summary may give a dose only as the linked article states it, attributed to it. No dose of our own appears, in the calculators either (F0-11, PR #14; D8).
- 2026-11-28: every page carries `noindex` in the meta tag and the `X-Robots-Tag` header; there is no sitemap, and `robots.txt` has no `Disallow` (F1-03, PR #22).
- 2026-11-28: the absence-of-authorship check (F1-06, PR #21) runs in CI, on content PRs and before any push.
  - Its block list lives only in `src/config/authorship.json`, written with JSON escapes, so no file holds a term in plain text. Docs name the list instead of quoting it.
  - Proper names come in through a CI secret, never a file.
- 2026-11-28: a dose in an edition body gets a dotted underline and a visible "confira no artigo" mark, added at build time from the shared dose pattern list (F1-04, PR #24). The feed summary gets the same mark (F1-08, PR #25).
- 2026-12-20: edition titles, the home summary and the item titles in an edition's two lists get the same mark through `src/components/ComDoses.astro`, from the same split as the body (`partirDoses` in `src/lib/dose.ts`). Plain-text titles (the page `<title>`, `og:title`, the feed item title) get it as `(confira no artigo)`, as the summary does in the feed and in `og:description`; `scripts/site_check.py` fails a build where one lacks it (PDL-107).
- 2026-12-23: a dose with no leading zero (".5 mg/kg", ".5-.8 mg") gets the mark, whole. The pattern reads the point as a decimal mark where the gate does (PDL-188) and as a full stop anywhere else, so "fim.5 mg" gets none (PDL-193).
- 2026-11-26: the public release keeps this order: review before association with a physician, and association before indexing. It starts only on Filipe's explicit decision (D1, D13). Replaced for indexing on 2026-12-21 (next line).
- 2026-12-21: the site is indexed without clinical review or association with a physician (Filipe's decision on #86; [ADR-0007](../decisions/0007-indexing-without-review.md), PDL-86). #84 and #85 stay open as later work; the compliance audit against the physician-association appendix is dropped from PDL-86.
  - `indexavel` (in `src/config/indexing.json`) is on, and a page is indexed only if it also opts in (`indexar` on `Base.astro`): the home, published editions, `/sobre/`, `/aviso/`, `/privacidade/`. Every other page keeps `noindex, nofollow`, so calculator and reference pages stay out until their own review.
  - `/sitemap.xml` (our endpoint, injected only while the switch is on) lists exactly the indexed pages; `robots.txt` points to it and never has a `Disallow`; `/rss.xml` keeps `X-Robots-Tag: noindex`; indexed pages send `noarchive`.
  - `site_check` checks both modes: with the switch on, the sitemap and the `noindex` pages must match exactly and `/*` in `_headers` must not send `noindex`; with it off, the old rules hold. `domain_check` probes the live site in the switch's mode.
  - Mitigations: the line "Não substitui o julgamento clínico." after the AI notice, a feedback link on each published edition and item to a Google Form (PDL-158, which replaced a public GitHub issue form on 2026-12-22), the Sobre / Como funciona page, and the takedown procedure in `docs/operations.md`. A skim of each edition within 24 to 48 hours was one too, until 2026-12-31 (below).
- 2026-12-24: Search Console holds the site as a Domain property, verified by one TXT record added by hand in Cloudflare (PDL-150). Its automatic verification is not used: a Cloudflare Pages user reported that it deleted the apex CNAME. A withdrawn or deleted edition gets a removal request, which hides it from Google for about six months while the `noindex` or the 404 takes effect; the steps are in `docs/operations.md`, "Takedown".
- 2026-12-31: Filipe no longer skims each edition (PDL-241; ADR-0007 amended). In its place, a reader's report is handled within 24 hours, and the monthly review reads one edition against its sources.

## Limitations

- The visible dose marks in titles and summaries are checked on the fixture build only (`make fixture-check`); on real editions the gate stops any dose in a title or summary before the push (F2-13), and `site_check` covers the plain-text titles on every build (PDL-107).
- Dose mark (accepted by Filipe, PDL-193): a point right after a straight quote or a closing bracket is a full stop, so the dose after it gets no mark. After a full stop a second bare decimal does ("fim.5-.8 mg" marks ".8 mg"). ".5/.8 mg" and ".5,.8 mg" are marked on ".8 mg" only. A number alone in bold (`**.5** mg/kg`, `**0,5** mg/kg`) gets no mark.
- Dose mark in the body (PDL-193, found in code review): the body is read one text node at a time, so a full stop right after bold text or a link (`**fim**.5 mg`) starts a node and ".5 mg" is marked.
- The F1-06 check covers the tracked files, the built site and the PR text, not commit messages; Filipe decided on 2026-11-28 that no follow-up is needed.
  - A clone without `make hooks` can still commit a name locally, and CI catches it on the PR.
  - Names absent from the `AUTHORSHIP_BLOCKED_NAMES` secret are not caught.
- The final plan's appendix on associating a physician with the site is not in the repository. It comes in with F9-02 (PDL-84); until then, names, registrations and postgraduate areas stay out.
- Indexing (PDL-86): a withdrawn edition stays in search results until the engine recrawls it, or until a removal request hides it from Google (PDL-150; the request has not been exercised yet); there is no 410, which Cloudflare Pages sends only through Pages Functions. `noarchive` does not reach the Wayback Machine or other archives. `public/_headers` does not follow the switch by itself; `site_check` fails the build until it matches.

## Risks

- A name, an authorship or an unattributed dose in a public repository cannot be fully removed: forks and caches keep it (`hi:content-rules`).
- The public release brings regulatory and personal-data duties: CFM rules for the association (`hi:legal`, `hi:personal-data`).
- Indexed, unreviewed AI summaries reach search results as soon as auto-merge publishes them, and nobody reads each one: an error stays up until a reader reports it or the monthly review reads that edition. ADR-0007 is reviewed when an indexed edition is withdrawn for a clinical error (`hi:content-rules`).
- Error reports are private form responses: a reader can type a name or patient data, which Filipe deletes ([community](community.md), `hi:personal-data`).
- ANVISA restricts drug advertising aimed at the public; a check against brand-name promotion is an option, not built (`hi:legal`).
