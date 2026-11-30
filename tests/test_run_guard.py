"""F2-09: the run guard gives one Brasília run date and stops a run before any paid step when the
day's edition exists, its branch exists, or (for a scheduled run) a scheduled run already ran that
day. Offline: a fake GitHub API."""

from __future__ import annotations

import datetime as dt
import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
sys.path.insert(0, str(ROOT / "tests"))

import edition  # noqa: E402
import run_guard  # noqa: E402
from test_publish import TOKEN, FakeGitHub  # noqa: E402

UTC = dt.timezone.utc
DATE = "2026-12-02"
NOW = dt.datetime(2026, 12, 2, 11, 47, tzinfo=UTC)  # the backup run, 08:47 in Brasília
FILE = f"/repos/owner/repo/contents/src/content/posts/{DATE}-resumo.md"
BRANCH = f"/repos/owner/repo/git/ref/heads/edition/{DATE}"
RUNS = "/repos/owner/repo/actions/workflows/generate.yml/runs"
OWN_RUN = 900


def run(number: int, created: str, event: str = "schedule") -> dict:
    return {"id": 46000000000 + number, "run_number": number, "event": event, "created_at": created,
            "status": "completed", "conclusion": "failure"}


def guard_gh(answers: dict | None = None) -> FakeGitHub:
    base = {("GET", FILE): (404, {"message": "Not Found"}), ("GET", BRANCH): (404, {"message": "Not Found"}),
            ("GET", RUNS): (200, {"total_count": 1, "workflow_runs": [run(OWN_RUN, "2026-12-02T11:47:03Z")]})}
    base.update(answers or {})
    return FakeGitHub(base)


def check(gh: FakeGitHub, event: str = "schedule", now: dt.datetime = NOW,
          own: int = OWN_RUN) -> tuple[run_guard.Verdict, str]:
    out = io.StringIO()
    with redirect_stdout(out):
        verdict = run_guard.check(gh, run_guard.load_config(), "src/content/posts", now, event, own)
    return verdict, out.getvalue()


class RunDate(unittest.TestCase):
    def test_brasilia_date_at_the_cron_times(self):
        tz = run_guard.load_config()["timeZone"]
        for hour, minute in ((9, 17), (11, 47), (23, 30)):
            self.assertEqual(run_guard.run_date(dt.datetime(2026, 12, 2, hour, minute, tzinfo=UTC), tz).isoformat(), DATE)

    def test_after_midnight_utc_is_still_the_previous_day_in_brasilia(self):
        tz = run_guard.load_config()["timeZone"]
        self.assertEqual(run_guard.run_date(dt.datetime(2026, 12, 3, 2, 30, tzinfo=UTC), tz).isoformat(), DATE)

    def test_edition_name_matches_the_generator(self):
        self.assertEqual(run_guard.publish.edition_name(DATE), edition.file_name(dt.date.fromisoformat(DATE)))


class Go(unittest.TestCase):
    def test_nothing_there_goes(self):
        verdict, _ = check(guard_gh())
        self.assertEqual((verdict.go, verdict.date), (True, DATE))

    def test_a_dispatch_does_not_look_at_earlier_runs(self):
        gh = guard_gh()
        verdict, _ = check(gh, event="workflow_dispatch")
        self.assertTrue(verdict.go)
        self.assertNotIn(f"GET {RUNS}", gh.paths())

    def test_only_a_manual_run_or_yesterdays_run_goes(self):
        runs = [run(OWN_RUN, "2026-12-02T11:47:03Z"), run(5, "2026-12-02T10:00:00Z", event="workflow_dispatch"),
                run(4, "2026-12-01T09:17:00Z"), run(3, "2026-12-02T02:59:00Z")]  # 23:59 on Dec 1 in Brasília
        verdict, _ = check(guard_gh({("GET", RUNS): (200, {"workflow_runs": runs})}))
        self.assertTrue(verdict.go, verdict.reason)

    def test_runs_query_starts_at_brasilia_midnight(self):
        gh = guard_gh()
        check(gh)
        query = next(p for m, p, _ in gh.calls if p.startswith(RUNS))
        self.assertIn("event=schedule", query)
        self.assertIn("created=%3E%3D2026-12-02T03%3A00%3A00Z", query)


class Stops(unittest.TestCase):
    def test_edition_on_main_stops(self):
        verdict, _ = check(guard_gh({("GET", FILE): (200, {"sha": "c"})}))
        self.assertFalse(verdict.go)
        self.assertIn(f"{DATE}-resumo.md", verdict.reason)

    def test_branch_stops(self):
        verdict, _ = check(guard_gh({("GET", BRANCH): (200, {"ref": f"refs/heads/edition/{DATE}"})}))
        self.assertFalse(verdict.go)
        self.assertIn(f"edition/{DATE}", verdict.reason)

    def test_earlier_scheduled_run_today_stops_whatever_its_outcome(self):
        for conclusion in ("failure", "success", "cancelled", None):
            with self.subTest(conclusion=conclusion):
                first = run(1, "2026-12-02T09:17:40Z") | {"conclusion": conclusion}
                runs = [run(OWN_RUN, "2026-12-02T11:47:03Z"), first]
                verdict, _ = check(guard_gh({("GET", RUNS): (200, {"workflow_runs": runs})}))
                self.assertFalse(verdict.go)
                self.assertIn("scheduled run", verdict.reason)
                self.assertIn("scheduled run #1 ", verdict.reason)

    def test_a_later_scheduled_run_does_not_stop_the_earlier_one(self):
        # GitHub delayed the 06:17 run until the backup's time: both exist when the first guard runs.
        runs = [run(OWN_RUN + 1, "2026-12-02T11:47:03Z"), run(OWN_RUN, "2026-12-02T11:46:50Z")]
        first, _ = check(guard_gh({("GET", RUNS): (200, {"workflow_runs": runs})}), own=OWN_RUN)
        self.assertTrue(first.go, first.reason)
        second, _ = check(guard_gh({("GET", RUNS): (200, {"workflow_runs": runs})}), own=OWN_RUN + 1)
        self.assertFalse(second.go)
        self.assertIn(f"scheduled run #{OWN_RUN} ", second.reason)


class FailsClosed(unittest.TestCase):
    def test_api_errors_raise_before_any_go(self):
        for key in (FILE, BRANCH, RUNS):
            for status in (401, 403, 500):
                with self.subTest(path=key, status=status):
                    gh = guard_gh({("GET", key): (status, {"message": "nope"})})
                    with self.assertRaises(run_guard.publish.Stop) as e:
                        check(gh)
                    self.assertIn(str(status), str(e.exception))

    def test_network_error_raises(self):
        class Down(FakeGitHub):
            def request(self, method, path, body=None):
                raise run_guard.publish.Stop(f"{method} {path}: no answer (URLError)")
        with self.assertRaises(run_guard.publish.Stop):
            check(Down())

    def test_runs_answer_without_a_list_raises(self):
        with self.assertRaises(run_guard.publish.Stop):
            check(guard_gh({("GET", RUNS): (200, {"message": "odd"})}))


class Main(unittest.TestCase):
    def env(self, tmp: Path, **extra) -> dict:
        return {"GITHUB_TOKEN": TOKEN, "GITHUB_REPOSITORY": "owner/repo", "GITHUB_EVENT_NAME": "schedule",
                "GITHUB_RUN_NUMBER": str(OWN_RUN), "GITHUB_OUTPUT": str(tmp / "out"),
                "GITHUB_STEP_SUMMARY": str(tmp / "summary"), **extra}

    def main(self, gh: FakeGitHub, env: dict) -> tuple[int, str]:
        out = io.StringIO()
        with redirect_stdout(out):
            code = run_guard.main([], env=env, gh=gh, now=NOW)
        return code, out.getvalue()

    def test_go_writes_date_and_go(self):
        with tempfile.TemporaryDirectory() as t:
            env = self.env(Path(t))
            code, out = self.main(guard_gh(), env)
            self.assertEqual(code, 0, out)
            self.assertEqual(Path(env["GITHUB_OUTPUT"]).read_text().splitlines(), [f"date={DATE}", "go=true"])

    def test_stop_writes_go_false_and_a_summary_and_exits_0(self):
        with tempfile.TemporaryDirectory() as t:
            env = self.env(Path(t))
            code, out = self.main(guard_gh({("GET", FILE): (200, {})}), env)
            self.assertEqual(code, 0, out)
            self.assertIn("go=false", Path(env["GITHUB_OUTPUT"]).read_text())
            self.assertIn("nothing to do", Path(env["GITHUB_STEP_SUMMARY"]).read_text())

    def test_api_error_exits_1_with_no_go(self):
        with tempfile.TemporaryDirectory() as t:
            env = self.env(Path(t))
            code, out = self.main(guard_gh({("GET", BRANCH): (500, {"message": "boom"})}), env)
            self.assertEqual(code, 1)
            self.assertIn("::error::", out)
            self.assertNotIn(TOKEN, out)
            text = Path(env["GITHUB_OUTPUT"]).read_text() if Path(env["GITHUB_OUTPUT"]).exists() else ""
            self.assertNotIn("go=true", text)

    def test_missing_env_exits_2_before_any_call(self):
        for key in ("GITHUB_TOKEN", "GITHUB_REPOSITORY", "GITHUB_EVENT_NAME", "GITHUB_RUN_NUMBER", "GITHUB_OUTPUT"):
            with self.subTest(missing=key), tempfile.TemporaryDirectory() as t:
                env = self.env(Path(t))
                env[key] = ""
                gh = guard_gh()
                code, _ = self.main(gh, env)
                self.assertEqual(code, 2)
                self.assertEqual(gh.calls, [])


if __name__ == "__main__":
    unittest.main()
