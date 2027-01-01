"""Walk the built site and fail when a page breaks a §4 or §5 rule (F1-03).

Rules checked on `dist/` (AGENTS.md §4 and §5, ADR-002, ADR-0007). Indexing
depends on the switch `indexavel` in `src/config/indexing.json` (PDL-86):

- switch on: the sitemap (`sitemap` in `indexing.json`) exists, parses as XML
  with no DOCTYPE and a sitemaps.org `urlset` root, and lists at least one URL,
  each once, under `siteUrl` and naming a page in the build; each listed page
  has no `noindex` (nor `none`) in its robots meta, carries the `robots`
  directive of `indexing.json` (`noarchive`) and has its canonical equal to the
  listed URL; every other page has `noindex`; no other sitemap file exists;
  `robots.txt` has exactly one `Sitemap` line, `siteUrl/<sitemap>`; `/*` in
  `_headers` has no `X-Robots-Tag` with `noindex` (Cloudflare would add it to
  every page) and each `noindexHeaderPaths` rule has one;
- switch off: every `.html` page has `<meta name="robots">` whose content
  includes `noindex`; no sitemap file and no `Sitemap` line in `robots.txt`;
  `/*` in `_headers` has `X-Robots-Tag` with `noindex`;
- every page carries the audience notice, and every page matched by
  `aiNoticePaths` also carries the AI notice and the clinical-judgement line of
  `avisos.json` (text after HTML parsing, with
  entities decoded and whitespace collapsed; text inside `<script>`,
  `<style>`, `<template>`, `<noscript>`, `<title>`, `<textarea>` or an element
  with `hidden` does not count); on a page that has an element with the class
  `aiNoticeBodyClass` (the edition body), the AI notice comes before it (F3-10);
- a page with that edition body (a published edition) has a link to the
  feedback form of `src/config/feedback.json` with the edition's address filled
  in, and each of its items has one that also names the item; a withdrawn
  edition has none; on any page, a link to a Google Form goes to that form and
  fills in only the page, the reference and one of the form's topics (PDL-158),
  or is the bare address of the requests form of `src/config/requests.json` (PDL-164);
- the discussion question (PDL-165) appears at most once, outside the items of a
  published edition, with one form link that names the edition, the question and
  the topic "comentario"; no other link of an edition chooses the topic;
- reader comments (PDL-160) appear only inside an item or the discussion question
  of a published edition, one block in each, each with the opinion note first and a label of
  `src/config/comments.json` (a state is one of its `ufs`) under each comment,
  and hold text only: no link, image or other element;
- the sources page (`sourcesPage`) shows every source of `sources.json` once,
  with its scope, its domains, a link to its `site` and one feedback link that
  names it, shows no other source, and has one link to suggest a source (PDL-159);
- no third-party request from the site's own templates and styles (F3-10):
  no resource attribute (`<link href>`, `<script src>`, `<iframe src>`,
  `<object data>`, `<embed src>`, `<video src|poster>`, `<audio src>`,
  `<source src|srcset>`, `<track src>`, `<use href>`, `<image href>`,
  `<base href>`), and no `url()`, `image-set()` string or `@import` in a
  `style` attribute, a `<style>` element or a built `.css` file, points to
  another origin (`scheme:` other than `data:`, or `//host`, after removing the
  tabs, newlines and control characters browsers drop and reading a backslash as `/`).
  Edition images (`<img>`) load from their host, as Filipe decided on
  2026-11-28, and links (`<a href>`) are navigation, not requests;
- every `<script>` is a file of the site itself (PDL-173, ADR-0008): a `src`
  that names a file in the build, no inline body and no `href` (what an SVG
  script loads). `on…=` attributes and markup that only a browser would read
  as a script are left to the CSP, which blocks them;
- no `<link rel="sitemap">`, and no sitemap file (`sitemap*.xml`,
  `sitemap*.xml.gz` or `sitemap*.txt`) other than the one above;
- `robots.txt` exists and has no `Disallow` line;
- `_headers` has a `/*` rule with a `Content-Security-Policy` that is the site
  policy (PDL-173, below), and a `Strict-Transport-Security` with `max-age` of at least a year and
  `includeSubDomains` (PDL-81); no rule detaches `X-Robots-Tag` or HSTS with
  `!`, and only a `calcHeaderPaths` rule detaches the CSP: that rule comes
  after `/*`, detaches first and then sets the calculator policy (PDL-57);
- every page gets, from `_headers` as Cloudflare applies it (rules in file
  order, a header set by several matching rules joined with a comma, `!`
  removing only what earlier rules and earlier lines added), HSTS as above
  and a CSP whose every policy is the page's own. Both kinds have `script-src
  'self'`, `script-src-elem` absent or `'self'`, `script-src-attr` absent or
  `'none'`, and no `report-uri` or `report-to`. The site policy adds
  `connect-src 'self'` (PDL-173); the calculator policy, on a `calcPagePaths`
  page, adds `connect-src 'none'` and `form-action 'none'` (PDL-57). A
  fixture page takes the headers of its production path
  (`fixtureHeaderAlias`). The emulation reads
  path patterns with at most one `*` splat; a placeholder (`:name`), a second
  splat or a host pattern is a finding;
- every page has exactly one `<link rel="canonical">` outside `<template>` and
  `<noscript>`, under `siteUrl` and equal to `og:url` (PDL-81); it names an
  address and fetches nothing, so it is not a third-party request;
- every page has the link-preview tags (PDL-121): `og:title`, `og:description`,
  `og:type`, `og:url`, `og:image` with width, height and alt, `og:locale`,
  `og:site_name` and `twitter:card`, outside `<template>` and `<noscript>`;
  `og:url` sits under `siteUrl`, `og:image` is exactly `siteUrl` plus the
  image of `og.json` and that file is in the build; an `og:description` other
  than the default starts with the AI prefix, and every dose in it, in
  `og:title` and in the page `<title>` (the first one outside `<template>` and
  `<noscript>`) is followed by its mark (PDL-107);
- at least one page exists, so an empty build never passes;
- the RSS feed (F1-08) exists at the path in `src/config/feed.json`, parses as
  XML with no DOCTYPE, has an `rss` root of version 2.0 and one `channel`
  whose description holds both notices, and at most `limite` items, each with
  a title, a link under `siteUrl` to a page in the build, a matching guid and a description holding
  the AI notice, where every dose from `dose-patterns.json` in the title or the
  description is followed by its mark. Its `X-Robots-Tag` comes from the `/*`
  rule (switch off) or its own rule (switch on);
- the search index (PDL-93) exists at the path in `src/config/search.json` and
  holds exactly the published editions of the build (the pages with an edition
  body), never a withdrawn one; each item names a section of its edition's page
  (0 when none matched it), and every dose in a title is followed by its mark.

The notice wording comes from `src/config/avisos.json` (the file `site.ts`
imports), the path rules from `src/config/site-check.json` and the feed rules
from `src/config/feed.json` and `src/config/dose-patterns.json`, the
link-preview rules from `src/config/og.json`, the switch and its rules from
`src/config/indexing.json`, the search index path from `src/config/search.json`, the feedback form from `src/config/feedback.json`,
the requests form from `src/config/requests.json` and the sources from `src/config/sources.json`.

CLI (exit 0 clean, 1 findings, 2 setup error):

    python3 scripts/site_check.py dist

`--csp-for <URL path> <_headers file>` prints the Content-Security-Policy
Cloudflare would send for that path, as one comma-joined value (exit 1 when
none); `tests/calculator.browser.mjs` serves the fixture pages with it.
"""

from __future__ import annotations

import fnmatch
import json
import re
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urljoin, urlsplit

CONFIG_DIR = Path(__file__).resolve().parent.parent / "src" / "config"
SPACES = re.compile(r"\s+")
SITEMAP_FILE = re.compile(r"sitemap.*\.(xml|xml\.gz|txt)", re.IGNORECASE)
# Text inside these never reaches the reader, so a notice there does not count.
HIDDEN_TEXT = {"script", "style", "template", "noscript", "title", "textarea"}
# A robots meta inside these is not applied by the browser or the crawler.
INERT = {"template", "noscript"}
# Void elements never get an end tag, so they never open a hiding scope.
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
HSTS_MIN_AGE = 31536000  # one year (PDL-81)
ROBOTS_LINE = re.compile(r"^\s*(disallow|sitemap)\s*:(.*)$", re.IGNORECASE)
SITEMAP_NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
# Robots directives that keep a page out of the index ("none" is noindex, nofollow).
NOINDEX_TOKENS = {"noindex", "none"}
# Attributes that make the browser fetch a resource; <img> is left out (see above).
RESOURCE_ATTRS = {
    "link": ("href",), "script": ("src", "href", "xlink:href"), "iframe": ("src",), "object": ("data",), "embed": ("src",),
    "video": ("src", "poster"), "audio": ("src",), "source": ("src", "srcset"), "track": ("src",),
    "use": ("href", "xlink:href"), "image": ("href", "xlink:href"), "base": ("href",),
}
# url(...), @import "..." and the quoted strings of image-set(...) in CSS; each
# captured target is checked by is_external.
CSS_URL = re.compile(
    r"""url\(\s*(?:"([^"]*)"|'([^']*)'|([^)\s]*))\s*\)|@import\s+(?:"([^"]*)"|'([^']*)')"""
    r"""|image-set\(\s*(?:"([^"]*)"|'([^']*)')""",
    re.IGNORECASE,
)
# Browsers drop tabs and newlines anywhere in a URL and C0 controls or spaces at its ends.
FORM_URL = re.compile(r"https://docs\.google\.com/forms/d/e/[\w-]+/viewform")
FORM_ENTRY = re.compile(r"entry\.\d+")
EDITION_PAGE = re.compile(r"edicoes/[^/]+/index\.html")
URL_NOISE = re.compile(r"[\t\n\r]")
SCHEME = re.compile(r"^[a-z][a-z0-9+.-]*:", re.IGNORECASE)


class SetupError(Exception):
    pass


@dataclass(frozen=True)
class Finding:
    path: str
    message: str

    def __str__(self) -> str:
        return f"{self.path}: {self.message}"


@dataclass(frozen=True)
class FeedRules:
    site_url: str
    path: str
    limit: int


@dataclass(frozen=True)
class OgRules:
    image: str
    width: int
    height: int
    description: str
    ai_prefix: str


@dataclass(frozen=True)
class IndexingRules:
    """The switch and its rules (PDL-86, `src/config/indexing.json`)."""
    on: bool
    sitemap: str
    robots: str
    noindex_header_paths: tuple[str, ...]


@dataclass(frozen=True)
class FeedbackRules:
    form_url: str
    topic: str
    # The form asks each question once per topic path, so one value goes to several fields.
    pages: tuple[str, ...]
    items: tuple[str, ...]
    source: str
    topics: tuple[str, ...]
    # The topic of the Fontes page's links (PDL-159).
    source_topic: str = ""
    # The topic of the discussion question's link (PDL-165) and the text before the question in its item field.
    question_topic: str = ""
    question_label: str = ""


@dataclass(frozen=True)
class CommentRules:
    """The texts around a reader comment (PDL-160, `src/config/comments.json`)."""
    note: str
    labels: frozenset[str]


@dataclass(frozen=True)
class SourceRules:
    """The page that lists the sources (PDL-159) and what it must show."""
    page: str
    # (name, scope, domains, site) of each source; a journal has no domain, and site may be "".
    entries: tuple[tuple[str, str, tuple[str, ...], str], ...]


@dataclass(frozen=True)
class Rules:
    avisos: dict[str, str]
    ai_notice_paths: list[str] = field(default_factory=list)
    # Pages that get the calculator policy (PDL-57).
    calc_page_paths: list[str] = field(default_factory=list)
    ai_notice_body_class: str = ""
    feed: FeedRules | None = None
    dose: re.Pattern[str] | None = None
    dose_mark: str = ""
    og: OgRules | None = None
    # None checks the site as with the switch off.
    indexing: IndexingRules | None = None
    # The feedback form (PDL-158); None skips that check.
    feedback: FeedbackRules | None = None
    # The address of the feature requests and polls form (PDL-164).
    requests_url: str = ""
    # The sources page (PDL-159); None skips that check.
    sources: SourceRules | None = None
    # The search index under dist/ (PDL-93); "" skips that check.
    search_index: str = ""
    # Reader comments (PDL-160); None skips that check.
    comments: CommentRules | None = None
    # `_headers` patterns that may detach the /* CSP for the calculator policy (PDL-57).
    calc_header_paths: list[str] = field(default_factory=list)
    # dist-relative prefix of a fixture page -> the production prefix whose headers it gets.
    fixture_header_alias: dict[str, str] = field(default_factory=dict)

    @property
    def indexing_on(self) -> bool:
        return self.indexing is not None and self.indexing.on


# Link-preview tags every page carries (PDL-121): og:* as property, twitter:* as name.
OG_TAGS = (
    "og:title", "og:description", "og:type", "og:url", "og:image", "og:image:width", "og:image:height",
    "og:image:alt", "og:locale", "og:site_name", "twitter:card",
)


def source_entries(sources: dict) -> tuple[tuple[str, str, tuple[str, ...], str], ...]:
    """The journals, then the organizations; tier 2 entries with the same name are one source."""
    orgs: dict[tuple[str, str, str], list[str]] = {}
    for e in sources["tier2"]:
        orgs.setdefault((e["nome"], e["escopo"], e.get("site", "")), []).append(e["domain"])
    return (*((j["name"], j["escopo"], (), j.get("site", "")) for j in sources["tier1"]["journals"]),
            *((name, scope, tuple(domains), site) for (name, scope, site), domains in orgs.items()))


def load_rules(config_dir: Path = CONFIG_DIR) -> Rules:
    try:
        avisos = json.loads((config_dir / "avisos.json").read_text(encoding="utf-8"))
        paths = json.loads((config_dir / "site-check.json").read_text(encoding="utf-8"))
        feed = json.loads((config_dir / "feed.json").read_text(encoding="utf-8"))
        doses = json.loads((config_dir / "dose-patterns.json").read_text(encoding="utf-8"))
        og = json.loads((config_dir / "og.json").read_text(encoding="utf-8"))
        indexing = json.loads((config_dir / "indexing.json").read_text(encoding="utf-8"))
        feedback = json.loads((config_dir / "feedback.json").read_text(encoding="utf-8"))
        requests = json.loads((config_dir / "requests.json").read_text(encoding="utf-8"))
        sources = json.loads((config_dir / "sources.json").read_text(encoding="utf-8"))
        comments = json.loads((config_dir / "comments.json").read_text(encoding="utf-8"))
        question = json.loads((config_dir / "question.json").read_text(encoding="utf-8"))
        search = json.loads((config_dir / "search.json").read_text(encoding="utf-8"))
        if doses["flags"] != "i":
            raise ValueError("dose-patterns.json: only the i flag is shared with JavaScript")
        if not isinstance(indexing["indexavel"], bool):
            raise ValueError("indexing.json: indexavel must be true or false")
        rules = Rules(
            avisos={"publico": avisos["publico"], "curadoriaIA": avisos["curadoriaIA"],
                    "julgamentoClinico": avisos["julgamentoClinico"]},
            ai_notice_paths=list(paths["aiNoticePaths"]),
            calc_page_paths=list(paths["calcPagePaths"]),
            ai_notice_body_class=str(paths["aiNoticeBodyClass"]),
            feed=FeedRules(str(feed["siteUrl"]).rstrip("/"), str(feed["path"]), int(feed["limite"])),
            dose=re.compile("|".join(f"(?:{p})" for p in doses["patterns"]), re.IGNORECASE),
            dose_mark=str(doses["mark"]),
            og=OgRules(str(og["image"]).lstrip("/"), int(og["width"]), int(og["height"]),
                       str(og["description"]), str(og["aiPrefix"])),
            indexing=IndexingRules(indexing["indexavel"], str(indexing["sitemap"]), str(indexing["robots"]),
                                   tuple(str(p) for p in indexing["noindexHeaderPaths"])),
            feedback=FeedbackRules(str(feedback["formUrl"]), str(feedback["campos"]["assunto"]),
                                   tuple(str(f) for f in feedback["campos"]["paginas"]),
                                   tuple(str(f) for f in feedback["campos"]["itens"]), str(feedback["campos"]["fonte"]),
                                   tuple(str(t) for t in feedback["assuntos"].values()),
                                   str(feedback["assuntos"]["fonte"]), str(feedback["assuntos"]["comentario"]),
                                   str(question["titulo"])),
            requests_url=str(requests["formUrl"]),
            search_index=str(search["index"]),
            sources=SourceRules(str(paths["sourcesPage"]), source_entries(sources)),
            comments=CommentRules(normalize(str(comments["nota"])), frozenset(
                normalize(t) for t in (comments["rotulo"], *(comments["rotuloMedico"].replace("{uf}", uf)
                                                             for uf in comments["ufs"])))),
            calc_header_paths=[str(p) for p in paths["calcHeaderPaths"]],
            fixture_header_alias={str(k): str(v) for k, v in paths["fixtureHeaderAlias"].items()},
        )
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise SetupError(f"cannot read the site-check config: {exc}") from exc
    if not all(isinstance(v, str) and v.strip() for v in rules.avisos.values()):
        raise SetupError("a notice in avisos.json is empty")
    if rules.feed and not (rules.feed.site_url.startswith("https://") and rules.feed.path and rules.feed.limit > 0):
        raise SetupError("feed.json needs an https siteUrl, a path and a positive limite")
    if rules.og and not (rules.og.image and rules.og.description.strip() and rules.og.ai_prefix.strip()):
        raise SetupError("og.json needs an image, a description and an aiPrefix")
    ix = rules.indexing
    if ix and not (SITEMAP_FILE.fullmatch(ix.sitemap) and ix.robots.strip()
                   and not {t.strip().lower() for t in ix.robots.split(",")} & NOINDEX_TOKENS):
        raise SetupError("indexing.json needs a sitemap*.xml name and a robots directive without noindex")
    fb = rules.feedback
    entries = (fb.topic, *fb.pages, *fb.items, fb.source) if fb else ()
    if fb and not (FORM_URL.fullmatch(fb.form_url) and fb.topics and fb.pages and fb.items
                   and all(FORM_ENTRY.fullmatch(e) for e in entries) and len(set(entries)) == len(entries)):
        raise SetupError("feedback.json needs a public /viewform formUrl, distinct entry IDs for each field and the topics")
    if not FORM_URL.fullmatch(rules.requests_url) or (fb and rules.requests_url == fb.form_url):
        raise SetupError("requests.json needs a public /viewform formUrl of its own")
    if not rules.search_index.strip("/"):
        raise SetupError("search.json needs an index path")
    check_calc_paths(rules)
    return rules


def check_calc_paths(rules: Rules) -> None:
    """Every calculator page sits under a calculator header rule, so the page list and `_headers` cannot drift (PDL-57)."""
    for p in rules.calc_header_paths:
        if not (p.startswith("/") and p.endswith("/*") and p.count("*") == 1 and ":" not in p):
            raise SetupError(f"site-check.json: calcHeaderPaths entry {p!r} must be /<path>/*")
    for k, v in rules.fixture_header_alias.items():
        if not (k.endswith("/") and v.endswith("/") and not k.startswith("/") and not v.startswith("/")):
            raise SetupError(f"site-check.json: fixtureHeaderAlias {k!r} -> {v!r} must be relative folders")
    for glob in rules.calc_page_paths:
        url = "/" + alias(glob, rules)
        if not any(url.startswith(p[:-1]) for p in rules.calc_header_paths):
            raise SetupError(f"site-check.json: calcPagePaths entry {glob!r} is under no calcHeaderPaths rule")


def alias(rel: str, rules: Rules) -> str:
    """A fixture page's dist-relative path mapped to the production path whose headers it gets."""
    for prefix, target in rules.fixture_header_alias.items():
        if rel.startswith(prefix):
            return target + rel[len(prefix):]
    return rel


def normalize(text: str) -> str:
    return SPACES.sub(" ", text).strip()


def is_external(url: str) -> bool:
    """A URL the browser would fetch from another origin: `//host` or any scheme but `data:`."""
    u = URL_NOISE.sub("", url).strip("\x00\x01\x02\x03\x04\x05\x06\x07\x08\x0b\x0c\x0e\x0f\x10\x11\x12\x13"
                                        "\x14\x15\x16\x17\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f ").replace("\\", "/")
    return u.startswith("//") or (bool(SCHEME.match(u)) and not u.lower().startswith("data:"))


def srcset_urls(value: str) -> list[str]:
    return [c.strip().split()[0] for c in value.split(",") if c.strip()]


def css_external(css: str) -> list[str]:
    return [u for m in CSS_URL.finditer(css) for u in [next(g for g in m.groups() if g is not None)] if is_external(u)]


# The elements of a comment block; `span` is the dose mark's.
COMMENT_TAGS = frozenset(("div", "h3", "p", "figure", "blockquote", "figcaption", "span"))


@dataclass
class CommentBlock:
    item: str
    comments: int = 0
    # The text of the note above the first comment, and of each comment's label.
    note: str = ""
    labels: list[str] = field(default_factory=list)
    other_tags: int = 0


# What a link or a comment inside the discussion question's block (PDL-165) has in place of an item id.
QUESTION = "pergunta"


class PageParser(HTMLParser):
    def __init__(self, body_class: str = "") -> None:
        super().__init__(convert_charrefs=True)
        self.text: list[str] = []
        self.robots: list[str] = []
        # Every <script> as [src or None, has an href, inline text] (PDL-173).
        self.scripts: list[list] = []
        self._in_script = False
        self.sitemap_link = False
        # Link-preview tags (PDL-121): first value of each og:* property and twitter:* name.
        self.og: dict[str, str] = {}
        # Every <link rel="canonical"> href outside <template> and <noscript> (PDL-81).
        self.canonical: list[str] = []
        # Every <a href> outside <template> and <noscript>, with the id of the
        # edition item (<section class="item">) it sits in, QUESTION in the
        # discussion question's block, or "" (PDL-158, PDL-165).
        self.links: list[tuple[str, str]] = []
        self.items: list[str] = []
        # The question's text in each <section class="pergunta">, and the blocks found inside an item.
        self.questions: list[str] = []
        self._question_text: int | None = None
        self.nested_questions = 0
        self._item = ""
        self._item_depth = 0
        # The texts and the link addresses of each <li class="fonte"> (PDL-159).
        self.sources: list[tuple[list[str], list[str]]] = []
        self._source_depth: int | None = None
        # Each block of reader comments (PDL-160), and the comments found outside one.
        self.comments: list[CommentBlock] = []
        self._comment_depth: int | None = None
        self.stray_comments = 0
        # Text of the first <title> outside <template> and <noscript>, the one a
        # browser shows in the tab (PDL-107); None when there is none.
        self.title: str | None = None
        self._title_open = False
        self.external: list[str] = []
        self.body_class = body_class
        # Visible text collected before the first element with body_class, or None.
        self.text_before_body: str | None = None
        self._in_style = False
        # Every open non-void element as (tag, hides text, makes a meta inert),
        # innermost last, so an end tag closes the element a browser would.
        self._stack: list[tuple[str, bool, bool]] = []

    def _hidden(self) -> bool:
        return any(h for _, h, _ in self._stack)

    def _inert(self) -> bool:
        return any(i for _, _, i in self._stack)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        # A repeated attribute counts once, with its first value, as in a browser.
        a = {k.lower(): (v or "") for k, v in reversed(attrs)}
        if tag == "script":
            self.scripts.append([a.get("src"), "href" in a or "xlink:href" in a, ""])
            self._in_script = True
        if tag == "meta" and a.get("name", "").strip().lower() == "robots" and not self._inert():
            self.robots.append(a.get("content", ""))
        if tag == "meta" and not self._inert():
            key = a.get("property", "").strip().lower() or a.get("name", "").strip().lower()
            if key.startswith(("og:", "twitter:")):
                self.og.setdefault(key, a.get("content", "").strip())
        rel = set(a.get("rel", "").lower().split())
        if tag == "link" and "sitemap" in rel:
            self.sitemap_link = True
        # rel="canonical" names the page's address; the browser fetches nothing (PDL-81).
        canonical_only = tag == "link" and rel == {"canonical"}
        if canonical_only and not self._inert():
            self.canonical.append(a.get("href", "").strip())
        if tag == "a" and not self._inert():
            self.links.append((a.get("href", "").strip(), self._item))
            if self._source_depth is not None:
                self.sources[-1][1].append(a.get("href", "").strip())
        if tag == "li" and "fonte" in a.get("class", "").split() and not self._inert():
            self.sources.append(([], []))
            self._source_depth = len(self._stack)
        if tag == "section" and "item" in a.get("class", "").split() and not self._inert():
            self._item, self._item_depth = a.get("id", ""), len(self._stack)
            self.items.append(self._item)
        if tag == "section" and QUESTION in a.get("class", "").split() and not self._inert():
            self.questions.append("")
            if self._item:  # an item's links keep the item's rules
                self.nested_questions += 1
            else:
                self._item, self._item_depth = QUESTION, len(self._stack)
        if "pergunta-texto" in a.get("class", "").split() and self._item == QUESTION and not self._inert():
            self._question_text = len(self._stack)
        self._comment_start(tag, set(a.get("class", "").split()))
        for attr in () if canonical_only else RESOURCE_ATTRS.get(tag, ()):
            urls = srcset_urls(a.get(attr, "")) if attr == "srcset" else [a.get(attr, "")]
            self.external.extend(u for u in urls if is_external(u))
        self.external.extend(css_external(a.get("style", "")))
        if tag == "style":
            self._in_style = True
        if (self.body_class and self.text_before_body is None
                and self.body_class in a.get("class", "").split()):
            self.text_before_body = " ".join(self.text)
        if tag == "title" and self.title is None and not self._inert():
            self.title = ""
            self._title_open = True
        hidden = tag in HIDDEN_TEXT or "hidden" in a
        if tag not in VOID:
            self._stack.append((tag, hidden, tag in INERT))

    def _comment_start(self, tag: str, classes: set[str]) -> None:
        if self._inert():
            return
        if self._comment_depth is None:
            if "comentarios" in classes:
                self.comments.append(CommentBlock(self._item))
                self._comment_depth = len(self._stack)
            elif "comentario" in classes:
                self.stray_comments += 1
            return
        block = self.comments[-1]
        block.other_tags += tag not in COMMENT_TAGS or "comentarios" in classes
        block.comments += "comentario" in classes
        if tag == "figcaption":
            block.labels.append("")

    def _comment_data(self, data: str) -> None:
        if self._comment_depth is None:
            return
        block, tags = self.comments[-1], [t for t, _, _ in self._stack[self._comment_depth:]]
        if "figcaption" in tags and block.labels:
            block.labels[-1] += data
        elif "p" in tags and "figure" not in tags and not block.comments:
            block.note += data

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        # Browsers ignore `/>` on a non-void element and leave it open.
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        if tag == "style":
            self._in_style = False
        if tag == "script":
            self._in_script = False
        if tag == "title":
            self._title_open = False
        for i in range(len(self._stack) - 1, -1, -1):
            if self._stack[i][0] == tag:
                del self._stack[i:]
                if self._item and i <= self._item_depth:
                    self._item = ""
                if self._source_depth is not None and i <= self._source_depth:
                    self._source_depth = None
                if self._comment_depth is not None and i <= self._comment_depth:
                    self._comment_depth = None
                if self._question_text is not None and i <= self._question_text:
                    self._question_text = None
                break

    def handle_data(self, data: str) -> None:
        if self._in_style:
            self.external.extend(css_external(data))
        if self._in_script:
            self.scripts[-1][2] += data
        if self._title_open and self.title is not None:
            self.title += data
        if not self._hidden():
            self._comment_data(data)
            self.text.append(data)
            if self._question_text is not None:
                self.questions[-1] += data
            if self._source_depth is not None and data.strip():
                self.sources[-1][0].append(normalize(data))


def matches(rel: str, patterns: list[str]) -> bool:
    return any(fnmatch.fnmatchcase(rel, p) for p in patterns)


def unmarked_doses(text: str, rules: Rules) -> int:
    if rules.dose is None:
        return 0
    mark = f" ({rules.dose_mark})"
    return sum(1 for m in rules.dose.finditer(text) if not text.startswith(mark, m.end()))


def check_og(rel: str, og: dict[str, str], rules: Rules, dist: Path | None) -> list[Finding]:
    """Link-preview tags (PDL-121): present, absolute under siteUrl, image in the build, AI text flagged."""
    if rules.og is None or rules.feed is None:
        return []
    out = [Finding(rel, f"{tag} missing") for tag in OG_TAGS if not og.get(tag)]
    prefix = rules.feed.site_url + "/"
    url, image = og.get("og:url", ""), og.get("og:image", "")
    if url and not url.startswith(prefix):
        out.append(Finding(rel, f"og:url outside {prefix}"))
    if image and image != prefix + rules.og.image:
        out.append(Finding(rel, f"og:image is not {prefix}{rules.og.image}"))
    elif image and dist is not None and not (dist / rules.og.image).is_file():
        out.append(Finding(rel, f"og:image {rules.og.image} is not in the build"))
    description = normalize(og.get("og:description", ""))
    if description and description != normalize(rules.og.description) and not description.startswith(
            normalize(rules.og.ai_prefix)):
        out.append(Finding(rel, f"og:description lacks the AI prefix {rules.og.ai_prefix!r}"))
    if n := unmarked_doses(description, rules):
        out.append(Finding(rel, f"og:description: {n} dose(s) without the mark"))
    if n := unmarked_doses(normalize(og.get("og:title", "")), rules):
        out.append(Finding(rel, f"og:title: {n} dose(s) without the mark"))
    return out


def check_canonical(rel: str, hrefs: list[str], og_url: str, rules: Rules) -> list[Finding]:
    """One canonical link (PDL-81), absolute under siteUrl and equal to og:url."""
    if rules.feed is None:
        return []
    if len(hrefs) != 1:
        return [Finding(rel, f'{len(hrefs)} <link rel="canonical"> elements, expected 1')]
    prefix = rules.feed.site_url + "/"
    if not hrefs[0].startswith(prefix):
        return [Finding(rel, f"canonical outside {prefix}")]
    if hrefs[0] != og_url:
        return [Finding(rel, "canonical differs from og:url")]
    return []


def check_robots_meta(rel: str, tokens: set[str], loc: str | None, canonical: list[str], rules: Rules) -> list[Finding]:
    """A page the sitemap lists is open and carries the indexing directive; any other page has noindex (PDL-86)."""
    if loc is None or rules.indexing is None or not rules.indexing.on:
        return [] if "noindex" in tokens else [Finding(rel, 'no <meta name="robots"> with noindex')]
    out = []
    if tokens & NOINDEX_TOKENS:
        out.append(Finding(rel, "in the sitemap but has noindex"))
    want = {t.strip().lower() for t in rules.indexing.robots.split(",")}
    if not want <= tokens:
        out.append(Finding(rel, f"robots meta without {rules.indexing.robots}"))
    if len(canonical) == 1 and canonical[0] != loc:
        out.append(Finding(rel, "canonical differs from the sitemap URL"))
    return out


def is_google_form(url: str) -> bool:
    """A link to any Google Form: a short link, or a docs.google.com path with /forms/ (an account prefix included)."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    host = (parts.hostname or "").rstrip(".")
    return host == "forms.gle" or (host == "docs.google.com" and "/forms/" in parts.path)


def check_feedback(rel: str, parser: PageParser, rules: Rules) -> list[Finding]:
    """Links to the feedback form (PDL-158): where each one goes and what it fills in."""
    fb, feed = rules.feedback, rules.feed
    if fb is None or feed is None:
        return []
    out: list[Finding] = []
    edition = EDITION_PAGE.fullmatch(rel)
    found: list[tuple[str, str, str]] = []  # (item id, page, item named) of each well-formed link
    topics: list[str | None] = []  # the topic of each link in the question's block
    for href, item in parser.links:
        if not is_google_form(href) or href == rules.requests_url:  # the requests form takes no query (PDL-164)
            continue
        # An edition does not choose the topic for the reader (PDL-158), except in its question's block (PDL-165).
        allowed = {"usp", *fb.pages, *fb.items} | ({fb.topic} if item == QUESTION else set() if edition else {fb.topic, fb.source})
        base, _, query = href.partition("?")
        pairs = parse_qsl(query, keep_blank_values=True)
        values = dict(pairs)
        if base != fb.form_url:
            out.append(Finding(rel, "a link goes to another Google Form"))
        elif len(values) != len(pairs) or set(values) - allowed:
            out.append(Finding(rel, "feedback link fills in a field it must not"))
        elif values.get(fb.topic, fb.topics[0]) not in fb.topics:
            out.append(Finding(rel, "feedback link names a topic the form does not have"))
        elif any(len({values.get(f, "") for f in fields}) != 1 for fields in (fb.pages, fb.items)):
            out.append(Finding(rel, "feedback link fills in the page or the item in some topics only"))
        elif not (at := values.get(fb.pages[0], "")).startswith(f"{feed.site_url}/"):
            out.append(Finding(rel, "feedback link without the page's address"))
        elif unmarked_doses(named := values.get(fb.items[0], ""), rules) or unmarked_doses(values.get(fb.source, ""), rules):
            out.append(Finding(rel, "feedback link names a dose without the mark"))
        else:
            found.append((item, at, named))
            topics += [values.get(fb.topic)] if item == QUESTION else []
    if parser.questions and not (edition and parser.text_before_body is not None):
        out.append(Finding(rel, "discussion question outside a published edition"))
    if parser.text_before_body is None:
        if edition and found:
            out.append(Finding(rel, "feedback link on a withdrawn edition"))
        return out
    here = f"{feed.site_url}/{rel.removesuffix('index.html')}"
    if len(parser.questions) > 1:
        out.append(Finding(rel, "more than one discussion question"))
    if parser.nested_questions:
        out.append(Finding(rel, "discussion question inside an item"))
    elif parser.questions:
        text = normalize(parser.questions[0])
        if not text:
            out.append(Finding(rel, "discussion question without its text"))
        if ([(p, r) for i, p, r in found if i == QUESTION], topics) != ([(here, f"{fb.question_label}: {text}")], [fb.question_topic]):
            out.append(Finding(rel, "the discussion question needs one form link, naming this edition, the question and its topic"))
    if [(p, r) for i, p, r in found if not i] != [(here, "")]:
        out.append(Finding(rel, "a published edition needs one feedback link of its own, naming it"))
    for n, item in enumerate(parser.items, 1):
        links = [(p, r) for i, p, r in found if i == item]
        if not (len(links) == 1 and links[0][0] == here and re.match(rf"Item {n}: \S", links[0][1])):
            out.append(Finding(rel, f"item {n} needs one feedback link, naming it and this edition"))
    return out


def check_comments(rel: str, parser: PageParser, rules: Rules) -> list[Finding]:
    """Reader comments (PDL-160): where they sit, the note above them and the label under each."""
    cr = rules.comments
    if cr is None or not (parser.comments or parser.stray_comments):
        return []
    if not EDITION_PAGE.fullmatch(rel) or parser.text_before_body is None:
        return [Finding(rel, "reader comment outside a published edition")]
    out = []
    if parser.stray_comments or any(not b.item for b in parser.comments):
        out.append(Finding(rel, "reader comment outside its item's block"))
    if len({b.item for b in parser.comments}) != len(parser.comments):
        out.append(Finding(rel, "an item has two blocks of reader comments"))
    for b in parser.comments:
        if normalize(b.note) != cr.note:
            out.append(Finding(rel, f"{b.item}: reader comments without the opinion note above them"))
        if not b.comments or len(b.labels) != b.comments or any(normalize(t) not in cr.labels for t in b.labels):
            out.append(Finding(rel, f"{b.item}: a reader comment needs a label of comments.json"))
        if b.other_tags:
            out.append(Finding(rel, f"{b.item}: a reader comment holds more than text"))
    return out


def check_sources(rel: str, parser: PageParser, rules: Rules) -> list[Finding]:
    """The sources page (PDL-159): each source of sources.json once, with its scope, its domains, its site and
    a feedback link that names it; then one link to suggest a source, which names none."""
    src, fb, feed = rules.sources, rules.feedback, rules.feed
    if src is None or fb is None or feed is None or rel != src.page:
        return []
    here = f"{feed.site_url}/{rel.removesuffix('index.html')}"

    def named(hrefs: list[str]) -> list[str | None]:
        """The source each form link fills in (None: no source); a link with another topic or page is ""."""
        forms = [dict(parse_qsl(h.partition("?")[2], keep_blank_values=True)) for h in hrefs if is_google_form(h)]
        return [v.get(fb.source) if v.get(fb.topic) == fb.source_topic and v.get(fb.pages[0]) == here else ""
                for v in forms]

    out: list[Finding] = []
    for name, scope, domains, site in src.entries:
        # The first text of an entry is its name: "JAMA" is also part of other names.
        shown = [(texts, hrefs) for texts, hrefs in parser.sources if texts[:1] == [normalize(name)]]
        if len(shown) != 1:
            out.append(Finding(rel, f"source {name!r} of sources.json shown {len(shown)} times, expected once"))
            continue
        texts, hrefs = shown[0]
        out.extend(Finding(rel, f"source {name!r} without {t!r}") for t in (scope, *domains) if normalize(t) not in texts)
        if [h for h in hrefs if not is_google_form(h)] != [site] * bool(site):
            out.append(Finding(rel, f"source {name!r} needs one link to its site, {site or 'none'}"))
        if named(hrefs) != [name]:
            out.append(Finding(rel, f"source {name!r} needs one feedback link, naming it"))
    known = {normalize(name) for name, *_ in src.entries}
    out.extend(Finding(rel, f"source {(texts or [''])[0]!r} is not in sources.json")
               for texts, _ in parser.sources if not texts or texts[0] not in known)
    inside = [h for _, hrefs in parser.sources for h in hrefs]
    outside = [h for h, _ in parser.links]
    for h in inside:
        outside.remove(h)
    outside = [h for h in outside if h != rules.requests_url]  # the footer link (PDL-164)
    if named(outside) != [None]:
        out.append(Finding(rel, "needs one link to suggest a source, with the topic and no source filled in"))
    return out


def check_scripts(rel: str, scripts: list[list], dist: Path | None) -> list[Finding]:
    """Each <script> is a file of the site itself (PDL-173, ADR-0008). Another origin is a third-party finding already."""
    out = []
    for src, has_href, body in scripts:
        if not (src or "").strip():
            out.append(Finding(rel, "inline <script> (no src); ADR-0008 allows only files of the site"))
            continue
        if body.strip():
            out.append(Finding(rel, f"<script src={src!r}> has an inline body too"))
        if has_href:
            out.append(Finding(rel, f"<script src={src!r}> has an href, which an SVG script loads instead"))
        if dist is not None and not is_external(src) and not in_build(rel, src, dist):
            out.append(Finding(rel, f"<script>: {src} is not a file in the build"))
    return out


def in_build(rel: str, url: str, dist: Path) -> bool:
    """`url`, as the page `rel` names it, is a file under `dist` (query and fragment ignored)."""
    target = urlsplit(urljoin(f"http://site/{rel}", url.strip()))
    if (target.scheme, target.netloc) != ("http", "site"):
        return False
    path = (dist / unquote(target.path).lstrip("/")).resolve()
    return path.is_relative_to(dist.resolve()) and path.is_file()


def check_page(rel: str, source: str, rules: Rules, dist: Path | None = None, loc: str | None = None) -> list[Finding]:
    """One page; `loc` is its sitemap URL when the switch is on and the sitemap lists it."""
    parser = PageParser(rules.ai_notice_body_class)
    parser.feed(source)
    parser.close()
    out: list[Finding] = check_og(rel, parser.og, rules, dist)
    out.extend(check_canonical(rel, parser.canonical, parser.og.get("og:url", ""), rules))
    if n := unmarked_doses(normalize(parser.title or ""), rules):
        out.append(Finding(rel, f"<title>: {n} dose(s) without the mark"))
    tokens = {t.strip().lower() for c in parser.robots for t in c.split(",")}
    out.extend(check_robots_meta(rel, tokens, loc, parser.canonical, rules))
    text = normalize(" ".join(parser.text))
    if normalize(rules.avisos["publico"]) not in text:
        out.append(Finding(rel, "audience notice missing"))
    ai = normalize(rules.avisos["curadoriaIA"])
    if matches(rel, rules.ai_notice_paths) and ai not in text:
        out.append(Finding(rel, "AI notice missing"))
    elif parser.text_before_body is not None and ai in text and ai not in normalize(parser.text_before_body):
        out.append(Finding(rel, "AI notice after the body"))
    judgement = normalize(rules.avisos.get("julgamentoClinico", ""))
    if judgement and matches(rel, rules.ai_notice_paths) and judgement not in text:
        out.append(Finding(rel, "clinical-judgement line missing"))
    out.extend(check_feedback(rel, parser, rules))
    out.extend(check_comments(rel, parser, rules))
    out.extend(check_sources(rel, parser, rules))
    for url in parser.external:
        out.append(Finding(rel, f"third-party request: {url}"))
    out.extend(check_scripts(rel, parser.scripts, dist))
    if parser.sitemap_link:
        out.append(Finding(rel, 'has <link rel="sitemap">'))
    return out


def check_robots(dist: Path, rules: Rules | None = None) -> list[Finding]:
    """No Disallow ever (a blocked crawler never reads noindex); the Sitemap line follows the switch."""
    path = dist / "robots.txt"
    if not path.is_file():
        return [Finding("robots.txt", "missing")]
    on = rules is not None and rules.indexing_on
    out, sitemaps = [], []
    for n, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        m = ROBOTS_LINE.match(line.split("#", 1)[0])
        if not m:
            continue
        if m.group(1).lower() == "disallow":
            out.append(Finding("robots.txt", f"line {n}: Disallow line (a blocked crawler never reads noindex)"))
        elif on:
            sitemaps.append(m.group(2).strip())
        else:
            out.append(Finding("robots.txt", f"line {n}: Sitemap line while indexing is off"))
    if on and rules is not None and rules.feed is not None and rules.indexing is not None:
        want = f"{rules.feed.site_url}/{rules.indexing.sitemap}"
        if sitemaps != [want]:
            out.append(Finding("robots.txt", f"Sitemap lines {sitemaps}, expected one: {want}"))
    return out


def check_sitemap(dist: Path, rules: Rules) -> tuple[list[Finding], dict[str, str]]:
    """The sitemap while indexing is on (PDL-86). Returns the findings and {page rel: listed URL}."""
    if rules.indexing is None or rules.feed is None:
        return [], {}
    rel = rules.indexing.sitemap
    path = dist / rel
    if not path.is_file():
        return [Finding(rel, "sitemap missing while indexing is on")], {}
    source = path.read_text(encoding="utf-8")
    if "<!DOCTYPE" in source.upper():
        return [Finding(rel, "sitemap has a DOCTYPE")], {}
    try:
        root = ET.fromstring(source)
    except ET.ParseError as exc:
        return [Finding(rel, f"sitemap is not well-formed XML: {exc}")], {}
    if root.tag != f"{SITEMAP_NS}urlset":
        return [Finding(rel, "sitemap root is not a sitemaps.org <urlset>")], {}
    prefix = rules.feed.site_url + "/"
    out: list[Finding] = []
    pages: dict[str, str] = {}
    locs = [normalize(el.text or "") for el in root.iter(f"{SITEMAP_NS}loc")]
    if not locs:
        out.append(Finding(rel, "sitemap lists no URL"))
    for loc in locs:
        if not loc.startswith(prefix):
            out.append(Finding(rel, f"{loc}: outside {prefix}"))
            continue
        page = loc[len(prefix):]
        page = page + "index.html" if page == "" or page.endswith("/") else page
        if (page.startswith("/") or ".." in page.split("/") or not page.endswith(".html")
                or not (dist / page).is_file()):
            out.append(Finding(rel, f"{loc}: no page in the build"))
        elif page in pages:
            out.append(Finding(rel, f"{loc}: listed twice"))
        else:
            pages[page] = loc
    return out, pages


@dataclass(frozen=True)
class HeaderRule:
    """One `_headers` block: its URL pattern and its lines in order, as
    ("set", lowercased name, value) or ("detach", lowercased name, "")."""
    pattern: str
    ops: tuple[tuple[str, str, str], ...]


def parse_header_rules(text: str) -> list[HeaderRule]:
    """Cloudflare `_headers`: an unindented URL pattern, then indented `Name: value` or `! Name` lines."""
    blocks: list[tuple[str, list[tuple[str, str, str]]]] = []
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if not line[0].isspace():
            blocks.append((line.strip(), []))
        elif not blocks:
            continue
        elif line.strip().startswith("!"):
            blocks[-1][1].append(("detach", line.strip()[1:].strip().lower(), ""))
        elif ":" in line:
            name, value = line.split(":", 1)
            blocks[-1][1].append(("set", name.strip().lower(), value.strip()))
    return [HeaderRule(p, tuple(ops)) for p, ops in blocks]


def parse_headers(text: str) -> tuple[dict[str, dict[str, list[str]]], list[tuple[str, str]]]:
    """The rules by pattern (values of a repeated pattern merged) and the `! Name` detach
    lines as (pattern, lowercased name)."""
    rules: dict[str, dict[str, list[str]]] = {}
    detached: list[tuple[str, str]] = []
    for rule in parse_header_rules(text):
        current = rules.setdefault(rule.pattern, {})
        for op, name, value in rule.ops:
            if op == "detach":
                detached.append((rule.pattern, name))
            else:
                current.setdefault(name, []).append(value)
    return rules, detached


def pattern_regex(pattern: str) -> re.Pattern[str] | None:
    """A path pattern with at most one `*` splat (greedy, may be empty); None for what the
    emulation does not model: a placeholder, a second splat or a host pattern."""
    if not pattern.startswith("/") or pattern.count("*") > 1 or re.search(r":[A-Za-z]", pattern):
        return None
    return re.compile(".*".join(re.escape(part) for part in pattern.split("*")))


def effective_headers(header_rules: list[HeaderRule], url: str) -> dict[str, list[str]]:
    """The headers Cloudflare sends for `url`: matching rules in file order, a repeated
    header joined, `! Name` removing what earlier rules and lines added."""
    out: dict[str, list[str]] = {}
    for rule in header_rules:
        rx = pattern_regex(rule.pattern)
        if rx is None or not rx.fullmatch(url):
            continue
        for op, name, value in rule.ops:
            if op == "detach":
                out.pop(name, None)
            else:
                out.setdefault(name, []).append(value)
    return out


def csp_policies(values: list[str]) -> list[str]:
    """Each policy of a Content-Security-Policy header; Cloudflare joins repeated values with a comma."""
    return [p.strip() for v in values for p in v.split(",") if p.strip()]


def csp_directives(policy: str) -> dict[str, list[str]]:
    """Directive -> lowercased sources; the first occurrence of a directive wins (CSP3)."""
    out: dict[str, list[str]] = {}
    for directive in policy.split(";"):
        parts = directive.split()
        if parts:
            out.setdefault(parts[0].lower(), [p.lower() for p in parts[1:]])
    return out


def policy_problem(policy: str, calc: bool) -> str | None:
    """Why `policy` is not the calculator policy (PDL-57) or the site policy (PDL-173), or None.

    Both run the site's own scripts only: no inline script, no other host, no violation
    report sent out. A calculator page also makes no connection and submits no form."""
    d = csp_directives(policy)
    if d.get("script-src") != ["'self'"]:
        return "script-src is not exactly 'self'"
    if d.get("script-src-elem", ["'self'"]) != ["'self'"]:
        return "script-src-elem is not 'self'"
    if d.get("script-src-attr", ["'none'"]) != ["'none'"]:
        return "script-src-attr is not 'none'"
    connect = "'none'" if calc else "'self'"
    if d.get("connect-src") != [connect]:
        return f"connect-src is not {connect}"
    if calc and d.get("form-action") != ["'none'"]:
        return "form-action is not 'none'"
    if "report-uri" in d or "report-to" in d:
        return "it sends violation reports"
    return None


def page_url(rel: str, rules: Rules) -> str:
    """The URL path a built page is served at, after the fixture alias."""
    rel = alias(rel, rules)
    return "/" + (rel[: -len("index.html")] if rel == "index.html" or rel.endswith("/index.html") else rel)


def check_page_headers(rel: str, header_rules: list[HeaderRule], rules: Rules) -> list[Finding]:
    """The CSP and HSTS this page gets: the calculator policy (PDL-57) or, elsewhere, the site policy (PDL-173)."""
    url = page_url(rel, rules)
    headers = effective_headers(header_rules, url)
    policies = csp_policies(headers.get("content-security-policy", []))
    out: list[Finding] = []
    calc = matches(rel, rules.calc_page_paths)
    if not policies:
        out.append(Finding(rel, f"no Content-Security-Policy for {url}"))
    for p in policies:
        if why := policy_problem(p, calc):
            kind = "calculator" if calc else "site"
            out.append(Finding(rel, f"Content-Security-Policy for {url} is not the {kind} policy: {why}"))
    if not any(hsts_ok(v) for v in headers.get("strict-transport-security", [])):
        out.append(Finding(rel, f"no Strict-Transport-Security with max-age >= {HSTS_MIN_AGE} "
                                f"and includeSubDomains for {url}"))
    return out


def check_calc_rules(header_rules: list[HeaderRule], calc_paths: list[str]) -> list[Finding]:
    """A calculator rule comes after /*, detaches the CSP first, then sets the calculator policy (PDL-57)."""
    out: list[Finding] = []
    root = next((i for i, r in enumerate(header_rules) if r.pattern == "/*"), None)
    for i, rule in enumerate(header_rules):
        if rule.pattern not in calc_paths:
            continue
        csp = [(op, value) for op, name, value in rule.ops if name == "content-security-policy"]
        if not csp:
            # A block that leaves the CSP alone; the pages it matches are checked one by one.
            continue
        if root is not None and i < root:
            out.append(Finding("_headers", f"rule {rule.pattern} comes before /*, so its ! detaches nothing"))
        if csp[0][0] != "detach":
            out.append(Finding("_headers", f"rule {rule.pattern} does not detach the /* Content-Security-Policy first"))
        sets = [value for op, value in csp if op == "set"]
        if len(sets) != 1 or any(op == "detach" for op, _ in csp[1:]):
            out.append(Finding("_headers", f"rule {rule.pattern} needs one detach, then one Content-Security-Policy"))
        for value in sets:
            for p in csp_policies([value]):
                if why := policy_problem(p, calc=True):
                    out.append(Finding("_headers", f"rule {rule.pattern}: not the calculator policy: {why}"))
    return out


def hsts_ok(value: str) -> bool:
    """`max-age` of at least a year and `includeSubDomains` (RFC 6797; names case-insensitive, value may be quoted)."""
    directives = {}
    for part in value.split(";"):
        name, _, arg = part.strip().partition("=")
        directives.setdefault(name.strip().lower(), arg.strip().strip('"'))
    age = directives.get("max-age", "")
    return age.isdigit() and int(age) >= HSTS_MIN_AGE and "includesubdomains" in directives


def robots_tokens(rule: dict[str, list[str]], any_bot: bool = False) -> set[str]:
    """X-Robots-Tag directives; with any_bot, a bot-scoped one ("googlebot: noindex") counts too."""
    tokens = {t.strip().lower() for v in rule.get("x-robots-tag", []) for t in v.split(",")}
    return {t.rsplit(":", 1)[-1].strip() for t in tokens} if any_bot else tokens


def check_headers(dist: Path, site_rules: Rules | None = None) -> list[Finding]:
    path = dist / "_headers"
    text = path.read_text(encoding="utf-8-sig") if path.is_file() else ""
    rules, detached = parse_headers(text)
    header_rules = parse_header_rules(text)
    root = rules.get("/*", {})
    calc_paths = site_rules.calc_header_paths if site_rules is not None else []
    out = [
        Finding("_headers", f"rule {pattern} detaches {name} with !")
        for pattern, name in detached
        if name in ("x-robots-tag", "strict-transport-security")
        or (name == "content-security-policy" and pattern not in calc_paths)
    ]
    out.extend(Finding("_headers", f"rule {r.pattern}: placeholder, second splat or host pattern, not checked")
               for r in header_rules if pattern_regex(r.pattern) is None)
    out.extend(check_calc_rules(header_rules, calc_paths))
    ix = site_rules.indexing if site_rules is not None else None
    if ix is not None and ix.on:
        # Cloudflare joins a header set by every matching rule, so a noindex on /* closes
        # every page, and one on any other pattern closes the pages it matches.
        for pattern, rule in rules.items():
            if pattern not in ix.noindex_header_paths and robots_tokens(rule, any_bot=True) & NOINDEX_TOKENS:
                out.append(Finding("_headers", f"X-Robots-Tag with noindex on {pattern} while indexing is on"))
        for p in ix.noindex_header_paths:
            if not robots_tokens(rules.get(p, {})) & NOINDEX_TOKENS:
                out.append(Finding("_headers", f"no X-Robots-Tag with noindex on {p}"))
    elif "noindex" not in robots_tokens(root):
        out.append(Finding("_headers", "no X-Robots-Tag with noindex on /*"))
    policies = csp_policies(root.get("content-security-policy", []))
    if not policies:
        out.append(Finding("_headers", "no Content-Security-Policy on /*"))
    out.extend(Finding("_headers", f"rule /*: not the site policy: {why}")
               for p in policies if (why := policy_problem(p, calc=False)))
    if not any(hsts_ok(v) for v in root.get("strict-transport-security", [])):
        out.append(Finding("_headers", f"no Strict-Transport-Security with max-age >= {HSTS_MIN_AGE} "
                                       "and includeSubDomains on /*"))
    return out


def _text(el: ET.Element | None, tag: str) -> str:
    child = el.find(tag) if el is not None else None
    return normalize(child.text or "") if child is not None else ""


def check_feed(dist: Path, rules: Rules) -> list[Finding]:
    feed = rules.feed
    if feed is None:
        return []
    rel = feed.path
    path = dist / rel
    if not path.is_file():
        return [Finding(rel, "feed missing (F1-08)")]
    source = path.read_text(encoding="utf-8")
    if "<!DOCTYPE" in source.upper():
        return [Finding(rel, "feed has a DOCTYPE")]
    try:
        root = ET.fromstring(source)
    except ET.ParseError as exc:
        return [Finding(rel, f"feed is not well-formed XML: {exc}")]
    if root.tag != "rss" or root.get("version") != "2.0":
        return [Finding(rel, "feed root is not <rss version=\"2.0\">")]
    channels = root.findall("channel")
    if len(channels) != 1:
        return [Finding(rel, f"feed has {len(channels)} <channel> elements")]
    channel = channels[0]
    ai, publico = normalize(rules.avisos["curadoriaIA"]), normalize(rules.avisos["publico"])
    out: list[Finding] = []
    description = _text(channel, "description")
    if ai not in description or publico not in description:
        out.append(Finding(rel, "channel description lacks a notice"))
    items = channel.findall("item")
    if len(items) > feed.limit:
        out.append(Finding(rel, f"{len(items)} items, more than {feed.limit}"))
    prefix = feed.site_url + "/"
    for n, item in enumerate(items, 1):
        link = _text(item, "link")
        title = _text(item, "title")
        if not title:
            out.append(Finding(rel, f"item {n}: no title"))
        elif unmarked := unmarked_doses(title, rules):
            out.append(Finding(rel, f"item {n}: title: {unmarked} dose(s) without the mark"))
        if not link.startswith(prefix):
            out.append(Finding(rel, f"item {n}: link outside {prefix}"))
        elif not (dist / link[len(prefix):] / "index.html").is_file():
            out.append(Finding(rel, f"item {n}: link has no page in the build"))
        if _text(item, "guid") != link:
            out.append(Finding(rel, f"item {n}: guid differs from the link"))
        description = _text(item, "description")
        if ai not in description:
            out.append(Finding(rel, f"item {n}: AI notice missing"))
        if unmarked := unmarked_doses(description, rules):
            out.append(Finding(rel, f"item {n}: {unmarked} dose(s) without the mark"))
    return out


def check_search(dist: Path, rules: Rules) -> list[Finding]:
    """The search index (PDL-93): the published editions and their items, no withdrawn one."""
    rel = rules.search_index
    if not rel:
        return []
    if not (dist / rel).is_file():
        return [Finding(rel, "search index missing")]
    published: dict[str, list[str]] = {}
    for path in sorted((dist / "edicoes").glob("*/index.html")):
        parser = PageParser(rules.ai_notice_body_class)
        parser.feed(path.read_text(encoding="utf-8"))
        if parser.text_before_body is not None:
            published[path.parent.name] = parser.items
    out: list[Finding] = []
    seen: list[str] = []
    try:
        for edition in json.loads((dist / rel).read_text(encoding="utf-8"))["edicoes"]:
            name = str(edition["id"])
            seen.append(name)
            if name not in published:
                out.append(Finding(rel, f"edition {name!r} has no published page in the build"))
                continue
            for n, _category, _source, title, _words in edition["itens"]:
                if n != 0 and f"Item-{n}" not in published[name]:
                    out.append(Finding(rel, f"edition {name!r}: item {n!r} is not a section of its page"))
                if unmarked := unmarked_doses(normalize(title), rules):
                    out.append(Finding(rel, f"edition {name!r}: title: {unmarked} dose(s) without the mark"))
    except (ValueError, KeyError, TypeError) as exc:
        return [Finding(rel, f"not a search index: {type(exc).__name__}")]
    out.extend(Finding(rel, f"edition {name!r} listed twice") for name in sorted({s for s in seen if seen.count(s) > 1}))
    out.extend(Finding(rel, f"published edition {name!r} is not in the index") for name in published if name not in seen)
    return out


def check(dist: Path, rules: Rules) -> list[Finding]:
    findings: list[Finding] = []
    listed: dict[str, str] = {}
    own_sitemap = None
    if rules.indexing is not None and rules.indexing.on:
        own_sitemap = rules.indexing.sitemap
        found, listed = check_sitemap(dist, rules)
        findings.extend(found)
    pages = 0
    headers_file = dist / "_headers"
    # No _headers at all is one finding from check_headers, not one per page.
    header_rules = parse_header_rules(headers_file.read_text(encoding="utf-8-sig")) if headers_file.is_file() else None
    for path in sorted(p for p in dist.rglob("*") if p.is_file()):
        rel = path.relative_to(dist).as_posix()
        if SITEMAP_FILE.fullmatch(path.name) and rel != own_sitemap:
            findings.append(Finding(rel, "sitemap file in the build"))
        if path.suffix.lower() == ".html":
            pages += 1
            findings.extend(check_page(rel, path.read_text(encoding="utf-8"), rules, dist, listed.get(rel)))
            if header_rules is not None:
                findings.extend(check_page_headers(rel, header_rules, rules))
        elif path.suffix.lower() == ".css":
            findings.extend(Finding(rel, f"third-party request: {u}") for u in css_external(path.read_text(encoding="utf-8")))
    if rules.sources is not None and not (dist / rules.sources.page).is_file():
        findings.append(Finding(rules.sources.page, "sources page missing"))
    if not pages:
        findings.append(Finding(".", "no HTML page in the build"))
    findings.extend(check_robots(dist, rules))
    findings.extend(check_headers(dist, rules))
    findings.extend(check_feed(dist, rules))
    findings.extend(check_search(dist, rules))
    return findings


def csp_for(url: str, headers_file: Path) -> int:
    """Print the CSP Cloudflare would send for `url` (after the fixture alias), comma-joined as it sends it."""
    try:
        rules = load_rules()
        text = headers_file.read_text(encoding="utf-8-sig")
    except (SetupError, OSError) as exc:
        print(f"site check: {exc}", file=sys.stderr)
        return 2
    url = "/" + alias(url.lstrip("/"), rules)
    policies = csp_policies(effective_headers(parse_header_rules(text), url).get("content-security-policy", []))
    if not policies:
        print(f"site check: no Content-Security-Policy for {url}", file=sys.stderr)
        return 1
    print(", ".join(policies))
    return 0


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) == 3 and args[0] == "--csp-for":
        return csp_for(args[1], Path(args[2]))
    if len(args) != 1:
        print("usage: site_check.py <dist dir> | --csp-for <URL path> <_headers file>", file=sys.stderr)
        return 2
    dist = Path(args[0])
    try:
        if not dist.is_dir():
            raise SetupError(f"{dist} is not a directory; run make build first")
        rules = load_rules()
    except SetupError as exc:
        print(f"site check: {exc}", file=sys.stderr)
        return 2
    findings = check(dist, rules)
    for f in findings:
        print(f"site check: {f}")
    if findings:
        print(f"site check: {len(findings)} findings")
        return 1
    print("site check: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
