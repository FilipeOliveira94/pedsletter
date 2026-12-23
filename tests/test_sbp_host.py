"""PDL-152: a search result on the bare sbp.com.br, which has no DNS record, is published under
www.sbp.com.br. Offline: the fake client and links of tests/test_generate.py."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import test_generate as tg  # noqa: E402
import validate_posts as vp  # noqa: E402
import yaml  # noqa: E402

BARE = "https://sbp.com.br/sbp-cria-grupo-de-trabalho"
WWW = "https://www.sbp.com.br/sbp-cria-grupo-de-trabalho"
TITLE = "SBP cria grupo de trabalho"
FILE = "2026-11-30-resumo.md"


def download(host: str, nonce: str, post_id: int = 62424) -> str:
    return f"https://{host}/?acervo_download=1&nonce={nonce}&post_id={post_id}"


class DeadBareHost(tg.FakeLinks):
    """Answers as the live check does: the bare host has no address, every other link passes."""

    def check(self, it, candidate):
        self.checked.append(it["url"])
        bare = it["url"].lower().startswith(("https://sbp.com.br/", "https://sbp.com.br?"))
        return ("page answered URLError" if bare else None), None


class SbpHostTest(tg.RunCase):
    def setUp(self):
        super().setUp()
        self.links = DeadBareHost()

    def run_with(self, results: list[tuple[str, str]], *urls: str) -> tuple[list[dict], tg.FakeClient]:
        """The selection log of a run with three good items and one news item per URL, and the client."""
        items = [tg.item("artigo", 1), tg.item("artigo", 2), tg.item("alerta", 4)]
        items += [tg.item("noticia", 5, url=u, tituloOriginal=TITLE) for u in urls]
        search = tg.msg(tg.NOTES, searches=4, model="claude-haiku-5-5", results=[*tg.RESULTS, *results])
        code, fake = self.run_gen([search, tg.msg(tg.output(items))])
        self.assertEqual(code, 0)
        return json.loads((self.out / "selection.json").read_text())[3:], fake

    def edition(self) -> tuple[dict, str]:
        text = (self.out / FILE).read_text()
        return yaml.safe_load(vp.FRONTMATTER.match(text).group(1)), text

    def publish_earlier(self, url: str) -> None:
        (self.posts / "2026-11-28-resumo.md").write_text(
            "---\ntitulo: x\ndata: 2026-11-28\nresumo: y\nstatus: publicado\nartigos:\n"
            f"  - titulo: a\n    fonte: b\n    url: {url}\n    tipo: c\n    categoria: noticia\n"
            "    acesso: texto completo\n---\n")

    def test_result_and_item_in_either_form_are_published_under_www(self):
        for result, written in ((BARE, BARE), (BARE, WWW), (WWW, BARE), (WWW, WWW)):
            with self.subTest(result=result, written=written):
                self.links.checked.clear()
                (row,), _ = self.run_with([(result, TITLE)], written)
                self.assertNotIn("dropped", row)
                self.assertIn("noticia slot", row["placed"])
                self.assertEqual(row["url"], WWW)
                self.assertEqual(self.links.checked[-1], WWW)
                fm, text = self.edition()
                self.assertIn(WWW, [a["url"] for a in fm["artigos"]])
                self.assertIn(f"Fonte: <{WWW}>", text)
                self.assertNotIn("//sbp.com.br", text)
                self.assertEqual(vp.validate_post(FILE, fm, tg.POSTS, tg.SOURCES), [])

    def test_the_fake_link_check_fails_the_bare_host(self):
        # The positive control: without the rewrite, the item above would be dropped here.
        self.assertEqual(self.links.check({"url": BARE}, None), ("page answered URLError", None))

    def test_bare_url_outside_the_search_results_is_still_dropped(self):
        (row,), _ = self.run_with([(WWW + "-outra", TITLE)], BARE)
        self.assertEqual(row["dropped"], "grounding: URL not among this run's search results")

    def test_title_of_another_result_is_still_dropped(self):
        (row,), _ = self.run_with([(BARE, "Outro titulo")], BARE)
        self.assertEqual(row["dropped"], "grounding: tituloOriginal differs from the search result's title")

    def test_unrelated_host_is_still_refused_and_never_fetched(self):
        for url in ("https://evil.example/x", "https://sbp.com.br.evil.example/x", "https://evil-sbp.com.br/x"):
            with self.subTest(url=url):
                self.links.checked.clear()
                (row,), _ = self.run_with([(url, TITLE)], url)
                self.assertTrue(row["dropped"].startswith("url: host "), row)
                self.assertIn("is not an ADR-001 source", row["dropped"])
                self.assertNotIn(url, self.links.checked)

    def test_other_sources_keep_their_host(self):
        for url in ("https://who.int/news/x", "https://paho.org/x", "https://wwws.sbp.com.br/sbpciencia/x"):
            with self.subTest(url=url):
                (row,), _ = self.run_with([(url, TITLE)], url)
                self.assertEqual(row["url"], url)
                self.assertEqual(self.links.checked[-1], url)

    def test_page_published_under_www_counts_as_used(self):
        self.publish_earlier(WWW + "/")
        (row,), _ = self.run_with([(BARE, TITLE)], BARE)
        self.assertEqual(row["dropped"], "used by an earlier edition")

    def test_document_download_is_published_under_www(self):
        (row,), _ = self.run_with([(download("sbp.com.br", "aaa"), TITLE)], download("sbp.com.br", "aaa"))
        self.assertEqual(row["url"], download("www.sbp.com.br", "aaa"))
        self.assertIn(f"Fonte: <{download('www.sbp.com.br', 'aaa')}>", self.edition()[1])

    def test_document_with_another_nonce_is_a_repeat(self):
        urls = [download("sbp.com.br", "aaa"), download("sbp.com.br", "bbb"), download("sbp.com.br", "ccc", 64192)]
        rows, _ = self.run_with([(u, TITLE) for u in urls], *urls)
        self.assertEqual([r.get("dropped") for r in rows], [None, "duplicate in this run", None])

        self.publish_earlier(download("www.sbp.com.br", "zzz"))
        rows, _ = self.run_with([(u, TITLE) for u in urls], urls[0], urls[2])
        self.assertEqual([r.get("dropped") for r in rows], ["used by an earlier edition", None])

    def test_requests_and_the_saved_results_keep_what_the_search_returned(self):
        _, fake = self.run_with([(BARE, TITLE)], BARE)
        self.assertIn("sbp.com.br", fake.requests[0]["tools"][0]["allowed_domains"])
        self.assertNotIn("www.sbp.com.br", fake.requests[0]["tools"][0]["allowed_domains"])
        sent = fake.requests[1]["messages"][0]["content"]
        self.assertIn(BARE, sent)
        self.assertNotIn(WWW, sent)
        saved = [r["url"] for r in json.loads((self.out / "search_results.json").read_text())]
        self.assertIn(BARE, saved)
        self.assertNotIn(WWW, saved)


if __name__ == "__main__":
    unittest.main()
