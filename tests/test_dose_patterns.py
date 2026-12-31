"""The dose pattern list in src/config/dose-patterns.json (F1-04).

The site marks each match with "confira no artigo" (src/markdown/mark-doses.ts,
JavaScript) and F2-13's dose screen reuses the same file from Python, so every
case runs through Python `re` and through Node with the flags mark-doses.ts uses.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import test_gate as tgate  # helpers only: its test classes are not re-exported

CONFIG = Path(__file__).resolve().parent.parent / "src" / "config" / "dose-patterns.json"

# Text -> the matches expected, in order.
CASES: dict[str, list[str]] = {
    "recebeu 50 mg/kg/dia por 7 dias": ["50 mg/kg/dia"],
    "recebeu 12 miligramas por quilo": ["12 miligramas"],  # F2-13: units written out
    "1 grama ao dia e 5 mililitros": ["1 grama", "5 mililitros"],
    "10 microgramas/kg": ["10 microgramas/kg"],
    "10 gramas/dL": [],  # a concentration
    "100 gramatura": [],
    "usou 10–15 mg/kg/dose no braço": ["10–15 mg/kg/dose"],
    "de 5 a 10 mg/kg": ["5 a 10 mg/kg"],
    "uma dose de 12,5 mg.": ["12,5 mg"],
    "1.000 UI ao dia": ["1.000 UI"],
    "20 mL/kg em bolus": ["20 mL/kg"],
    "2 mEq/kg/dia": ["2 mEq/kg/dia"],
    "100 µg": ["100 µg"],
    "250 mg/m² por ciclo": ["250 mg/m²"],
    "0,1 mg/kg/h": ["0,1 mg/kg/h"],
    "40 MG/KG/DIA": ["40 MG/KG/DIA"],
    "50 mg/kg/dias": ["50 mg/kg/dias"],
    "50 mg/kg/24h": ["50 mg/kg/24h"],
    "10 mg/kg/8 h": ["10 mg/kg/8 h"],
    "5 mg/kg/day": ["5 mg/kg/day"],
    "2 mg/kg/min": ["2 mg/kg/min"],
    "5 mcg/kg/min": ["5 mcg/kg/min"],
    "10 mg/kg/vez": ["10 mg/kg/vez"],
    "5 mg/kg/semana": ["5 mg/kg/semana"],
    "15 mg/kg/tomada": ["15 mg/kg"],
    "15 mg/kg e 1 g/dia": ["15 mg/kg", "1 g/dia"],
    # PDL-193: no zero before the decimal point.
    "recebeu .5 mg/kg": [".5 mg/kg"],
    ".5-.8 mg": [".5-.8 mg"],
    ".5–.8 mg/kg/dia": [".5–.8 mg/kg/dia"],
    "de .5 a .8 mg": [".5 a .8 mg"],
    ".5-8 mg": [".5-8 mg"],
    "0.5-.8 mg": ["0.5-.8 mg"],
    "(.5 mg/kg)": [".5 mg/kg"],
    ".5 mg/kg/24h e .1 mcg/kg/min": [".5 mg/kg/24h", ".1 mcg/kg/min"],
    ".5 g/semana": [".5 g/semana"],
    "0,5 mg/kg": ["0,5 mg/kg"],
    "0.5 mg/kg": ["0.5 mg/kg"],
    "12.5 mg": ["12.5 mg"],
    ".5/.8 mg": [".8 mg"],
    # A full stop, not a decimal mark. Only a second bare decimal or a whole number after it is read.
    "fim.5 mg": [],
    "(RSV).5 mg": [],
    "fase 2a.5 mg/kg": [],
    "v .18.2 mg": [],
    "fim.5-8 mg": ["8 mg"],
    "fim.5-.8 mg": [".8 mg"],
    "fim.5 a .8 mg": [".8 mg"],
    "fim.5,.8 mg": [".8 mg"],
    "fim.2026-11-30 e .30/11/2026 e .2026/11/30": [],
    # Not doses.
    ".5 g/dL": [],
    ".5-.8 g/dL": [],
    ".5 mg/mL": [],
    ".5 mmol/L": [],
    "Participaram 120 crianças": [],
    "95% completaram": [],
    "hemoglobina de 10 g/dL": [],
    "sódio de 140 mmol/L": [],
    "potássio de 4 mEq/L": [],
    "suspensão de 50 mg/mL": [],
    "publicado em 2026": [],
    "três doses da vacina": [],
    "posologia habitual": [],
    "um valor de 12,5": [],
    "IMC 18 kg/m²": [],
    "10 mgé": [],
    "áé5 mg": [],
    "５０ mg": [],
}

NODE = """
const fs = require("fs");
const [config, cases] = process.argv.slice(1).map((p) => JSON.parse(fs.readFileSync(p, "utf8")));
const rx = new RegExp(config.patterns.map((p) => `(?:${p})`).join("|"), `g${config.flags}`);
const out = {};
for (const text of cases) out[text] = [...text.matchAll(rx)].map((m) => m[0]);
process.stdout.write(JSON.stringify(out));
"""


def load() -> re.Pattern[str]:
    data = json.loads(CONFIG.read_text(encoding="utf-8"))
    assert data["flags"] == "i", "only the i flag is shared by JavaScript and Python"
    return re.compile("|".join(f"(?:{p})" for p in data["patterns"]), re.IGNORECASE)


def node_matches(texts: list[str]) -> dict[str, list[str]]:
    node = shutil.which("node")
    assert node, "node is required: the site applies these patterns in JavaScript"
    with tempfile.NamedTemporaryFile("w", suffix=".json", encoding="utf-8", delete=False) as f:
        json.dump(texts, f, ensure_ascii=False)
    try:
        run = subprocess.run([node, "-e", NODE, str(CONFIG), f.name], capture_output=True, text=True, check=True)
    finally:
        Path(f.name).unlink()
    return json.loads(run.stdout)


def units() -> list[str]:
    """Every unit in the pattern, the written-out ones in singular and plural."""
    [pattern] = json.loads(CONFIG.read_text(encoding="utf-8"))["patterns"]
    found = re.search(r"\(\?:(mg\|[^()]*)\)", pattern)
    assert found, "the unit group is not in the pattern"
    return [form for u in found[1].split("|") for form in ([u[:-2], u[:-1]] if u.endswith("s?") else [u])]


# PDL-193: a bare decimal alone, or first in a range, and what is left of it after a full stop.
SINGLE = (".5", ".25", ".05")
RANGES = {".5-.8": ".8", ".5–.8": ".8", ".5 a .8": ".8", ".5 até .8": ".8", ".5-8": "8", ".5-0.8": "0.8", ".5 a 0,8": "0,8"}


def bare_decimals() -> dict[str, list[str]]:
    """What the gate's tests put before a decimal or a full stop, by every number and unit, with the matches expected."""
    out: dict[str, list[str]] = {}
    for unit in units():
        for number in (*SINGLE, *RANGES):
            dose = f"{number} {unit}"
            for before in tgate.BEFORE_DECIMAL:
                # ".12-" and ".5" are one range.
                whole = before + dose if before in (".12-", ".12–") and number in SINGLE else dose
                out[f"{before}{dose} em"] = [whole]
                for per in ("dL", "L", "mL"):
                    out[f"{before}{dose}/{per} em"] = []
            for before in tgate.BEFORE_FULL_STOP:
                if before[-1].isdigit():  # one token with the number before it, as today
                    out[f"{before}{dose} em"] = [f"{before.split()[-1]}{dose}"]
                else:
                    out[f"{before}{dose} em"] = [f"{RANGES[number]} {unit}"] if number in RANGES else []
    return out


class DosePatternTest(unittest.TestCase):
    def test_python(self) -> None:
        rx = load()
        for text, expected in CASES.items():
            with self.subTest(text=text):
                self.assertEqual([m.group(0) for m in rx.finditer(text)], expected)

    def test_node_matches_the_same(self) -> None:
        got = node_matches(list(CASES))
        for text, expected in CASES.items():
            with self.subTest(text=text):
                self.assertEqual(got[text], expected)

    def test_a_bare_decimal_after_everything_with_every_unit(self) -> None:
        """PDL-193: marked once and whole, or left as a full stop, the same in Python and Node."""
        cases = bare_decimals()
        numbers = len(SINGLE) + len(RANGES)
        before = 4 * len(tgate.BEFORE_DECIMAL) + len(tgate.BEFORE_FULL_STOP)
        self.assertEqual(len(units()), 17)
        self.assertEqual(len(cases), 17 * numbers * before)
        rx = load()
        python = {text: [m.group(0) for m in rx.finditer(text)] for text in cases}
        self.assertEqual({t: (python[t], want) for t, want in cases.items() if python[t] != want}, {})
        self.assertEqual({t: got for t, got in node_matches(list(cases)).items() if got != python[t]}, {})

    def test_the_pattern_and_the_gate_take_the_same_characters_before_a_decimal(self) -> None:
        """PDL-193: the character list is written in dose-patterns.json and in the gate's BARE_DECIMAL."""
        rx = load()
        # Not the digits: "7.5" is one number.
        chars = [chr(n) for n in range(0x10000) if not 0xD800 <= n <= 0xDFFF and chr(n) not in "0123456789"]
        site = {c for c in chars if rx.search(f"{c}.5 mg/kg")}
        self.assertEqual(site, {c for c in chars if tgate.gt.BARE_DECIMAL.search(f"{c}.5 mg/kg")})
        self.assertIn(" ", site)
        self.assertNotIn(")", site)

    def test_the_site_marks_what_the_gate_reads(self) -> None:
        """PDL-193: the gate reads the text with its zeros written, the site reads it raw; both find the same doses."""
        rx = load()
        for text, want in bare_decimals().items():
            gate = [m.group(0) for m in rx.finditer(tgate.gt.normalized(text))]
            if ",." in text:  # "3,.5" is one number to the gate and two to the site
                self.assertEqual(bool(gate), bool(want), text)
            else:
                self.assertEqual(gate, [tgate.gt.normalized(m) for m in want], text)


if __name__ == "__main__":
    unittest.main()
