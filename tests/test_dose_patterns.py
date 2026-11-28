"""The dose pattern list in src/config/dose-patterns.json (F1-04).

The site marks each match with "confira no artigo" (src/markdown/mark-doses.ts)
and F2-13's dose screen reuses the same file from Python, so the patterns must
compile and agree in Python `re` too.
"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

CONFIG = Path(__file__).resolve().parent.parent / "src" / "config" / "dose-patterns.json"


def load() -> re.Pattern[str]:
    data = json.loads(CONFIG.read_text(encoding="utf-8"))
    assert data["flags"] == "i", "only the i flag is shared by JavaScript and Python"
    return re.compile("|".join(f"(?:{p})" for p in data["patterns"]), re.IGNORECASE)


class DosePatternTest(unittest.TestCase):
    def setUp(self) -> None:
        self.rx = load()

    def hits(self, text: str) -> list[str]:
        return [m.group(0) for m in self.rx.finditer(text)]

    def test_doses_marked_whole(self) -> None:
        cases = {
            "recebeu 50 mg/kg/dia por 7 dias": "50 mg/kg/dia",
            "usou 10–15 mg/kg/dose no braço": "10–15 mg/kg/dose",
            "de 5 a 10 mg/kg": "5 a 10 mg/kg",
            "uma dose de 12,5 mg.": "12,5 mg",
            "1.000 UI ao dia": "1.000 UI",
            "20 mL/kg em bolus": "20 mL/kg",
            "2 mEq/kg/dia": "2 mEq/kg/dia",
            "100 µg": "100 µg",
            "250 mg/m² por ciclo": "250 mg/m²",
            "0,1 mg/kg/h": "0,1 mg/kg/h",
            "40 MG/KG/DIA": "40 MG/KG/DIA",
        }
        for text, dose in cases.items():
            with self.subTest(text=text):
                self.assertEqual(self.hits(text), [dose])

    def test_plain_numbers_left_alone(self) -> None:
        for text in (
            "Participaram 120 crianças",
            "95% completaram",
            "hemoglobina de 10 g/dL",
            "sódio de 140 mmol/L",
            "potássio de 4 mEq/L",
            "publicado em 2026",
            "três doses da vacina",
            "posologia habitual",
            "um valor de 12,5",
            "IMC 18 kg/m²",
        ):
            with self.subTest(text=text):
                self.assertEqual(self.hits(text), [])


if __name__ == "__main__":
    unittest.main()
