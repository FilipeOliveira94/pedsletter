"""Unit tests for the F2-11 collector. No network: every response is synthetic or
recorded (tests/fixtures/pubmed/, see tests/record_pubmed.py).

Run: make test
"""

import contextlib
import datetime as dt
import io
import json
import sys
import tempfile
import unittest
import urllib.parse
from pathlib import Path
from xml.etree.ElementTree import ParseError

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
sys.path.insert(0, str(ROOT / "scripts"))

import collect  # noqa: E402
import validate_posts as vp  # noqa: E402

SOURCES = vp.load_config(vp.SOURCES_CONFIG)
CONFIG = dict(collect.load_config(), requestIntervalSeconds=0)
TODAY = dt.date(2026, 11, 27)
RECORDED = ROOT / "tests/fixtures/pubmed"

PEDS = {"name": "Jornal Pediátrico", "ta": "J Ped", "general": False}
GENERAL = {"name": "Revista Geral", "ta": "Rev Ger", "general": True}


def record(pmid, title="Synthetic title", doi=None, abstract="Synthetic abstract.", entrez=(2026, 11, 20),
           authors=""):
    doi_xml = f'<ArticleId IdType="doi">{doi}</ArticleId>' if doi else ""
    abs_xml = f"<Abstract><AbstractText>{abstract}</AbstractText></Abstract>" if abstract else ""
    y, m, d = entrez
    return (
        f"<PubmedArticle><MedlineCitation><PMID>{pmid}</PMID><Article>"
        f"<ArticleTitle>{title}</ArticleTitle>{abs_xml}{authors}</Article></MedlineCitation>"
        f'<PubmedData><History><PubMedPubDate PubStatus="entrez"><Year>{y}</Year><Month>{m}</Month>'
        f"<Day>{d}</Day></PubMedPubDate></History><ArticleIdList>"
        f'<ArticleId IdType="pubmed">{pmid}</ArticleId>{doi_xml}</ArticleIdList></PubmedData></PubmedArticle>'
    )


class FakePubMed:
    """Answers esearch from {(ta, janela): [pmid, ...]} and efetch from {pmid: record xml}."""

    def __init__(self, ids, records, fail=()):
        self.ids, self.records, self.fail, self.urls = ids, records, set(fail), []

    def __call__(self, url):
        self.urls.append(url)
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
        if url.split("?")[0].endswith("esearch.fcgi"):
            ta = q["term"][0].split('"')[1]
            if ta in self.fail:
                raise collect.FetchError("HTTP 500")
            janela = "30d" if q["maxdate"][0] == TODAY.strftime("%Y/%m/%d") else "90d"
            ids = self.ids.get((ta, janela), [])
            retmax = int(q["retmax"][0])
            return json.dumps({"esearchresult": {"count": str(len(ids)), "idlist": ids[:retmax]}}).encode()
        pmids = q["id"][0].split(",")
        body = "".join(self.records[p] for p in pmids if p in self.records)
        return f'<?xml version="1.0"?><PubmedArticleSet>{body}</PubmedArticleSet>'.encode()


def run(fake, journals=(PEDS,), used=frozenset(), config=CONFIG):
    sources = dict(SOURCES, tier1=dict(SOURCES["tier1"], journals=list(journals)))
    return collect.collect(TODAY, sources, config, set(used), fake)


class UsedNeverComeBack(unittest.TestCase):
    """F2-11: a URL, DOI or PMID already in an edition is not sent to the model."""

    def setUp(self):
        self.records = {
            "1": record("1", doi="10.1000/A"),
            "2": record("2"),
            "3": record("3", doi="10.1000/c"),
            "4": record("4", doi="10.1000/d"),
        }
        self.fake = FakePubMed({("J Ped", "30d"): ["1", "2", "3", "4"]}, self.records)

    def pmids(self, cands):
        return [c["pmid"] for c in cands]

    def test_used_doi_url_is_dropped_case_insensitively(self):
        used = vp.url_keys("https://doi.org/10.1000/a")
        cands, log = run(self.fake, used=used)
        self.assertNotIn("1", self.pmids(cands))
        self.assertEqual(log[0]["droppedUsed"], 1)

    def test_used_pubmed_url_matches_the_candidate_pmid(self):
        cands, _ = run(self.fake, used=vp.url_keys("https://pubmed.ncbi.nlm.nih.gov/3/"))
        self.assertNotIn("3", self.pmids(cands))

    def test_used_folder_with_published_and_withdrawn_editions(self):
        with tempfile.TemporaryDirectory() as d:
            for day, status, url in ((1, "publicado", "https://pubmed.ncbi.nlm.nih.gov/2/"),
                                     (3, "retirado", "https://doi.org/10.1000/d")):
                fm = {"data": dt.date(2026, 11, day), "status": status, "artigos": [{"url": url}]}
                import yaml
                (Path(d) / f"2026-11-0{day}-resumo.md").write_text(f"---\n{yaml.safe_dump(fm)}---\n", encoding="utf-8")
            used = collect.used_keys(Path(d))
        cands, _ = run(self.fake, used=used)
        self.assertEqual(self.pmids(cands), ["1", "3"])

    def test_dedup_happens_before_the_cap(self):
        # Cap 3 for a pediatric journal in 30d: with 1 used, the three others still come.
        cands, log = run(self.fake, used=vp.url_keys("https://doi.org/10.1000/a"))
        self.assertEqual(self.pmids(cands), ["2", "3", "4"])
        self.assertEqual(log[0]["kept"], {"30d": 3, "90d": 0})


class SeenInTheRun(unittest.TestCase):
    def test_same_pmid_in_both_windows_comes_once(self):
        fake = FakePubMed({("J Ped", "30d"): ["1"], ("J Ped", "90d"): ["1"]}, {"1": record("1")})
        cands, log = run(fake)
        self.assertEqual([c["pmid"] for c in cands], ["1"])
        self.assertEqual(cands[0]["janela"], "30d")

    def test_same_doi_from_two_journals_comes_once(self):
        fake = FakePubMed({("J Ped", "30d"): ["1"], ("Rev Ger", "30d"): ["9"]},
                          {"1": record("1", doi="10.1000/X"), "9": record("9", doi="10.1000/x")})
        cands, log = run(fake, journals=(PEDS, GENERAL))
        self.assertEqual([c["pmid"] for c in cands], ["1"])
        self.assertEqual(log[1]["droppedSeen"], 1)


class Candidates(unittest.TestCase):
    def test_fields(self):
        fake = FakePubMed({("J Ped", "30d"): ["1", "2"]},
                          {"1": record("1", doi="10.1000/a", title="T &amp; U"), "2": record("2")})
        cands, _ = run(fake)
        # The F0-08 candidate shape, which F2-12 starts from; the abstract is the accessible text.
        self.assertEqual(cands[0], {
            "pmid": "1", "doi": "10.1000/a", "url": "https://doi.org/10.1000/a", "title": "T & U",
            "date": "2026-11-20", "journal": "Jornal Pediátrico", "janela": "30d",
            "abstract": "Synthetic abstract.", "autoresBrasil": False,
        })
        self.assertEqual(cands[1]["url"], "https://pubmed.ncbi.nlm.nih.gov/2/")
        self.assertEqual(cands[1]["doi"], "")

    def test_every_url_passes_the_f2_01_check(self):
        fake = FakePubMed({("J Ped", "30d"): ["1", "2"]},
                          {"1": record("1", doi="10.1000/a b\\c"), "2": record("2", doi="10.1000/ok")})
        cands, _ = run(fake)
        for c in cands:
            self.assertIsNone(vp.check_url(c["url"], SOURCES), c["url"])
        self.assertEqual(cands[0]["url"], "https://pubmed.ncbi.nlm.nih.gov/1/")

    def test_record_without_abstract_title_or_date_is_skipped(self):
        fake = FakePubMed({("J Ped", "30d"): ["1", "2", "3", "4"]},
                          {"1": record("1", abstract=""), "2": record("2", title=""),
                           "3": record("3", entrez=(2026, 13, 1)), "4": record("4")})
        cands, _ = run(fake)
        self.assertEqual([c["pmid"] for c in cands], ["4"])

    def test_general_journal_gets_the_pediatric_filter(self):
        fake = FakePubMed({}, {})
        run(fake, journals=(PEDS, GENERAL))
        terms = [urllib.parse.parse_qs(urllib.parse.urlsplit(u).query)["term"][0] for u in fake.urls]
        self.assertNotIn('"child"[MeSH]', terms[0])
        self.assertIn('"child"[MeSH]', terms[-1])

    def test_windows_are_explicit_dates_and_no_email_is_sent(self):
        fake = FakePubMed({}, {})
        run(fake)
        queries = [urllib.parse.parse_qs(urllib.parse.urlsplit(u).query) for u in fake.urls]
        self.assertEqual([(q["mindate"][0], q["maxdate"][0]) for q in queries],
                         [("2026/10/28", "2026/11/27"), ("2026/08/29", "2026/10/27")])
        for q in queries:
            self.assertNotIn("email", q)
            self.assertNotIn("reldate", q)

    def test_round_robin_and_candidate_cap(self):
        out = collect.round_robin([[1, 2, 3], [4], [5, 6]], 4)
        self.assertEqual(out, [1, 4, 5, 2])


def authors(*places: tuple[str, ...]) -> str:
    """An author list with one author per argument, each with these affiliations. No person's name: none is read."""
    return "<AuthorList>" + "".join(
        "<Author>" + "".join(f"<AffiliationInfo><Affiliation>{p}</Affiliation></AffiliationInfo>" for p in ps) + "</Author>"
        for ps in places) + "</AuthorList>"


class AuthorsInBrazil(unittest.TestCase):
    """PDL-154: whether most of the authors with an affiliation have one in Brazil, and nothing else about them."""

    HERE = "Instituto Inventado Um, Cidade Fictícia, Brazil. contato@inventado.example"
    THERE = "Invented Institute Two, Fictional City, Portugal."

    def flag(self, author_list):
        cands, _ = run(FakePubMed({("J Ped", "30d"): ["1"]}, {"1": record("1", authors=author_list)}))
        self.assertEqual(len(cands), 1)
        return cands[0]["autoresBrasil"]

    def test_the_majority_decides(self):
        here, there = (self.HERE,), (self.THERE,)
        for name, author_list, expected in (
            ("all", authors(here, here), True),
            ("most", authors(here, here, there), True),
            ("exactly half", authors(here, there), False),
            ("few", authors(here, there, there, there, there), False),
            ("none", authors(there, there), False),
            ("no affiliation", authors((), ()), False),
            ("an empty affiliation", authors(("",), (" ",)), False),
            ("no author list", "", False),
            ("authors with no affiliation do not count", authors(here, (), ()), True),
            ("Portuguese spelling", authors(("Instituto Inventado, Brasil.",)), True),
            ("capitals", authors(("INSTITUTO INVENTADO, BRAZIL",)), True),
            ("two countries", authors((self.THERE, self.HERE), here, there), True),
            ("two affiliations in Brazil are one author", authors((self.HERE, self.HERE), there), False),
            ("inside another word", authors(("Brazilwood Institute, Fictional City, Portugal.",)), False),
            ("markup inside the text", authors(("Instituto Inventado, <i>Brazil</i>.",)), True),
        ):
            with self.subTest(name):
                self.assertIs(self.flag(author_list), expected)

    def test_no_affiliation_text_is_kept_or_logged(self):
        fake = FakePubMed({("J Ped", "30d"): ["1"]}, {"1": record("1", authors=authors((self.HERE,), (self.THERE,)))})
        sources = dict(SOURCES, tier1=dict(SOURCES["tier1"], journals=[PEDS]))
        with tempfile.TemporaryDirectory() as d:
            out, buf = Path(d) / "c.json", io.StringIO()
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                code = collect.main(["--today", TODAY.isoformat(), "--out", str(out), "--posts", d],
                                    fetch=fake, sources=sources, config=CONFIG)
            self.assertEqual(code, 0)
            written = out.read_text(encoding="utf-8")
        self.assertEqual(set(json.loads(written)["candidates"][0]),
                         {"pmid", "doi", "url", "title", "date", "journal", "janela", "abstract", "autoresBrasil"})
        for word in ("Invent", "Fict", "Portugal", "Brazil", "@", "contato"):
            self.assertNotIn(word, written + buf.getvalue())


class Failures(unittest.TestCase):
    def test_failing_journal_is_logged_and_skipped(self):
        fake = FakePubMed({("Rev Ger", "30d"): ["9"]}, {"9": record("9")}, fail={"J Ped"})
        cands, log = run(fake, journals=(PEDS, GENERAL))
        self.assertEqual([c["pmid"] for c in cands], ["9"])
        self.assertEqual(log[0]["error"], "FetchError: HTTP 500")

    def test_every_journal_failing_exits_1(self):
        fake = FakePubMed({}, {}, fail={"J Ped", "Rev Ger"})
        sources = dict(SOURCES, tier1=dict(SOURCES["tier1"], journals=[PEDS, GENERAL]))
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "candidates.json"
            err = io.StringIO()
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                code = collect.main(["--today", "2026-11-27", "--out", str(out), "--posts", d],
                                    fetch=fake, sources=sources, config=CONFIG)
        self.assertEqual(code, 1)
        self.assertIn("every journal failed", err.getvalue())

    def test_entity_bomb_is_refused(self):
        bomb = ('<?xml version="1.0"?><!DOCTYPE l [<!ENTITY a "aaaaaaaaaa">'
                + "".join(f'<!ENTITY {chr(98 + i)} "' + f"&{chr(97 + i)};" * 10 + '">' for i in range(8))
                + "]><PubmedArticleSet>&i;</PubmedArticleSet>")
        with self.assertRaises(ParseError):
            collect.parse_pubmed(bomb.encode(), "X", SOURCES)

    def test_external_entity_is_not_read(self):
        xml = ('<?xml version="1.0"?><!DOCTYPE r [<!ENTITY x SYSTEM "file:///etc/hostname">]>'
               "<PubmedArticleSet>&x;</PubmedArticleSet>")
        with self.assertRaises(ParseError):
            collect.parse_pubmed(xml.encode(), "X", SOURCES)

    def test_esearch_error_is_a_journal_failure(self):
        def fetch(url):
            return b'{"esearchresult": {"ERROR": "bad term"}}'
        _, log = run(fetch)
        self.assertIn("error", log[0])

    def test_efetch_error_body_is_a_journal_failure(self):
        fake = FakePubMed({("J Ped", "30d"): ["1"]}, {})
        fake_efetch = fake.__call__

        def fetch(url):
            if "efetch" in url:
                return b"<eFetchResult><ERROR>Too many requests</ERROR></eFetchResult>"
            return fake_efetch(url)
        _, log = run(fetch)
        self.assertIn("not a PubmedArticleSet", log[0]["error"])

    def test_efetch_with_none_of_the_records_is_a_journal_failure(self):
        _, log = run(FakePubMed({("J Ped", "30d"): ["1"]}, {}))
        self.assertIn("none of the requested records", log[0]["error"])

    def test_pmid_with_a_trailing_newline_is_refused(self):
        def fetch(url):
            return b'{"esearchresult": {"count": "1", "idlist": ["12\\n"]}}'
        _, log = run(fetch)
        self.assertIn("invalid ID list", log[0]["error"])

    def test_unreadable_edition_stops_the_run(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "2026-11-01-resumo.md").write_text("---\ntitulo: [\n---\n", encoding="utf-8")
            err = io.StringIO()
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                code = collect.main(["--out", str(Path(d) / "c.json"), "--posts", d],
                                    fetch=FakePubMed({}, {}), config=CONFIG)
        self.assertEqual(code, 1)
        self.assertIn("not valid YAML", err.getvalue())

    def test_non_numeric_ids_are_refused(self):
        def fetch(url):
            return b'{"esearchresult": {"count": "1", "idlist": ["1,2"]}}'
        _, log = run(fetch)
        self.assertIn("error", log[0])


class RecordedWindows(unittest.TestCase):
    """The F0-08 run 3 windows (run date 2026-11-27), recorded from PubMed."""

    @classmethod
    def setUpClass(cls):
        cls.index = json.loads((RECORDED / "index.json").read_text(encoding="utf-8"))

    def fetch(self, url):
        name = self.index["responses"].get(url)
        if name is None:
            raise AssertionError(f"no recorded response for {url}; re-record with tests/record_pubmed.py")
        return (RECORDED / name).read_bytes()

    def test_replay_gives_the_recorded_candidates(self):
        cands, log = collect.collect(dt.date.fromisoformat(self.index["today"]), SOURCES, CONFIG, set(), self.fetch)
        self.assertEqual(len(log), len(SOURCES["tier1"]["journals"]))
        self.assertFalse([e for e in log if "error" in e])
        self.assertEqual(len(cands), self.index["candidates"])
        self.assertLessEqual(len(cands), CONFIG["maxCandidates"])
        keys = [k for c in cands for k in collect.candidate_keys(c)]
        self.assertEqual(len(keys), len(set(keys)), "a source came back twice")
        for c in cands:
            self.assertIsNone(vp.check_url(c["url"], SOURCES), c["url"])
            self.assertTrue(c["abstract"] and c["title"] and c["date"])

    def test_replay_drops_what_is_used(self):
        today = dt.date.fromisoformat(self.index["today"])
        first, _ = collect.collect(today, SOURCES, CONFIG, set(), self.fetch)
        used = vp.url_keys(first[0]["url"]) | vp.url_keys(first[1]["url"])
        again, _ = collect.collect(today, SOURCES, CONFIG, used, self.fetch)
        urls = {c["url"] for c in again}
        self.assertNotIn(first[0]["url"], urls)
        self.assertNotIn(first[1]["url"], urls)

    def test_fixtures_carry_no_author_or_affiliation(self):
        for f in RECORDED.glob("*.xml"):
            text = f.read_text(encoding="utf-8")
            for tag in ("<AuthorList", "<Author ", "<Author>", "<Affiliation", "<InvestigatorList", "<GrantList"):
                self.assertNotIn(tag, text, f.name)


class SourceCheck(unittest.TestCase):
    def test_reports_journal_counts_and_domain_status(self):
        def fetch(url):
            return b'{"esearchresult": {"count": "0", "idlist": []}}'

        statuses = {}

        def status(url):
            statuses[url] = True
            return "200"

        rows = collect.check_sources(TODAY, SOURCES, CONFIG, fetch, status)
        self.assertEqual(len(rows), len(SOURCES["tier1"]["journals"]) + len(SOURCES["tier2"]))
        self.assertIn("https://www.gov.br/saude", statuses)
        self.assertIn("https://sbp.com.br/", statuses)
        self.assertNotIn("https://www.sbp.com.br/", statuses)
        self.assertTrue(all(not r["ok"] for r in rows if r["kind"] == "journal"))  # count 0 is a problem

    def test_www_is_tried_when_the_bare_domain_does_not_answer(self):
        def fetch(url):
            return b'{"esearchresult": {"count": "5", "idlist": []}}'

        rows = collect.check_sources(TODAY, SOURCES, CONFIG, fetch,
                                     lambda url: "URLError" if url == "https://sbp.com.br/" else "200")
        sbp = [r for r in rows if "sbp.com.br" in r["source"]]
        self.assertEqual(sbp, [{"kind": "domain", "source": "https://www.sbp.com.br/", "result": "200", "ok": True}])


if __name__ == "__main__":
    unittest.main()
