"""Tests of the reader-comment check (PDL-160): pipeline/comments.py. Every comment is invented."""

from __future__ import annotations

import json
import sys
import unittest
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "pipeline")]

import authorship_check as ac  # noqa: E402
import comments as cm  # noqa: E402

CFG = json.loads(cm.CONFIG.read_text(encoding="utf-8"))
TERMS = json.loads(ac.CONFIG.read_text(encoding="utf-8"))["terms"]
CHECK = cm.CommentCheck.load()
ITEM = "Vitamina C no choque séptico em 15 UTIs do Canadá: 386 pacientes, 72 horas."
# Where a phrase can sit in a comment: the start, the middle, the end, a new sentence.
FRAMES = ("{} e o resto segue igual.", "Na prática {} e o resto segue.", "Concordo com o resumo, {}", "Concordo. Vi {}.")
DATE, NUMBER, AGE, DOSE, LINK, TERM = ("date with its day", "document, record or contact number", "a patient's age",
                                       "dose", "link or contact", "authorship term")


class Case(unittest.TestCase):
    def passes(self, *texts: str) -> None:
        for t in texts:
            with self.subTest(text=t):
                self.assertIsNone(CHECK.reason(t, ITEM))

    def stops(self, why: str, *texts: str) -> None:
        for t in texts:
            with self.subTest(text=t):
                self.assertIn(why, CHECK.reason(t, ITEM) or "")


class NumberTest(Case):
    def test_numbers_pass(self):
        for frame, n in product(FRAMES, ("386 pacientes", "15 gestantes", "18,8% dos casos", "0,75", ".5", "2 em cada 10",
                                         "1.234.567 partos", "3 643 376 partos", "28 anos de plantão", "72 horas",
                                         "12 por 8", "PA de 120/80", "PA de 120/80-130/90", "entre 2019-2023", "em 2026",
                                         "março de 2026", "2/3 dos pacientes", "1500-2500 casos", "2.5-10.5",
                                         "10 mg/dL", "10 g/dL", "140 mmol/L", "100 kcal/kg", "1.500 g", "1500-2500 g",
                                         "mil gramas", "o dia 7 da doença", "150000 crianças", "38,5 °C")):
            self.passes(frame.format(n))

    def test_dates_with_a_day_stop(self):
        dates = [s.join(p) for s in "/.-" for p in (("12", "03", "2026"), ("2026", "03", "12"), ("12", "3", "26"),
                                                    ("03", "25", "2026"), ("30", "11", "2026"))]
        dates += ["12/03", "dia 12/3", "12 / 03 / 2026", "１２/０３/２０２６", "12/\u200b03/2026"]
        dates += [f"{d}{sep}{m}" for d in ("1º", "12") for sep in (" de ", " ", "/") for m in ("março", "Mar", "dezembro")]
        for frame, d in product(FRAMES, dates):
            self.stops(DATE, frame.format(d))

    def test_contacts_and_documents_stop(self):
        numbers = ("(11) 91234-5678", "11 91234 5678", "+55 11 91234-5678", "3234-5678", "11912345678", "0800 123 4567",
                   "123.456.789-09", "12345678909", "12.345.678-9", "12345-678", "700 0012 3456 7890",
                   "12345/SP", "12345-MG", "SP 123456")
        for frame, n in product(FRAMES, numbers):
            self.stops(NUMBER, frame.format(n))

    def test_every_label_before_a_number_stops(self):
        for label, tail in product(CFG["rotulosSensiveis"], (" 123", ": 123", " nº 123", "-SP 123")):
            self.stops(NUMBER, f"Vi no {label}{tail} do caso.")
            self.stops(NUMBER, f"Vi no {label.upper()}{tail} do caso.")

    def test_one_patients_age_stops_and_an_age_group_passes(self):
        for who in ("menino", "Menina", "paciente", "lactente", "bebê", "RN", "minha filha", "recém-nascido"):
            for age in ("de 7 anos", ", 7 anos,", "(7 anos)", "de 4 meses", "do sexo feminino, 7 anos", "de 7a,", "de 10 dias de vida"):
                self.stops(AGE, f"Atendi {who} {age} com o quadro.")
        self.passes("Vejo isso em crianças de 2 a 5 anos.", "Na criança de 2 a 5 anos muda pouco.",
                    "Em menores de 2 anos a dúvida continua.", "Uma criança com 3 dias de febre já preocupa.")


class DoseTest(Case):
    def test_digits_before_a_unit_stop_attributed_or_not(self):
        doses = ("10 mg/kg/dia", "10mg", ".5 mg/kg", "10–15 mg/kg/dose", "5 mL/24h", "2 mcg/kg/min", "50 mg/semana", "100 UI/kg",
                 "2 g", "0.500 g", "0,5 g", "10 m\u200bg/kg", "１０ mg", "20/kg", "20 por quilo")
        for frame, d in product(FRAMES, doses):
            self.stops(DOSE, frame.format(d))
        self.stops(DOSE, "Segundo o artigo, 10 mg/kg/dia bastam.")

    def test_every_unit_and_numeral_stops(self):
        for unit, n in product(CFG["unidades"], ("2", "dez", "2 (duas)")):
            self.stops(DOSE, f"Uso {n} {unit} por quilo.")
        for n, unit in product(CFG["numerais"], ("gotas", "MILIGRAMAS", "mg")):
            self.stops(DOSE, f"Uso {n} {unit}.")
        self.stops(DOSE, "Uso duas gramas ao dia.")

    def test_a_unit_without_an_amount_passes(self):
        self.passes("O comprimido mastigável ajuda.", "Prefiro gotas a comprimidos.", "Falta a ampola na rede.")


class LinkTest(Case):
    def test_every_place_a_link_can_sit_stops(self):
        links = ("https://exemplo.invalid/x", "HTTP://EXEMPLO.INVALID", "ftp://exemplo.invalid", "www.exemplo.invalid", "exemplo.com.br",
                 "exemplo.com/x", "[texto](https://exemplo.invalid)", "[texto](/x)", "[texto][1]", "[1]: /x",
                 "<https://exemplo.invalid>", "leitor@exemplo.invalid", "@leitor", "mailto:x", "javascript:x",
                 "exem\u200bplo.com", "ｅｘｅｍｐｌｏ.com")
        for frame, u in product(FRAMES, links):
            with self.subTest(link=u):
                self.assertIn(CHECK.reason(frame.format(u), ITEM), (LINK, "raw HTML"))

    def test_raw_html_and_look_alike_letters_stop(self):
        self.stops("raw HTML", "Oi <b>x</b>", "Oi <!-- x -->", "Oi </p>", "Oi ＜script＞")
        self.stops("Cyrillic", "Uso 10 мg.")
        self.passes("PCR < 5 e idade > 3 meses.")


class NameTest(Case):
    def test_every_authorship_term_stops(self):
        for frame, t in product(FRAMES, TERMS):
            self.stops(TERM, frame.format(f"{t} X"))
            self.stops(TERM, frame.format(f"{t.lower()} x"))

    def test_names_places_and_signatures_stop(self):
        names = ("Maria Silva", "João da Silva", "J. Silva", "Prof. Silva", "Profa. Maria", "Sr. João", "MARIA SILVA", "Maria S.",
                 "Hospital São Lucas", "Ana Vidal")
        for frame, n in product(FRAMES, names):
            self.stops("name-like", frame.format(n))
        self.stops("name-like", "Atendo em Recife.", "Vi em Ribeirão Preto.", "Concordo. Maria", "Concordo! — Maria.", "Concordo, Maria",
                   "Concordo.\nMaria", "Muda a conduta. J.", "Resido na Santa Casa.", "Vi a doença de Maria Silva.",
                   "É a doença da Maria.", "Vi na Escola Paulista.")

    def test_shapes_that_pass_by_design(self):
        """Filipe's read is the guard for these (plan of PDL-160, question 2)."""
        self.passes("Maria discorda.", "maria silva discorda.", "Atendo em recife.", "ANA discorda.", "Vi a doença de Maria.")

    def test_every_listed_disease_and_word_passes(self):
        for frame, w in product(FRAMES[:2] + FRAMES[3:], CFG["doencas"] + CFG["palavras"]):
            self.passes(frame.format(f"o quadro de {w}"))
        for w in CFG["fechos"]:
            self.passes(f"Boa análise. {w}!")

    def test_every_clinical_term_carries_an_eponym(self):
        for term, frame in product(CFG["termosClinicos"], ("a {} de Xavante muda", "a {} Xavante muda", "a {} de Xavante-Yano muda")):
            self.passes(f"Aqui {frame.format(term)}.", f"Aqui {frame.format(term.capitalize())}.")

    def test_disease_names_in_the_usual_spellings_pass(self):
        self.passes("Na síndrome de Kawasaki isso muda?", "Vi pouco Kawasaki aqui.", "E na Doença Inflamatória Intestinal?",
                    "Na Doença Renal Crônica é igual.", "A Síndrome Nefrótica é outra.", "Vi Bronquiolite e Tuberculose.",
                    "No TDAH e no VSR não muda.", "O H5N1 e a COVID-19 mudaram isso.", "Cresceu E. coli e S. aureus.",
                    "Falta vitamina C. Depois tudo muda.", "Na hepatite B. Depois tudo muda.", "A IgE e a SpO2 ajudam.",
                    "Nas UTIs falta Mycoplasma pneumoniae no painel.", "Pensei em Zika. Depois mudei.", "Sim. Depois mudei.")

    def test_the_items_own_words_pass(self):
        self.passes("O Canadá tem outra rede.", "No Canadá a rede é outra.")
        self.assertIsNotNone(CHECK.reason("No Canadá a rede é outra.", "Outro item."))


class OutputTest(unittest.TestCase):
    def test_a_reason_never_holds_the_text(self):
        for t in ("Sou Maria Silva.", "Uso 77 mg.", "Vi em 12/03/2026.", "Ligue (11) 91234-5678.", "Veja exemplo.com"):
            why = CHECK.reason(t, ITEM)
            self.assertTrue(why)
            self.assertFalse([w for w in t.strip(".").split() if len(w) > 3 and w in why], why)


if __name__ == "__main__":
    unittest.main()
