"""PDL-174: the edition's title and summary describe only the published items. Offline."""

from __future__ import annotations

import copy
import datetime as dt
import json
import os
import sys
import unittest
from itertools import combinations
from pathlib import Path
from unittest import mock

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "pipeline"), str(ROOT / "scripts"), str(ROOT / "tests")]

import check_content  # noqa: E402
import edition  # noqa: E402
import gate as gt  # noqa: E402
import generate  # noqa: E402
import test_generate as tg  # noqa: E402
import validate_posts as vp  # noqa: E402

FIXTURES = ROOT / "tests/fixtures/opening"
CASE = json.loads((FIXTURES / "2026-12-21.json").read_text(encoding="utf-8"))
# The file the code before PDL-174 wrote for CASE with no item dropped, without its `tags` (PDL-180).
GOLDEN = FIXTURES / "2026-12-21-all-placed.txt"
DAY = dt.date.fromisoformat(CASE["today"])
MYCOPLASMA = CASE["dropped"]
DEAD = "DOI not registered at doi.org (answered 404)"


def reply(artigos: list[dict], **opening) -> str:
    # Only the fields the schema has. The case has no `assuntos`: a missing one never drops an item (PDL-180).
    items = [{k: v for k, v in a.items() if k in (*edition.ITEM_FIELDS, "assuntos")} for a in artigos]
    return json.dumps({**CASE["opening"], **opening, "artigos": items}, ensure_ascii=False)


def items(**by_rank) -> list[dict]:
    """The case's six items; `r5={"tema": "x"}` changes the fifth."""
    out = copy.deepcopy(CASE["artigos"])
    for k, change in by_rank.items():
        out[int(k[1:]) - 1].update(change)
    return out


class Built:
    def __init__(self, artigos: list[dict], fail: dict | None = None, used: set[str] | None = None,
                 found: list[dict] | None = None, **opening):
        with mock.patch.dict(os.environ, tg.NAMES_ENV):
            gate = gt.Gate.load(DAY.year + 1)
        self.md, self.log = edition.build(reply(artigos, **opening), CASE["candidates"], tg.SOURCES, tg.POSTS, tg.GEN,
                                          used or set(), DAY, gate, found or [], tg.FakeLinks(fail))
        self.fm = yaml.safe_load(vp.FRONTMATTER.match(self.md).group(1))
        self.titulo, self.resumo = self.fm["titulo"], self.fm["resumo"]
        self.lead = self.md.split("---\n", 2)[2].strip().split("\n")[0]  # the body's first paragraph
        self.urls = [a["url"] for a in self.fm["artigos"]]


class DroppedItemTest(unittest.TestCase):
    def test_2026_12_21_opening_does_not_describe_the_dropped_item(self):
        b = Built(items(), fail={MYCOPLASMA: DEAD})
        self.assertEqual(b.log[4]["dropped"], f"link: {DEAD}")  # the drop fired
        self.assertEqual(len(b.urls), 5)
        for text in (b.titulo, b.resumo, b.lead):
            self.assertNotRegex(text, r"(?i)\bseis\b")
            self.assertNotRegex(text, r"(?i)mycoplasma|pneumonia")

    def test_2026_12_21_rebuilt_text(self):
        b = Built(items(), fail={MYCOPLASMA: DEAD})
        self.assertEqual(b.titulo, "Pediatria em foco: endotipos de asma na emergência, normotermia em recém-nascidos "
                                   "de muito baixo peso e saúde cerebral de prematuros extremos")
        self.assertEqual(b.resumo, "Edição com artigos sobre endotipos de asma na emergência, normotermia em "
                                   "recém-nascidos de muito baixo peso, saúde cerebral de prematuros extremos, "
                                   "terapia tripla na fibrose cística e micronutrientes na gestação.")
        self.assertEqual(b.lead, b.resumo)

    def test_no_drop_is_written_as_before(self):
        self.assertEqual(Built(items()).md, GOLDEN.read_text(encoding="utf-8"))

    def test_every_set_of_dropped_items_leaves_only_the_published_topics(self):
        temas = {a["url"]: a["tema"] for a in CASE["artigos"]}
        cases = [c for n in (1, 2, 3) for c in combinations(temas, n)]
        self.assertEqual(len(cases), 41)
        for gone in cases:
            with self.subTest(gone=gone):
                b = Built(items(), fail={u: DEAD for u in gone})
                self.assertEqual({r["url"] for r in b.log if "dropped" in r}, set(gone))
                for url, tema in temas.items():
                    self.assertEqual(tema in b.resumo, url not in gone)
                    if url in gone:
                        self.assertNotIn(tema, b.titulo)
                self.assertNotIn("seis", b.titulo + b.resumo)

    def test_every_drop_reason_rebuilds_the_opening(self):
        cases = {
            "schema: empty resultado": dict(change={"resultado": " "}),
            "not a collected candidate": dict(change={"candidato": "1"}),
            "grounding: ": dict(change={"tituloOriginal": "Other"}),
            "content: ": dict(change={"resultado": "Foram 987 casos."}),
            "duplicate in this run": dict(change={k: CASE["artigos"][0][k] for k in ("candidato", "tituloOriginal")}),
            "used by an earlier edition": dict(used=vp.url_keys(MYCOPLASMA)),
            "link: ": dict(fail={MYCOPLASMA: DEAD}),
            "url: ": dict(change={"categoria": "noticia", "url": "https://evil.example/x", "publicadoEm": "2026-12-20"}),
        }
        for reason, how in cases.items():
            with self.subTest(reason=reason):
                b = Built(items(r5=how.pop("change", {})), **how)
                self.assertTrue(b.log[4]["dropped"].startswith(reason), b.log[4])
                self.assertNotIn("Mycoplasma", b.titulo + b.resumo)
                self.assertNotIn("seis", b.resumo)

    def test_out_of_window_items_rebuild_the_opening(self):
        url = "https://www.who.int/news/item/x"
        for when, reason in (("2026-12-01", "20 days old, outside the 7-day window"), ("", "no publication date")):
            with self.subTest(reason=reason):
                b = Built(items(r5={"categoria": "noticia", "url": url, "tituloOriginal": "X", "candidato": "",
                                    "publicadoEm": when, "tema": "tema fora"}), found=[{"url": url, "title": "X"}])
                self.assertEqual(b.log[4]["dropped"], reason)
                self.assertNotIn("tema fora", b.resumo)
                self.assertNotIn("Mycoplasma", b.resumo)

    def test_below_the_minimum_there_is_still_no_edition(self):
        with self.assertRaises(edition.InvalidEdition):
            Built(items(), fail={a["url"]: DEAD for a in CASE["artigos"][:4]})


class LeftOutItemTest(tg.RunCase):
    """The 2026-12-18 case: nothing dropped, one item over the edition's limit. Filipe, 2026-12-23."""

    def ranked(self, n: int) -> list[dict]:
        self.cands = [tg.cand(i) for i in range(1, 7)]
        self.cfile.write_text(json.dumps({"today": tg.TODAY.isoformat(), "candidates": self.cands}))
        ranked = [tg.item("artigo", i, tema=f"assunto {'abcdef'[i - 1]}") for i in range(1, 5)] + [
            tg.item("diretriz", 1, tema="vigilância do neurodesenvolvimento"),
            tg.item("alerta", 1, tema="vírus respiratórios"),
            tg.item("artigo", 5, tema="asma")]
        return ranked[:n]

    def edition(self, artigos: list[dict]) -> tuple[dict, list[dict], dict]:
        code, _ = self.run_gen([self.search_ok(), tg.msg(tg.output(artigos))])
        self.assertEqual(code, 0)
        md = (self.out / "2026-11-30-resumo.md").read_text()
        return (yaml.safe_load(vp.FRONTMATTER.match(md).group(1)), json.loads((self.out / "selection.json").read_text()),
                json.loads((self.out / "metrics.json").read_text()))

    def test_item_over_the_limit_is_not_in_the_opening(self):
        fm, log, metrics = self.edition(self.ranked(7))
        self.assertFalse(any("dropped" in r for r in log))
        self.assertTrue(log[6]["placed"].startswith("not placed"))
        self.assertEqual(fm["resumo"], "Edição com artigos sobre assunto a, assunto b, assunto c e assunto d; diretriz "
                                       "sobre vigilância do neurodesenvolvimento; alerta sobre vírus respiratórios.")
        self.assertEqual(fm["titulo"], "Pediatria em foco: assunto a, assunto b e assunto c")
        self.assertTrue(metrics["opening_rebuilt"])
        self.assertIn("| Title and summary | rebuilt by the script from the published items |",
                      (self.out / "summary.md").read_text())

    def test_every_item_placed_keeps_the_model_opening(self):
        fm, _, metrics = self.edition(self.ranked(6))
        self.assertEqual((fm["titulo"], fm["resumo"]), (f"Edição {tg.MARKER}", f"Resumo {tg.MARKER}."))
        self.assertFalse(metrics["opening_rebuilt"])
        self.assertIn("| Title and summary | written by the model |", (self.out / "summary.md").read_text())

    def test_rebuilt_edition_passes_the_pr_checks(self):
        self.edition(self.ranked(7))
        path = self.out / "2026-11-30-resumo.md"
        fm = yaml.safe_load(vp.FRONTMATTER.match(path.read_text()).group(1))
        self.assertEqual(vp.validate_post(path.name, fm, tg.POSTS, tg.SOURCES), [])
        self.assertEqual(check_content.check_edition(path.name, path.read_text(), None)[0], [])

    def test_logs_and_reports_carry_no_topic(self):
        artigos = self.ranked(7)
        artigos[0]["tema"] = f"{tg.MARKER} com 7 casos"
        artigos[1]["tema"] = f"{tg.MARKER} bom"
        fm, log, _ = self.edition(artigos)
        self.assertIn(f"{tg.MARKER} bom", fm["resumo"])
        self.assertEqual(log[0]["tema"], "not used: a number")
        for name in ("metrics.json", "summary.md", "pr-body.md", "selection.json"):
            self.assertNotIn(tg.MARKER, (self.out / name).read_text(), name)
        self.assertIn("- rank 1: not used: a number", (self.out / "summary.md").read_text())


class BadTopicTest(unittest.TestCase):
    BAD = {
        "empty": ("", " . ", "\n"),
        "over 80 characters": ("a" * 81,),
        "a link": ("asma em https://evil.example", "asma www.evil.example", "asma a@evil.example"),
        "a number": ("2 ensaios de asma", "asma em 12 crianças", "asma aos 5 anos", "risco de 0,45", "risco de .45",
                     "amoxicilina 50 mg/kg/dia", "vitamina D 400 UI"),  # a dose always has a number
        "a count": ("três coortes de asma", "seis estudos recentes", "três novos ensaios", "dois artigos",
                    "Duas grandes e novas revisões", "dez itens", "cinco notícias", "doze diretrizes", "dois documentos sobre sono",
                    "duas recomendações sobre sono", "três meta-análises de asma", "sete relatos de anafilaxia",
                    "vinte estudos de asma", "quinze ensaios de asma", "vários estudos de asma"),
        "raw HTML": ("asma <b>grave</b>", "asma <!-- x"),
        "Cyrillic letter": ("аsma grave",),
        "names check": ("asma por Fulano Ficticio",),
    }

    def test_bad_topic_leaves_only_the_item_out_of_the_opening(self):
        for why, temas in self.BAD.items():
            for tema in temas:
                with self.subTest(tema=tema):
                    b = Built(items(r1={"tema": tema}), fail={MYCOPLASMA: DEAD})
                    self.assertEqual(len(b.urls), 5)  # the item still publishes
                    self.assertIn(CASE["artigos"][0]["url"], b.urls)
                    self.assertTrue(b.log[0]["tema"].startswith(f"not used: {why}"), b.log[0]["tema"])
                    self.assertTrue(b.resumo.startswith("Edição com artigos sobre normotermia em "), b.resumo)
                    if tema.strip(" .\n"):
                        self.assertNotIn(tema, b.titulo + b.resumo)
                        self.assertNotIn(tema, json.dumps(b.log, ensure_ascii=False))

    def test_every_count_word_and_noun_is_read_as_a_count(self):
        numbers = ("dois duas três quatro cinco seis sete oito nove dez onze doze treze quatorze catorze quinze dezesseis "
                   "dezessete dezoito dezenove vinte trinta dezenas vários várias").split()
        nouns = ("estudos artigos ensaios coortes metanálises meta-análises metaanálises revisões relatos itens documentos "
                 "recomendações diretrizes alertas notícias trabalhos pesquisas publicações").split()
        for number in numbers:
            for noun in nouns:
                for text in (f"{number} {noun} de asma", f"{number} novos {noun}".capitalize()):
                    self.assertTrue(edition.TOPIC_COUNT.search(text), text)

    def test_good_topics_are_kept(self):
        for tema in ("sequelas da COVID-19", "vigilância do H5N1", "desenvolvimento aos dois anos", "uso de IL-6 na sepse",
                     "alergia à proteína do leite de vaca", "segunda dose da vacina contra HPV"):
            with self.subTest(tema=tema):
                b = Built(items(r1={"tema": tema}), fail={MYCOPLASMA: DEAD})
                self.assertNotIn("tema", b.log[0])
                self.assertIn(tema, b.resumo)

    def test_final_full_stop_and_line_breaks_are_cleaned(self):
        b = Built(items(r1={"tema": "asma\n  grave."}), fail={MYCOPLASMA: DEAD})
        self.assertTrue(b.resumo.startswith("Edição com artigos sobre asma grave, normotermia"), b.resumo)

    def test_repeated_topic_appears_once(self):
        b = Built(items(r1={"tema": "asma"}, r2={"tema": "Asma"}), fail={MYCOPLASMA: DEAD})
        self.assertEqual(b.resumo.lower().count("asma"), 1)

    def test_long_topics_leave_fewer_in_the_title(self):
        """Topic lengths of the measured write calls (2026-12-23): three gave titles of 180 to 210 characters."""
        for size, in_title in ((40, 3), (60, 2), (80, 1)):
            with self.subTest(size=size):
                temas = [c * size for c in "abcd"]
                b = Built(items(**{f"r{i + 1}": {"tema": t} for i, t in enumerate(temas)}), fail={MYCOPLASMA: DEAD})
                self.assertEqual([t in b.titulo for t in temas], [n < in_title for n in range(4)])
                self.assertTrue(all(t in b.resumo for t in temas))
                self.assertLessEqual(len(b.titulo), 150)

    def test_no_usable_topic_names_the_categories_only(self):
        bad = {f"r{i}": {"tema": "7 casos"} for i in range(1, 7)}
        b = Built(items(**bad), fail={MYCOPLASMA: DEAD})
        self.assertEqual((b.titulo, b.resumo), ("Pediatria em foco: artigos", "Edição com artigos."))

    def test_bad_topic_does_not_matter_when_the_model_opening_is_used(self):
        b = Built(items(r1={"tema": "7 casos"}))
        self.assertEqual(b.md, GOLDEN.read_text(encoding="utf-8"))
        self.assertNotIn("tema", b.log[0])

    def test_label_counts_the_published_items_not_the_topics(self):
        with mock.patch.dict(os.environ, tg.NAMES_ENV):
            gate = gt.Gate.load(DAY.year + 1)
        for second in ("2 casos", "Asma"):
            opening, _ = edition.rebuild_opening([{"categoria": "artigo", "tema": t} for t in ("asma", second)], gate)
            self.assertEqual(opening["resumo"], "Edição com artigos sobre asma.")

    def test_mixed_categories_with_no_usable_topic(self):
        placed = [{"categoria": c, "tema": t} for c, t in (("artigo", "asma"), ("alerta", ""), ("alerta", ""), ("noticia", ""))]
        with mock.patch.dict(os.environ, tg.NAMES_ENV):
            gate = gt.Gate.load(DAY.year + 1)
        opening, notes = edition.rebuild_opening(placed, gate)
        self.assertEqual(opening["resumo"], "Edição com artigo sobre asma; alertas; notícia.")
        self.assertEqual(sorted(notes), [1, 2, 3])
        opening, _ = edition.rebuild_opening([dict(p, tema="") for p in placed], gate)
        self.assertEqual(opening, {"titulo": "Pediatria em foco: artigo, alertas e notícia",
                                   "resumo": "Edição com artigo, alertas e notícia."})


class PromptTest(unittest.TestCase):
    def test_write_prompt_asks_for_a_topic_per_item(self):
        p = generate.write_prompt(tg.GEN, tg.POSTS)
        for rule in ('"tema"', "two to eight words", "no comma", "no number", "no dose"):
            self.assertIn(rule, p)

    def test_topic_subjects_brasil_and_question_are_the_last_fields_the_model_writes_for_an_item(self):
        """After the article's text, so it cannot steer it (PDL-155 is still being measured)."""
        props = edition.schema(tg.POSTS, ["apenas resumo"])["properties"]["artigos"]["items"]["properties"]
        self.assertEqual(list(props)[-4:], ["tema", "assuntos", "brasil", "pergunta"])


if __name__ == "__main__":
    unittest.main()
