"""Unit tests for the live domain check (PDL-81, scripts/domain_check.py). No network:
each test answers the probes from a dict of recorded responses.

Run: make test
"""

import dataclasses
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import domain_check as dc  # noqa: E402

CFG = dc.load_config()
# The indexing switch (PDL-86) is on in the config; each mode is tested on its own.
ON = dataclasses.replace(CFG, indexavel=True)
OFF = dataclasses.replace(CFG, indexavel=False)
SITE = CFG.site_url
WANT = SITE + CFG.probe_path
HSTS = {"strict-transport-security": "max-age=31536000; includeSubDomains"}
NOINDEX = {"x-robots-tag": "noindex, nofollow"}
HOME = (f'<!doctype html><html><head><meta name="robots" content="noindex, nofollow">'
        f'<link rel="canonical" href="{SITE}/"></head><body>x</body></html>')
HOME_ON = HOME.replace("noindex, nofollow", CFG.robots)
FEED = (f'<?xml version="1.0"?><rss version="2.0"><channel><link>{SITE}/</link>'
        f"<item><link>{SITE}/edicoes/e1/</link></item></channel></rss>")
ROBOTS = "User-agent: *\nAllow: /\n"
ROBOTS_ON = f"{ROBOTS}\nSitemap: {SITE}/{CFG.sitemap}\n"
SITEMAP = (f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
           f"<url><loc>{SITE}/</loc></url><url><loc>{SITE}/sobre/</loc></url></urlset>")


def good(cfg=OFF):
    answers = {o + cfg.probe_path: dc.Response(301, {"location": WANT}) for o in cfg.redirect_from}
    if cfg.indexavel:
        answers[f"{SITE}/"] = dc.Response(200, HSTS, HOME_ON)
        answers[f"{SITE}/robots.txt"] = dc.Response(200, {}, ROBOTS_ON)
        answers[f"{SITE}/{cfg.sitemap}"] = dc.Response(200, {}, SITEMAP)
    else:
        answers[f"{SITE}/"] = dc.Response(200, {**HSTS, **NOINDEX}, HOME)
        answers[f"{SITE}/robots.txt"] = dc.Response(200, NOINDEX, ROBOTS)
        answers[f"{SITE}/{cfg.sitemap}"] = dc.Response(404, NOINDEX)
    answers[f"{SITE}/{cfg.feed_path}"] = dc.Response(200, NOINDEX, FEED)
    answers.update({SITE + p: dc.Response(404, {}) for p in cfg.not_found})
    return answers


def run_failures(answers, cfg):
    def get(url):
        if isinstance(answers[url], Exception):
            raise answers[url]
        return answers[url]
    return dc.run(cfg, get)[1]


class DomainCheckTest(unittest.TestCase):
    """The probes with the indexing switch off."""

    def failures(self, answers):
        return run_failures(answers, OFF)

    def assertFailsOn(self, answers, url, fragment):
        found = self.failures(answers)
        self.assertTrue(any(f.startswith(url) and fragment in f for f in found), found)

    def test_config(self):
        self.assertEqual(SITE, "https://pedsletter.com.br")
        self.assertIn("http://pedsletter.com.br", CFG.redirect_from)
        self.assertIn("https://www.pedsletter.com.br", CFG.redirect_from)
        self.assertIn("https://pedsletter.pages.dev", CFG.redirect_from)
        self.assertIn("?", CFG.probe_path)

    def test_all_good_passes(self):
        self.assertEqual(self.failures(good()), [])

    def test_every_probe_runs(self):
        done, _ = dc.run(OFF, good().__getitem__)
        self.assertEqual(len(done), len(CFG.redirect_from) + 4 + len(CFG.not_found))

    def test_redirect_302_fails(self):
        a, url = good(), "https://pedsletter.pages.dev" + CFG.probe_path
        a[url] = dc.Response(302, {"location": WANT})
        self.assertFailsOn(a, url, "expected 301")

    def test_redirect_to_http_fails(self):
        a, url = good(), "http://www.pedsletter.com.br" + CFG.probe_path
        a[url] = dc.Response(301, {"location": WANT.replace("https://", "http://")})
        self.assertFailsOn(a, url, "Location")

    def test_redirect_to_www_fails(self):
        a, url = good(), "http://pedsletter.com.br" + CFG.probe_path
        a[url] = dc.Response(301, {"location": WANT.replace("://", "://www.")})
        self.assertFailsOn(a, url, "Location")

    def test_redirect_to_same_host_https_fails(self):
        a, url = good(), "http://www.pedsletter.com.br" + CFG.probe_path
        a[url] = dc.Response(301, {"location": "https://www.pedsletter.com.br" + CFG.probe_path})
        self.assertFailsOn(a, url, "Location")

    def test_redirect_drops_path_fails(self):
        a, url = good(), "https://pedsletter.pages.dev" + CFG.probe_path
        a[url] = dc.Response(301, {"location": f"{SITE}/"})
        self.assertFailsOn(a, url, "Location")

    def test_redirect_drops_query_fails(self):
        a, url = good(), "https://www.pedsletter.com.br" + CFG.probe_path
        a[url] = dc.Response(301, {"location": WANT.split("?")[0]})
        self.assertFailsOn(a, url, "Location")

    def test_no_redirect_fails(self):
        a, url = good(), "https://pedsletter.pages.dev" + CFG.probe_path
        a[url] = dc.Response(200, NOINDEX, HOME)
        self.assertFailsOn(a, url, "expected 301")

    def test_home_without_hsts_fails(self):
        a = good()
        a[f"{SITE}/"] = dc.Response(200, NOINDEX, HOME)
        self.assertFailsOn(a, f"{SITE}/", "Strict-Transport-Security")

    def test_home_short_hsts_fails(self):
        a = good()
        a[f"{SITE}/"] = dc.Response(200, {"strict-transport-security": "max-age=300", **NOINDEX}, HOME)
        self.assertFailsOn(a, f"{SITE}/", "Strict-Transport-Security")

    def test_home_without_noindex_header_fails(self):
        a = good()
        a[f"{SITE}/"] = dc.Response(200, HSTS, HOME)
        self.assertFailsOn(a, f"{SITE}/", "X-Robots-Tag")

    def test_home_without_noindex_meta_fails(self):
        a = good()
        a[f"{SITE}/"] = dc.Response(200, {**HSTS, **NOINDEX}, HOME.replace("noindex, nofollow", "nofollow"))
        self.assertFailsOn(a, f"{SITE}/", "robots")

    def test_home_canonical_on_old_host_fails(self):
        a = good()
        a[f"{SITE}/"] = dc.Response(200, {**HSTS, **NOINDEX}, HOME.replace(SITE, "https://pedsletter.pages.dev"))
        self.assertFailsOn(a, f"{SITE}/", "canonical")

    def test_home_not_200_fails(self):
        a = good()
        a[f"{SITE}/"] = dc.Response(522, {})
        self.assertFailsOn(a, f"{SITE}/", "expected 200")

    def test_certificate_error_fails(self):
        a = good()
        a[f"{SITE}/"] = dc.urllib.error.URLError("CERTIFICATE_VERIFY_FAILED")
        self.assertFailsOn(a, f"{SITE}/", "cannot fetch")

    def test_dns_error_fails(self):
        a, url = good(), "http://www.pedsletter.com.br" + CFG.probe_path
        a[url] = OSError("Name or service not known")
        self.assertFailsOn(a, url, "cannot fetch")

    def test_feed_link_on_old_host_fails(self):
        a, url = good(), f"{SITE}/{CFG.feed_path}"
        a[url] = dc.Response(200, NOINDEX, FEED.replace(f"{SITE}/edicoes", "https://pedsletter.pages.dev/edicoes"))
        self.assertFailsOn(a, url, "outside")

    def test_feed_not_xml_fails(self):
        a, url = good(), f"{SITE}/{CFG.feed_path}"
        a[url] = dc.Response(200, NOINDEX, "<html>")
        self.assertFailsOn(a, url, "not XML")

    def test_sitemap_served_fails(self):
        a, url = good(), SITE + CFG.not_found[0]
        a[url] = dc.Response(200, NOINDEX, "<urlset/>")
        self.assertFailsOn(a, url, "expected 404")

    def test_own_sitemap_served_while_off_fails(self):
        a, url = good(), f"{SITE}/{CFG.sitemap}"
        a[url] = dc.Response(200, NOINDEX, SITEMAP)
        self.assertFailsOn(a, url, "expected 404 while indexing is off")

    def test_robots_sitemap_line_while_off_fails(self):
        a, url = good(), f"{SITE}/robots.txt"
        a[url] = dc.Response(200, NOINDEX, ROBOTS_ON)
        self.assertFailsOn(a, url, "Sitemap lines")


class IndexingOnTest(unittest.TestCase):
    """The probes with the switch on (PDL-86): open home, sitemap served, robots.txt points to it."""

    def failures(self, answers):
        return run_failures(answers, ON)

    def assertFailsOn(self, answers, url, fragment):
        found = self.failures(answers)
        self.assertTrue(any(f.startswith(url) and fragment in f for f in found), found)

    def test_config_is_on(self):
        self.assertTrue(CFG.indexavel)
        self.assertEqual((CFG.sitemap, CFG.robots), ("sitemap.xml", "noarchive"))
        self.assertNotIn(f"/{CFG.sitemap}", CFG.not_found)

    def test_all_good_passes(self):
        self.assertEqual(self.failures(good(ON)), [])

    def test_off_answers_fail_when_on(self):
        # Positive control: the switched-off site fails the on probes.
        found = self.failures(good(OFF))
        for fragment in ("X-Robots-Tag with noindex", "<meta name=\"robots\"> with noindex", "Sitemap lines",
                         f"/{CFG.sitemap}: status 404"):
            self.assertTrue(any(fragment in f for f in found), (fragment, found))

    def test_home_noindex_header_fails(self):
        a = good(ON)
        a[f"{SITE}/"] = dc.Response(200, {**HSTS, "x-robots-tag": "noindex"}, HOME_ON)
        self.assertFailsOn(a, f"{SITE}/", "X-Robots-Tag with noindex")

    def test_home_robots_none_fails(self):
        a = good(ON)
        a[f"{SITE}/"] = dc.Response(200, HSTS, HOME.replace("noindex, nofollow", "none"))
        self.assertFailsOn(a, f"{SITE}/", "with noindex")

    def test_home_without_noarchive_fails(self):
        a = good(ON)
        a[f"{SITE}/"] = dc.Response(200, HSTS, HOME.replace("noindex, nofollow", "index"))
        self.assertFailsOn(a, f"{SITE}/", f"without {CFG.robots}")

    def test_feed_without_noindex_fails(self):
        a, url = good(ON), f"{SITE}/{CFG.feed_path}"
        a[url] = dc.Response(200, {}, FEED)
        self.assertFailsOn(a, url, "no X-Robots-Tag with noindex")

    def test_robots_without_sitemap_line_fails(self):
        a, url = good(ON), f"{SITE}/robots.txt"
        a[url] = dc.Response(200, {}, ROBOTS)
        self.assertFailsOn(a, url, "Sitemap lines")

    def test_robots_disallow_fails(self):
        a, url = good(ON), f"{SITE}/robots.txt"
        a[url] = dc.Response(200, {}, ROBOTS_ON + "Disallow: /x\n")
        self.assertFailsOn(a, url, "Disallow")

    def test_sitemap_missing_fails(self):
        a, url = good(ON), f"{SITE}/{CFG.sitemap}"
        a[url] = dc.Response(404, {})
        self.assertFailsOn(a, url, "expected 200")

    def test_sitemap_without_home_fails(self):
        a, url = good(ON), f"{SITE}/{CFG.sitemap}"
        a[url] = dc.Response(200, {}, SITEMAP.replace(f"<url><loc>{SITE}/</loc></url>", ""))
        self.assertFailsOn(a, url, "does not list")

    def test_sitemap_wrong_root_fails(self):
        a, url = good(ON), f"{SITE}/{CFG.sitemap}"
        a[url] = dc.Response(200, {}, "<urlset><url><loc>x</loc></url></urlset>")
        self.assertFailsOn(a, url, "urlset")

    def test_sitemap_doctype_fails(self):
        a, url = good(ON), f"{SITE}/{CFG.sitemap}"
        a[url] = dc.Response(200, {}, '<!DOCTYPE x [<!ENTITY a "b">]>' + SITEMAP)
        self.assertFailsOn(a, url, "DOCTYPE")


if __name__ == "__main__":
    unittest.main()
