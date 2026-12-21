"""Walk the built site and fail when a page breaks a §4 or §5 rule (F1-03).

Rules checked on `dist/` (AGENTS.md §4 and §5, ADR-002):

- every `.html` page has `<meta name="robots">` whose content includes
  `noindex`;
- every page carries the audience notice, and every page matched by
  `aiNoticePaths` also carries the AI notice (text after HTML parsing, with
  entities decoded and whitespace collapsed; text inside `<script>`,
  `<style>`, `<template>`, `<noscript>`, `<title>`, `<textarea>` or an element
  with `hidden` does not count); on a page that has an element with the class
  `aiNoticeBodyClass` (the edition body), the AI notice comes before it (F3-10);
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
- no page outside `scriptAllowedPaths` has a `<script>` element;
- no sitemap: no `sitemap*.xml`, `sitemap*.xml.gz` or `sitemap*.txt` file, no
  `<link rel="sitemap">`;
- `robots.txt` exists and has no `Disallow` and no `Sitemap` line;
- `_headers` has a `/*` rule with `X-Robots-Tag` including `noindex` and a
  `Content-Security-Policy` whose `script-src` is exactly `'none'` (and whose
  `script-src-elem` and `script-src-attr`, when present, are too), and a
  `Strict-Transport-Security` with `max-age` of at least a year and
  `includeSubDomains` (PDL-81); no rule detaches any of the three with `!`;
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
  description is followed by its mark. The `/*` header rule above covers its `X-Robots-Tag`.

The notice wording comes from `src/config/avisos.json` (the file `site.ts`
imports), the path rules from `src/config/site-check.json` and the feed rules
from `src/config/feed.json` and `src/config/dose-patterns.json`, and the
link-preview rules from `src/config/og.json`.

`noindex` is required whatever `indexavel` says: this check is the guard until
phase 9, and F9-04 changes it together with the switch in `site.ts`.

CLI (exit 0 clean, 1 findings, 2 setup error):

    python3 scripts/site_check.py dist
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

CONFIG_DIR = Path(__file__).resolve().parent.parent / "src" / "config"
SPACES = re.compile(r"\s+")
SITEMAP_FILE = re.compile(r"sitemap.*\.(xml|xml\.gz|txt)", re.IGNORECASE)
# Text inside these never reaches the reader, so a notice there does not count.
HIDDEN_TEXT = {"script", "style", "template", "noscript", "title", "textarea"}
# A robots meta inside these is not applied by the browser or the crawler.
INERT = {"template", "noscript"}
# Void elements never get an end tag, so they never open a hiding scope.
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
CSP_SCRIPT_DIRECTIVES = {"script-src", "script-src-elem", "script-src-attr"}
HSTS_MIN_AGE = 31536000  # one year (PDL-81)
ROBOTS_FORBIDDEN = re.compile(r"^\s*(disallow|sitemap)\s*:", re.IGNORECASE)
# Attributes that make the browser fetch a resource; <img> is left out (see above).
RESOURCE_ATTRS = {
    "link": ("href",), "script": ("src",), "iframe": ("src",), "object": ("data",), "embed": ("src",),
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
class Rules:
    avisos: dict[str, str]
    ai_notice_paths: list[str] = field(default_factory=list)
    script_allowed_paths: list[str] = field(default_factory=list)
    ai_notice_body_class: str = ""
    feed: FeedRules | None = None
    dose: re.Pattern[str] | None = None
    dose_mark: str = ""
    og: OgRules | None = None


# Link-preview tags every page carries (PDL-121): og:* as property, twitter:* as name.
OG_TAGS = (
    "og:title", "og:description", "og:type", "og:url", "og:image", "og:image:width", "og:image:height",
    "og:image:alt", "og:locale", "og:site_name", "twitter:card",
)


def load_rules(config_dir: Path = CONFIG_DIR) -> Rules:
    try:
        avisos = json.loads((config_dir / "avisos.json").read_text(encoding="utf-8"))
        paths = json.loads((config_dir / "site-check.json").read_text(encoding="utf-8"))
        feed = json.loads((config_dir / "feed.json").read_text(encoding="utf-8"))
        doses = json.loads((config_dir / "dose-patterns.json").read_text(encoding="utf-8"))
        og = json.loads((config_dir / "og.json").read_text(encoding="utf-8"))
        if doses["flags"] != "i":
            raise ValueError("dose-patterns.json: only the i flag is shared with JavaScript")
        rules = Rules(
            avisos={"publico": avisos["publico"], "curadoriaIA": avisos["curadoriaIA"]},
            ai_notice_paths=list(paths["aiNoticePaths"]),
            script_allowed_paths=list(paths["scriptAllowedPaths"]),
            ai_notice_body_class=str(paths["aiNoticeBodyClass"]),
            feed=FeedRules(str(feed["siteUrl"]).rstrip("/"), str(feed["path"]), int(feed["limite"])),
            dose=re.compile("|".join(f"(?:{p})" for p in doses["patterns"]), re.IGNORECASE),
            dose_mark=str(doses["mark"]),
            og=OgRules(str(og["image"]).lstrip("/"), int(og["width"]), int(og["height"]),
                       str(og["description"]), str(og["aiPrefix"])),
        )
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise SetupError(f"cannot read the site-check config: {exc}") from exc
    if not all(isinstance(v, str) and v.strip() for v in rules.avisos.values()):
        raise SetupError("a notice in avisos.json is empty")
    if rules.feed and not (rules.feed.site_url.startswith("https://") and rules.feed.path and rules.feed.limit > 0):
        raise SetupError("feed.json needs an https siteUrl, a path and a positive limite")
    if rules.og and not (rules.og.image and rules.og.description.strip() and rules.og.ai_prefix.strip()):
        raise SetupError("og.json needs an image, a description and an aiPrefix")
    return rules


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


class PageParser(HTMLParser):
    def __init__(self, body_class: str = "") -> None:
        super().__init__(convert_charrefs=True)
        self.text: list[str] = []
        self.robots: list[str] = []
        self.scripts = 0
        self.sitemap_link = False
        # Link-preview tags (PDL-121): first value of each og:* property and twitter:* name.
        self.og: dict[str, str] = {}
        # Every <link rel="canonical"> href outside <template> and <noscript> (PDL-81).
        self.canonical: list[str] = []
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
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "script":
            self.scripts += 1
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

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        # Browsers ignore `/>` on a non-void element and leave it open.
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        if tag == "style":
            self._in_style = False
        if tag == "title":
            self._title_open = False
        for i in range(len(self._stack) - 1, -1, -1):
            if self._stack[i][0] == tag:
                del self._stack[i:]
                break

    def handle_data(self, data: str) -> None:
        if self._in_style:
            self.external.extend(css_external(data))
        if self._title_open and self.title is not None:
            self.title += data
        if not self._hidden():
            self.text.append(data)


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


def check_page(rel: str, source: str, rules: Rules, dist: Path | None = None) -> list[Finding]:
    parser = PageParser(rules.ai_notice_body_class)
    parser.feed(source)
    parser.close()
    out: list[Finding] = check_og(rel, parser.og, rules, dist)
    out.extend(check_canonical(rel, parser.canonical, parser.og.get("og:url", ""), rules))
    if n := unmarked_doses(normalize(parser.title or ""), rules):
        out.append(Finding(rel, f"<title>: {n} dose(s) without the mark"))
    tokens = {t.strip().lower() for c in parser.robots for t in c.split(",")}
    if "noindex" not in tokens:
        out.append(Finding(rel, 'no <meta name="robots"> with noindex'))
    text = normalize(" ".join(parser.text))
    if normalize(rules.avisos["publico"]) not in text:
        out.append(Finding(rel, "audience notice missing"))
    ai = normalize(rules.avisos["curadoriaIA"])
    if matches(rel, rules.ai_notice_paths) and ai not in text:
        out.append(Finding(rel, "AI notice missing"))
    elif parser.text_before_body is not None and ai in text and ai not in normalize(parser.text_before_body):
        out.append(Finding(rel, "AI notice after the body"))
    for url in parser.external:
        out.append(Finding(rel, f"third-party request: {url}"))
    if parser.scripts and not matches(rel, rules.script_allowed_paths):
        out.append(Finding(rel, f"{parser.scripts} <script> element(s) outside the calculators"))
    if parser.sitemap_link:
        out.append(Finding(rel, 'has <link rel="sitemap">'))
    return out


def check_robots(dist: Path) -> list[Finding]:
    path = dist / "robots.txt"
    if not path.is_file():
        return [Finding("robots.txt", "missing")]
    out = []
    for n, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        m = ROBOTS_FORBIDDEN.match(line.split("#", 1)[0])
        if m:
            word = "Disallow" if m.group(1).lower() == "disallow" else "Sitemap"
            out.append(Finding("robots.txt", f"line {n}: {word} line (ADR-002: no Disallow, no sitemap)"))
    return out


def parse_headers(text: str) -> tuple[dict[str, dict[str, list[str]]], list[tuple[str, str]]]:
    """Cloudflare `_headers`: an unindented URL pattern, then indented `Name: value` lines.

    Returns the rules and the `! Name` detach lines as (pattern, lowercased name).
    """
    rules: dict[str, dict[str, list[str]]] = {}
    detached: list[tuple[str, str]] = []
    pattern = ""
    current: dict[str, list[str]] | None = None
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if not line[0].isspace():
            pattern = line.strip()
            current = rules.setdefault(pattern, {})
        elif line.strip().startswith("!"):
            detached.append((pattern, line.strip()[1:].strip().lower()))
        elif current is not None and ":" in line:
            name, value = line.split(":", 1)
            current.setdefault(name.strip().lower(), []).append(value.strip())
    return rules, detached


def csp_blocks_scripts(policy: str) -> bool:
    """`script-src 'none'`, and no `script-src-elem` or `-attr` that loosens it."""
    sources = {}
    for directive in policy.split(";"):
        parts = directive.split()
        if parts and parts[0].lower() in CSP_SCRIPT_DIRECTIVES:
            sources.setdefault(parts[0].lower(), [p.lower() for p in parts[1:]])
    return sources.get("script-src") == ["'none'"] and all(v == ["'none'"] for v in sources.values())


def hsts_ok(value: str) -> bool:
    """`max-age` of at least a year and `includeSubDomains` (RFC 6797; names case-insensitive, value may be quoted)."""
    directives = {}
    for part in value.split(";"):
        name, _, arg = part.strip().partition("=")
        directives.setdefault(name.strip().lower(), arg.strip().strip('"'))
    age = directives.get("max-age", "")
    return age.isdigit() and int(age) >= HSTS_MIN_AGE and "includesubdomains" in directives


def check_headers(dist: Path) -> list[Finding]:
    path = dist / "_headers"
    rules, detached = parse_headers(path.read_text(encoding="utf-8-sig")) if path.is_file() else ({}, [])
    root = rules.get("/*", {})
    out = [
        Finding("_headers", f"rule {pattern} detaches {name} with !")
        for pattern, name in detached
        if name in ("x-robots-tag", "content-security-policy", "strict-transport-security")
    ]
    robots = {t.strip().lower() for v in root.get("x-robots-tag", []) for t in v.split(",")}
    if "noindex" not in robots:
        out.append(Finding("_headers", "no X-Robots-Tag with noindex on /*"))
    if not any(csp_blocks_scripts(v) for v in root.get("content-security-policy", [])):
        out.append(Finding("_headers", "no Content-Security-Policy with script-src 'none' on /*"))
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


def check(dist: Path, rules: Rules) -> list[Finding]:
    findings: list[Finding] = []
    pages = 0
    for path in sorted(p for p in dist.rglob("*") if p.is_file()):
        rel = path.relative_to(dist).as_posix()
        if SITEMAP_FILE.fullmatch(path.name):
            findings.append(Finding(rel, "sitemap file in the build"))
        if path.suffix.lower() == ".html":
            pages += 1
            findings.extend(check_page(rel, path.read_text(encoding="utf-8"), rules, dist))
        elif path.suffix.lower() == ".css":
            findings.extend(Finding(rel, f"third-party request: {u}") for u in css_external(path.read_text(encoding="utf-8")))
    if not pages:
        findings.append(Finding(".", "no HTML page in the build"))
    findings.extend(check_robots(dist))
    findings.extend(check_headers(dist))
    findings.extend(check_feed(dist, rules))
    return findings


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("usage: site_check.py <dist dir>", file=sys.stderr)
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
