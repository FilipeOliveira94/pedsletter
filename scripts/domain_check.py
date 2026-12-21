"""Check the live domain from outside (PDL-81). Network, free; not in CI.

Probes, with redirects not followed:

- each `redirectFrom` origin in `src/config/domain.json` plus `probePath`
  answers 301 with `Location` exactly `siteUrl` (from `src/config/feed.json`)
  plus `probePath`, so the path and query survive in one hop;
- `siteUrl/` answers 200 over a verified certificate (Python's default TLS
  check), with `Strict-Transport-Security` of at least a year and
  `includeSubDomains` and one canonical link equal to `siteUrl/`; with the
  indexing switch on (`src/config/indexing.json`, PDL-86) neither the
  `X-Robots-Tag` header nor the robots meta holds `noindex` and the meta holds
  the `robots` directive, with it off both hold `noindex`;
- the feed answers 200, its channel and item links sit under `siteUrl/`, and
  with the switch on its `X-Robots-Tag` holds `noindex`;
- `robots.txt` answers 200 with no `Disallow` line, and one `Sitemap` line
  equal to `siteUrl/<sitemap>` when the switch is on, none when it is off;
- the sitemap answers 200 with a sitemaps.org `urlset` that lists `siteUrl/`
  when the switch is on, and 404 when it is off;
- each `notFound` path answers 404 (no other sitemap file).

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
from site_check import NOINDEX_TOKENS, SITEMAP_NS, PageParser, hsts_ok  # noqa: E402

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
    # The indexing switch and its files (PDL-86, indexing.json).
    indexavel: bool = False
    sitemap: str = "sitemap.xml"
    robots: str = "noarchive"


def load_config(config_dir: Path = CONFIG_DIR) -> Config:
    try:
        feed = json.loads((config_dir / "feed.json").read_text(encoding="utf-8"))
        domain = json.loads((config_dir / "domain.json").read_text(encoding="utf-8"))
        indexing = json.loads((config_dir / "indexing.json").read_text(encoding="utf-8"))
        if not isinstance(indexing["indexavel"], bool):
            raise ValueError("indexing.json: indexavel must be true or false")
        cfg = Config(str(feed["siteUrl"]).rstrip("/"), str(feed["path"]), [str(o).rstrip("/") for o in domain["redirectFrom"]],
                     str(domain["probePath"]), [str(p) for p in domain["notFound"]],
                     indexing["indexavel"], str(indexing["sitemap"]), str(indexing["robots"]))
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


def tokens(values: list[str]) -> set[str]:
    return {t.strip().lower() for v in values for t in v.split(",")}


def check_home(url: str, r: Response, cfg: Config) -> list[str]:
    site = cfg.site_url
    if r.status != 200:
        return [f"{url}: status {r.status}, expected 200"]
    out = []
    if not hsts_ok(r.headers.get("strict-transport-security", "")):
        out.append(f"{url}: no Strict-Transport-Security with max-age >= one year and includeSubDomains")
    parser = PageParser()
    parser.feed(r.body)
    parser.close()
    header, meta = tokens([r.headers.get("x-robots-tag", "")]), tokens(parser.robots)
    if cfg.indexavel:
        if header & NOINDEX_TOKENS:
            out.append(f"{url}: X-Robots-Tag with noindex while indexing is on")
        if meta & NOINDEX_TOKENS:
            out.append(f'{url}: <meta name="robots"> with noindex while indexing is on')
        if not tokens([cfg.robots]) <= meta:
            out.append(f'{url}: <meta name="robots"> without {cfg.robots}')
    else:
        if "noindex" not in header:
            out.append(f"{url}: no X-Robots-Tag with noindex")
        if "noindex" not in meta:
            out.append(f'{url}: no <meta name="robots"> with noindex')
    if parser.canonical != [f"{site}/"]:
        out.append(f"{url}: canonical {parser.canonical}, expected [{site + '/'!r}]")
    return out


def check_feed(url: str, r: Response, site: str, cfg: Config | None = None) -> list[str]:
    if r.status != 200:
        return [f"{url}: status {r.status}, expected 200"]
    if cfg is not None and cfg.indexavel and "noindex" not in tokens([r.headers.get("x-robots-tag", "")]):
        return [f"{url}: no X-Robots-Tag with noindex"]
    try:
        channel = ET.fromstring(r.body).find("channel")
    except ET.ParseError as exc:
        return [f"{url}: not XML ({exc})"]
    if channel is None:
        return [f"{url}: no channel"]
    links = [channel.findtext("link") or ""] + [i.findtext("link") or "" for i in channel.findall("item")]
    return [f"{url}: link {link!r} outside {site}/" for link in links if not link.startswith(f"{site}/")]


def check_robots_txt(url: str, r: Response, cfg: Config) -> list[str]:
    if r.status != 200:
        return [f"{url}: status {r.status}, expected 200"]
    out, sitemaps = [], []
    for line in r.body.splitlines():
        name, _, value = line.split("#", 1)[0].partition(":")
        if name.strip().lower() == "disallow":
            out.append(f"{url}: Disallow line")
        elif name.strip().lower() == "sitemap":
            sitemaps.append(value.strip())
    want = [f"{cfg.site_url}/{cfg.sitemap}"] if cfg.indexavel else []
    if sitemaps != want:
        out.append(f"{url}: Sitemap lines {sitemaps}, expected {want}")
    return out


def check_sitemap(url: str, r: Response, cfg: Config) -> list[str]:
    if not cfg.indexavel:
        return [] if r.status == 404 else [f"{url}: status {r.status}, expected 404 while indexing is off"]
    if r.status != 200:
        return [f"{url}: status {r.status}, expected 200"]
    if "<!DOCTYPE" in r.body.upper():
        return [f"{url}: has a DOCTYPE"]
    try:
        root = ET.fromstring(r.body)
    except ET.ParseError as exc:
        return [f"{url}: not XML ({exc})"]
    if root.tag != f"{SITEMAP_NS}urlset":
        return [f"{url}: root is not a sitemaps.org <urlset>"]
    locs = [(el.text or "").strip() for el in root.iter(f"{SITEMAP_NS}loc")]
    return [] if f"{cfg.site_url}/" in locs else [f"{url}: does not list {cfg.site_url}/"]


def run(cfg: Config, get: Callable[[str], Response] = fetch) -> tuple[list[str], list[str]]:
    """Returns (probes run, failures)."""
    probes: list[tuple[str, Callable[[str, Response], list[str]]]] = [
        (o + cfg.probe_path, lambda u, r: check_redirect(u, r, cfg.site_url + cfg.probe_path)) for o in cfg.redirect_from
    ]
    probes.append((f"{cfg.site_url}/", lambda u, r: check_home(u, r, cfg)))
    probes.append((f"{cfg.site_url}/{cfg.feed_path}", lambda u, r: check_feed(u, r, cfg.site_url, cfg)))
    probes.append((f"{cfg.site_url}/robots.txt", lambda u, r: check_robots_txt(u, r, cfg)))
    probes.append((f"{cfg.site_url}/{cfg.sitemap}", lambda u, r: check_sitemap(u, r, cfg)))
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
