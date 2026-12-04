# Operations guide

How to run, pause, correct and withdraw editions, roll back the site, triage a run and revoke the keys (F2-07). Every step here is one the repository owner does; agents never merge, deploy or change secrets.

Commands run from a clone of the repository with `gh` logged in. The workflow file is `.github/workflows/generate.yml` ("Generate edition"); the site is the Cloudflare Pages project `pedsletter` (`docs/accounts.md`).

## In an incident

Something wrong is on the site, or a run is about to publish something wrong. In this order:

1. **Pause the schedule** (below), so no new run starts, and stop any open App PR from merging.
2. **Roll back the deploy** (below), so the site goes back to the last good version in seconds, without touching the repository.
3. **Fix the repository**: withdraw, correct or delete the edition in a PR (below). Its merge deploys the fixed site.
4. Turn the schedule back on only once `main` is fixed and the production site shows it.

## Schedule

The workflow runs on Monday, Wednesday and Friday at 06:17 Brasília time (09:17 UTC), with a backup run at 08:47, and by manual dispatch (F2-09). GitHub may start a scheduled run late, or drop it when busy; the backup covers one dropped run. In the F2-09 trial (2026-12-02 and 2026-12-04), GitHub started 1 of the 4 slots, about 6 to 9 hours late. If the day's edition PR has not opened when you need it, check `gh run list --workflow generate.yml` for a scheduled run still queued or running, then dispatch by hand (below). When the manual run publishes, a scheduled run that starts later stops in the guard, because the edition or its branch exists; when it spends without publishing (no valid item, the cap), a later scheduled run is paid too, within the per-run cap.

The first step of every run, the run guard, sets the run date (Brasília) and ends the run green, with nothing done and nothing spent, when:

- `main` already has that day's edition, published or withdrawn;
- the branch `edition/YYYY-MM-DD` exists (an open or parked edition PR, or a branch left by an earlier run);
- for a scheduled run only: another scheduled run already ran that day, whatever its outcome. The backup is not a retry, so each slot makes at most one paid run.

The job summary names the reason. After a failed scheduled run (the per-run cap, no valid item, an API error), nothing runs again until the next slot; dispatch by hand to try again the same day (below). A run that failed inside `publish` after creating its branch leaves the branch, which stops every later run of that day until it is deleted.

GitHub turns off the schedule of a public repository after 60 days with no activity in it. Merged editions count as activity; if the schedule was turned off, `gh workflow enable generate.yml` turns it back on.

## Pause the schedule

```sh
gh workflow disable generate.yml   # no scheduled or manual run starts
gh workflow enable generate.yml    # back on
gh workflow list                   # "Generate edition" shows as active or disabled_manually
```

Disabling stops both the schedule and manual runs. A run already going finishes; cancel it with `gh run cancel <run id>` (`gh run list --workflow generate.yml` lists runs).

An edition PR opened by the App merges by itself once the checks pass. To stop one, open the PR and click "Disable auto-merge", or close it:

```sh
gh pr list --author app/pedsletter-bot   # open App PRs
gh pr close <number> --delete-branch     # the edition never reaches main
```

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
4. Merge once the checks pass. Never hand-edit the file to make a check pass: a failing check is a block, to triage (below).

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
   - type its URL in the browser, `https://pedsletter.pages.dev/edicoes/YYYY-MM-DD-resumo/`: it shows "Edição retirada", the date and the reason, and none of the edition's title, text or sources.

The withdrawn edition's article URLs then count as blocked: an edition that reuses one fails validation (F2-11).

**Delete the file instead** when the content must not stay visible at all, even its date and reason: `git rm src/content/posts/YYYY-MM-DD-resumo.md`, commit and open a PR. After the deploy, the URL answers 404 (`dist/404.html`, "Página não encontrada"). A deleted edition's URLs are no longer blocked.

Either way the text stays in the Git history and in the merged PR; only GitHub Support can purge a PR's commits (AGENTS.md §4).

## Correct an edition

For a small error (a typo, a wrong source name, a broken sentence):

1. Edit the text on a new branch and open a PR. The `content` job checks the changed edition again: links, and every number against the article's abstract fetched from PubMed.
2. Merge once the checks pass.

When the error is in a number, a dose, a name or a claim the article does not make, withdraw the edition instead: a corrected summary was still published wrong.

## Roll back the deploy

Cloudflare dashboard → Workers & Pages → `pedsletter` → Deployments. On the last good production deployment, open the "⋯" menu → "Rollback to this deployment". The site serves it in seconds. Production deployments are kept 30 days (`docs/accounts.md`, "Free-plan limits").

The next merge to `main` deploys again and replaces the rollback. So pause the schedule and stop open App PRs first, and make the fix the next merge. If a merge must not deploy yet, turn off Settings → Build → Branch control → "Enable automatic production branch deployments" until it is ready.

## Triage after each run

After every run, open its job summary (or the PR text) and judge each dropped item, whatever check dropped it (numbers, titles, links, doses, names, edition fields):

- **Correct block:** the check did its job (the number is not in the abstract, the dose has no attribution, the link is dead). Nothing to change.
- **Wrong block:** the item was fine and the check dropped it. Open a roadmap issue for the check, with a fixture taken from that run's folder (`gh run download <run id> -n generation-run`; `run/selection.json` has each ranked item and the reason it was dropped). Do it within 7 days, before the artifact expires.

A run that produced no edition is triaged the same way, from its summary's warnings.

A run that drops an item or the edition also opens one GitHub issue labeled `gate-drop` (F2-19, `pipeline/drop_report.py`): the run date and link, whether the edition was written, and per drop the rank, category, URL, check and reason. Triage from that issue: close it when every block is correct; on a wrong block, link the new roadmap issue from it (Filipe's decision of 2026-11-29). List the open ones with `gh issue list --repo FilipeOliveira94/pedsletter --label gate-drop`.

- A run with no drops opens no issue; its `report` job shows as skipped.
- A stop that is not a gate drop (the per-run cap, an API error, an internal error, a write call cut short) opens no issue; triage it from the run summary as before.
- A manual rerun on the same day that drops again, or a re-run of the `report` job, opens a second issue; close the extra one.
- A red `report` job is the drop report, not the edition: the edition PR comes from the `publish` job. Its summary says why: the names check found a name in the issue text (nothing was sent; triage from the run summary), the App lacks the Issues permission (`docs/accounts.md`), or GitHub answered an error. A warning that the issue has no `gate-drop` label means the label is missing.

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
