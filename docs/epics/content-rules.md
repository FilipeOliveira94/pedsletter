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
- 2026-11-26: the public release keeps this order: review before association with a physician, and association before indexing. It starts only on Filipe's explicit decision (D1, D13).

## Limitations

- The visible dose marks in titles and summaries are checked on the fixture build only (`make fixture-check`); on real editions the gate stops any dose in a title or summary before the push (F2-13), and `site_check` covers the plain-text titles on every build (PDL-107).
- The F1-06 check covers the tracked files, the built site and the PR text, not commit messages; Filipe decided on 2026-11-28 that no follow-up is needed.
  - A clone without `make hooks` can still commit a name locally, and CI catches it on the PR.
  - Names absent from the `AUTHORSHIP_BLOCKED_NAMES` secret are not caught.
- The final plan's appendix on associating a physician with the site is not in the repository. It comes in with F9-02 (PDL-84); until then, names, registrations and postgraduate areas stay out.

## Risks

- A name, an authorship or an unattributed dose in a public repository cannot be fully removed: forks and caches keep it (`hi:content-rules`).
- The public release brings regulatory and personal-data duties: CFM rules for the association and the compliance audit before indexing (`hi:legal`, `hi:personal-data`).
