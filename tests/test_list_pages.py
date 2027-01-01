"""PDL-220: a page that only lists other pages is not an item. Offline: the fake client and links of
tests/test_generate.py, and recorded addresses."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import authorship_check as ac  # noqa: E402
import gate as gt  # noqa: E402
import generate  # noqa: E402
import test_generate as tg  # noqa: E402
import validate_posts as vp  # noqa: E402

RECORDED = json.loads((ROOT / "tests/fixtures/list-pages.json").read_text(encoding="utf-8"))
NAMES = json.loads(gt.CONTENT_GATE.read_text(encoding="utf-8"))["listPages"]["names"]
# The item of the 2026-12-25 run (issue #217), which the search returned with this title.
FDA = "https://www.fda.gov/science-research/pediatrics/fda-pediatric-safety-communications"
FDA_TITLE = "FDA Pediatric Safety Communications"
# No recorded search returned it: it is the parent folder of ANVISA's news items.
ANVISA_NEWS = "https://www.gov.br/anvisa/pt-br/assuntos/noticias-anvisa"
SINGLE = "https://www.fda.gov/drugs/drug-safety-and-availability/fda-warns-about-one-product"


class ListPageRunTest(tg.RunCase):
    """A whole run: the item passes every other check, links included."""

    def run_with(self, url: str, articles: int = 2) -> tuple[int, dict]:
        alert = tg.item("alerta", 5, url=url, tituloOriginal=FDA_TITLE, fonte="FDA")
        items = [*(tg.item("artigo", n + 1) for n in range(articles)), tg.item("diretriz", 3), alert]
        search = tg.msg(tg.NOTES, searches=4, model="claude-haiku-5-5", results=[*tg.RESULTS, (url, FDA_TITLE)])
        code, _ = self.run_gen([search, tg.msg(tg.output(items))])
        return code, json.loads((self.out / "selection.json").read_text())[-1]

    def test_the_fda_page_is_dropped_and_named(self):
        code, row = self.run_with(FDA)
        self.assertEqual((code, row["dropped"], row["url"]), (0, "list page", FDA))
        self.assertNotIn(FDA, self.links.checked)
        self.assertNotIn(FDA, next(self.out.glob("*-resumo.md")).read_text())
        self.assertIn("list page", (self.out / "summary.md").read_text())

    def test_the_same_item_at_a_single_alerts_address_is_placed(self):
        code, row = self.run_with(SINGLE)
        self.assertEqual((code, row.get("dropped")), (0, None))
        self.assertIn("alerta slot", row["placed"])

    def test_a_drop_below_the_minimum_ends_with_no_edition(self):
        self.assertEqual(self.run_with(SINGLE, articles=1)[0], 0)  # three items: the control
        next(self.out.glob("*-resumo.md")).unlink()
        code, row = self.run_with(FDA, articles=1)
        self.assertEqual((code, row["dropped"]), (generate.EXIT_NO_EDITION, "list page"))
        self.assertEqual(list(self.out.glob("*-resumo.md")), [])


class ListPageAddressTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gate = gt.Gate.load(2027, rules=ac.load_rules(tg.NAMES_ENV))

    def is_list(self, url: str) -> bool:
        self.assertIsNone(vp.check_url(url, tg.SOURCES), url)  # a refused address never gets this far
        return self.gate.is_list_page(url, tg.SOURCES)

    def test_recorded_home_and_list_pages(self):
        for url in (*RECORDED["pages"], ANVISA_NEWS):
            with self.subTest(url=url):
                self.assertTrue(self.is_list(url))

    def test_every_name_on_the_list_has_an_address_here(self):
        ends = {vp.urlsplit(u).path.rstrip("/").rsplit("/", 1)[-1] for u in (*RECORDED["pages"], ANVISA_NEWS)}
        self.assertEqual(set(NAMES) - ends, set())

    def test_other_spellings_of_a_list_page(self):
        for url in (FDA + "/", FDA + "?utm_source=x", FDA + "#alerts", FDA.replace("fda-pediatric", "FDA-Pediatric"),
                    FDA.replace("safety-comm", "safety%2Dcomm"), "https://www.sbp.com.br//noticias//"):
            with self.subTest(url=url):
                self.assertTrue(self.is_list(url))

    def test_home_pages(self):
        for url in ("https://www.sbp.com.br", "https://sbp.com.br/", "https://www.who.int/en", "https://www.who.int/",
                    "https://www.paho.org/pt/", "https://www.gov.br/anvisa", "https://www.gov.br/saude/PT-BR/",
                    "https://www.sbp.com.br/#topo", "https://www.aap.org/en/"):
            with self.subTest(url=url):
                self.assertTrue(self.is_list(url))

    def test_published_items_are_kept(self):
        self.assertEqual(len(RECORDED["published"]), 15)
        for url in RECORDED["published"]:
            with self.subTest(url=url):
                self.assertFalse(self.is_list(url))

    def test_addresses_close_to_a_list_page_are_kept(self):
        for url in ("https://www.sbp.com.br/?acervo_download=1&nonce=393dd3a4e5&post_id=62424",
                    "https://www.sbp.com.br/?eID=cw_filedownload&file=1225",
                    ANVISA_NEWS + "/2026/anvisa-determina-recolhimento-de-tres-medicamentos",
                    FDA + "/one-alert",
                    "https://www.sbp.com.br/sbp-publica-documentos-cientificos",
                    "https://www.sbp.com.br/noticias-sobre-o-sarampo",
                    "https://www.aap.org/en/policy-statement-on-sleep",
                    "https://www.who.int/publications/i/item/9789240012345",
                    "https://www.fda.gov/media/194825/download"):
            with self.subTest(url=url):
                self.assertFalse(self.is_list(url))


class PromptTest(unittest.TestCase):
    def test_both_prompts_ask_for_the_items_own_page(self):
        for name, prompt in (("search", generate.search_prompt(tg.GEN)), ("write", generate.write_prompt(tg.GEN, tg.POSTS))):
            for rule in ("is one alert, guideline, document or news story, and its URL opens that item's own page or file",
                         "home page", "topic page", "several alerts, documents or news stories",
                         "One notice that covers several products is a single item"):
                with self.subTest(prompt=name, rule=rule):
                    self.assertIn(rule, prompt)
        self.assertIn("search for its own page; if you do not find it, leave the item out",
                      generate.search_prompt(tg.GEN))


if __name__ == "__main__":
    unittest.main()
