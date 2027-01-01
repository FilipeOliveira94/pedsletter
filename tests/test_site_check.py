"""Unit tests for the F1-03 page walker (scripts/site_check.py). No network.

Each test builds a small `dist/` in a temporary folder: a valid site passes,
and each broken rule fails with the file named.

Run: make test
"""

import contextlib
import dataclasses
import html
import io
import json
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import site_check as sc  # noqa: E402

LOAD_RULES = sc.load_rules  # SiteCheckTest replaces it
RULES = LOAD_RULES()
# The switch in src/config/indexing.json is on (PDL-86); each mode is tested on its own.
ON = dataclasses.replace(RULES, indexing=dataclasses.replace(RULES.indexing, on=True))
# The search index (PDL-93) has its tests in IndexingOnTest.
OFF = dataclasses.replace(RULES, indexing=dataclasses.replace(RULES.indexing, on=False), search_index="")
PUBLICO = RULES.avisos["publico"]
CURADORIA = RULES.avisos["curadoriaIA"]
JULGAMENTO = RULES.avisos["julgamentoClinico"]
FORM = RULES.feedback


def feedback(edition: str = "e1", item: str = "", *, base: str = FORM.form_url, **extra: str) -> str:
    """A feedback form link as the edition page renders it (PDL-158)."""
    query = {"usp": "pp_url", **dict.fromkeys(FORM.pages, f"{RULES.feed.site_url}/edicoes/{edition}/")}
    if item:
        query |= dict.fromkeys(FORM.items, item)
    query |= extra
    return f'<p><a href="{html.escape(f"{base}?{urlencode(query)}")}">Comente</a></p>'


def section(n: int, link: str) -> str:
    return f'<section class="item cat-artigo" id="Item-{n}"><header><h2>T</h2></header><p>x</p>{link}</section>'


# The feedback link of the edition e1.
REPORT = feedback()

# The policy of every other page, as public/_headers ships it (PDL-173, ADR-0008).
SITE_POLICY = "script-src 'self'; script-src-attr 'none'; connect-src 'self'"
HEADERS = f"""# comment
/*
  X-Robots-Tag: noindex, nofollow
  Content-Security-Policy: {SITE_POLICY}
  Strict-Transport-Security: max-age=31536000; includeSubDomains
"""
# The calculator rule as public/_headers ships it (PDL-57).
CALC_POLICY = "script-src 'self'; script-src-attr 'none'; connect-src 'none'; form-action 'none'"
CALC_RULE = f"/calculadoras/*\n  ! Content-Security-Policy\n  Content-Security-Policy: {CALC_POLICY}\n"
HEADERS += CALC_RULE
HSTS ="  Strict-Transport-Security: max-age=31536000; includeSubDomains\n"
ROBOTS = "User-agent: *\nAllow: /\n"
SITE = RULES.feed.site_url
FEED = RULES.feed.path


def item(n, link=None, notice=True, title=None, guid=None, resumo=None):
    link = link or f"{SITE}/edicoes/e{n}/"
    resumo = resumo or f"Resumo {n}."
    desc = f"{resumo} {CURADORIA}" if notice else resumo
    return (f"<item><title>{f'Edição {n}' if title is None else title}</title><link>{link}</link>"
            f"<guid isPermaLink=\"true\">{guid or link}</guid><description>{desc}</description></item>")


def rss(*items, channel_desc=None):
    desc = f"{CURADORIA} {PUBLICO}" if channel_desc is None else channel_desc
    return (f'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>P</title>'
            f"<link>{SITE}/</link><description>{desc}</description>{''.join(items)}</channel></rss>")


SEARCH = RULES.search_index


def search_index(*editions):
    """The search index (PDL-93) of (edition, items); an item is (n, title)."""
    return json.dumps({"aviso": RULES.dose_mark, "edicoes": [
        {"id": e, "data": "01/12/2026", "itens": [[n, "artigo", "Fonte", t, "palavra"] for n, t in items]} for e, items in editions]})


OG = RULES.og
OG_IMAGE = f"{SITE}/{OG.image}"


def og_head(over=None, drop=()):
    """Link-preview tags (PDL-121) and the canonical link (PDL-81); `over` replaces
    values, `drop` leaves tags out."""
    tags = {
        "og:title": "t", "og:description": OG.description, "og:type": "website", "og:url": f"{SITE}/",
        "og:image": OG_IMAGE, "og:image:width": "1200", "og:image:height": "630", "og:image:alt": "a",
        "og:locale": "pt_BR", "og:site_name": "PedsLetter", "twitter:card": "summary_large_image",
        "canonical": f"{SITE}/",
    }
    tags.update(over or {})
    return "".join(
        f'<link rel="canonical" href="{v}">' if k == "canonical" else
        f'<meta {"name" if k.startswith("twitter:") else "property"}="{k}" content="{v}">'
        for k, v in tags.items() if k not in drop
    )


def page(body="", head='<meta name="robots" content="noindex, nofollow">', ai=False, og=None):
    notice = f"<p>{CURADORIA}</p><p>{JULGAMENTO}</p>" if ai else ""
    og = og_head() if og is None else og
    return (
        f"<!doctype html><html><head>{head}{og}<title>t</title></head>"
        f"<body>{notice}{body}<footer><p>{PUBLICO}</p></footer></body></html>"
    )


def source_link(name=None, topic=FORM.source_topic, at="fontes"):
    """A form link of the sources page (PDL-159); without a name, the one to suggest a source."""
    query = {"usp": "pp_url", FORM.topic: topic, **dict.fromkeys(FORM.pages, f"{SITE}/{at}/")}
    query |= {FORM.source: name} if name else {}
    return f'<a href="{html.escape(f"{FORM.form_url}?{urlencode(query)}")}">Comentar</a>'


def source_entry(name, scope, domains, site="", link=None):
    inner = "".join(f"<li>{d}</li>" for d in domains)
    title = f'<a href="{site}">{html.escape(name)}</a>' if site else html.escape(name)
    return (f'<li class="fonte"><h3>{title}</h3><p>{html.escape(scope)}</p>'
            f"<ul>{inner}</ul>{source_link(name) if link is None else link}</li>")


ENTRIES = RULES.sources.entries


def sources_body(entries=None, suggest=None):
    entries = [source_entry(*e) for e in ENTRIES] if entries is None else entries
    return f"<ul>{''.join(entries)}</ul><p>{source_link() if suggest is None else suggest}</p>"


class SiteCheckTest(unittest.TestCase):
    """The rules with the indexing switch off: full noindex, no sitemap."""

    def setUp(self):
        self.dist = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dist)
        patcher = mock.patch.object(sc, "load_rules", return_value=OFF)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.write("index.html", page(ai=True))
        self.write("sobre/index.html", page("<p>Sobre</p>"))
        self.write("fontes/index.html", page(sources_body(), ai=True))
        self.write("_headers", HEADERS)
        self.write("robots.txt", ROBOTS)
        self.write(OG.image, "png")
        self.write(FEED, rss(item(1), item(2)))
        self.write("_astro/a.js", "1")
        self.pages(1, 2)

    def pages(self, *ns):
        for n in ns:
            self.write(f"edicoes/e{n}/index.html", page(ai=True))

    def write(self, rel, text):
        path = self.dist / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def findings(self, rules=OFF):
        return sc.check(self.dist, rules)

    def assertFails(self, path, fragment):
        found = self.findings()
        self.assertTrue(
            any(f.path == path and fragment in f.message for f in found),
            f"expected a finding on {path} with {fragment!r}, got {found}",
        )

    def test_valid_site_passes(self):
        self.assertEqual(self.findings(), [])

    def test_valid_site_cli_exit_zero(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(sc.main([str(self.dist)]), 0)

    def test_missing_robots_meta(self):
        self.write("sobre/index.html", page(head=""))
        self.assertFails("sobre/index.html", "noindex")

    def test_robots_meta_without_noindex(self):
        self.write("sobre/index.html", page(head='<meta name="robots" content="nofollow">'))
        self.assertFails("sobre/index.html", "noindex")

    def test_robots_meta_name_is_case_insensitive(self):
        self.write("sobre/index.html", page(head='<META NAME="Robots" CONTENT="NOINDEX">'))
        self.assertEqual(self.findings(), [])

    def test_missing_audience_notice(self):
        self.write("sobre/index.html", page().replace(PUBLICO, "outro texto"))
        self.assertFails("sobre/index.html", "audience notice")

    def test_notice_split_across_lines_passes(self):
        self.write("sobre/index.html", page().replace(PUBLICO, PUBLICO.replace(" ", "\n  ", 2)))
        self.assertEqual(self.findings(), [])

    def test_notice_with_entities_passes(self):
        self.write("sobre/index.html", page().replace(PUBLICO, PUBLICO.replace("ú", "&uacute;")))
        self.assertEqual(self.findings(), [])

    def test_notice_inside_style_does_not_count(self):
        self.write("sobre/index.html", page().replace(f"<p>{PUBLICO}</p>", f"<style>{PUBLICO}</style>"))
        self.assertFails("sobre/index.html", "audience notice")

    def test_missing_ai_notice_on_home(self):
        self.write("index.html", page())
        self.assertFails("index.html", "AI notice")

    def test_ai_notice_not_required_elsewhere(self):
        self.assertNotIn("sobre/index.html", [f.path for f in self.findings()])

    def test_ai_notice_path_glob(self):
        rules = sc.Rules(RULES.avisos, ai_notice_paths=["index.html", "edicoes/*"])
        self.write("edicoes/2026/x/index.html", page())
        found = sc.check(self.dist, rules)
        self.assertTrue(any(f.path == "edicoes/2026/x/index.html" and "AI notice" in f.message for f in found))

    # Scripts (PDL-173, ADR-0008): only a file of the site itself, on any page.
    def test_own_scripts_pass_on_any_page(self):
        self.write("tema.js", "1")
        for tags in ('<script src="/tema.js"></script>', '<script src="/tema.js">\n  </script>',
                     '<script src="/tema.js"></script><script type="module" src="/_astro/a.js?v=1#x"></script>',
                     '<script src="../tema.js"></script>'):
            with self.subTest(tags):
                self.write("sobre/index.html", page(tags))
                self.assertEqual(self.findings(), [])

    def test_bad_scripts_fail_on_any_page(self):
        cases = {
            "<script>1</script>": "inline <script>",
            '<script type="module">1</script>': "inline <script>",
            '<script type="application/ld+json">{}</script>': "inline <script>",
            "<script></script>": "inline <script>",
            '<script src=""></script>': "inline <script>",
            '<script src="/_astro/a.js">1</script>': "has an inline body too",
            '<script src="/nope.js"></script>': "/nope.js is not a file in the build",
            '<script src="/_astro/"></script>': "/_astro/ is not a file in the build",
            '<script src="/../../etc/hostname"></script>': "is not a file in the build",
            '<script src="/%2e%2e/%2e%2e/etc/hostname"></script>': "is not a file in the build",
            '<script src="data:text/javascript,1"></script>': "is not a file in the build",
            '<script src="https://x.example/a.js"></script>': "third-party request",
            '<script src="//x.example/a.js"></script>': "third-party request",
            # A browser keeps the first of two equal attributes.
            '<script src="https://x.example/a.js" src="/_astro/a.js"></script>': "third-party request",
            '<script src="/\\x.example/a.js"></script>': "third-party request",
            '<script src="ht\ntps://x.example/a.js"></script>': "third-party request",
            # An SVG script loads its href and ignores src.
            '<svg><script src="/_astro/a.js" href="https://x.example/a.js"></script></svg>': "third-party request",
            '<svg><script src="/_astro/a.js" xlink:href="data:text/javascript,1"></script></svg>': "has an href",
        }
        for rel in ("sobre/index.html", "calculadoras/imc/index.html"):
            for tag, why in cases.items():
                with self.subTest(rel=rel, tag=tag):
                    self.write(rel, page(tag))
                    self.assertFails(rel, why)
            self.write(rel, page())

    def test_sitemap_file_fails(self):
        self.write("sitemap-index.xml", "<xml/>")
        self.assertFails("sitemap-index.xml", "sitemap")

    def test_gzipped_sitemap_fails(self):
        self.write("sub/Sitemap.xml.gz", "x")
        self.assertFails("sub/Sitemap.xml.gz", "sitemap")

    def test_sitemap_link_fails(self):
        self.write("sobre/index.html", page(head='<meta name="robots" content="noindex"><link rel="sitemap" href="/s.xml">'))
        self.assertFails("sobre/index.html", "sitemap")

    def test_missing_robots_txt(self):
        (self.dist / "robots.txt").unlink()
        self.assertFails("robots.txt", "missing")

    def test_robots_disallow_fails(self):
        self.write("robots.txt", "User-agent: *\n  disallow : /privado\n")
        self.assertFails("robots.txt", "Disallow")

    def test_robots_sitemap_line_fails(self):
        self.write("robots.txt", ROBOTS + "Sitemap: https://x/s.xml\n")
        self.assertFails("robots.txt", "Sitemap")

    def test_robots_disallow_in_comment_passes(self):
        self.write("robots.txt", ROBOTS + "# no Disallow: here\n")
        self.assertEqual(self.findings(), [])

    def test_missing_headers_file(self):
        (self.dist / "_headers").unlink()
        self.assertFails("_headers", "X-Robots-Tag")

    def test_headers_without_robots_tag(self):
        self.write("_headers", "/*\n  Content-Security-Policy: " + SITE_POLICY + "\n" + HSTS)
        self.assertFails("_headers", "X-Robots-Tag")

    def test_headers_robots_tag_on_other_path_only(self):
        self.write("_headers", "/sobre/*\n  X-Robots-Tag: noindex\n/*\n  Content-Security-Policy: " + SITE_POLICY + "\n" + HSTS)
        self.assertFails("_headers", "X-Robots-Tag")

    def test_headers_without_csp(self):
        self.write("_headers", "/*\n  X-Robots-Tag: noindex\n" + HSTS)
        self.assertFails("_headers", "Content-Security-Policy")

    def test_site_policy_weakened_fails(self):
        cases = {
            "unsafe-inline": (SITE_POLICY.replace("script-src 'self';", "script-src 'self' 'unsafe-inline';"),
                              "script-src is not exactly 'self'"),
            "host": (SITE_POLICY.replace("script-src 'self';", "script-src 'self' https://cdn.example;"),
                     "script-src is not exactly 'self'"),
            "no script-src": ("default-src 'self'; connect-src 'self'", "script-src is not exactly 'self'"),
            "blocked": ("script-src 'none'", "script-src is not exactly 'self'"),
            "script-src-elem": (SITE_POLICY + "; script-src-elem 'self' 'unsafe-inline'", "script-src-elem is not 'self'"),
            "script-src-attr": (SITE_POLICY.replace("script-src-attr 'none'", "script-src-attr 'unsafe-inline'"),
                                "script-src-attr is not 'none'"),
            "no connect-src": (SITE_POLICY.replace("; connect-src 'self'", ""), "connect-src is not 'self'"),
            "connect-src host": (SITE_POLICY + " https://x.example", "connect-src is not 'self'"),
            "report-uri": (SITE_POLICY + "; report-uri https://r.example/", "it sends violation reports"),
            "second policy": (SITE_POLICY + ", script-src 'none'", "script-src is not exactly 'self'"),
        }
        for name, (policy, why) in cases.items():
            with self.subTest(name):
                self.write("_headers", HEADERS.replace(SITE_POLICY, policy, 1))
                self.assertFails("sobre/index.html", f"for /sobre/ is not the site policy: {why}")
                self.assertFails("_headers", f"rule /*: not the site policy: {why}")

    def test_site_policy_extra_directive_passes(self):
        self.write("_headers", HEADERS.replace(SITE_POLICY, "object-src 'none'; " + SITE_POLICY, 1))
        self.assertEqual(self.findings(), [])

    def test_headers_detach_on_subpath_fails(self):
        # X-Robots-Tag and HSTS are never detached; the CSP only on a calcHeaderPaths rule.
        self.write("_headers", HEADERS + "/calculadoras/*\n  ! X-Robots-Tag\n  ! Strict-Transport-Security\n"
                   "/sobre/*\n  ! Content-Security-Policy\n")
        found = [f.message for f in self.findings() if f.path == "_headers"]
        self.assertEqual(sorted(found), ["rule /calculadoras/* detaches strict-transport-security with !",
                                         "rule /calculadoras/* detaches x-robots-tag with !",
                                         "rule /sobre/* detaches content-security-policy with !"])
        # The page under /sobre/ is left with no CSP at all.
        self.assertFails("sobre/index.html", "no Content-Security-Policy for /sobre/")

    # The calculator policy, per page as Cloudflare applies _headers (PDL-57).
    def calc_page(self, rel="calculadoras/imc/index.html"):
        self.write(rel, page('<script type="module" src="/_astro/a.js"></script>'))

    def test_each_page_gets_its_policy_and_hsts(self):
        self.calc_page()
        found = sc.check(self.dist, OFF)
        self.assertEqual(found, [])
        headers = sc.effective_headers(sc.parse_header_rules(HEADERS), "/sobre/")
        self.assertEqual(headers["content-security-policy"], [SITE_POLICY])
        self.assertEqual(headers["strict-transport-security"], ["max-age=31536000; includeSubDomains"])
        calc = sc.effective_headers(sc.parse_header_rules(HEADERS), "/calculadoras/imc/")
        self.assertEqual(calc["content-security-policy"], [CALC_POLICY])
        self.assertEqual(calc["strict-transport-security"], ["max-age=31536000; includeSubDomains"])

    def test_calc_rule_without_detach_fails(self):
        # Cloudflare joins both policies (PDL-54 finding); the /* one is not the calculators'.
        self.calc_page()
        self.write("_headers", HEADERS.replace("  ! Content-Security-Policy\n", ""))
        self.assertFails("calculadoras/imc/index.html", "not the calculator policy: connect-src is not 'none'")
        self.assertFails("_headers", "does not detach the /* Content-Security-Policy first")

    def test_calc_rule_before_root_detaches_nothing(self):
        self.calc_page()
        base = HEADERS.replace(CALC_RULE, "")
        self.write("_headers", CALC_RULE + base)
        self.assertFails("calculadoras/imc/index.html", "not the calculator policy: connect-src is not 'none'")
        self.assertFails("_headers", "comes before /*")

    def test_calc_policy_set_before_detach_fails(self):
        # Emulated in line order, the detach removes the rule's own value too.
        self.calc_page()
        self.write("_headers", HEADERS.replace(CALC_RULE, f"/calculadoras/*\n  Content-Security-Policy: {CALC_POLICY}\n"
                                                         "  ! Content-Security-Policy\n"))
        self.assertFails("calculadoras/imc/index.html", "no Content-Security-Policy for /calculadoras/imc/")
        self.assertFails("_headers", "does not detach the /* Content-Security-Policy first")

    def test_calc_policy_weakened_fails(self):
        cases = {
            "connect-src": (CALC_POLICY.replace("; connect-src 'none'", ""), "connect-src is not 'none'"),
            "connect-src self": (CALC_POLICY.replace("connect-src 'none'", "connect-src 'self'"), "connect-src is not 'none'"),
            "unsafe-inline": (CALC_POLICY.replace("script-src 'self';", "script-src 'self' 'unsafe-inline';"),
                              "script-src is not exactly 'self'"),
            "host": (CALC_POLICY.replace("script-src 'self';", "script-src 'self' https://cdn.example;"),
                     "script-src is not exactly 'self'"),
            "script-src-elem": (CALC_POLICY + "; script-src-elem 'self' 'unsafe-inline'", "script-src-elem is not 'self'"),
            "script-src-attr": (CALC_POLICY.replace("script-src-attr 'none'", "script-src-attr 'unsafe-inline'"),
                                "script-src-attr is not 'none'"),
            "form-action": (CALC_POLICY.replace("; form-action 'none'", ""), "form-action is not 'none'"),
            "report-uri": (CALC_POLICY + "; report-uri https://r.example/", "it sends violation reports"),
            "second policy": (CALC_POLICY + ", script-src 'self'", "connect-src is not 'none'"),
        }
        for name, (policy, why) in cases.items():
            with self.subTest(name):
                self.calc_page()
                self.write("_headers", HEADERS.replace(CALC_POLICY, policy))
                self.assertFails("calculadoras/imc/index.html", why)
                self.assertFails("_headers", why)

    def test_calc_policy_extra_directive_passes(self):
        self.calc_page()
        self.write("_headers", HEADERS.replace(CALC_POLICY, "default-src 'self'; " + CALC_POLICY))
        self.assertEqual(self.findings(), [])

    def test_calc_rule_with_two_policies_fails(self):
        self.write("_headers", HEADERS + f"  Content-Security-Policy: {CALC_POLICY}\n")
        self.assertFails("_headers", "needs one detach, then one Content-Security-Policy")

    def test_calc_page_without_calc_rule_fails(self):
        self.calc_page()
        self.write("_headers", HEADERS.replace(CALC_RULE, ""))
        self.assertFails("calculadoras/imc/index.html", "not the calculator policy")

    def test_fixture_page_takes_production_headers(self):
        self.calc_page("teste/calculadoras/demo/index.html")
        self.assertEqual(self.findings(), [])
        self.assertEqual(sc.page_url("teste/calculadoras/demo/index.html", OFF), "/calculadoras/demo/")

    def test_fixture_page_without_alias_fails(self):
        # Positive control: without the alias the fixture page gets the /* policy.
        self.calc_page("teste/calculadoras/demo/index.html")
        rules = dataclasses.replace(OFF, fixture_header_alias={})
        found = sc.check(self.dist, rules)
        self.assertTrue(any(f.path == "teste/calculadoras/demo/index.html" and "not the calculator policy" in f.message
                            for f in found), found)

    def test_page_without_any_csp_fails(self):
        self.write("_headers", HEADERS.replace(f"  Content-Security-Policy: {SITE_POLICY}\n", ""))
        self.assertFails("sobre/index.html", "no Content-Security-Policy for /sobre/")
        self.assertFails("index.html", "no Content-Security-Policy for /")

    def test_hsts_detached_from_a_page_fails(self):
        self.write("_headers", HEADERS + "/sobre/*\n  ! Strict-Transport-Security\n")
        self.assertFails("sobre/index.html", "no Strict-Transport-Security")

    def test_unmodelled_pattern_fails(self):
        for pattern in ("/:lang/*", "/a/*/b/*", "https://pedsletter.com.br/*"):
            with self.subTest(pattern):
                self.write("_headers", HEADERS + f"{pattern}\n  X-Frame-Options: DENY\n")
                self.assertFails("_headers", f"rule {pattern}: placeholder, second splat or host pattern")

    def test_emulation(self):
        rules = sc.parse_header_rules("/*\n  A: 1\n/a/*\n  A: 2\n/a/b\n  ! A\n  A: 3\n/*.css\n  ! A\n")
        self.assertEqual(sc.effective_headers(rules, "/"), {"a": ["1"]})
        self.assertEqual(sc.effective_headers(rules, "/a/"), {"a": ["1", "2"]})
        self.assertEqual(sc.effective_headers(rules, "/a/b"), {"a": ["3"]})
        self.assertEqual(sc.effective_headers(rules, "/x.css"), {})
        self.assertEqual(sc.effective_headers(rules, "/a"), {"a": ["1"]})
        self.assertEqual(sc.csp_policies(["a 1, b 2", "c 3"]), ["a 1", "b 2", "c 3"])

    def test_page_url(self):
        self.assertEqual(sc.page_url("index.html", OFF), "/")
        self.assertEqual(sc.page_url("sobre/index.html", OFF), "/sobre/")
        self.assertEqual(sc.page_url("404.html", OFF), "/404.html")

    def test_csp_for_cli(self):
        headers = self.dist / "_headers"
        for url, want, code in (("/calculadoras/x/", CALC_POLICY, 0), ("/teste/calculadoras/demo/", CALC_POLICY, 0),
                                ("/", SITE_POLICY, 0), ("/rss.xml", SITE_POLICY, 0)):
            with self.subTest(url):
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    self.assertEqual(sc.main(["--csp-for", url, str(headers)]), code)
                self.assertEqual(out.getvalue().strip(), want)
        self.write("_headers", "/rss.xml\n  X-Robots-Tag: noindex\n")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(sc.main(["--csp-for", "/", str(headers)]), 1)

    def test_calc_paths_config_must_cover_calculator_pages(self):
        for over, msg in (
            ({"calc_page_paths": ["calculadoras/*/index.html", "ferramentas/*/index.html"]}, "is under no calcHeaderPaths"),
            ({"fixture_header_alias": {}}, "teste/calculadoras/*/index.html"),
            ({"calc_header_paths": ["/calculadoras/:id"]}, "must be /<path>/*"),
            ({"fixture_header_alias": {"/teste/": "/"}}, "must be relative folders"),
        ):
            with self.subTest(over):
                with self.assertRaisesRegex(sc.SetupError, re.escape(msg)):
                    sc.check_calc_paths(dataclasses.replace(RULES, **over))

    # HSTS (PDL-81): one year at least, subdomains included, on /*.
    def test_headers_without_hsts(self):
        self.write("_headers", HEADERS.replace(HSTS, ""))
        self.assertFails("_headers", "Strict-Transport-Security")

    def test_headers_hsts_short_max_age(self):
        self.write("_headers", HEADERS.replace("max-age=31536000", "max-age=300"))
        self.assertFails("_headers", "Strict-Transport-Security")

    def test_headers_hsts_without_subdomains(self):
        self.write("_headers", HEADERS.replace("; includeSubDomains", ""))
        self.assertFails("_headers", "Strict-Transport-Security")

    def test_headers_hsts_on_other_path_only(self):
        self.write("_headers", HEADERS.replace(HSTS, "") + "/sobre/*\n" + HSTS)
        self.assertFails("_headers", "Strict-Transport-Security")

    def test_headers_hsts_malformed_max_age(self):
        for value in ("max-age=abc; includeSubDomains", "max-age=; includeSubDomains", "includeSubDomains"):
            with self.subTest(value=value):
                self.write("_headers", HEADERS.replace("max-age=31536000; includeSubDomains", value))
                self.assertFails("_headers", "Strict-Transport-Security")

    def test_headers_hsts_quoted_and_cased_passes(self):
        self.write("_headers", HEADERS.replace("max-age=31536000; includeSubDomains", 'Max-Age="63072000"; includesubdomains'))
        self.assertEqual(self.findings(), [])

    def test_notice_in_hidden_containers_does_not_count(self):
        for wrap in ("<template>{}</template>", "<noscript>{}</noscript>", "<div hidden>{}</div>", "<textarea>{}</textarea>"):
            with self.subTest(wrap=wrap):
                self.write("sobre/index.html", page().replace(f"<p>{PUBLICO}</p>", wrap.format(PUBLICO)))
                self.assertFails("sobre/index.html", "audience notice")

    def test_notice_in_title_does_not_count(self):
        self.write("sobre/index.html", page().replace(f"<p>{PUBLICO}</p>", "").replace("<title>t", f"<title>{PUBLICO}"))
        self.assertFails("sobre/index.html", "audience notice")

    def test_text_after_hidden_container_counts(self):
        self.write("sobre/index.html", page().replace("<footer>", "<div hidden><p>x</p></div><footer>"))
        self.assertEqual(self.findings(), [])

    def test_same_name_child_does_not_close_hidden_parent(self):
        for wrap in ("<div hidden><div>a</div>{}</div>", "<section hidden><section>a</section>{}</section>"):
            with self.subTest(wrap=wrap):
                self.write("sobre/index.html", page().replace(f"<p>{PUBLICO}</p>", wrap.format(PUBLICO)))
                self.assertFails("sobre/index.html", "audience notice")

    def test_self_closed_template_stays_open(self):
        self.write("sobre/index.html", page().replace(f"<p>{PUBLICO}</p>", f"<template/>{PUBLICO}"))
        self.assertFails("sobre/index.html", "audience notice")

    def test_unclosed_paragraphs_do_not_hide_notice(self):
        self.write("sobre/index.html", page().replace("<footer>", "<p>a<p>b<ul><li>c<li>d</ul><footer>"))
        self.assertEqual(self.findings(), [])

    def test_hidden_void_element_does_not_hide_later_text(self):
        self.write("sobre/index.html", page().replace("<footer>", '<input type="hidden" hidden><footer>'))
        self.assertEqual(self.findings(), [])

    def test_robots_meta_inside_noscript_does_not_count(self):
        self.write("sobre/index.html", page(head='<noscript><meta name="robots" content="noindex"></noscript>'))
        self.assertFails("sobre/index.html", "noindex")

    def test_robots_disallow_after_bom_fails(self):
        (self.dist / "robots.txt").write_text("Disallow: /\n", encoding="utf-8-sig")
        self.assertFails("robots.txt", "Disallow")

    def test_sitemap_txt_fails(self):
        self.write("sitemap.txt", "https://x/\n")
        self.assertFails("sitemap.txt", "sitemap")

    def test_empty_dist_fails(self):
        shutil.rmtree(self.dist)
        self.dist.mkdir()
        self.assertTrue(any("no HTML page" in f.message for f in self.findings()))

    def test_missing_dist_is_setup_error(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(sc.main([str(self.dist / "nope")]), 2)

    def test_cli_exit_one_and_names_file(self):
        self.write("sobre/index.html", page("<script>1</script>"))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(sc.main([str(self.dist)]), 1)
        self.assertIn("sobre/index.html", out.getvalue())

    # Feed (F1-08).
    def test_missing_feed(self):
        (self.dist / FEED).unlink()
        self.assertFails(FEED, "feed missing")

    def test_empty_feed_passes(self):
        self.write(FEED, rss())
        self.assertEqual(self.findings(), [])

    def test_malformed_feed(self):
        self.write(FEED, rss(item(1)).replace("</channel>", ""))
        self.assertFails(FEED, "well-formed")

    def test_feed_doctype_fails(self):
        self.write(FEED, rss(item(1)).replace("<rss", "<!DOCTYPE rss [<!ENTITY a 'b'>]><rss", 1))
        self.assertFails(FEED, "DOCTYPE")

    def test_feed_wrong_root(self):
        self.write(FEED, rss(item(1)).replace('version="2.0"', 'version="0.91"'))
        self.assertFails(FEED, "root")

    def test_feed_item_without_ai_notice(self):
        self.write(FEED, rss(item(1), item(2, notice=False)))
        self.assertFails(FEED, "item 2: AI notice")

    def test_feed_channel_without_audience_notice(self):
        self.write(FEED, rss(item(1), channel_desc=CURADORIA))
        self.assertFails(FEED, "channel description")

    def test_feed_over_limit(self):
        self.pages(*range(RULES.feed.limit + 1))
        self.write(FEED, rss(*(item(n) for n in range(RULES.feed.limit + 1))))
        self.assertFails(FEED, "more than")

    def test_feed_at_limit_passes(self):
        self.pages(*range(RULES.feed.limit))
        self.write(FEED, rss(*(item(n) for n in range(RULES.feed.limit))))
        self.assertEqual(self.findings(), [])

    def test_feed_link_off_site(self):
        for link in ("https://outro.example/x/", "http://pedsletter.pages.dev/x/", f"{SITE}.evil.example/x/"):
            with self.subTest(link=link):
                self.write(FEED, rss(item(1, link=link)))
                self.assertFails(FEED, "item 1: link outside")

    def test_feed_link_without_page(self):
        self.write(FEED, rss(item(1), item(3)))
        self.assertFails(FEED, "item 2: link has no page")

    def test_feed_item_without_title_or_matching_guid(self):
        self.write(FEED, rss(item(1, title=""), item(2, guid=f"{SITE}/outro/")))
        self.assertFails(FEED, "item 1: no title")
        self.assertFails(FEED, "item 2: guid")

    def test_feed_dose_without_mark(self):
        self.write(FEED, rss(item(1, resumo="Usou 50 mg/kg/dia e 10 mg/kg (confira no artigo).")))
        self.assertFails(FEED, "item 1: 1 dose(s) without the mark")

    def test_feed_dose_with_no_leading_zero(self):
        """PDL-193"""
        self.write(FEED, rss(item(1, resumo="Usou .5 mg/kg e .5-.8 mg (confira no artigo).")))
        self.assertFails(FEED, "item 1: 1 dose(s) without the mark")
        self.write(FEED, rss(item(1, resumo="Usou .5 mg/kg (confira no artigo); .5 g/dL. No fim.5 mg")))
        self.assertEqual(self.findings(), [])

    def test_feed_dose_with_mark_passes(self):
        self.write(FEED, rss(item(1, resumo="Usou 50 mg/kg/dia (confira no artigo); 10 g/dL.")))
        self.assertEqual(self.findings(), [])

    def test_feed_header_detach_fails(self):
        self.write("_headers", HEADERS + f"/{FEED}\n  ! X-Robots-Tag\n")
        self.assertFails("_headers", "detaches x-robots-tag")

    # Third-party requests (F3-10): the site loads nothing from another origin.
    def test_third_party_stylesheet_fails(self):
        self.write("sobre/index.html", page(head='<meta name="robots" content="noindex"><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=X">'))
        self.assertFails("sobre/index.html", "third-party request")

    def test_protocol_relative_and_uppercase_scheme_fail(self):
        self.write("sobre/index.html", page(head='<meta name="robots" content="noindex"><link rel="preload" as="font" href="//cdn.example/f.woff2">'))
        self.assertFails("sobre/index.html", "//cdn.example/f.woff2")
        self.write("sobre/index.html", page(head='<meta name="robots" content="noindex"><link rel="icon" href="HTTPS://cdn.example/i.svg">'))
        self.assertFails("sobre/index.html", "HTTPS://cdn.example/i.svg")

    def test_third_party_script_iframe_object_embed_fail(self):
        for tag in ('<script src="https://x.example/a.js"></script>', '<iframe src="https://x.example/"></iframe>',
                    '<object data="https://x.example/o"></object>', '<embed src="https://x.example/e">'):
            with self.subTest(tag=tag):
                self.write("sobre/index.html", page(tag))
                self.assertFails("sobre/index.html", "third-party request")

    def test_url_tricks_browsers_accept_fail(self):
        for href in ("/\\evil.example/a.css", "\\\\evil.example/a.css", "ht\ntps://evil.example/a.css",
                     "\x01https://evil.example/a.css", " //evil.example/a.css"):
            with self.subTest(href=href):
                self.write("sobre/index.html", page(f'<link rel="stylesheet" href="{href}">'))
                self.assertFails("sobre/index.html", "third-party request")

    def test_more_resource_elements_fail(self):
        for tag in ('<video src="https://x.example/v.mp4"></video>', '<video poster="//x.example/p.png"></video>',
                    '<audio src="https://x.example/a.mp3"></audio>', '<source srcset="/a.png 1x, https://x.example/b.png 2x">',
                    '<svg><use href="https://x.example/s.svg#i"></use></svg>', '<base href="https://x.example/">'):
            with self.subTest(tag=tag):
                self.write("sobre/index.html", page(tag))
                self.assertFails("sobre/index.html", "third-party request")

    def test_image_set_string_fails(self):
        self.write("_astro/site.css", '.a{background-image:image-set("https://x.example/a.png" 1x)}')
        self.assertFails("_astro/site.css", "third-party request")

    def test_third_party_url_in_style_fails(self):
        for body in ('<div style="background:url(\'https://x.example/b.png\')">x</div>',
                     "<style>@import url(https://x.example/a.css);</style>",
                     '<style>@import "https://x.example/b.css";</style>',
                     "<style>@font-face{src:url( HTTP://x.example/f.woff2 )}</style>"):
            with self.subTest(body=body):
                self.write("sobre/index.html", page(body))
                self.assertFails("sobre/index.html", "third-party request")

    def test_third_party_url_in_built_css_fails(self):
        self.write("_astro/site.css", "@font-face{font-family:A;src:url(https://x.example/f.woff2) format('woff2')}")
        self.assertFails("_astro/site.css", "third-party request")
        self.write("_astro/site.css", '@import "//x.example/a.css";')
        self.assertFails("_astro/site.css", "third-party request")

    def test_local_and_data_urls_pass(self):
        self.write("_astro/site.css", "@font-face{src:url(/fonts/a.woff2) format('woff2')}.a{background:url(data:image/svg+xml;utf8,<svg/>)}"
                   ".b{background:url('../img/x.svg')}")
        self.write("sobre/index.html", page('<p><a href="https://doi.org/x">fonte</a></p><style>.x{background:url(/a.svg)}</style>',
                   head='<meta name="robots" content="noindex"><link rel="icon" href="/favicon.svg"><link rel="stylesheet" href="/_astro/site.css">'))
        self.assertEqual(self.findings(), [])

    def test_body_image_from_its_host_passes(self):
        # Edition images load from their host (Filipe's decision of 2026-11-28, F1-04).
        self.write("edicoes/e1/index.html", page('<div class="corpo"><p><img src="https://x.example/fig.png" alt=""></p></div>' + REPORT, ai=True))
        self.assertEqual(self.findings(), [])

    # AI notice place (F3-10): on an edition it comes before the body.
    def test_ai_notice_after_body_fails(self):
        self.write("edicoes/e1/index.html", page('<div class="corpo"><p>Corpo</p></div><p>' + CURADORIA + "</p>"))
        self.assertFails("edicoes/e1/index.html", "AI notice after the body")

    def test_ai_notice_before_body_passes(self):
        self.write("edicoes/e1/index.html", page('<div class="corpo"><p>Corpo</p></div>' + REPORT, ai=True))
        self.assertEqual(self.findings(), [])

    # Clinical-judgement line (PDL-86), in both modes.
    def test_clinical_judgement_line_missing(self):
        self.write("edicoes/e1/index.html", page(ai=True).replace(f"<p>{JULGAMENTO}</p>", ""))
        self.assertFails("edicoes/e1/index.html", "clinical-judgement line missing")

    def test_clinical_judgement_line_not_required_elsewhere(self):
        self.assertNotIn("sobre/index.html", [f.path for f in self.findings()])

    # The sources page (PDL-159).
    def sources(self, change=None, suggest=None, ai=True):
        """The page with the entry of index `i` replaced by each {i: html} of `change`."""
        entries = [source_entry(*e) for e in ENTRIES]
        for i, new in (change or {}).items():
            entries[i] = new
        self.write("fontes/index.html", page(sources_body(entries, suggest), ai=ai))

    def test_sources_fixture_covers_ampersand_accents_and_two_domains(self):
        self.assertTrue(any("&" in n for n, *_ in ENTRIES))
        self.assertTrue(any(not n.isascii() for n, *_ in ENTRIES))
        self.assertTrue(any(len(d) == 2 for _, _, d, _ in ENTRIES))
        self.assertEqual(self.findings(), [])

    def test_each_source_missing_from_the_page(self):
        for i, (name, *_) in enumerate(ENTRIES):
            with self.subTest(name):
                self.sources({i: ""})
                self.assertFails("fontes/index.html", f"source {name!r} of sources.json shown 0 times")

    def test_source_shown_twice_or_not_in_the_config(self):
        self.sources({0: source_entry(*ENTRIES[0]) * 2})
        self.assertFails("fontes/index.html", "shown 2 times")
        self.sources({0: source_entry(*ENTRIES[0]) + source_entry("Revista fictícia", "Pediatria", ())})
        self.assertFails("fontes/index.html", "'Revista fictícia' is not in sources.json")

    def test_source_without_its_scope_or_a_domain(self):
        i, (name, scope, domains, site) = next((i, e) for i, e in enumerate(ENTRIES) if len(e[2]) == 2)
        self.sources({i: source_entry(name, "", domains, site)})
        self.assertFails("fontes/index.html", f"without {scope!r}")
        for gone in domains:
            with self.subTest(gone):
                self.sources({i: source_entry(name, scope, [d for d in domains if d != gone], site)})
                self.assertFails("fontes/index.html", f"without {gone!r}")

    def test_source_with_no_link_two_links_or_a_wrong_one(self):
        name = ENTRIES[0][0]
        for link in ("", source_link(name) * 2, source_link(ENTRIES[1][0]), source_link(),
                     source_link(name, topic="Sugerir artigo"), source_link(name, at="sobre")):
            with self.subTest(link):
                self.sources({0: source_entry(*ENTRIES[0], link=link)})
                self.assertFails("fontes/index.html", f"source {name!r} needs one feedback link")

    def test_source_without_its_site_or_with_another(self):
        name, scope, domains, site = ENTRIES[0]
        self.assertTrue(site)
        for other in ("", ENTRIES[1][3]):
            with self.subTest(other):
                self.sources({0: source_entry(name, scope, domains, other)})
                self.assertFails("fontes/index.html", f"source {name!r} needs one link to its site")

    def test_source_with_no_site_in_the_config_links_nowhere(self):
        name, scope, domains, site = ENTRIES[0]
        rules = dataclasses.replace(OFF, sources=dataclasses.replace(OFF.sources, entries=((name, scope, domains, ""), *ENTRIES[1:])))
        for shown, want in (("", 0), (site, 1)):
            with self.subTest(shown):
                self.sources({0: source_entry(name, scope, domains, shown)})
                self.assertEqual(len(sc.check(self.dist, rules)), want)

    def test_sources_page_without_its_suggestion_link(self):
        for suggest in ("", source_link() * 2, source_link("Nova fonte"), source_link(topic="Outro assunto")):
            with self.subTest(suggest):
                self.sources(suggest=suggest)
                self.assertFails("fontes/index.html", "needs one link to suggest a source")

    def test_sources_page_missing_or_without_a_notice(self):
        self.sources(ai=False)
        self.assertFails("fontes/index.html", "AI notice")
        self.assertFails("fontes/index.html", "clinical-judgement line missing")
        (self.dist / "fontes/index.html").unlink()
        self.assertFails("fontes/index.html", "sources page missing")

    # Links to the feedback form (PDL-158).
    def edition(self, *sections: str, after: str = REPORT) -> None:
        self.write("edicoes/e1/index.html", page(f'<div class="corpo">{"".join(sections)}</div>{after}', ai=True))

    def test_edition_with_all_feedback_links(self):
        self.edition(section(1, feedback(item="Item 1: A & b")), section(2, feedback(item="Item 2: C")))
        self.assertEqual(self.findings(), [])

    def test_published_edition_without_feedback_link(self):
        self.edition(after="")
        self.assertFails("edicoes/e1/index.html", "needs one feedback link of its own")

    def test_item_link_does_not_count_as_the_edition_link(self):
        self.edition(section(1, feedback(item="Item 1: A")), after="")
        self.assertFails("edicoes/e1/index.html", "needs one feedback link of its own")

    def test_edition_link_inside_an_item_does_not_count(self):
        self.edition(section(1, feedback(item="Item 1: A") + REPORT), after="")
        self.assertFails("edicoes/e1/index.html", "needs one feedback link of its own")

    def test_edition_link_naming_another_edition(self):
        self.edition(after=feedback("e2"))
        self.assertFails("edicoes/e1/index.html", "needs one feedback link of its own")

    def test_item_without_its_feedback_link(self):
        self.edition(section(1, feedback(item="Item 1: A")), section(2, ""))
        self.assertFails("edicoes/e1/index.html", "item 2 needs one feedback link")

    def test_item_link_naming_another_item(self):
        self.edition(section(1, feedback(item="Item 2: A")), section(2, feedback(item="Item 2: B")))
        self.assertFails("edicoes/e1/index.html", "item 1 needs one feedback link")

    def test_item_link_naming_another_edition(self):
        self.edition(section(1, feedback("e2", "Item 1: A")))
        self.assertFails("edicoes/e1/index.html", "item 1 needs one feedback link")

    def test_item_link_with_no_title_or_a_second_link(self):
        for links in (feedback(item="Item 1: "), feedback(item="Item 1: A") + feedback(item="Item 7: B")):
            with self.subTest(links):
                self.edition(section(1, links))
                self.assertFails("edicoes/e1/index.html", "item 1 needs one feedback link")

    def test_item_link_with_an_unmarked_dose(self):
        self.edition(section(1, feedback(item="Item 1: 5 mg/kg")))
        self.assertFails("edicoes/e1/index.html", "names a dose without the mark")
        self.edition(section(1, feedback(item=f"Item 1: 5 mg/kg ({RULES.dose_mark})")))
        self.assertEqual(self.findings(), [])

    def test_item_link_outside_its_item(self):
        self.edition(section(1, ""), after=REPORT + feedback(item="Item 1: A"))
        self.assertFails("edicoes/e1/index.html", "item 1 needs one feedback link")

    def test_withdrawn_edition_with_feedback_link(self):
        self.write("edicoes/e1/index.html", page("<p>Edição retirada</p>" + REPORT, ai=True))
        self.assertFails("edicoes/e1/index.html", "feedback link on a withdrawn edition")

    def test_link_to_another_google_form(self):
        for base in (FORM.form_url.replace("/viewform", "/edit"), "https://docs.google.com/forms/d/e/outro/viewform",
                     "https://forms.gle/abc", "//docs.google.com/forms/d/e/outro/viewform",
                     "https://docs.google.com:443/forms/d/e/outro/viewform",
                     "https://DOCS.google.com/a/x.example/forms/d/e/outro/viewform"):
            with self.subTest(base):
                self.write("sobre/index.html", page(feedback(base=base)))
                self.assertFails("sobre/index.html", "another Google Form")

    # The feature requests and polls form (PDL-164).
    def test_requests_form_link_only_with_nothing_filled_in(self):
        self.write("sobre/index.html", page(f'<a href="{RULES.requests_url}">Sugira</a>'))
        self.assertEqual(self.findings(), [])
        for query in ("?usp=pp_url&entry.1=SP", "?usp=sharing", "#x"):
            with self.subTest(query):
                self.write("sobre/index.html", page(f'<a href="{RULES.requests_url}{query}">Sugira</a>'))
                self.assertFails("sobre/index.html", "another Google Form")

    def test_requests_form_link_on_the_sources_page(self):
        link = f'<a href="{RULES.requests_url}">Sugira</a>'
        self.sources(suggest=source_link() + link)
        self.assertEqual(self.findings(), [])
        self.sources(suggest=link)
        self.assertFails("fontes/index.html", "needs one link to suggest a source")

    def test_requests_form_link_does_not_count_as_feedback(self):
        self.edition(after=f'<a href="{RULES.requests_url}">Sugira</a>')
        self.assertFails("edicoes/e1/index.html", "needs one feedback link of its own")
        self.write("edicoes/e1/index.html", page(f'<p>Edição retirada</p><a href="{RULES.requests_url}">Sugira</a>', ai=True))
        self.assertEqual(self.findings(), [])

    def test_requests_config_needs_a_public_form_of_its_own(self):
        for url in ("", RULES.requests_url.replace("/viewform", "/edit"), "https://forms.gle/abc", FORM.form_url):
            with self.subTest(url), tempfile.TemporaryDirectory() as tmp:
                config = Path(tmp) / "config"
                shutil.copytree(sc.CONFIG_DIR, config)
                (config / "requests.json").write_text(json.dumps({"formUrl": url}), encoding="utf-8")
                with self.assertRaisesRegex(sc.SetupError, "requests.json"):
                    LOAD_RULES(config)

    def test_feedback_link_filling_in_another_field(self):
        self.write("sobre/index.html", page(feedback(**{"entry.999": "SP"})))
        self.assertFails("sobre/index.html", "fills in a field it must not")

    def test_feedback_link_filled_in_for_some_topics_only(self):
        for extra in ({FORM.pages[-1]: f"{RULES.feed.site_url}/edicoes/e2/"}, {FORM.items[-1]: "Item 2: B"}, {FORM.pages[0]: ""}):
            with self.subTest(extra):
                self.edition(section(1, feedback(item="Item 1: A", **extra)))
                self.assertFails("edicoes/e1/index.html", "in some topics only")

    def test_edition_link_filling_in_the_topic_or_the_source(self):
        for extra in ({FORM.topic: FORM.topics[0]}, {FORM.source: "Fonte fictícia"}):
            with self.subTest(extra):
                self.edition(section(1, feedback(item="Item 1: A", **extra)))
                self.assertFails("edicoes/e1/index.html", "fills in a field it must not")

    def test_feedback_link_naming_a_source(self):
        self.write("sobre/index.html", page(feedback(**{FORM.source: "Estudo com 5 mg/kg"})))
        self.assertFails("sobre/index.html", "names a dose without the mark")
        self.write("sobre/index.html", page(feedback(**{FORM.source: "Fonte fictícia"})))
        self.assertEqual(self.findings(), [])

    def test_feedback_link_with_unknown_topic_or_no_page(self):
        self.write("sobre/index.html", page(feedback(**{FORM.topic: "Outra coisa"})))
        self.assertFails("sobre/index.html", "a topic the form does not have")
        self.write("sobre/index.html", page(f'<a href="{FORM.form_url}">Comente</a>'))
        self.assertFails("sobre/index.html", "without the page's address")

    def test_feedback_link_with_a_topic_on_another_page(self):
        self.write("sobre/index.html", page(feedback(**{FORM.topic: "Sugerir artigo"})))
        self.assertEqual(self.findings(), [])

    # Link previews (PDL-121).
    def test_og_missing_image(self):
        self.write("sobre/index.html", page(og=og_head(drop=("og:image",))))
        self.assertFails("sobre/index.html", "og:image missing")

    def test_og_missing_twitter_card(self):
        self.write("sobre/index.html", page(og=og_head(drop=("twitter:card",))))
        self.assertFails("sobre/index.html", "twitter:card missing")

    def test_og_empty_title(self):
        self.write("sobre/index.html", page(og=og_head({"og:title": " "})))
        self.assertFails("sobre/index.html", "og:title missing")

    def test_og_image_other_host(self):
        self.write("sobre/index.html", page(og=og_head({"og:image": "https://evil.example/og.png"})))
        self.assertFails("sobre/index.html", "og:image is not")

    def test_og_image_protocol_relative(self):
        self.write("sobre/index.html", page(og=og_head({"og:image": "//evil.example/og.png"})))
        self.assertFails("sobre/index.html", "og:image is not")

    def test_og_image_relative(self):
        self.write("sobre/index.html", page(og=og_head({"og:image": "/og.png"})))
        self.assertFails("sobre/index.html", "og:image is not")

    def test_og_image_site_prefix_lookalike(self):
        self.write("sobre/index.html", page(og=og_head({"og:image": f"{SITE}.evil.example/og.png"})))
        self.assertFails("sobre/index.html", "og:image is not")

    def test_og_image_missing_from_build(self):
        (self.dist / OG.image).unlink()
        self.assertFails("sobre/index.html", "not in the build")

    def test_og_url_off_site(self):
        self.write("sobre/index.html", page(og=og_head({"og:url": "https://evil.example/sobre/"})))
        self.assertFails("sobre/index.html", "og:url outside")

    def test_og_tags_inside_noscript_do_not_count(self):
        self.write("sobre/index.html", page(og=f"<noscript>{og_head()}</noscript>"))
        self.assertFails("sobre/index.html", "og:image missing")

    def test_og_ai_description_without_prefix(self):
        self.write("edicoes/e1/index.html", page(ai=True, og=og_head({"og:description": "Resumo da IA."})))
        self.assertFails("edicoes/e1/index.html", "og:description lacks")

    def test_og_ai_description_with_prefix_passes(self):
        self.write("edicoes/e1/index.html", page(ai=True, og=og_head({"og:description": f"{OG.ai_prefix} Resumo."})))
        self.assertEqual(self.findings(), [])

    def test_og_description_dose_without_mark(self):
        desc = f"{OG.ai_prefix} Usa 50 mg/kg/dia."
        self.write("edicoes/e1/index.html", page(ai=True, og=og_head({"og:description": desc})))
        self.assertFails("edicoes/e1/index.html", "dose(s) without the mark")

    def test_og_description_dose_with_mark_passes(self):
        desc = f"{OG.ai_prefix} Usa 50 mg/kg/dia ({RULES.dose_mark})."
        self.write("edicoes/e1/index.html", page(ai=True, og=og_head({"og:description": desc})))
        self.assertEqual(self.findings(), [])

    # Canonical link (PDL-81): one per page, equal to og:url, so on the final domain.
    def test_canonical_missing(self):
        self.write("sobre/index.html", page(og=og_head(drop=("canonical",))))
        self.assertFails("sobre/index.html", "canonical")

    def test_canonical_twice(self):
        self.write("sobre/index.html", page(og=og_head() + f'<link rel="canonical" href="{SITE}/">'))
        self.assertFails("sobre/index.html", "canonical")

    def test_canonical_relative(self):
        self.write("sobre/index.html", page(og=og_head({"canonical": "/"})))
        self.assertFails("sobre/index.html", "canonical")

    def test_canonical_old_host(self):
        self.write("sobre/index.html", page(og=og_head({"canonical": "https://pedsletter.pages.dev/"})))
        self.assertFails("sobre/index.html", "canonical")

    def test_canonical_site_prefix_lookalike(self):
        self.write("sobre/index.html", page(og=og_head({"canonical": f"{SITE}.evil.example/"})))
        self.assertFails("sobre/index.html", "canonical")

    def test_canonical_differs_from_og_url(self):
        self.write("sobre/index.html", page(og=og_head({"canonical": f"{SITE}/outra/"})))
        self.assertFails("sobre/index.html", "canonical")

    def test_canonical_inside_noscript_does_not_count(self):
        self.write("sobre/index.html", page(og=og_head(drop=("canonical",)) + f'<noscript><link rel="canonical" href="{SITE}/"></noscript>'))
        self.assertFails("sobre/index.html", "canonical")

    def test_canonical_is_not_a_third_party_request(self):
        found = [f for f in self.findings() if "third-party" in f.message]
        self.assertEqual(found, [])

    def test_canonical_with_other_rel_still_checked_as_resource(self):
        self.write("sobre/index.html", page(og=og_head(drop=("canonical",)) + '<link rel="canonical stylesheet" href="https://evil.example/x.css">'))
        self.assertFails("sobre/index.html", "third-party request")

    # Titles (PDL-107): the tab title, og:title and a feed item title are plain
    # text, so a dose there carries the plain mark, as og:description does.
    def test_page_title_dose_without_mark(self):
        source = page(ai=True).replace("<title>t</title>", "<title>Usa 20 mg/kg/dia · P</title>")
        self.write("edicoes/e1/index.html", source)
        self.assertFails("edicoes/e1/index.html", "<title>: 1 dose(s) without the mark")

    def test_page_title_dose_with_mark_passes(self):
        title = f"<title>Usa 20 mg/kg/dia ({RULES.dose_mark}) em 16/11/2026 · P</title>"
        self.write("edicoes/e1/index.html", page(ai=True).replace("<title>t</title>", title))
        self.assertEqual(self.findings(), [])

    def test_title_inside_template_is_not_the_page_title(self):
        head = '<meta name="robots" content="noindex, nofollow"><template><title>20 mg</title></template>'
        self.write("edicoes/e1/index.html", page(head=head, ai=True))
        self.assertEqual(self.findings(), [])

    def test_parser_collects_the_page_title(self):
        parser = sc.PageParser()
        parser.feed("<html><head><template><title>x</title></template><title>A &amp; 1 mg</title></head></html>")
        parser.close()
        self.assertEqual(parser.title, "A & 1 mg")
        self.assertNotIn("A & 1 mg", " ".join(parser.text))

    def test_og_title_dose_without_mark(self):
        self.write("edicoes/e1/index.html", page(ai=True, og=og_head({"og:title": "Usa 20 mg/kg/dia"})))
        self.assertFails("edicoes/e1/index.html", "og:title: 1 dose(s) without the mark")

    def test_og_title_dose_with_mark_passes(self):
        title = f"Usa 20 mg/kg/dia ({RULES.dose_mark})"
        self.write("edicoes/e1/index.html", page(ai=True, og=og_head({"og:title": title})))
        self.assertEqual(self.findings(), [])

    def test_feed_title_dose_without_mark(self):
        self.write(FEED, rss(item(1, title="Usa 20 mg/kg/dia"), item(2)))
        self.assertFails(FEED, "item 1: title: 1 dose(s) without the mark")

    def test_feed_title_dose_with_mark_passes(self):
        self.write(FEED, rss(item(1, title=f"Usa 20 mg/kg/dia ({RULES.dose_mark})"), item(2)))
        self.assertEqual(self.findings(), [])



ROBOTS_ON = f'<meta name="robots" content="{RULES.indexing.robots}">'
ROBOTS_TXT_ON = f"{ROBOTS}\nSitemap: {SITE}/{RULES.indexing.sitemap}\n"
HEADERS_ON = f"""/*
  Content-Security-Policy: {SITE_POLICY}
  Strict-Transport-Security: max-age=31536000; includeSubDomains
/rss.xml
  X-Robots-Tag: noindex, nofollow
/busca/indice.json
  X-Robots-Tag: noindex, nofollow
""" + CALC_RULE
SITEMAP_NS = "http://www.sitemaps.org/schemas/sitemap/0.9"


def sitemap(*paths):
    urls = "".join(f"<url><loc>{SITE}{p}</loc></url>" for p in paths)
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="{SITEMAP_NS}">{urls}</urlset>\n'


def indexed(path, body="", ai=False):
    """A page that opts in to indexing: noarchive, its canonical at SITE + path."""
    return page(body, head=ROBOTS_ON, ai=ai, og=og_head({"og:url": SITE + path, "canonical": SITE + path}))


def closed(path, body="", ai=False):
    return page(body, ai=ai, og=og_head({"og:url": SITE + path, "canonical": SITE + path}))


class IndexingOnTest(unittest.TestCase):
    """The rules with the switch on (PDL-86): the sitemap lists exactly the indexed pages."""

    def setUp(self):
        self.dist = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dist)
        self.write("index.html", indexed("/", ai=True))
        self.write("sobre/index.html", indexed("/sobre/", "<p>Sobre</p>"))
        self.write("edicoes/e1/index.html", indexed("/edicoes/e1/", '<div class="corpo"><p>Corpo</p></div>' + REPORT, ai=True))
        # A withdrawn edition, the 404 page and a calculator page stay closed.
        self.write("edicoes/e2/index.html", closed("/edicoes/e2/", "<p>Edição retirada</p>", ai=True))
        self.write("404.html", closed("/404/", "<p>Página não encontrada</p>"))
        self.write("calculadoras/imc/index.html", closed("/calculadoras/imc/"))
        self.write("fontes/index.html", closed("/fontes/", sources_body(), ai=True))
        self.write(RULES.indexing.sitemap, sitemap("/", "/sobre/", "/edicoes/e1/"))
        self.write("_headers", HEADERS_ON)
        self.write("robots.txt", ROBOTS_TXT_ON)
        self.write(OG.image, "png")
        self.write(FEED, rss(item(1)))
        self.write(SEARCH, search_index(("e1", [(0, "Um")])))

    def write(self, rel, text):
        path = self.dist / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def findings(self):
        return sc.check(self.dist, ON)

    def assertFails(self, path, fragment):
        found = self.findings()
        self.assertTrue(
            any(f.path == path and fragment in f.message for f in found),
            f"expected a finding on {path} with {fragment!r}, got {found}",
        )

    def test_valid_indexed_site_passes(self):
        self.assertEqual(self.findings(), [])

    def test_cli_reads_the_switch(self):
        out = io.StringIO()
        with mock.patch.object(sc, "load_rules", return_value=ON), contextlib.redirect_stdout(out):
            self.assertEqual(sc.main([str(self.dist)]), 0)

    def test_off_rules_fail_the_indexed_site(self):
        # Positive control: the same build fails the switch-off rules everywhere it opened.
        found = sc.check(self.dist, OFF)
        paths = {f.path for f in found}
        self.assertTrue({"index.html", "sobre/index.html", "edicoes/e1/index.html", RULES.indexing.sitemap,
                         "robots.txt", "_headers"} <= paths, found)

    # Pages in the sitemap.
    def test_sitemap_page_with_noindex_fails(self):
        self.write("sobre/index.html", closed("/sobre/", "<p>Sobre</p>"))
        self.assertFails("sobre/index.html", "in the sitemap but has noindex")

    def test_sitemap_page_with_robots_none_fails(self):
        self.write("sobre/index.html", page(head='<meta name="robots" content="None">',
                                            og=og_head({"og:url": f"{SITE}/sobre/", "canonical": f"{SITE}/sobre/"})))
        self.assertFails("sobre/index.html", "in the sitemap but has noindex")

    def test_sitemap_page_without_noarchive_fails(self):
        self.write("sobre/index.html", indexed("/sobre/").replace(ROBOTS_ON, ""))
        self.assertFails("sobre/index.html", f"robots meta without {RULES.indexing.robots}")

    def test_sitemap_url_differs_from_canonical(self):
        self.write("sobre/index.html", indexed("/sobre/").replace(f"{SITE}/sobre/", f"{SITE}/sobre"))
        self.assertFails("sobre/index.html", "canonical differs from the sitemap URL")

    # Pages outside the sitemap.
    def test_page_outside_sitemap_without_noindex_fails(self):
        for rel, path in (("edicoes/e2/index.html", "/edicoes/e2/"), ("404.html", "/404/"),
                          ("calculadoras/imc/index.html", "/calculadoras/imc/")):
            with self.subTest(rel):
                self.setUp()
                self.write(rel, indexed(path, ai=rel.startswith("edicoes")))
                self.assertFails(rel, 'no <meta name="robots"> with noindex')

    # The sitemap file.
    def test_missing_sitemap_fails(self):
        (self.dist / RULES.indexing.sitemap).unlink()
        self.assertFails(RULES.indexing.sitemap, "missing")

    def test_other_sitemap_file_fails(self):
        self.write("sitemap-0.xml", sitemap("/"))
        self.assertFails("sitemap-0.xml", "sitemap file in the build")

    def test_sitemap_url_off_site_fails(self):
        self.write(RULES.indexing.sitemap, sitemap("/", "/sobre/", "/edicoes/e1/").replace(
            f"{SITE}/sobre/", "https://pedsletter.pages.dev/sobre/"))
        self.assertFails(RULES.indexing.sitemap, "outside")

    def test_sitemap_url_without_page_fails(self):
        self.write(RULES.indexing.sitemap, sitemap("/", "/sobre/", "/edicoes/e1/", "/edicoes/e9/"))
        self.assertFails(RULES.indexing.sitemap, "no page in the build")

    def test_sitemap_listing_withdrawn_edition_fails(self):
        self.write(RULES.indexing.sitemap, sitemap("/", "/sobre/", "/edicoes/e1/", "/edicoes/e2/"))
        self.assertFails("edicoes/e2/index.html", "in the sitemap but has noindex")

    def test_sitemap_duplicate_url_fails(self):
        self.write(RULES.indexing.sitemap, sitemap("/", "/sobre/", "/edicoes/e1/", "/sobre/"))
        self.assertFails(RULES.indexing.sitemap, "listed twice")

    def test_sitemap_not_xml_fails(self):
        self.write(RULES.indexing.sitemap, "<urlset>")
        self.assertFails(RULES.indexing.sitemap, "not well-formed")

    def test_sitemap_wrong_root_fails(self):
        self.write(RULES.indexing.sitemap, "<urlset><url><loc>x</loc></url></urlset>")
        self.assertFails(RULES.indexing.sitemap, "urlset")

    def test_sitemap_with_doctype_fails(self):
        self.write(RULES.indexing.sitemap, '<!DOCTYPE x [<!ENTITY a "b">]>' + sitemap("/"))
        self.assertFails(RULES.indexing.sitemap, "DOCTYPE")

    def test_empty_sitemap_fails(self):
        self.write(RULES.indexing.sitemap, sitemap())
        self.assertFails(RULES.indexing.sitemap, "no URL")

    # robots.txt.
    def test_robots_without_sitemap_line_fails(self):
        self.write("robots.txt", ROBOTS)
        self.assertFails("robots.txt", "Sitemap")

    def test_robots_with_other_sitemap_line_fails(self):
        self.write("robots.txt", ROBOTS + "Sitemap: https://pedsletter.pages.dev/sitemap.xml\n")
        self.assertFails("robots.txt", "Sitemap")

    def test_robots_disallow_still_fails(self):
        self.write("robots.txt", ROBOTS_TXT_ON + "Disallow: /calculadoras/\n")
        self.assertFails("robots.txt", "Disallow")

    # _headers.
    def test_headers_noindex_on_root_fails(self):
        self.write("_headers", HEADERS_ON.replace("/*\n", "/*\n  X-Robots-Tag: noindex\n"))
        self.assertFails("_headers", "X-Robots-Tag with noindex on /*")

    def test_headers_noindex_on_other_pattern_fails(self):
        self.write("_headers", HEADERS_ON + "/edicoes/*\n  X-Robots-Tag: noindex\n")
        self.assertFails("_headers", "X-Robots-Tag with noindex on /edicoes/* while indexing is on")

    def test_headers_bot_scoped_noindex_on_root_fails(self):
        self.write("_headers", HEADERS_ON.replace("/*\n", "/*\n  X-Robots-Tag: googlebot: noindex\n"))
        self.assertFails("_headers", "X-Robots-Tag with noindex on /*")

    def test_headers_nosnippet_on_root_passes(self):
        self.write("_headers", HEADERS_ON.replace("/*\n", "/*\n  X-Robots-Tag: nosnippet\n"))
        self.assertEqual(self.findings(), [])

    def test_sitemap_absolute_path_loc_fails(self):
        self.write(RULES.indexing.sitemap, sitemap("/", "/sobre/", "/edicoes/e1/", "//etc/hosts.html"))
        self.assertFails(RULES.indexing.sitemap, "no page in the build")

    def test_headers_without_feed_noindex_fails(self):
        self.write("_headers", HEADERS_ON.split("/rss.xml")[0])
        self.assertFails("_headers", "no X-Robots-Tag with noindex on /rss.xml")

    def test_headers_without_search_index_noindex_fails(self):
        self.write("_headers", HEADERS_ON.replace("/busca/indice.json\n  X-Robots-Tag: noindex, nofollow\n", ""))
        self.assertFails("_headers", "no X-Robots-Tag with noindex on /busca/indice.json")

    # Search index (PDL-93). e1 is published, e2 is withdrawn.
    def test_search_index_missing_fails(self):
        (self.dist / SEARCH).unlink()
        self.assertFails(SEARCH, "search index missing")

    def test_search_index_unreadable_fails(self):
        for bad in ("{", "[]", "null", "{}", '{"edicoes": [1]}', '{"edicoes": [{"id": "e1"}]}', '{"edicoes": [{"id": "e1", "itens": [[1]]}]}',
                    '{"edicoes": [{"id": "e1", "itens": [[0, "artigo", "F", 5, "p"]]}]}'):
            with self.subTest(bad):
                self.write(SEARCH, bad)
                self.assertFails(SEARCH, "not a search index")

    def test_search_index_with_a_withdrawn_or_unknown_edition_fails(self):
        for edition in ("e2", "e9", "../e1"):
            with self.subTest(edition):
                self.write(SEARCH, search_index(("e1", []), (edition, [(0, "Um")])))
                self.assertFails(SEARCH, f"edition {edition!r} has no published page")

    def test_search_index_without_a_published_edition_or_with_it_twice_fails(self):
        self.write(SEARCH, search_index())
        self.assertFails(SEARCH, "published edition 'e1' is not in the index")
        self.write(SEARCH, search_index(("e1", []), ("e1", [])))
        self.assertFails(SEARCH, "edition 'e1' listed twice")

    def test_search_index_item_without_its_section_fails(self):
        self.write("edicoes/e1/index.html", indexed(
            "/edicoes/e1/", f'<div class="corpo">{section(1, feedback(item="Item 1: T"))}</div>{REPORT}', ai=True))
        self.write(SEARCH, search_index(("e1", [(1, "Um"), (0, "Dois")])))
        self.assertEqual(self.findings(), [])
        for n in (2, -1, None):
            with self.subTest(n):
                self.write(SEARCH, search_index(("e1", [(n, "Um")])))
                self.assertFails(SEARCH, "is not a section of its page")

    def test_search_index_title_dose_needs_the_mark(self):
        self.write(SEARCH, search_index(("e1", [(0, "Usa 5 mg/kg em dose única")])))
        self.assertFails(SEARCH, "title: 1 dose(s) without the mark")
        self.write(SEARCH, search_index(("e1", [(0, f"Usa 5 mg/kg ({RULES.dose_mark}) em dose única")])))
        self.assertEqual(self.findings(), [])

    def test_headers_still_need_csp_and_hsts(self):
        self.write("_headers", "/rss.xml\n  X-Robots-Tag: noindex\n")
        self.assertFails("_headers", "Content-Security-Policy")
        self.assertFails("_headers", "Strict-Transport-Security")

    # Mitigations on indexed pages.
    def test_indexed_edition_without_feedback_link_fails(self):
        self.write("edicoes/e1/index.html", indexed("/edicoes/e1/", '<div class="corpo"><p>Corpo</p></div>', ai=True))
        self.assertFails("edicoes/e1/index.html", "needs one feedback link of its own")

    def test_indexed_edition_without_clinical_judgement_line_fails(self):
        self.write("edicoes/e1/index.html", indexed("/edicoes/e1/", '<div class="corpo"></div>' + REPORT, ai=True)
                   .replace(f"<p>{JULGAMENTO}</p>", ""))
        self.assertFails("edicoes/e1/index.html", "clinical-judgement line missing")


class CommentsTest(unittest.TestCase):
    """Reader comments on the built page (PDL-160)."""
    CFG = json.loads((ROOT / "src/config/comments.json").read_text(encoding="utf-8"))
    NOTE = f'<p class="comentarios-nota">{CFG["nota"]}</p>'

    def figure(self, uf="SP", text="Boa.", label=None):
        label = label or (self.CFG["rotuloMedico"].replace("{uf}", uf) if uf else self.CFG["rotulo"])
        return f'<figure class="comentario"><blockquote><p>{text}</p></blockquote><figcaption>{label}</figcaption></figure>'

    def block(self, *figures, note=NOTE):
        return f'<div class="comentarios"><h3>Comentários</h3>{note}{"".join(figures)}</div>'

    def check(self, inside, outside="", rel="edicoes/e1/index.html", corpo=True):
        parser = sc.PageParser(RULES.ai_notice_body_class)
        body = f'<section class="item" id="Item-1"><h2>T</h2>{inside}<p><a href="/x">x</a></p></section>{outside}'
        parser.feed(f'<body><div class="{"corpo" if corpo else "outro"}">{body}</div></body>')
        parser.close()
        return [f.message for f in sc.check_comments(rel, parser, RULES)]

    def test_every_label_of_the_config_passes(self):
        self.assertEqual(self.check(self.block(self.figure(None), *(self.figure(uf) for uf in self.CFG["ufs"]))), [])
        self.assertEqual(self.check(self.block(self.figure(text='<span class="dose">1 mg</span>'))), [])
        self.assertEqual(self.check(""), [])

    def test_a_wrong_block_fails(self):
        ok = self.figure()
        for inside, outside, why in (
                (self.block(ok, note=""), "", "without the opinion note"),
                (self.block(ok, note='<p hidden>' + self.CFG["nota"] + "</p>"), "", "without the opinion note"),
                (self.block(ok + self.NOTE, note=""), "", "without the opinion note"),
                (self.block(self.figure(label="Comentário de leitor — médico, Recife")), "", "needs a label"),
                (self.block(self.figure(label="Comentário de leitor — médico, XX")), "", "needs a label"),
                (self.block(ok.replace("figcaption", "p")), "", "needs a label"), (self.block(), "", "needs a label"),
                (self.block(self.figure(text='<a href="https://exemplo.invalid">x</a>')), "", "more than text"),
                (self.block(self.figure(text='<img src="x">')), "", "more than text"),
                (self.block(ok) * 2, "", "two blocks"), (ok, "", "outside its item's block"),
                ("", self.block(ok), "outside its item's block")):
            with self.subTest(why=why, inside=inside[:80]):
                self.assertIn(why, " ".join(self.check(inside, outside)))

    def test_only_a_published_edition_shows_one(self):
        why = ["reader comment outside a published edition"]
        self.assertEqual(self.check(self.block(self.figure()), rel="index.html"), why)
        self.assertEqual(self.check(self.block(self.figure()), corpo=False), why)

    def test_check_page_runs_it(self):
        found = [f.message for f in sc.check_page("sobre/index.html", page(self.block(self.figure())), OFF)]
        self.assertIn("reader comment outside a published edition", found)


class QuestionTest(unittest.TestCase):
    """The discussion question's block (PDL-165): the one place where an edition's form link chooses the topic."""
    CFG = json.loads((ROOT / "src/config/question.json").read_text(encoding="utf-8"))
    TOPIC = json.loads((ROOT / "src/config/feedback.json").read_text(encoding="utf-8"))["assuntos"]["comentario"]
    TEXT = "Como isso muda a sua prática & rotina?"

    def link(self, edition="e1", text=TEXT, topic=TOPIC, **extra):
        return feedback(edition, f"{self.CFG['titulo']}: {text}", **{FORM.topic: topic, **extra})

    def block(self, *inside, text=TEXT, cls="pergunta"):
        return (f'<section class="{cls}"><h2>{self.CFG["titulo"]}</h2><p class="pergunta-texto">{html.escape(text)}</p>'
                f'<p>Sobre: <a href="#Item-1">T</a></p>{"".join(inside)}</section>')

    def check(self, *blocks, item_extra="", after=REPORT, rel="edicoes/e1/index.html", corpo=True):
        parser = sc.PageParser(RULES.ai_notice_body_class)
        items = section(1, feedback(item="Item 1: T") + item_extra)
        parser.feed(f'<body><div class="{"corpo" if corpo else "outro"}">{items}</div>{"".join(blocks)}{after}</body>')
        parser.close()
        return [f.message for f in (*sc.check_feedback(rel, parser, RULES), *sc.check_comments(rel, parser, RULES))]

    def test_a_right_block_and_no_block_pass(self):
        self.assertEqual(self.check(self.block(self.link())), [])
        self.assertEqual(self.check(), [])

    def test_answers_in_the_block_follow_the_comment_rules(self):
        ct = CommentsTest()
        self.assertEqual(self.check(self.block(self.link(), ct.block(ct.figure(), ct.figure(None)))), [])
        for answers, why in ((ct.block(ct.figure(), note=""), "without the opinion note"), (ct.figure(), "outside its item's block"),
                             (ct.block(ct.figure(label="médico, Recife")), "needs a label"), (ct.block(ct.figure()) * 2, "two blocks")):
            self.assertIn(why, " ".join(self.check(self.block(self.link(), answers))))

    def test_a_wrong_link_in_the_block_fails(self):
        for links, why in (
                ((), "needs one form link"), ((self.link(), self.link()), "needs one form link"),
                ((self.link("e2"),), "needs one form link"), ((self.link(text="Outra?"),), "needs one form link"),
                ((feedback(**{FORM.topic: self.TOPIC}),), "needs one form link"), ((feedback(item="Item 1: T"),), "needs one form link"),
                ((feedback(item=f"{self.CFG['titulo']}: {self.TEXT}"),), "needs one form link"),  # no topic
                *(((self.link(topic=t),), "needs one form link") for t in FORM.topics if t != self.TOPIC),
                ((self.link(topic="Outra coisa"),), "topic the form does not have"),
                ((self.link(**{FORM.source: "X"}),), "a field it must not"), ((self.link(**{"entry.999": "SP"}),), "a field it must not"),
                ((self.link().replace(FORM.form_url, FORM.form_url.replace("1FAI", "2FAI")),), "another Google Form")):
            with self.subTest(links=links):
                self.assertIn(why, " ".join(self.check(self.block(*links))))

    def test_every_other_link_of_an_edition_keeps_its_rules(self):
        block = self.block(self.link())
        for kw, why in (({"after": feedback(**{FORM.topic: self.TOPIC})}, "a field it must not"),
                        ({"after": REPORT + self.link()}, "a field it must not"),
                        ({"after": REPORT + feedback(item="X")}, "needs one feedback link of its own"),
                        ({"after": REPORT * 2}, "needs one feedback link of its own"), ({"after": ""}, "needs one feedback link of its own"),
                        ({"item_extra": self.link()}, "a field it must not")):
            with self.subTest(kw=kw):
                self.assertIn(why, " ".join(self.check(block, **kw)))

    def test_only_one_block_outside_the_items_of_a_published_edition(self):
        block = self.block(self.link())
        self.assertIn("more than one discussion question", " ".join(self.check(block, block)))
        self.assertIn("inside an item", " ".join(self.check(item_extra=block)))
        for kw in ({"rel": "index.html"}, {"corpo": False}):
            self.assertIn("discussion question outside a published edition", " ".join(self.check(block, **kw)))
        self.assertIn("without its text", " ".join(self.check(self.block(self.link(text=""), text=" "))))


class RealConfigTest(unittest.TestCase):
    def test_indexing_config(self):
        self.assertTrue(RULES.indexing.on)
        self.assertEqual(RULES.indexing.sitemap, "sitemap.xml")
        self.assertEqual(RULES.indexing.robots, "noarchive")
        self.assertEqual(RULES.indexing.noindex_header_paths, ("/rss.xml", "/busca/indice.json"))
        self.assertEqual(JULGAMENTO, "Não substitui o julgamento clínico.")
        self.assertTrue(FORM.form_url.startswith("https://docs.google.com/forms/d/e/"))

    def test_notices_load_from_shared_json(self):
        self.assertTrue(PUBLICO.startswith("Conteúdo destinado"))
        self.assertTrue(CURADORIA.startswith("Curadoria e resumos"))

    def test_home_needs_ai_notice(self):
        self.assertIn("index.html", RULES.ai_notice_paths)

    def test_category_pages_need_ai_notice(self):
        # PDL-92: the walk applies the notice rule to every category page.
        self.assertTrue(sc.matches("categorias/artigo/index.html", RULES.ai_notice_paths))

    def test_feed_config(self):
        # The final domain (PDL-81): RSS, og:url, og:image and canonical all read it.
        self.assertEqual(SITE, "https://pedsletter.com.br")
        self.assertEqual((FEED, RULES.feed.limit), ("rss.xml", 20))
        self.assertEqual(RULES.dose_mark, "confira no artigo")

    def test_ai_notice_body_class(self):
        self.assertEqual(RULES.ai_notice_body_class, "corpo")

    def test_shipped_headers_give_the_calculator_policy(self):
        # public/_headers as Cloudflare applies it (PDL-57): the calculator policy alone on a
        # calculator page, the site policy everywhere else (PDL-173), HSTS on both.
        text = (ROOT / "public" / "_headers").read_text(encoding="utf-8")
        rules = sc.parse_header_rules(text)
        calc = sc.effective_headers(rules, "/calculadoras/imc/")
        self.assertEqual(sc.csp_policies(calc["content-security-policy"]), [CALC_POLICY])
        for url in ("/", "/sobre/", "/edicoes/2026-12-21/", "/rss.xml", "/calculadoras"):
            with self.subTest(url):
                h = sc.effective_headers(rules, url)
                self.assertEqual(h["content-security-policy"], [SITE_POLICY])
                self.assertTrue(sc.hsts_ok(h["strict-transport-security"][0]))
        self.assertTrue(sc.hsts_ok(calc["strict-transport-security"][0]))
        self.assertEqual(sc.check_calc_rules(rules, RULES.calc_header_paths), [])
        self.assertEqual(RULES.calc_header_paths, ["/calculadoras/*"])

    def test_og_config(self):
        self.assertEqual((OG.image, OG.width, OG.height), ("og.png", 1200, 630))
        self.assertTrue((ROOT / "public" / OG.image).read_bytes().startswith(b"\x89PNG"))


if __name__ == "__main__":
    unittest.main()
