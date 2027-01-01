"""PDL-176: the link check follows a page's redirects and drops one that ends at a login page.

Offline: a fake web that answers from a dict, records every URL asked and fails on one it does not know, so
"never fetched" is a fact of the record. The SBP addresses are the ones it answered with on 2026-12-22.
"""

from __future__ import annotations

import email.message
import http.client
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
sys.path.insert(0, str(ROOT / "scripts"))

import collect  # noqa: E402
import links as lk  # noqa: E402
import validate_posts as vp  # noqa: E402

SOURCES = vp.load_config(vp.SOURCES_CONFIG)
SBP = "https://www.sbp.com.br"
DOWNLOAD = f"{SBP}/?acervo_download=1&nonce=18f532099f&post_id=64192"
RENEWED = f"{SBP}/?acervo_download=1&post_id=64192&nonce=c7a8ee6fab&sbp_nonce_refresh=1"
MEMBERS = f"{SBP}/acervo/rinite-alergica-na-infancia-e-adolescencia"
LOGIN = f"{SBP}/associados/login/?redirect_to=https%3A%2F%2Fwww.sbp.com.br%2F%3Facervo_download%3D1%26post_id%3D44033"
PAGE = "https://www.who.int/news/x"
# What fda.gov answered a GitHub runner on 2026-12-25, whatever the page: a redirect to a page that is itself a 404.
FDA = "https://www.fda.gov/drugs/drug-safety-and-availability/fda-warns-about-one-product"  # not a list page (PDL-220)
FDA_BLOCK = "https://www.fda.gov/apology_objects/abuse-detection-apology.html"
FDA_NOTE = "www.fda.gov refused the script (block page, not verified)"

TO_LOGIN = "page redirects to a login page"
OFF_LIST = "page redirects outside the source list"
NO_ADDRESS = "page redirects without a valid address"
TOO_MANY = "page redirects too many times"
PASSES = (None, None)


class FakeWeb:
    """`collect.http_answer` without a network: {url: status, (status, target), or a list with one per call}."""

    def __init__(self, pages: dict):
        self.pages, self.urls = pages, []

    def __call__(self, url: str) -> tuple[str, str | None]:
        self.urls.append(url)
        if url not in self.pages:
            raise AssertionError(f"fetched {url}")
        a = self.pages[url]
        if isinstance(a, list):
            a = a.pop(0) if len(a) > 1 else a[0]
        return a if isinstance(a, tuple) else (a, None)


def no_fetch(url: str) -> bytes:
    raise AssertionError(f"fetched {url}")


class PageRedirects(unittest.TestCase):
    def page(self, url: str, pages: dict) -> tuple[tuple, list[str]]:
        web = FakeWeb(pages)
        return lk.Links(SOURCES, answer=web, fetch=no_fetch).page(url), web.urls

    def test_redirect_to_a_login_page_drops_and_the_login_is_not_fetched(self):
        slash = MEMBERS + "/"
        account = "https://www.aap.org/en/my-account/"
        for name, url, pages in (
                ("document", DOWNLOAD, {DOWNLOAD: ("302", LOGIN)}),
                ("after the final slash", MEMBERS, {MEMBERS: ("301", slash), slash: ("302", LOGIN)}),
                ("after the renewed link", DOWNLOAD, {DOWNLOAD: ("302", RENEWED), RENEWED: ("302", LOGIN)}),
                ("another source", account, {account: ("302", account + "login/")}),
                ("another host", PAGE, {PAGE: ("302", "https://sso.example/login?next=x")})):
            with self.subTest(name):
                got, asked = self.page(url, pages)
                self.assertEqual(got, (TO_LOGIN, None))  # the exact reason: the check, no URL
                self.assertEqual(asked, list(pages))  # each hop once: no retry, and never the login

    def test_every_login_name_in_every_form_drops(self):
        names = lk.Links(SOURCES, answer=FakeWeb({}), fetch=no_fetch).cfg["loginSegments"]
        self.assertIn("login", names)
        forms = {"plain": "/{}", "final slash": "/{}/", "inside": "/a/{}/b", "extension": "/a/{}.aspx",
                 "session": "/{};jsessionid=1", "query": "/{}?next=/x"}
        for n in names:
            for form, path in forms.items():
                for spelling in (n, n.upper(), f"%{ord(n[0]):02x}{n[1:]}"):
                    with self.subTest(form, spelling=spelling):
                        got, asked = self.page(PAGE, {PAGE: ("302", "https://www.who.int" + path.format(spelling))})
                        self.assertEqual((got, asked), ((TO_LOGIN, None), [PAGE]))

    def test_the_word_login_elsewhere_in_the_address_passes(self):
        for path in ("/noticias/login-unico-gov-br/", "/sinais-de-blogin/", "/loginova", "/x?redirect_to=/login/",
                     "/x?login=1", "/x/"):
            with self.subTest(path):
                target = "https://www.who.int" + path
                got, asked = self.page(PAGE, {PAGE: ("302", target), target: "200"})
                self.assertEqual((got, asked), (PASSES, [PAGE, target]))

    def test_sbp_redirects_to_the_document_pass(self):
        slash = f"{SBP}/consensos-e-diretrizes/"
        for name, url, target in (("renewed link", DOWNLOAD, RENEWED), ("final slash", slash[:-1], slash)):
            with self.subTest(name):
                got, asked = self.page(url, {url: ("302", target), target: "200"})
                self.assertEqual((got, asked), (PASSES, [url, target]))  # followed, not only accepted

    def test_target_off_the_source_list_is_never_fetched(self):
        targets = ("https://evil.example/x", "https://www.who.int.evil.example/x", "https://evil-who.int/x",
                   "https://sbp.com.br.evil.example/", "https://127.0.0.1/x", "https://[::1]/x", "https://localhost/x",
                   "http://www.who.int/news/x", "https://www.who.int:8443/x", "https://user@www.who.int/x",
                   "https://www.who.int@evil.example/x", "https://www.who.int\\@evil.example/x",
                   "https://www.who.int/a/../b", "https://www.who.int/a/%2e%2e/b", "https://www.who.int:bad/x",
                   "https://www.gov.br/saude/../fazenda", "https://www.gov.br/fazenda/x", "https://gov.br/saude/x",
                   "file:///etc/passwd", "data:text/html,x", "javascript:alert(1)", "ftp://www.who.int/x")
        second = "https://www.who.int/news/x/"
        for t in targets:
            with self.subTest(t):
                self.assertEqual(self.page(PAGE, {PAGE: ("302", t)}), ((OFF_LIST, None), [PAGE]))
                self.assertEqual(self.page(PAGE, {PAGE: ("301", second), second: ("302", t)}),
                                 ((OFF_LIST, None), [PAGE, second]))

    def test_redirect_without_a_valid_address_drops(self):
        self.assertEqual(self.page(PAGE, {PAGE: ("302", None)}), ((NO_ADDRESS, None), [PAGE]))

    def test_loop_and_long_chain_stop_at_the_limit(self):
        limit = lk.Links(SOURCES, answer=FakeWeb({}), fetch=no_fetch).cfg["maxRedirects"]
        self.assertEqual(self.page(PAGE, {PAGE: ("302", PAGE)}), ((TOO_MANY, None), [PAGE] * (limit + 1)))
        hops = [f"{PAGE}/{'a' * n}" for n in range(1, limit + 3)]
        chain = {a: ("302", b) for a, b in zip(hops, hops[1:])}
        self.assertEqual(self.page(hops[0], chain)[0], (TOO_MANY, None))  # limit + 1 redirects
        chain[hops[-2]] = "200"
        self.assertEqual(self.page(hops[0], chain), (PASSES, hops[:-1]))  # exactly the limit

    def test_last_page_is_judged_like_any_page_and_retried_from_the_start(self):
        target = PAGE + "/"
        for status in ("404", "403", "500", "TimeoutError", "URLError"):
            with self.subTest(status):
                got, asked = self.page(PAGE, {PAGE: ("301", target), target: status})
                self.assertEqual((got, asked), ((f"page answered {status}", None), [PAGE, target] * 2))
        got, asked = self.page(PAGE, {PAGE: ("301", target), target: ["URLError", "200"]})
        self.assertEqual((got, asked), (PASSES, [PAGE, target] * 2))

    def test_refusal_counts_for_the_host_that_answers(self):
        cdc, who = "https://www.cdc.gov/x", "https://www.who.int/x"
        (why, note), asked = self.page(who, {who: ("302", cdc), cdc: "403"})
        self.assertEqual((why, asked), (None, [who, cdc]))
        self.assertEqual(note, "www.cdc.gov refused the script (403)")
        self.assertEqual(self.page(cdc, {cdc: ("302", who), who: "403"})[0], ("page answered 403", None))


class RefusalPage(unittest.TestCase):
    """PDL-219: fda.gov sends a GitHub runner to its block page, which answers 404 and read as a dead link."""

    page = PageRedirects.page

    def test_recorded_refusal_passes_named_and_the_block_page_is_not_fetched(self):
        self.assertEqual(self.page(FDA, {FDA: ("302", FDA_BLOCK)}), ((None, FDA_NOTE), [FDA]))

    def test_refusal_after_a_redirect_or_a_failed_try_counts(self):
        self.assertEqual(self.page(PAGE, {PAGE: ("301", FDA), FDA: ("302", FDA_BLOCK)}),
                         ((None, FDA_NOTE), [PAGE, FDA]))
        self.assertEqual(self.page(FDA, {FDA: ["URLError", ("302", FDA_BLOCK)]}), ((None, FDA_NOTE), [FDA, FDA]))

    def test_fda_own_404_drops_after_one_retry(self):
        self.assertEqual(self.page(FDA, {FDA: "404"}), (("page answered 404", None), [FDA, FDA]))
        self.assertEqual(self.page(FDA, {FDA: ["404", "200"]}), (PASSES, [FDA, FDA]))
        self.assertEqual(self.page(FDA, {FDA: ["404", ("302", FDA_BLOCK)]}),
                         (("page answered 404", None), [FDA, FDA]))  # blocked on the retry

    def test_block_page_as_the_item_drops(self):
        self.assertEqual(self.page(FDA_BLOCK, {FDA_BLOCK: "404"})[0], ("page answered 404", None))

    def test_another_host_sending_to_the_block_page_drops(self):
        for url in (PAGE, "https://www.cdc.gov/x", "https://fda.gov/x", "https://www.accessdata.fda.gov/x"):
            with self.subTest(url):
                self.assertEqual(self.page(url, {url: ("302", FDA_BLOCK), FDA_BLOCK: "404"}),
                                 (("page answered 404", None), [url, FDA_BLOCK] * 2))

    def test_any_other_target_from_fda_is_judged_as_before(self):
        followed = [FDA_BLOCK + "?x=1", FDA_BLOCK + "/", FDA_BLOCK.replace("www.", ""),
                    FDA_BLOCK.replace("abuse-detection-apology", "other"), FDA_BLOCK.replace("apology_objects", "x"),
                    FDA_BLOCK.replace("www.fda.gov", "www.who.int")]
        for target in followed:
            with self.subTest(target):
                self.assertEqual(self.page(FDA, {FDA: ("302", target), target: "404"}),
                                 (("page answered 404", None), [FDA, target] * 2))
        for target in (FDA_BLOCK.replace("https", "http"), FDA_BLOCK.replace("fda.gov", "fda.gov.example"),
                       FDA_BLOCK.replace("https://", "https://user@"), FDA_BLOCK.replace(".gov/", ".gov:8443/")):
            with self.subTest(target):
                self.assertEqual(self.page(FDA, {FDA: ("302", target)}), ((OFF_LIST, None), [FDA]))

    def test_404_still_drops_on_every_host_that_refuses_scripts_and_elsewhere(self):
        hosts = lk.Links(SOURCES, answer=FakeWeb({}), fetch=no_fetch).cfg["refusesScripts"]
        self.assertTrue(hosts)
        for host in [*hosts, "www.who.int", "www.sbp.com.br"]:
            with self.subTest(host):
                url = f"https://{host}/x"
                self.assertEqual(self.page(url, {url: "404"}), (("page answered 404", None), [url, url]))

    def test_real_answer_of_the_block_becomes_the_target(self):
        headers = email.message.Message()
        headers["Location"] = FDA_BLOCK
        with mock.patch.object(collect, "_open", side_effect=urllib.error.HTTPError(FDA, 302, "x", headers, None)) as got:
            self.assertEqual(lk.Links(SOURCES, fetch=no_fetch).page(FDA), (None, FDA_NOTE))
        self.assertEqual(got.call_count, 1)


class HttpAnswer(unittest.TestCase):
    """The real function over a fake connection: what a server's Location header becomes."""

    CONFIG = collect.load_config()

    def answer(self, code: int = 302, *locations: str, url: str = PAGE) -> tuple[str, str | None]:
        headers = email.message.Message()
        for loc in locations:
            headers["Location"] = loc
        error = urllib.error.HTTPError(url, code, "x", headers, None)
        with mock.patch.object(collect, "_open", side_effect=error):
            return collect.http_answer(self.CONFIG)(url)

    def test_location_becomes_an_absolute_target(self):
        for loc, want in ((LOGIN, LOGIN), ("/a/b", "https://www.who.int/a/b"), ("b?c=1", "https://www.who.int/news/b?c=1"),
                          ("//evil.example/x", "https://evil.example/x"), ("/a#part", "https://www.who.int/a"),
                          ("  /a  ", "https://www.who.int/a"), ("/a b", "https://www.who.int/a%20b"),
                          ("/%E2%89%A534", "https://www.who.int/%E2%89%A534"),
                          ("/≥34".encode().decode("latin-1"), "https://www.who.int/%E2%89%A534")):
            with self.subTest(loc):
                self.assertEqual(self.answer(302, loc), ("302", want))

    def test_missing_or_malformed_location_is_no_target(self):
        for locs in ((), ("",), ("  ",), ("https://[bad/x",), ("//[x",)):
            with self.subTest(locs):
                self.assertEqual(self.answer(302, *locs), ("302", None))

    def test_other_answers_have_no_target(self):
        self.assertEqual(self.answer(404, LOGIN), ("404", None))
        for error, name in ((TimeoutError(), "TimeoutError"), (urllib.error.URLError("x"), "URLError"),
                            (http.client.BadStatusLine("x"), "BadStatusLine"), (ValueError("x"), "ValueError")):
            with self.subTest(name), mock.patch.object(collect, "_open", side_effect=error):
                self.assertEqual(collect.http_answer(self.CONFIG)(PAGE), (name, None))

    def test_the_opener_hands_back_every_redirect_unread(self):
        # urllib's own handler parses the Location first and raises on a malformed one.
        for code in (301, 302, 303, 307, 308):
            for loc in ("https://[bad/x", "file:///etc/passwd", "https://evil.example/x"):
                with self.subTest(code=code, loc=loc):
                    headers = email.message.Message()
                    headers["Location"] = loc
                    handler = collect._NoRedirect()
                    self.assertIsNone(getattr(handler, f"http_error_{code}")(None, None, code, "x", headers))

    def test_source_check_still_names_the_target_host_only(self):
        headers = email.message.Message()
        headers["Location"] = LOGIN
        with mock.patch.object(collect, "_open", side_effect=urllib.error.HTTPError(PAGE, 302, "x", headers, None)):
            self.assertEqual(collect.http_status(self.CONFIG)(PAGE), "302 to www.sbp.com.br")


if __name__ == "__main__":
    unittest.main()
