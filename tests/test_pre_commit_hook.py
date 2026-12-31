"""The pre-commit hook on a staged edition (PDL-160): a blocked reader comment never reaches a commit.

Each test commits in a throwaway repository that holds this checkout's scripts, pipeline and config, through
this checkout's hook, as a worktree uses the main checkout's.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EDITION = "src/content/posts/2026-12-01-resumo.md"
BAD, GOOD = "Atendo em Recife e discordo.", "Na prática muda pouco."
SECTION = "\n".join(f"**{k}:** texto." for k in ("Por que importa", "O que foi feito", "Resultado", "Limitações"))


def edition(comment: str) -> str:
    return f"""---
titulo: Edição
data: 2026-12-01
resumo: Resumo da edição.
status: publicado
artigos:
- titulo: Artigo
  fonte: Periódico
  url: https://doi.org/10.1000/x
  tipo: coorte
  categoria: artigo
  acesso: apenas resumo
  comentarios:
  - texto: >-
      {comment}
    uf: SP
---

Resumo da edição.

## Artigo

{SECTION}

Fonte: <https://doi.org/10.1000/x>
"""


class HookTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.repo = self.tmp / "repo"
        for part in ("scripts", "pipeline", "src/config"):
            shutil.copytree(ROOT / part, self.repo / part, ignore=shutil.ignore_patterns("__pycache__", "out"))
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")} | {"AUTHORSHIP_BLOCKED_NAMES": "Fulano Fictício"}
        self.git("init", "-q")
        for k, v in (("user.email", "t@example.invalid"), ("user.name", "t"), ("maintenance.auto", "false"), ("gc.auto", "0"),
                     ("core.hooksPath", str(self.repo / "scripts/hooks"))):
            self.git("config", k, v)
        (self.repo / ".gitignore").write_text(".venv/\n__pycache__/\n", encoding="utf-8")
        self.git("add", ".")
        self.git("commit", "-qm", "base")  # no edition staged: the hook needs no .venv

    def git(self, *args, cwd=None, ok=True):
        done = subprocess.run(["git", *args], cwd=cwd or self.repo, env=self.env, capture_output=True, text=True)
        if ok:
            self.assertEqual(done.returncode, 0, done.stderr)
        return done

    def venv(self, at: Path) -> None:
        python = at / ".venv/bin/python"
        python.parent.mkdir(parents=True)
        python.write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n', encoding="utf-8")
        python.chmod(0o755)

    def stage(self, comment: str, at: Path | None = None) -> Path:
        path = (at or self.repo) / EDITION
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(edition(comment), encoding="utf-8")
        self.git("add", EDITION, cwd=at)
        return path

    def assertRefused(self, done) -> None:
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("artigos[0].comentarios[0]: 1 name-like word(s)", done.stderr)
        self.assertNotIn("Recife", done.stdout + done.stderr)

    def test_a_blocked_comment_refuses_the_commit_and_a_clean_one_passes(self):
        self.venv(self.repo)
        self.stage(BAD)
        self.assertRefused(self.git("commit", "-qm", "x", ok=False))
        self.stage(GOOD)
        self.git("commit", "-qm", "x")

    def test_the_staged_version_counts_not_the_working_copy(self):
        self.venv(self.repo)
        self.stage(BAD).write_text(edition(GOOD), encoding="utf-8")
        self.assertRefused(self.git("commit", "-qm", "x", ok=False))
        self.stage(GOOD).write_text(edition(BAD), encoding="utf-8")
        self.git("commit", "-qm", "x")
        self.assertRefused(self.git("commit", "-qam", "y", ok=False))  # -a uses its own index

    def test_a_worktree_is_checked_through_the_main_checkouts_hook_and_venv(self):
        self.venv(self.repo)
        tree = self.tmp / "tree"
        self.git("worktree", "add", "-q", "-b", "outro", str(tree))
        self.stage(GOOD)  # the main checkout's own index must not be the one read
        self.stage(BAD, at=tree)
        self.assertRefused(self.git("commit", "-qm", "x", cwd=tree, ok=False))
        self.stage(GOOD, at=tree)
        self.git("commit", "-qm", "x", cwd=tree)

    def test_without_a_venv_a_staged_edition_is_refused(self):
        self.stage(GOOD)
        done = self.git("commit", "-qm", "x", ok=False)
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("make install", done.stderr)


if __name__ == "__main__":
    unittest.main()
