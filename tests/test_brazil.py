"""PDL-154: the "Brasil" flag of a study, its check by the script and the limit per edition. Offline."""

from __future__ import annotations

import contextlib
import io
import json
import re
import sys
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "pipeline"), str(ROOT / "scripts"), str(ROOT / "tests")]

import edition  # noqa: E402
import generate  # noqa: E402
import test_generate as tg  # noqa: E402
import validate_posts as vp  # noqa: E402

SECRET = "TEXTO-DO-MODELO"  # any raw value from the reply that must not reach a file or a report
UNCONFIRMED = "no tag: neither the authors nor the abstract place the study in Brazil"
NOT_A_STUDY = "no tag: only an artigo item can have it"
NOT_BOOLEAN = "no tag: the flag is not true or false"
OVER = "not placed: over the limit of 2 studies done in Brazil"


class RequestTest(unittest.TestCase):
    def test_schema_and_prompt_ask_for_the_flag(self):
        req = generate.build_write_request(tg.GEN, tg.POSTS, [tg.cand(1)], tg.NOTES, tg.TODAY, [])
        items = req["output_config"]["format"]["schema"]["properties"]["artigos"]["items"]
        self.assertEqual(items["properties"]["brasil"], {"type": "boolean"})
        self.assertIn("brasil", items["required"])
        self.assertIn('"brasil": true when', req["system"])
        self.assertIn('"autoresBrasil"', req["system"])
        self.assertIn("The script places at most 2 studies done in Brazil: rank at most 3", req["system"])
        self.assertIn("only when Brazil is its main subject", req["system"])
        self.assertIn("Never rank a study for its country alone", req["system"])
        self.assertEqual(tg.GEN["edition"]["maxBrasil"], 2)

    def test_the_request_carries_only_a_boolean_about_the_authors(self):
        cands = [dict(tg.cand(1), autoresBrasil=True), dict(tg.cand(2), autoresBrasil=False), tg.cand(3),
                 dict(tg.cand(4), autoresBrasil=SECRET, autores=SECRET, afiliacoes=[SECRET])]
        user = generate.build_write_request(tg.GEN, tg.POSTS, cands, tg.NOTES, tg.TODAY, [])["messages"][0]["content"]
        payload = json.loads(re.search(r"<candidates>\n(.*?)\n</candidates>", user, re.S).group(1))
        # A candidate recorded before the key existed counts as false, and so does any other value.
        self.assertEqual([c["autoresBrasil"] for c in payload], [True, False, False, False])
        for c in payload:
            self.assertEqual(set(c), {"pmid", "journal", "title", "date", "url", "abstract", "autoresBrasil"})
        self.assertNotIn(SECRET, user)


class FlagTest(tg.RunCase):
    def publish(self, candidate: dict | None = None, drop: bool = False, categoria: str = "artigo",
                **kw) -> tuple[dict, dict, str]:
        """(the first item in the file, metrics, the run report) of a run whose first ranked item has `kw`."""
        cands = [dict(self.cands[0], **(candidate or {})), *self.cands[1:]]
        self.cfile.write_text(json.dumps({"today": tg.TODAY.isoformat(), "candidates": cands}))
        first = tg.item(categoria, 1, **kw)
        if drop:
            del first["brasil"]
        rest = [it for it in tg.good_items() if it["candidato"] != first["candidato"] or not first["candidato"]]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code, _ = self.run_gen([self.search_ok(), tg.msg(tg.output([first] + rest))])
        self.assertEqual(code, 0)
        md = (self.out / "2026-11-30-resumo.md").read_text()
        fm = yaml.safe_load(vp.FRONTMATTER.match(md).group(1))
        self.assertEqual(vp.validate_post("2026-11-30-resumo.md", fm, tg.POSTS, tg.SOURCES), [])
        metrics = json.loads((self.out / "metrics.json").read_text())
        self.assertEqual(metrics["dropped"], [])  # the flag never costs an item
        self.assertEqual(metrics["placed"], len(rest) + 1)
        reports = buf.getvalue() + "".join(
            (self.out / n).read_text() for n in ("metrics.json", "summary.md", "pr-body.md", "selection.json"))
        self.assertNotIn(SECRET.casefold(), (md + reports).casefold())
        mine = [a for a in fm["artigos"] if a["url"] == first["url"]]
        self.assertEqual(len(mine), 1)
        self.assertEqual([a for a in fm["artigos"] if "brasil" in a and a is not mine[0]], [])
        return mine[0], metrics, (self.out / "summary.md").read_text()

    def test_a_confirmed_flag_reaches_the_file(self):
        for why, candidate in {
            "authors": {"autoresBrasil": True},
            "title": {"title": "Title 1", "abstract": "Children in Brazil were followed."},
            "Brazilian": {"abstract": "A Brazilian cohort of 12 children."},
            "Portuguese": {"abstract": "Estudo brasileiro com 12 crianças no Brasil."},
            "capitals": {"abstract": "BRAZIL: 12 children."},
        }.items():
            with self.subTest(why):
                item, metrics, summary = self.publish(candidate, brasil=True)
                self.assertIs(item["brasil"], True)
                self.assertEqual((metrics["brazil_placed"], metrics["brazil_notes"]), (1, []))
                self.assertIn("| Items tagged Brasil | 1 |", summary)
                self.assertNotIn("Brasil:", summary)

    def test_the_title_alone_confirms_the_flag(self):
        title = "Screen time in Brazil"
        item, _, _ = self.publish({"title": title, "abstract": "12 children."}, brasil=True, tituloOriginal=title)
        self.assertIs(item["brasil"], True)

    def test_an_unflagged_item_has_no_field(self):
        for candidate in ({}, {"autoresBrasil": True, "abstract": "Children in Brazil."}):
            with self.subTest(candidate=candidate):
                item, metrics, summary = self.publish(candidate, brasil=False)
                self.assertNotIn("brasil", item)
                self.assertEqual((metrics["brazil_placed"], metrics["brazil_notes"]), (0, []))
                self.assertIn("| Items tagged Brasil | 0 |", summary)

    def test_a_flag_with_no_evidence_is_left_out_and_noted(self):
        for candidate in ({}, {"autoresBrasil": False}, {"autoresBrasil": "true"}, {"autoresBrasil": 1},
                          {"abstract": "Brazilin, a dye from brazilwood."},
                          {"abstract": "Allergy to Brazil nut, brazil-nuts and Brazil  nuts."}):
            with self.subTest(candidate=candidate):
                item, metrics, summary = self.publish(candidate, brasil=True)
                self.assertNotIn("brasil", item)
                self.assertEqual(metrics["brazil_notes"], [{"rank": 1, "note": UNCONFIRMED}])
                self.assertIn(f"Brasil:\n- rank 1: {UNCONFIRMED}\n", summary)

    def test_a_flag_outside_an_article_is_left_out_and_noted(self):
        item, metrics, _ = self.publish(categoria="diretriz", brasil=True)
        self.assertNotIn("brasil", item)
        self.assertEqual(metrics["brazil_notes"], [{"rank": 1, "note": NOT_A_STUDY}])

    def test_any_other_value_is_left_out_and_noted(self):
        for value in ("true", SECRET, 1, 0, None, [True], {"x": SECRET}):
            with self.subTest(value=value):
                item, metrics, _ = self.publish({"autoresBrasil": True}, brasil=value)
                self.assertNotIn("brasil", item)
                self.assertEqual(metrics["brazil_notes"], [{"rank": 1, "note": NOT_BOOLEAN}])
        item, metrics, _ = self.publish({"autoresBrasil": True}, drop=True)
        self.assertNotIn("brasil", item)
        self.assertEqual(metrics["brazil_notes"], [{"rank": 1, "note": NOT_BOOLEAN}])

    def test_extra_candidates_without_the_key_still_run(self):
        extra = self.dir / "extra.json"
        extra.write_text(json.dumps({"candidates": [dict(tg.cand(7), abstract="Newborns in Brazil.")]}))
        items = [tg.item("artigo", 7, brasil=True), tg.item("artigo", 1, brasil=True), *tg.good_items()[2:]]
        code, _ = self.run_gen([self.search_ok(), tg.msg(tg.output(items))], "--extra-candidates", str(extra))
        self.assertEqual(code, 0)
        metrics = json.loads((self.out / "metrics.json").read_text())
        self.assertEqual((metrics["brazil_placed"], metrics["brazil_notes"]), (1, [{"rank": 2, "note": UNCONFIRMED}]))


class LimitRunTest(tg.RunCase):
    def test_the_third_study_is_left_out_and_the_report_says_so(self):
        self.cands = [dict(tg.cand(n), autoresBrasil=True) for n in (1, 2, 3)] + [tg.cand(5)]
        self.cfile.write_text(json.dumps({"today": tg.TODAY.isoformat(), "candidates": self.cands}))
        ranked = [tg.item("artigo", n, brasil=True) for n in (1, 2, 3)] + [tg.item("artigo", 5), tg.item("alerta", 4)]
        code, _ = self.run_gen([self.search_ok(), tg.msg(tg.output(ranked))])
        self.assertEqual(code, 0)
        md = (self.out / "2026-11-30-resumo.md").read_text()
        fm = yaml.safe_load(vp.FRONTMATTER.match(md).group(1))
        self.assertEqual([a["url"][-1] for a in fm["artigos"]], ["1", "2", "5", "4"])
        self.assertEqual([a.get("brasil") for a in fm["artigos"]], [True, True, None, None])
        metrics = json.loads((self.out / "metrics.json").read_text())
        self.assertEqual((metrics["brazil_placed"], metrics["brazil_notes"]), (2, [{"rank": 3, "note": OVER}]))
        self.assertIn(f"Brasil:\n- rank 3: {OVER}\n", (self.out / "summary.md").read_text())
        self.assertTrue(metrics["opening_rebuilt"])  # the model's title may name the study left out

    def test_a_run_with_no_edition_tags_nothing(self):
        self.cands = [dict(tg.cand(1), autoresBrasil=True)]
        self.cfile.write_text(json.dumps({"today": tg.TODAY.isoformat(), "candidates": self.cands}))
        code, _ = self.run_gen([self.search_ok(), tg.msg(tg.output([tg.item("artigo", 1, brasil=True)]))])
        self.assertNotEqual(code, 0)
        metrics = json.loads((self.out / "metrics.json").read_text())
        self.assertEqual((metrics["placed"], metrics["brazil_placed"]), (0, 0))


class SelectTest(unittest.TestCase):
    """The limit in `edition.select`; n is the rank."""

    def select(self, ranked: list[tuple[str, int, bool]], **ed) -> tuple[list[int], list[str]]:
        ed = {**tg.GEN["edition"], **ed}
        log = [{"rank": i + 1} for i in range(len(ranked))]
        elig = [(i, {"categoria": c, "n": i + 1, "brasil": br}, age) for i, (c, age, br) in enumerate(ranked)]
        items = edition.select(elig, ed["slots"], ed["maxItems"], tg.POSTS["categorias"], log, ed["maxBrasil"], ed["minItems"])
        return [it["n"] for it in items], [r["placed"] for r in log]

    def test_slot_pass_skips_the_third_and_its_slot_goes_to_the_next(self):
        got, log = self.select([("artigo", 5, True), ("artigo", 6, True), ("artigo", 60, True), ("artigo", 61, False)])
        self.assertEqual(got, [1, 2, 4])
        self.assertEqual((log[2], log[3]), (OVER, "artigo slot, 90 days"))

    def test_free_places_skip_the_third_too(self):
        got, log = self.select([("artigo", 5, True), ("artigo", 6, False), ("artigo", 7, False), ("artigo", 8, True),
                                ("artigo", 9, True), ("artigo", 10, False)])
        self.assertEqual(got, [1, 2, 3, 4, 6])
        self.assertEqual((log[3], log[4], log[5]), ("free place", OVER, "free place"))

    def test_an_item_not_placed_does_not_use_the_limit(self):
        # Rank 7 finds the edition full: it is left out for that, not for the limit.
        got, log = self.select([("artigo", 5, False)] * 6 + [("artigo", 5, True)])
        self.assertEqual(got, [1, 2, 3, 4, 5, 6])
        self.assertEqual(log[6], "not placed: edition full or category over its cap")
        # Ranks 1 and 2 are over the article slots of this config, so rank 3 to 5 of other categories go first.
        slots = [{"categoria": "artigo", "days": 3, "max": 1}, {"categoria": "alerta", "days": 30, "max": 2}]
        got, log = self.select([("artigo", 9, True), ("artigo", 2, True), ("alerta", 2, False), ("alerta", 2, False),
                                ("artigo", 2, True)], slots=slots, maxItems=3)
        self.assertEqual(got, [2, 3, 4])
        self.assertEqual(log[4], "not placed: edition full or category over its cap")

    def test_the_limit_gives_way_at_the_minimum(self):
        got, log = self.select([("artigo", 5, True)] * 4)
        self.assertEqual(got, [1, 2, 3])
        self.assertEqual(log[2], "over the limit of 2 studies done in Brazil, to reach the 3-item minimum")
        self.assertEqual(log[3], OVER)
        got, _ = self.select([("artigo", 5, True)] * 3 + [("alerta", 5, False)])
        self.assertEqual(got, [1, 2, 4])

    def test_the_edition_of_2026_12_21_keeps_its_items(self):
        """Ranks 2 and 4 were done in Brazil; the review on low- and middle-income countries has no flag."""
        got, log = self.select([("artigo", 20, False), ("artigo", 20, True), ("artigo", 20, False), ("artigo", 20, True),
                                ("artigo", 20, False), ("artigo", 20, False)])
        self.assertEqual(got, [1, 2, 3, 4, 5, 6])
        self.assertFalse([p for p in log if p.startswith("not placed")])

    def test_items_without_the_key_are_not_limited(self):
        log = [{"rank": i + 1} for i in range(4)]
        elig = [(i, {"categoria": "artigo"}, 5) for i in range(4)]
        ed = tg.GEN["edition"]
        self.assertEqual(len(edition.select(elig, ed["slots"], 6, tg.POSTS["categorias"], log, 2, 3)), 4)


if __name__ == "__main__":
    unittest.main()
