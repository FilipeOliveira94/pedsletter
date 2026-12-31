"""PDL-180: item subjects come from the fixed list in src/config/posts.json. Offline."""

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

LIST = tg.POSTS["assuntos"]
IDS = [a["id"] for a in LIST]
SECRET = "TEXTO-DO-MODELO"  # any raw value from the reply that must not reach a file or a report


class ListTest(unittest.TestCase):
    def test_the_list_is_well_formed(self):
        self.assertTrue(30 <= len(LIST) <= 40, len(LIST))
        self.assertEqual(tg.POSTS["maxAssuntos"], 3)
        self.assertEqual(IDS, sorted(set(IDS)))
        names = [a["nome"] for a in LIST]
        self.assertEqual(len({n.casefold() for n in names}), len(names))
        for a in LIST:
            self.assertLessEqual(set(a), {"id", "nome", "nota"})
            self.assertRegex(a["id"], r"^[a-z]+(-[a-z]+)*$")  # an address name (PDL-181)
            self.assertTrue(all(v.strip() == v and v for v in a.values()), a)

    def test_brasil_is_not_a_subject(self):
        """Where a study comes from is PDL-154's own mark, not one of the three subjects (Filipe, 2026-12-23)."""
        self.assertFalse([a for a in LIST if "brasil" in " ".join(a.values()).casefold()])


class RequestTest(unittest.TestCase):
    def test_schema_and_prompt_carry_the_list_and_no_tags(self):
        req = generate.build_write_request(tg.GEN, tg.POSTS, [tg.cand(1)], tg.NOTES, tg.TODAY, [])
        schema = req["output_config"]["format"]["schema"]
        field = schema["properties"]["artigos"]["items"]["properties"]["assuntos"]
        # maxItems is refused by the API's structured outputs, so the script enforces the limit.
        self.assertEqual(field, {"type": "array", "items": {"type": "string", "enum": IDS}})
        self.assertNotIn("tags", schema["properties"])
        prompt = req["system"]
        self.assertNotRegex(prompt, r"\btags?\b")
        self.assertEqual(re.findall(r"^  - ([a-z-]+): ", prompt, re.M), IDS)
        for a in LIST:
            self.assertIn(f"  - {a['id']}: {a['nome']}" + (f" ({a['nota']})" if "nota" in a else "") + "\n", prompt + "\n")
        self.assertIn('"assuntos": one to 3 subjects', prompt)


class RunTest(tg.RunCase):
    def publish(self, assuntos: object = None, **kw) -> tuple[dict, dict, str]:
        """(first item in the file, metrics, every other text the run wrote)."""
        first = tg.item("artigo", 1, assuntos=assuntos, **kw)
        if assuntos is None and not kw.get("keep"):
            del first["assuntos"]
        first.pop("keep", None)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code, _ = self.run_gen([self.search_ok(), tg.msg(tg.output([first] + tg.good_items()[1:]))])
        self.assertEqual(code, 0)
        md = (self.out / "2026-11-30-resumo.md").read_text()
        fm = yaml.safe_load(vp.FRONTMATTER.match(md).group(1))
        self.assertEqual(vp.validate_post("2026-11-30-resumo.md", fm, tg.POSTS, tg.SOURCES), [])
        self.assertNotIn("tags", fm)
        self.assertEqual(len(fm["artigos"]), 4)  # the item always publishes
        self.assertEqual([a["assuntos"] for a in fm["artigos"][1:]], [["infectologia"]] * 3)
        reports = buf.getvalue() + "".join(
            (self.out / n).read_text() for n in ("metrics.json", "summary.md", "pr-body.md", "selection.json"))
        self.assertNotIn(SECRET.casefold(), (md + reports).casefold())
        self.assertEqual(json.loads((self.out / "metrics.json").read_text())["dropped"], [])
        return fm["artigos"][0], json.loads((self.out / "metrics.json").read_text()), reports

    def test_every_subject_goes_from_the_reply_to_the_file(self):
        for a in IDS:
            with self.subTest(a):
                item, metrics, reports = self.publish([a])
                self.assertEqual(item["assuntos"], [a])
                self.assertEqual(metrics["subject_notes"], [])
                self.assertNotIn("Subjects:", reports)

    def test_good_values_are_kept_in_the_models_order(self):
        for given, kept in ((["vacinacao", "infectologia", "gestacao"], ["vacinacao", "infectologia", "gestacao"]),
                            (["Vacinacao", "INFECTOLOGIA "], ["vacinacao", "infectologia"]),  # the API may change capitals
                            (["sono", "Sono", "sono"], ["sono"])):
            with self.subTest(given=given):
                item, metrics, _ = self.publish(given)
                self.assertEqual((item["assuntos"], metrics["subject_notes"]), (kept, []))

    def test_bad_values_are_dropped_and_recorded(self):
        cases = (
            ([SECRET, "sono"], ["sono"], "1 outside the list"),
            (["Saúde mental", "sono", 3, None, {"x": SECRET}, ["sono"]], ["sono"], "5 outside the list"),
            (["<b>sono</b>", f"sono\n# {SECRET}"], None, "2 outside the list; no subject"),
            (["sono", "obesidade", "cirurgia", "nutricao", "genetica"], ["sono", "obesidade", "cirurgia"], "2 over the limit of 3"),
            ([SECRET, "sono", "obesidade", "cirurgia", "nutricao"], ["sono", "obesidade", "cirurgia"],
             "1 outside the list; 1 over the limit of 3"),
            ([], None, "no subject"),
            ("sono", None, "not a list; no subject"),
            ({"sono": SECRET}, None, "not a list; no subject"),
            (7, None, "not a list; no subject"),
            (None, None, "not a list; no subject"),
        )
        for given, kept, note in cases:
            with self.subTest(given=given):
                item, metrics, reports = self.publish(given)
                self.assertEqual(item.get("assuntos"), kept)
                self.assertEqual("assuntos" in item, kept is not None)
                self.assertEqual(metrics["subject_notes"], [{"rank": 1, "note": note}])
                self.assertIn(f"Subjects:\n- rank 1: {note}\n", reports)

    def test_null_is_no_subject(self):
        item, metrics, _ = self.publish(None, keep=True)
        self.assertNotIn("assuntos", item)
        self.assertEqual(metrics["subject_notes"], [{"rank": 1, "note": "not a list; no subject"}])

    def test_a_bad_subject_is_not_a_gate_drop(self):
        _, metrics, _ = self.publish([SECRET])
        self.assertEqual((metrics["dropped"], metrics["edition_dropped"]), ([], None))

    def test_only_published_items_are_noted(self):
        left_out = tg.item("alerta", 5, assuntos=[SECRET], resultado="Veja www.evil.example.")
        code, _ = self.run_gen([self.search_ok(), tg.msg(tg.output(tg.good_items() + [left_out]))])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads((self.out / "metrics.json").read_text())["subject_notes"], [])


class RenderTest(unittest.TestCase):
    def test_an_item_with_no_subject_is_written_with_no_field(self):
        text = {k: tg.item("alerta", 1)[k] for k in edition.ITEM_FIELDS}
        md = edition.render({"titulo": "T", "resumo": "R"}, [{**text, "assuntos": []}, {**text, "assuntos": ["sono"]}], tg.TODAY)
        self.assertEqual(md.count("assuntos:"), 1)


if __name__ == "__main__":
    unittest.main()
