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
    # Not doses.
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


class DosePatternTest(unittest.TestCase):
    def test_python(self) -> None:
        rx = load()
        for text, expected in CASES.items():
            with self.subTest(text=text):
                self.assertEqual([m.group(0) for m in rx.finditer(text)], expected)

    def test_node_matches_the_same(self) -> None:
        node = shutil.which("node")
        self.assertIsNotNone(node, "node is required: the site applies these patterns in JavaScript")
        with tempfile.NamedTemporaryFile("w", suffix=".json", encoding="utf-8", delete=False) as f:
            json.dump(list(CASES), f, ensure_ascii=False)
        try:
            run = subprocess.run([node, "-e", NODE, str(CONFIG), f.name], capture_output=True, text=True, check=True)
        finally:
            Path(f.name).unlink()
        got = json.loads(run.stdout)
        for text, expected in CASES.items():
            with self.subTest(text=text):
                self.assertEqual(got[text], expected)


if __name__ == "__main__":
    unittest.main()
