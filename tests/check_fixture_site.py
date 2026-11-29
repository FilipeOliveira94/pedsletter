"""Check the fixture build of the site (F1-04).

`make fixture-check` builds `tests/fixtures/posts/` into `dist-fixtures/` and
runs this script on it, after `scripts/site_check.py`. It shows on real build
output that:

- the published edition has a page, with the AI notice before the body, the
  date as written in the frontmatter and the list of sources (link, source,
  type, access); an item URL that is not https renders no link;
- raw HTML in the body is escaped, not rendered; a body link that is not
  https keeps its text and loses its link; footnotes stay off; ids are unique;
- a dose in the body carries the "confira no artigo" mark and a plain number,
  a percentage and a lab value do not;
- the withdrawn edition has no page and no home entry;
- the home lists the published edition;
- the RSS feed lists the published edition with its link, the summary's dose
  marked, its markup escaped and the AI notice, and nothing of the withdrawn
  one (F1-08); every page links the feed for autodiscovery.

Not named `test_*.py`, so `make test` (which runs before any fixture build)
does not pick it up.

CLI (exit 0 clean, 1 findings, 2 setup error):

    python3 tests/check_fixture_site.py dist-fixtures
"""

from __future__ import annotations

import json
import re
import sys
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PUBLISHED = "2026-11-16-resumo"
WITHDRAWN = "2026-11-18-resumo"


class DoseParser(HTMLParser):
    """Collect each dose span's title and text, and the mark that follows it."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.doses: list[tuple[str, str]] = []
        self.marks: list[str] = []
        self._in: str | None = None
        self._title = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = {k: v or "" for k, v in attrs}
        if tag == "span" and a.get("class") in ("dose", "dose-aviso"):
            self._in = a["class"]
            self._title = a.get("title", "")
            if self._in == "dose":
                self.doses.append((self._title, ""))
            else:
                self.marks.append("")

    def handle_endtag(self, tag: str) -> None:
        if tag == "span":
            self._in = None

    def handle_data(self, data: str) -> None:
        if self._in == "dose":
            title, text = self.doses[-1]
            self.doses[-1] = (title, text + data)
        elif self._in == "dose-aviso":
            self.marks[-1] += data


def check(dist: Path) -> list[str]:
    avisos = json.loads((ROOT / "src" / "config" / "avisos.json").read_text(encoding="utf-8"))
    mark = "confira no artigo"
    out: list[str] = []

    def need(cond: bool, message: str) -> None:
        if not cond:
            out.append(message)

    edition_path = dist / "edicoes" / PUBLISHED / "index.html"
    if not edition_path.is_file():
        return [f"edicoes/{PUBLISHED}/index.html missing"]
    page = edition_path.read_text(encoding="utf-8")

    notice = page.find(avisos["curadoriaIA"])
    body = page.find('class="corpo"')
    need(notice != -1, "edition: AI notice missing")
    need(body != -1, 'edition: no element with class="corpo"')
    need(notice < body, "edition: AI notice does not come before the body")
    need("16/11/2026" in page, "edition: date 16/11/2026 missing (day shift?)")

    # Sources list: link, source, type and access; no link for a non-https URL.
    need('href="https://doi.org/10.0000/ficticio-a"' in page, "edition: https source link missing")
    for text in ("Periódico Fictício", "ensaio clínico randomizado", "apenas resumo",
                 "Entidade Fictícia", "alerta de segurança", "texto completo", "Alerta fictício B"):
        need(text in page, f"edition: sources list lacks {text!r}")
    need("http://exemplo.invalid" not in page, "edition: non-https URL rendered")

    # Raw HTML escaped.
    need("<script" not in page, "edition: raw <script> rendered")
    need("<img" not in page, "edition: raw <img> rendered")
    need("<b>" not in page, "edition: raw inline <b> rendered")
    for text in ("&lt;script&gt;alert(1)&lt;/script&gt;", '&lt;img src="x" onerror="alert(2)"&gt;',
                 "&lt;b&gt;em linha&lt;/b&gt;", "&lt;!-- oculto --&gt;"):
        need(text in page, f"edition: escaped text {text!r} missing")

    # Body links: only https survives; the link text stays as plain text.
    corpo = page[body:page.find("</div>", body)] if body != -1 else ""
    need('href="https://doi.org/10.0000/ficticio-a">seguro</a>' in corpo, "edition: https body link missing")
    for bad in ("javascript:", "data:text", "http://exemplo.invalid"):
        need(f'href="{bad}' not in page, f"edition: body link to {bad} rendered")
    for text in ("js", "dados", "http"):
        need(f", {text}," in corpo or f" {text}," in corpo, f"edition: link text {text!r} lost")
    need("[referência][r1]" in corpo or "referência" in corpo, "edition: reference link text lost")
    # Footnotes off: no English footnote section; ids unique.
    need("Footnotes" not in page and "Back to" not in page, "edition: footnote section rendered")
    ids = re.findall(r'\sid="([^"]+)"', page)
    need(len(ids) == len(set(ids)), f"edition: duplicate ids {sorted(i for i in set(ids) if ids.count(i) > 1)}")

    # Dose marks: exactly the two doses, each titled and followed by the mark.
    parser = DoseParser()
    parser.feed(page)
    parser.close()
    texts = sorted(t for _, t in parser.doses)
    need(texts == sorted(["50 mg/kg/dia", "10–15 mg/kg/dose"]), f"edition: dose marks {texts}")
    need(all(title == mark for title, _ in parser.doses), "edition: a dose lacks the hover text")
    need(len(parser.marks) == len(parser.doses) and all(m.strip() == mark for m in parser.marks),
         "edition: a dose lacks the visible mark")
    for plain in ("120 crianças", "95%", "10 g/dL"):
        need(plain in page, f"edition: plain text {plain!r} missing or altered")

    # Withdrawn edition: no page, nowhere on the home.
    need(not (dist / "edicoes" / WITHDRAWN).exists(), "withdrawn edition has a page")
    home = (dist / "index.html").read_text(encoding="utf-8")
    need(WITHDRAWN not in home and "Edição de teste retirada" not in home, "home lists the withdrawn edition")
    for path in dist.rglob("*.html"):
        need("MARCADOR-CONTEUDO-RETIRADO" not in path.read_text(encoding="utf-8"),
             f"{path.relative_to(dist)}: withdrawn content rendered")

    # Home lists the published edition.
    need(f'href="/edicoes/{PUBLISHED}/"' in home, "home: no link to the published edition")
    need("Edição de teste de 16/11/2026" in home, "home: published edition title missing")
    need('<link rel="alternate" type="application/rss+xml" title="PedsLetter" href="/rss.xml">' in home,
         "home: no feed autodiscovery link")

    # Feed (F1-08): the published edition only, dose marked, markup escaped.
    feed_path = dist / "rss.xml"
    if not feed_path.is_file():
        out.append("feed: rss.xml missing")
        return out
    feed_src = feed_path.read_text(encoding="utf-8")
    items = ET.fromstring(feed_src).findall("channel/item")
    need(len(items) == 1, f"feed: {len(items)} items, expected 1")
    if items:
        it = items[0]
        need(it.findtext("title") == "Edição de teste de 16/11/2026", "feed: published title missing")
        need(it.findtext("link") == f"https://pedsletter.pages.dev/edicoes/{PUBLISHED}/", "feed: link wrong")
        need(it.findtext("pubDate") == "Mon, 16 Nov 2026 00:00:00 GMT", "feed: pubDate wrong (day shift?)")
        desc = it.findtext("description") or ""
        need(f"50 mg/kg/dia ({mark})" in desc, "feed: dose in the summary not marked")
        need("e 10 g/dL. " in desc and f"10 g/dL ({mark})" not in desc, "feed: lab value marked as a dose")
        need(desc.endswith(avisos["curadoriaIA"]), "feed: AI notice not at the end of the description")
    need("&amp; &lt;b&gt;HTML&lt;/b&gt;" in feed_src and "<b>" not in feed_src, "feed: summary markup not escaped")
    for text in (WITHDRAWN, "Edição de teste retirada", "MARCADOR-CONTEUDO-RETIRADO"):
        need(text not in feed_src, f"feed: withdrawn content {text!r} present")
    return out


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1 or not Path(args[0]).is_dir():
        print("usage: check_fixture_site.py <fixture dist dir> (run make fixture-check)", file=sys.stderr)
        return 2
    findings = check(Path(args[0]))
    for f in findings:
        print(f"fixture check: {f}")
    if findings:
        print(f"fixture check: {len(findings)} findings")
        return 1
    print("fixture check: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
