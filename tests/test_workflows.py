"""F2-05: the workflow rules that keep auto-merge safe, read from the workflow files themselves.

- No workflow runs on `pull_request_target`, and nothing merges: GitHub's auto-merge does.
- CI's required jobs (src/config/publishing.json) can never end up skipped, which GitHub counts
  as passed: no path or branch filter on `pull_request`, no job-level `if`, `needs` or
  `continue-on-error`, no step that may fail silently.
- Each key reaches one step: the Anthropic API key the paid generate step, the App's private key
  the token step; the App token only the publish step. The two keys sit in separate environments.
- Every action is pinned by a full commit SHA.
"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = sorted((ROOT / ".github/workflows").glob("*.y*ml"))
CFG = json.loads((ROOT / "src/config/publishing.json").read_text(encoding="utf-8"))
CODE = sorted([*(ROOT / "pipeline").glob("*.py"), *(ROOT / "scripts").glob("*.py"), *WORKFLOWS])


def load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def triggers(wf: dict):
    return wf.get("on", wf.get(True))  # PyYAML reads a bare `on:` key as True


def steps_with(text: str) -> list[tuple[str, str, str]]:
    """(workflow, job, step name or index) of every step, workflow-level and job-level block whose text has `text`."""
    hits = []
    for path in WORKFLOWS:
        wf = load(path)
        for key in ("env", "defaults"):
            if text in json.dumps(wf.get(key, {})):
                hits.append((path.name, "*", key))
        for job_id, job in wf.get("jobs", {}).items():
            outside_steps = {k: v for k, v in job.items() if k != "steps"}
            if text in json.dumps(outside_steps):
                hits.append((path.name, job_id, "job"))
            for i, step in enumerate(job.get("steps", [])):
                if text in json.dumps(step):
                    hits.append((path.name, job_id, step.get("id") or step.get("name") or str(i)))
    return hits


class NoPullRequestTargetNoMerge(unittest.TestCase):
    def test_no_pull_request_target(self):
        for path in WORKFLOWS:
            on = triggers(load(path))
            names = [on] if isinstance(on, str) else list(on or [])
            self.assertNotIn("pull_request_target", names, path.name)
            code = "\n".join(line.split("#")[0] for line in path.read_text(encoding="utf-8").splitlines())
            self.assertNotIn("pull_request_target", code, path.name)

    def test_nothing_merges(self):
        forbidden = [re.compile(r"gh\s+pr\s+merge\b(?![^\n]*--auto)"), re.compile(r"/merge\b"),
                     re.compile(r"mergePullRequest\b"), re.compile(r"merge_pull_request\b")]
        for path in CODE:
            text = path.read_text(encoding="utf-8")
            for rx in forbidden:
                self.assertIsNone(rx.search(text), f"{path.relative_to(ROOT)} matches {rx.pattern}")

    def test_merge_detector_catches_a_merge(self):
        self.assertIsNotNone(re.search(r"/merge\b", 'gh.request("PUT", f"{repo}/pulls/{n}/merge")'))
        self.assertIsNotNone(re.search(r"gh\s+pr\s+merge\b(?![^\n]*--auto)", "gh pr merge 7 --squash"))
        self.assertIsNone(re.search(r"gh\s+pr\s+merge\b(?![^\n]*--auto)", "gh pr merge 7 --auto --merge"))


class RequiredChecksNeverSkip(unittest.TestCase):
    ci = load(ROOT / ".github/workflows/ci.yml")

    def test_pull_request_has_no_filter(self):
        on = triggers(self.ci)
        self.assertIn("pull_request", on)
        pr = on["pull_request"] or {}
        for key in ("paths", "paths-ignore", "branches", "branches-ignore"):
            self.assertNotIn(key, pr)

    def test_required_jobs_exist_and_cannot_be_skipped(self):
        jobs = {job.get("name", job_id): job for job_id, job in self.ci["jobs"].items()}
        for check in CFG["requiredChecks"]:
            with self.subTest(check=check):
                self.assertIn(check, jobs)
                job = jobs[check]
                for key in ("if", "needs", "continue-on-error"):
                    self.assertNotIn(key, job)
                for step in job["steps"]:
                    self.assertNotIn("continue-on-error", step)

    def test_path_check_runs_in_a_required_job_on_pull_request(self):
        content = self.ci["jobs"]["content"]
        self.assertIn("content", CFG["requiredChecks"])
        step = next(s for s in content["steps"] if "check_pr_paths.py" in s.get("run", ""))
        self.assertEqual(step["if"], "github.event_name == 'pull_request'")
        self.assertIn('git worktree add --detach "$RUNNER_TEMP/base" HEAD^1', step["run"])  # the base's copy
        self.assertIn('python3 "$check" --base HEAD^1 --repo .', step["run"])
        self.assertEqual(step["env"], {"PR_AUTHOR": "${{ github.event.pull_request.user.login }}"})
        self.assertEqual(content["steps"][0]["with"]["fetch-depth"], 2)  # HEAD^1 is the PR base


class Secrets(unittest.TestCase):
    gen = load(ROOT / ".github/workflows/generate.yml")

    def test_api_key_reaches_only_the_paid_step(self):
        self.assertEqual(steps_with("secrets.ANTHROPIC_API_KEY"),
                         [("generate.yml", "generate", "Generate (paid, within the per-run cap)")])

    def test_app_key_reaches_only_the_token_step(self):
        self.assertEqual(steps_with("secrets.BOT_APP_PRIVATE_KEY"), [("generate.yml", "publish", "app-token")])
        step = next(s for s in self.gen["jobs"]["publish"]["steps"] if s.get("id") == "app-token")
        self.assertTrue(step["uses"].startswith("actions/create-github-app-token@"))
        perms = {k: v for k, v in step["with"].items() if k.startswith("permission-")}
        self.assertEqual(perms, {"permission-contents": "write", "permission-pull-requests": "write"})  # no workflows
        self.assertEqual(step["with"]["repositories"], "${{ github.event.repository.name }}")

    def test_app_token_reaches_only_the_publish_step(self):
        self.assertEqual(steps_with("steps.app-token.outputs.token"),
                         [("generate.yml", "publish", "Open the edition PR with auto-merge")])

    def test_keys_live_in_separate_main_only_environments(self):
        jobs = self.gen["jobs"]
        self.assertEqual(jobs["generate"]["environment"], "generation")
        self.assertEqual(jobs["publish"]["environment"], "publishing")
        self.assertEqual(jobs["publish"]["needs"], "generate")
        self.assertNotIn("if", jobs["publish"])  # runs only when generate succeeded

    def test_tokens_are_read_only_by_default(self):
        for path in WORKFLOWS:
            wf = load(path)
            self.assertEqual(wf.get("permissions"), {"contents": "read"}, path.name)
            for job_id, job in wf["jobs"].items():
                self.assertIn(job.get("permissions", {"contents": "read"}), ({"contents": "read"}, {}),
                              f"{path.name} {job_id}")


class Pinning(unittest.TestCase):
    def test_every_action_is_pinned_by_sha(self):
        for path in WORKFLOWS:
            for job_id, job in load(path)["jobs"].items():
                for step in job.get("steps", []):
                    if "uses" in step:
                        self.assertRegex(step["uses"], r"^[\w.-]+/[\w./-]+@[0-9a-f]{40}$", f"{path.name} {job_id}")

    def test_checkout_keeps_no_credentials(self):
        for path in WORKFLOWS:
            for job in load(path)["jobs"].values():
                for step in job.get("steps", []):
                    if step.get("uses", "").startswith("actions/checkout@"):
                        self.assertIs(step["with"]["persist-credentials"], False, path.name)


if __name__ == "__main__":
    unittest.main()
