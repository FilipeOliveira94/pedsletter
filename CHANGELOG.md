# Changelog

Release notes per milestone, most recently closed first (so v0.6.0 comes before v0.5.0, which was still open), grouped by what a reader or the operator gets. Written when a milestone closes, from its closed issues (`~/.agents/claude/frameworks/epics.md`). The entries up to v0.2.0 were written at the epics migration (2026-12-02) from the merged PRs.

## v0.6.0 More bedside calculators (2026-12-25)

- **Five new calculators:** each runs in the browser, shows its math and sources, and is checked against published cases. Like the first two, they say they are not clinically validated, stay out of search engines, and are linked only from each other.
  - Maintenance fluids by Holliday-Segar, per day and per hour ([PDL-58](https://github.com/FilipeOliveira94/pedsletter/issues/58), PR #207).
  - Preterm corrected age, from dates or from an age in months and days ([PDL-67](https://github.com/FilipeOliveira94/pedsletter/issues/67), PR #211).
  - Newborn weight loss, with the published threshold for the baby's age ([PDL-68](https://github.com/FilipeOliveira94/pedsletter/issues/68), PR #210).
  - Mid-parental target height, with SBP's range of 5 cm on each side ([PDL-69](https://github.com/FilipeOliveira94/pedsletter/issues/69), PR #208).
  - Estimated GFR by the 2009 Schwartz formula, for ages 1 to 16 ([PDL-70](https://github.com/FilipeOliveira94/pedsletter/issues/70), PR #209).
- **Choice of formula:** body surface area offers Mosteller, DuBois, Haycock and Gehan-George ([PDL-172](https://github.com/FilipeOliveira94/pedsletter/issues/172), PR #206).
- **Unusual and mismatched values:** an alert can say why a value is unusual, and it stays with the result after the confirmation ([PDL-58](https://github.com/FilipeOliveira94/pedsletter/issues/58)). Values that do not fit together, such as a current weight above the birth weight, give no result ([PDL-68](https://github.com/FilipeOliveira94/pedsletter/issues/68)).
- **On a phone:** the calculator list is one row that scrolls sideways, so the form fits the first screen ([PDL-214](https://github.com/FilipeOliveira94/pedsletter/issues/214), PR #216).
- **One rounding rule** ([PDL-213](https://github.com/FilipeOliveira94/pedsletter/issues/213))**:** maintenance fluids, target height and estimated GFR share one tested correction that keeps a half from rounding the wrong way. No result changed; BMI and body surface area do not use it yet and can show a half one digit low ([PDL-221](https://github.com/FilipeOliveira94/pedsletter/issues/221)).

## v0.4.0 First calculator on its own domain (2026-12-22)

- **Two calculators:** body surface area (Mosteller) and BMI run in the browser and show the values used, the math and their sources. Each is checked against at least five published cases. The BMI page gives no classification, because a child's BMI is read by age and sex. Both pages say they are not clinically validated, stay out of search engines, and are not linked from the site yet ([PDL-61](https://github.com/FilipeOliveira94/pedsletter/issues/61); the choice of these two, [PDL-59](https://github.com/FilipeOliveira94/pedsletter/issues/59)).
- **Safe input:** a decimal comma or point works, an ambiguous "3.450" is refused, an impossible value gives no result, and an unusual one asks for confirmation first ([PDL-53](https://github.com/FilipeOliveira94/pedsletter/issues/53), [PDL-54](https://github.com/FilipeOliveira94/pedsletter/issues/54), [PDL-56](https://github.com/FilipeOliveira94/pedsletter/issues/56)).
- **Checked math:** a calculator without published reference cases, or with one that does not match, fails CI ([PDL-55](https://github.com/FilipeOliveira94/pedsletter/issues/55)).
- **Privacy:** no typed value leaves the browser. A browser test proves it, and every page outside the calculators still loads no script ([PDL-57](https://github.com/FilipeOliveira94/pedsletter/issues/57)).
- **Own domain:** the site is on `pedsletter.com.br`, with HTTPS, and the old address redirects there ([PDL-80](https://github.com/FilipeOliveira94/pedsletter/issues/80), PR #139; [PDL-81](https://github.com/FilipeOliveira94/pedsletter/issues/81), PR #146).
- **Search engines:** the home, the editions and the Sobre, Aviso and Privacidade pages can be indexed, without clinical review (ADR-0007; [PDL-86](https://github.com/FilipeOliveira94/pedsletter/issues/86), PR #151).
- **Dose marks:** a dose in an edition title or a home summary carries the same mark as in the text ([PDL-107](https://github.com/FilipeOliveira94/pedsletter/issues/107), PR #145).

## v0.3.0 Editions publish on schedule (2026-12-19)

- **Schedule:** an edition comes out by itself on Monday, Wednesday and Friday at 06:17 Brasília. A Cloudflare Worker on the free plan starts the run, because GitHub's own scheduler started few runs on time; a backup at 08:47 stops when the day's edition exists, so each slot pays for at most one run. The first five slots, 2026-12-09 to 12-18, each published within about five minutes ([PDL-117](https://github.com/FilipeOliveira94/pedsletter/issues/117), PRs #118 and #131; [PDL-42](https://github.com/FilipeOliveira94/pedsletter/issues/42)).
- **Trial of the publishing path:** an invalid edition stays parked in its PR with the site unchanged, a run with a tiny budget stops before spending, and GitHub's failure notices reach the owner. With that, ADR-003 (App PR with auto-merge) is approved ([PDL-42](https://github.com/FilipeOliveira94/pedsletter/issues/42), PR #114).
- **Drop report:** a run that drops an item or the edition opens one `gate-drop` issue with the run, the item and the failed check, and no model text ([PDL-46](https://github.com/FilipeOliveira94/pedsletter/issues/46), PR #95).
- **Link previews:** a shared link shows the title, the AI-prefixed summary and the wordmark image ([PDL-121](https://github.com/FilipeOliveira94/pedsletter/issues/121), PR #122).
- **Agent tooling:** required checks are no longer cancelled by PR edits ([PDL-109](https://github.com/FilipeOliveira94/pedsletter/issues/109), PR #110).

## v0.2.0 Distinct look on any screen (2026-11-30)

- A violet identity in light and dark that follows the system setting, with self-hosted fonts and a wordmark made of four category blocks ([PDL-91](https://github.com/FilipeOliveira94/pedsletter/issues/91), PR #96).
- Each category (article, guideline, alert, news) has its own colour, shape and label, told apart without colour.
- On a phone, the "Nesta edição" list opens one item at a time; on a desktop, the list sits beside the open item.

## v0.1.0 First editions published by the App (2026-11-30)

- **Gate:** every generated item is checked before the push and again on the PR. Its numbers must be in the source, a dose must be attributed, names are blocked and links must resolve; a failing item is dropped and named ([PDL-43](https://github.com/FilipeOliveira94/pedsletter/issues/43), PR #33).
- **Number check:** reads shortened year ranges such as `2000-21` ([PDL-45](https://github.com/FilipeOliveira94/pedsletter/issues/45), PR #35). Three recorded windows passed it with no false block ([PDL-44](https://github.com/FilipeOliveira94/pedsletter/issues/44), PR #34).
- **Publishing:** the project's GitHub App opens the edition PR, and GitHub's auto-merge publishes it once the required checks pass. The first edition merged by itself on 2026-11-30 ([PDL-40](https://github.com/FilipeOliveira94/pedsletter/issues/40), PRs #36, #37 and #38).
- **Withdrawal:** an edition can be withdrawn and its page then says so; unknown URLs answer 404. An operations guide covers incidents, manual runs, rollback and key rotation ([PDL-41](https://github.com/FilipeOliveira94/pedsletter/issues/41), PR #39).

## Before v0.1.0 (2026-11-15 to 2026-11-29)

Work from the phase roadmap that had no GitHub issue. Its rows keep their old IDs in [`docs/history/ROADMAP-phases.md`](docs/history/ROADMAP-phases.md).

- **Plan and API trial:**
  - the repository, Cloudflare Pages and the decisions ADR-001 to ADR-004 (F0-01 to F0-11);
  - a paid trial of the Claude API that passed gate G0 (F0-08, PR #11).
- **Site:**
  - an Astro site on `pedsletter.pages.dev` with strict TypeScript and CI (F1-01, PR #19);
  - not indexable, with a page walker (F1-03, PR #22);
  - the AI and audience notices, info pages and dose marks (F1-04, PR #24);
  - an absence-of-authorship check (F1-06, PR #21) and an RSS feed (F1-08, PR #25).
- **Pipeline:**
  - edition schema validation (F2-01, PR #27);
  - PubMed collection with deduplication (F2-11, PR #28);
  - a generator calling the Claude API within a per-run cap (F2-12, PRs #29 and #31);
  - the Haiku 5.5 trial (F2-16, PR #26) and a free-tier model survey (F3-08, PR #23).
