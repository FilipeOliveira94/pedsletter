"""Tests for the recorded-window batch runner (F2-17): batch pricing, the cap before the
batch is sent, results matched by custom_id, and the gate on each saved output. No network."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT / "pipeline"))

import batch_windows as bw  # noqa: E402
import budget as bd  # noqa: E402
import test_generate as tg  # noqa: E402

GEN, TODAY, MARKER = tg.GEN, tg.TODAY, tg.MARKER


class FakeBatches:
    def __init__(self, results: list | None = None, statuses: tuple = ("ended",)):
        self.created: list = []
        self.results_list = results or []
        self.statuses = list(statuses)
        self.messages = self
        self.batches = self

    def create(self, requests):
        self.created.append(requests)
        return NS(id="msgbatch_1")

    def retrieve(self, batch_id):
        if self.statuses and isinstance(self.statuses[0], Exception):
            raise self.statuses.pop(0)
        return NS(processing_status=self.statuses.pop(0) if len(self.statuses) > 1 else self.statuses[0],
                  ended_at=None)

    def results(self, batch_id):
        return iter(self.results_list)


def ok(name: str, text: str, stop: str = "end_turn") -> NS:
    return NS(custom_id=name, result=NS(type="succeeded", message=tg.msg(text, stop=stop)))


def failed(name: str, kind: str) -> NS:
    return NS(custom_id=name, result=NS(type=kind))


class BatchPricingTest(unittest.TestCase):
    def test_batch_bound_and_cost_are_half(self):
        p, b, m = GEN["prices"], GEN["bound"], GEN["calls"]["write"]["model"]
        self.assertEqual(p["batchDiscount"], 0.5)
        full = bd.worst_case_usd(p, b, m, 40_000, 32_000, 0)
        self.assertAlmostEqual(bd.worst_case_usd(p, b, m, 40_000, 32_000, 0, batch=True), full / 2, places=5)
        u = {"input_tokens": 37_206, "output_tokens": 7_520, "cache_creation_input_tokens": 0,
             "cache_read_input_tokens": 0, "web_search_requests": 0}
        self.assertAlmostEqual(bd.cost_usd(p, m, u, batch=True)[0], bd.cost_usd(p, m, u)[0] / 2, places=5)

    def test_three_write_calls_fit_the_cap_only_at_the_batch_rate(self):
        # F0-08 run 3: 98,584 characters in the write call.
        w, p, b = GEN["calls"]["write"], GEN["prices"], GEN["bound"]
        tokens = 98_584 // b["charsPerToken"]
        cap = GEN["budget"]["perRunCapUsd"]
        self.assertGreater(3 * bd.worst_case_usd(p, b, w["model"], tokens, w["maxTokens"], 0), cap)
        self.assertLess(3 * bd.worst_case_usd(p, b, w["model"], tokens, w["maxTokens"], 0, batch=True), cap)

    def test_searches_are_not_discounted(self):
        u = {"input_tokens": 0, "output_tokens": 0, "cache_creation_input_tokens": 0,
             "cache_read_input_tokens": 0, "web_search_requests": 5}
        self.assertEqual(bd.cost_usd(GEN["prices"], "claude-haiku-5-5", u, batch=True)[0], 0.05)


class WindowCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.out = self.dir / "out"
        self.posts = self.dir / "posts"
        self.posts.mkdir()
        self.env = mock.patch.dict(os.environ, tg.NAMES_ENV)
        self.env.start()
        self.links = tg.FakeLinks()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def recorded(self, name: str, today: str | None = TODAY.isoformat(), cands: list | None = None) -> Path:
        src = self.dir / "rec" / name
        src.mkdir(parents=True)
        data = {"candidates": cands or [tg.cand(1), tg.cand(2), tg.cand(3, days_ago=60)]}
        if today:
            data["today"] = today
        (src / "candidates.json").write_text(json.dumps(data))
        (src / "search_results.json").write_text(json.dumps(
            [{"url": u, "title": t, "page_age": None} for u, t in tg.RESULTS]))
        (src / "search_notes.txt").write_text(tg.NOTES)
        return src

    def main(self, *argv: str, client=None) -> int:
        return bw.main(["--out", str(self.out), "--posts", str(self.posts), *argv], client=client, links=self.links,
                       sleep=lambda s: None)

    def imported(self, *names: str, **kw) -> None:
        for n in names:
            self.assertEqual(self.main("import", str(self.recorded(n, **kw)), n), 0)


class ImportTest(WindowCase):
    def test_run_without_today_needs_the_date(self):
        src = self.recorded("w1", today=None)
        self.assertEqual(self.main("import", str(src), "w1"), 1)
        self.assertFalse((self.out / "w1").exists())
        self.assertEqual(self.main("import", str(src), "w1", "--today", "2026-11-27"), 0)
        self.assertEqual(json.loads((self.out / "w1/candidates.json").read_text())["today"], "2026-11-27")

    def test_drop_leaves_a_candidate_out_and_an_unknown_one_fails(self):
        src = self.recorded("w1")
        self.assertEqual(self.main("import", str(src), "w1", "--drop", "40000099"), 1)
        self.assertEqual(self.main("import", str(src), "w1", "--drop", "40000003"), 0)
        pmids = [c["pmid"] for c in json.loads((self.out / "w1/candidates.json").read_text())["candidates"]]
        self.assertEqual(pmids, ["40000001", "40000002"])

    def test_a_name_that_is_not_a_custom_id_is_refused(self):
        self.assertEqual(self.main("import", str(self.recorded("w1")), "bad name"), 1)


class SubmitTest(WindowCase):
    def test_batch_over_the_cap_is_never_sent(self):
        big = [tg.cand(n, abstract="x" * 600_000) for n in range(1, 4)]
        self.imported("w1", cands=big)
        fake = FakeBatches()
        self.assertEqual(self.main("submit", "w1", client=fake), 4)
        self.assertEqual(fake.created, [])
        self.assertFalse((self.out / "batch.json").exists())

    def test_no_names_check_no_batch(self):
        self.imported("w1")
        fake = FakeBatches()
        with mock.patch.dict(os.environ, {"AUTHORSHIP_BLOCKED_NAMES": ""}):
            self.assertEqual(self.main("submit", "w1", client=fake), 1)
        self.assertEqual(fake.created, [])

    def test_one_batch_with_the_production_write_request(self):
        self.imported("w1", "w2")
        fake = FakeBatches()
        self.assertEqual(self.main("submit", "w1", "w2", client=fake), 0)
        reqs = fake.created[0]
        self.assertEqual([r["custom_id"] for r in reqs], ["w1", "w2"])
        today, cands, found, notes = bw.load_window(self.out / "w1")
        expected = bw.g.build_write_request(GEN, tg.POSTS, cands, notes, today, found)
        self.assertEqual(reqs[0]["params"], expected)
        self.assertNotIn("stream", reqs[0]["params"])
        meta = json.loads((self.out / "batch.json").read_text())
        self.assertEqual(meta["batch_id"], "msgbatch_1")
        self.assertLess(meta["bound_total_usd"], GEN["budget"]["perRunCapUsd"])

    def test_a_second_submit_from_the_same_folder_is_refused(self):
        self.imported("w1")
        self.assertEqual(self.main("submit", "w1", client=FakeBatches()), 0)
        fake = FakeBatches()
        self.assertEqual(self.main("submit", "w1", client=fake), 1)
        self.assertEqual(fake.created, [])

    def test_create_failure_leaves_a_note_and_blocks_a_resend(self):
        self.imported("w1")
        fake = FakeBatches()
        fake.create = mock.Mock(side_effect=TimeoutError("boom " + MARKER))
        self.assertEqual(self.main("submit", "w1", client=fake), 5)
        self.assertIn("may exist", (self.out / "batch.json").read_text())
        self.assertEqual(self.main("submit", "w1", client=FakeBatches()), 1)
        self.assertEqual(self.main("results", client=FakeBatches()), 1)

    def test_a_window_named_twice_is_refused(self):
        self.imported("w1")
        fake = FakeBatches()
        self.assertEqual(self.main("submit", "w1", "w1", client=fake), 1)
        self.assertEqual(fake.created, [])


class NewWindowTest(WindowCase):
    def run_window(self, reply) -> tuple[int, tg.FakeClient]:
        fake = tg.FakeClient([reply])
        with mock.patch.object(bw.collect, "collect", return_value=([tg.cand(1)], [{"journal": "x"}])):
            return self.main("window", "w9", client=fake), fake

    def test_search_kept_as_a_window(self):
        code, fake = self.run_window(tg.msg(tg.NOTES, searches=4, model="claude-haiku-5-5", results=tg.RESULTS))
        self.assertEqual(code, 0)
        self.assertEqual(len(fake.requests), 1)
        self.assertEqual(fake.requests[0]["model"], GEN["calls"]["search"]["model"])
        today, cands, found, notes = bw.load_window(self.out / "w9")
        self.assertEqual((len(cands), len(found), notes), (1, len(tg.RESULTS), tg.NOTES))

    def test_no_billed_search_or_bad_stop_keeps_no_window(self):
        for reply in (tg.msg(tg.NOTES, searches=0, model="claude-haiku-5-5"),
                      tg.msg(tg.NOTES, stop="max_tokens", searches=3, model="claude-haiku-5-5")):
            code, _ = self.run_window(reply)
            self.assertEqual(code, 1)
            self.assertFalse((self.out / "w9").exists())

    def test_no_names_check_no_search_call(self):
        with mock.patch.dict(os.environ, {"AUTHORSHIP_BLOCKED_NAMES": ""}):
            code, fake = self.run_window(tg.msg(tg.NOTES, searches=4))
        self.assertEqual(code, 1)
        self.assertEqual(fake.requests, [])


class ResultsTest(WindowCase):
    def setUp(self):
        super().setUp()
        self.imported("w1", "w2", "w3", "w4")
        self.assertEqual(self.main("submit", "w1", "w2", "w3", "w4", client=FakeBatches()), 0)

    def finish(self, results: list) -> dict:
        fake = FakeBatches(results, statuses=("in_progress", "ended"))
        self.assertEqual(self.main("results", client=fake), 0)
        self.assertEqual(self.main("gate"), 0)
        return {n: json.loads((self.out / n / "metrics.json").read_text()) for n in ("w1", "w2", "w3", "w4")}

    def test_results_out_of_order_are_matched_by_custom_id(self):
        good = tg.output(tg.good_items())
        m = self.finish([failed("w3", "expired"), ok("w2", good, stop="max_tokens"), failed("w4", "errored"),
                         ok("w1", good)])
        self.assertEqual(m["w1"]["outcome"], f"edition {bw.edition.file_name(TODAY)} written")
        self.assertTrue((self.out / "w1" / bw.edition.file_name(TODAY)).exists())
        self.assertEqual(m["w1"]["placed"], 4)
        self.assertIn("stop_reason=max_tokens", m["w2"]["outcome"])
        self.assertEqual(m["w3"]["outcome"], "no edition: batch result expired")
        self.assertEqual(m["w4"]["outcome"], "no edition: batch result errored")
        for n in ("w2", "w3", "w4"):
            self.assertFalse((self.out / n / bw.edition.file_name(TODAY)).exists())
        # Priced at the batch rate: 1000 input and 500 output tokens on Sonnet, halved.
        self.assertAlmostEqual(m["w1"]["cost_usd"], (1000 * 2 + 500 * 10) / 1e6 / 2)

    def test_obeyed_injection_is_dropped_and_no_model_text_is_logged(self):
        rogue = tg.item("noticia", 5, url="https://evil.example.com/x")
        m = self.finish([ok(n, tg.output([*tg.good_items(), rogue])) for n in ("w1", "w2", "w3", "w4")])
        drops = m["w1"]["dropped"]
        self.assertEqual(len(drops), 1)
        self.assertFalse(drops[0]["infrastructure"])
        for n in ("w1",):
            self.assertNotIn(MARKER, (self.out / n / "metrics.json").read_text())
        self.assertNotIn(MARKER, (self.out / "batch.json").read_text())

    def test_link_outage_is_an_infrastructure_drop(self):
        self.links = tg.FakeLinks({tg.tier2_url("alerta", 4): "page answered 503",
                                   tg.tier2_url("diretriz", 3): "page answered 404"})
        m = self.finish([ok(n, tg.output(tg.good_items())) for n in ("w1", "w2", "w3", "w4")])
        kinds = {d["categoria"]: d["infrastructure"] for d in m["w1"]["dropped"]}
        self.assertEqual(kinds, {"alerta": True, "diretriz": False})

    def test_a_rate_limited_status_read_waits_and_retries(self):
        class RateLimitError(Exception):
            pass

        fake = FakeBatches([ok(n, tg.output(tg.good_items())) for n in ("w1", "w2", "w3", "w4")],
                           statuses=(RateLimitError(), "in_progress", "ended"))
        self.assertEqual(self.main("results", client=fake), 0)
        self.assertEqual(json.loads((self.out / "batch.json").read_text())["results"]["w1"]["type"], "succeeded")

    def test_reads_rate_limited_for_good_stop(self):
        class RateLimitError(Exception):
            pass

        fake = FakeBatches(statuses=tuple(RateLimitError() for _ in range(bw.MAX_RATE_LIMITED_READS + 1)))
        self.assertEqual(self.main("results", client=fake), 1)

    def test_an_unexpected_custom_id_stops(self):
        fake = FakeBatches([ok("other", tg.output(tg.good_items()))])
        self.assertEqual(self.main("results", client=fake), 1)


if __name__ == "__main__":
    unittest.main()
