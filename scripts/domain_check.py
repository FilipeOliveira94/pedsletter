"""Check the live domain from outside (PDL-81). Network, free; not in CI.

Probes, with redirects not followed:

- each `redirectFrom` origin in `src/config/domain.json` plus `probePath`
  answers 301 with `Location` exactly `siteUrl` (from `src/config/feed.json`)
  plus `probePath`, so the path and query survive in one hop;
- `siteUrl/` answers 200 over a verified certificate (Python's default TLS
  check), with `Strict-Transport-Security` of at least a year and
  `includeSubDomains`, `X-Robots-Tag` holding `noindex`, a robots meta holding
  `noindex` and one canonical link equal to `siteUrl/`;
- the feed answers 200 and its channel and item links sit under `siteUrl/`;
- each `notFound` path answers 404 (no sitemap, AGENTS.md §4).

Prints one line per probe and the failures. Exit 0 all pass, 1 any fail,
2 setup error.

    python3 scripts/domain_check.py
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from site_check import PageParser, hsts_ok  # noqa: E402

CONFIG_DIR = Path(__file__).resolve().parent.parent / "src" / "config"
USER_AGENT = "pedsletter-domain-check"
TIMEOUT = 20


class SetupError(Exception):
    pass


@dataclass(frozen=True)
class Response:
    status: int
    headers: dict[str, str]  # lowercased names
    body: str = ""


@dataclass(frozen=True)
class Config:
    site_url: str
    feed_path: str
    redirect_from: list[str]
    probe_path: str
    not_found: list[str]


def load_config(config_dir: Path = CONFIG_DIR) -> Config:
    try:
        feed = json.loads((config_dir / "feed.json").read_text(encoding="utf-8"))
        domain = json.loads((config_dir / "domain.json").read_text(encoding="utf-8"))
        cfg = Config(str(feed["siteUrl"]).rstrip("/"), str(feed["path"]), [str(o).rstrip("/") for o in domain["redirectFrom"]],
                     str(domain["probePath"]), [str(p) for p in domain["notFound"]])
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise SetupError(f"cannot read the domain-check config: {exc}") from exc
    if not cfg.site_url.startswith("https://") or not cfg.probe_path.startswith("/") or not cfg.redirect_from:
        raise SetupError("siteUrl must be https, probePath must start with /, redirectFrom must not be empty")
    return cfg


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # noqa: ANN002, ANN003
        return None


def fetch(url: str) -> Response:
    """GET without following redirects; an HTTP error status is a response, not an exception."""
    opener = urllib.request.build_opener(_NoRedirect)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with opener.open(req, timeout=TIMEOUT) as r:
            return Response(r.status, {k.lower(): v for k, v in r.headers.items()}, r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        return Response(e.code, {k.lower(): v for k, v in e.headers.items()}, "")


def check_redirect(url: str, r: Response, want: str) -> list[str]:
    if r.status != 301:
        return [f"{url}: status {r.status}, expected 301"]
    if r.headers.get("location") != want:
        return [f"{url}: Location {r.headers.get('location')!r}, expected {want!r}"]
    return []


def check_home(url: str, r: Response, site: str) -> list[str]:
    if r.status != 200:
        return [f"{url}: status {r.status}, expected 200"]
    out = []
    if not hsts_ok(r.headers.get("strict-transport-security", "")):
        out.append(f"{url}: no Strict-Transport-Security with max-age >= one year and includeSubDomains")
    if "noindex" not in {t.strip().lower() for t in r.headers.get("x-robots-tag", "").split(",")}:
        out.append(f"{url}: no X-Robots-Tag with noindex")
    parser = PageParser()
    parser.feed(r.body)
    parser.close()
    if "noindex" not in {t.strip().lower() for c in parser.robots for t in c.split(",")}:
        out.append(f'{url}: no <meta name="robots"> with noindex')
    if parser.canonical != [f"{site}/"]:
        out.append(f"{url}: canonical {parser.canonical}, expected [{site + '/'!r}]")
    return out


def check_feed(url: str, r: Response, site: str) -> list[str]:
    if r.status != 200:
        return [f"{url}: status {r.status}, expected 200"]
    try:
        channel = ET.fromstring(r.body).find("channel")
    except ET.ParseError as exc:
        return [f"{url}: not XML ({exc})"]
    if channel is None:
        return [f"{url}: no channel"]
    links = [channel.findtext("link") or ""] + [i.findtext("link") or "" for i in channel.findall("item")]
    return [f"{url}: link {link!r} outside {site}/" for link in links if not link.startswith(f"{site}/")]


def run(cfg: Config, get: Callable[[str], Response] = fetch) -> tuple[list[str], list[str]]:
    """Returns (probes run, failures)."""
    probes: list[tuple[str, Callable[[str, Response], list[str]]]] = [
        (o + cfg.probe_path, lambda u, r: check_redirect(u, r, cfg.site_url + cfg.probe_path)) for o in cfg.redirect_from
    ]
    probes.append((f"{cfg.site_url}/", lambda u, r: check_home(u, r, cfg.site_url)))
    probes.append((f"{cfg.site_url}/{cfg.feed_path}", lambda u, r: check_feed(u, r, cfg.site_url)))
    probes += [(cfg.site_url + p, lambda u, r: [] if r.status == 404 else [f"{u}: status {r.status}, expected 404"])
               for p in cfg.not_found]
    done, failures = [], []
    for url, check in probes:
        try:
            found = check(url, get(url))
        except (urllib.error.URLError, OSError, ValueError) as exc:
            found = [f"{url}: cannot fetch ({exc})"]
        done.append(f"{'FAIL' if found else 'pass'}  {url}")
        failures += found
    return done, failures


def main(argv: list[str] | None = None) -> int:
    try:
        cfg = load_config()
    except SetupError as exc:
        print(f"domain check: setup error: {exc}", file=sys.stderr)
        return 2
    done, failures = run(cfg)
    print("\n".join(done))
    for f in failures:
        print(f"  {f}")
    print(f"domain check: {len(done) - sum(1 for d in done if d.startswith('FAIL'))}/{len(done)} probes passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
