"""Fails a PR opened by the project's GitHub App that touches anything outside the posts dir (F2-05, ADR-003).

Runs in the required `content` CI job on `pull_request` events. The PR author
comes from `PR_AUTHOR` (set through `env:`, never interpolated into the shell);
the changed files from `git diff --raw --no-renames -z BASE HEAD`, so a rename
shows as a deletion plus an addition and both paths are checked, and a file name
with spaces, quotes or non-ASCII characters is read as is.

For a PR whose author is `botLogin` (`src/config/publishing.json`, compared
ignoring case, as GitHub logins are), every changed path must sit under the
posts dir (`src/config/posts.json`) and be a regular file: a symbolic link or a
submodule there fails too. A PR from anyone else is not checked here; Filipe
merges those himself, and only the App's PRs get auto-merge.

Exit 0 pass, 1 a path outside (each one named), 2 setup error (no author, git
failed): a missing author fails closed.

CI runs the base branch's copy of this script and of its config, on the PR
checkout (`--repo`), so a PR cannot change the check that judges it. The App
cannot change `.github/workflows/` either: its token has no `workflows`
permission.

Locally: PR_AUTHOR=<login> make pr-paths PR_PATHS_ARGS="--base origin/main"
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PUBLISHING_CONFIG = ROOT / "src/config/publishing.json"
POSTS_CONFIG = ROOT / "src/config/posts.json"
NOT_A_FILE = {"120000": "symbolic link", "160000": "submodule"}


def load_config(path: Path = PUBLISHING_CONFIG) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def changes(base: str, head: str, cwd: Path) -> list[tuple[str, str, str]]:
    """(status, new mode, path) for each changed path between base and head."""
    out = subprocess.run(["git", "diff", "--raw", "--no-renames", "--no-abbrev", "-z", base, head],
                         cwd=cwd, check=True, capture_output=True).stdout.decode("utf-8", "surrogateescape")
    fields = out.split("\0")
    rows = []
    for meta, path in zip(fields[0::2], fields[1::2]):
        _, new_mode, _, _, status = meta.lstrip(":").split(" ")
        rows.append((status, new_mode, path))
    return rows


def problem(status: str, mode: str, path: str, posts_dir: str) -> str | None:
    parts = path.split("/")
    if not path.startswith(posts_dir + "/") or ".." in parts:
        return "outside " + posts_dir + "/"
    if status != "D" and mode in NOT_A_FILE:
        return NOT_A_FILE[mode]
    return None


def check(author: str | None, base: str, head: str, posts_dir: str, bot: str, cwd: Path = ROOT) -> int:
    author = (author or "").strip()
    if not author:
        print("::error::pr-paths: PR_AUTHOR is empty; cannot tell whether the GitHub App opened this PR")
        return 2
    if author.lower() != bot.lower():
        print(f"pr-paths: not opened by {bot}; path check skipped (only App PRs get auto-merge)")
        return 0
    try:
        rows = changes(base, head, cwd)
    except (subprocess.CalledProcessError, OSError, ValueError) as e:
        print(f"::error::pr-paths: git diff {base} {head} failed ({type(e).__name__})")
        return 2
    bad = [(path, why) for status, mode, path in rows if (why := problem(status, mode, path, posts_dir))]
    for path, why in bad:
        print(f"::error::pr-paths: {path}: {why}")
    if bad:
        print(f"pr-paths: {len(bad)} of {len(rows)} changed path(s) not allowed in a PR from {bot}")
        return 1
    print(f"pr-paths: {len(rows)} changed path(s), all under {posts_dir}/")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--base", required=True, help="the PR base commit (CI: HEAD^1 of the merge commit)")
    ap.add_argument("--head", default="HEAD")
    ap.add_argument("--repo", type=Path, default=Path.cwd(),
                    help="the checkout to diff (CI runs the base's copy of this script on the PR checkout)")
    args = ap.parse_args(argv)
    bot = load_config()["botLogin"]
    posts_dir = load_config(POSTS_CONFIG)["dir"].rstrip("/")
    return check(os.environ.get("PR_AUTHOR"), args.base, args.head, posts_dir, bot, cwd=args.repo)


if __name__ == "__main__":
    sys.exit(main())
