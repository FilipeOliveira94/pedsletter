"""Opens the edition PR with the GitHub App token and turns on GitHub's auto-merge (F2-05, ADR-003).

Runs in the `publish` job of the Generate edition workflow, after the `generate`
job wrote and checked the edition (F2-12, F2-13). It reads the run folder the
`generate` job uploaded and:

1. checks that the run was accepted (`metrics.json`), that it holds exactly one
   edition file named for the run date, and `pr-body.md`;
2. stops if `main` already has that edition;
3. creates the branch `edition/YYYY-MM-DD` from `main` and commits the file
   through the contents API, so GitHub makes and signs the commit as the App;
4. opens the PR with its final title and body in one call (no later edit);
5. turns on auto-merge (GraphQL `enablePullRequestAutoMerge`) with the method in
   `src/config/publishing.json`, then assigns the repository owner so the PR
   reaches them.

It never merges: GitHub merges once the required checks pass. The edition file
is uploaded as data, never run. Nothing here deletes a branch: a branch left by a
failed run stops the next run of the same day, which names it.

The token comes from `BOT_TOKEN` and goes only into the Authorization header;
output carries paths, status codes and GitHub's error message, never the token
or the edition text.

Usage: python3 pipeline/publish.py --run-dir DIR   (env: BOT_TOKEN, GITHUB_REPOSITORY,
GITHUB_REPOSITORY_OWNER; GITHUB_API_URL when set)
Exit codes: 0 PR opened with auto-merge on; 1 stopped or API error; 2 setup error.
Standard library only.
"""

from __future__ import annotations

import argparse
import base64
import http.client
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path, PurePosixPath
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
PUBLISHING_CONFIG = ROOT / "src/config/publishing.json"
POSTS_CONFIG = ROOT / "src/config/posts.json"
EDITION = re.compile(r"^(\d{4}-\d{2}-\d{2})-resumo\.md$")
AUTO_MERGE = """mutation($id: ID!, $method: PullRequestMergeMethod!) {
  enablePullRequestAutoMerge(input: {pullRequestId: $id, mergeMethod: $method}) { pullRequest { number } }
}"""


def load_config(path: Path = PUBLISHING_CONFIG) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


class Stop(Exception):
    pass


class GitHub:
    """A minimal REST and GraphQL client; `request` returns (status, JSON) and never raises on an HTTP status."""

    def __init__(self, api_url: str, repo: str, token: str):
        self.api_url = api_url.rstrip("/")
        self.repo = repo
        self.token = token
        self.opener = urllib.request.urlopen

    def request(self, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.api_url + path, data=data, method=method, headers={
            "Authorization": f"Bearer {self.token}", "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28", "Content-Type": "application/json",
            "User-Agent": "pedsletter-publish"})
        try:
            with self.opener(req, timeout=30) as r:
                status, raw = getattr(r, "status", 200), r.read()
        except urllib.error.HTTPError as e:
            status, raw = e.code, e.read()
        except (OSError, http.client.HTTPException) as e:  # URLError, a timeout, a reset, a cut-off answer
            raise Stop(f"{method} {path.split('?')[0]}: no answer ({type(e).__name__})") from None
        try:
            return status, json.loads(raw or b"{}")
        except ValueError:
            return status, {}


def _fail(what: str, status: int, data: dict) -> Stop:
    return Stop(f"{what}: HTTP {status} {str(data.get('message', ''))[:200]}".rstrip())


def edition_name(date: str) -> str:
    """The edition file name for a run date (generate.py writes it through edition.file_name)."""
    return f"{date}-resumo.md"


def edition_on_base(gh: GitHub, base: str, path: str) -> bool:
    """Whether `path` is on `base`; any answer but 200 or 404 raises Stop (also used by run_guard.py)."""
    status, data = gh.request("GET", f"/repos/{gh.repo}/contents/{quote(path)}?ref={quote(base)}")
    if status not in (200, 404):
        raise _fail(f"look for {path} on {base}", status, data)
    return status == 200


def find_edition(run_dir: Path) -> tuple[str, Path, str]:
    """The run date, the edition file and the PR body of an accepted run."""
    try:
        metrics = json.loads((run_dir / "metrics.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise Stop(f"no readable metrics.json in {run_dir}")
    if metrics.get("edition_accepted") is not True:
        raise Stop("the run was not accepted (metrics.json edition_accepted is not true)")
    date = str(metrics.get("date"))
    found = sorted(p for p in run_dir.iterdir() if EDITION.match(p.name) and p.is_file() and not p.is_symlink())
    if len(found) != 1:
        raise Stop(f"expected one edition file, found {len(found)}")
    if EDITION.match(found[0].name).group(1) != date:
        raise Stop(f"edition file {found[0].name} does not match the run date {date}")
    body = run_dir / "pr-body.md"
    if not body.is_file():
        raise Stop("no pr-body.md in the run folder")
    return date, found[0], body.read_text(encoding="utf-8")


def publish(gh: GitHub, cfg: dict, posts_dir: str, run_dir: Path, owner: str) -> int:
    pr_url = None
    try:
        parts = PurePosixPath(posts_dir).parts
        if not parts or ".." in parts or PurePosixPath(posts_dir).is_absolute():
            raise Stop(f"posts dir {posts_dir!r} is not a plain repository path")
        date, edition, body = find_edition(run_dir)
        repo, base, branch = f"/repos/{gh.repo}", cfg["baseBranch"], cfg["branchPrefix"] + date
        path = f"{posts_dir}/{edition.name}"
        qpath = quote(path)

        status, data = gh.request("GET", f"{repo}/git/ref/heads/{quote(base)}")
        if status != 200:
            raise _fail(f"read {base}", status, data)
        sha = data["object"]["sha"]
        if edition_on_base(gh, base, path):
            raise Stop(f"{path} is already on {base}")
        status, data = gh.request("POST", f"{repo}/git/refs", {"ref": f"refs/heads/{branch}", "sha": sha})
        if status != 201:
            raise _fail(f"create branch {branch} (a branch left by an earlier run stops this one)", status, data)
        title = f"content: add the {date} edition"
        status, data = gh.request("PUT", f"{repo}/contents/{qpath}", {
            "message": title, "branch": branch,
            "content": base64.b64encode(edition.read_bytes()).decode()})
        if status != 201:
            raise _fail(f"commit {path} on {branch}", status, data)
        status, data = gh.request("POST", f"{repo}/pulls", {
            "title": title, "head": branch, "base": base, "body": body, "maintainer_can_modify": False})
        if status != 201:
            raise _fail(f"open the PR from {branch}", status, data)
        number, node, pr_url = data["number"], data["node_id"], data["html_url"]
        print(f"publish: opened {pr_url}")
        status, data = gh.request("POST", "/graphql", {"query": AUTO_MERGE,
                                                       "variables": {"id": node, "method": cfg["mergeMethod"]}})
        if status != 200 or data.get("errors"):
            msg = "; ".join(str(e.get("message", ""))[:200] for e in data.get("errors") or [])
            raise Stop(f"turn on auto-merge for {pr_url}: HTTP {status} {msg}".rstrip())
        print(f"publish: auto-merge on ({cfg['mergeMethod'].lower()}); GitHub merges once the required checks pass")
        status, data = gh.request("POST", f"{repo}/issues/{number}/assignees", {"assignees": [owner]})
        if status != 201:
            raise _fail(f"assign {pr_url} to the repository owner", status, data)
        return 0
    except Stop as e:
        print(f"::error::publish: {e}" + (f" (PR {pr_url} stays open)" if pr_url and str(pr_url) not in str(e) else ""))
        return 1


def main(argv: list[str] | None = None, env: dict | None = None) -> int:
    env = os.environ if env is None else env
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--run-dir", type=Path, required=True)
    args = ap.parse_args(argv)
    missing = [k for k in ("BOT_TOKEN", "GITHUB_REPOSITORY", "GITHUB_REPOSITORY_OWNER") if not env.get(k, "").strip()]
    if missing:
        print(f"::error::publish: {', '.join(missing)} not set; no PR opened")
        return 2
    cfg = load_config()
    posts_dir = load_config(POSTS_CONFIG)["dir"]
    gh = GitHub(env.get("GITHUB_API_URL") or cfg["apiUrl"], env["GITHUB_REPOSITORY"], env["BOT_TOKEN"])
    return publish(gh, cfg, posts_dir, args.run_dir, env["GITHUB_REPOSITORY_OWNER"])


if __name__ == "__main__":
    sys.exit(main())
