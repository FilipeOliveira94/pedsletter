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
- 2026-12-23: each published edition has a share row (PDL-162, Filipe): the phone's share sheet, a WhatsApp link and "Copiar link". It shares the title, its doses marked, and the canonical address, never the address bar, so no tracking parameter is passed on. `public/compartilhar.js` follows ADR-0008, so no ADR entry or CSP change was needed.

## User feedback

- 2026-12-21, Filipe: readers should be able to comment, suggest and contribute without technical steps. That request opened this epic.

## Limitations

- No check opens the form: CI has no network step for it. If a question is deleted and created again, its entry ID changes and the links open the form without that field filled in, with no error.
- The form page is Google's and needs JavaScript; only the site's links work without it.
- The form and Privacidade say "o responsável pelo site" and name nobody (§4), so a reader's only contact is the form itself. A named contact for data requests belongs to the public release (PDL-84).
- A withdrawn edition has no feedback link: its page shows only the date and the reason (F2-07).
- Instagram takes a link from a page only through the phone's share sheet; it has no share address like `wa.me`. The phone and the app decide whether it is listed. In a browser without a share sheet the reader copies the link (PDL-162).
- The share sheet is tested with a stub: Chromium on Linux has none (PDL-162).

## Risks

- A reader may type a name, a contact or patient data in the message. It lands in the private Sheet, and Filipe deletes it at triage (`hi:personal-data`).
- Anyone can submit, with no sign-in, so spam is possible. Filipe can stop accepting responses ("Reader feedback").
- Google shows respondents its own "contact the form owner" link. It sends Filipe the reader's name and e-mail, and a reply would show Filipe's (`hi:personal-data`).
