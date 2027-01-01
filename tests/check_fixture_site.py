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
- a dose in the edition title (the `<h1>`, the home card), the home summary
  and an item title (the contents and sources lists) carries the same mark,
  and in the page `<title>`, `og:title` and the feed title the plain
  "(confira no artigo)", once; the date and plain count beside it do not
  (PDL-107);
- the withdrawn edition's page shows "Edição retirada", the date and the
  escaped reason, and nothing of its title, summary, tags, body or sources
  appears in any built file (F2-07);
- each body section is an item with a link back to the list and the category
  badge of the frontmatter item whose title it carries, the list links each
  one, and each source is tied to its item; a section that matches no item
  has no badge (F3-10);
- each item ends with a feedback form link that names it, its dose marked, and
  the withdrawn page has none (PDL-158);
- each item's share icons sit above its source and carry its title, the dose
  marked, and its own address, and the withdrawn page has none (PDL-162);
- no item's feedback link reads like the edition's, right below it (PDL-190);
- reader comments show under their item, between its source and its feedback
  link, as text: markup, Markdown and addresses are escaped or left as typed, a
  dose is marked, and only a comment with a state says "médico"; no other built
  file holds one, and the withdrawn edition's shows nowhere (PDL-160);
- the withdrawn page has no contents pane, badge, item or category count (F3-10);
- the corrections log lists the withdrawn edition's date and reason and each
  correction of a published one, latest first, and only the footer of each page
  links it (PDL-163);
- `404.html` exists, with noindex and the audience notice (F2-07);
- the home lists the published edition, with its items per category (F3-10);
- the RSS feed lists the published edition with its link, the summary's dose
  marked, its markup escaped and the AI notice, and nothing of the withdrawn
  one (F1-08); every page links the feed for autodiscovery;
- the link-preview tags (PDL-121): the published edition has its title, the
  AI prefix before its summary with the dose marked and the markup escaped;
  the withdrawn page and the home keep the default text;
- the search index holds the published editions' items, each with its section,
  and nothing of the withdrawn one, a comment, a tag or the page's controls;
  the titles' doses carry the mark (PDL-93);
- each category page lists its items, newest edition first, with badge, date,
  edition and a link to an anchor that exists; the empty one says so; the home
  and the category pages link each category that has items (PDL-92);
- each subject of the list has a page with its items in the same way, and the
  home and the search page link each subject that has items, with its count
  (PDL-181);
- "Relacionadas" ends a published edition with the expected editions in order,
  at most three, and is absent when nothing is shared or the edition is
  withdrawn (PDL-92); each item shows its subjects by name beside its badge,
  each linking its page, and nothing but these and the filter names one
  (PDL-180);
- the calculator page template (PDL-56) on the demo fixture page: the five
  sections in order as static HTML, the example from its cases.json case, the
  reference links with the date consulted, each section closed by default; the
  "Não validada clinicamente" line once, after the calculator and outside the
  result region; the audience notice, `noindex, nofollow` and no sitemap entry.

Not named `test_*.py`, so `make test` (which runs before any fixture build)
does not pick it up.

CLI (exit 0 clean, 1 findings, 2 setup error):

    python3 tests/check_fixture_site.py dist-fixtures
"""

from __future__ import annotations

import html
import json
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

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


def region(source: str, start: str, end: str) -> str:
    """The text from the first `start` to the next `end` after it, or ""."""
    i = source.find(start)
    j = source.find(end, i) if i != -1 else -1
    return source[i:j + len(end)] if j != -1 else ""


def dose_marks(fragment: str, mark: str) -> tuple[list[str], bool]:
    """The dose texts in an HTML fragment, and whether each has the hover text
    and is followed by exactly the visible mark (F1-04, PDL-107)."""
    parser = DoseParser()
    parser.feed(fragment)
    parser.close()
    ok = (all(title == mark for title, _ in parser.doses) and len(parser.marks) == len(parser.doses)
          and all(m.strip() == mark for m in parser.marks)
          and fragment.count(f'</span> <span class="dose-aviso">{mark}</span>') == len(parser.doses))
    return [t for _, t in parser.doses], ok


class CalcPageParser(HTMLParser):
    """Visible text of a calculator page, split into the result region and the rest.

    Text inside `<script>`, `<style>`, `<template>`, `<noscript>` or `<title>`
    is dropped: a reader without JavaScript never sees it. Also collects the
    `<h2>` texts outside the result region, in order, and the reference links.
    """

    SKIP = {"script", "style", "template", "noscript", "title"}
    VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, str | None]] = []
        self.outside: list[str] = []
        self.result: list[str] = []
        self.h2: list[str] = []
        self.links: list[str] = []
        self._h2: list[str] | None = None

    def _in(self, role: str) -> bool:
        return any(r == role for _, r in self.stack)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = dict(attrs)
        if tag == "a" and self._in("referencias") and a.get("href"):
            self.links.append(a["href"] or "")
        if tag in self.VOID:
            return
        role = a.get("data-role") or ("referencias" if a.get("id") == "referencias" else None)
        self.stack.append((tag, role))
        if tag == "h2" and not self._in("result"):
            self._h2 = []

    def handle_endtag(self, tag: str) -> None:
        if tag == "h2" and self._h2 is not None:
            self.h2.append(" ".join("".join(self._h2).split()))
            self._h2 = None
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def handle_data(self, data: str) -> None:
        if any(t in self.SKIP for t, _ in self.stack):
            return
        (self.result if self._in("result") else self.outside).append(data)
        if self._h2 is not None:
            self._h2.append(data)


def check_calculator_page(dist: Path, avisos: dict[str, str]) -> list[str]:
    """The calculator page template (PDL-56) on the demo fixture page."""
    out: list[str] = []

    def need(cond: bool, message: str) -> None:
        if not cond:
            out.append(message)

    path = dist / "teste" / "calculadoras" / "demo" / "index.html"
    if not path.is_file():
        return ["calculator page: teste/calculadoras/demo/index.html missing"]
    html = path.read_text(encoding="utf-8")
    p = CalcPageParser()
    p.feed(html)
    outside = " ".join(" ".join(p.outside).split())
    result = " ".join(" ".join(p.result).split())
    badge = "Não validada clinicamente"
    notice = f"{badge}. {avisos['julgamentoClinico']}"

    # Sections in order, as static HTML (readable without JavaScript).
    need(p.h2 == ["Como usar", "Fórmula", "Exemplo", "Limitações", "Referências"],
         f"calculator page: sections are {p.h2}")
    for marker in ("MARCADOR-USO", "MARCADOR-FORMULA", "MARCADOR-LIMITACOES"):
        need(marker in outside, f"calculator page: slot text {marker} not rendered")
    order = [outside.find(m) for m in ("MARCADOR-USO", "MARCADOR-FORMULA", "Comprimentos com decimal",
                                       "MARCADOR-LIMITACOES", "(consultado em 19/12/2026)")]
    need(-1 not in order and order == sorted(order), "calculator page: section content out of order")

    # Example: the "Comprimentos com decimal" case of demo/cases.json, formatted as the result.
    for text in ("Comprimento A 12,5 cm", "Comprimento B 33,3 cm", "Soma 45,8 cm", "Média 22,90 cm",
                 "Fonte: Referência fictícia para os testes do motor. (Exemplo 2 (fictício))."):
        need(text in outside, f"calculator page: example lacks {text!r}")

    # References: one https link each, with the date consulted.
    need(p.links == ["https://example.org/"], f"calculator page: reference links are {p.links}")
    need("(consultado em 19/12/2026)" in outside, "calculator page: date consulted missing")

    # Every section is opt-in: a <details>, closed in the built HTML (PDL-61).
    details = re.findall(r"<details\b[^>]*>", html)
    need(len(details) == 6, f"calculator page: {len(details)} <details>, expected 5 sections and the math")
    need(not any(re.search(r"\sopen\b", d) for d in details), "calculator page: a section is open by default")

    # The notice shows once, after the calculator and before the sections, outside
    # the result region, so it shows without JavaScript.
    h1 = outside.find("Demonstração (fictícia)")
    need(-1 < h1 < outside.find(notice) < outside.find("Como usar"),
         "calculator page: notice missing between the calculator and the sections")
    need((outside + result).count(badge) == 1, "calculator page: the notice does not show exactly once")
    need(html.find('data-role="outputs"') < html.find('data-role="badge"'),
         "calculator page: notice not after the result region")

    # Notices and indexing (§4, PDL-86): audience notice; noindex; not in the sitemap.
    need(avisos["publico"] in outside, "calculator page: audience notice missing")
    need('<meta name="robots" content="noindex, nofollow">' in html, "calculator page: not noindex, nofollow")
    sitemap = dist / "sitemap.xml"
    need(not sitemap.is_file() or "calculadoras" not in sitemap.read_text(encoding="utf-8"),
         "calculator page: listed in the sitemap")
    return out


def check_categories_and_related(dist: Path, avisos: dict[str, str], mark: str) -> list[str]:
    """Category pages, the home filter and "Relacionadas" (PDL-92)."""
    out: list[str] = []

    def need(cond: bool, message: str) -> None:
        if not cond:
            out.append(message)

    def read(rel: str) -> str:
        path = dist / rel / "index.html"
        need(path.is_file(), f"{rel}/index.html missing")
        return path.read_text(encoding="utf-8") if path.is_file() else ""

    # Item links in order: newest edition first. an item that matches no
    # body section (2026-11-06, 2026-11-16's alert) links to its edition; the withdrawn item is absent.
    expected = {
        "artigo": ("Artigo", ["2026-11-16-resumo/#Item-1", "2026-11-13-resumo/#Item-1", "2026-11-11-resumo/#Item-2",
                              "2026-11-09-resumo/#Item-1", "2026-11-06-resumo/"]),
        "alerta": ("Alerta", ["2026-11-16-resumo/", "2026-11-11-resumo/#Item-1"]),
        "diretriz": ("Diretriz", ["2026-11-04-resumo/#Item-1"]),
        "noticia": ("Notícia", []),
    }
    filled = [c for c, (_, links) in expected.items() if links]
    for cat, (label, links) in expected.items():
        page = read(f"categorias/{cat}")
        rows = re.findall(r"<li>(.*?)</li>", region(page, '<ul class="itens-categoria">', "</ul>"), re.S)
        got = [m.group(1) for r in rows if (m := re.search(r'<h2>\s*<a href="/edicoes/([^"]*)"', r))]
        need(got == links and len(rows) == len(links), f"categorias/{cat}: items {got}, expected {links}")
        for row, link in zip(rows, links):
            edition, _, anchor = link.partition("/")
            y, m_, d = edition[:10].split("-")
            need(f'<span class="cat-rotulo">{label}</span>' in row, f"categorias/{cat}: {link} has no badge")
            need(f"{d}/{m_}/{y}" in row, f"categorias/{cat}: {link} has no edition date")
            need(re.search(rf'<p class="meta">.*<a href="/edicoes/{edition}/">\s*Edição de teste', row, re.S) is not None,
                 f"categorias/{cat}: {link} does not name its edition")
            if anchor:
                need(f'id="{anchor[1:]}"' in read(f"edicoes/{edition}"), f"categorias/{cat}: anchor {link} missing")
        need(("Nenhum item nesta categoria ainda." in page) == (not links), f"categorias/{cat}: empty message wrong")
        need('<meta name="robots" content="noindex, nofollow">' in page, f"categorias/{cat}: noindex missing")
        for notice in avisos["publico"], avisos["curadoriaIA"], avisos["julgamentoClinico"]:
            need(notice in page, f"categorias/{cat}: notice missing: {notice!r}")
        nav = region(page, '<nav class="filtro"', "</nav>")
        need(sorted(re.findall(r'href="/categorias/(\w+)/"', nav)) == sorted(filled), f"categorias/{cat}: filter links wrong")
        need("<details" not in nav, f"categorias/{cat}: filter is closed")
        need(re.findall(r'href="/categorias/(\w+)/" aria-current="page"', nav) == ([cat] if links else []),
             f"categorias/{cat}: current category not marked")
    rows_html = region(read("categorias/artigo"), '<ul class="itens-categoria">', "</li>")
    texts, ok = dose_marks(rows_html, mark)
    need(texts == ["5 mg/kg", "20 mg/kg/dia"] and ok, f"categorias/artigo: dose marks {texts}")

    home = (dist / "index.html").read_text(encoding="utf-8")
    nav = region(home, '<nav class="filtro"', "</nav>")
    need(sorted(re.findall(r'href="/categorias/(\w+)/"', nav)) == sorted(filled), "home: category filter links wrong")
    need("5 artigos" in nav and "2 alertas" in nav and "1 diretriz" in nav, "home: category filter counts wrong")
    need("<details" in nav and re.search(r"<details[^>]*\sopen", nav) is None, "home: category filter is not closed")
    need(home.index('id="edicoes-titulo"') < home.index('<nav class="filtro"') < home.index('<ul class="edicoes">'),
         "home: category filter is not on the editions line")

    # Related: subjects (PDL-180) before categories before date.
    related = {
        "2026-11-16": ["2026-11-11", "2026-11-13", "2026-11-06"],
        "2026-11-09": ["2026-11-16", "2026-11-13", "2026-11-11"],
        "2026-11-04": [],
        "2026-11-18": [],
    }
    for day, expected_days in related.items():
        page = read(f"edicoes/{day}-resumo")
        part = region(page, '<section class="relacionadas"', "</section>")
        got = re.findall(r'href="/edicoes/(\d{4}-\d\d-\d\d)-resumo/"', part)
        need(got == expected_days, f"edicoes/{day}: related {got}, expected {expected_days}")
        need(bool(part) == bool(expected_days), f"edicoes/{day}: empty Related section")
        if part:
            need(re.match(r"\s*</article>", page[page.find(part) + len(part):]) is not None,
                 f"edicoes/{day}: Related does not end the edition")
    texts, ok = dose_marks(region(read("edicoes/2026-11-09-resumo"), '<section class="relacionadas"', "</section>"), mark)
    need(texts == ["20 mg/kg/dia", ".5 mg/kg"] and ok, f"edicoes/2026-11-09: Related dose marks {texts}")

    # Subject pages (PDL-181). Nefrologia e urologia is only on the withdrawn edition.
    listed = {a["id"]: a["nome"] for a in json.loads((ROOT / "src/config/posts.json").read_text(encoding="utf-8"))["assuntos"]}
    by_subject = {
        "infectologia": ["2026-11-16-resumo/#Item-1", "2026-11-13-resumo/#Item-1", "2026-11-11-resumo/#Item-1",
                         "2026-11-06-resumo/"],
        "pneumologia": ["2026-11-16-resumo/#Item-1"],
        "emergencia": ["2026-11-16-resumo/#Item-1"],
        "reumatologia": ["2026-11-04-resumo/#Item-1"],
    }
    # As the filter lists them: by name, each with its count.
    offered = [("emergencia", "1"), ("infectologia", "4"), ("pneumologia", "1"), ("reumatologia", "1")]
    link = r'href="/assuntos/([\w-]+)/"[^>]*>\s*[^<]*<span[^>]*>(\d+)</span>'
    for subject, name in listed.items():
        links = by_subject.get(subject, [])
        page = read(f"assuntos/{subject}")
        rows = re.findall(r"<li>(.*?)</li>", region(page, '<ul class="itens-categoria">', "</ul>"), re.S)
        got = [m.group(1) for r in rows if (m := re.search(r'<h2>\s*<a href="/edicoes/([^"]*)"', r))]
        need(got == links and len(rows) == len(links), f"assuntos/{subject}: items {got}, expected {links}")
        for row, item in zip(rows, links):
            y, m_, d = item[:10].split("-")
            edition = item.partition("/")[0]
            need('<span class="cat-rotulo">' in row and f"{d}/{m_}/{y}" in row
                 and re.search(rf'<a href="/edicoes/{edition}/">\s*Edição de teste', row) is not None,
                 f"assuntos/{subject}: {item} lacks badge, edition date or edition")
        need(f"<h1>{name}</h1>" in page, f"assuntos/{subject}: heading")
        need(("Nenhum item neste assunto ainda." in page) == (not links), f"assuntos/{subject}: empty message wrong")
        need('<meta name="robots" content="noindex, nofollow">' in page, f"assuntos/{subject}: noindex missing")
        for notice in avisos["publico"], avisos["curadoriaIA"], avisos["julgamentoClinico"]:
            need(notice in page, f"assuntos/{subject}: notice missing: {notice!r}")
        nav = region(page, '<nav class="filtro"', "</nav>")
        need(re.findall(r'href="/assuntos/([\w-]+)/" aria-current="page"', nav) == ([subject] if links else []),
             f"assuntos/{subject}: current subject not marked")
    for rel in ("", "busca"):
        page = read(rel) if rel else (dist / "index.html").read_text(encoding="utf-8")
        nav = region(page, '<nav class="filtro"', "</nav>")
        got = re.findall(link, nav)
        need(got == offered, f"{rel or 'home'}: subject links {got}, expected {offered}")
        need(('<details' in nav) == (rel == ""), f"{rel or 'home'}: filter open or closed wrongly")

    for path in sorted(dist.rglob("*.html")):
        text = path.read_text(encoding="utf-8")
        for raw in ("marcador-tag-publicada", "marcador-assunto-fora"):
            need(raw not in text, f"{path.relative_to(dist)}: shows the raw value {raw!r}")

    # Subjects (PDL-180): only beside the badge of their item, by name and in order. 2026-11-09's item has
    # none, 2026-11-16's second item is not in the body, 2026-11-06's matches no section, 2026-11-18 is withdrawn.
    subjects = {
        "2026-11-16": [["Pneumologia", "Emergência", "Infectologia"]], "2026-11-13": [["Infectologia"]],
        "2026-11-11": [["Infectologia"]], "2026-11-04": [["Reumatologia"]],
    }
    for path in sorted(p for p in dist.rglob("*") if p.suffix in (".html", ".xml")):
        rel, text = path.relative_to(dist).as_posix(), path.read_text(encoding="utf-8")
        want = subjects.get(m.group(1), []) if (m := re.fullmatch(r"edicoes/(\d{4}-\d\d-\d\d)-resumo/index\.html", rel)) else []
        found = [re.findall(r'<li><a href="/assuntos/([\w-]+)/">([^<]*)</a></li>', u)
                 for u in re.findall(r'</span></span>(?:<span class="origem">Brasil</span>)?<ul class="assuntos"[^>]*>(.*?)</ul>', text)]
        got = [[n for _, n in f] for f in found]
        need(got == want, f"{rel}: subjects {got}, expected {want}")
        need(all(listed.get(i) == n for f in found for i, n in f), f"{rel}: a subject links another's page")
        if rel.startswith("assuntos/"):
            continue
        # The filter names subjects too (PDL-181).
        body = re.sub(r'<nav class="filtro".*?</nav>', "", text, flags=re.S)
        shown = [n for names in want for n in names]
        for name in ("Pneumologia", "Emergência", "Infectologia", "Reumatologia", "Nefrologia e urologia"):
            need(body.count(name) == shown.count(name), f"{rel}: {name!r} outside the item's header")
    # "Brasil" (PDL-154): only right after the badge of the two flagged items, one of them with no subject. An
    # invalid value (2026-11-04) and a withdrawn edition (2026-11-18) show nothing.
    marked = {"2026-11-16": "Artigo fictício A", "2026-11-09": "Artigo fictício G"}
    for path in sorted(p for p in dist.rglob("*") if p.suffix in (".html", ".xml", ".json")):
        rel, text = path.relative_to(dist).as_posix(), path.read_text(encoding="utf-8")
        title = marked.get(m.group(1)) if (m := re.fullmatch(r"edicoes/(\d{4}-\d\d-\d\d)-resumo/index\.html", rel)) else None
        need(text.count("origem") == (1 if title else 0), f"{rel}: 'Brasil' shown {text.count('origem')} time(s)")
        if title:
            need(re.search(r'</span></span><span class="origem">Brasil</span>(<ul class="assuntos".*?</ul>)?<h2[^>]*>' + title, text)
                 is not None, f"{rel}: 'Brasil' is not in the header of {title!r}")
    sitemap = dist / "sitemap.xml"
    listing = sitemap.read_text(encoding="utf-8") if sitemap.is_file() else ""
    need("/categorias/" not in listing and "/assuntos/" not in listing, "sitemap: lists a category or subject page")
    return out


def check(dist: Path) -> list[str]:
    avisos = json.loads((ROOT / "src" / "config" / "avisos.json").read_text(encoding="utf-8"))
    mark = "confira no artigo"
    item_field = json.loads((ROOT / "src" / "config" / "feedback.json").read_text(encoding="utf-8"))["campos"]["itens"][0]
    out: list[str] = check_calculator_page(dist, avisos) + check_categories_and_related(dist, avisos, mark)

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
    # The theme and search scripts of the layout and the share script are the only ones (PDL-173, PDL-93, PDL-162).
    scripts = [re.sub(r"/_astro/Busca\.astro[^\"]*\.js", "BUSCA", s) for s in re.findall(r"<script[^>]*>", page)]
    need(scripts == ['<script src="/tema.js">', '<script type="module" src="BUSCA">', '<script defer src="/compartilhar.js">'],
         f"edition: raw <script> rendered: {scripts}")
    need("<img" not in page, "edition: raw <img> rendered")
    # A quoted <meta> attribute value is inert text (the og:description holds the
    # resumo, PDL-121), so only markup outside it counts as rendered.
    outside_meta = re.sub(r'<meta(?:\s+[\w:-]+="[^"]*")*\s*/?>', "", page)
    need("<b>" not in outside_meta, "edition: raw inline <b> rendered")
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

    # Items and category badges (F3-10): "Artigo fictício A" is an artigo; the
    # body's own "## Fontes" section matches no item and gets no badge.
    need('<section class="item cat-artigo" id="Item-1"><a class="voltar-lista" href="#Lista">Voltar para a lista</a>'
         '<header class="item-cab"><span class="cat cat-artigo">' in page,
         "edition: first section is not an artigo item with its back link and badge")
    need('<section class="item" id="Item-2"><a class="voltar-lista" href="#Lista">Voltar para a lista</a>'
         '<header class="item-cab"><h2' in page, "edition: unmatched section has a badge or no item")
    need('<nav class="indice" id="Lista"' in page, "edition: the list has no id Lista")
    # Sources (PDL-156): the matched item carries its own; only the source with
    # no body section is listed under "Fontes"; the report line closes the page.
    item1 = page[page.find('id="Item-1"'):page.find('id="Item-2"')]
    need(item1.count('<div class="item-fonte">') == 1 == page.count('<div class="item-fonte">'),
         "edition: Item-1 is not the one item with a source block")
    need('<div class="item-fonte"><span class="item-fonte-rotulo">Fonte</span>'
         '<a href="https://doi.org/10.0000/ficticio-a">' in item1, "edition: Item-1's source is not linked")
    fontes = region(page, '<ul class="fontes">', "</ul>")
    need(fontes.count("<li") == 1 and "ficticio-a" not in fontes, "edition: Fontes lists a source its item carries")
    need("exemplo.invalid" not in fontes, "edition: Fontes links an address that is not https")
    need(-1 < page.find('id="Item-2"') < page.find('<ul class="fontes">') < page.find('<p class="edicao-feedback">'),
         "edition: the feedback line does not follow the items and Fontes")
    # Feedback links (PDL-158): where each goes is site_check's job; here, the
    # item titles they carry, one of them with a dose and its mark (§4).
    refs = [r for h in re.findall(r'<p class="item-feedback"><a href="([^"]*)"', page)
            for r in parse_qs(urlsplit(html.unescape(h)).query).get(item_field, [])]
    need(refs == [f"Item 1: Artigo fictício A: 5 mg/kg ({mark}) em dose única", "Item 2: Fontes"],
         f"edition: feedback links name {refs}")
    # The open item sits right above the edition's link (PDL-190): their visible
    # texts differ, the last or only item included, and each accessible name
    # contains the visible text.
    counts = set()
    for path in sorted(dist.glob("edicoes/*/index.html")):
        texts: dict[str, list[str]] = {"item": [], "edicao": []}
        for kind, attrs, text in re.findall(r'<p class="(item|edicao)-feedback">\s*<a ([^>]*)>([^<]*)</a>',
                                            path.read_text(encoding="utf-8")):
            texts[kind].append(text)
            label = re.search(r'aria-label="([^"]*)"', attrs)
            need(label is None or text in label[1], f"{path.parent.name}: feedback label does not contain {text!r}")
        need(not set(texts["item"]) & set(texts["edicao"]),
             f"{path.parent.name}: an item's feedback link reads like the edition's")
        if texts["edicao"]:
            counts.add(len(texts["item"]))
    need({1, 2} <= counts, f"feedback links: no fixture edition with one item and with two: {counts}")
    # Share icons (PDL-162): each item's marked title and its own address, in the
    # WhatsApp link and in the markup the script reads; the buttons start hidden,
    # and the address is written only for a reader without JavaScript.
    site_url = json.loads((ROOT / "src" / "config" / "feed.json").read_text(encoding="utf-8"))["siteUrl"]
    need(page.count('class="compartilhar"') == 2, "edition: not one share row per item")
    for n, title in ((1, f"Artigo fictício A: 5 mg/kg ({mark}) em dose única"), (2, "Fontes")):
        address = f"{site_url}/edicoes/{PUBLISHED}/#Item-{n}"
        item = page[page.find(f'id="Item-{n}"'):]
        share = region(item, '<div class="compartilhar"', "</div>")
        links = [html.unescape(h) for h in re.findall(r'<a href="([^"]*)"', share)]
        need(len(links) == 1 and links[0].startswith("https://wa.me/?")
             and parse_qs(urlsplit(links[0]).query) == {"text": [f"{title}\n{address}"]}, f"item {n}: share links {links}")
        need(f'data-titulo="{title}"' in share and f'data-endereco="{address}"' in share, f"item {n}: share data wrong")
        need(re.search(rf"<noscript><span[^>]*>{re.escape(address)}</span></noscript>", share) is not None,
             f"item {n}: no address without JavaScript")
        need([" hidden" in b for b in re.findall(r"<button[^>]*>", share)] == [True, True], f"item {n}: share buttons not hidden")
    need(-1 < item1.find('class="compartilhar"') < item1.find('class="item-fonte"'), "item 1: the share icons are not above its source")
    need('<span class="cat-rotulo">Artigo</span>' in page and '<span class="cat-rotulo">Alerta</span>' in page,
         "edition: category labels missing")
    for anchor in ("#Item-1", "#Item-2"):
        need(f'href="{anchor}"' in page, f"edition: contents pane does not link {anchor}")
    need('aria-label="Itens por categoria"' in page, "edition: category count missing")

    # Dose marks in the body: exactly the heading's and the four in the text,
    # each titled and followed by the mark.
    texts, ok = dose_marks(corpo, mark)
    need(sorted(texts) == sorted(["5 mg/kg", "50 mg/kg/dia", "10–15 mg/kg/dose", ".5 mg/kg", ".5-.8 mg"]), f"edition: body dose marks {texts}")
    need(ok, "edition: a body dose lacks the hover text or the visible mark")
    for plain in ("120 crianças", "95%", "10 g/dL", ".5 g/dL no fim.5 mg</p>"):
        need(plain in corpo, f"edition: plain text {plain!r} missing or altered")
    # Every dose span on the page sits in a region checked here (PDL-107).
    all_doses, _ = dose_marks(page, mark)
    need(len(all_doses) == 9, f"edition: {len(all_doses)} dose marks on the page, expected 9 {all_doses}")

    # Edition title and item titles (PDL-107): the dose marked as in the body;
    # the date and the plain count beside it left alone.
    h1 = region(page, "<h1>", "</h1>")
    texts, ok = dose_marks(h1, mark)
    need(texts == ["20 mg/kg/dia"] and ok, f"edition: <h1> dose marks {texts}")
    need("Edição de teste de 16/11/2026: <span" in h1 and "</span> em 120 crianças</h1>" in h1,
         "edition: <h1> plain text missing or altered")
    # The second source's title holds "3\x01 mg": the control character is
    # dropped, as in the plain-text marks, and the dose is marked, not hidden.
    for name, start, end, expected in (("contents list", '<nav class="indice"', "</nav>", ["5 mg/kg"]),
                                       ("sources list", '<ul class="fontes">', "</ul>", ["3 mg"])):
        texts, ok = dose_marks(region(page, start, end), mark)
        need(texts == expected and ok, f"edition: {name} item title dose marks {texts}")
    need("\x01" not in page, "edition: a control character from a title reached the page")
    title = re.search(r"<title>([^<]*)</title>", page)
    need(title is not None and title.group(1)
         == f"Edição de teste de 16/11/2026: 20 mg/kg/dia ({mark}) em 120 crianças · PedsLetter",
         f"edition: <title> is {title.group(1) if title else None!r}")

    # Withdrawn edition (F2-07): its URL says "Edição retirada", the date and the
    # reason (escaped), and nothing of its content appears in any built file.
    withdrawn_path = dist / "edicoes" / WITHDRAWN / "index.html"
    requests_form = json.loads((ROOT / "src" / "config" / "requests.json").read_text(encoding="utf-8"))["formUrl"]
    need(withdrawn_path.is_file(), f"edicoes/{WITHDRAWN}/index.html missing")
    if withdrawn_path.is_file():
        gone = withdrawn_path.read_text(encoding="utf-8")
        need("<h1>Edição retirada</h1>" in gone, "withdrawn page: heading 'Edição retirada' missing")
        need("18/11/2026" in gone, "withdrawn page: date 18/11/2026 missing (day shift?)")
        need("Fixture de teste &lt;b&gt;retirada&lt;/b&gt;." in gone, "withdrawn page: escaped reason missing")
        need("<b>retirada" not in gone, "withdrawn page: raw HTML in the reason rendered")
        need('href="/"' in gone, "withdrawn page: no link to the home page")
        for marker in ('class="indice"', 'class="cat ', 'class="contagem"', 'class="item', "Nesta edição", "data-item", "docs.google.com",
                       "wa.me", "compartilhar", "comentario", 'class="pergunta'):
            need(marker not in gone.replace(requests_form, ""), f"withdrawn page: {marker!r} present")
    home = (dist / "index.html").read_text(encoding="utf-8")
    need(f'href="/edicoes/{WITHDRAWN}/"' not in home, "home links the withdrawn edition")
    withdrawn_content = ("Edição de teste retirada", "MARCADOR-RESUMO-RETIRADO", "MARCADOR-CONTEUDO-RETIRADO",
                         "marcador-tag-retirada", "Artigo fictício C", "ficticio-c", "MARCADOR-CORRECAO-RETIRADA",
                         "MARCADOR-COMENTARIO-RETIRADO", "MARCADOR-PERGUNTA-RETIRADA", "MARCADOR-RESPOSTA-RETIRADA")
    for path in sorted(p for p in dist.rglob("*") if p.is_file() and p.suffix in (".html", ".xml", ".txt", ".json")):
        text = path.read_text(encoding="utf-8")
        for marker in withdrawn_content:
            need(marker not in text, f"{path.relative_to(dist)}: withdrawn content {marker!r} present")

    # Search index (PDL-93): lower-case words without accents, so the withdrawn
    # edition's texts are looked for in that form too. The published markers show
    # that the same search finds what is there.
    index_path = dist / "busca" / "indice.json"
    need(index_path.is_file(), "busca/indice.json missing")
    if index_path.is_file():
        index_src = index_path.read_text(encoding="utf-8")
        plain = unicodedata.normalize("NFD", index_src).encode("ascii", "ignore").decode().lower()
        index = json.loads(index_src)
        need([e["id"][:10] for e in index["edicoes"]]
             == ["2026-11-16", "2026-11-13", "2026-11-11", "2026-11-09", "2026-11-06", "2026-11-04"], "search index: wrong editions")
        for word in ("retirad", "marcador", "artigo ficticio c", "2026-11-18", "18/11/2026"):
            need(word not in plain, f"search index: {word!r} present")
        for word in ("hemoglobina", "seguimento", "artigo ficticio a", "periodico", "randomizado"):
            need(word in plain, f"search index: {word!r} missing")
        words = {w for e in index["edicoes"] for i in e["itens"] for w in i[4].split(" ")}
        # Comments, tags, the edition's opening, the labels, the source line and the page's own controls.
        need(not words & {"teste", "isolada", "abertura", "resultado", "voltar", "compartilhar", "whatsapp", "formulario", "confira"},
             f"search index: text from outside the items: {sorted(words)}")
        titles = [i[3] for e in index["edicoes"] for i in e["itens"]]
        need(f"Artigo fictício A: 5 mg/kg ({mark}) em dose única" in titles and f"Alerta fictício B: 3 mg ({mark})" in titles,
             f"search index: a title's dose without its mark: {titles}")
        need([(e["id"][:10], i[0]) for e in index["edicoes"] for i in e["itens"]]
             == [("2026-11-16", 1), ("2026-11-16", 0), ("2026-11-13", 1), ("2026-11-11", 1), ("2026-11-11", 2),
                 ("2026-11-09", 1), ("2026-11-06", 0), ("2026-11-04", 1)], "search index: items do not point to their sections")

    # Reader comments (PDL-160): the block's place, label, note and links are
    # site_check's job for every build; here, how the fixture's text comes out.
    com_rel = "edicoes/2026-11-11-resumo/index.html"
    com_page = (dist / com_rel).read_text(encoding="utf-8")
    com_item = region(com_page, 'id="Item-2"', "</section>")
    need("comentario" not in region(com_page, 'id="Item-1"', "</section>"), "comments: shown under another item")
    need(-1 < com_item.find('class="item-fonte"') < com_item.find('class="comentarios"') < com_item.find('class="item-feedback"'),
         "comments: not between the item's source and its feedback link")
    need(re.findall(r"<figcaption>([^<]*)</figcaption>", com_item)
         == ["Comentário de leitor — médico, SP", "Comentário de leitor"], "comments: wrong labels")
    need("&lt;b&gt;HTML&lt;/b&gt;, [link](https://exemplo.invalid/a) e https://exemplo.invalid/b." in com_item,
         "comments: markup, Markdown or an address did not come out as text")
    need('5 mg/kg</span> <span class="dose-aviso">' in com_item, "comments: a dose without the mark")
    holders = [str(p.relative_to(dist)) for p in sorted(dist.rglob("*")) if p.is_file() and p.suffix in (".html", ".xml", ".txt", ".json")
               and "MARCADOR-COMENTARIO" in p.read_text(encoding="utf-8")]
    need(holders == [com_rel], f"comments: text found in {holders}")

    # The discussion question (PDL-165): after the items, before the edition's
    # feedback line, on the editions that have one only. Its link, answers' note
    # and labels are site_check's job.
    blocks = {p.parent.name[:10]: region(text, '<section class="pergunta"', "</section>") for p in sorted((dist / "edicoes").glob("*/index.html"))
              if '<section class="pergunta"' in (text := p.read_text(encoding="utf-8"))}
    need(list(blocks) == ["2026-11-11", "2026-11-13"], f"question: shown on {list(blocks)}")
    asked = blocks.get("2026-11-11", "")
    need(com_page.find('id="Item-2"') < com_page.find('<section class="pergunta"') < com_page.find('<p class="edicao-feedback">'),
         "question: not between the items and the edition's feedback line")
    need("Como o MARCADOR-PERGUNTA &amp; &lt;b&gt;HTML&lt;/b&gt;, [link](https://exemplo.invalid/p) muda a sua prática?</p>" in asked,
         "question: markup or Markdown did not come out as text")
    need(re.findall(r'href="(#[^"]*)"', asked) == ["#Item-2"] and "Artigo fictício F" in asked, "question: does not link its item")
    need(re.findall(r"<figcaption>([^<]*)</figcaption>", asked) == ["Comentário de leitor — médico, RJ", "Comentário de leitor"],
         "question: wrong labels on the answers")
    need(re.findall(r"<h3[^>]*>([^<]*)</h3>", asked) == ["Respostas de leitores"], "question: the answers' heading reads like an item's comments")
    need("&lt;b&gt;HTML&lt;/b&gt; e [link](https://exemplo.invalid/r)." in asked and 'class="dose-aviso"' in asked,
         "question: an answer's markup did not come out as text, or its dose has no mark")
    need("comentarios" not in blocks.get("2026-11-13", "comentarios"), "question: an answers block with no answer")
    for marker in ("MARCADOR-PERGUNTA", "MARCADOR-RESPOSTA"):
        holders = [str(p.relative_to(dist)) for p in sorted(dist.rglob("*")) if p.is_file() and p.suffix in (".html", ".xml", ".txt", ".json")
                   and marker.lower() in p.read_text(encoding="utf-8").lower()]
        need(holders == [com_rel], f"question: {marker} found in {holders}")

    # Corrections log (PDL-163): built from the frontmatter, linked once per page
    # and only from the footer. It names the withdrawn edition by its date and
    # does not link it.
    log_path = dist / "correcoes" / "index.html"
    need(log_path.is_file(), "correcoes/index.html missing")
    if log_path.is_file():
        log = re.sub(r"\s+", " ", log_path.read_text(encoding="utf-8"))
        main_html = log[log.index("<main"):log.index("</main>")]
        entries = [" ".join(html.unescape(re.sub(r"<[^>]*>", "", li)).split())
                   for li in re.findall(r"<li[^>]*>(.*?)</li>", main_html)]
        want = ["Edição de 18/11/2026. Motivo: Fixture de teste <b>retirada</b>.",
                "Edição de 16/11/2026, corrigida em 20/11/2026. Motivo: Nome de fonte errado.",
                f"Edição de 16/11/2026, corrigida em 17/11/2026. Motivo: O <b>título</b> citava 5 mg/kg {mark}."]
        need(entries == want, f"corrections log: entries are {entries!r}")
        need(main_html.count('href="/edicoes/2026-11-16-resumo/"') == 2, "corrections log: corrected edition not linked")
        need("noindex" in log, "corrections log: noindex missing")
    for path in sorted(dist.rglob("*.html")):
        text = path.read_text(encoding="utf-8")
        rel = path.relative_to(dist)
        need(text[text.find("<footer"):].count(f'href="{requests_form}"') == 1, f"{rel}: footer without the requests form (PDL-164)")
        need(text.count('href="/correcoes/"') == 1, f"{rel}: corrections log not linked exactly once")
        need('href="/correcoes/"' in text[text.find("<footer"):], f"{rel}: corrections log linked outside the footer")
        if path not in (withdrawn_path, log_path):
            need("18/11/2026" not in text, f"{rel}: names the withdrawn edition's date")
        if path != withdrawn_path:
            need(f"/edicoes/{WITHDRAWN}/" not in text, f"{rel}: links the withdrawn edition")

    # 404 page (F2-07): Cloudflare Pages serves the home page with 200 for an
    # unknown path unless the build has a top-level 404.html.
    not_found = dist / "404.html"
    need(not_found.is_file(), "404.html missing")
    if not_found.is_file():
        nf = not_found.read_text(encoding="utf-8")
        need("Página não encontrada" in nf, "404: heading missing")
        need('<meta name="robots" content="noindex, nofollow">' in nf, "404: noindex meta missing")
        need(avisos["publico"] in nf, "404: audience notice missing")
        need('href="/edicoes/' not in nf, "404: links an edition")

    # Home lists the published edition.
    need(f'href="/edicoes/{PUBLISHED}/"' in home, "home: no link to the published edition")
    need("Edição de teste de 16/11/2026" in home, "home: published edition title missing")
    # Home card (PDL-107): the title's and the summary's dose marked, the lab
    # value and the date left alone, the summary's markup escaped.
    card = region(home, '<li class="cartao">', "</li>")
    texts, ok = dose_marks(region(card, "<h3>", "</h3>"), mark)
    need(texts == ["20 mg/kg/dia"] and ok, f"home: title dose marks {texts}")
    resumo = region(card, '<p class="resumo">', "</p>")
    texts, ok = dose_marks(resumo, mark)
    need(texts == [".5 mg/kg", ".5-.8 mg", "50 mg/kg/dia"] and ok, f"home: summary dose marks {texts}")
    need("&amp; &lt;b&gt;HTML&lt;/b&gt;, e 10 g/dL.</p>" in resumo and "<b>" not in home,
         "home: summary markup not escaped or lab value altered")
    need("1 artigo</li>" in home and "1 alerta</li>" in home, "home: category count of the edition missing")
    need('<link rel="alternate" type="application/rss+xml" title="PedsLetter" href="/rss.xml">' in home,
         "home: no feed autodiscovery link")

    # A title's dose with no leading zero (PDL-193): the page, its <title> and link preview, the home card and the feed.
    bare = (dist / "edicoes" / "2026-11-13-resumo" / "index.html").read_text(encoding="utf-8")
    plain_title = f"Edição de teste D: .5 mg/kg ({mark})"
    texts, ok = dose_marks(region(bare, "<h1>", "</h1>"), mark)
    need(texts == [".5 mg/kg"] and ok, f"edicoes/2026-11-13: <h1> dose marks {texts}")
    need(f"<title>{plain_title} · PedsLetter</title>" in bare and f'<meta property="og:title" content="{plain_title}">' in bare,
         "edicoes/2026-11-13: dose in the <title> or og:title not marked once")
    cards = [c for c in home.split('<li class="cartao">') if 'href="/edicoes/2026-11-13-resumo/"' in c]
    texts, ok = dose_marks(cards[0] if cards else "", mark)
    need(texts == [".5 mg/kg"] and ok, f"home: 2026-11-13 dose marks {texts}")

    # Link previews (PDL-121): edition title, AI prefix, dose marked, markup
    # escaped; the withdrawn page keeps the default text.
    og = json.loads((ROOT / "src" / "config" / "og.json").read_text(encoding="utf-8"))
    site = json.loads((ROOT / "src" / "config" / "feed.json").read_text(encoding="utf-8"))["siteUrl"].rstrip("/")
    base = f"{site}/edicoes/{PUBLISHED}/"
    need(f'<meta property="og:title" content="Edição de teste de 16/11/2026: 20 mg/kg/dia ({mark}) em 120 crianças">'
         in page, "og: edition title missing or its dose not marked once")
    need(f'<meta property="og:url" content="{base}">' in page, "og: edition url wrong")
    need(f'<link rel="canonical" href="{base}">' in page, "canonical: edition url wrong (PDL-81)")
    need(f'<meta property="og:image" content="{site}/og.png">' in page, "og: image url wrong")
    need('<meta property="og:type" content="article">' in page, "og: edition type is not article")
    og_desc = re.search(r'<meta property="og:description" content="([^"]*)"', page)
    desc = og_desc.group(1) if og_desc else ""
    need(desc.startswith(og["aiPrefix"] + " "), "og: edition description lacks the AI prefix")
    need(f"cita .5 mg/kg ({mark}), .5-.8 mg ({mark}), 50 mg/kg/dia ({mark})" in desc, "og: dose in the description not marked")
    need(f"10 g/dL ({mark})" not in desc, "og: lab value marked as a dose")
    # & is escaped and the quoted value runs to the end of the resumo, so its
    # markup stays text inside the attribute.
    need("&amp; <b>HTML</b>, e 10 g/dL." in desc, "og: description markup escaped wrongly or attribute broken")
    gone = (dist / "edicoes" / WITHDRAWN / "index.html")
    if gone.is_file():
        g = gone.read_text(encoding="utf-8")
        need('<meta property="og:title" content="Edição retirada">' in g, "og: withdrawn title is not 'Edição retirada'")
        need(f'<meta property="og:description" content="{og["description"]}">' in g,
             "og: withdrawn description is not the default")
    need(f'<meta property="og:description" content="{og["description"]}">' in home, "og: home description wrong")
    need(f'<meta property="og:url" content="{site}/">' in home, "og: home url wrong")
    need(f'<link rel="canonical" href="{site}/">' in home, "canonical: home url wrong (PDL-81)")

    # Feed (F1-08): the published edition only, dose marked, markup escaped.
    feed_path = dist / "rss.xml"
    if not feed_path.is_file():
        out.append("feed: rss.xml missing")
        return out
    feed_src = feed_path.read_text(encoding="utf-8")
    items = ET.fromstring(feed_src).findall("channel/item")
    need(len(items) == 6, f"feed: {len(items)} items, expected 6")
    if items:
        it = items[0]
        need(it.findtext("title") == f"Edição de teste de 16/11/2026: 20 mg/kg/dia ({mark}) em 120 crianças",
             "feed: published title missing or its dose not marked once")
        need(it.findtext("link") == f"{site}/edicoes/{PUBLISHED}/", "feed: link wrong")
        need(it.findtext("pubDate") == "Mon, 16 Nov 2026 00:00:00 GMT", "feed: pubDate wrong (day shift?)")
        desc = it.findtext("description") or ""
        need(f"cita .5 mg/kg ({mark}), .5-.8 mg ({mark}), 50 mg/kg/dia ({mark})" in desc, "feed: dose in the summary not marked")
        need(plain_title in [i.findtext("title") for i in items], "feed: title dose with no leading zero not marked once")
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
