# ADR-0008: Static site, with JavaScript for reading

| ADR-0008 | Detail |
| --- | --- |
| State | `approved` |
| Opened | 2026-12-22 |
| Decided | 2026-12-22 (Filipe, PDL-173 thread) |
| Owner | Filipe (product owner) |
| Index ID | ADR-008 |
| Related issues | PDL-173 (#173), PDL-162 (#162), PDL-93 (#93), PDL-57 (#57) |
| Replaces | The rule "zero JavaScript outside the calculators" of `AGENTS.md` §5 (F1-03) |
| Replaced by | — |

## Context and problem

§5 said "zero JavaScript outside the calculators". The rule was meant to keep the project free of a backend, a database and a pile of scripts, to hold the agent to its search workflow, and to keep spending at a minimum. As written, it also blocked ordinary reading functions: a theme switch, share buttons, search.

## Decision

The site stays static: no backend, no database, no server-side code, no paid service. Pages may use JavaScript for what a reader does on them. The site serves each script itself, with nothing inline and nothing from a third party, and the content still reads without it. No value typed in a calculator is stored or sent.

A new script within these limits needs no ADR; one that breaks a limit needs Filipe's decision.

The CSP on `/*` is `script-src 'self'; script-src-attr 'none'; connect-src 'self'`. The calculators keep their own rule, which allows no connection.

## Alternatives considered

| Option | Pros | Cons | Why not (if rejected) |
| --- | --- | --- | --- |
| Limits on how scripts are served (chosen) | Matches the intent; one check for every script | CI does not name each script | — |
| A list of allowed scripts | CI names each script | A decision and extra edits for every ordinary feature | Stricter than Filipe intended |
| Keep zero JavaScript | Smallest attack surface | No theme choice, share sheet or search | Blocks ordinary reading functions |

## Consequences

- `/*` no longer blocks every script. The site's own files can run; inline scripts and other hosts stay blocked, and raw HTML in editions is shown as text.
- PDL-162 and PDL-93 need no exception to a rule.
- An ordinary script no longer makes an issue Hi risk: the `site-security` area of `AGENTS.md` now covers the CSP, calculator scripts, third-party requests and data leaving the browser (Filipe, same thread).

## Evidence

PDL-173's PR: the page check, the policy each built page gets, and the browser tests.

## Review when

- A feature needs a server, a database or a third party.
- The site gets analytics.
