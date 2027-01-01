"""Record the PubMed responses that tests/test_collect.py replays (F2-11).

Runs the collector against PubMed for the F0-08 run 3 windows (run date
2026-11-27), once as is and once with its first two candidates used, and saves
each response under tests/fixtures/pubmed/, keyed by URL in index.json. Each efetch response is trimmed to the PMID, title,
abstract, DOI and Entrez date: no author, affiliation, investigator, grant or reference is kept (AGENTS.md §4), so every
recorded candidate has `autoresBrasil` false (PDL-154). Network, free, manual; not part of
make test. Re-record when collection.json or the journal list changes.

Run: .venv/bin/python tests/record_pubmed.py [--today 2026-11-27]
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
sys.path.insert(0, str(ROOT / "scripts"))

import collect  # noqa: E402
import validate_posts as vp  # noqa: E402

OUT = ROOT / "tests/fixtures/pubmed"
KEEP = (
    "MedlineCitation/PMID",
    "MedlineCitation/Article/ArticleTitle",
    "MedlineCitation/Article/Abstract",
    "MedlineCitation/Article/ELocationID",
    "PubmedData/History/PubMedPubDate[@PubStatus='entrez']",
    "PubmedData/ArticleIdList",
)


def trim(xml: bytes, when: str) -> bytes:
    """Only the elements in KEEP, in their original paths; the affiliations parse_pubmed also reads are left out."""
    root = ET.fromstring(xml)
    out = ET.Element("PubmedArticleSet")
    for art in root.iter("PubmedArticle"):
        new = ET.SubElement(out, "PubmedArticle")
        for path in KEEP:
            for el in art.findall(path):
                parent = new
                for step in path.split("/")[:-1]:
                    found = parent.find(step)
                    parent = found if found is not None else ET.SubElement(parent, step)
                if el.tag == "Abstract":
                    el = _abstract_only(el)
                parent.append(el)
    body = ET.tostring(out, encoding="unicode")
    note = f"<!-- Recorded from PubMed E-utilities on {when} for tests/test_collect.py, trimmed by tests/record_pubmed.py: no authors or affiliations. -->"
    return f'<?xml version="1.0" encoding="UTF-8"?>\n{note}\n{body}\n'.encode()


def _abstract_only(el):
    new = ET.Element("Abstract")
    for t in el.findall("AbstractText"):
        new.append(t)
    return new


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--today", type=dt.date.fromisoformat, default=dt.date(2026, 11, 27))
    args = p.parse_args()
    config = collect.load_config()
    sources = vp.load_config(vp.SOURCES_CONFIG)
    live = collect.http_fetch(config)
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*"):
        old.unlink()
    responses: dict[str, str] = {}
    when = dt.date.today().isoformat()

    def fetch(url: str) -> bytes:
        if url in responses:
            return (OUT / responses[url]).read_bytes()
        body = live(url)
        kind = "esearch" if "/esearch.fcgi" in url else "efetch"
        if kind == "efetch":
            body = trim(body, when)
        name = f"{len(responses):02d}-{kind}.{'json' if kind == 'esearch' else 'xml'}"
        (OUT / name).write_bytes(body)
        responses[url] = name
        return body

    candidates, log = collect.collect(args.today, sources, config, set(), fetch)
    # The second pass test_replay_drops_what_is_used makes: the first two candidates used,
    # so the next records of their journals are fetched and recorded too.
    used = vp.url_keys(candidates[0]["url"]) | vp.url_keys(candidates[1]["url"])
    collect.collect(args.today, sources, config, used, fetch)
    errors = [e for e in log if "error" in e]
    (OUT / "index.json").write_text(json.dumps({
        "today": args.today.isoformat(), "recorded": when, "candidates": len(candidates),
        "responses": responses,
    }, indent=1) + "\n", encoding="utf-8")
    print(f"recorded {len(responses)} responses, {len(candidates)} candidates, {len(errors)} journal error(s)")
    for e in log:
        print(" ", json.dumps(e, ensure_ascii=False))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
