"""F2-05: the workflow rules that keep auto-merge safe, read from the workflow files themselves.

- No workflow runs on `pull_request_target`, and nothing merges: GitHub's auto-merge does.
- CI's required jobs (src/config/publishing.json) can never end up skipped, which GitHub counts
  as passed: no path or branch filter on `pull_request`, no job-level `if`, `needs` or
  `continue-on-error`, no step that may fail silently.
- Each key reaches only the steps that need it: the Anthropic API key the paid generate step; the
  App's private key the two token steps, each asking only for its job's permissions (publish:
  contents and pull requests; report: issues, F2-19); each App token only its job's one step. The
  two keys sit in separate environments.
- Every action is pinned by a full commit SHA.

F2-09: the generation workflow runs on schedule (Monday, Wednesday and Friday mornings, Brasília
time, plus a backup run 2 to 3 hours later) and by manual dispatch, nothing else; one run at a time,
every job with a timeout; the run guard comes first and gates every later step and the publish job.

F2-19: the `report` job runs only when the run dropped an item or the edition, and never on a
cancelled run; the names secret reaches only its report step and the paid step.
"""

from __future__ import annotations

import json
import re
import tomllib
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

    def test_body_edit_and_push_never_cancel_each_other(self):
        # L106: a push then a PR body edit seconds apart must both finish, or a required check stays
        # cancelled. `edited` gets its own group and never cancels; pushes still cancel older pushes;
        # main never cancels. The literal strings are the guard: GitHub evaluates them, not this test.
        conc = self.ci["concurrency"]
        self.assertEqual(
            conc["group"], "ci-${{ github.ref }}-${{ github.event.action == 'edited' && 'text' || 'code' }}"
        )
        self.assertEqual(
            conc["cancel-in-progress"],
            "${{ github.ref != 'refs/heads/main' && github.event.action != 'edited' }}",
        )
        self.assertIn("edited", triggers(self.ci)["pull_request"]["types"])


class Secrets(unittest.TestCase):
    gen = load(ROOT / ".github/workflows/generate.yml")

    def test_api_key_reaches_only_the_paid_step(self):
        self.assertEqual(steps_with("secrets.ANTHROPIC_API_KEY"),
                         [("generate.yml", "generate", "generate")])  # the paid step

    def test_app_key_reaches_only_the_two_token_steps(self):
        self.assertEqual(steps_with("secrets.BOT_APP_PRIVATE_KEY"),
                         [("generate.yml", "publish", "app-token"), ("generate.yml", "report", "issue-token")])
        wanted = {("publish", "app-token"): {"permission-contents": "write", "permission-pull-requests": "write"},
                  ("report", "issue-token"): {"permission-issues": "write"}}  # F2-19: issues and nothing else
        for (job, sid), want in wanted.items():
            with self.subTest(job=job):
                step = next(s for s in self.gen["jobs"][job]["steps"] if s.get("id") == sid)
                self.assertTrue(step["uses"].startswith("actions/create-github-app-token@"))
                perms = {k: v for k, v in step["with"].items() if k.startswith("permission-")}
                self.assertEqual(perms, want)  # no workflows, no contents on the issue token
                self.assertEqual(step["with"]["repositories"], "${{ github.event.repository.name }}")

    def test_app_token_reaches_only_the_publish_step(self):
        self.assertEqual(steps_with("steps.app-token.outputs.token"),
                         [("generate.yml", "publish", "Open the edition PR with auto-merge")])

    def test_issue_token_reaches_only_the_report_step(self):
        self.assertEqual(steps_with("steps.issue-token.outputs.token"),
                         [("generate.yml", "report", "Open the drop report issue")])
        step = next(s for s in self.gen["jobs"]["report"]["steps"] if s.get("name") == "Open the drop report issue")
        self.assertEqual(step["env"], {"BOT_TOKEN": "${{ steps.issue-token.outputs.token }}",
                                       "AUTHORSHIP_BLOCKED_NAMES": "${{ secrets.AUTHORSHIP_BLOCKED_NAMES }}"})
        self.assertEqual(step["run"], 'make drop-report DROP_REPORT_ARGS="--run-dir $RUNNER_TEMP/generation-run/run"')

    def test_names_secret_reaches_only_the_paid_and_report_steps(self):
        hits = [h for h in steps_with("secrets.AUTHORSHIP_BLOCKED_NAMES") if h[0] == "generate.yml"]
        self.assertEqual(hits, [("generate.yml", "generate", "generate"),
                                ("generate.yml", "report", "Open the drop report issue")])

    def test_keys_live_in_separate_main_only_environments(self):
        jobs = self.gen["jobs"]
        self.assertEqual(jobs["generate"]["environment"], "generation")
        self.assertEqual(jobs["publish"]["environment"], "publishing")
        self.assertEqual(jobs["publish"]["needs"], "generate")
        # Runs only when generate succeeded (implicit success()) and the guard said go (F2-09).
        self.assertEqual(jobs["publish"]["if"], "needs.generate.outputs.go == 'true'")
        # F2-19: the report runs after a failed run too (an edition drop fails it), never when cancelled,
        # and only when the run says it dropped something; `drops` is set only when the guard said go.
        self.assertEqual(jobs["report"]["environment"], "publishing")
        self.assertEqual(jobs["report"]["needs"], "generate")
        self.assertEqual(jobs["report"]["if"], "${{ !cancelled() && needs.generate.outputs.drops == 'true' }}")

    def test_tokens_are_read_only_by_default(self):
        for path in WORKFLOWS:
            wf = load(path)
            self.assertEqual(wf.get("permissions"), {"contents": "read"}, path.name)
            for job_id, job in wf["jobs"].items():
                allowed = [{"contents": "read"}, {}]
                if (path.name, job_id) == ("generate.yml", "generate"):  # the guard reads earlier runs (F2-09)
                    allowed.append({"contents": "read", "actions": "read"})
                self.assertIn(job.get("permissions", {"contents": "read"}), allowed, f"{path.name} {job_id}")


class Schedule(unittest.TestCase):
    gen = load(ROOT / ".github/workflows/generate.yml")
    steps = gen["jobs"]["generate"]["steps"]

    @staticmethod
    def minutes(cron: str) -> tuple[int, str]:
        minute, hour, dom, month, dow = cron.split()
        assert (dom, month) == ("*", "*"), cron
        return int(hour) * 60 + int(minute), dow

    def test_only_schedule_and_dispatch_trigger_it(self):
        self.assertEqual(set(triggers(self.gen)), {"schedule", "workflow_dispatch"})

    def test_two_crons_monday_wednesday_friday_morning_then_a_backup_2_to_3_hours_later(self):
        crons = [c["cron"] for c in triggers(self.gen)["schedule"]]
        self.assertEqual(len(crons), 2)
        (first, d1), (second, d2) = sorted(self.minutes(c) for c in crons)
        self.assertEqual((d1, d2), ("1,3,5", "1,3,5"))
        self.assertTrue(9 * 60 <= first < 15 * 60, crons)  # 06:00 to 11:59 in Brasília (UTC-3)
        self.assertTrue(120 <= second - first <= 180, crons)

    def test_one_run_at_a_time_and_every_job_has_a_timeout(self):
        self.assertEqual(self.gen["concurrency"], {"group": "generate", "cancel-in-progress": False})
        for job_id, job in self.gen["jobs"].items():
            self.assertIsInstance(job.get("timeout-minutes"), int, job_id)

    def test_guard_comes_first_and_gates_every_later_step(self):
        self.assertTrue(self.steps[0]["uses"].startswith("actions/checkout@"))
        guard = self.steps[1]
        self.assertEqual((guard["id"], guard["run"]), ("guard", "make run-guard"))
        self.assertEqual(self.gen["jobs"]["generate"]["outputs"], {"go": "${{ steps.guard.outputs.go }}",
                                                                  "drops": "${{ steps.generate.outputs.drops }}"})
        for step in self.steps[2:]:
            with self.subTest(step=step.get("name") or step.get("run")):
                self.assertIn("steps.guard.outputs.go == 'true'", step.get("if", ""))
                self.assertNotIn("failure()", step.get("if", ""))

    def test_only_the_guard_holds_the_workflow_token(self):
        self.assertEqual(steps_with("github.token"), [("generate.yml", "generate", "guard")])

    def test_guard_date_reaches_the_collector_through_env(self):
        step = next(s for s in self.steps if "make collect" in s.get("run", ""))
        self.assertEqual(step["env"], {"RUN_DATE": "${{ steps.guard.outputs.date }}"})
        self.assertEqual(step["run"], 'make collect COLLECT_ARGS="--today $RUN_DATE"')

    def test_trigger_input_is_a_choice_that_defaults_to_manual(self):
        # PDL-117: the external trigger dispatches with trigger=schedule; a plain dispatch stays manual.
        trigger = triggers(self.gen)["workflow_dispatch"]["inputs"]["trigger"]
        self.assertEqual((trigger["type"], trigger["options"], trigger["default"], trigger["required"]),
                         ("choice", ["manual", "schedule"], "manual", False))

    def test_trigger_input_reaches_only_the_guard_through_env(self):
        self.assertEqual(steps_with("inputs.trigger"), [("generate.yml", "generate", "guard")])
        guard = self.steps[1]
        self.assertEqual(guard["env"]["RUN_TRIGGER"], "${{ inputs.trigger }}")
        self.assertNotIn("${{", guard["run"])

    def test_run_name_marks_an_external_schedule_dispatch_with_the_guard_marker(self):
        # The REST API returns no inputs; the guard reads the run-name (display_title) instead.
        marker, plain = CFG["scheduledDispatchTitle"], self.gen["name"]
        self.assertEqual(self.gen["run-name"], "${{ inputs.trigger == 'schedule' && '" + marker
                         + "' || '" + plain + "' }}")

    def test_worker_crons_match_the_github_crons(self):
        # PDL-117: the Worker fires both slots; GitHub's crons stay as the fallback.
        worker = tomllib.loads((ROOT / "workers/schedule-trigger/wrangler.toml").read_text(encoding="utf-8"))
        days = {"1,3,5": "MON,WED,FRI"}
        github = sorted(" ".join([*c["cron"].split()[:4], days[c["cron"].split()[4]]])
                        for c in triggers(self.gen)["schedule"])
        self.assertEqual(sorted(worker["triggers"]["crons"]), github)
        self.assertEqual(worker["vars"]["WORKFLOW"], CFG["workflowFile"])
        self.assertEqual(worker["vars"]["REF"], CFG["baseBranch"])
        self.assertIs(worker["workers_dev"], False)  # no public URL: the Worker runs only on its cron

    def test_cap_input_reaches_only_the_paid_step_through_env(self):
        inputs = triggers(self.gen)["workflow_dispatch"]["inputs"]
        self.assertEqual(set(inputs), {"cap_usd", "trigger"})
        self.assertIs(inputs["cap_usd"]["required"], False)
        self.assertEqual(steps_with("inputs.cap_usd"),
                         [("generate.yml", "generate", "generate")])  # the paid step
        step = next(s for s in self.steps if s.get("name") == "Generate (paid, within the per-run cap)")
        self.assertEqual(step["env"]["CAP_USD"], "${{ inputs.cap_usd }}")
        self.assertNotIn("${{", step["run"])  # untrusted text never inside run:
        self.assertIn('[[ "$CAP_USD" =~ ^[0-9]{1,3}(\.[0-9]{1,4})?$ ]]', step["run"])

    def test_no_expression_inside_run(self):
        for job_id, job in self.gen["jobs"].items():
            for step in job["steps"]:
                if "run" in step and job_id in ("generate", "report"):
                    self.assertNotIn("${{", step["run"], step.get("name"))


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
