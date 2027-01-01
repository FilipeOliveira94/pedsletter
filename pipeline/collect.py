"""Tier 1 collection and deduplication (F2-11), from the F0-08 trial collector.

For each ADR-001 journal (`src/config/sources.json`, `tier1.journals`), PubMed
E-utilities give the newest records of each slot window in
`src/config/collection.json` (the last 30 days, and 31 to 90 days ago, by Entrez
date). Each candidate carries `pmid`, `doi` (empty when there is none), `url`
(doi.org, else the PubMed page; always one that `validate_posts.check_url`
allows), `title`, `date` (Entrez date), `journal` (the ADR-001 name), `janela`,
`abstract`, the accessible text, and `autoresBrasil`, whether most of its authors have
an affiliation in Brazil (PDL-154). The affiliations are read in memory for that count
only: no author, institution or address is kept, logged or sent to the model.

Deduplication, before each journal's cap so a dropped record frees its place:
- a URL, DOI or PMID already seen in this run does not come back;
- a URL, DOI or PMID used by any edition in `src/content/posts/`, published or
  withdrawn, is not sent to the model (`validate_posts.url_keys`).
A candidate the model saw in an earlier run but did not place may come back.

Fetched text is data: the collector copies it into JSON strings and never acts
on it. A failing journal is logged and skipped whole (a window that fails drops the
journal's other window too, so a partial journal never looks complete); when
every journal fails, the run exits 1, so an outage does not look like a quiet
week. An edition that cannot be read also exits 1.

Usage (from the repository root, after make install):
  .venv/bin/python pipeline/collect.py [--today YYYY-MM-DD] [--out FILE]
  .venv/bin/python pipeline/collect.py --check-sources
"""

from __future__ import annotations

import argparse
import datetime as dt
import http.client
import json
import re
import string
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import validate_posts as vp  # noqa: E402

COLLECTION_CONFIG = ROOT / "src/config/collection.json"
DEFAULT_OUT = ROOT / "pipeline/out/candidates.json"

PMID = re.compile(r"[1-9]\d{0,9}")  # always used with fullmatch
# A DOI as PubMed gives it; only one made of the usual characters becomes a doi.org link.
DOI = re.compile(r"^10\.\d{4,9}/\S+$")
DOI_IN_URL = re.compile(r"^10\.\d{4,9}/[A-Za-z0-9._;()/:+-]+$")
IN_BRAZIL = re.compile(r"\bbra[sz]il\b", re.IGNORECASE)  # the country in an affiliation

Fetch = Callable[[str], bytes]


class FetchError(RuntimeError):
    pass


def load_config(path: Path = COLLECTION_CONFIG) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- network


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Every redirect comes back as an HTTPError, before urllib reads its Location."""

    def http_error_302(self, req, fp, code, msg, headers):
        return None

    http_error_301 = http_error_303 = http_error_307 = http_error_308 = http_error_302


_OPENER = urllib.request.build_opener(_NoRedirect)


def _open(url: str, config: dict):
    if not url.startswith("https://"):
        raise FetchError("refused a non-https URL")
    req = urllib.request.Request(url, headers={"User-Agent": config["userAgent"]})
    return _OPENER.open(req, timeout=config["timeoutSeconds"])


def http_fetch(config: dict) -> Fetch:
    """GET over https, no redirects, a size cap and at most one request per interval."""
    last = [0.0]

    def fetch(url: str) -> bytes:
        wait = last[0] + config["requestIntervalSeconds"] - time.monotonic()
        if wait > 0:
            time.sleep(wait)  # NCBI: at most 3 requests a second without an API key
        try:
            with _open(url, config) as r:
                if r.status != 200:
                    raise FetchError(f"HTTP {r.status}")
                body = r.read(config["maxResponseBytes"] + 1)
        except urllib.error.HTTPError as e:
            raise FetchError(f"HTTP {e.code}") from None
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise FetchError(type(e).__name__) from None
        finally:
            last[0] = time.monotonic()
        if len(body) > config["maxResponseBytes"]:
            raise FetchError("response over maxResponseBytes")
        return body

    return fetch


def _redirect_target(url: str, location: str | None) -> str | None:
    """The absolute address of a redirect, without its fragment, or None when there is no valid one.
    It is untrusted: the caller checks it against the source list before any request."""
    location = urllib.parse.quote((location or "").strip(), encoding="iso-8859-1", safe=string.punctuation)
    if not location:
        return None
    try:
        return urllib.parse.urldefrag(urllib.parse.urljoin(url, location)).url
    except ValueError:
        return None


Answer = tuple[str, str | None]  # (the HTTP status or the error's name, a redirect's target)


def http_answer(config: dict) -> Callable[[str], Answer]:
    """One GET, its redirect not followed."""

    def answer(url: str) -> Answer:
        try:
            with _open(url, config) as r:
                return str(r.status), None
        except urllib.error.HTTPError as e:
            target = _redirect_target(url, e.headers.get("Location")) if 300 <= e.code < 400 else None
            e.close()
            return str(e.code), target
        except (OSError, http.client.HTTPException, ValueError, FetchError) as e:  # URLError and TimeoutError too
            return type(e).__name__, None

    return answer


def http_status(config: dict) -> Callable[[str], str]:
    """The status of a GET, a redirect shown with its target host, for check_sources."""
    answer = http_answer(config)

    def status(url: str) -> str:
        code, target = answer(url)
        if not code.startswith("3"):
            return code
        return f"{code} to {urllib.parse.urlsplit(target or '').hostname or '?'}"

    return status


# ---------------------------------------------------------------- PubMed


def pubmed_term(journal: dict, config: dict) -> str:
    term = f'"{journal["ta"]}"[ta] AND {config["query"]}'
    if journal.get("general"):
        term += f" AND {config['pediatricFilter']}"
    return term


def window_dates(today: dt.date, window: dict) -> tuple[dt.date, dt.date]:
    return today - dt.timedelta(days=window["fromDaysAgo"]), today - dt.timedelta(days=window["toDaysAgo"])


def _eutils(config: dict, name: str, params: dict) -> str:
    return f"{config['eutils']}/{name}.fcgi?{urllib.parse.urlencode(dict(params, tool=config['tool']))}"


def esearch(fetch: Fetch, config: dict, term: str, start: dt.date, end: dt.date, retmax: int) -> tuple[int, list[str]]:
    """The record count and the newest IDs (by publication date) with an Entrez date in [start, end]."""
    url = _eutils(config, "esearch", {
        "db": "pubmed", "term": term, "datetype": "edat",
        "mindate": start.strftime("%Y/%m/%d"), "maxdate": end.strftime("%Y/%m/%d"),
        "retmax": retmax, "retmode": "json", "sort": "pub_date",
    })
    result = json.loads(fetch(url)).get("esearchresult")
    if not isinstance(result, dict) or "ERROR" in result:
        raise FetchError("esearch returned an error")
    ids = result.get("idlist")
    if not isinstance(ids, list) or not all(isinstance(i, str) and PMID.fullmatch(i) for i in ids):
        raise FetchError("esearch returned an invalid ID list")
    return int(result.get("count", 0)), ids


def efetch(fetch: Fetch, config: dict, ids: list[str]) -> bytes:
    return fetch(_eutils(config, "efetch", {"db": "pubmed", "id": ",".join(ids), "retmode": "xml"}))


def _text(el) -> str:
    return " ".join("".join(el.itertext()).split()) if el is not None else ""


def _entrez_date(art) -> str:
    d = art.find("PubmedData/History/PubMedPubDate[@PubStatus='entrez']")
    if d is None:
        return ""
    try:
        return dt.date(int(_text(d.find("Year"))), int(_text(d.find("Month"))), int(_text(d.find("Day")))).isoformat()
    except ValueError:
        return ""


def _doi(art) -> str:
    for aid in art.findall("PubmedData/ArticleIdList/ArticleId"):
        if aid.get("IdType") == "doi":
            return _text(aid)
    for e in art.findall("MedlineCitation/Article/ELocationID"):
        if e.get("EIdType") == "doi":
            return _text(e)
    return ""


def _most_authors_in_brazil(art) -> bool:
    """Whether more than half of the authors with an affiliation have one in Brazil. Only the answer leaves here."""
    listed = brazil = 0
    for author in art.findall("MedlineCitation/Article/AuthorList/Author"):
        places = [_text(a) for a in author.findall("AffiliationInfo/Affiliation")]
        if any(places):
            listed += 1
            brazil += any(IN_BRAZIL.search(p) for p in places)
    return brazil * 2 > listed


def parse_pubmed(xml: bytes, journal: str, sources: dict) -> list[dict]:
    """Records with a PMID, a title, an abstract and an Entrez date.

    ElementTree reads no external entity or DTD, and expat refuses entity
    amplification, so a hostile response raises ParseError."""
    root = ET.fromstring(xml)
    if root.tag != "PubmedArticleSet":
        raise FetchError(f"efetch returned <{root.tag[:40]}>, not a PubmedArticleSet")
    if root.find("PubmedArticle") is None:  # only called with IDs; no record back is a failure, not a quiet week
        raise FetchError("efetch returned none of the requested records")
    out = []
    for art in root.iter("PubmedArticle"):
        pmid = _text(art.find("MedlineCitation/PMID"))
        title = _text(art.find("MedlineCitation/Article/ArticleTitle"))
        parts = []
        for a in art.findall("MedlineCitation/Article/Abstract/AbstractText"):
            label, text = a.get("Label"), _text(a)
            if text:
                parts.append(f"{label}: {text}" if label else text)
        date = _entrez_date(art)
        if not (PMID.fullmatch(pmid) and title and parts and date):
            continue
        doi = _doi(art)
        doi = doi if DOI.match(doi) else ""
        url = f"https://doi.org/{doi}" if DOI_IN_URL.match(doi) else ""
        if not url or vp.check_url(url, sources) is not None:
            url = f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/"
        out.append({"pmid": pmid, "journal": journal, "title": title, "date": date,
                    "doi": doi, "url": url, "abstract": " ".join(parts),
                    "autoresBrasil": _most_authors_in_brazil(art)})
    return out


# ---------------------------------------------------------------- dedup


def candidate_keys(c: dict) -> set[str]:
    keys = vp.url_keys(c["url"]) | {f"pmid:{c['pmid']}"}
    if c.get("doi"):
        keys.add(f"doi:{c['doi'].lower()}")
    return keys


class UnreadableEdition(RuntimeError):
    pass


def used_keys(folder: Path) -> set[str]:
    """Every source key of every edition in the folder, published or withdrawn.

    An edition that cannot be read stops the run: its items are unknown, so a
    withdrawn article could otherwise come back."""
    keys: set[str] = set()
    for f in sorted(folder.glob("*.md")) if folder.is_dir() else []:
        fm, problem = vp.read_frontmatter(f)
        if problem:
            raise UnreadableEdition(problem)
        keys |= vp.edition_keys(fm)
    return keys


def _drop(entry: dict, keys: set[str], used: set[str], seen: set[str]) -> bool:
    if keys & used:
        entry["droppedUsed"] += 1
        return True
    if keys & seen:
        entry["droppedSeen"] += 1
        return True
    return False


def _collect_journal(fetch, config, sources, journal, today, used, seen) -> tuple[list[dict], dict, set[str]]:
    term = pubmed_term(journal, config)
    kind = "general" if journal.get("general") else "pediatric"
    taken: set[str] = set()
    items: list[dict] = []
    entry = {"journal": journal["name"], "found": {}, "kept": {}, "droppedUsed": 0, "droppedSeen": 0}
    for window in config["windows"]:
        cap = window["perJournal"][kind]
        start, end = window_dates(today, window)
        count, ids = esearch(fetch, config, term, start, end, cap + config["fetchExtra"])
        entry["found"][window["janela"]] = count
        kept = 0
        pending = list(ids)
        while pending and kept < cap:
            # Fetch only as many records as places are left; a dropped one makes room for the next batch.
            batch, pending = pending[: cap - kept], pending[cap - kept:]
            batch = [i for i in batch if not _drop(entry, {f"pmid:{i}"}, used, seen | taken)]
            if not batch:
                continue
            records = {r["pmid"]: r for r in parse_pubmed(efetch(fetch, config, batch), journal["name"], sources)}
            for pmid in batch:
                c = records.get(pmid)
                if c is None or _drop(entry, candidate_keys(c), used, seen | taken):
                    continue
                taken |= candidate_keys(c)
                items.append(dict(c, janela=window["janela"]))
                kept += 1
        entry["kept"][window["janela"]] = kept
    return items, entry, taken


def round_robin(groups: list[list], limit: int) -> list:
    """One item per journal in turn, so a full journal cannot crowd out the others."""
    out: list = []
    for i in range(max((len(g) for g in groups), default=0)):
        for g in groups:
            if i < len(g) and len(out) < limit:
                out.append(g[i])
    return out


def collect(today: dt.date, sources: dict, config: dict, used: set[str], fetch: Fetch) -> tuple[list[dict], list[dict]]:
    """The deduplicated candidates of the slot windows, and one log entry per journal (counts only)."""
    groups, log = [], []
    seen: set[str] = set()
    for journal in sources["tier1"]["journals"]:
        try:
            items, entry, taken = _collect_journal(fetch, config, sources, journal, today, used, seen)
        except (FetchError, ET.ParseError, ValueError, KeyError, TypeError) as e:
            log.append({"journal": journal["name"], "error": f"{type(e).__name__}: {e}"})
            continue
        seen |= taken
        groups.append(items)
        log.append(entry)
    return round_robin(groups, config["maxCandidates"]), log


# ---------------------------------------------------------------- source check


def check_sources(today: dt.date, sources: dict, config: dict, fetch: Fetch, status: Callable[[str], str]) -> list[dict]:
    """Free check of the ADR-001 sources: each journal's PubMed count over the
    widest window, and the status of each tier 2 domain's page (no redirects)."""
    rows = []
    widest = max(w["fromDaysAgo"] for w in config["windows"])
    for j in sources["tier1"]["journals"]:
        try:
            count, _ = esearch(fetch, config, pubmed_term(j, config), today - dt.timedelta(days=widest), today, 0)
            rows.append({"kind": "journal", "source": j["name"], "result": f"{count} records", "ok": count > 0})
        except (FetchError, ValueError) as e:
            rows.append({"kind": "journal", "source": j["name"], "result": type(e).__name__, "ok": False})
    for t in sources["tier2"]:
        domain = t["domain"]
        if "/" in domain:
            urls = [f"https://{t['host']}/{domain.split('/', 1)[1]}"]
        else:  # a domain matches its subdomains too, so www. counts when the bare name has no server
            urls = [f"https://{domain}/", f"https://www.{domain}/"]
        for url in urls:
            result = status(url)
            if result[:1].isdigit():  # an HTTP answer, good or bad, settles it
                break
        ok = result == "200" or result.startswith(("301 ", "302 ", "303 ", "307 ", "308 "))
        rows.append({"kind": "domain", "source": url, "result": result, "ok": ok})
    return rows


# ---------------------------------------------------------------- CLI


def main(argv: list[str] | None = None, fetch: Fetch | None = None, sources: dict | None = None,
         config: dict | None = None, status: Callable[[str], str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--today", type=dt.date.fromisoformat, default=dt.date.today())
    p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    p.add_argument("--posts", type=Path, default=None, help="editions folder (default: src/config/posts.json dir)")
    p.add_argument("--check-sources", action="store_true")
    args = p.parse_args(argv)
    config = config or load_config()
    sources = sources or vp.load_config(vp.SOURCES_CONFIG)
    fetch = fetch or http_fetch(config)

    if args.check_sources:
        rows = check_sources(args.today, sources, config, fetch, status or http_status(config))
        for r in rows:
            print(f"{'ok  ' if r['ok'] else 'FAIL'} {r['kind']:7} {r['source']}: {r['result']}")
        return 0 if all(r["ok"] for r in rows) else 1

    posts = args.posts or ROOT / vp.load_config(vp.POSTS_CONFIG)["dir"]
    try:
        used = used_keys(posts)
    except UnreadableEdition as e:
        print(f"collect: {e}; fix the edition first (make validate-posts)", file=sys.stderr)
        return 1
    candidates, log = collect(args.today, sources, config, used, fetch)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps({"today": args.today.isoformat(), "candidates": candidates, "log": log},
                                   ensure_ascii=False, indent=1), encoding="utf-8")
    failed = sum(1 for e in log if "error" in e)
    print(f"collect: {len(candidates)} candidate(s) from {len(log) - failed} journal(s), "
          f"{failed} failed; written to {args.out}")
    if log and failed == len(log):
        print("collect: every journal failed", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
