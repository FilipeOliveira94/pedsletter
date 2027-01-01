"""F2-13: the pre-push gate (grounding, numbers, doses, names, raw HTML), its links and its CI rerun.

Offline: a fake client, fake links and fake fetches; no API call and no network.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import authorship_check as ac  # noqa: E402
import check_content as cc  # noqa: E402
import collect  # noqa: E402
import edition  # noqa: E402
import gate as gt  # noqa: E402
import generate  # noqa: E402
import links as lk  # noqa: E402
import test_generate as tg  # noqa: E402  (helpers only: its test classes are not re-exported)
import test_link_redirects as tr  # noqa: E402  (helpers only)
import validate_posts as vp  # noqa: E402

TODAY = tg.TODAY
NAME = tg.NAMES_ENV["AUTHORSHIP_BLOCKED_NAMES"]
SOURCES = tg.SOURCES


MAX_YEAR = TODAY.year + 1  # what the job and the CI check pass as the run's year
# The F2-17 BMJ item (DOI 10.1136/bmj-2026-101236): its title, the PARTICIPANTS sentence of its abstract,
# and what the model wrote in each recorded window.
BMJ_SOURCE = ("Prenatal exposure to drug treatment for attention deficit/hyperactivity disorder and risk of "
              "neurodevelopmental disorders: Scandinavian multinational cohort study. PARTICIPANTS: 3 643 376 "
              "children born in 2000-21 followed up for a median 9 years after birth in Sweden and 10 years in "
              "Norway and Denmark.")
BMJ_SUMMARY = ("Coorte com registros nacionais da Dinamarca, Noruega e Suécia, incluindo 3.643.376 crianças "
               "nascidas entre 2000 e 2021, comparando expostas e não expostas a medicamentos para TDAH na gestação, "
               "com ajuste por escore de propensão.")
BMJ_ROUNDED = ("Coorte com registros nacionais da Dinamarca, Noruega e Suécia, com mais de 3,6 milhões de crianças "
               "nascidas entre 2000 e 2021, comparando exposição pré-natal a medicamentos para TDAH com não exposição, "
               "com ajuste por escore de propensão.")

# PDL-153: the two source titles whose numbers the gate wrongly blocked (gate-drop issues #124 and #132), as the
# SBP pages carry them, and what the model wrote.
SBP_2026 = "Novo Documento Náuseas e Vômitos em Pediatria – Atualização 2026 – - Sociedade Brasileira de Pediatria"
SBP_5_ANOS = ("A consulta da criança menor de 5 anos de idade: Vigilância e triagem do neurodesenvolvimento na "
              "primeira infância - Sociedade Brasileira de Pediatria")
# PDL-236: the same document on 2026-12-28. The search result's title had no year, but the address ends in it.
SBP_2026_URL = "https://www.sbp.com.br/novo-documento-nauseas-e-vomitos-em-pediatria-atualizacao-2026/"
SBP_NO_YEAR = "Novo Documento Náuseas e Vômitos em Pediatria"
# PDL-47: what the write prompt shows: the source's number, how to write it, and the form the gate blocks.
PROMPT_NUMBERS = (("3 643 376", "3.643.376", "3,6 milhões"), ("6 to <12 years", "6 a menos de 12 anos", "6 a 11 anos"),
                  ("seven", "sete", "7"), ("95·5% CI", "IC 95,5%", "IC 95%"), ("RR 0·45", "RR 0,45", "redução de 55%"))
# PDL-155: an abstract with several findings, and a six-sentence result with their figures.
FULL_ABSTRACT = ("553 children aged 5 to <18 years. Primary outcome: 16.3% (271/1667) vs 15.7% (280/1781) (adjusted odds "
                 "ratio, 1.10; 95% CI, 0.77-1.56). Mean score 3·66 vs 6·28 (relative difference -42%; p<0·0001). Risk was "
                 "higher at ≥150 mGy (HR, 3.85). Adverse events: 30% vs 11% in year 1, and 12% vs seven patients in "
                 "year 2. Mean birth weight, 2641 g. Intensive care: 13 (<1%).")
FULL_RESULT = ("O desfecho primário ocorreu em 16,3% (271/1.667) e em 15,7% (280/1.781), sem diferença significativa (razão de "
               "chances ajustada 1,10; IC 95% [0,77-1,56]). O escore médio foi de 3,66 contra 6,28 (diferença relativa de "
               "-42%). O risco foi maior com ≥150 mGy (HR 3,85). Os eventos adversos ocorreram em 30% contra 11% "
               "no ano 1. No ano 2, foram 12% contra sete participantes. Houve 13 (<1%) internações em UTI.")
TITULO_2026 = "Náuseas e vômitos em pediatria: atualização 2026"
TITULO_5_ANOS = "A consulta da criança menor de 5 anos"


# PDL-188: the P-value sentences of 10.1001/jamapediatrics.2026.5859 and 10.1001/jama.2026.25561, whose correct
# "P = 0,18" and "P = 0,12" the gate blocked in the PDL-155 measurement.
P_VALUE_CASES = (("Estimated effectiveness against medically attended RSV infection was 75.3% in 2023-2024, 64.3% in "
                  "2024-2025, and 52.8% in 2025-2026 (P = .18).", "0,18", "18", "0,19"),
                 ("[95% CI, -18.6% to 2.1%]; P = .12).", "0,12", "12", "0,21"))
# What can sit right before a decimal with no leading zero, and what makes the same mark a full stop.
BEFORE_DECIMAL = ("", "P ", "P = ", "P=", "P<", "P < ", "P>", "P≤", "P≥", "P≈", "~", "±", "+", "(", "[", "d −", "d -", "d=−",
                  "(–", ".12-", ".12–", ".12,", ".12;", ".12, ", "P:", ".12/", "3,", "2×", "“", "‘", "«",
                  "≦", "≧", "⩽", "⩾", "≲", "≃", "∼")
BEFORE_FULL_STOP = ("ended", "(RSV)", "[1]", "12%", '"x"', "..", "v", "version 2.0", "10.1001/jama", "https://a.org/c")

# PDL-259: the article dropped in all four write calls that ranked it (10.1590/1984-0462/2026/44/2025373): its title,
# the RESULTS of its abstract with the figures before them, and what the model wrote.
ASTHMA_TITLE = "Risk of non-adherence to asthma treatment in children and adolescents."
ASTHMA_ABSTRACT = ("METHODS: This was a cross-sectional, observational study of asthmatic children (ages 6 to 11) and adolescents "
                   "(ages 12 to 17). RESULTS: Ninety-four patients participated (median age 12 years), 44% were female, and "
                   "40.5% were in GINA Steps 4-5. The most commonly reported concerns were prescriptions for multiple "
                   "medications (90%), worries about using too many medicines (83%), and concerns about side effects (79%).")
ASTHMA_RESULT = ("Participaram 94 pacientes (mediana de 12 anos), 44% do sexo feminino e 40,5% nos passos 4-5 da GINA. As "
                 "preocupações mais relatadas foram a prescrição de vários medicamentos (90%), o receio de usar remédios "
                 "demais (83%) e os efeitos colaterais (79%).")
# What an article can open a sentence with that is not that number, and every figure it could be misread as.
NOT_A_WORD_NUMBER = (
    ("One of them left. No one returned.", "1"), ("Seven children", "7"), ("Fourteen records", "14"),
    ("Forty adolescents", "40"), ("Twenty-first place", "21 20 1"), ("Twenty-fourth week", "24 20 4"),
    ("One-third of them", "1 3"), ("Ninety-four hundredths of it", "94"), ("Twenty-one twenty-fifths of it", "21 25"),
    ("Ninety-four and a half years", "94"), ("Ninety-four point five percent", "94 5"),
    ("One hundred and ninety-four patients", "94 100 194"), ("One hundred ninety-four patients", "94 194"),
    ("Ninety-four hundred patients", "94 9400"), ("Ninety-four thousand patients", "94 94000"),
    ("Ninety-four  Million patients", "94"), ("Twenty-five lakh children", "25"), ("Twenty-five dozen eggs", "25"),
    ("Twenty-five to thirty thousand people", "25 30"), ("Twenty-five or thirty thousand people", "25"),
    ("Twenty-five through thirty thousand people", "25"),
    ("Ninety-four ½ years", "94"), ("Ninety-four 000 people", "94"), ("Twenty-five k euros", "25"),
    ("Twenty-five times ten", "25"),
    ("Nineteen ninety-four was warm", "94 1994"), ("Twenty twenty-six was warm", "26 20 2026"),
    ("Twenty four-month-old infants", "24 20 4"), ("Twenty-four-month-old infants", "24"),
    ("Ninety four patients", "94 90 4"), ("Ninety\u2013four patients", "94 90 4"), ("Ninetyfour patients", "94"),
    ("There were ninety-four patients", "94"), ("There were Ninety-four patients", "94"), ("Ninety-Four Patients", "94"),
    ("Ninety-four, 50 of whom left", "94"), ("Twenty-one December 2026", "21"), ("Twenty-one of Dec. 2026", "21"))
# The ways a source writes a date, with the day and month a summary may not use as numbers.
SOURCE_DATES = (
    ("2026-11-30", "30 11"), ("30/11/2026", "30 11"), ("2026/11/30", "30 11"), ("11/30/2026", "30 11"),
    ("2026.11.30", "30 11"), ("30.11.2026", "30 11"), ("November 30, 2026", "30"), ("November 30 2026", "30"),
    ("Nov 30, 2026", "30"), ("Nov. 30th, 2026", "30"), ("30 November 2026", "30"), ("30th of November, 2026", "30"),
    ("30-Nov-2026", "30"), ("2026-Nov-30", "30"), ("30/Nov/2026", "30"), ("November 28 to 30, 2026", "28 30"), ("28-30 November 2026", "28 30"), ("November 28 and 30, 2026", "28 30"),
    ("March 3-November 30, 2026", "3 30"), ("1/2/2026-11/30/2026", "1 2 30 11"), ("2026-01-02/2026-11-30", "1 2 30 11"))


def gate(rules: ac.Rules | None = None) -> gt.Gate:
    return gt.Gate.load(MAX_YEAR, rules=rules, environ=tg.NAMES_ENV)


def ungrounded(text: str, source: str, max_year: int = MAX_YEAR) -> int:
    return gt.ungrounded(text, source, max_year)


class NumbersTest(unittest.TestCase):
    def test_every_separator_is_read(self):
        for summary, abstract in (("1,4", "1·4"), ("3.643.376", "3 643 376"), ("12,5%", "12.5%"),
                                  ("1.234", "1,234"), ("3 643 376", "3 643 376"),
                                  ("2 500", "2,500"), ("0,05", "0.05")):
            with self.subTest(summary=summary):
                self.assertEqual(ungrounded(summary, abstract), 0)

    def test_a_number_not_in_the_source_is_counted(self):
        self.assertEqual(ungrounded("1,4 e 7", "1·4 e 3"), 1)
        self.assertEqual(ungrounded("14", "1·4"), 1)  # 1·4 is never fourteen
        self.assertEqual(ungrounded("3", "3 643 376"), 1)  # a group alone is not a number of the source

    def test_hidden_or_foreign_digits_are_still_numbers(self):
        self.assertEqual(ungrounded("1​2 crianças", "Abstract with 7."), 1)
        self.assertEqual(ungrounded("１２ crianças", "12 children"), 0)
        self.assertEqual(ungrounded("١٢ crianças", "7 children"), 1)

    def test_names_with_digits_are_not_numbers(self):
        for text in ("COVID-19", "H5N1", "IL-6", "SARS-CoV-2"):
            with self.subTest(text=text):
                self.assertEqual(gt.numbers(text), [])
        self.assertEqual(len(gt.numbers("5 mg e fase 3")), 2)

    def test_decimals_are_compared_as_written(self):
        self.assertEqual(ungrounded("1.500 crianças", "a dose of 1.5"), 1)  # 1.500 may be 1500 in Portuguese
        self.assertEqual(ungrounded("1.500 crianças", "1,500 children"), 0)
        self.assertEqual(ungrounded("pós-37 semanas", "after 36 weeks"), 1)  # a lowercase word and hyphen
        self.assertEqual(ungrounded("½ dose", "one dose"), 2)  # NFKC: 1⁄2
        self.assertEqual(ungrounded("9" * 5000, "7"), 1)  # a huge digit run is a finding, not a crash
        self.assertEqual(len(gt.numbers("×-5")), 1)

    def test_a_shortened_year_range_gives_its_end_year(self):
        self.assertEqual(ungrounded(BMJ_SUMMARY, BMJ_SOURCE), 0)  # the F2-17 false block
        for source in ("born in 2000-21", "born in 2000–21", "born in 2000/21", "born in 2000‐21",
                       "born in 2000‑21", "born in ２０００-２１", "born in 2000-2\u200b1"):
            with self.subTest(source=source):
                self.assertEqual(ungrounded("nascidas entre 2000 e 2021", source), 0)
        self.assertEqual(ungrounded("1999", "from 1998-99"), 0)
        self.assertEqual(ungrounded("2030", "the 2021-30 plan"), 0)
        self.assertEqual(ungrounded("2099", "2000-99"), 0)  # the end year is not capped, only the first one

    def test_other_ranges_are_not_expanded(self):
        self.assertEqual(ungrounded("2000 e 2031", "born in 2000-21"), 1)
        for text, source, max_year in (("2012", "aged 5-12", MAX_YEAR),
                                       ("2019", "from 2021-19", MAX_YEAR),  # not a later year
                                       ("1903", "from 1998-03", MAX_YEAR),
                                       ("1875", "from 1850-75", MAX_YEAR),  # before 1900
                                       ("2035", "from 2030-35", 2027),  # after the run's year
                                       ("2021", "code 2000-213", MAX_YEAR),
                                       ("2021", "code 12000-21", MAX_YEAR),
                                       ("2021", "code A2000-21", MAX_YEAR),
                                       ("2021", "value 1.2000-21", MAX_YEAR),
                                       ("2021", "value 2000-21,5", MAX_YEAR),
                                       ("2021", "from 2000 - 21", MAX_YEAR),
                                       ("2011", "registered 2001-11-30", MAX_YEAR),  # a date, not a range
                                       ("2012", "on 2005-12-01", MAX_YEAR),
                                       ("2004", "on 2003/04/15", MAX_YEAR),
                                       ("2021", "item 2000-21-5", MAX_YEAR),
                                       ("2021", "on 15/2000-21", MAX_YEAR)):
            with self.subTest(source=source):
                self.assertEqual(ungrounded(text, source, max_year), 1)

    def test_a_decimal_with_no_leading_zero(self):
        """PDL-188: ".18" is 0.18 and never 18, after everything that can precede a decimal, in the source or the text."""
        for before in BEFORE_DECIMAL:
            for mark in (".", "·", "．"):
                for digits in ("18", "05", "001", "5", "1234"):
                    text = f"{before}{mark}{digits} in all"
                    with self.subTest(text=text):
                        self.assertEqual(gt.numbers(text)[-1], {f"0.{digits}"})
                        self.assertEqual(ungrounded(f"0,{digits}", text), 0)
                        self.assertEqual(ungrounded(text, f"0.{digits} e 0,12; 3; 2"), 0)
                        self.assertEqual(ungrounded(digits, text), 1)
        self.assertEqual(ungrounded("0,19", "P = .18"), 1)
        self.assertEqual(ungrounded("0,18", "P = .\u200b18"), 0)  # a hidden character between the mark and the digits
        self.assertEqual(gt.numbers("P = .18 300 infants"), [{"0.18"}, {"300"}])

    def test_the_two_articles_blocked_in_the_measurement(self):
        g = gate()
        for source, right, whole, wrong in P_VALUE_CASES:
            with self.subTest(source=source):
                for text in (f"Sem diferença entre as temporadas (P = {right}).", f"Valor de P {right.replace(',', '.')}."):
                    self.assertIsNone(g.content_reason(tg.item(resultado=text), source, None))
                for n in (wrong, whole):
                    self.assertEqual(g.content_reason(tg.item(resultado=f"P = {n}."), source, None),
                                     "1 number(s) in resultado not in the abstract")

    def test_a_full_stop_is_not_a_decimal_mark(self):
        """PDL-188: after a word, a bracket, a version, a DOI or a URL the number keeps its reading, dates included."""
        after = {"18 infants": [{"18"}], "2026-11-30": [{"2026"}, {"11"}, {"30"}],
                 "30/11/2026": [{"30"}, {"11"}, {"2026"}], "2026/11/30": [{"2026"}, {"11"}, {"30"}]}
        for text, want in after.items():
            for before in BEFORE_FULL_STOP:
                if before[-1].isdigit():
                    continue  # one token with the number before it: below
                for mark in (".", "·"):
                    with self.subTest(text=before + mark + text):
                        self.assertEqual(gt.numbers(before + mark + text)[-len(want):], want)
            for before in ("", "(", "=", "ended. "):
                with self.subTest(text=before + text):
                    self.assertEqual(gt.numbers(before + text), want)
        for text, want in (("version 2.0.18", [{"2"}, {"0"}, {"18"}]), ("v .18.2", [{"18.2"}]),
                           ("version 0.18.2", [{"0"}, {"18"}, {"2"}]),
                           ("doi:10.1001/jamapediatrics.2026.5859", [{"10.1001"}, {"2026.5859"}])):
            with self.subTest(text=text):
                self.assertEqual(gt.numbers(text), want)

    def test_a_full_stop_glued_to_a_date_stays_a_full_stop(self):
        """PDL-188: taking the date out must not leave " .18", which would read as 0.18."""
        for date in ("Em 2026", "Em 2026-11-30", "Em 30/11/2026", "Em 30 de novembro de 2026", "Em novembro de 2026"):
            for mark in (".", "·"):
                text = f"{date}{mark}18 casos"
                with self.subTest(text=text):
                    self.assertEqual(gt.numbers(gt.without_dates(text, MAX_YEAR)), [{"18"}])
                    fields = {"titulo": text, "resumo": "Sem número."}
                    self.assertIsNone(gate().edition_reason(fields, ["18 children"]))
                    self.assertIn("1 number(s) in titulo", gate().edition_reason(fields, ["P = .18"]))
        self.assertEqual(gt.title_numbers("Boletim 30/11/2026.18 casos"), {"2026", "18"})

    def test_a_number_that_starts_with_zero_is_never_thousands(self):
        for text, source, left in (("180", "0.180", 1), ("0,180", "0.180", 0), ("0,180", "180", 1), ("0,001", "1 month", 1),
                                   ("0,001", "P<.001", 0), ("0,001", "P<0·001", 0), ("1", "P<.001", 1),
                                   ("1.500", "1,500", 0), ("10.500", "10 500", 0)):
            with self.subTest(text=text, source=source):
                self.assertEqual(ungrounded(text, source), left)

    def test_intervals_pass_in_either_language(self):
        """PDL-188: every way to write a decimal pair, against every other; a wrong bound is still blocked."""
        def pairs(low: str, high: str) -> list[str]:
            out = []
            for mark, bare in ((".", False), (",", False), ("·", False), (".", True), ("·", True)):
                a, b = ((n[1:] if bare and n[0] == "0" else n).replace(".", mark) for n in (low, high))
                out += [f"95% CI, {a}{sep}{b}" for sep in ("-", "–", " to ", " a ", ", ", "; ", ";", " - ", "%-")]
                out += [f"95% CI ({a},{b})"] if mark != "," or low[0] == high[0] == "0" else []
                out += [f"(IC 95% [{a}; {b}])", f"95% CI={a} to {b}).", f"{a} 300 e {b} 300; 95%"]
            return out
        for low, high in (("0.75", "0.97"), ("0.750", "0.970"), ("0.05", "0.5"), ("0.75", "1.56"), ("1.10", "1.56")):
            forms = pairs(low, high)
            for source in forms:
                for text in forms:
                    extra = " 300" if "300" in text else ""
                    self.assertEqual(ungrounded(text, source + extra), 0, (text, source))
                self.assertEqual(ungrounded(f"{low.replace('.', ',')} a 0,98", source), 1, source)
                self.assertEqual(ungrounded("75 a 97", source), 2, source)
        self.assertEqual(gt.numbers("(0.75,1)"), [{"0.75"}, {"1"}])
        self.assertEqual(gt.numbers("(1,.75)"), [{"1"}, {"0.75"}])
        self.assertEqual(gt.title_numbers("Dia .5/10"), {"0.5", "10"})  # a source title's decimal, not a date
        self.assertEqual(gt.numbers("1.5 300 children"), [{"1.5"}, {"300"}])
        self.assertEqual(gt.numbers("3 643 376.5 e 1.234.567,8"), [{"3643376.5"}, {"1234567.8"}])

    def test_a_date_never_starts_inside_a_decimal(self):
        for text, want in (("queda de 0,5/10/20", [{"0.5"}, {"10"}, {"20"}]), ("razão .5/10/20", [{"0.5"}, {"10"}, {"20"}]),
                           ("queda de 0,12 em 30/11/2026", [{"0.12"}]), ("eram 10.30/11/2026", [{"10"}])):
            with self.subTest(text=text):
                self.assertEqual(gt.numbers(gt.without_dates(text, MAX_YEAR)), want)

    def test_a_decimal_dose_is_a_dose_in_every_form(self):
        g = gate()
        for n in ("0,5", "0.5", "0·5", ".5", "·5", "0,5-0,8", ".5-.8", "0.5 to 0.8"):
            for text in (f"Receberam {n} mg/kg.", f"Receberam ({n} mg)."):
                with self.subTest(text=text):
                    self.assertTrue(g.has_dose(text))
                    self.assertTrue(g.unattributed_dose(text))
                    self.assertFalse(g.unattributed_dose(f"Segundo o artigo, {text}"))
        self.assertFalse(g.has_dose("Hemoglobina de .5 g/dL"))  # a concentration

    def test_rounded_counts_and_derived_bounds_still_fail(self):
        self.assertEqual(ungrounded(BMJ_ROUNDED, BMJ_SOURCE), 1)  # the 3,6 of F0-08 run 3
        self.assertEqual(ungrounded("6 a 11 anos", "children aged 6 to <12 years"), 1)

    def test_the_write_prompts_number_examples(self):
        """Each example the write prompt gives (PDL-47): the form it asks for passes, the one it forbids fails."""
        prompt = generate.write_prompt(tg.GEN, tg.POSTS)
        for source, right, wrong in PROMPT_NUMBERS:
            with self.subTest(source=source):
                self.assertIn(f'"{source}" is "{right}", not "{wrong}"', prompt)
                self.assertEqual(ungrounded(right, source), 0)
                self.assertGreater(ungrounded(wrong, source), 0)
        self.assertIn('"0.75 to 0.97" is "0,75 a 0,97"', prompt)
        self.assertEqual(ungrounded("0,75 a 0,97", "0.75 to 0.97"), 0)
        self.assertEqual(ungrounded("0,75 a 1,97", "0.75 to 0.97"), 1)  # the bound mistyped in the first round

    def test_a_number_in_words_that_opens_a_sentence(self):
        source = f"{ASTHMA_TITLE}\n{ASTHMA_ABSTRACT}"
        self.assertEqual(ungrounded(ASTHMA_RESULT, source), 0)
        for wrong in ("49", "904", "95", "4,4", "9,4", "0,94", "94.000", "194", "1994"):
            with self.subTest(wrong=wrong):
                self.assertEqual(ungrounded(f"{wrong} pacientes", source), 1)
        for tens, ten in gt._TENS.items():
            for unit, n in gt._UNITS.items():
                self.assertEqual(gt.word_numbers(f"{tens}-{unit} patients"), {str(ten + n)})
        for before in ("", "RESULTS: ", "It ended. ", "Why? ", "A title\n"):
            for hyphen in "-\u2010\u2011":
                with self.subTest(before=before, hyphen=hyphen):
                    self.assertEqual(gt.word_numbers(f"{before}Ninety{hyphen}four patients"), {"94"})
        self.assertEqual(gt.word_numbers("Thirty-nine percent of them. Twenty-four months later"), {"39", "24"})

    def test_other_words_ground_no_number(self):
        for source, figures in NOT_A_WORD_NUMBER:
            for figure in figures.split():
                with self.subTest(source=source, figure=figure):
                    self.assertGreater(ungrounded(f"{figure} casos", f"RESULTS: {source}".replace(" 50 ", " some ")), 0)
        for date in ("2026-11-30", "30/11/2026", "2026/11/30"):
            self.assertEqual(gt.word_numbers(f"{date}. {date} patients"), set())
            self.assertEqual(ungrounded(date, "Ninety-four patients. Twenty-six left."), 3)

    def test_the_article_source_marks_where_the_abstract_opens(self):
        rec = {"title": "Asthma in children", "abstract": "Ninety-four patients took part."}
        self.assertEqual(ungrounded("94 pacientes", gt.article_source(rec)), 0)
        self.assertEqual(ungrounded("94 pacientes", gt.article_source(rec).replace("\n", " ")), 1)

    def test_a_date_in_an_article_grounds_only_itself(self):
        for date, numbers in SOURCE_DATES:
            source = f"Enrolled until {date}, in Ontario"
            with self.subTest(date=date):
                for n in numbers.split():
                    self.assertEqual(ungrounded(f"{n} casos", source), 1, n)
                self.assertEqual(ungrounded("Em 2026", source), 0)
                for same in ("30 de novembro de 2026", "30 de novembro", "30/11/2026", "2026-11-30"):
                    self.assertEqual(ungrounded(f"Até {same}.", source), 0, same)
                self.assertEqual(ungrounded("29 de novembro de 2026", source), 1)
                self.assertEqual(ungrounded("30 de outubro de 2026", source), 1)
                self.assertGreater(ungrounded("30 de novembro de 2025", source), 0)
                self.assertGreater(ungrounded("30/10/2026", source), 0)

    def test_a_date_in_a_summary_is_read_day_by_day(self):
        source = "Between December 8, 2020, and July 30, 2023. Analyzed from April 15 to 27, 2026."
        self.assertEqual(ungrounded("De 8 de dezembro de 2020 a 30 de julho de 2023", source), 0)
        self.assertEqual(ungrounded("De 15 a 27 de abril de 2026", source), 0)
        self.assertEqual(ungrounded("Do dia 15 ao dia 27 de abril de 2026, e em 8 de dez. de 2020", source), 0)
        self.assertEqual(ungrounded("De 16 a 27 de abril de 2026", source), 1)
        self.assertEqual(ungrounded("8 de dezembro de 2023", source), 1)  # the year of the other date
        self.assertEqual(ungrounded("1º de julho", "July 1, 2022"), 0)
        for same in ("30/11", "30 nov 2026", "30 de nov. de 2026", "30/nov/2026", "30 novembro 2026"):
            self.assertEqual(ungrounded(f"Até {same}, ao todo", "Until 2026-11-30"), 0, same)
        self.assertEqual(ungrounded("Até 29/11, ao todo", "Until 2026-11-30"), 2)
        self.assertEqual(ungrounded("1/3 dos casos", "Until 2026-03-01"), 2)  # a ratio
        self.assertEqual(ungrounded("30/11", "Until November 30, 2026"), 2)  # as before: the source has no 11
        self.assertEqual(ungrounded("12/07/2021", "7 December 2021"), 2)  # a summary writes the day first
        self.assertEqual(ungrounded("caiu 2,8 de dezembro a março", "Died: 2. December 8, 2020"), 1)  # a decimal

    def test_a_count_after_a_month_is_never_cut_into_a_day(self):
        """"In May 1,200 children" is not May 1 and 200 children."""
        for source, whole, parts in (("In May 1,200 children", "1.200", "200 1"), ("In May 10,000 births", "10.000", "0 10"),
                                     ("As of March 12,500 cases", "12.500", "500 12"), ("By May 1,045,200 births", "1.045.200", "45 200"),
                                     ("In May 10 000 births", "10.000", "0 10"), ("In May 1.200 births", "1.200", "200"),
                                     ("In May 3 1200.5 mg", "1200,5", "5 1200"), ("In March 10-15% had it", "10% a 15", "1"),
                                     ("In June 12 and 15% had it", "12% e 15", "2"), ("In June 1, 200 children", "200", "1"),
                                     ("In April 24\u201336-month-old children", "24 a 36", "4"), ("In May 8, 2,020 births", "2.020", "20 8")):
            with self.subTest(source=source):
                self.assertEqual(ungrounded(f"{whole} casos", source), 0)
                for part in parts.split():
                    self.assertEqual(ungrounded(f"{part} casos", source), 1, part)

    def test_the_digits_of_a_name_are_never_a_day(self):
        source = "SARS-CoV-2, COVID-19, IL-6 and H1N1, enrolled until December 8, 2020. Of 120 children"
        for name in ("SARS-CoV-2", "COVID-19", "IL-6", "H1N1", "Ômega-3", "Δ-9", "β2"):
            for join in (" até ", " a ", " e ", ", ", "; ", " - "):
                text = f"Casos de {name}{join}8 de dezembro de 2020"
                with self.subTest(text=text):
                    n = ungrounded(name, source)  # "Δ-9" is not a name for NUMBER either
                    self.assertEqual(ungrounded(text, source), n)
                    if not n:
                        self.assertIsNone(gate().edition_reason({"titulo": "Edição", "resumo": text}, [source]))

    def test_a_date_in_the_edition_fields_stays_free(self):
        """Also a list of days of which a placed article has only one; a count is still checked."""
        source = ["Enrolled until December 8, 2020. Of 120 children"]
        for text, ok in (("Semana de 8 a 12 de dezembro", True), ("8 e 9 de dezembro de 2026", True), ("7 e 8 de dezembro", False),
                         ("8 de dezembro de 2026", True), ("Foram 8 casos", False), ("12 casos em 8 de dezembro", False),
                         # A count joined to a date of the source never takes its month.
                         ("Surto deixa 30 e 8 de dezembro é o prazo", False), ("Foram 12, 8 de dezembro", False),
                         ("Dos graves, 15; 8 de dezembro", False), ("Total de 31 - 8 de dezembro", False),
                         ("De 8, 30 a 12 de dezembro", False), ("8 e 12 dezembro", False), ("8 dez 2020", True), ("8 dez 2026", False)):
            with self.subTest(text=text):
                self.assertEqual(gate().edition_reason({"titulo": "Edição", "resumo": text}, source) is None, ok)

    def test_numbers_beside_a_month_still_ground(self):
        for source, text in (("On April 14, 30 children were seen", "30"), ("In May 10 000 births", "10.000"),
                             ("In May 12% had it", "12%"), ("In May 8-year-old children", "8"), ("In May 8.5 kg", "8,5"),
                             ("Enrolled until September. 12 patients left", "12"),
                             ("doses of 5/10/20 mg", "5, 10 e 20 mg"), ("a ratio of 1/3", "1/3"), ("you may 8 times", "8"),
                             ("until December 8, 2020.15 patients left", "15"), ("December 8, 2020. Of 8 infants", "8"),
                             ("13/13/2020", "13"), ("COVID-19 March 2020, 3 of 5", "3 de 5")):
            with self.subTest(source=source):
                self.assertEqual(ungrounded(f"{text} casos", source), 0)

    def test_tier2_keeps_dates_only(self):
        for text in ("Publicado em 2026-11-27.", "Em 27/11/2026.", "Desde 1º de março de 2026.",
                     "Atualizado em março de 2026.", "Recomendação de 2025.", "Até 2027.", "Surto de COVID-19."):
            with self.subTest(text=text):
                self.assertEqual(gt.non_date_numbers(text, 2027), 0)
        for text in ("2000 casos", "em 1999", "3 crianças", "em 2030", "1ª vice-presidente", "99 de março"):
            with self.subTest(text=text):
                self.assertEqual(gt.non_date_numbers(text, 2027), 1)

    def test_tier2_title_takes_its_numbers_from_the_source_title(self):
        for titulo, source, left in (
                (TITULO_2026, SBP_2026, 0), (TITULO_5_ANOS, SBP_5_ANOS, 0),
                ("Crianças menores de 6 anos", SBP_5_ANOS, 1), ("Náuseas: atualização 2025", SBP_2026, 1),
                ("Vacina chega a 1.500 crianças", "Vaccine reaches 1,500 children", 0),
                ("COVID 19 em crianças", "Surto de COVID-19", 1), ("19 casos", "Surto de COVID-19", 1),
                ("5 casos", "Gasto de 1,5 milhão", 1), ("Calendário 2026", "Calendário 2025-26", 1),
                ("5 anos", "", 1)):
            with self.subTest(titulo=titulo, source=source):
                self.assertEqual(gt.title_ungrounded(titulo, {source}, MAX_YEAR), left)
        self.assertEqual(gt.title_ungrounded("5 anos", set(), MAX_YEAR), 1)

    def test_a_date_in_the_source_title_gives_only_its_year(self):
        for date, year in (("2026-11-30", 0), ("30/11/2026", 0), ("2026/11/30", 0), ("30 de novembro de 2026", 0),
                           ("30.11.2026", 0), ("30-11-2026", 0), ("2026.11.30", 0), ("2026–11–30", 0),
                           ("30‑11‑2026", 0), ("30 / 11 / 2026", 0), ("30 de nov. de 2026", 0), ("30 nov 2026", 0),
                           ("26, 29 e 30 de novembro de 2026", 0), ("26 a 30/11/2026", 0), ("26-30/11/2026", 0),
                           ("1º a 30 de novembro de 2026", 0),
                           ("30/11/26", 1), ("30.11.26", 1), ("30 de novembro", 1), ("30/11", 1), ("26 a 30/11", 1)):
            source = f"Boletim {date}: sarampo"
            with self.subTest(source=source):
                for n in ("30 casos", "11 casos", "26 casos"):
                    self.assertEqual(gt.title_ungrounded(n, {source}, MAX_YEAR), 1, n)
                self.assertEqual(gt.title_ungrounded("Boletim 2026", {source}, MAX_YEAR), year)
        # Numbers around a date stay apart from its year.
        self.assertEqual(gt.title_ungrounded("5 casos em 300 escolas", {"5 30/11/2026 300"}, MAX_YEAR), 0)

    def test_no_way_to_write_a_full_date_grounds_its_day_or_month(self):
        """Every separator, month form, day form and year length, combined: not a list of known cases."""
        seps = ["/", "-", ".", "‐", "‑", "‒", "–", "—", "−", "∕", " / ", " - ", " – "]
        days = ["30", "26 e 30", "26 a 30", "26 à 30", "26 até 30", "26-30", "26/30", "26, 29 e 30", "26 & 30"]
        dates = [f"{d}{s}{m}{s}{y}" for d in days for s in seps for m in ("11", "nov", "nov.", "novembro", "NOV")
                 for y in ("2026", "26")]
        dates += [f"2026{s}{m}{s}30" for s in seps for m in ("11", "nov", "novembro")]
        dates += [f"{d}{a}{m}{b}2026" for d in days for a in (" de ", " ", "") for m in ("nov", "nov.", "novembro")
                  for b in (" de ", " ", "", "/")]
        dates += [f"{d}{a}{m}" for d in days for a in (" de ", " ", "/", "-") for m in ("nov", "novembro")]
        self.assertGreater(len(dates), 1500)
        bad = [d for d in dates if gt.title_numbers(f"Boletim {d}: sarampo") - {"2026"}]
        self.assertEqual(bad, [])
        for text in ("1º de maio", "1.º de maio", "1° de maio de 2026"):
            self.assertEqual(gt.title_numbers(text) - {"2026"}, set(), text)

    def test_numbers_that_only_look_like_a_date_still_ground_the_title(self):
        for titulo, source in (("Crianças de 5 a 10 anos", "Crianças de 5 a 10 anos"),
                               ("Vacina para 12.500 crianças", "Vacina para 12.500 crianças"),
                               ("Os 10 de maior risco", "Os 10 de maior risco"),
                               ("Voto 82/2026", "VOTO Nº 82/2026/SEI/DIRE2/ANVISA"),
                               ("42º Congresso, 2026", "42º Congresso Brasileiro de Pediatria 2026"),
                               ("Febre de 40,5 °C", "40,5 °C em 30/11"), ("Doze de 12.500", "12/12.500"),
                               ("Febre de 38,5 °C", "Febre acima de 38,5 °C"), ("Calendário 2025-26", "Calendário 2025-26"),
                               ("Menos de 34 semanas: diretrizes 2026", "<34 semanas em sala de parto: Diretrizes 2026 da")):
            with self.subTest(source=source):
                self.assertEqual(gt.title_ungrounded(titulo, {source}, MAX_YEAR), 0)
        self.assertEqual(gt.title_ungrounded("40 casos", {"40,5 e 30/11"}, MAX_YEAR), 1)  # no part of a number
        self.assertEqual(gt.title_ungrounded("500 casos", {"12/12.500"}, MAX_YEAR), 1)

    def test_a_date_in_a_tier2_title_reads_as_before(self):
        for titulo, left in (("Boletim 2026-11-30", 0), ("Boletim 30/11/2026", 0), ("Boletim 2026/11/30", 3)):
            with self.subTest(titulo=titulo):
                self.assertEqual(gt.title_ungrounded(titulo, {"Boletim"}, MAX_YEAR), left)
        # The day and month of the form DATE does not know drop even when the source has the same date.
        self.assertEqual(gt.title_ungrounded("Boletim 2026/11/30", {"Boletim 2026/11/30"}, MAX_YEAR), 2)

    def test_source_titles_that_normalize_alike_must_all_have_the_number(self):
        for titles in (("Febre 1,5", "Febre 1 5"), ("Febre 1 5", "Febre 1,5")):
            found = gt.results_by_url({"url": "u", "title": t} for t in titles)
            self.assertEqual(found, {"u": {"febre 1 5": set(titles)}})
            self.assertEqual(gt.title_ungrounded("Febre 1,5", found["u"]["febre 1 5"], MAX_YEAR), 1)
        self.assertEqual(gt.title_ungrounded("Guia 2026", {"Guia - 2026", "Guia – 2026"}, MAX_YEAR), 0)

    def test_tier2_title_takes_the_year_that_ends_its_address(self):
        self.assertEqual(gt.title_ungrounded(TITULO_2026, {SBP_NO_YEAR}, MAX_YEAR), 1)  # no address, no year
        for titulo in (TITULO_2026, "Atualização 2026: náuseas e vômitos", "Náuseas e vômitos (SBP, 2026)"):
            with self.subTest(titulo=titulo):
                self.assertEqual(gt.title_ungrounded(titulo, {SBP_NO_YEAR}, MAX_YEAR, SBP_2026_URL), 0)
        # The source title's numbers still count beside it.
        self.assertEqual(gt.title_ungrounded("Menores de 5 anos: atualização 2026", {SBP_5_ANOS}, MAX_YEAR, SBP_2026_URL), 0)
        self.assertEqual(gt.title_ungrounded("Menores de 6 anos: atualização 2026", {SBP_5_ANOS}, MAX_YEAR, SBP_2026_URL), 1)

    def test_the_address_gives_a_tier2_title_nothing_but_that_year(self):
        for titulo, left in (("Náuseas: atualização 2025", 1), ("30 casos", 1), ("11 casos", 1), ("26 casos", 1),
                             ("2.026 casos", 1), ("2 026 casos", 1), ("2026,5 casos", 1), ("0,2026", 1), ("20266", 1),
                             ("Calendário 2026-2027", 1), ("Calendário 2026-27", 1), ("Nota 17/2026", 1),
                             ("Boletim 2026/11/30", 2),
                             ("Boletim 2026-11-30", 0), ("Boletim 30/11/2026", 0)):  # dates, as without an address
            with self.subTest(titulo=titulo):
                self.assertEqual(gt.title_ungrounded(titulo, {SBP_NO_YEAR}, MAX_YEAR, SBP_2026_URL), left)

    def test_addresses_that_give_a_year(self):
        host = "https://www.sbp.com.br"
        for path, year in (("/nauseas-atualizacao-2026/", "2026"), ("/nauseas-atualizacao-2026", "2026"),
                           ("/atualizacao-2026", "2026"), ("/covid-19-atualizacao-2027/", "2027"),
                           ("/2025/nauseas-atualizacao-2026?ver=2024#2023", "2026"), ("/x-atualizacao-2000", "2000")):
            with self.subTest(path=path):
                self.assertEqual(gt.url_year(host + path, MAX_YEAR), year)
        for path in ("", "/", "/2026/", "/noticias/2026/dezembro/nauseas", "/atualizacao/2026", "/nauseas-2026",
                     "/acoes-de-2026", "/acoes-em-2026", "/acoes-para-2026", "/informe-se-02-de-2026", "/diretriz-2026",
                     "/reatualizacao-2026", "/nota-17-2026", "/agenda-2026-2027", "/atualizacao-2026-2027",
                     "/atualizacao-2026-2", "/atualizacao-2026-nauseas", "/atualizacao-2026/nauseas", "/atualizacao-2026//",
                     "/atualizacao-2026.pdf", "/Atualizacao-2026", "/atualiza%C3%A7%C3%A3o-2026", "/atualizacao_2026",
                     "/atualizacao-02026", "/atualizacao-20261", "/atualizacao-26", "/atualizacao-1999", "/atualizacao-2028",
                     "/nauseas?v=/atualizacao-2026", "/nauseas#/atualizacao-2026"):
            with self.subTest(path=path):
                self.assertIsNone(gt.url_year(host + path, MAX_YEAR))
        for url in ("", "https://[sbp/atualizacao-2026"):
            self.assertIsNone(gt.url_year(url, MAX_YEAR))

    def test_no_date_in_an_address_grounds_its_day_or_month(self):
        """Every order, separator, month form and year length, before and after the word: not a list of known cases."""
        dates = [s.join(p) for s in ("-", "/", "") for m in ("11", "nov", "novembro") for y in ("2026", "26")
                 for p in (("30", m, y), (y, m, "30"))]
        dates += [f"30-de-{m}-de-2026" for m in ("nov", "novembro")]
        for d in dates:
            for path in (f"boletim-{d}", f"atualizacao-{d}", f"{d}-boletim", f"{d}/boletim", f"boletim-{d}-atualizacao"):
                with self.subTest(path=path):
                    url = f"https://www.sbp.com.br/{path}/"
                    self.assertIsNone(gt.url_year(url, MAX_YEAR))
                    for n in ("30 casos", "11 casos", "26 casos", "atualização 2026"):
                        self.assertEqual(gt.title_ungrounded(n, {SBP_NO_YEAR}, MAX_YEAR, url), 1, n)
            self.assertEqual(gt.url_year(f"https://www.sbp.com.br/{d}-atualizacao-2025", MAX_YEAR), "2025")


class DoseTest(unittest.TestCase):
    def setUp(self):
        self.g = gate()

    def test_attribution_in_the_same_sentence_only(self):
        self.assertTrue(self.g.unattributed_dose("O grupo recebeu 50 mg/kg/dia."))
        self.assertFalse(self.g.unattributed_dose("Segundo o artigo, o grupo recebeu 50 mg/kg/dia."))
        self.assertFalse(self.g.unattributed_dose("O grupo recebeu 10–15 mg/kg/dose, segundo o relato."))
        self.assertTrue(self.g.unattributed_dose("Segundo o artigo, houve melhora. O grupo recebeu 50 mg/kg."))
        self.assertFalse(self.g.unattributed_dose("A hemoglobina foi 10 g/dL."))  # a concentration

    def test_disguised_units_are_still_doses(self):
        for text in ("Usou 10 ｍｇ/kg.", "Usou 12 miligramas por quilo.", "Usou 5 mililitros."):
            with self.subTest(text=text):
                self.assertTrue(self.g.unattributed_dose(text))
        item = dict(tg.item("artigo", 1), resultado="Usou 10 мg/kg.")  # Cyrillic м
        self.assertEqual(self.g.content_reason(item, "10", None), "Cyrillic letter in resultado")

    def test_the_attribution_list_lives_in_config(self):
        cfg = json.loads(gt.CONTENT_GATE.read_text(encoding="utf-8"))
        for phrase in ("segundo o artigo", "segundo o relato", "segundo o documento", "os autores"):
            self.assertIn(phrase, cfg["attribution"])

    def test_a_word_part_is_not_an_attribution(self):
        self.assertTrue(self.g.unattributed_dose("Ninguém disse segundo o artigox; o grupo recebeu 5 mg."))


class TitleTest(unittest.TestCase):
    def test_titles_match_ignoring_case_accents_and_punctuation(self):
        self.assertEqual(gt.norm_title("Medical Imaging and Pediatric Brain-Tumor Risk."),
                         gt.norm_title("medical imaging and pediatric brain tumor risk"))
        self.assertEqual(gt.norm_title("Atualização  da SBP"), gt.norm_title("atualizacao da sbp"))
        self.assertNotEqual(gt.norm_title("Title 1"), gt.norm_title("Title 2"))


class RunGateTest(tg.RunCase):
    """The F2-13 fixtures through a whole run: each blocked case, named in the log and the summary."""

    def setUp(self):
        super().setUp()
        self.cands[0]["abstract"] = "Segundo o protocolo, 120 crianças receberam 50 mg/kg/dia; 95% completaram."
        self.cfile.write_text(json.dumps({"today": TODAY.isoformat(), "candidates": self.cands}))

    def run_items(self, ranked: list[dict], **kw) -> tuple[int, list[dict], str]:
        code, _ = self.run_gen([self.search_ok(), tg.msg(tg.output(ranked, **kw))])
        log = json.loads((self.out / "selection.json").read_text()) if (self.out / "selection.json").exists() else []
        summary = (self.out / "summary.md").read_text()
        return code, log, summary

    def base(self) -> list[dict]:
        return [tg.item("artigo", 2), tg.item("diretriz", 3), tg.item("alerta", 4)]

    def assert_blocked(self, bad: dict, reason: str) -> None:
        code, log, summary = self.run_items(self.base() + [bad])
        self.assertEqual(code, 0)
        self.assertEqual(log[3]["dropped"], reason)
        self.assertNotIn("placed", log[3])
        self.assertIn(f"| 4 | {bad['categoria']} |", summary)
        self.assertIn(reason, summary)
        self.assertNotIn(tg.MARKER, summary)

    def test_off_list_url(self):
        self.assert_blocked(tg.item("noticia", 5, url="https://evil.example/x"),
                            "url: host evil.example is not an ADR-001 source (src/config/sources.json)")

    def test_tier2_url_not_in_the_search_results(self):
        self.assert_blocked(tg.item("noticia", 5, url="https://www.who.int/news/item/not-searched"),
                            "grounding: URL not among this run's search results")
        self.assert_blocked(tg.item("noticia", 5, url=tg.tier2_url("noticia", 5) + "/"),
                            "grounding: URL not among this run's search results")  # exact match only
        log = json.loads((self.out / "selection.json").read_text())
        self.assertNotIn("url", log[3])  # an ungrounded URL is model text: never logged

    def test_title_that_is_not_the_source_title(self):
        self.assert_blocked(tg.item("artigo", 1, tituloOriginal="Title 3"),
                            "grounding: tituloOriginal differs from the candidate's title")
        self.assert_blocked(tg.item("noticia", 5, tituloOriginal="Source noticia 6"),
                            "grounding: tituloOriginal differs from the search result's title")

    def test_unattributed_dose(self):
        self.assert_blocked(tg.item("artigo", 1, resultado="O grupo recebeu 50 mg/kg/dia."),
                            "content: unattributed dose in resultado")

    def test_dose_in_title_or_type(self):
        self.assert_blocked(tg.item("artigo", 1, titulo="Amoxicilina 50 mg/kg/dia"),
                            "content: unattributed dose in titulo")
        self.assert_blocked(tg.item("artigo", 1, tipo="ensaio com 50 mg/kg"),
                            "content: unattributed dose in tipo")

    def test_dose_in_a_tier2_item(self):
        self.assert_blocked(tg.item("noticia", 5, resultado="Segundo o documento, use 50 mg/kg/dia."),
                            "content: dose in a tier 2 item (resultado)")

    def test_attributed_dose_with_a_number_not_in_the_abstract(self):
        self.assert_blocked(tg.item("artigo", 1, resultado="Segundo o artigo, o grupo recebeu 80 mg/kg/dia."),
                            "content: 1 number(s) in resultado not in the abstract")

    def test_name(self):
        self.assert_blocked(tg.item("artigo", 1, limitacoes=f"Texto com {NAME}."),
                            "content: names check: limitacoes name #1")

    def test_name_in_a_url_keeps_the_url_out_of_the_log(self):
        url = tg.tier2_url("noticia", 5).replace("noticia-5", "fulano-ficticio")
        self.search_ok = lambda **kw: tg.msg(tg.NOTES, searches=4, model="claude-haiku-5-5",
                                             results=tg.RESULTS + [(url, "Source noticia 5")])
        self.assert_blocked(tg.item("noticia", 5, url=url), "content: names check: url name #1")
        self.assertNotIn("fulano", (self.out / "selection.json").read_text())
        self.assertNotIn("fulano", (self.out / "summary.md").read_text())

    def test_raw_html(self):
        self.assert_blocked(tg.item("artigo", 1, oQueFoiFeito="Coorte <b>grande</b>."),
                            "content: raw HTML in oQueFoiFeito")

    def test_unsupported_number(self):
        self.assert_blocked(tg.item("artigo", 1, resultado="Participaram 130 crianças."),
                            "content: 1 number(s) in resultado not in the abstract")

    def test_shortened_year_range_in_the_abstract(self):
        self.cands[0]["title"], self.cands[0]["abstract"] = BMJ_SOURCE.split(" PARTICIPANTS: ")
        self.cfile.write_text(json.dumps({"today": TODAY.isoformat(), "candidates": self.cands}))
        title = self.cands[0]["title"]
        code, log, _ = self.run_items(self.base() + [tg.item("artigo", 1, tituloOriginal=title, oQueFoiFeito=BMJ_SUMMARY)])
        self.assertEqual(code, 0)
        self.assertNotIn("dropped", log[3])
        self.assert_blocked(tg.item("artigo", 1, tituloOriginal=title, oQueFoiFeito="Nascidas entre 2000 e 2031."),
                            "content: 1 number(s) in oQueFoiFeito not in the abstract")
        ok = tg.item("artigo", 1, tituloOriginal=title)
        code, _, _ = self.run_items(self.base() + [ok], resumo="Coorte de crianças nascidas entre 2000 e 2021.")
        self.assertEqual(code, 0)  # the edition summary reads the placed article the same way
        code, _, summary = self.run_items(self.base() + [ok], resumo="Coorte de crianças nascidas entre 2000 e 2031.")
        self.assertEqual(code, generate.EXIT_NO_EDITION)
        self.assertIn("1 number(s) in resumo neither a date nor in a placed article", summary)

    def asthma(self) -> dict:
        self.cands[0]["title"], self.cands[0]["abstract"] = ASTHMA_TITLE, ASTHMA_ABSTRACT
        self.cfile.write_text(json.dumps({"today": TODAY.isoformat(), "candidates": self.cands}))
        return tg.item("artigo", 1, tituloOriginal=ASTHMA_TITLE, resultado=ASTHMA_RESULT)

    def test_a_number_the_abstract_writes_in_words(self):
        item = self.asthma()
        code, log, _ = self.run_items(self.base() + [item], resumo="Asma em 94 pacientes.")
        self.assertEqual(code, 0)
        self.assertNotIn("dropped", log[3])
        self.assertIn("placed", log[3])
        self.assert_blocked(item | {"resultado": ASTHMA_RESULT.replace("94", "49")},
                            "content: 1 number(s) in resultado not in the abstract")

    def test_a_date_in_the_abstract_grounds_no_other_number(self):
        self.cands[0]["abstract"] = "From December 8 to 30, 2020, 120 children were seen."
        self.cfile.write_text(json.dumps({"today": TODAY.isoformat(), "candidates": self.cands}))
        ok = tg.item("artigo", 1, resultado="De 8 a 30 de dezembro de 2020, 120 crianças.")
        code, log, _ = self.run_items(self.base() + [ok], resumo="Crianças vistas de 8 a 30 de dezembro de 2020.")
        self.assertEqual(code, 0)
        self.assertNotIn("dropped", log[3])
        code, _, _ = self.run_items(self.base() + [ok], resumo="De 8 a 30 de dezembro. Edição de 8 de dezembro de 2026.")
        self.assertEqual(code, 0)  # any date is free in the edition's own fields
        self.assert_blocked(ok | {"resultado": "Foram 30 casos em 120 crianças."},
                            "content: 1 number(s) in resultado not in the abstract")
        code, _, summary = self.run_items(self.base() + [ok], resumo="Foram 30 casos.")
        self.assertEqual(code, generate.EXIT_NO_EDITION)
        self.assertIn("1 number(s) in resumo neither a date nor in a placed article", summary)

    def test_a_tier2_title_reads_no_number_in_words(self):
        self.assertEqual(gt.title_ungrounded("94 casos", ["Ninety-four patients took part"], MAX_YEAR), 1)

    def test_tier2_number_other_than_a_date(self):
        self.assert_blocked(tg.item("alerta", 5, resultado="Foram 12 casos em 2026-11-20."),
                            "content: 1 number(s) other than a date in resultado")

    def titled(self, *titles: str, url: str = tg.tier2_url("noticia", 5)) -> dict:
        """The search returns news item 5 under each of these titles; its fields that ground it on the first."""
        found = [r for r in tg.RESULTS if r[0] != url] + [(url, t) for t in titles]
        self.search_ok = lambda **kw: tg.msg(tg.NOTES, searches=4, model="claude-haiku-5-5", results=found)
        return {"tituloOriginal": titles[0], "url": url}

    def test_tier2_title_number_in_the_source_title_is_placed(self):
        for source, titulo in ((SBP_2026, TITULO_2026), (SBP_5_ANOS, TITULO_5_ANOS)):
            with self.subTest(titulo=titulo):
                ok = tg.item("noticia", 5, titulo=titulo, **self.titled(source))
                code, log, _ = self.run_items(self.base() + [ok])
                self.assertEqual(code, 0)
                self.assertNotIn("dropped", log[3])
                self.assertIn("placed", log[3])
                self.assertIn(f"## {titulo}\n", (self.out / "2026-11-30-resumo.md").read_text())

    def test_tier2_title_number_not_in_the_source_title(self):
        why = "content: 1 number(s) in titulo neither a date nor in the source title"
        for titulo, titles in (("Crianças menores de 6 anos", [SBP_5_ANOS]),
                               ("Boletim com 30 casos", ["Boletim 2026-11-30"]),
                               ("Boletim com 30 casos", ["Boletim 30/11/2026"]),
                               ("Boletim com 30 casos", ["Boletim 2026/11/30"]),
                               (TITULO_5_ANOS, [SBP_2026, SBP_5_ANOS])):  # only the other result's title has the 5
            with self.subTest(titulo=titulo, titles=titles):
                self.assert_blocked(tg.item("noticia", 5, titulo=titulo, **self.titled(*titles)), why)

    def test_tier2_title_year_at_the_end_of_the_address_is_placed(self):
        ok = tg.item("diretriz", 5, titulo=TITULO_2026, **self.titled(SBP_NO_YEAR, url=SBP_2026_URL))
        code, log, _ = self.run_items(self.base() + [ok])
        self.assertEqual(code, 0)
        self.assertNotIn("dropped", log[3])
        self.assertIn("placed", log[3])
        text = (self.out / "2026-11-30-resumo.md").read_text()
        self.assertIn(f"## {TITULO_2026}\n", text)
        self.assertIn(f"Fonte: <{SBP_2026_URL}>", text)

    def test_tier2_title_number_the_address_does_not_give(self):
        why = "content: 1 number(s) in titulo neither a date nor in the source title"
        for titulo, url in (("Náuseas: atualização 2025", SBP_2026_URL), ("Boletim com 30 casos", SBP_2026_URL),
                            (TITULO_2026, "https://www.sbp.com.br/novo-documento-nauseas-e-vomitos-em-pediatria/"),
                            ("Boletim com 30 casos", "https://www.sbp.com.br/boletim-2026-11-30/"),
                            ("Boletim com 30 casos", "https://www.sbp.com.br/boletim-30-11-2026/"),
                            ("Boletim com 30 casos", "https://www.sbp.com.br/2026/11/30/boletim/")):
            with self.subTest(titulo=titulo, url=url):
                self.assert_blocked(tg.item("noticia", 5, titulo=titulo, **self.titled(SBP_NO_YEAR, url=url)), why)

    def test_the_year_of_the_address_passes_no_dose_and_no_other_field(self):
        source = self.titled(SBP_NO_YEAR, url=SBP_2026_URL)
        for dose in ("2026 mg/kg/dia", "50 mg/24h", "5 mg/min", "2026 UI/semana"):
            with self.subTest(dose=dose):
                self.assert_blocked(tg.item("noticia", 5, titulo=f"Tratamento com {dose}", **source),
                                    "content: dose in a tier 2 item (titulo)")
        for f in ("tipo", "fonte", "porqueImporta", "oQueFoiFeito", "resultado", "limitacoes"):
            with self.subTest(field=f):
                self.assert_blocked(tg.item("noticia", 5, titulo=TITULO_2026, **source, **{f: "Atualização 2026."}),
                                    f"content: 1 number(s) other than a date in {f}")

    def test_tier2_title_is_read_against_the_raw_source_title_not_the_models_copy(self):
        self.titled("Surto de COVID-19")
        self.assert_blocked(tg.item("noticia", 5, titulo="Surto com 19 casos", tituloOriginal="Surto de COVID 19"),
                            "content: 1 number(s) in titulo neither a date nor in the source title")

    def test_source_title_number_outside_the_tier2_title_still_drops(self):
        for f in ("tipo", "fonte", "porqueImporta", "oQueFoiFeito", "resultado", "limitacoes"):
            with self.subTest(field=f):
                self.assert_blocked(tg.item("noticia", 5, **self.titled(SBP_5_ANOS), **{f: "Menores de 5 anos."}),
                                    f"content: 1 number(s) other than a date in {f}")

    def test_dose_in_a_tier2_title_drops_even_when_the_source_title_has_it(self):
        for dose in ("50 mg/kg/dia", "10 mg/24h", "5 mg/min", "50.000 UI/semana"):
            with self.subTest(dose=dose):
                title = f"Tratamento com {dose}"
                self.assert_blocked(tg.item("noticia", 5, titulo=title, **self.titled(title)),
                                    "content: dose in a tier 2 item (titulo)")

    def test_the_job_always_gives_the_gate_a_tier2_source_title(self):
        calls = []
        real = gt.Gate.content_reason

        def spy(g, item, source, titles):
            calls.append((item["categoria"], titles))
            return real(g, item, source, titles)

        empty = tg.item("noticia", 5, titulo="Menores de 5 anos", **self.titled("—"))
        with mock.patch.object(gt.Gate, "content_reason", spy):
            _, log, _ = self.run_items(self.base() + [empty])
        self.assertEqual(log[3]["dropped"], "content: 1 number(s) in titulo neither a date nor in the source title")
        tier2 = [titles for categoria, titles in calls if categoria != "artigo"]
        self.assertEqual(len(tier2), 3)
        self.assertTrue(all(tier2))

    def test_attributed_dose_with_numbers_in_the_abstract_passes(self):
        ok = tg.item("artigo", 1, resultado="Segundo o artigo, 120 crianças receberam 50 mg/kg/dia; 95% completaram.")
        code, log, _ = self.run_items(self.base() + [ok])
        self.assertEqual(code, 0)
        self.assertNotIn("dropped", log[3])
        self.assertIn("50 mg/kg/dia", (self.out / "2026-11-30-resumo.md").read_text())

    def run_full(self, resultado: str) -> tuple[int, dict, str]:
        self.cands[0]["abstract"] = FULL_ABSTRACT
        self.cfile.write_text(json.dumps({"today": TODAY.isoformat(), "candidates": self.cands}))
        code, log, _ = self.run_items(self.base() + [tg.item("artigo", 1, resultado=resultado)])
        return code, log[3], (self.out / "2026-11-30-resumo.md").read_text()

    def test_a_fuller_result_is_placed_on_one_escaped_line(self):
        code, row, text = self.run_full(FULL_RESULT)
        self.assertEqual(code, 0)
        self.assertNotIn("dropped", row)
        self.assertIn("placed", row)
        line = next(x for x in text.splitlines() if x.startswith("**Resultado:** O desfecho primário"))
        self.assertTrue(line.endswith("internações em UTI."))
        self.assertIn("IC 95% \\[0,77-1,56\\]", line)
        self.assertIn("13 (\\<1%)", line)
        self.assertIn("≥150 mGy", line)

    def test_one_figure_outside_the_abstract_still_drops_a_fuller_result(self):
        _, row, text = self.run_full(FULL_RESULT.replace("15,7%", "15,8%"))
        self.assertEqual(row["dropped"], "content: 1 number(s) in resultado not in the abstract")
        self.assertNotIn("271/1.667", text)

    def test_a_birth_weight_needs_the_attribution_of_a_dose(self):
        _, row, _ = self.run_full("O peso médio ao nascer foi de 2.641 g.")
        self.assertEqual(row["dropped"], "content: unattributed dose in resultado")
        _, row, _ = self.run_full("Segundo o artigo, o peso médio ao nascer foi de 2.641 g.")
        self.assertNotIn("dropped", row)

    def test_a_derived_bound_in_the_edition_summary_stops_the_edition(self):
        self.cands[0]["abstract"] = "Children aged 6 to <12 years."
        self.cfile.write_text(json.dumps({"today": TODAY.isoformat(), "candidates": self.cands}))
        for resumo, want in (("Estudo com crianças de 6 a 11 anos.", generate.EXIT_NO_EDITION),
                             ("Estudo com crianças de 6 a menos de 12 anos.", 0)):
            with self.subTest(resumo=resumo):
                code, _, summary = self.run_items(self.base() + [tg.item("artigo", 1)], resumo=resumo)
                self.assertEqual(code, want)
                self.assertEqual("number(s) in resumo" in summary, want != 0)

    def test_fewer_than_the_minimum_left_gives_no_edition(self):
        bad = [tg.item("artigo", 1, resultado="Recebeu 50 mg/kg."), tg.item("noticia", 5, resultado="12 casos.")]
        code, log, summary = self.run_items([tg.item("artigo", 2), tg.item("diretriz", 3)] + bad)
        self.assertEqual(code, generate.EXIT_NO_EDITION)
        self.assertFalse(any(f.endswith("-resumo.md") for f in self.files()))
        self.assertNotIn("pr-body.md", self.files())
        self.assertEqual(sum("dropped" in r for r in log), 2)
        self.assertIn("| Dropped rank | Category | URL | Reason |", summary)

    def test_edition_fields_go_through_the_gate(self):
        for kw, reason in ((dict(resumo="Inclui 50 mg/kg/dia."), "dose in resumo"),
                           (dict(titulo=f"Edição de {NAME}"), "names check: titulo name #1"),
                           (dict(resumo="Sete itens com 42 crianças."), "number(s) in resumo"),
                           (dict(titulo="Edição <i>x</i>"), "raw HTML in titulo")):
            with self.subTest(reason=reason):
                code, _, summary = self.run_items(self.base() + [tg.item("artigo", 1)], **kw)
                self.assertEqual(code, generate.EXIT_NO_EDITION)
                self.assertIn(reason, summary)
                self.assertFalse(any(f.endswith("-resumo.md") for f in self.files()))
        code, _, _ = self.run_items(self.base() + [tg.item("artigo", 1)], resumo="Edição de 30/11/2026 com 120 crianças.")
        self.assertEqual(code, 0)  # a date, and a number of a placed article

    def test_failing_link_drops_the_item(self):
        self.links = tg.FakeLinks({tg.tier2_url("noticia", 5): "page answered 404"})
        code, log, summary = self.run_items(self.base() + [tg.item("noticia", 5)])
        self.assertEqual(code, 0)
        self.assertEqual(log[3]["dropped"], "link: page answered 404")
        self.assertIn("link: page answered 404", summary)
        self.assertEqual(len(self.links.checked), 4)  # links are checked on items that passed the gate

    def test_redirect_to_a_login_page_drops_the_item_and_the_edition_opens(self):
        # The job's own link check over a fake web (PDL-176): the members' page adds its slash, then asks for a login.
        web = tr.FakeWeb({tg.tier2_url("diretriz", 3): "200", tg.tier2_url("alerta", 4): "200",
                          tr.MEMBERS: ("301", tr.MEMBERS + "/"),
                          tr.MEMBERS + "/": ("302", tr.LOGIN),
                          **{f"https://doi.org/api/handles/10.1000/test.{n}": "200" for n in (1, 2)}})
        self.links = lk.Links(SOURCES, answer=web, fetch=lambda url: efetch_xml(url.split("id=")[1].split("&")[0]))
        title = "Rinite alérgica"
        items = self.base() + [tg.item("artigo", 1), tg.item("noticia", 5, url=tr.MEMBERS, tituloOriginal=title)]
        search = tg.msg(tg.NOTES, searches=4, model="claude-haiku-5-5", results=[*tg.RESULTS, (tr.MEMBERS, title)])
        code, _ = self.run_gen([search, tg.msg(tg.output(items))])
        self.assertEqual(code, 0)
        self.assertIn(tr.MEMBERS + "/", web.urls)
        log = json.loads((self.out / "selection.json").read_text())
        self.assertEqual([r.get("dropped") for r in log], [None] * (len(items) - 1) + [f"link: {tr.TO_LOGIN}"])
        self.assertIn(f"link: {tr.TO_LOGIN}", (self.out / "summary.md").read_text())
        edition_file, = self.out.glob("*-resumo.md")
        self.assertNotIn(tr.MEMBERS, edition_file.read_text())

    def test_page_fda_refuses_to_show_is_placed_and_named(self):
        title = "FDA alert"
        web = tr.FakeWeb({tg.tier2_url("diretriz", 3): "200", tg.tier2_url("alerta", 4): "200",
                          "https://doi.org/api/handles/10.1000/test.2": "200", tr.FDA: ("302", tr.FDA_BLOCK)})
        self.links = lk.Links(SOURCES, answer=web, fetch=lambda url: efetch_xml(url.split("id=")[1].split("&")[0]))
        search = tg.msg(tg.NOTES, searches=4, model="claude-haiku-5-5", results=[*tg.RESULTS, (tr.FDA, title)])
        items = [tg.item("artigo", 2), tg.item("diretriz", 3), tg.item("alerta", 5, url=tr.FDA, tituloOriginal=title)]
        code, _ = self.run_gen([search, tg.msg(tg.output(items))])
        self.assertEqual(code, 0)
        self.assertIn(tr.FDA, web.urls)
        self.assertNotIn(tr.FDA_BLOCK, web.urls)
        self.assertIn(f"- rank 3: {tr.FDA_NOTE}", (self.out / "summary.md").read_text())
        edition_file, = self.out.glob("*-resumo.md")
        self.assertIn(tr.FDA, edition_file.read_text())

    def test_missing_names_stops_before_any_request(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            code, fake = self.run_gen([self.search_ok(), tg.msg(tg.output(self.base()))])
        self.assertEqual((code, fake.requests), (generate.EXIT_SETUP, []))
        self.assertIn("names check", json.loads((self.out / "metrics.json").read_text())["outcome"])

    def test_write_request_carries_the_search_results_and_its_bound_grows(self):
        found = [{"url": u, "title": t} for u, t in tg.RESULTS]
        bare = generate.build_write_request(tg.GEN, tg.POSTS, self.cands, tg.NOTES, TODAY, [])
        full = generate.build_write_request(tg.GEN, tg.POSTS, self.cands, tg.NOTES, TODAY, found)
        block = full["messages"][0]["content"].split("<search_results>\n", 1)[1].split("\n</search_results>", 1)[0]
        self.assertEqual(json.loads(block), found)
        self.assertGreater(generate.request_chars(full), generate.request_chars(bare) + 1000)
        self.assertIn("tituloOriginal", generate.write_prompt(tg.GEN, tg.POSTS))

    def test_no_model_text_in_any_report_when_items_drop(self):
        bad = [tg.item("artigo", 1, resultado=f"Recebeu 50 mg/kg {tg.MARKER}."),
               tg.item("noticia", 5, resultado=f"12 casos {tg.MARKER}.", tituloOriginal=f"x {tg.MARKER}")]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code, _ = self.run_gen([self.search_ok(), tg.msg(tg.output(self.base() + bad))])
        self.assertEqual(code, 0)
        for name in ("metrics.json", "summary.md", "pr-body.md", "selection.json"):
            self.assertNotIn(tg.MARKER, (self.out / name).read_text(), name)
        self.assertNotIn(tg.MARKER, buf.getvalue())


XML = """<?xml version="1.0"?><PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>{pmid}</PMID><Article>
<ArticleTitle>{title}</ArticleTitle><Abstract><AbstractText>{abstract}</AbstractText></Abstract></Article>
</MedlineCitation><PubmedData><History><PubMedPubDate PubStatus="entrez"><Year>2026</Year><Month>11</Month>
<Day>20</Day></PubMedPubDate></History><ArticleIdList><ArticleId IdType="doi">{doi}</ArticleId></ArticleIdList>
</PubmedData></PubmedArticle></PubmedArticleSet>"""


def efetch_xml(pmid: str, doi: str = "10.1000/test.1", title: str = "Title 1",
               abstract: str = "Abstract with 12 children.") -> bytes:
    return XML.format(pmid=pmid, doi=doi, title=title, abstract=abstract).encode()


class Recorder:
    """A fake `status` or `fetch`: answers from a list, one per call, and records the URLs."""

    def __init__(self, *answers):
        self.answers, self.urls = list(answers), []

    def __call__(self, url):
        self.urls.append(url)
        a = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(a, Exception):
            raise a
        return a


class LinksTest(unittest.TestCase):
    def links(self, status=None, fetch=None) -> lk.Links:
        status = status or Recorder("200")
        return lk.Links(SOURCES, answer=lambda url: (status(url), None), fetch=fetch or Recorder(b""))

    def test_page_that_fails_is_retried_once_then_dropped(self):
        status = Recorder("404")
        self.assertEqual(self.links(status).page("https://www.who.int/x"), ("page answered 404", None))
        self.assertEqual(len(status.urls), 2)

    def test_page_that_recovers_on_retry_passes(self):
        status = Recorder("URLError", "200")
        self.assertEqual(self.links(status).page("https://www.who.int/x"), (None, None))
        self.assertEqual(len(status.urls), 2)

    def test_host_that_refuses_scripts_passes_and_is_named(self):
        for url in ("https://www.cdc.gov/x", "https://publications.aap.org/pediatrics/x"):
            status = Recorder("403")
            why, note = self.links(status).page(url)
            self.assertIsNone(why)
            self.assertIn("refused the script (403)", note)
            self.assertEqual(len(status.urls), 1)

    def test_403_elsewhere_drops(self):
        status = Recorder("403")
        self.assertEqual(self.links(status).page("https://www.who.int/x"), ("page answered 403", None))
        self.assertEqual(len(status.urls), 2)
        self.assertEqual(self.links(Recorder("404")).page("https://www.cdc.gov/x")[0], "page answered 404")

    def test_doi_checked_at_the_handle_api(self):
        status = Recorder("404")
        self.assertIn("DOI not registered", self.links(status).doi("10.1000/test.1"))
        self.assertEqual(status.urls, ["https://doi.org/api/handles/10.1000/test.1"] * 2)
        self.assertIsNone(self.links(Recorder("200")).doi("10.1000/test.1"))

    def test_pmid_resolves_through_efetch(self):
        fetch = Recorder(efetch_xml("40000001"))
        why, rec = self.links(fetch=fetch).record("40000001")
        self.assertIsNone(why)
        self.assertEqual(rec["abstract"], "Abstract with 12 children.")
        self.assertIn("efetch.fcgi", fetch.urls[0])
        fetch = Recorder(collect.FetchError("HTTP 500"))
        self.assertIn("PMID did not resolve", self.links(fetch=fetch).record("40000001")[0])
        self.assertEqual(len(fetch.urls), 2)
        self.assertEqual(self.links().record("abc")[0], "not a PMID")

    def test_doi_to_pmid_through_esearch(self):
        fetch = Recorder(json.dumps({"esearchresult": {"idlist": ["40000001"]}}).encode())
        self.assertEqual(self.links(fetch=fetch).pmid_for_doi("10.1000/test.1"), (None, "40000001"))
        self.assertIn("esearch.fcgi", fetch.urls[0])
        empty = Recorder(json.dumps({"esearchresult": {"idlist": []}}).encode())
        self.assertIn("DOI not found", self.links(fetch=empty).pmid_for_doi("10.1000/x")[0])

    def test_job_check_of_an_article_uses_its_candidate(self):
        status, fetch = Recorder("200"), Recorder(efetch_xml("40000001"))
        c = tg.cand(1)
        why, _ = self.links(status, fetch).check(tg.item("artigo", 1), c)
        self.assertIsNone(why)
        self.assertEqual(status.urls, ["https://doi.org/api/handles/10.1000/test.1"])
        no_doi = dict(c, doi="", url="https://pubmed.ncbi.nlm.nih.gov/40000001/")
        status = Recorder("200")
        self.assertIsNone(self.links(status, Recorder(efetch_xml("40000001"))).check(tg.item("artigo", 1), no_doi)[0])
        self.assertEqual(status.urls, [])  # no DOI: the PMID alone


class FakeCILinks:
    def __init__(self, records: dict[str, dict], pages: dict[str, tuple] | None = None):
        self.records, self.pages, self.calls = records, pages or {}, []

    def doi(self, doi):
        self.calls.append(("doi", doi))
        return None

    def pmid_for_doi(self, doi):
        self.calls.append(("esearch", doi))
        return None, {"10.1000/test.1": "40000001", "10.1000/test.2": "40000002"}[doi]

    def record(self, pmid):
        self.calls.append(("record", pmid))
        return (None, self.records[pmid]) if pmid in self.records else ("PMID did not resolve", None)

    def page(self, url):
        self.calls.append(("page", url))
        return self.pages.get(url, (None, None))


class CheckContentTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.records = {"40000001": {"pmid": "40000001", "title": "Title 1",
                                     "abstract": "Segundo o protocolo, 120 crianças receberam 50 mg/kg/dia."},
                        "40000002": {"pmid": "40000002", "title": "Title 2", "abstract": "Abstract with 12 children."}}

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, items: list[dict], name: str = "2026-11-30-resumo.md", **resp) -> Path:
        r = {"titulo": "Edição", "resumo": "Resumo da edição."} | resp
        dated = [dict(it, publicadoEm=it["publicadoEm"] or "2026-11-25") for it in items]  # the job sets it
        md = edition.render(r, [{k: edition.one_line(it[k]) for k in edition.ITEM_FIELDS} for it in dated], TODAY)
        path = self.dir / name
        path.write_text(md, encoding="utf-8")
        return path

    def items(self, **first) -> list[dict]:
        a = tg.item("artigo", 1, **({"resultado": "Segundo o artigo, 120 crianças receberam 50 mg/kg/dia."} | first))
        b = tg.item("artigo", 2, porqueImporta="Importa *muito* em [crianças]: 12 delas.")
        return [a, b, tg.item("alerta", 4)]

    def run_check(self, *argv, links=None) -> tuple[int, str]:
        err, self.stdout = io.StringIO(), io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(self.stdout):
            code = cc.main([str(self.dir), *argv], links=links)
        return code, err.getvalue()

    def test_clean_edition_passes_offline_and_online(self):
        self.write(self.items())
        self.assertEqual(self.run_check()[0], 0)
        links = FakeCILinks(self.records)
        self.assertEqual(self.run_check("--online", "2026-11-30-resumo.md", links=links)[0], 0)
        self.assertIn(("esearch", "10.1000/test.1"), links.calls)
        self.assertIn(("page", tg.tier2_url("alerta", 4)), links.calls)

    def test_generated_file_parses_back_with_escapes_removed(self):
        path = self.write(self.items())
        fm = vp.read_frontmatter(path)[0]
        items, problems = cc.items_with_text(fm, cc.body_of(path.read_text()))
        self.assertEqual(problems, [])
        self.assertEqual(items[1]["porqueImporta"], "Importa *muito* em [crianças]: 12 delas.")
        self.assertIn("\\*muito\\*", path.read_text())  # escaped in the file, read back plain

    def test_unattributed_dose_fails_the_pr(self):
        self.write(self.items(resultado="O grupo recebeu 50 mg/kg/dia."))
        code, err = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("artigos[0]: content: unattributed dose in resultado", err)
        self.assertNotIn("50 mg", err)

    def test_tier2_number_and_raw_html_fail_offline(self):
        self.write(self.items()[:2] + [tg.item("alerta", 4, resultado="Foram 12 casos.")])
        self.assertIn("other than a date", self.run_check()[1])
        self.write(self.items(), resumo="Resumo <b>x</b>.")
        self.assertIn("edition fields: raw HTML in resumo", self.run_check()[1])

    def test_tier2_title_number_passes_and_is_named(self):
        self.write(self.items()[:2] + [tg.item("alerta", 4, titulo=TITULO_2026)])
        note = "note: 2026-11-30-resumo.md: artigos[2]: number in a tier 2 titulo, checked only by the generation job"
        for argv, links in (((), None), (("--online", "2026-11-30-resumo.md"), FakeCILinks(self.records))):
            with self.subTest(argv=argv):
                self.assertEqual(self.run_check(*argv, links=links), (0, ""))
                self.assertIn(note, self.stdout.getvalue())
        self.write(self.items())
        self.run_check()
        self.assertNotIn("note:", self.stdout.getvalue())

    def test_tier2_title_year_the_address_gives_needs_no_note(self):
        for titulo, url, noted in ((TITULO_2026, SBP_2026_URL, False), ("Náuseas: atualização 2025", SBP_2026_URL, True),
                                   ("5 anos: atualização 2026", SBP_2026_URL, True),
                                   (TITULO_2026, "https://www.sbp.com.br/nauseas/", True)):
            self.write(self.items()[:2] + [tg.item("alerta", 4, titulo=titulo, url=url)])
            for argv, links in (((), None), (("--online", "2026-11-30-resumo.md"), FakeCILinks(self.records))):
                with self.subTest(titulo=titulo, url=url, argv=argv):
                    self.assertEqual(self.run_check(*argv, links=links), (0, ""))
                    self.assertEqual("number in a tier 2 titulo" in self.stdout.getvalue(), noted)
        self.write(self.items()[:2] + [tg.item("alerta", 4, titulo="Tratamento com 2026 mg/kg/dia", url=SBP_2026_URL)])
        self.assertIn("artigos[2]: content: dose in a tier 2 item (titulo)", self.run_check()[1])

    def test_tier2_title_dose_still_fails(self):
        self.write(self.items()[:2] + [tg.item("alerta", 4, titulo="Tratamento com 50 mg/kg/dia")])
        code, err = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("artigos[2]: content: dose in a tier 2 item (titulo)", err)

    def test_numbers_checked_against_the_refetched_abstract_online_only(self):
        self.write(self.items(resultado="Segundo o artigo, 130 crianças receberam 50 mg/kg/dia."))
        self.assertEqual(self.run_check()[0], 0)  # offline: no abstract to check against
        code, err = self.run_check("--online", "2026-11-30-resumo.md", links=FakeCILinks(self.records))
        self.assertEqual(code, 1)
        self.assertIn("artigos[0]: content: 1 number(s) in resultado not in the abstract", err)

    def test_shortened_year_range_in_the_refetched_abstract(self):
        title, abstract = BMJ_SOURCE.split(" PARTICIPANTS: ")
        rec = self.records["40000001"]
        rec |= {"title": title, "abstract": f"{rec['abstract']} {abstract}"}  # the item's resultado needs the rest
        self.write(self.items(oQueFoiFeito=BMJ_SUMMARY))
        self.assertEqual(self.run_check("--online", "2026-11-30-resumo.md", links=FakeCILinks(self.records)), (0, ""))
        self.write(self.items(oQueFoiFeito="Nascidas entre 2000 e 2031."))
        code, err = self.run_check("--online", "2026-11-30-resumo.md", links=FakeCILinks(self.records))
        self.assertEqual(code, 1)
        self.assertIn("artigos[0]: content: 1 number(s) in oQueFoiFeito not in the abstract", err)

    def test_number_in_words_and_date_in_the_refetched_abstract(self):
        """The PR reads the abstract as the job does (PDL-259), an abstract that opens with the number included."""
        rec = self.records["40000001"]
        online = ("--online", "2026-11-30-resumo.md")
        for title, abstract in ((ASTHMA_TITLE, ASTHMA_ABSTRACT), ("Asthma", ASTHMA_ABSTRACT.partition("RESULTS: ")[2])):
            rec |= {"title": title, "abstract": f"{abstract} Seen until December 8, 2020."}
            for text, code in ((ASTHMA_RESULT, 0), (ASTHMA_RESULT.replace("94", "49"), 1),
                               (f"{ASTHMA_RESULT} Até 8 de dezembro de 2020.", 0), (f"{ASTHMA_RESULT} Houve 8 casos.", 1)):
                with self.subTest(title=title, text=text[-30:], code=code):
                    self.write(self.items(resultado=text))
                    got, err = self.run_check(*online, links=FakeCILinks(self.records))
                    self.assertEqual(got, code, err)
                    self.assertEqual("artigos[0]: content: 1 number(s) in resultado not in the abstract" in err, bool(code))

    def test_pubmed_url_resolves_its_pmid_directly(self):
        items = self.items()
        items[1]["url"] = "https://pubmed.ncbi.nlm.nih.gov/40000002/"
        self.write(items)
        links = FakeCILinks(self.records)
        self.assertEqual(self.run_check("--online", "2026-11-30-resumo.md", links=links)[0], 0)
        self.assertIn(("record", "40000002"), links.calls)
        self.assertNotIn(("esearch", "10.1000/test.2"), links.calls)

    def test_failing_link_fails_the_pr(self):
        self.write(self.items())
        links = FakeCILinks(self.records, {tg.tier2_url("alerta", 4): ("page answered 404", None)})
        code, err = self.run_check("--online", "2026-11-30-resumo.md", links=links)
        self.assertEqual(code, 1)
        self.assertIn("artigos[2]: link: page answered 404", err)

    def test_redirect_to_a_login_page_fails_the_pr(self):
        self.write(self.items())
        url = tg.tier2_url("alerta", 4)
        web = tr.FakeWeb({url: ("302", "https://www.who.int/login")})
        links = FakeCILinks(self.records)
        links.page = lk.Links(SOURCES, answer=web, fetch=tr.no_fetch).page
        code, err = self.run_check("--online", "2026-11-30-resumo.md", links=links)
        self.assertEqual((code, web.urls), (1, [url]))
        self.assertIn(f"artigos[2]: link: {tr.TO_LOGIN}\n", err)

    def test_page_fda_refuses_to_show_passes_the_pr_and_its_own_404_fails(self):
        items = self.items()
        items[2]["url"] = tr.FDA
        self.write(items)
        links = FakeCILinks(self.records)
        links.page = lk.Links(SOURCES, answer=tr.FakeWeb({tr.FDA: ("302", tr.FDA_BLOCK)}), fetch=tr.no_fetch).page
        self.assertEqual(self.run_check("--online", "2026-11-30-resumo.md", links=links), (0, ""))
        self.assertIn(f"note: 2026-11-30-resumo.md: artigos[2]: {tr.FDA_NOTE}", self.stdout.getvalue())
        links.page = lk.Links(SOURCES, answer=tr.FakeWeb({tr.FDA: "404"}), fetch=tr.no_fetch).page
        code, err = self.run_check("--online", "2026-11-30-resumo.md", links=links)
        self.assertEqual(code, 1)
        self.assertIn("artigos[2]: link: page answered 404", err)

    def test_sections_that_do_not_map_fail(self):
        path = self.write(self.items())
        text = path.read_text()
        path.write_text(text.replace(f"Fonte: <{tg.tier2_url('alerta', 4)}>", ""), encoding="utf-8")
        self.assertIn("artigos[2]: no body section with its URL", self.run_check()[1])
        path.write_text(text + "\n## Extra\n\n**Resultado:** x\n\nFonte: <https://www.who.int/x>\n", encoding="utf-8")
        self.assertIn("1 body section(s) map to no item", self.run_check()[1])
        path.write_text(text.replace("**Resultado:**", "Resultado:"), encoding="utf-8")
        self.assertIn("a line outside the generated format", self.run_check()[1])

    def test_body_text_the_site_shows_is_all_checked(self):
        path = self.write(self.items())
        text = path.read_text()
        # An opening, a heading or a second label line that the frontmatter does not hold.
        path.write_text(text.replace("\nResumo da edição.\n", "\nDar 10 mg/kg a 99 crianças.\n"), encoding="utf-8")
        self.assertIn("the opening paragraph differs from resumo", self.run_check()[1])
        heading = "## " + edition.md(self.items()[2]["titulo"])
        path.write_text(text.replace(heading, "## Dose 10 mg/kg"), encoding="utf-8")
        self.assertIn("artigos[2]: body heading differs from titulo", self.run_check()[1])
        first = text.index("**Resultado:**")
        path.write_text(text[:first] + "**Resultado:** Dar 10 mg/kg a 99 crianças.\n" + text[first:], encoding="utf-8")
        self.assertIn("a line outside the generated format", self.run_check()[1])

    def test_off_list_url_is_never_fetched(self):
        items = self.items()
        items[2]["url"] = "https://evil.example/x"
        self.write(items)
        links = FakeCILinks(self.records)
        code, err = self.run_check("--online", "2026-11-30-resumo.md", links=links)
        self.assertEqual(code, 1)
        self.assertIn("artigos[2]: link: url host evil.example is not an ADR-001 source", err)
        self.assertNotIn(("page", "https://evil.example/x"), links.calls)

    def test_withdrawn_edition_is_not_checked(self):
        path = self.write(self.items(resultado="O grupo recebeu 50 mg/kg/dia."))
        path.write_text(path.read_text().replace("status: publicado", "status: retirado\nmotivoRetirada: x"),
                        encoding="utf-8")
        self.assertEqual(self.run_check()[0], 0)

    def comment(self, *texts, uf="SP", status="publicado") -> Path:
        """The edition with these reader comments on its first item (PDL-160)."""
        path = self.write(self.items())
        fm, body = vp.read_frontmatter(path)[0], cc.body_of(path.read_text(encoding="utf-8"))
        fm["artigos"][0]["comentarios"] = [{"texto": t, "uf": uf} for t in texts]
        fm |= {"status": status} | ({"motivoRetirada": "x"} if status == "retirado" else {})
        path.write_text(f"---\n{yaml.safe_dump(fm, sort_keys=False, allow_unicode=True)}---\n{body}", encoding="utf-8")
        return path

    def test_reader_comments_are_checked_and_never_printed(self):
        self.comment("Os 120 casos ajudam, e atendo 300 por ano.", "Boa síntese.")
        self.assertEqual(self.run_check(), (0, ""))
        for text, why in (("Uso 50 mg/kg/dia, segundo o artigo.", "dose"), ("Sou Maria Silva.", "2 name-like word(s)"),
                          ("Atendo em Recife.", "1 name-like word(s)"), ("Veja www.exemplo.invalid", "link or contact"),
                          ("Vi em 12/03/2026.", "date with its day")):
            for status in ("publicado", "retirado"):
                with self.subTest(text=text, status=status):
                    self.comment("Boa síntese.", text, status=status)
                    code, err = self.run_check()
                    self.assertEqual(code, 1)
                    self.assertIn(f"2026-11-30-resumo.md: artigos[0].comentarios[1]: {why}\n", err)
                    self.assertNotIn(text.split()[-1], err)

    def test_reader_comment_shape_fails_here_too(self):
        self.comment("Boa síntese.", uf="Recife")
        code, err = self.run_check()
        self.assertEqual(code, 1)
        self.assertIn("artigos[0].comentarios[0].uf: must be a state", err)
        self.assertNotIn("Recife", err)

    def test_dry_run_edition_passes(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, tg.NAMES_ENV):
            out = Path(tmp) / "out"
            fixtures = ROOT / "tests/fixtures/generation"
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(generate.main(["--replies", str(fixtures), "--candidates",
                                                str(fixtures / "candidates.json"), "--out", str(out),
                                                "--posts", tmp]), 0)
            for p in out.glob("*-resumo.md"):
                (self.dir / p.name).write_text(p.read_text(), encoding="utf-8")
        self.assertEqual(self.run_check()[0], 0)


if __name__ == "__main__":
    unittest.main()
