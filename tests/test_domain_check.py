"""Unit tests for the live domain check (PDL-81, scripts/domain_check.py). No network:
each test answers the probes from a dict of recorded responses.

Run: make test
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import domain_check as dc  # noqa: E402

CFG = dc.load_config()
SITE = CFG.site_url
WANT = SITE + CFG.probe_path
HSTS = {"strict-transport-security": "max-age=31536000; includeSubDomains"}
NOINDEX = {"x-robots-tag": "noindex, nofollow"}
HOME = (f'<!doctype html><html><head><meta name="robots" content="noindex, nofollow">'
        f'<link rel="canonical" href="{SITE}/"></head><body>x</body></html>')
FEED = (f'<?xml version="1.0"?><rss version="2.0"><channel><link>{SITE}/</link>'
        f"<item><link>{SITE}/edicoes/e1/</link></item></channel></rss>")


def good():
    answers = {o + CFG.probe_path: dc.Response(301, {"location": WANT}) for o in CFG.redirect_from}
    answers[f"{SITE}/"] = dc.Response(200, {**HSTS, **NOINDEX}, HOME)
    answers[f"{SITE}/{CFG.feed_path}"] = dc.Response(200, NOINDEX, FEED)
    answers.update({SITE + p: dc.Response(404, {}) for p in CFG.not_found})
    return answers


class DomainCheckTest(unittest.TestCase):
    def failures(self, answers):
        def get(url):
            if isinstance(answers[url], Exception):
                raise answers[url]
            return answers[url]
        return dc.run(CFG, get)[1]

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
        done, _ = dc.run(CFG, good().__getitem__)
        self.assertEqual(len(done), len(CFG.redirect_from) + 2 + len(CFG.not_found))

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


if __name__ == "__main__":
    unittest.main()
