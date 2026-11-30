"""F2-05: the publish step opens the edition PR with the App token and turns on auto-merge. Offline: a fake API."""

from __future__ import annotations

import base64
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))

import publish  # noqa: E402

CFG = publish.load_config()
DATE = "2026-11-30"
NAME = f"{DATE}-resumo.md"
TOKEN = "ghs_FAKE-TOKEN-MARKER"
MAIN_SHA = "a" * 40


class FakeGitHub(publish.GitHub):
    """Answers each call from a table keyed by (method, path prefix); records every call."""

    def __init__(self, overrides: dict | None = None):
        super().__init__("https://api.example.test", "owner/repo", TOKEN)
        self.calls: list[tuple[str, str, dict | None]] = []
        self.answers = {
            ("GET", "/repos/owner/repo/git/ref/heads/main"): (200, {"object": {"sha": MAIN_SHA}}),
            ("GET", f"/repos/owner/repo/contents/src/content/posts/{NAME}"): (404, {"message": "Not Found"}),
            ("POST", "/repos/owner/repo/git/refs"): (201, {"ref": f"refs/heads/edition/{DATE}"}),
            ("PUT", f"/repos/owner/repo/contents/src/content/posts/{NAME}"): (201, {"commit": {"sha": "b" * 40}}),
            ("POST", "/repos/owner/repo/pulls"): (201, {"number": 7, "node_id": "PR_node7",
                                                       "html_url": "https://github.example.test/owner/repo/pull/7"}),
            ("POST", "/graphql"): (200, {"data": {"enablePullRequestAutoMerge": {"pullRequest": {"number": 7}}}}),
            ("POST", "/repos/owner/repo/issues/7/assignees"): (201, {"assignees": [{"login": "owner"}]}),
        }
        self.answers.update(overrides or {})

    def request(self, method, path, body=None):
        self.calls.append((method, path, body))
        key = (method, path.split("?")[0])
        if key not in self.answers:
            raise AssertionError(f"unexpected call {key}")
        return self.answers[key]

    def paths(self) -> list[str]:
        return [f"{m} {p.split('?')[0]}" for m, p, _ in self.calls]


def run_dir(tmp: Path, *, files: dict | None = None, metrics: dict | None = None) -> Path:
    d = tmp / "run"
    d.mkdir()
    files = {NAME: "---\ntitulo: Edição\n---\nCorpo.\n", "pr-body.md": "## Run\n\n3 items, US$0.19.\n",
             "summary.md": "## Run\n"} if files is None else files
    for name, text in files.items():
        (d / name).write_text(text, encoding="utf-8")
    m = {"date": DATE, "edition_accepted": True} if metrics is None else metrics
    (d / "metrics.json").write_text(json.dumps(m), encoding="utf-8")
    return d


def publish_with(gh: FakeGitHub, d: Path) -> tuple[int, str]:
    out = io.StringIO()
    with redirect_stdout(out):
        code = publish.publish(gh, CFG, "src/content/posts", d, "owner")
    return code, out.getvalue()


class HappyPath(unittest.TestCase):
    def test_opens_the_pr_then_auto_merge_then_assigns(self):
        with tempfile.TemporaryDirectory() as t:
            gh = FakeGitHub()
            code, out = publish_with(gh, run_dir(Path(t)))
        self.assertEqual(code, 0, out)
        self.assertEqual(gh.paths(), [
            "GET /repos/owner/repo/git/ref/heads/main",
            f"GET /repos/owner/repo/contents/src/content/posts/{NAME}",
            "POST /repos/owner/repo/git/refs",
            f"PUT /repos/owner/repo/contents/src/content/posts/{NAME}",
            "POST /repos/owner/repo/pulls",
            "POST /graphql",
            "POST /repos/owner/repo/issues/7/assignees",
        ])
        calls = {f"{m} {p.split('?')[0]}": b for m, p, b in gh.calls}
        self.assertIn("ref=main", gh.calls[1][1])
        self.assertEqual(calls["POST /repos/owner/repo/git/refs"],
                         {"ref": f"refs/heads/edition/{DATE}", "sha": MAIN_SHA})
        put = calls[f"PUT /repos/owner/repo/contents/src/content/posts/{NAME}"]
        self.assertEqual(put["branch"], f"edition/{DATE}")
        self.assertEqual(base64.b64decode(put["content"]).decode(), "---\ntitulo: Edição\n---\nCorpo.\n")
        pr = calls["POST /repos/owner/repo/pulls"]
        self.assertEqual((pr["head"], pr["base"]), (f"edition/{DATE}", "main"))
        self.assertEqual(pr["body"], "## Run\n\n3 items, US$0.19.\n")
        self.assertIn(DATE, pr["title"])
        gql = calls["POST /graphql"]
        self.assertIn("enablePullRequestAutoMerge", gql["query"])
        self.assertEqual(gql["variables"], {"id": "PR_node7", "method": "MERGE"})
        self.assertEqual(calls["POST /repos/owner/repo/issues/7/assignees"], {"assignees": ["owner"]})
        self.assertIn("pull/7", out)
        self.assertNotIn(TOKEN, out)

    def test_never_calls_a_merge_endpoint(self):
        with tempfile.TemporaryDirectory() as t:
            gh = FakeGitHub()
            publish_with(gh, run_dir(Path(t)))
        for m, p, b in gh.calls:
            self.assertNotRegex(p, r"/merge\b")
            self.assertNotIn("mergePullRequest", json.dumps(b or {}))

    def test_token_is_sent_only_as_a_header(self):
        gh = publish.GitHub("https://api.example.test", "owner/repo", TOKEN)
        seen = {}

        def opener(req, timeout):
            seen["auth"] = req.get_header("Authorization")
            seen["url"] = req.full_url
            return io.BytesIO(b'{"object": {"sha": "x"}}')

        gh.opener = opener
        status, data = gh.request("GET", "/repos/owner/repo/git/ref/heads/main")
        self.assertEqual((status, data), (200, {"object": {"sha": "x"}}))
        self.assertEqual(seen["auth"], f"Bearer {TOKEN}")
        self.assertNotIn(TOKEN, seen["url"])


class NetworkErrors(unittest.TestCase):
    def test_no_answer_after_the_pr_names_the_pr(self):
        class Flaky(FakeGitHub):
            def request(self, method, path, body=None):
                if path == "/graphql":
                    self.calls.append((method, path, body))
                    raise publish.Stop("POST /graphql: no answer (TimeoutError)")
                return super().request(method, path, body)

        with tempfile.TemporaryDirectory() as t:
            code, out = publish_with(Flaky(), run_dir(Path(t)))
        self.assertEqual(code, 1)
        self.assertIn("no answer", out)
        self.assertIn("pull/7 stays open", out)

    def test_client_turns_a_network_error_into_a_stop(self):
        gh = publish.GitHub("https://api.example.test", "owner/repo", TOKEN)

        def opener(req, timeout):
            raise publish.urllib.error.URLError("unreachable")

        gh.opener = opener
        with self.assertRaises(publish.Stop) as cm:
            gh.request("GET", "/repos/owner/repo/git/ref/heads/main?x=1")
        self.assertEqual(str(cm.exception), "GET /repos/owner/repo/git/ref/heads/main: no answer (URLError)")


class Stops(unittest.TestCase):
    """Each stop names the reason and opens no PR."""

    def stopped(self, gh: FakeGitHub | None = None, **run) -> tuple[FakeGitHub, str]:
        gh = gh or FakeGitHub()
        with tempfile.TemporaryDirectory() as t:
            code, out = publish_with(gh, run_dir(Path(t), **run))
        self.assertNotEqual(code, 0, out)
        self.assertNotIn("POST /repos/owner/repo/pulls", gh.paths())
        self.assertNotIn("POST /graphql", gh.paths())
        self.assertNotIn(TOKEN, out)
        return gh, out

    def test_no_edition_file(self):
        gh, out = self.stopped(files={"pr-body.md": "x", "summary.md": "x"})
        self.assertIn("expected one edition file, found 0", out)
        self.assertEqual(gh.calls, [])

    def test_two_edition_files(self):
        _, out = self.stopped(files={NAME: "x", "2026-11-29-resumo.md": "y", "pr-body.md": "x"})
        self.assertIn("found 2", out)

    def test_name_does_not_match_the_run_date(self):
        _, out = self.stopped(files={"2026-11-29-resumo.md": "x", "pr-body.md": "x"})
        self.assertIn("does not match the run date", out)

    def test_run_not_accepted(self):
        _, out = self.stopped(metrics={"date": DATE, "edition_accepted": False})
        self.assertIn("not accepted", out)

    def test_no_pr_body(self):
        _, out = self.stopped(files={NAME: "x"})
        self.assertIn("pr-body.md", out)

    def test_edition_already_on_main(self):
        gh = FakeGitHub({("GET", f"/repos/owner/repo/contents/src/content/posts/{NAME}"): (200, {"sha": "c"})})
        gh, out = self.stopped(gh)
        self.assertIn("already on main", out)
        self.assertNotIn("POST /repos/owner/repo/git/refs", gh.paths())

    def test_branch_exists(self):
        gh = FakeGitHub({("POST", "/repos/owner/repo/git/refs"): (422, {"message": "Reference already exists"})})
        gh, out = self.stopped(gh)
        self.assertIn("edition/2026-11-30", out)
        self.assertIn("422", out)
        self.assertNotIn(f"PUT /repos/owner/repo/contents/src/content/posts/{NAME}", gh.paths())

    def test_api_error_on_the_commit(self):
        gh = FakeGitHub({("PUT", f"/repos/owner/repo/contents/src/content/posts/{NAME}"): (403, {"message": "no"})})
        _, out = self.stopped(gh)
        self.assertIn("403", out)

    def test_file_outside_the_posts_dir_is_refused(self):
        with tempfile.TemporaryDirectory() as t:
            out = io.StringIO()
            with redirect_stdout(out):
                code = publish.publish(FakeGitHub(), CFG, "../src/config", run_dir(Path(t)), "owner")
        self.assertNotEqual(code, 0)
        self.assertIn("posts dir", out.getvalue())


class AfterThePr(unittest.TestCase):
    def test_auto_merge_refused_fails_the_run_and_names_the_pr(self):
        gh = FakeGitHub({("POST", "/graphql"): (200, {"errors": [{"message": "Auto merge is not allowed"}]})})
        with tempfile.TemporaryDirectory() as t:
            code, out = publish_with(gh, run_dir(Path(t)))
        self.assertNotEqual(code, 0)
        self.assertIn("auto-merge", out)
        self.assertIn("pull/7", out)

    def test_assignment_refused_fails_the_run_after_auto_merge(self):
        gh = FakeGitHub({("POST", "/repos/owner/repo/issues/7/assignees"): (403, {"message": "no"})})
        with tempfile.TemporaryDirectory() as t:
            code, out = publish_with(gh, run_dir(Path(t)))
        self.assertNotEqual(code, 0)
        self.assertIn("POST /graphql", gh.paths())
        self.assertIn("assign", out)


class Main(unittest.TestCase):
    def test_missing_token_stops_before_any_call(self):
        out = io.StringIO()
        with redirect_stdout(out):
            code = publish.main(["--run-dir", "/nonexistent"], env={"GITHUB_REPOSITORY": "owner/repo",
                                                                     "GITHUB_REPOSITORY_OWNER": "owner"})
        self.assertNotEqual(code, 0)
        self.assertIn("BOT_TOKEN", out.getvalue())


if __name__ == "__main__":
    unittest.main()
