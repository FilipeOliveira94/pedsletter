# Pre-push gate

Epic issue: [PDL-101](https://github.com/FilipeOliveira94/pedsletter/issues/101) · Slug: `gate`
Its issues are the epic issue's sub-issues on GitHub; this doc does not list them.

## Definition

Drops any generated item that is not grounded in its source, with deterministic checks before the push and again on the PR.

## Decisions

- 2026-11-26: the generation job checks each item before any push, and CI runs the format, link and duplicate checks again on the PR as required checks (AGENTS.md §5; D8).
- 2026-11-29: the gate is deterministic, with no model call (F2-13, PR #33). Each item's URL and title must match one candidate or search result of the same run. A failing item is dropped and named in the run summary. With fewer items left than the minimum (3), no edition is opened.
- 2026-11-29: the three-window Message Batch check moved from F2-13 to F2-17 (PR #34). A shortened year range in the source (`2000-21`) reads as both full years (F2-18, PR #35).
- 2026-11-29: every dropped item is triaged as a correct or a wrong block. A wrong block becomes an issue with a fixture from that run. Replaced on 2026-12-31 (below).
- 2026-12-22: a tier 2 `titulo` may carry the source title's numbers (PDL-153, ADR-004), after wrong blocks in #124 and #132. CI has no source title, so it names such a number in a note and does not check it; the job's check is the only automatic one (Filipe's choice, over publishing the source title in the frontmatter).
- 2026-12-22: the link check follows a page's redirects and judges the page they end at (PDL-176). SBP sends its members-only documents to a login page: 11 of the 13 `/acervo/` pages sampled that day, and without the final slash the login comes only on the second redirect. A redirect that leaves the source list drops the item too, over passing it with a note (Filipe's choice): readers stay within ADR-001, and logins on other hosts are covered. The published URL stays the original one.
- 2026-12-23: a decimal gets its leading zero (".18" becomes "0.18") before any rule reads a number, a date or a dose, over teaching each rule the short form (Filipe's choice, PDL-188). JAMA and Pediatrics print P values this way. The number check blocked a correct "0,18" and passed a wrong "18", and the dose screen did not see ".5 mg/kg". A number that starts with 0 is never thousands: "0.180" does not ground "180".
- 2026-12-25: a redirect from `www.fda.gov` to its own block page passes as refused, not verified, and is named in the run summary (PDL-219, Filipe's choice). From GitHub's runners, FDA answered every address that way in 18 of 18 requests (and 9 of 9 on 2026-12-31), a missing one included, and the block page itself answers 404, so every FDA item dropped as "page answered 404". The alternatives were to ask the Wayback Machine for a copy too (2 of 19 real pages had none, and a removed page keeps its old copy) or to keep dropping FDA.
- 2026-12-31: drops are no longer judged one by one (Filipe, PDL-241). The monthly review counts them by reason, and 5 or more with one reason opens an issue ([`docs/operations.md`](../operations.md), "Monthly review"). A single wrong block goes unnoticed, and by the review most runs' files are gone (7 days).
- 2027-01-01: a tier 2 item whose address is a source's home page or a known list page drops as `list page` (PDL-220). The check reads the address only and matches its last segment whole, against the names on `listPages` in `src/config/content-gate.json`. On every recorded search to 2026-12-30 it drops 20 of 181 results, all home, search or list pages, and none of the 15 tier 2 items published by then. Two other signs were rejected: the number of links on the page (ANVISA's list pages have 4 to 7, an SBP page over 100 from its menu, and FDA blocks the runners) and a plural in the title (one ANVISA notice covers three products).
- 2027-01-01: a tier 2 `titulo` may also carry the year that ends the item's address after the word "atualizacao" (PDL-236, ADR-004), after the wrong block in #233: the page's headline has the year and the search result's title does not. The address must equal a search result of the run, and it is in the edition file, so CI makes the same check. `page_age` was turned down because it does not date the document (a page filed under February 2025 showed "51 days ago" in December 2026), and `publicadoEm` because the model writes it. In 66 search results of three runs only this address matched; taking a year after any word would match 6 more, none of which needs it. Add a word when a run shows the case.

## Checks

- Tier 1: every number in a summary appears in the abstract or the fetched text, whatever its separators (comma, dot, space, middle dot), with or without the zero before a decimal. Two decimals joined only by a comma ("0.75,0.97") are two numbers.
- Tier 2: no numbers except dates and, in `titulo` only, the numbers of the source's own title (the raw title of the search result that grounding matched) and the year that ends its address as `atualizacao-<year>`, from 2000 to the run's year + 1. A date in that title, whatever its separator, gives only its year; a day and month alone ("30/11", "30 de novembro") give nothing.
- Dose screen on every field, from the pattern list in `src/config/dose-patterns.json`. A dose passes only with an attribution phrase in the same sentence.
- The F1-06 names check on every field.
- Links: the DOI is registered at doi.org, the PMID resolves, and a tier 2 page on the allow list responds (one retry). A redirect to a login page, off the source list, without a valid address or beyond 5 in a row drops the item, and no refused target is fetched.
- List pages: a tier 2 address is not a source's home page, nor a list page named on `listPages` (job only).

## Reports

- F2-17, 2026-11-29 (US$0.30): three recorded windows through the gate as one Message Batch. After F2-18 there was no false block left. Two windows give an edition, and a correct block on a derived number holds the third (`docs/spikes/F2-17-batch-windows.md`).

## Limitations

- " .18 infants", with a space before the full stop and none after it, reads as 0.18: it looks the same as "P .18" (accepted by Filipe, PDL-188). A ".18" right after a letter, a closing bracket, a straight quote, "*" or "%" is still read as a full stop and 18, and the dose screen misses `**.5** mg/kg` for the same reason.
- An interval with decimal commas, no space and an upper bound of 1 or more ("(0,75,1,10)") cannot be told from a list of whole numbers, so it still blocks. "0,75 a 1,10", "0,75-1,10" and "0,75; 1,10" pass.
- "0,1,0,2" with no spaces reads as 0.1 and 0.2, so that "(0,75,0,97)" passes. An abstract that lists the whole numbers 0, 1, 0 and 2 that way grounds "0,1" and not "1".
- Any other number between 1 and 999 that is followed by a mark and three digits still has two readings: "1.500" is both 1500 and 1.500.
- The title check needs the model to copy the source title exactly into `tituloOriginal`. It is tested offline only; paid runs show how many good items it drops.
- `publications.aap.org` and `cdc.gov` answer 403 to a script (2026-11-29). The gate passes a 401 or 403 on those hosts and names it in the run summary, so a page there that has gone is not caught. In the job its URL must still be one of the run's search results.
- While FDA blocks the runners, neither the job nor the edition PR can tell a live FDA page from a dead one (PDL-219). In the job the URL and title must still match a search result, so an invented address drops, but a page removed after it was indexed is published; the note comes after the fact, and withdrawal is the remedy. FDA's own 404 drops only when FDA answers. The rule reads one exact address from `www.fda.gov`: if FDA moves its block page, or another FDA host blocks, items drop as "page answered 404" again.
- Rounded counts ("3,6 milhões") and derived bounds ("6 a 11 anos") are correct blocks; F2-20 (PDL-47) asks the prompt to copy numbers as written.
- A tier 2 `titulo` is compared by number, not meaning: "5 casos" passes when the source's title says "5 anos". The day in "November 30, 2026", the month in "11/2026" and both numbers of "30-11" or "30.11" (a range or a decimal), and a date with an unusual separator ("30|11|2026", "30, novembro 2026") still count as numbers of the source's title, and so does the 19 of "Covid-19" (only the all-capitals "COVID-19" reads as a name). A ratio that could be a day and month ("1/3") does not count, so a `titulo` with it drops. A dose the pattern list does not know ("2 jatos", "1 comprimido") passes there when the source's title has it (ADR-004).
- The year of a tier 2 address is compared by number too: "2026 casos", "2026 mil casos" and "2026%" pass with an address that ends in `atualizacao-2026`. A year the address has in any other form (`diretriz-2026`, a folder, a `.pdf` name, `atualizacao-2026-2`) gives nothing, so a `titulo` with it drops unless the source's title has it.
- A tier 2 title's number, the year of its address included, repeated in the edition's own `titulo` or `resumo` still stops the edition: those fields read only dates and the placed articles.
- The login check reads the redirect's path. A login page still passes when it answers 200 with no redirect, sits under a name not on `links.loginSegments` (`/entrar`, `/acesso`, `/auth`), or is on a login subdomain of a source with a neutral path. On `publications.aap.org` and `cdc.gov`, a login that answers 401 or 403 after a redirect passes as refused.
- The link check keeps no cookies, so a page that needs one to end its redirects drops.
- The list-page check knows only the names that came up in recorded searches, plus ANVISA's news folder. Any other list or topic page (WHO, PAHO and CDC ones so far) depends on the prompts; when one is picked, add its last segment to `listPages.names`. A home page with a query (`/?s=dengue`) passes too, because SBP serves its documents at `/?acervo_download=…`.

## Risks

- A false pass publishes an ungrounded number or an unattributed dose without review (`hi:gate`, `hi:content-rules`).
