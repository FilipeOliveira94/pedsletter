---
name: verify
description: "Finds the bugs in your own change before CI and the reviewers do: runs the matching checks, uses the change as a reader would, and tries to break it. Use before the first push and again before review, for any change to the site, the calculators or the pipeline. Not for docs-only changes."
---

# Verify

The goal is to find bugs, not to confirm that the change works. Green checks are the start. Most of what reviewers and Filipe have found here got past green checks.

## 1. Run the checks that match

A new worktree needs `make install` first, and `make help` says what each target needs (`make calc-browser` wants Playwright's Chromium). Read each exit status, not the tail of the output. Run targets that don't share files at the same time.

| Change | Checks |
| --- | --- |
| Anything | `make test`, `make lint`, `make docs-lint` |
| Pages, components, styles, scripts, calculators, `src/config/`, `public/`, `astro.config.mjs` | `make island-size`; `make build`, then `make site-check` and `make fixture-check`, then `make calc-browser` |
| Pipeline, gate, prompts, and their settings in `src/config/` | `make generate-dry`, and the row below |
| Editions | `make validate-posts`, `make content-check CONTENT_ARGS="--online-since origin/main"` once the edition is committed, and the site row |
| Dependencies | `make install` again, from the committed lockfile, then every row |

- When a skill or doc you change lists checks, compare it with every step of `.github/workflows/ci.yml` before the first review.
- After merging `main`, run them all again. Two changes that pass alone can fail together, most often through something they share.
- A check you know is red will be red in CI. Fix it, or name what blocks it before you push.
- Before each push, and before you open or edit the PR: `make authorship` after `make build`, with the real `AUTHORSHIP_BLOCKED_NAMES` (AGENTS.md §13; without it, report the check as not run) and the draft text in `PR_TITLE` and `PR_BODY`. What it finds later is already public.
- No check may make a paid call, publish or write to GitHub, whether by a make target, a script or a workflow dispatch. AGENTS.md §8 says when to ask.

## 2. Use it as a reader would

- `make dev` while you edit. Look at the built site before you push, with `ASTRO_TELEMETRY_DISABLED=1` set: `npx astro preview` after `make build`, or `npx astro preview --outDir dist-fixtures` for the fixture editions and the pages under `/teste/calculadoras/`. Use the URL it prints, since another worktree may hold the usual port. Both keep running in the background, and a second preview only repeats the address of the first: stop yours with `npx astro dev stop` or `npx astro preview stop`.
- Neither server sends the site's security headers. `make calc-browser` sends the content policy, and answers a missing address with the 404 page. To try an address by hand, use `serve` from `tests/browser-site.mjs`.
- Do what a physician does, on a phone first: arrive, scan, open the source, go back, type a value, correct it. For a pipeline change, read the edition it writes as a page, not as a file.
- For anything seen in a browser, follow `browser-proof`. It owns the statements, the evidence and who drives the browser. Drive Playwright directly when the check needs those headers or another browser.

## 3. Try to break it

Take each class the change touches and try the cases its tests do not have.

- **Layout:** every state (empty, error, longest result, open menu) at 320, 390 and 1440 px, in both themes. Look for boxes that stop lining up when one label wraps, a unit alone on its line, sideways scroll, and a main button pushed off the first screen.
- **Numbers:** every form a source prints or a reader types: `.18`, `12,5`, `3.450`, ranges, number words, a number stuck to its unit. Then what only looks like a number: dates in each format, years, page numbers.
- **Matching text:** accents, also percent-encoded in an address; capitals; lookalike characters; words of one to four letters. For a list or a pattern, try every entry, everyday phrasings, and close cases that must not match. Type a query one letter at a time, paste back text the page shows, and compare the results on the real editions with what the editions say.
- **Untrusted text:** treat article, model and search text as hostile. Try every place a link can sit, odd schemes and hosts, HTML, control characters. Check logs and error messages too.
- **Browsers:** an API that is missing, there in part, or refuses; storage blocked; scripts off; a slow or failed request; Back; forced colours; print. CI only runs Chromium, so open the page in Firefox and WebKit too, with a throwaway script outside the repo (`npx playwright install firefox webkit`; WebKit also needs the system packages `libevent-2.1-7t64`, `libavif16` and `libmanette-0.2-0`, which Filipe installs). WebKit on Linux is close to Safari, not the same as Safari on an iPhone: report it as WebKit.
- **Hands and ears:** keyboard only, with focus visible, and after closing back where it was or on what the reader opened; messages announced; a message or result that stays after the field behind it changed.
- **Calculators:** just inside and outside each limit, exact halves against integer arithmetic, the wrong unit, a unit changed after typing, blank and zero. Check reference values, and the page they cite, against the source itself. Take each page number from the number printed on the page, not from the PDF's page order.
- **Every page:** fixture pages, withdrawn editions, 404, feed, search and pages nothing links to. A shared component or list changes its neighbours: open those too. A new `_headers` path rule: list every built page that needs it, fixture pages under `teste/` included.
- **Pipeline:** an empty, cut or malformed reply; every item dropped; a second run on the same day; a timeout. Confirm that the failure path ran and that a missing value stops the run instead of passing.

A bug in your change: fix it and add a test that fails without the fix. A bug that was already there: file an issue as `issue-cycle` says. In code, commits, issues and the PR text, use an invented stand-in for any name or term AGENTS.md §4 forbids.

## 4. Report

In the PR's checks section:
- each command with its exit status, and the commit;
- the `browser-proof` table, when there is one;
- what you tried to break: the input, what you expected, what happened;
- what you found and fixed, and what you did not try, with the reason.

"Found nothing" is a result only next to the list of what was tried.
