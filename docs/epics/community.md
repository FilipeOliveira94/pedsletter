# Community

Epic issue: [PDL-157](https://github.com/FilipeOliveira94/pedsletter/issues/157) · Slug: `community`
Its issues are the epic issue's sub-issues on GitHub; this doc does not list them.

## Definition

Readers, mostly physicians who are not technical, give feedback and contribute through simple channels (Google Forms, share links), with Filipe doing the technical part. Nothing identifies a contributor on the site.

## Decisions

- 2026-12-22: reader feedback goes to a Google Form that Filipe owns, with the responses in a private Google Sheet (PDL-158). The site only links to it: no embed, no script, no request to Google until the reader clicks. Its text, settings and routine are in [`docs/operations.md`](../operations.md), "Reader feedback".
- 2026-12-22: the form replaces the public GitHub issue form for error reports (Filipe). Readers rarely have a GitHub account, and an issue shows the reporter's username. [ADR-0007](../decisions/0007-indexing-without-review.md) is amended.
- 2026-12-22: a comment is published only when the reader answers "Sim" to a required question (Filipe chose this over an opt-out in the text). The form asks for the state (UF) as an optional list and never the city, because only the state may be published (§4).
- 2026-12-23: the topic comes first and leads to its own questions (Filipe). Only comments show the publication question, and only a "Sim" shows the state. The form asks for the page and the item once per topic, so a link fills in every copy.
- 2026-12-22: responses are deleted within 12 months (Filipe). The form and the Privacidade page promise it.
- 2026-12-22: one form serves the later issues. The topics "Sugerir artigo" and "Comentar ou sugerir uma fonte" share one section, whose first question takes the article or the source. `src/config/feedback.json` lists the topics and the fields a link may fill in, and `linkFeedback` in `src/lib/feedback.ts` builds every link, so a new entry point needs a call, not a form.
- 2026-12-22: a link fills in the page, the item, the source and the topic, never the message, the publication answer or the state. `scripts/site_check.py` fails a build that breaks this, or where a published edition or an item lacks its link.
- 2026-12-23: the Fontes page (PDL-159) is built from `src/config/sources.json`, the file the generator reads. Its pt-BR text (`escopo`, `site`, and `nome` for an organization) sits in the same entries, and the generator does not read it. The build fails when a source lacks its text, and `make site-check` fails when the page lacks a source, its scope, a domain, its site or its comment link.
- 2026-12-23: "Sugerir nova fonte" fills in the topic and the page, and no source (Filipe). The form requires the source, so the reader has to name it.
- 2026-12-23: the Fontes page stays `noindex` and is in the header navigation (Filipe).
- 2026-12-23: each item of a published edition has three small share icons under its text and above its source: the phone's share sheet, WhatsApp and "Copiar link" (PDL-162). Filipe chose this place and look over a row at the end of the edition, and chose that the icons share the item, not the edition. They pass on the item's title, its doses marked, and the canonical address with the item's anchor, never the address bar, so no tracking parameter goes along. `public/compartilhar.js` follows ADR-0008, so no ADR entry or CSP change was needed.
- 2026-12-23: feature requests and polls have a form of their own, linked from the footer (PDL-164). Its poll questions are replaced each round, which the feedback form cannot take: its links depend on fixed entry IDs. The link fills in nothing, and `make site-check` fails on one that does. The state question is the feedback form's.
- 2026-12-23: the corrections log (`/correcoes/`, PDL-163) is built from the editions' frontmatter: `motivoRetirada`, and `correcoes`, an optional list of `data` and `motivo` added for it. It is `noindex`, linked only by a small footer link (Filipe, 2026-12-21). A withdrawn edition appears by date and reason with no link, because nothing on the site links a withdrawn page (F2-07), and its earlier corrections are not shown.
- 2026-12-23: a typo is corrected without a log entry; any other correction gets one (`docs/operations.md`, "Correct an edition"). The eight editions corrected in PDL-174 were entered when the log was created.

## User feedback

- 2026-12-21, Filipe: readers should be able to comment, suggest and contribute without technical steps. That request opened this epic.

## Limitations

- No check opens the form: CI has no network step for it. If a question is deleted and created again, its entry ID changes and the links open the form without that field filled in, with no error.
- The form page is Google's and needs JavaScript; only the site's links work without it.
- The form and Privacidade say "o responsável pelo site" and name nobody (§4), so a reader's only contact is the form itself. A named contact for data requests belongs to the public release (PDL-84).
- A withdrawn edition has no feedback link: its page shows only the date and the reason (F2-07).
- Instagram takes a link from a page only through the phone's share sheet; it has no share address like `wa.me`. The phone and the app decide whether it is listed. In a browser without a share sheet the reader copies the link (PDL-162).
- The share sheet is tested with a stub: Chromium on Linux has none. On a Samsung phone (One UI), Filipe saw Instagram contacts first and then a list of apps with Instagram messages in it, and the item's title arrived with the link (2026-12-23). An iPhone is untested (PDL-162).
- An item's address is its position in the edition (`#Item-2`). A correction that removes or reorders items makes links already shared open another item (PDL-162).
- A shared address opens on its item, so the reader lands below the AI notice at the top of the page; the link preview carries its own ("Gerado por IA, sem revisão.") (PDL-162).
- The corrections log shows a withdrawn edition's own date, not the day it was withdrawn: the frontmatter does not record that day (PDL-163).
- No check notices a correction made without a `correcoes` entry, or with the field's name misspelled (PDL-163).
- A deleted edition file leaves no trace in the corrections log, such as the 2026-12-12 edition, deleted in PR #131 (PDL-163).

## Risks

- A reader may type a name, a contact or patient data in the message. It lands in the private Sheet, and Filipe deletes it at triage (`hi:personal-data`).
- Anyone can submit, with no sign-in, so spam is possible. Filipe can stop accepting responses ("Reader feedback").
- Google shows respondents its own "contact the form owner" link. It sends Filipe the reader's name and e-mail, and a reply would show Filipe's (`hi:personal-data`).
