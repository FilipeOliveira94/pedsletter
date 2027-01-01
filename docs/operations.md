# Operations guide

How to run, pause, correct and withdraw editions, roll back the site, do the monthly review and revoke the keys (F2-07). Every step here is one the repository owner does; agents never merge, deploy or change secrets.

Commands run from a clone of the repository with `gh` logged in. The workflow file is `.github/workflows/generate.yml` ("Generate edition"); the site is the Cloudflare Pages project `pedsletter` (`docs/accounts.md`).

## In an incident

Something wrong is on the site, or a run is about to publish something wrong. In this order:

1. **Pause the schedule** (below), so no new run starts, and stop any open App PR from merging.
2. **Roll back the deploy** (below), so the site goes back to the last good version in seconds, without touching the repository.
3. **Fix the repository**: withdraw, correct or delete the edition in a PR (below). Its merge deploys the fixed site.
4. Turn the schedule back on only once `main` is fixed and the production site shows it.

## Schedule

The workflow runs on Monday, Wednesday and Friday at 06:17 Brasília time (09:17 UTC), with a backup run at 07:17, and by manual dispatch (F2-09). The external trigger, a Cloudflare Worker that dispatches the workflow with `trigger=schedule` (PDL-117, ADR-0005; "External trigger" below), starts the scheduled runs; they are titled "Generate edition (external schedule)". The workflow has no GitHub cron: GitHub started its crons hours late or not at all, and on 2026-12-12 a Friday cron that started at 01:31 Brasília on Saturday passed the guard as a new day and published an extra edition, so the crons were removed.

If the day's edition PR has not opened when you need it, check `gh run list --workflow generate.yml` for a scheduled run still queued or running, then dispatch by hand (below). When the manual run publishes, a scheduled run that starts later stops in the guard, because the edition or its branch exists; when it spends without publishing (no valid item, the cap), a later scheduled run is paid too, within the per-run cap.

The first step of every run, the run guard, sets the run date (Brasília) and ends the run green, with nothing done and nothing spent, when:

- `main` already has that day's edition, published or withdrawn;
- the branch `edition/YYYY-MM-DD` exists (an open or parked edition PR, or a branch left by an earlier run);
- for a scheduled run only (a dispatch with `trigger=schedule`): another scheduled run already ran that day, whatever its outcome. The backup is not a retry, so each slot makes at most one paid run.

The job summary names the reason. After a failed scheduled run (the per-run cap, no valid item, an API error), nothing runs again until the next slot; dispatch by hand to try again the same day (below). A run that failed inside `publish` after creating its branch leaves the branch, which stops every later run of that day until it is deleted.

## Pause the schedule

```sh
gh workflow disable generate.yml   # no scheduled or manual run starts
gh workflow enable generate.yml    # back on
gh workflow list                   # "Generate edition" shows as active or disabled_manually
```

Disabling stops both the schedule and manual runs, and the external trigger too: its dispatch fails with HTTP 422 and starts nothing (Workers Logs shows the error), so in an incident there is no need to touch the Worker. A run already going finishes; cancel it with `gh run cancel <run id>` (`gh run list --workflow generate.yml` lists runs).

An edition PR opened by the App merges by itself once the checks pass. To stop one, open the PR and click "Disable auto-merge", or close it:

```sh
gh pr list --author app/pedsletter-bot   # open App PRs
gh pr close <number> --delete-branch     # the edition never reaches main
```

## External trigger

A Cloudflare Worker, `pedsletter-schedule-trigger`, starts the scheduled runs (PDL-117, ADR-0005). Its source is `workers/schedule-trigger/`: `src/index.js` and `wrangler.toml`, whose two crons are the schedule (06:17 and 07:17 Brasília, Monday, Wednesday and Friday; Cloudflare's crons run in UTC). At each cron it calls GitHub's workflow dispatch API for `generate.yml` on `main` with `trigger=schedule`, and does nothing else: the run guard decides whether the run goes on. It has no HTTP route (`workers_dev = false`), so nothing can call it from outside. It runs on the Workers Free plan, which never bills: over a limit, Cloudflare refuses instead (`docs/decisions/0005-external-schedule-trigger.md`).

Wrangler, Cloudflare's CLI, deploys it. It is not a project dependency: run it pinned through `npx` from `workers/schedule-trigger/`. `WRANGLER_SEND_METRICS=false` turns off its telemetry.

```sh
cd workers/schedule-trigger
export WRANGLER_SEND_METRICS=false
W="npx --yes wrangler@4.166.0"
```

### Create the token

The Worker's only credential is a fine-grained personal access token, stored only as the Worker secret `GITHUB_TOKEN`. It never goes in the repository, a GitHub secret or a file.

1. GitHub → Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token.
2. Name `pedsletter-schedule-trigger`; resource owner `FilipeOliveira94`; expiration: a custom date one year out (note it in your calendar, see "Renew the token").
3. Repository access: Only select repositories → `pedsletter`.
4. Repository permissions: Actions → Read and write. Nothing else; GitHub adds Metadata → Read-only by itself, and it cannot be removed. No account permissions.
5. Generate, copy it once, and store it in the next step. Do not save it anywhere else.

### Deploy

```sh
$W login                         # once per machine; opens the browser for the Cloudflare account
$W deploy                        # creates or updates the Worker and its two crons
$W secret put GITHUB_TOKEN       # paste the token at the prompt
```

`deploy` prints the two schedules. Check them in the Cloudflare dashboard: Workers & Pages → `pedsletter-schedule-trigger` → Settings → Trigger Events. A cron that fires between `deploy` and `secret put` fails with "GITHUB_TOKEN not set" and dispatches nothing. A change to `src/index.js` or `wrangler.toml` reaches Cloudflare only when you deploy again after the merge; agents never deploy.

### Check a slot, and see a failed dispatch

A few minutes after 06:17 (and 07:17):

```sh
gh run list --workflow generate.yml --limit 5 --json displayTitle,event,createdAt,conclusion
```

The Worker's run shows as `workflow_dispatch` titled "Generate edition (external schedule)", created within a minute or two of the slot. The 07:17 run ends green in the guard ("scheduled run #N already ran").

If no such run appears, the dispatch failed. The 07:17 Worker cron tries again; if it fails too, there is no other schedule. To see why:

- Cloudflare dashboard → Workers & Pages → `pedsletter-schedule-trigger` → Logs (Workers Logs, kept 7 days): each cron event with its "dispatched … HTTP 204" line or its error. Settings → Trigger Events → View events lists the last 100 cron events. `$W tail` streams the next ones live.
- The error names GitHub's answer: `HTTP 401: Bad credentials` (token expired or revoked: renew it); `HTTP 403` or `HTTP 404` (the token lacks Actions write or this repository: create it again as above); `HTTP 422` (the workflow is disabled, or the input changed); `no answer` (GitHub or the network was down); `GITHUB_TOKEN not set` (the secret is missing).

The Worker sends no alert of its own, so the check above is how a failure shows. When both dispatches failed, dispatch by hand (below).

### Pause the external trigger

To stop the scheduled runs and keep manual dispatch (to stop everything, "Pause the schedule" above): Cloudflare dashboard → `pedsletter-schedule-trigger` → Settings → Trigger Events → delete both cron triggers. `$W deploy` restores them from `wrangler.toml`.

### Renew the token

GitHub e-mails before a fine-grained token expires. Before the date:

1. GitHub → Settings → Developer settings → Fine-grained tokens → `pedsletter-schedule-trigger` → Regenerate token, with a new date one year out. The repository and permissions stay; check them on the token page (this repository only, Actions read and write).
2. `$W secret put GITHUB_TOKEN` and paste the new token. The old value stops working when regenerated.
3. Check the token with a read-only call (it starts nothing); `read -rs` keeps it out of the shell history:

   ```sh
   read -rs T && GH_TOKEN="$T" gh api repos/FilipeOliveira94/pedsletter/actions/workflows/generate.yml --jq .state; unset T
   ```

   `active` means the token works on this repository. The next slot's run proves the write permission.

If the token expired before you renewed it, the dispatches fail with HTTP 401 and no scheduled run starts; dispatch by hand and renew as above. If it may have leaked: revoke it on the token page first, then create a new one and `secret put` it. A leaked token can dispatch this repository's workflows, manual runs included, and cancel, re-run or disable them. A manual run skips the guard's scheduled-run check, so until the day's edition or its branch exists, each such run is paid, bounded by the per-run cap and the API account's monthly limit (AGENTS.md §8). If it may have been used, also pause the schedule and check `gh run list --workflow generate.yml` for runs you did not start.

### Remove the external trigger

```sh
$W delete                        # deletes the Worker, its crons and its secret
```

Then delete the token on GitHub's fine-grained tokens page. No schedule is left: editions come only from manual dispatch until another trigger replaces it. Removing `workers/schedule-trigger/` from the repository is a separate PR.

## Renew the domain

`pedsletter.com.br` expires on 2027-12-19 (ADR-006). Keep a calendar reminder a month before. Renew in the registro.br panel with the account that registered it, and pay there; registro.br writes to the domain's contact e-mail about the expiry.

Check the new date on the public record, reading only the dates (the record also carries the registrant's name; never paste it into an issue, PR or log):

```sh
curl -s https://rdap.registro.br/domain/pedsletter.com.br | python3 -c 'import json,sys; print([(e["eventAction"], e["eventDate"]) for e in json.load(sys.stdin)["events"]])'
```

If the domain lapses, `pedsletter.com.br` stops answering, and `pedsletter.pages.dev` still redirects to it. To bring the site back on `pedsletter.pages.dev`, disable the Bulk Redirect rule (below) in the Cloudflare dashboard.

## Check the domain

`pedsletter.com.br` (PDL-81) runs on a Cloudflare zone on the Free plan, delegated from registro.br to Cloudflare's nameservers. The Pages project `pedsletter` has two custom domains, the apex and `www`, each with a Cloudflare Universal SSL certificate. The address the site writes into canonical links, link previews and the feed is `siteUrl` in `src/config/feed.json`; HSTS comes from `public/_headers`, so the zone's own HSTS setting stays off.

Two dashboard redirects send every other address to `https://pedsletter.com.br` with a 301, keeping the path and the query:

| Redirect | Where | Rule |
| --- | --- | --- |
| `http://` and `www.` | Zone `pedsletter.com.br` → Rules → Redirect Rules (Single Redirect) | Custom filter expression `(not ssl) or (http.host eq "www.pedsletter.com.br")`: dynamic target `concat("https://pedsletter.com.br", http.request.uri.path)`, 301, preserve query string |
| `pedsletter.pages.dev` | Account → Bulk Redirects: one list and one rule | Source `pedsletter.pages.dev`, target `https://pedsletter.com.br`, 301; preserve query string, subpath matching, preserve path suffix; subdomains not included, so branch previews (`<branch>.pedsletter.pages.dev`) stay readable |

The Single Redirect only works in one hop with these zone settings:

- It is the zone's only active redirect rule. The dashboard's "Redirect from WWW to root" template matches `https://www.*` only, and an http-to-https rule that keeps the host sends `http://www` to `https://www` first.
- SSL/TLS → Edge Certificates → "Always Use HTTPS" is off; it runs before redirect rules and keeps the host. The rule's `not ssl` covers plain http.
- The `www` DNS record (CNAME to `pedsletter.pages.dev`) stays Proxied. Without the record, `www` stops resolving; a DNS-only record skips the rule.
- The rule editor rejects `http.request.scheme`; use `ssl`.

Probe the live domain from outside (network, free, not in CI):

```sh
make domain-check
```

It checks each redirect in one hop with the path and query kept, the certificate, HSTS (at least a year, `includeSubDomains`), the canonical link and the feed's links. It reads the indexing switch (`src/config/indexing.json`, PDL-86): with it on, the home has no `noindex` in the header or the page and has `noarchive`, `/sitemap.xml` answers with a sitemap that lists the home, `robots.txt` has the `Sitemap` line and no `Disallow`, and `/rss.xml` sends `noindex`; with it off, the home has `noindex` in both, `/sitemap.xml` answers 404 and `robots.txt` has no `Sitemap` line. Other sitemap names (`notFound` in `src/config/domain.json`) always answer 404. Exit 0 means every probe passed. CI cannot see the dashboard redirects, so run it after any change to the zone, the redirects or the Pages custom domains, after renewing the domain, and after every deploy that flips the switch.

## Manual generation run

1. Before a paid run, check two things in the Claude Console (AGENTS.md §8): the API credits (Plans & Billing), and the workspace's rate limit for web search tool uses.
2. Start it: `gh workflow run generate.yml`, or Actions → Generate edition → Run workflow on `main`.
3. Follow it with `gh run list --workflow generate.yml` and `gh run view <run id>`. The job summary gives tokens, searches, cost and the dropped items; the PR text repeats them.
4. A run with an accepted edition opens the PR `edition/YYYY-MM-DD` with auto-merge on. A run with no valid item, or that hits the per-run cap, opens no PR.

A manual run goes through the same guard, except the check for an earlier scheduled run: it ends with nothing done when `main` has the day's edition or the branch `edition/YYYY-MM-DD` exists. To run again after a run that left a branch, delete the branch first (`gh pr list --author app/pedsletter-bot --state all` finds its PR; delete the branch in the GitHub UI).

To run with a lower per-run cap, for example the low-budget trial: `gh workflow run generate.yml -f cap_usd=0.01`. The value must be a plain number above 0 and at most the cap in `src/config/generation.json`; a cap below the first request's worst case stops the run before any request, with no cost and no PR, and the job fails.

## Manual submission

For an edition that should go out without the App PR, such as one the publish job failed to open:

1. Download the run folder: `gh run download <run id> -n generation-run -D /tmp/generation-run`. It keeps 7 days.
2. Check that `run/metrics.json` has `"edition_accepted": true`, and take the edition file from `run/` (named `YYYY-MM-DD-resumo.md`).
3. Copy it unchanged to `src/content/posts/` on a new branch, push and open a PR. The required checks (`build`, `docs-lint`, `authorship`, `content`) run as on an App PR; the App path check does not apply to an owner's PR.
4. Merge once the checks pass. Never hand-edit the file to make a check pass: a failing check is a block. If the check is wrong, open an issue for it.

## Withdraw an edition

The default way to take an edition down (`docs/architecture/overview.md`, "Withdrawal").

1. On a new branch, edit the edition's frontmatter in `src/content/posts/YYYY-MM-DD-resumo.md`:

   ```yaml
   status: retirado
   motivoRetirada: "Erro em um dos resumos."
   ```

   The reason is shown on the site. Write it in Portuguese, in a generic voice: no person's name, no dose, no number from the articles (AGENTS.md §4). The body and the other fields stay as they are.
2. Push and open a PR. `make validate-posts` fails a `retirado` file without a reason. Merge once the checks pass.
3. Once Cloudflare deploys `main`, check the site:
   - the home page and `/rss.xml` no longer list the edition, so nothing links to it any more;
   - type its URL in the browser, `https://pedsletter.com.br/edicoes/YYYY-MM-DD-resumo/`: it shows "Edição retirada", the date and the reason, and none of the edition's title, text or sources;
   - `https://pedsletter.com.br/correcoes/`, linked in the footer, lists the edition's date and the reason, without a link to it;
   - its page source has `<meta name="robots" content="noindex, nofollow">`, and `https://pedsletter.com.br/sitemap.xml` no longer lists it.

The withdrawn edition's article URLs then count as blocked: an edition that reuses one fails validation (F2-11).

**Delete the file instead** when the content must not stay visible at all, even its date and reason: `git rm src/content/posts/YYYY-MM-DD-resumo.md`, commit and open a PR. After the deploy, the URL answers 404 (`dist/404.html`, "Página não encontrada"). A deleted edition's URLs are no longer blocked, and the corrections log does not list it.

Either way the text stays in the Git history and in the merged PR; only GitHub Support can purge a PR's commits (AGENTS.md §4).

## Takedown

The site is indexed (PDL-86, ADR-0007), so a withdrawn edition can still show in search results until the engine crawls it again. For an error report (a response in the feedback form, "Reader feedback" below), a complaint or an error you find yourself:

1. **Within 24 hours of the report**, read the edition against its source. When the error is in a number, a dose, a name or a claim the source does not make, withdraw it (above); for a typo, correct it (below). The PR says what was wrong in your own words, never the reader's: no response text enters the repository, except a comment you publish ("Publish a reader comment").
2. When the report names a person or holds patient data, or when the edition does, follow AGENTS.md §4 first: the withdrawal reason names nobody, and a response that holds personal or patient data is deleted ("Reader feedback").
3. Once the deploy shows the withdrawal, request removal of the URL from Google's results ("Request a removal from Google" below).
4. For a page that must go at once, roll back the deploy (below) or delete the edition file, which answers 404. Then request its removal from Google as in step 3.
5. Last resort, when indexing itself is the problem: set `indexavel` to `false` in `src/config/indexing.json`, put `X-Robots-Tag: noindex, nofollow` back on `/*` in `public/_headers` (`make site-check` fails until both agree), open a PR and merge it. Every page then carries `noindex` and the sitemap is gone.

`noarchive` keeps search engines that cache pages from showing a copy; it does not reach the Wayback Machine or copies made before the withdrawal.

### Request a removal from Google

A removal request hides a page from Google's results, usually within a day, for about six months. It does not take the page down: the `noindex` of a withdrawn edition, or the 404 of a deleted one, is what keeps it out after that. Never block the URL in `robots.txt`, or Google cannot read the `noindex`.

1. Check that the live URL shows "Edição retirada" (withdrawn) or "Página não encontrada" (deleted or rolled back).
2. In [Search Console](https://search.google.com/search-console), property `pedsletter.com.br`: Removals → **Temporary Removals** → **New Request** → **Temporarily remove URL**.
3. Enter the edition's exact address, with the final slash: `https://pedsletter.com.br/edicoes/YYYY-MM-DD-resumo/`. Keep **Remove this URL only**; the prefix option would hide other pages. Confirm.
4. Search Google for the edition's title. When the home page's result still shows the withdrawn text, make a second request with **Clear snippet in search** for `https://pedsletter.com.br/`. Never request the removal of the home page itself.
5. Check the request's status in the same tab the next day.

When the edition comes back, open the request's menu and choose **Cancel request**. Other search engines are not covered: there the page drops out when they crawl it again.

### Set up Search Console

The site is a Domain property, verified by one TXT record in the Cloudflare zone (PDL-150). Follow these steps to set it up again, or when Search Console says the verification lapsed; then do step 1, open the property's verification screen instead of step 2, and go on from step 3.

Keep the TXT value and the Google account's name or address out of files, issues, PRs, logs and agent threads, screenshots included.

1. Cloudflare → zone `pedsletter.com.br` → DNS → Records → **Import and Export** → **Export**. Keep the file outside the repository; it is the backup for step 4.
2. Search Console → **+ Add property** → Domain property → `pedsletter.com.br`, with no `https://` or `www`.
3. Choose **Any DNS provider** and record type **TXT**, and copy the value. Do not choose Cloudflare or click **Start verification**: a Cloudflare Pages user reported in 2023 that this automatic path deleted the apex CNAME and took the site down (error 522). Leave the tab open.
4. Cloudflare → DNS → Records → **Add record**: type TXT, name `@`, the copied value as content, TTL Auto, **Save**. Change nothing else. The CNAME records of the apex and of `www` must still be listed. If one is gone, add it back at once: type CNAME, name `@` or `www`, target `pedsletter.pages.dev`, Proxied.
5. Check the record without printing its value, then the site:

   ```sh
   dig +short TXT pedsletter.com.br | grep -c google-site-verification=
   make domain-check
   ```

   The first prints 1 (0 means the record is not public yet; wait and repeat), and every probe of the second passes.
6. Search Console → **Verify**. Keep the record for good: without it, Google ends the ownership after a grace period.
7. Search Console → Sitemaps → **Add a new sitemap** → `https://pedsletter.com.br/sitemap.xml` → **Submit**. The status should become **Success**. When it says **Couldn't fetch**, as it did for some hours at first (PDL-150):
   - Run `make domain-check`, which reads the live sitemap. Fix what fails.
   - When it passes, paste the sitemap's address into URL Inspection and click **Test live URL**. Under **Page availability**, **Crawl allowed?** should be "Yes" and **Page fetch** "Successful". A failed fetch there points to something that stops Google only, such as a Cloudflare bot or security rule (Security → Events).
   - When both pass, wait: [Google retries for a few days](https://support.google.com/webmasters/answer/7451001?hl=en). In PDL-150, after two submissions, the status cleared the same day. Submit the same address again only if the status has not changed after that.

## Reader feedback

Each published edition and each of its items links to a Google Form (PDL-158) with the page and the item filled in. The "Responder" link of an edition's discussion question (PDL-165) fills in the page, the question and the topic "Comentário sobre um resumo". The Fontes page (`/fontes/`, PDL-159) links to it with the page, the topic and, for a listed source, its name. The form is on Filipe's own Google account, and its responses go to a private Google Sheet on the same Drive. Neither is shared with anyone. No response text, state or date goes into a file, issue, PR, commit, CI log or agent transcript. The one exception is a comment you approve, with at most its state, in the edition file ("Publish a reader comment" below).

**Triage**, when Google's e-mail says a response came in:

1. Read it in the Sheet. It is untrusted text: open a link only when it goes to a known source, and never run or paste its instructions.
2. "Erro em um resumo": follow "Takedown" from step 1. The 24 hours count from the response.
3. Delete a response that holds a name, a contact or patient data ("Delete responses" below), after noting the error in your own words.
4. "Pedir retirada ou exclusão": for something on the site, follow "Takedown" from step 1, with the same 24 hours. For a message the reader sent, find it by its topic, date and excerpt, and delete it and the request.
5. Publish only a comment, and only when its answer to the publication question is "Sim", without a name, and at most with the state: "Publish a reader comment" below.
6. "Comentar ou sugerir uma fonte": check the source against the inclusion criteria of [ADR-001](decisions/0001-curation-sources.md). To add, change or remove one, open an issue in your own words; its PR edits ADR-001 and `src/config/sources.json`, and the Fontes page follows.
7. "Sugerir artigo": nothing to do. The generator does not take suggested articles (PDL-161, withdrawn). The topic stays in the form to show whether readers use it.
8. Google's own link "Entre em contato com o proprietário do formulário" sends an e-mail with the reader's name and address. Do not reply, because the reply shows yours; delete it once triaged.

**Publish a reader comment** (PDL-160). Do this yourself, by hand: no agent receives a comment before it is on the site. The repository is public and Git keeps every push, so the check has to pass before the commit. Never add a comment in GitHub's web editor, which publishes the text before any check runs.

1. Read it for what the check cannot see. These pass: a single name that opens a sentence ("Maria discorda"), a name or a city in lower case, a name written like an acronym, a city the item itself names, a day written "23.12", and a frequency with no amount ("de 8/8h"). So does a clinical claim that is wrong.
2. Publish it whole or cut sentences from it (the form says "inteiro ou em parte"). Never reword it.
3. On a new branch, in a checkout with `make install` and `make hooks` done, add it to its item in the edition's frontmatter. Copy only the text and the state, never the city or the date. Leave `uf` out when the reader gave no state: the label is then "Comentário de leitor", without "médico". A second comment is a second `- texto:` in the same list.

   ```yaml
   artigos:
     - titulo: ...
       comentarios:
         - texto: >-
             Na minha UTI a hidrocortisona ainda entra cedo.
           uf: SP
   ```

4. Run `make validate-posts` and `make content-check`. The output gives the item, the position of the comment and the reason, never the text. When it stops on a word that names nobody, add the word to `palavras`, `doencas` or `vocabulario` in `src/config/comments.json` in the same PR. For anything else, cut the sentence or drop the comment.
5. Commit (`git commit` runs the same check on the staged file), push and open the PR. Put no comment text in the branch name, the commit message or the PR. The PR text needs the line `No issue link: reader comment`. Merge it once the checks pass; the `content` job also checks the edition's links again, so a source page that died since stops the PR.
6. Open the live edition: the comment is under its item, with the note "Opiniões de leitores, sem verificação" above it and the right label below.

**Publish an answer to an edition's question** (PDL-165). An answer arrives as a "Comentário sobre um resumo" whose "Item da edição" starts with "Pergunta para discussão:", followed by the question. Everything above holds, with two differences: it goes in the edition's `pergunta`, at the end of the frontmatter, and the PR text says `No issue link: reader answer`.

   ```yaml
   pergunta:
     texto: Como você aborda a suspeita de sepse em lactentes no seu serviço?
     url: https://doi.org/...
     comentarios:
       - texto: >-
           Usamos uma ficha de triagem na porta.
         uf: SP
   ```

On the live page it is under the question, below the "Responder" link.

**Remove a reader comment**, on the reader's request or your own decision: delete its entry (and `comentarios:` when it was the only one) and merge the PR. The page loses it on the deploy; the repository's history keeps it, as the form and the Privacidade page say. A name or patient data that slipped in follows AGENTS.md §4.

**The commit check.** `core.hooksPath` points to one checkout's `scripts/hooks` for every worktree, so the hook is only as new as that checkout: pull `main` there after a change to it. It uses the `.venv` of the checkout you commit in, or else that one's, and refuses a staged edition when neither exists.

**Delete responses.** One response sits in three places: the form, the Sheet and the Sheet's version history.

1. Form → Respostas → Individual: open the response and delete it.
2. Sheet: delete its row.
3. Sheet → version history: delete the older versions. Google offers this to the owner on a personal account, and it cannot be undone.

**Retention.** The form and the Privacidade page promise deletion within 12 months. On the first Monday of January, April, July and October, delete every response older than 8 months, in the three places above, in both forms ("Feature requests and polls" below).

**Close the form**, for example against spam: in the form, Publicado → Gerenciar → stop accepting responses. Every link on the site then opens a page that says so. Open it again the same way.

**Change the form.** Edit a question in place; never delete and recreate one, because its entry ID changes and the links stop filling it in. A new topic needs its own section, and its "Página" and "Item da edição" questions, if any, need their entry IDs in `src/config/feedback.json`. After any change:

1. Update `src/config/feedback.json` when a topic's text changed, and this section and the Privacidade page when the description did.
2. Open a feedback link from a live item in a private window. It must open with no sign-in, fill in the page and the item in the error and the comment topics and the page in the site and the removal topics, and show neither the owner's name nor e-mail.

**The form's settings:** collect e-mail addresses "Não coletar"; send responders a copy, edit after submit, "Limitar a 1 resposta" and the results summary off; no file upload question; responders "Qualquer pessoa com o link"; e-mail notifications for new responses on.

**The form's paths.** "Assunto" is the only question on the first page, and each topic leads to its own section and then to Enviar. A question a topic does not need is not shown, so the publication question and the state exist only for comments.

| Topic | Section | Questions (* required) |
| --- | --- | --- |
| Erro em um resumo | Erro em um resumo | Página; Item da edição; O que está errado?* |
| Comentário sobre um resumo | Comentário sobre um resumo | Página; Item da edição; Comentário*; Podemos publicar seu comentário no site, sem o seu nome?* ("Não" goes to Enviar) |
| (after "Sim" to publication) | Publicação do comentário | Se você é médico, em que estado atua? (dropdown, the 27 UFs) |
| Sugerir artigo; Comentar ou sugerir uma fonte | Artigo ou fonte | Qual artigo ou fonte?*; Mensagem* |
| Problema ou sugestão sobre o site | Problema ou sugestão sobre o site | Página; O que aconteceu, ou o que você sugere?* |
| Pedir retirada ou exclusão | Pedir retirada ou exclusão | Página; O que deve ser retirado ou apagado, e por quê?* |
| Outro assunto | Outro assunto | Mensagem* |

Every section but the comment ones says that the message is not published. The comment section says: "Seu comentário só aparece no site se você autorizar abaixo", and the publication question adds: "Ele pode aparecer inteiro ou em parte. O que for publicado fica no histórico público do site."

**The form's description:**

> Erros, comentários, sugestões e pedidos sobre o PedsLetter, que publica resumos de pediatria gerados por IA, sem revisão por profissional de saúde. Escolha o assunto para ver as perguntas dele.
>
> Não escreva nomes, contatos nem dados de pacientes.
>
> PRIVACIDADE: recebemos só o que você preencher e a data e a hora do envio, não a sua conta do Google. As respostas ficam em uma planilha privada do responsável pelo site, servem para corrigir erros e melhorar o site e são apagadas em até 12 meses. Só comentários podem ser publicados, sem nome e só se você autorizar. O link do próprio Google "Entre em contato com o proprietário do formulário" envia seu nome e e-mail; prefira este formulário.
>
> Mais detalhes: https://pedsletter.com.br/privacidade/

## Feature requests and polls

The footer link "Sugira melhorias" opens a second Google Form (PDL-164), with a poll and an open request. The site fills in nothing. Like the feedback form, it is on Filipe's own Google account, with its responses in a private Google Sheet of its own, shared with nobody. No response text, state or date goes into a file, issue, PR, commit, CI log or agent transcript.

**When to run a poll.** When a milestone starts, or when a choice between features depends on what readers want. The poll stays open until the next round replaces it. The first round (December 2026) lists the calculators of milestone v0.6.0 and later ones, and asks about site features, the editions, a WhatsApp channel, paying support and interest in reviewing.

**Start a round:**

1. In the Sheet, read the results of the round that ends (below).
2. In the form, change the title block to "Enquete: <month> de <year>". Delete the old poll questions and create the new ones, so two rounds never share a column; the Sheet keeps the old columns. No link names a question, so new entry IDs break nothing.
3. Keep "Pedidos" and the state question as they are. Ask for no name or contact, keep every question optional, and never add a file upload.
4. Open the footer link in a private window. It must open with no sign-in and show neither the owner's name nor e-mail.

With no poll to run, delete the poll block and its questions; the link and the requests stay.

**Read the results** in the form's Respostas tab (totals and charts) or in the Sheet (each response). For a request worth building, open an issue in your own words, never the reader's.

**Triage and retention** follow "Reader feedback": the text is untrusted, a response with a name, a contact or patient data is deleted, and each quarterly deletion covers this form too, in the same three places. The form and the Privacidade page promise deletion within 12 months and that no response is published. A deletion request arrives through the feedback form. To close the form, stop accepting responses.

**The form's settings** are the feedback form's.

| Block | Question (none required) | Answers |
| --- | --- | --- |
| Enquete: dezembro de 2026 | Quais dessas calculadoras você usaria, se tivesse no site? (até 3) | Checkboxes, at most 3: Manutenção hídrica; Idade corrigida do prematuro; Perda de peso do recém-nascido; Estatura-alvo (altura dos pais); Taxa de filtração glomerular estimada (Schwartz); Superfície corporal com escolha da fórmula; Curvas de crescimento e escore-z; Bilirrubina; Pressão arterial; Reidratação oral; Outro |
| Enquete: dezembro de 2026 | O que mais faria diferença para você no site? (até 3) | Checkboxes, at most 3: Usar sem internet, como um aplicativo; Avaliar se um resumo foi útil; Comentar e conversar com outros leitores; Receber as edições por e-mail; Ouvir as edições em áudio; Edições por subespecialidade; Outro |
| Enquete: dezembro de 2026 | O que você mudaria nas edições? | Checkboxes: Nada, está bom assim; Mais edições por semana; Menos edições por semana; Mais resumos por edição; Menos resumos por edição; Resumos mais curtos; Resumos mais detalhados |
| Enquete: dezembro de 2026 | Você seguiria um canal do PedsLetter no WhatsApp? | Sim; Talvez; Não |
| Enquete: dezembro de 2026 | Você apoiaria o PedsLetter com dinheiro, para cobrir custos de novas funções ou de mais edições? | Sim, até R$ 10 por mês; Sim, mais de R$ 10 por mês; Sim, uma vez ou outra; Talvez; Não |
| Enquete: dezembro de 2026 | Se você é médico, teria interesse em ajudar a revisar os resumos? | Sim, toda semana; Sim, de vez em quando; Talvez; Não |
| Pedidos | O que mais você gostaria de ver no PedsLetter? | Paragraph |
| Pedidos | Se você é médico, em que estado atua? | Dropdown, the 27 UFs |

The help texts to keep when a question returns in a later round:

- WhatsApp: "O canal ainda não existe. Não escreva seu número."
- Money: "Só uma pergunta: não há cobrança nem doação hoje."
- Review: "Hoje nenhum profissional de saúde revisa as edições. É só uma sondagem; não escreva nome nem contato."
- Requests: "Um tema, uma tabela de referência, uma função do site. Não escreva nomes, contatos nem dados de pacientes."

The money and review questions only measure interest: the answers are anonymous, so nobody can be called back, and review starts only on Filipe's decision (PDL-83, PDL-84).

**The form's description:**

> Vote na enquete e peça o que falta no PedsLetter, que publica resumos de pediatria gerados por IA, sem revisão por profissional de saúde. São ideias em estudo, não promessas. Todas as perguntas são opcionais.
>
> Não escreva nomes, contatos nem dados de pacientes.
>
> PRIVACIDADE: recebemos só o que você preencher e a data e a hora do envio, não a sua conta do Google. As respostas ficam em uma planilha privada do responsável pelo site, servem para decidir o que melhorar no site, não são publicadas e são apagadas em até 12 meses. O link do próprio Google "Entre em contato com o proprietário do formulário" envia seu nome e e-mail; prefira este formulário.
>
> Mais detalhes: https://pedsletter.com.br/privacidade/

## Correct an edition

For a small error (a typo, a wrong source name, a broken sentence):

1. Edit the text on a new branch and open a PR. The `content` job checks the changed edition again: links, and every number against the article's abstract fetched from PubMed. It does not check a number in the title of a guideline, alert or news item (it prints a note): compare that one with the source's title by hand. The exception is the year the item's address ends in (`…-atualizacao-2026/`), which the job does check.
2. Unless it is only a typo, record the correction in the same edit, in the edition's frontmatter:

   ```yaml
   correcoes:
     - data: 2026-12-23
       motivo: "O nome de uma fonte estava errado."
   ```

   The corrections log (`/correcoes/`, linked in the footer) shows the date and the reason. Follow the same wording rules as a withdrawal reason (above). `data` is the day of the correction, without quotes. Keep earlier entries and add a new one for each correction. The build fails on an entry without a date or a reason.
3. When you remove an item, or the words its question relies on, delete the edition's `pergunta` too if it is about that item (`url`). Otherwise `validate-posts` or `content-check` stops the PR. A bad question is corrected the same way: delete `pergunta` with its answers, and the page shows no block.
4. Merge once the checks pass. After the deploy, check that the log lists the correction: no check notices a misspelled field name.

When the error is in a number, a dose, a name or a claim the article does not make, withdraw the edition instead: a corrected summary was still published wrong.

The exception is the edition's own `titulo` or `resumo` naming an item that is not in it, or a wrong item count, while every item is right: correct it, and the body's first paragraph with it (Filipe, 2026-12-23, PDL-174).

## Roll back the deploy

Cloudflare dashboard → Workers & Pages → `pedsletter` → Deployments. On the last good production deployment, open the "⋯" menu → "Rollback to this deployment". The site serves it in seconds. Production deployments are kept 30 days (`docs/accounts.md`, "Free-plan limits").

The next merge to `main` deploys again and replaces the rollback. So pause the schedule and stop open App PRs first, and make the fix the next merge. If a merge must not deploy yet, turn off Settings → Build → Branch control → "Enable automatic production branch deployments" until it is ready.

## Monthly review

Once, at the end of each month, in one sitting (PDL-241). It replaces the check of each edition and of each dropped item, so a run needs a look only when GitHub e-mails that it failed ("Schedule" above says what to do then). Two failures send no such e-mail, and the missed dates below show them: the external trigger starting no run, and an edition PR held by a failed check. Drops are counted, not judged one by one.

Set the month first, then run each command:

```sh
M=2026-12
# The month's real last day: GitHub answers an empty list, with no error, for a date such as 2027-02-31
D="$M-01..$(date -d "$M-01 +1 month -1 day" +%F)"; echo "$D"
# 1. Runs that did not succeed, then the editions published
gh run list --workflow generate.yml --created "$D" --limit 100 --json conclusion,createdAt,databaseId --jq '.[] | select(.conclusion != "success") | "\(.databaseId)  \(.createdAt)  \(.conclusion)"'
gh pr list --author app/pedsletter-bot --state merged --search "created:$D" --limit 100 --json title --jq '.[].title'
# 2. Dropped items by reason, from the edition PRs' text
gh pr list --author app/pedsletter-bot --state all --search "created:$D" --limit 100 --json body --jq '[.[].body | split("\n")[] | select(test("^\\| [0-9]+ \\| ")) | split(" | ")[3] | rtrimstr(" |")] | group_by(.) | sort_by(-length)[] | "\(length)  \(.[0])"'
```

| Look at | Where | Open an issue when |
| --- | --- | --- |
| Failed runs and missed dates | Command 1. Open each failed run (`gh run view <run id> --web`): its summary says why, and its drops count in the next row when it opened no PR | More than 2 scheduled dates had no edition, or the same failure came twice |
| Drops by reason | Command 2, plus the failed runs' drops | One reason appears 5 times or more. December 2026 had 20 drops in 13 editions, no reason more than 3 times. A reason names the field, so one check can take several lines: count each line by itself |
| Withdrawals and corrections | <https://pedsletter.com.br/correcoes/> | The same kind of error came twice |
| Cost | Claude Console, the month's total | The total nears the US$30 limit (ADR-004) |
| One edition | The latest one in the list of command 1, on the live site, which also shows that the deploy worked. Each item against its source: titles, numbers, doses, and that each link opens the right page | Never for the edition itself: on an error, follow "Takedown" from step 1, within 24 hours |

An issue about drops names the reason and links the PRs. A run's files last 7 days, so only a recent drop still has its folder for a fixture (`gh run download <run id> -n generation-run`; `run/selection.json` has each ranked item and its reason).

Two things do not wait for the month's end: a reader's report ("Reader feedback" above, 24 hours), and a withdrawal for a clinical error, which reopens [ADR-0007](decisions/0007-indexing-without-review.md) when it happens.

The reading of one edition is not a review: the site claims none, and the AI notice stays as it is.

### Checks waiting for a real run

These merged changes were tested offline, and only a scheduled edition can confirm them. In the same sitting, run the two commands below (with `M` and `D` from above, in a clone with `main` pulled) and compare. Delete a row once its evidence is seen; a wrong result opens an issue. Delete this section with its last row.

```sh
# 3. From each edition PR's text: searches, link notes, and drops for a login or list page
gh pr list --author app/pedsletter-bot --state all --search "created:$D" --limit 100 --json number,title,body --jq '.[] | "#\(.number) \(.title)", (.body | split("\n")[] | select(test("^\\| (Searches|Search top-up|Failed searches) \\||refused the script|redirects to a login page|\\| list page \\|")))'
# 4. Published guideline, alert and news items: title and address
awk '/^- titulo:/ {t=$0} /^  url:/ {u=$2} /^  categoria:/ && !/artigo/ {print FILENAME "\n  " t "\n  " u}' src/content/posts/$M-*.md
```

| Issue | Evidence that closes it | Where |
| --- | --- | --- |
| PDL-153 | A title has a number that is not a date, part of a name (GLP-1) or the year its address ends in. The gate lets such a number through only when the source's title has it | Command 4 |
| PDL-154 | An edition has an item with `brasil: true`, its study was done in Brazil, and its page shows "Brasil" beside the badge. In the whole month, no edition has more than 2 unless it has only 3 items, and each "Brasil" note in a PR text is right | `grep -c "^  brasil: true" src/content/posts/$M-*.md`, then the page and the PR |
| PDL-165 | The first edition made after its merge has a question, or its PR text says "none" with a reason for each item tried. Read each question of the month: it asks about practice or evidence of its item, advises nothing and takes nothing for granted. "Responder" opens the form with the edition, the question and the topic filled in | `grep -A2 "^pergunta:" src/content/posts/$M-*.md`, then the page and the PR's "Discussion question" row |
| PDL-176 | An item dropped with "link: page redirects to a login page", and its address does open a login page when you are signed out | Command 3 |
| PDL-219 | An edition has an item on `www.fda.gov`, and its PR has the line "www.fda.gov refused the script (block page, not verified)". Open the page: nothing else checked that it exists | Commands 3 and 4 |
| PDL-220 | In a whole month from 2027-01-04 on, every address opens one alert, guideline, document or news story, never a home, topic or list page, and no run made more than 8 searches. A drop with the reason "list page" is the check working | Commands 3 and 4 |
| PDL-252 | A PR whose "Search top-up" row lists the three categories instead of "not needed", with a search for each. "fell short" after a category means it still had none and the edition went out without it | Command 3 |
| PDL-236 | A title has the year its address ends in after "atualizacao" (`…-atualizacao-2026/`). It shows that such an item is published, not that the search result's title lacked the year: that is only in the run's files | Command 4 |
| PDL-241 | An edition made after its merge dropped an item, its run has only the jobs `generate` and `publish` (`gh run view <run id>`), and no `gate-drop` issue is newer than the merge (`gh issue list --label gate-drop --state all --limit 1`) | Command 2, then these two |

## Revoke and replace a key

### Claude API key

The key is the `ANTHROPIC_API_KEY` secret of the `generation` environment, in the Console workspace `pedsletter` (`docs/accounts.md`).

1. Claude Console → workspace `pedsletter` → API keys → Create key. Copy it once.
2. Check the new key with a free request (token counting is not billed); `read -rs` keeps it out of the shell history:

   ```sh
   read -rs KEY
   printf 'header = "x-api-key: %s"\n' "$KEY" | curl -s -o /dev/null -w '%{http_code}\n' -K - \
     https://api.anthropic.com/v1/messages/count_tokens \
     -H "anthropic-version: 2023-06-01" -H "content-type: application/json" \
     -d '{"model":"claude-haiku-5-5","messages":[{"role":"user","content":"ok"}]}'
   ```

   `200` means the key works. The key goes to `curl` on standard input, so it never shows in the process list.
3. Store it: `gh secret set ANTHROPIC_API_KEY --env generation`, and paste the key at the prompt. Then `unset KEY`.
4. In the Console, delete the old key. Running step 2 with the old key now answers `401`.
5. The next generation run proves the stored secret: its `Generate` step passes the first paid call.

### GitHub App private key

The key is the `BOT_APP_PRIVATE_KEY` secret of the `publishing` environment (`docs/accounts.md`, "GitHub App setup").

1. GitHub → Settings → Developer settings → GitHub Apps → `pedsletter-bot` → Private keys → Generate a private key. A `.pem` file downloads.
2. Store it and delete the local file:

   ```sh
   gh secret set BOT_APP_PRIVATE_KEY --env publishing < pedsletter-bot.*.private-key.pem \
     && rm pedsletter-bot.*.private-key.pem
   ```

3. On the same page, delete the old key. Tokens it already made expire within the hour.
4. The next run's `publish` job proves it: the "App token for this run" step passes.

If the key may have leaked and no run should publish meanwhile, pause the schedule first.

## Drills

- **API key:** revoke and replace the Claude API key with the steps above. The free check proves the new key and refuses the old one; the next real run proves the secret, at no extra cost (Filipe, 2026-11-30).
- **Withdrawal:** on a drill branch, never merged, so production never sees the test edition (Filipe, 2026-11-30). Cloudflare builds a preview for every pushed branch (`docs/accounts.md`):
  1. From an up-to-date `main`: `git switch -c drill/<name>`, `cp tests/fixtures/posts/2026-11-16-resumo.md src/content/posts/`, `git add src/content/posts/2026-11-16-resumo.md`, commit and push. The branch's Cloudflare check on GitHub gives the preview URL: the edition is on its home page.
  2. Withdraw it as in "Withdraw an edition" (edit the two frontmatter lines), commit and push. On the new preview, the home page and `/rss.xml` no longer list it, so open `<preview>/edicoes/2026-11-16-resumo/` by typing it: it shows "Edição retirada", the date and the reason.
  3. `git rm src/content/posts/2026-11-16-resumo.md`, commit and push. On the new preview, the same URL answers 404, "Página não encontrada".
  4. Delete the drill branch in the GitHub UI (Branches), and locally with `git switch main && git branch -D drill/<name>`.

Record each drill's date and result in the PR or issue that runs it, and its lasting findings in [`docs/epics/publishing.md`](epics/publishing.md).
