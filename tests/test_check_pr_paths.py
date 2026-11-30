"""F2-05: an App PR that touches any path outside src/content/posts/ fails the required `content` check."""

from __future__ import annotations

import io
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import check_pr_paths as cp  # noqa: E402

BOT = cp.load_config()["botLogin"]
POSTS = "src/content/posts"


def git(repo: Path, *args: str) -> str:
    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.test", "-c", "gc.auto=0",
                           "-c", "maintenance.auto=false", "-c", "commit.gpgsign=false", *args],
                          cwd=repo, check=True, capture_output=True, text=True, env=env).stdout


class Repo:
    """A throwaway repository with a base commit; `change` makes the PR commit on top of it."""

    def __init__(self, tmp: Path):
        self.path = tmp
        git(tmp, "init", "-q", "-b", "main")
        for rel in (f"{POSTS}/2026-11-28-resumo.md", "src/config/site.json", "README.md"):
            p = tmp / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("base\n", encoding="utf-8")
        git(tmp, "add", "-A")
        git(tmp, "commit", "-q", "-m", "base")
        self.base = git(tmp, "rev-parse", "HEAD").strip()

    def change(self, *ops: tuple) -> None:
        for op in ops:
            kind, rel = op[0], op[1]
            p = self.path / rel
            if kind == "write":
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(op[2] if len(op) > 2 else "new\n", encoding="utf-8")
            elif kind == "rm":
                git(self.path, "rm", "-q", rel)
            elif kind == "mv":
                (self.path / op[2]).parent.mkdir(parents=True, exist_ok=True)
                git(self.path, "mv", rel, op[2])
            elif kind == "link":
                p.parent.mkdir(parents=True, exist_ok=True)
                os.symlink(op[2], p)
        git(self.path, "add", "-A")
        git(self.path, "commit", "-q", "-m", "change")

    def check(self, author: str | None) -> tuple[int, str]:
        out = io.StringIO()
        with redirect_stdout(out):
            code = cp.check(author, self.base, "HEAD", POSTS, BOT, cwd=self.path)
        return code, out.getvalue()


class AppPr(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.repo = Repo(Path(self._t.name))

    def tearDown(self):
        self._t.cleanup()

    def assertFails(self, *paths: str, author: str = BOT):
        code, out = self.repo.check(author)
        self.assertEqual(code, 1, out)
        for p in paths:
            self.assertIn(p, out)
        return out

    def test_only_a_new_edition_passes(self):
        self.repo.change(("write", f"{POSTS}/2026-11-30-resumo.md"))
        code, out = self.repo.check(BOT)
        self.assertEqual(code, 0, out)

    def test_edited_edition_passes(self):
        self.repo.change(("write", f"{POSTS}/2026-11-28-resumo.md", "fixed\n"))
        self.assertEqual(self.repo.check(BOT)[0], 0)

    def test_config_file_fails(self):
        self.repo.change(("write", f"{POSTS}/2026-11-30-resumo.md"), ("write", "src/config/x.json"))
        out = self.assertFails("src/config/x.json")
        self.assertNotIn("2026-11-30-resumo.md", out)

    def test_workflow_fails(self):
        self.repo.change(("write", ".github/workflows/ci.yml"))
        self.assertFails(".github/workflows/ci.yml")

    def test_rename_out_of_the_posts_dir_fails(self):
        self.repo.change(("mv", f"{POSTS}/2026-11-28-resumo.md", "src/pages/x.md"))
        self.assertFails("src/pages/x.md")

    def test_rename_into_the_posts_dir_fails_on_the_old_path(self):
        self.repo.change(("mv", "README.md", f"{POSTS}/2026-11-30-resumo.md"))
        self.assertFails("README.md")

    def test_deletion_outside_fails(self):
        self.repo.change(("rm", "src/config/site.json"))
        self.assertFails("src/config/site.json")

    def test_lookalike_prefix_fails(self):
        self.repo.change(("write", "src/content/posts-old/x.md"), ("write", "src/content/postsx.md"))
        self.assertFails("src/content/posts-old/x.md", "src/content/postsx.md")

    def test_symlink_inside_the_posts_dir_fails(self):
        self.repo.change(("link", f"{POSTS}/2026-11-30-resumo.md", "../../config/site.json"))
        self.assertFails(f"{POSTS}/2026-11-30-resumo.md")

    def test_odd_file_name_is_reported_unquoted(self):
        self.repo.change(("write", "src/config/ação \"x\".json"))
        self.assertFails("src/config/ação \"x\".json")

    def test_empty_pr_passes(self):
        git(self.repo.path, "commit", "-q", "--allow-empty", "-m", "empty")
        self.assertEqual(self.repo.check(BOT)[0], 0)


class OtherAuthors(unittest.TestCase):
    def test_code_pr_from_someone_else_is_not_checked(self):
        with tempfile.TemporaryDirectory() as t:
            repo = Repo(Path(t))
            repo.change(("write", "src/config/x.json"))
            code, out = repo.check("someone")
        self.assertEqual(code, 0, out)
        self.assertIn("not opened by", out)

    def test_missing_author_fails_closed(self):
        with tempfile.TemporaryDirectory() as t:
            repo = Repo(Path(t))
            repo.change(("write", f"{POSTS}/2026-11-30-resumo.md"))
            for author in (None, "", "  "):
                code, out = repo.check(author)
                self.assertEqual(code, 2, out)

    def test_bot_login_is_matched_case_insensitively(self):
        with tempfile.TemporaryDirectory() as t:
            repo = Repo(Path(t))
            repo.change(("write", "src/config/x.json"))
            self.assertEqual(repo.check(BOT.upper())[0], 1)  # GitHub logins are case-insensitive
            self.assertEqual(repo.check(BOT.removesuffix("[bot]"))[0], 0)


class GitFailure(unittest.TestCase):
    def test_unknown_base_is_a_setup_error(self):
        with tempfile.TemporaryDirectory() as t:
            repo = Repo(Path(t))
            out = io.StringIO()
            with redirect_stdout(out):
                code = cp.check(BOT, "0" * 40, "HEAD", POSTS, BOT, cwd=repo.path)
        self.assertEqual(code, 2, out.getvalue())


if __name__ == "__main__":
    unittest.main()
