"""WCAG contrast of the site's colour tokens (F3-10). No network.

Reads the light tokens (`:root`) and the dark ones (`:root[data-theme="dark"]`)
from src/styles/site.css and checks every pair the pages use for text at 4.5:1
(WCAG 2.2 AA, normal text) and for non-text marks (category glyphs, the focus
ring, the wordmark's point) at 3:1. The dark tokens under
`prefers-color-scheme` must equal the `[data-theme="dark"]` ones, so the
system setting and the reader's choice (PDL-173) never drift apart.

Run: make test
"""

import re
import unittest
from pathlib import Path

CSS = (Path(__file__).resolve().parent.parent / "src" / "styles" / "site.css").read_text(encoding="utf-8")
TOKEN = re.compile(r"--([a-z0-9-]+):\s*(#[0-9a-fA-F]{6})\s*;")
CATEGORIES = ("artigo", "diretriz", "alerta", "noticia")


def block(selector: str) -> dict[str, str]:
    start = CSS.index(selector + " {")
    body = CSS[start: CSS.index("}", start)]
    return {k: v.lower() for k, v in TOKEN.findall(body)}


def luminance(hex_color: str) -> float:
    def channel(c: int) -> float:
        s = c / 255
        return s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4

    r, g, b = (int(hex_color[i: i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def ratio(a: str, b: str) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


LIGHT = block(":root")
DARK = {**LIGHT, **block(':root[data-theme="dark"]')}
MEDIA_DARK = {**LIGHT, **block(':root:not([data-theme="light"])')}

TEXT_PAIRS = [
    ("texto", "fundo"), ("texto", "superficie"), ("suave", "fundo"), ("suave", "superficie"),
    ("destaque", "fundo"), ("destaque", "superficie"), ("capa-texto", "capa"), ("capa-suave", "capa"),
    # Theme switch: the glyphs on the track, and the chosen one on the thumb (PDL-173).
    ("capa-suave", "capa-fundo"), ("capa-texto", "capa-fundo"),
    *[(c, f"{c}-t") for c in CATEGORIES],
    *[(c, bg) for c in CATEGORIES for bg in ("fundo", "superficie")],  # card labels (PDL-156)
]
MARK_PAIRS = [
    ("foco", "fundo"), ("foco", "superficie"), ("marca-ponto", "capa"), ("capa-texto", "capa"),
]


class ContrastTest(unittest.TestCase):
    def test_text_pairs_meet_aa(self):
        for name, tokens in (("light", LIGHT), ("dark", DARK)):
            for fg, bg in TEXT_PAIRS:
                with self.subTest(theme=name, fg=fg, bg=bg):
                    self.assertGreaterEqual(ratio(tokens[fg], tokens[bg]), 4.5)

    def test_marks_meet_non_text_contrast(self):
        for name, tokens in (("light", LIGHT), ("dark", DARK)):
            for fg, bg in MARK_PAIRS:
                with self.subTest(theme=name, fg=fg, bg=bg):
                    self.assertGreaterEqual(ratio(tokens[fg], tokens[bg]), 3.0)

    def test_system_dark_equals_toggle_dark(self):
        self.assertEqual(block(':root:not([data-theme="light"])'), block(':root[data-theme="dark"]'))
        self.assertEqual(MEDIA_DARK, DARK)

    def test_every_category_has_colour_and_tint(self):
        for tokens in (LIGHT, DARK):
            for c in CATEGORIES:
                self.assertIn(c, tokens)
                self.assertIn(f"{c}-t", tokens)

    def test_dose_mark_on_the_header_uses_the_header_colour(self):
        # The edition title's dose mark (PDL-107) sits on --capa, where the
        # body's --suave reads at about 1.2:1; capa-suave/capa is a TEXT_PAIR.
        start = CSS.index(".capa .dose-aviso {")
        self.assertIn("color: var(--capa-suave);", CSS[start: CSS.index("}", start)])

    def test_ratio_reference_values(self):
        self.assertAlmostEqual(ratio("#000000", "#ffffff"), 21.0, places=1)
        self.assertAlmostEqual(ratio("#777777", "#ffffff"), 4.48, places=2)


if __name__ == "__main__":
    unittest.main()
