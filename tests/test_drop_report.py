"""F2-19: the drop report, one `gate-drop` GitHub issue per run that drops an item or the edition.

Offline: a fake API that records every call, so "nothing sent" is asserted, not assumed. No API call.
"""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
sys.path.insert(0, str(ROOT / "scripts"))

import authorship_check as ac  # noqa: E402
import drop_report  # noqa: E402
import publish  # noqa: E402

NAME = "Fulano Ficticio"  # a fictional name for the names check
NAMES_ENV = {"AUTHORSHIP_BLOCKED_NAMES": NAME}
RULES = ac.load_rules(NAMES_ENV)
TOKEN = "ghs_FAKE-TOKEN-MARKER"
DATE = "2026-12-02"
RUN_URL = "https://github.com/owner/repo/actions/runs/123456"
KEPT_URL = "https://doi.org/10.1000/test.3"
ENV = {"BOT_TOKEN": TOKEN, "GITHUB_REPOSITORY": "owner/repo", "GITHUB_SERVER_URL": "https://github.com",
       "GITHUB_RUN_ID": "123456", "GITHUB_API_URL": "https://api.example.test", **NAMES_ENV}


class FakeGitHub(publish.GitHub):
    def __init__(self, status: int = 201, labels: tuple[str, ...] = ("gate-drop",)):
        super().__init__("https://api.example.test", "owner/repo", TOKEN)
        self.calls: list[tuple[str, str, dict | None]] = []
        self.answer = (status, {"number": 42, "html_url": "https://github.com/owner/repo/issues/42",
                                "labels": [{"name": n} for n in labels]} if status == 201 else {"message": "Nope"})

    def request(self, method, path, body=None):
        self.calls.append((method, path, body))
        return self.answer


def metrics(dropped=None, edition_dropped=None, accepted=False) -> dict:
    return {"date": DATE, "edition_accepted": accepted, "edition_dropped": edition_dropped,
            "dropped": [] if dropped is None else dropped}


ITEM_DROP = {"rank": 3, "categoria": "artigo", "url": KEPT_URL,
             "reason": "content: 2 number(s) in resultado not in the abstract"}
EDITION_DROP = "edition fields: dose in resumo"


def run_dir(tmp: str, m: dict) -> Path:
    d = Path(tmp) / "run"
    d.mkdir()
    (d / "metrics.json").write_text(json.dumps(m), encoding="utf-8")
    return d


def send(m: dict, gh: FakeGitHub | None = None, summary: Path | None = None) -> tuple[int, FakeGitHub, str]:
    gh = gh or FakeGitHub()
    out = io.StringIO()
    with tempfile.TemporaryDirectory() as t, redirect_stdout(out):
        code = drop_report.report(gh, run_dir(t, m), RUN_URL, RULES, summary)
    return code, gh, out.getvalue()


class OneIssuePerRun(unittest.TestCase):
    def test_item_drop_and_edition_field_drop_give_one_issue_with_both(self):
        code, gh, out = send(metrics([ITEM_DROP], EDITION_DROP))
        self.assertEqual(code, 0, out)
        self.assertEqual([(m, p) for m, p, _ in gh.calls], [("POST", "/repos/owner/repo/issues")])
        sent = gh.calls[0][2]
        self.assertEqual(sent["labels"], ["gate-drop"])
        self.assertEqual(sent["title"], f"Gate drops: run {DATE}")
        body = sent["body"]
        self.assertIn(DATE, body)
        self.assertIn(RUN_URL, body)
        self.assertIn("Edition: not written", body)
        self.assertIn("| Rank | Category | URL | Check | Reason |", body)
        self.assertIn(f"| 3 | artigo | <{KEPT_URL}> | content | `2 number(s) in resultado not in the abstract` |", body)
        self.assertIn("| — | edition | — | edition fields | `dose in resumo` |", body)
        self.assertIn("issues/42", out)
        self.assertNotIn(TOKEN, out)

    def test_item_drops_on_a_written_edition_are_reported(self):
        code, gh, _ = send(metrics([ITEM_DROP], accepted=True))
        self.assertEqual((code, len(gh.calls)), (0, 1))
        self.assertIn("Edition: written", gh.calls[0][2]["body"])
        self.assertNotIn("| edition |", gh.calls[0][2]["body"])

    def test_no_drops_sends_nothing(self):
        for m in (metrics(), metrics(accepted=True)):
            code, gh, out = send(m)
            self.assertEqual((code, gh.calls), (0, []))
            self.assertIn("no drops", out)

    def test_check_and_reason_are_split_from_the_gate_reason(self):
        cases = {
            "schema: a text field carries a link": ("schema", "a text field carries a link"),
            "url: is not on the allow list": ("url", "is not on the allow list"),
            "grounding: tituloOriginal differs from the candidate's title":
                ("grounding", "tituloOriginal differs from the candidate's title"),
            "content: names check: url name #1": ("content", "names check: url name #1"),
            "link: DOI not registered": ("link", "DOI not registered"),
            "edition fields: dose in resumo": ("edition fields", "dose in resumo"),
            "used by an earlier edition": ("selection", "used by an earlier edition"),
            "40 days old, outside the 30-day window": ("selection", "40 days old, outside the 30-day window"),
        }
        for reason, want in cases.items():
            with self.subTest(reason=reason):
                self.assertEqual(drop_report.split_reason(reason), want)

    def test_an_edition_stop_without_a_prefix_is_an_edition_check(self):
        _, gh, _ = send(metrics(edition_dropped="2 valid item(s) placed, below the 3-item minimum"))
        self.assertIn("| — | edition | — | edition | `2 valid item(s) placed, below the 3-item minimum` |",
                      gh.calls[0][2]["body"])

    def test_category_off_the_list_pipes_breaks_and_backticks_are_neutralised(self):
        drop = {"rank": 4, "categoria": "inventada", "url": None, "reason": "content: raw HTML in a|b\nc `d`"}
        _, gh, _ = send(metrics([drop]))
        body = gh.calls[0][2]["body"]
        self.assertIn("| 4 | — | — | content | `raw HTML in a\\|b c 'd'` |", body)

    def test_a_model_chosen_host_in_a_reason_is_not_sent(self):
        for reason in ("url: host evil.example is not an ADR-001 source (src/config/sources.json)",
                       "url: host evil..example is not a plain DNS name"):
            with self.subTest(reason=reason):
                _, gh, _ = send(metrics([{"rank": 1, "categoria": "noticia", "url": None, "reason": reason}]))
                body = gh.calls[0][2]["body"]
                self.assertNotIn("evil", body)
                self.assertIn("| 1 | noticia | — | url | `host (not shown) is ", body)

    def test_an_empty_reason_shows_a_dash(self):
        _, gh, _ = send(metrics([{"rank": 1, "categoria": "noticia", "url": None, "reason": ""}]))
        self.assertIn("| 1 | noticia | — | selection | — |", gh.calls[0][2]["body"])

    def test_api_error_fails_and_names_the_status(self):
        code, gh, out = send(metrics([ITEM_DROP]), FakeGitHub(status=403))
        self.assertEqual((code, len(gh.calls)), (1, 1))
        self.assertIn("HTTP 403", out)

    def test_missing_label_on_the_answer_warns(self):
        code, _, out = send(metrics([ITEM_DROP]), FakeGitHub(labels=()))
        self.assertEqual(code, 0)
        self.assertIn("::warning::", out)
        self.assertIn("gate-drop", out)


class NamesCheck(unittest.TestCase):
    def test_a_url_that_fails_the_names_check_is_left_out(self):
        # edition.py never logs such a URL (its row carries none); this is the backstop.
        bad = {"rank": 2, "categoria": "noticia", "url": "https://www.who.int/news/fulano-ficticio",
               "reason": "link: page answered 404"}
        code, gh, _ = send(metrics([bad, ITEM_DROP]))
        self.assertEqual((code, len(gh.calls)), (0, 1))
        sent = json.dumps(gh.calls[0][2], ensure_ascii=False).lower()
        self.assertNotIn("fulano", sent)
        self.assertIn("| 2 | noticia | — | link | `page answered 404` |", gh.calls[0][2]["body"])
        self.assertIn(KEPT_URL, gh.calls[0][2]["body"])

    def test_a_url_that_is_not_a_plain_https_url_is_left_out(self):
        for url in ("javascript:alert(1)", "http://doi.org/10.1/x", "https://doi.org/10.1/x y", "https://a.b/<x>"):
            with self.subTest(url=url):
                _, gh, _ = send(metrics([dict(ITEM_DROP, url=url)]))
                self.assertNotIn(url, gh.calls[0][2]["body"])

    def test_a_body_with_a_name_is_not_sent(self):
        named = dict(ITEM_DROP, reason=f"content: a reason that quotes {NAME}")
        with tempfile.TemporaryDirectory() as t:
            summary = Path(t) / "summary.md"
            code, gh, out = send(metrics([named]), summary=summary)
            text = summary.read_text(encoding="utf-8")
        self.assertEqual(code, 1)
        self.assertEqual(gh.calls, [])
        self.assertIn("names check failed", text)
        self.assertIn("no issue opened", text)
        for shown in (out, text):
            self.assertNotIn("fulano", shown.lower())

    def test_missing_or_empty_names_send_nothing(self):
        for env in ({k: v for k, v in ENV.items() if k != "AUTHORSHIP_BLOCKED_NAMES"},
                    dict(ENV, AUTHORSHIP_BLOCKED_NAMES="  ")):
            with self.subTest(names=env.get("AUTHORSHIP_BLOCKED_NAMES")), tempfile.TemporaryDirectory() as t:
                d = run_dir(t, metrics([ITEM_DROP]))
                calls: list = []
                out = io.StringIO()
                with redirect_stdout(out):
                    code = drop_report.main(["--run-dir", str(d)], env=env, opener=lambda *a, **k: calls.append(a))
                self.assertEqual((code, calls), (2, []))
                self.assertIn("AUTHORSHIP_BLOCKED_NAMES", out.getvalue())


class Main(unittest.TestCase):
    def test_setup_values_are_checked_before_any_request(self):
        bad = [{k: v for k, v in ENV.items() if k != "BOT_TOKEN"}, dict(ENV, GITHUB_RUN_ID="12; rm"),
               dict(ENV, GITHUB_SERVER_URL="http://github.com"), dict(ENV, GITHUB_REPOSITORY="owner/repo/x")]
        for env in bad:
            with self.subTest(env=env), tempfile.TemporaryDirectory() as t:
                calls: list = []
                with redirect_stdout(io.StringIO()):
                    code = drop_report.main(["--run-dir", str(run_dir(t, metrics([ITEM_DROP])))], env=env,
                                   opener=lambda *a, **k: calls.append(a))
                self.assertEqual((code, calls), (2, []))

    def test_dry_run_prints_the_body_and_sends_nothing(self):
        env = {k: v for k, v in ENV.items() if k != "BOT_TOKEN"}
        with tempfile.TemporaryDirectory() as t:
            calls: list = []
            out = io.StringIO()
            with redirect_stdout(out):
                code = drop_report.main(["--run-dir", str(run_dir(t, metrics([ITEM_DROP], EDITION_DROP))), "--dry-run"],
                               env=env, opener=lambda *a, **k: calls.append(a))
        self.assertEqual((code, calls), (0, []))
        self.assertIn(f"Gate drops: run {DATE}", out.getvalue())
        self.assertIn("edition fields", out.getvalue())

    def test_unreadable_metrics_fails_without_a_request(self):
        with tempfile.TemporaryDirectory() as t:
            calls: list = []
            with redirect_stdout(io.StringIO()):
                code = drop_report.main(["--run-dir", t], env=ENV, opener=lambda *a, **k: calls.append(a))
        self.assertEqual((code, calls), (1, []))

    def test_safe_url_matches_the_edition_rule(self):
        src = (ROOT / "pipeline/edition.py").read_text(encoding="utf-8")
        self.assertIn(f"SAFE_URL = re.compile(r\"{drop_report.SAFE_URL.pattern}\")", src)

    def test_label_comes_from_config(self):
        self.assertEqual(json.loads((ROOT / "src/config/publishing.json").read_text())["dropReportLabel"], "gate-drop")


if __name__ == "__main__":
    unittest.main()
