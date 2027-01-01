"""PDL-165: the discussion question, from the model's field to the edition file and its PR checks. Offline."""

from __future__ import annotations

import copy
import json
import os
import sys
import tempfile
import unittest
from itertools import combinations
from pathlib import Path
from unittest import mock

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "pipeline"), str(ROOT / "scripts"), str(ROOT / "tests")]

import authorship_check as ac  # noqa: E402
import check_content as cc  # noqa: E402
import comments as cm  # noqa: E402
import edition  # noqa: E402
import gate as gt  # noqa: E402
import generate  # noqa: E402
import question as qn  # noqa: E402
import test_generate as tg  # noqa: E402
import validate_posts as vp  # noqa: E402

CFG = json.loads(qn.CONFIG.read_text(encoding="utf-8"))
NUMERALS = json.loads(cm.CONFIG.read_text(encoding="utf-8"))["numerais"]
CASE = json.loads((ROOT / "tests/fixtures/opening/2026-12-21.json").read_text(encoding="utf-8"))
GOLDEN = (ROOT / "tests/fixtures/opening/2026-12-21-all-placed.txt").read_text(encoding="utf-8")
DAY = tg.dt.date.fromisoformat(CASE["today"])
NAME = f"{CASE['today']}-resumo.md"
DEAD = "DOI not registered at doi.org (answered 404)"
ITEM = "Insulina no diabetes tipo 1 em 15 centros do Canadá: 386 crianças, 72 horas, escore Phoenix."
GOOD = "Como você aborda esse tema no seu serviço?"
with mock.patch.dict(os.environ, tg.NAMES_ENV):
    GATE = gt.Gate.load(DAY.year + 1)
CHECK = qn.QuestionCheck.load()


def why(text: object, item_text: str = ITEM) -> str | None:
    return CHECK.reason(text, item_text, GATE)


class GoodQuestionTest(unittest.TestCase):
    GOOD = (
        "Como você aborda a suspeita de sepse em lactentes no seu serviço?",
        "Quais critérios você usa para decidir entre pSOFA e escore Phoenix na emergência?",
        "Que dados faltam para mudar a conduta diante de um AVC pediátrico após trombectomia?",
        "Como você orienta famílias sobre bebidas energéticas na adolescência?",
        "Em que situações a exposição a telas entra na sua consulta de puericultura?",
        "Como o seguimento de alergias após doença de Kawasaki acontece no seu ambulatório?",
        "O que tornaria viável a normotermia na admissão de recém-nascidos de muito baixo peso no seu hospital?",
        "Quais barreiras você vê para extubar na sala cirúrgica depois de cirurgia cardíaca?",
        "Como a triagem de autismo poderia incluir a avaliação motora na atenção primária?",
        "Quando você considera elexacaftor/tezacaftor/ivacaftor na fibrose cística?",
        "Como o alerta da Anvisa muda a sua rotina com esse produto?",
        "Que limitações do estudo mais pesam antes de aplicar o resultado aos seus pacientes?",
        "Como você discute a vacina contra o HPV com adolescentes e responsáveis?",
        "Como a precisão do exame e os indicadores do serviço entram na sua decisão?",
        "Como as sequelas da COVID-19 aparecem por meio de queixas no seu ambulatório?",
        "Como você acompanha o diabetes tipo 1 na transição para o cuidado de adultos?",
        "Quando você indica a polissonografia na criança que ronca?",
        "Como a nova recomendação muda a triagem na sua unidade?",
        "Como abordar o sono de crianças do ensino fundamental?",
        "Como garantir ácidos graxos essenciais na dieta vegetariana?",
        "Que sinais de infecção por E. coli levam você a investigar mais?",
    )

    def test_questions_about_real_items_pass(self):
        for text in self.GOOD:
            with self.subTest(text=text):
                self.assertIsNone(why(text))

    def test_every_opener_passes_in_any_case(self):
        for opener in CFG["aberturas"]:
            for text in (f"{opener} isso muda a sua prática?", f"{opener.lower()} isso muda a sua prática?"):
                self.assertIsNone(why(text), text)

    def test_the_limit_is_the_last_length_that_passes(self):
        text = "Como " + "a" * (CFG["maxCaracteres"] - 6) + "?"
        self.assertIsNone(why(text))
        self.assertIn("characters", why(text.replace("?", "a?")))


class BadQuestionTest(unittest.TestCase):
    BAD = {
        "not text": (None, [], {}, 3, True, [GOOD], "", "  \n "),
        "not one question": ("Como você faz isso", "O estudo reduziu mortes. Como você muda a conduta?", "Como agir? E quando?",
                             "Como você faz isso? Obrigado.", "Como agir??", "Como agir; quando parar?", "Como agir: agora ou depois?",
                             "Como agir!? Agora?"),
        "start": ("Você deveria fazer isso?", "Por que não suspender o antibiótico?", "Não seria melhor iniciar cedo?", "Comodidade importa?",
                  "Será que funciona?", "Quanto usar?"),
        "a number": ("Como reduzir em 55% as mortes?", "Como agir aos 2 anos?", "Como ler o risco de .45?", "Quando repetir em 2026-11-30?",
                     "Quando repetir em 30/11/2026?", "Quando repetir em 2026/11/30?", "Como agir aos dois anos?",
                     "Como tratar o diabetes tipo 3?", "Como tratar o diabetes tipo 1 ou 2?", "Como tratar o tipo 12?", "Como tratar o tipo 1,5?",
                     "Como usar cinco vezes por dia?", "Como usar 10 mg/kg/dia?", "Como usar 5 mg/24h?", "Como usar 3 mL/min?",
                     "Como usar 2 comprimidos/semana?"),
        "a dose": ("Como definir a dose de ataque?", "Como dividir as doses no dia?", "Qual posologia você usa?", "Como calcular por kg?",
                   "Como usar mg por quilo na obesidade?"),
        "advice": ("Quando devemos iniciar corticoide?", "Como melhor suspender o antibiótico?", "Que tal suspender o antibiótico?",
                   "Como iniciar e por que não esperar?", "O que temos que mudar na triagem?", "Quando o pediatra devia suspender o antibiótico?",
                   "Quando é essencial suspender o antibiótico?", "Quando é importante suspender o antibiótico?", "Quando são fundamentais os exames de controle?", "Quando vale a pena suspender o antibiótico?",
                   "Quando é melhor não usar antibiótico?"),
        "link": ("Como usar [isto](https://x.com)?", "Como usar [isto]: https://x.com?", "Como usar www.x.com?", "Como usar exemplo.com?",
                 "Como falar com a@b.com?", "Como usar https://x.com?", "Como usar [isto](/x)?"),
        "raw HTML": ("Como usar <b>isto</b>?", "Como usar <https://x.com>?", "Como usar <!-- x?", "Como usar ＜b＞isto?"),
        "Cyrillic": ("Como tratar аsma?",),
        "name": ("Como aplicar o que Maria Silva propôs?", "Como fazem no Recife?"),
        "Markdown": ("Como tratar a *Bordetella pertussis*?", "Como tratar **isso**?", "Como ler `isso`?", "Como ler x [.] com?"),
        "asks for a case": ("Como foi, conte, o seu dia a dia?", "Como você conduziu um caso assim?", "Como você trataria um paciente seu com isso?",
                            "Como evoluiu o seu paciente com essa condição?", "Qual era o quadro da sua paciente mais recente?",
                            "Como foi o último caso que você atendeu?"),
        # The second is split so that the authorship scan of this repository does not stop on it.
        "names check": ("Como fulano ficticio trataria?", "Como o D" "r. trataria?"),
    }

    def test_one_reason_per_rule(self):
        for reason, texts in self.BAD.items():
            for text in texts:
                with self.subTest(text=text):
                    self.assertIn(reason, why(text) or "passed")

    def test_every_numeral_stops(self):
        for word in {*NUMERALS, *CFG["numeros"]} - set(CFG["numerosLivres"]):
            for text in (f"Como agir com {word} casos?", f"Como agir com {word.upper()} casos?"):
                self.assertEqual(why(text), "a number", text)
        for word in CFG["numerosLivres"]:
            self.assertIsNone(why(f"Como agir por {word} deles?"), word)

    def test_the_numerals_cover_every_hundred_in_both_genders(self):
        for root in ("duzent", "trezent", "quatrocent", "quinhent", "seiscent", "setecent", "oitocent", "novecent"):
            for text in (f"Como lidar com {root}as crianças?", f"Como lidar com {root}os casos?", f"Quando usar {root}as UI de vitamina?"):
                self.assertEqual(why(text), "a number", text)
        self.assertEqual(why("Que fazer quando um quarto das crianças não adere?"), "a number")
        self.assertIsNone(why("Como o quarto do hospital muda o sono da criança?"))

    def test_every_dose_and_advice_word_stops_with_or_without_its_accents(self):
        for words, reason in ((CFG["dose"], "a dose"), (CFG["conselho"], "advice"), (CFG["relato"], "asks for a case")):
            for word in words:
                for form in (word, word.upper(), cm.bare(word), word.replace(" ", "  ")):
                    self.assertEqual(why(f"Como isso {form} mudar?"), reason, form)

    def test_an_invisible_character_stops(self):
        for text in ("Como isso de\u200bve mudar?", "Como definir a do\u00adse?", "Como agir nesses casos?\u202e", "Como agir\x07 aqui?"):
            self.assertEqual(why(text), "an invisible character")

    def test_an_items_own_number_passes_only_as_listed(self):
        for text in ("Como você acompanha o diabetes tipo 1?", "Como você acompanha o diabetes TIPO 1?"):
            self.assertIsNone(why(text))
            self.assertEqual(why(text, "Insulina no diabetes."), "a number")
            self.assertEqual(why(text, "Insulina no diabetes tipo 12."), "a number")
        self.assertEqual(why("Como você acompanha os 386 casos?"), "a number")  # in the item, and still refused

    def test_a_reason_never_holds_the_text(self):
        for texts in self.BAD.values():
            for text in texts:
                if isinstance(text, str) and text.strip():
                    self.assertNotIn(text.strip("?"), why(text))


def ranked(n: int = 6, **by_rank) -> list[dict]:
    """The case's items, each with a question that says its rank in letters; `r5="x"` sets the fifth's."""
    out = copy.deepcopy(CASE["artigos"])[:n]
    for i, it in enumerate(out):
        it["pergunta"] = by_rank.get(f"r{i + 1}", f"Como o assunto {'abcdef'[i]} aparece no seu serviço?")
    return out


def build(items: list[dict], fail: dict | None = None) -> tuple[str, list[dict]]:
    keep = (*edition.ITEM_FIELDS, "assuntos", "pergunta")
    reply = json.dumps({**CASE["opening"], "artigos": [{k: v for k, v in a.items() if k in keep} for a in items]}, ensure_ascii=False)
    return edition.build(reply, CASE["candidates"], tg.SOURCES, tg.POSTS, tg.GEN, set(), DAY, GATE, [], tg.FakeLinks(fail))


def front(md: str) -> dict:
    return yaml.safe_load(vp.FRONTMATTER.match(md).group(1))


class SelectionTest(unittest.TestCase):
    def test_the_best_ranked_items_question_is_published(self):
        md, log = build(ranked())
        fm = front(md)
        self.assertEqual(fm["pergunta"], {"texto": "Como o assunto a aparece no seu serviço?", "url": CASE["artigos"][0]["url"]})
        self.assertIs(log[0]["pergunta"], True)
        self.assertFalse(any("pergunta" in r for r in log[1:]))
        self.assertNotIn("Como o assunto", md.split("---\n", 2)[2])  # not in the Markdown body

    def test_every_set_of_dropped_items_leaves_a_question_about_a_published_one(self):
        urls = [a["url"] for a in CASE["artigos"]]
        seen = 0
        for n in range(0, 3):  # the edition needs at least minItems
            for gone in combinations(range(6), n):
                with self.subTest(gone=gone):
                    md, log = build(ranked(), fail={urls[i]: DEAD for i in gone})
                    self.assertEqual([i for i, r in enumerate(log) if "dropped" in r], list(gone))  # the drop fired
                    best = min(set(range(6)) - set(gone))
                    fm = front(md)
                    self.assertEqual(fm["pergunta"], {"texto": f"Como o assunto {'abcdef'[best]} aparece no seu serviço?", "url": urls[best]})
                    self.assertIn(fm["pergunta"]["url"], [a["url"] for a in fm["artigos"]])
                    seen += 1
        self.assertEqual(seen, 1 + 6 + 15)

    def test_a_refused_question_gives_its_place_to_the_next(self):
        md, log = build(ranked(r1="Como usar 10 mg/kg?", r2=None))
        self.assertEqual(front(md)["pergunta"]["url"], CASE["artigos"][2]["url"])
        self.assertEqual([r.get("pergunta") for r in log[:4]], ["not used: a number", "not used: not text", True, None])

    def test_no_usable_question_changes_nothing_else_in_the_file(self):
        bad = {f"r{i}": v for i, v in enumerate((None, [], 3, "", "Sem pergunta", "Como usar dez gotas?"), 1)}
        none = ranked()
        for it in none:
            del it["pergunta"]
        for items in (ranked(**bad), none):
            md, log = build(items)
            self.assertEqual(md, GOLDEN)
            self.assertTrue(all(str(r["pergunta"]).startswith("not used: ") for r in log))

    def test_line_breaks_are_cleaned(self):
        md, _ = build(ranked(r1="  Como isso\n  muda a prática? "))
        self.assertEqual(front(md)["pergunta"]["texto"], "Como isso muda a prática?")


class RunTest(tg.RunCase):
    def edition(self, artigos: list[dict]) -> tuple[dict, dict]:
        code, self.fake = self.run_gen([self.search_ok(), tg.msg(tg.output(artigos))])
        self.assertEqual(code, 0)
        return front((self.out / "2026-11-30-resumo.md").read_text()), json.loads((self.out / "metrics.json").read_text())

    def test_the_rank_goes_by_the_models_order_not_the_editions(self):
        # The alert is ranked first and sits last in the edition.
        fm, metrics = self.edition([tg.item("alerta", 4, pergunta=GOOD), *(tg.item("artigo", n, pergunta="Quando isso muda a prática?") for n in (1, 2))])
        self.assertEqual(fm["artigos"][-1]["url"], fm["pergunta"]["url"])
        self.assertEqual(metrics["question_rank"], 1)
        self.assertIn("| Discussion question | from rank 1 |", (self.out / "summary.md").read_text())

    def test_an_item_left_out_by_the_limits_takes_its_question_with_it(self):
        # Three tier 2 items of one category: the first one over the cap is left out.
        many = [tg.item("artigo", n % 3 + 1, pergunta=GOOD) for n in range(2)] + [tg.item("alerta", n, pergunta=GOOD) for n in range(8)]
        fm, _ = self.edition(many)
        log = json.loads((self.out / "selection.json").read_text())
        self.assertTrue(any(str(r.get("placed", "")).startswith("not placed") for r in log))
        self.assertIn(fm["pergunta"]["url"], [a["url"] for a in fm["artigos"]])

    def test_reports_carry_no_question_text(self):
        artigos = [tg.item("artigo", 1, pergunta=f"{tg.MARKER} com 7 casos?"), tg.item("artigo", 2, pergunta=f"Como {tg.MARKER.lower()} muda a prática?"),
                   tg.item("alerta", 4)]
        fm, metrics = self.edition(artigos)
        self.assertIn(tg.MARKER.lower(), fm["pergunta"]["texto"])
        self.assertEqual((metrics["question_rank"], [n["rank"] for n in metrics["question_notes"]]), (2, [1]))
        for name in ("metrics.json", "summary.md", "pr-body.md", "selection.json"):
            self.assertNotIn(tg.MARKER.lower(), (self.out / name).read_text().lower(), name)
        self.assertIn("- rank 1: not used: ", (self.out / "summary.md").read_text())

    def test_no_question_is_said_in_the_report(self):
        fm, metrics = self.edition(tg.good_items())
        self.assertNotIn("pergunta", fm)
        self.assertIsNone(metrics["question_rank"])
        self.assertIn("| Discussion question | none |", (self.out / "summary.md").read_text())

    def test_the_field_enters_the_budget_bound_and_a_full_cap_stops_the_call(self):
        self.edition(tg.good_items())
        req = self.fake.requests[1]
        less = copy.deepcopy(req)
        item = less["output_config"]["format"]["schema"]["properties"]["artigos"]["items"]
        item["required"].remove("pergunta")
        del item["properties"]["pergunta"]
        bound = generate.request_bound(tg.GEN, req)
        self.assertGreater(bound, generate.request_bound(tg.GEN, less))
        # The whole max_tokens is priced, so the tokens a question takes are in the bound already.
        self.assertGreater(bound, req["max_tokens"] * tg.GEN["prices"]["models"][req["model"]]["rates"]["output"] / 1e6)
        # Room for the search call's bound (US$0.35), and not for its cost plus the write call's bound.
        code, fake = self.run_gen([self.search_ok(), tg.msg(tg.output(tg.good_items()))], "--cap-usd", "0.36")
        self.assertEqual((code, len(fake.requests)), (generate.EXIT_BUDGET, 1))


class SchemaAndPromptTest(unittest.TestCase):
    def test_the_question_is_the_last_field_of_an_item(self):
        item = edition.schema(tg.POSTS, ["apenas resumo"])["properties"]["artigos"]["items"]
        self.assertEqual(list(item["properties"])[-1], "pergunta")
        self.assertIn("pergunta", item["required"])

    def test_the_prompt_takes_its_rules_from_the_config(self):
        p = generate.write_prompt(tg.GEN, tg.POSTS)
        bullet = next(line for line in p.splitlines() if line.startswith('- "pergunta"'))
        for rule in (*CFG["aberturas"], f"{CFG['maxCaracteres']} characters", "no number", "no dose", "patient"):
            self.assertIn(rule, bullet)


class FileCheckTest(unittest.TestCase):
    """The PR checks on an edition that has a question: `validate_posts` and `check_content`."""

    def setUp(self):
        self.md, _ = build(ranked())

    def changed(self, **changes) -> str:
        fm = front(self.md)
        for k, v in changes.items():
            fm[k] = v
        return f"---\n{yaml.safe_dump(fm, allow_unicode=True, sort_keys=False, width=10**6)}---\n{self.md.split('---' + chr(10), 2)[2]}"

    def checks(self, text: str) -> list[str]:
        """validate-posts on the frontmatter, then content-check on the folder, as CI runs them."""
        errors = vp.validate_post(NAME, front(text), tg.POSTS, tg.SOURCES)
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / NAME).write_text(text, encoding="utf-8")
            with mock.patch("sys.stderr") as err, mock.patch("sys.stdout"):
                code = cc.main([tmp])
            printed = "".join(c.args[0] for c in err.write.call_args_list)
        self.assertEqual(code, 1 if printed else 0)
        return [*errors, *printed.splitlines()]

    def question(self, **changes) -> dict:
        return {**front(self.md)["pergunta"], **changes}

    def test_what_the_job_accepts_passes_every_offline_check_of_the_pr(self):
        checked = 0
        for text in GoodQuestionTest.GOOD:
            md, log = build(ranked(r1=text))
            if log[0]["pergunta"] is not True:  # "tipo 1" and "Phoenix" are not in this item
                continue
            with self.subTest(text=text):
                self.assertEqual(front(md)["pergunta"]["texto"], text)
                self.assertEqual(self.checks(md), [])
                self.assertEqual(ac.scan_text(md, NAME, ac.load_rules(tg.NAMES_ENV)), [])
                checked += 1
        self.assertGreaterEqual(checked, len(GoodQuestionTest.GOOD) - 2)

    def test_a_question_edited_by_hand_gets_the_same_check(self):
        for text, why_ in (("Como usar 10 mg/kg?", "a number"), ("Quando devemos tratar?", "advice"), ("Como usar www.x.com?", "link")):
            found = " ".join(self.checks(self.changed(pergunta=self.question(texto=text))))
            self.assertIn(f"pergunta: {why_}", found)
            self.assertNotIn(text, found)

    def test_a_wrong_shape_fails(self):
        url = CASE["artigos"][0]["url"]
        for bad, why_ in (("Como agir?", "must be a mapping"), (None, "must be a mapping"), ([], "must be a mapping"), ({"url": url}, "texto: must be"),
                          ({"texto": GOOD}, "url: must be"), (self.question(url="https://doi.org/10.1000/other"), "url: must be"),
                          (self.question(url=[url]), "url: must be"), (self.question(texto="Como\n\nagir?"), "one paragraph"), (self.question(nome="Recife"), "only texto, url and comentarios"),
                          (self.question(comentario=[{"texto": "Recife"}]), "only texto, url and comentarios")):
            with self.subTest(bad=str(bad)[:50]):
                found = " ".join(vp.validate_post(NAME, front(self.changed(pergunta=bad)), tg.POSTS, tg.SOURCES))
                self.assertIn(why_, found)
                self.assertNotIn("Recife", found)
                self.assertTrue(self.checks(self.changed(pergunta=bad)))

    def test_a_misspelled_or_misplaced_key_fails_in_both_checks(self):
        for key in ("perguntas", "Pergunta", "pergunta ", "perguta", "questao", "questão", "question"):
            with self.subTest(key=key):
                text = self.changed(**{key: self.question()})
                self.assertEqual(sum("a question goes in the edition's pergunta" in e for e in self.checks(text)), 2)
        fm = front(self.md)
        fm["artigos"][0]["pergunta"] = GOOD
        self.assertIn("artigos[0] key", " ".join(self.checks(self.changed(artigos=fm["artigos"]))))

    def test_removing_the_item_needs_the_question_removed_too(self):
        fm = front(self.md)
        found = " ".join(vp.validate_post(NAME, {**fm, "artigos": fm["artigos"][1:]}, tg.POSTS, tg.SOURCES))
        self.assertIn("pergunta.url: must be", found)

    def test_an_answer_gets_the_comment_checks(self):
        ok = [{"texto": "No meu serviço, 30% das famílias perguntam.", "uf": "SP"}, {"texto": "Concordo com a pergunta."}]
        self.assertEqual(self.checks(self.changed(pergunta=self.question(comentarios=ok))), [])
        for bad, why_ in (([], "non-empty list"), ([{"texto": "a", "uf": "Recife"}], "uf: must be"), ([{"texto": "a", "nome": "x"}], "only texto and uf"),
                          ([{"texto": "Uso dez gotas."}], "dose"), ([{"texto": "Aprendi com Maria Silva."}], "name-like"),
                          ([{"texto": "Veja www.x.com"}], "link or contact")):
            for status in ({}, {"status": "retirado", "motivoRetirada": "Teste."}):
                with self.subTest(bad=bad, status=status):
                    found = " ".join(self.checks(self.changed(pergunta=self.question(comentarios=bad), **status)))
                    self.assertIn("pergunta.comentarios", found)
                    self.assertIn(why_, found)

    def test_an_edition_without_a_question_passes(self):
        self.assertEqual(self.checks(GOLDEN), [])


if __name__ == "__main__":
    unittest.main()
