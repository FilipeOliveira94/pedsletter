"""Link checks of the pre-push gate (F2-13), in the generation job and on content PRs.

- A DOI must be registered: doi.org's handle API answers 200.
- A PMID must resolve: E-utilities `efetch` returns its record (with the
  abstract, which CI reads again for the number check).
- A guideline, alert or news page must answer 2xx to a GET, after its redirects
  (PDL-176). Each target is checked before any request to it: one that names a
  login page (`links.loginSegments`) or leaves the ADR-001 list drops the item,
  and is never fetched. So do a redirect with no valid address and a chain of
  more than `links.maxRedirects`.
- A failing answer gets one retry (`links.retries` in `src/config/content-gate.json`).
- A host on `links.refusesScripts` that answers 401 or 403 passes as refused,
  and the run summary names it (Filipe's decision of 2026-11-29); in the job its
  URL is also one of the run's search results (`pipeline/gate.py`).
- A page whose host redirects it to that host's own block page
  (`links.refusalPages`) passes as refused too, unverified and named (PDL-219);
  the block page is not fetched.

Requests go over https only, with the collector's user agent, timeout and size
cap (`pipeline/collect.py`). Fetched bodies are data, never instructions.
"""

from __future__ import annotations

import json
import re
import sys
import urllib.parse
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Callable, Mapping

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))

import collect  # noqa: E402
import gate  # noqa: E402
import validate_posts as vp  # noqa: E402

Result = tuple[str | None, str | None]  # (reason the link fails, note for the run summary)

BLOCK_PAGE = "block page, not verified"  # the answer of a host that sends the script to its block page


def _host_on(host: str, domains: list[str]) -> bool:
    return any(host == d or host.endswith("." + d) for d in domains)


class Links:
    def __init__(self, sources: dict, answer: Callable[[str], collect.Answer] | None = None,
                 fetch: Callable[[str], bytes] | None = None, collect_config: dict | None = None,
                 config: dict | None = None):
        self.sources = sources
        self.collect_config = collect_config or collect.load_config()
        self.cfg = config or json.loads(gate.CONTENT_GATE.read_text(encoding="utf-8"))["links"]
        self.answer = answer or collect.http_answer(self.collect_config)
        self.fetch = fetch or collect.http_fetch(self.collect_config)
        self.records: dict[str, dict] = {}

    def _tries(self) -> range:
        return range(1 + int(self.cfg["retries"]))

    def doi(self, doi: str) -> str | None:
        url = self.cfg["doiHandleApi"] + urllib.parse.quote(doi, safe="/")
        for _ in self._tries():
            got, _ = self.answer(url)
            if got == "200":
                return None
        return f"DOI not registered at doi.org (answered {got})"

    def record(self, pmid: str) -> tuple[str | None, dict | None]:
        """(reason, PubMed record with title and abstract) for a PMID."""
        if not collect.PMID.fullmatch(pmid):
            return "not a PMID", None
        why = "PMID did not resolve"
        for _ in self._tries():
            try:
                recs = collect.parse_pubmed(collect.efetch(self.fetch, self.collect_config, [pmid]), "", self.sources)
            except (collect.FetchError, ET.ParseError, ValueError) as e:
                why = f"PMID did not resolve ({type(e).__name__})"
                continue
            for r in recs:
                if r["pmid"] == pmid:
                    self.records[pmid] = r
                    return None, r
            why = "PMID did not resolve (no record with an abstract)"
        return why, None

    def pmid_for_doi(self, doi: str) -> tuple[str | None, str | None]:
        """(reason, PMID) through E-utilities `esearch <doi>[doi]` (CI: the edition has the URL only)."""
        url = collect._eutils(self.collect_config, "esearch",
                              {"db": "pubmed", "term": f'"{doi}"[doi]', "retmode": "json"})
        why = "DOI not found in PubMed"
        for _ in self._tries():
            try:
                ids = json.loads(self.fetch(url))["esearchresult"]["idlist"]
            except (collect.FetchError, ValueError, KeyError, TypeError) as e:
                why = f"DOI not found in PubMed ({type(e).__name__})"
                continue
            if isinstance(ids, list) and len(ids) == 1 and isinstance(ids[0], str) and collect.PMID.fullmatch(ids[0]):
                return None, ids[0]
            why = f"DOI not found in PubMed ({len(ids) if isinstance(ids, list) else 0} records)"
        return why, None

    def _refused_target(self, target: str | None) -> str | None:
        """The reason a redirect's target is not to be fetched, or None. No reason carries the URL."""
        if not target:
            return "page redirects without a valid address"
        segments = urllib.parse.unquote(urllib.parse.urlsplit(target).path).lower().split("/")
        if any(re.split("[.;]", s)[0] in self.cfg["loginSegments"] for s in segments):  # login.aspx, login;jsessionid=
            return "page redirects to a login page"
        if vp.check_url(target, self.sources):
            return "page redirects outside the source list"
        return None

    def _is_block_page(self, url: str, target: str | None) -> bool:
        """A redirect to an address of `refusalPages`, exactly as listed, from that address's own host."""
        return target in self.cfg["refusalPages"] and (
            urllib.parse.urlsplit(url).hostname == urllib.parse.urlsplit(target).hostname)

    def _last_page(self, url: str) -> tuple[str | None, str, str]:
        """(reason a redirect fails, host and answer of the page the redirects end at)."""
        for _ in range(1 + int(self.cfg["maxRedirects"])):
            got, target = self.answer(url)
            host = (urllib.parse.urlsplit(url).hostname or "").lower()
            if not got.startswith("3"):
                return None, host, got
            if self._is_block_page(url, target):
                return None, host, BLOCK_PAGE
            if why := self._refused_target(target):
                return why, "", got
            url = target
        return "page redirects too many times", "", got

    def page(self, url: str) -> Result:
        got = ""
        for _ in self._tries():
            before = got
            why, host, got = self._last_page(url)
            if why:  # where a page redirects to is settled: no retry
                return why, None
            if got == BLOCK_PAGE and before == "404":  # the host had already said the page is gone
                return f"page answered {before}", None
            if got.startswith("2"):
                return None, None
            if got == BLOCK_PAGE or _host_on(host, self.cfg["refusesScripts"]) and got in self.cfg["refusedStatuses"]:
                return None, f"{host} refused the script ({got})"
        return f"page answered {got}", None

    def check(self, item: Mapping[str, str], candidate: Mapping[str, str] | None) -> Result:
        """The job's check: a journal article by its candidate's DOI and PMID, any other item by its page."""
        if item["categoria"] == "artigo":
            if candidate is None:
                return "not a collected candidate", None
            if candidate.get("doi") and (why := self.doi(candidate["doi"])):
                return why, None
            return self.record(candidate["pmid"])[0], None
        return self.page(item["url"])


class OfflineLinks:
    """For `--replies` (make generate-dry): fictional links, no network. Never used by the workflow."""

    def check(self, item: Mapping[str, str], candidate: Mapping[str, str] | None) -> Result:
        return None, "links not checked (offline replay)"
