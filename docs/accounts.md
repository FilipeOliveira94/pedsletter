# Accounts, repository settings and free-plan limits

What F0-01 checked on 2026-11-28: the accounts the project runs on, the repository settings, and the free-plan limits from the providers' current pages. No paid plan was bought. The Claude API account and its spend limit are in [`docs/spikes/F0-08-api-trial.md`](spikes/F0-08-api-trial.md) and ADR-004.

## Accounts

| Account | State on 2026-11-28 | How it was checked |
| --- | --- | --- |
| GitHub repository [FilipeOliveira94/pedsletter](https://github.com/FilipeOliveira94/pedsletter) | Public, GitHub Free | `gh api repos/FilipeOliveira94/pedsletter` → `visibility: public` |
| Claude API, workspace `pedsletter` | The production key lives in this workspace, the same one the F0-08 and F2-16 trials used (Filipe, 2026-11-29). The organization's US$30 monthly limit is still set (Filipe, 2026-11-29). The key is the `ANTHROPIC_API_KEY` secret of the GitHub Environment `generation`, which only `main` may deploy to (F2-12) | Filipe in the Console; the environment is set when F2-12 merges |
| GitHub App `pedsletter-bot` (F2-05) | Created by Filipe with the steps below: no webhook; repository permissions Contents, Pull requests and Issues read and write (Metadata read, which GitHub adds; Issues since F2-19, for the drop report); installed only on this repository. Its Client ID is the variable `BOT_APP_CLIENT_ID` and its private key the secret `BOT_APP_PRIVATE_KEY` of the GitHub Environment `publishing`, which only `main` may deploy to. Bot login `pedsletter-bot[bot]` (`src/config/publishing.json`) | Filipe created it on 2026-11-30, installed only on `pedsletter` (his read of the installation page); the `publishing` environment holds `BOT_APP_PRIVATE_KEY` and `BOT_APP_CLIENT_ID` (`gh api`, 2026-11-30). The App's page confirms the slug `pedsletter-bot` |
| Cloudflare Pages project `pedsletter` (`pedsletter.pages.dev`) | Free plan, linked to this repository by the Cloudflare Git integration; deployments paused by F0-01 and turned back on by Filipe on 2026-11-28 for F1-01, with the build settings below | F0-01: the `Cloudflare Pages` check run (app `cloudflare-workers-and-pages`) on `main` at `09061f2` failed, and the site answered 522. F1-01: that check run passed on the PR #19 branch, and its preview answers 200 (`docs/history/status-log.md`) |
| registro.br, domain `pedsletter.com.br` (PDL-80) | Registered on 2026-12-19 by the repository owner as an individual (ADR-006), for one year: expires 2027-12-19, renewed by hand ("Renew the domain" in `docs/operations.md`). About R$40 a year, outside the API limit. Two-factor login on. DNS delegated to Cloudflare's nameservers since 2026-12-20 (PDL-81); DNSSEC off. The registrant data lives only in the registro.br account; this file records none of it | `rdap.registro.br/domain/pedsletter.com.br` on 2026-12-19 and 12-20, read for status, dates, nameservers and the identifier type only (status `active` and two `*.ns.cloudflare.com` nameservers on 2026-12-20); Filipe confirmed on 2026-12-20 that the domain is active in the panel and two-factor login is on |
| Cloudflare zone `pedsletter.com.br` (PDL-81) | Free plan, same Cloudflare account as Pages, added by Filipe on 2026-12-20. Records created by the Pages custom domains: the apex and `www` CNAME to `pedsletter.pages.dev`, both proxied. Universal SSL certificate. One Single Redirect rule (`http://` and `www.` to the apex) and one account Bulk Redirect (`pedsletter.pages.dev` to the apex), as "Check the domain" in `docs/operations.md` describes. Zone HSTS setting off: the header comes from `public/_headers` | Filipe confirmed on 2026-12-20 that the zone is active on the Free plan and both custom domains are active with a certificate; public DNS answered for both names the same day; `make domain-check` records the rest |
| Google Search Console, Domain property `pedsletter.com.br` (PDL-150) | Free. Verified on 2026-12-24 by one TXT record at the apex of the Cloudflare zone, added by hand; the record stays for good. `/sitemap.xml` submitted and processed the same day, with 14 pages found. Setup and removal requests in `docs/operations.md`, "Takedown". This file records neither the token nor the Google account | Filipe confirmed the ownership, the sitemap status and that no other DNS record changed; public DNS answered with one verification record (counted, value not read) and `make domain-check` passed 11/11 on 2026-12-24 |
| Cloudflare Worker `pedsletter-schedule-trigger` (PDL-117) | Workers Free plan, same Cloudflare account as Pages. Two cron triggers, no route and no `workers.dev` URL; it dispatches `generate.yml` (ADR-005). Secret `GITHUB_TOKEN`: a fine-grained personal access token named `pedsletter-schedule-trigger`, this repository only, Actions read and write (and the Metadata read GitHub adds), about one year's expiry, stored only as the Worker secret. Steps in `docs/operations.md`, "External trigger" | Not deployed yet: Filipe deploys after PDL-117 merges |

The project was created with no build command and the output directory `dist`. The build Cloudflare runs when a project is created, on `09061f2`, failed. F1-01 set the build and turned deployments back on, with a preview per branch, none for forks, and `noindex` (section below). Production serves the site once F1-01 merges and `main` builds.

## Repository settings

Read with `gh api` on 2026-11-28. None was changed by F0-01.

| Setting | Value | Acceptance |
| --- | --- | --- |
| Ruleset `protect-main` (id 27377947) | `active`, target `~DEFAULT_BRANCH`, no bypass actors | Ruleset on `main`, nothing needs a bypass |
| Rule `pull_request` | `required_approving_review_count: 0`; merge, squash and rebase allowed | PR required with no required approval |
| Rule `non_fast_forward` | Present | No force push |
| Rule `deletion` | Present | No deletion |
| Required checks | `build` and `docs-lint`, source GitHub Actions (integration 15368), added by F1-01 on 2026-11-28; `authorship` added by Filipe on 2026-11-28 (F1-06, PR #21); `content` added with F2-13. Listed in `src/config/publishing.json` | GitHub's auto-merge waits on all four (F2-05); the `content` job also runs the App PR path check |
| Secret `AUTHORSHIP_BLOCKED_NAMES` | Repository Actions secret and Dependabot secret with the same value, set by Filipe for F1-06; the value is never written in the repository | Names reach the check only through a secret (F1-06); Dependabot PRs read only Dependabot secrets |
| Actions `default_workflow_permissions` | `read`; `can_approve_pull_request_reviews: false` | Default `GITHUB_TOKEN` is read-only |
| `secret_scanning`, `secret_scanning_push_protection` | `enabled` | Push protection on |
| `delete_branch_on_merge` | `true` | Workflow rule (merged branches deleted by GitHub) |
| `allow_auto_merge` | `true`, turned on by F2-05 on 2026-11-30 with Filipe's approval (`gh api -X PATCH repos/FilipeOliveira94/pedsletter -F allow_auto_merge=true`) | Auto-merge is available on this free public repository: the setting took, and the read-back shows `true` |
| Environment `generation` | Deployment branches: `main` only. Secret `ANTHROPIC_API_KEY` (F2-12) | Only the `generate` job of the Generate edition workflow declares it |
| Environment `publishing` | Created by F2-05 on 2026-11-30: deployment branches `main` only. Secret `BOT_APP_PRIVATE_KEY` and variable `BOT_APP_CLIENT_ID` set by Filipe | Only the `publish` job declares it, so no job holds both keys (Filipe, 2026-11-30) |

Open item for F2-05: the `pull_request` rule also reports `require_extra_approval_for_unattributed_changes: true`. The App commits the edition through the contents API, so GitHub makes and signs the commit as the App. Settled on 2026-11-30: the first App PR (#37) merged with no approval and no bypass, so the flag stays on.

Commands:

```sh
gh api repos/FilipeOliveira94/pedsletter -q '{visibility, delete_branch_on_merge, allow_auto_merge, security_and_analysis}'
gh api repos/FilipeOliveira94/pedsletter/rulesets/27377947 -q '{conditions, rules, bypass_actors}'
gh api repos/FilipeOliveira94/pedsletter/actions/permissions/workflow
gh api repos/FilipeOliveira94/pedsletter/commits/main/check-runs -q '.check_runs[] | [.name, .app.slug, .conclusion]'
```

## GitHub App setup (F2-05)

Filipe does these steps once; none of them can be done from a script. The App's name must not name a person (AGENTS.md §4).

1. GitHub → Settings → Developer settings → GitHub Apps → New GitHub App. Name `pedsletter-bot` (if it is taken, pick another neutral name and change `botLogin` in `src/config/publishing.json` to `<slug>[bot]`). Homepage URL: the repository URL. Webhook: untick **Active**.
2. Repository permissions: **Contents** read and write, **Pull requests** read and write, **Issues** read and write (F2-19). Nothing else; GitHub adds Metadata read. No account permissions, no events. "Where can this GitHub App be installed?": **Only on this account**.
3. Create the App, copy its **Client ID**, and generate a private key (a `.pem` file).
4. Install App → **Only select repositories** → `pedsletter`.
5. Store the key and the ID in the `publishing` environment, then delete the local `.pem`:

```sh
gh secret set BOT_APP_PRIVATE_KEY --env publishing --repo FilipeOliveira94/pedsletter < pedsletter-bot.pem
gh variable set BOT_APP_CLIENT_ID --env publishing --repo FilipeOliveira94/pedsletter --body '<Client ID>'
```

Checks. GitHub lists an App's installations only to an App token, not to the `gh` login, so the installation is read in the UI: Settings → Applications → Installed GitHub Apps → `pedsletter-bot` → Configure shows "Only select repositories: pedsletter" and the three permissions. The environment is read with `gh`:

```sh
gh api repos/FilipeOliveira94/pedsletter/environments/publishing/secrets -q '.secrets[].name'
gh api repos/FilipeOliveira94/pedsletter/environments/publishing/variables -q '.variables[].name'
```

The variable holds the App's Client ID (it starts with `Iv`), not the numeric App ID. The App is private to this account, so `gh api /apps/pedsletter-bot` answers 404; its page is <https://github.com/apps/pedsletter-bot>.

Each run of the Generate edition workflow creates a token for this one repository (`actions/create-github-app-token`) in the `publish` job with Contents and Pull requests write, and, only when the run dropped something, another in the `report` job with Issues write; each expires within the hour and is revoked when its job ends. The workflow rules are tested in `tests/test_workflows.py`.

### Issues permission and the `gate-drop` label (F2-19)

An App created before F2-19 has only Contents and Pull requests. Filipe adds Issues once:

1. Settings → Developer settings → GitHub Apps → `pedsletter-bot` → Permissions & events → Repository permissions → **Issues: Read and write** → Save changes.
2. Settings → Applications → Installed GitHub Apps → `pedsletter-bot` → **Review request** → Accept new permissions. Until then the installation keeps the old permissions, and the `report` job's token step fails; the edition PR is a separate job and still opens.
3. Create the label the issue carries (`dropReportLabel` in `src/config/publishing.json`):

```sh
gh label create gate-drop --repo FilipeOliveira94/pedsletter --description "Items or an edition dropped by the pre-push gate (F2-19)" --color D93F0B
```

Checks: the installation page lists Contents, Issues and Pull requests read and write, and Metadata read; this prints the label:

```sh
gh label list --repo FilipeOliveira94/pedsletter --search gate-drop
```

## Free-plan limits

From the providers' pages, read on 2026-11-28. Expected use: 13 generation runs a month (ADR-004), one production build per merge and one preview build per branch push once F1-01 turns them on.

| Provider and limit | Free plan | Expected use | Source |
| --- | --- | --- | --- |
| Cloudflare Pages builds | 500 a month, 1 at a time per account, 20-minute timeout | Tens a month (edition PRs and code PRs, with previews) | [Pages limits](https://developers.cloudflare.com/pages/platform/limits/) |
| Cloudflare Pages files | 20,000 per site, 25 MiB per file | About 160 editions a year, a few pages each | Same |
| Cloudflare Pages `_headers` | 100 rules, 2,000 characters per line | A few rules (F1-03 CSP and `X-Robots-Tag`, PDL-81 HSTS) | Same |
| Cloudflare Pages `_redirects` | 2,000 static and 100 dynamic | None planned | Same |
| Cloudflare Pages deployments | Kept 30 days; the 100 most recent and the current production one always kept | Rollback (F2-07) uses recent deployments | Same |
| Cloudflare Pages custom domains | 100 per project | Two: `pedsletter.com.br` and `www.pedsletter.com.br` (PDL-81) | Same |
| Cloudflare Single Redirects | 10 rules per zone | One (`http://` and `www.`, PDL-81) | [Redirects](https://developers.cloudflare.com/rules/url-forwarding/) |
| Cloudflare Bulk Redirects | 15 rules, 5 lists, 10,000 URLs per account | One rule, one list, one URL (`pedsletter.pages.dev`, PDL-81) | [Redirecting *.pages.dev to a custom domain](https://developers.cloudflare.com/pages/how-to/redirect-to-custom-domain/) |
| Cloudflare Pages bandwidth | Not stated on the limits page | Personal use | Same |
| GitHub Actions | Standard GitHub-hosted runners free in public repositories, no minute limit stated; larger runners are billed | CI per PR and 13 generation runs a month on standard runners | [About billing for GitHub Actions](https://docs.github.com/en/billing/managing-billing-for-your-products/managing-billing-for-github-actions/about-billing-for-github-actions) |
| GitHub rulesets | Up to 75 per repository | One | [About rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/about-rulesets); the active ruleset above shows it works on this free public repository |
| GitHub push protection | Push protection for users is on by default for public repositories; repository push protection needs Secret Protection | On for this repository | [About push protection](https://docs.github.com/en/code-security/secret-scanning/introduction/about-push-protection); the repository setting above |

Fork PRs get no Cloudflare preview, and no setting turns one on (read 2026-11-28 for F1-01). The [GitHub integration page](https://developers.cloudflare.com/pages/configuration/git-integration/github-integration/): "Note that preview URLs will not be created for pull requests created from forks of your repository." The [known issues page](https://developers.cloudflare.com/pages/platform/known-issues/): "Commits/PRs from forked repositories will not create a preview." Not exercised: there is no second GitHub account to open a fork PR, and Filipe accepted the docs as evidence. The [preview deployments page](https://developers.cloudflare.com/pages/configuration/preview-deployments/) adds that "every preview deployment generated by Cloudflare Pages includes the X-Robots-Tag: noindex HTTP response header"; `public/_headers` also sends it on production.

Rollback, pausing production deploys and key revocation are in the operations guide, [`docs/operations.md`](operations.md) (F2-07).

Branch build controls (Settings > Build > Branch control): "Enable automatic production branch deployments" off pauses production; preview branches set to "None" pause previews ([Git integration](https://developers.cloudflare.com/pages/configuration/git-integration/), [branch build controls](https://developers.cloudflare.com/pages/configuration/branch-build-controls/)).

## Cloudflare Pages build (F1-01)

Set by Filipe in the dashboard (Settings > Build); the agent has no access to it.

| Setting | Value |
| --- | --- |
| Framework preset | None (Astro also works) |
| Build command | `npm run build` |
| Build output directory | `dist` |
| Environment variable | `NODE_VERSION` = `22.23.4` (same as `.nvmrc`), production and preview |
| Production branch | `main`, automatic deployments on |
| Preview branches | All non-production branches |

Each branch push builds a preview at `<branch>.pedsletter.pages.dev`, with `/` turned into `-` and the label cut to 28 characters (`feat/F1-03-site-nao-indexavel` became `feat-f1-03-site-nao-indexave`; the PR's `Cloudflare Pages` check gives the exact URL). The Cloudflare preview is not a GitHub required check: it builds outside GitHub Actions.
