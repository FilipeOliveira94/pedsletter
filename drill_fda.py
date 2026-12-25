"""PDL-219 throwaway check: what fda.gov answers to a GitHub runner. Never merged."""

import html
import re
import sys
import time
import urllib.error
import urllib.parse

sys.path.insert(0, "pipeline")
import collect  # noqa: E402

CONFIG = collect.load_config()
DRUGS = "https://www.fda.gov/drugs/drug-safety-and-availability/"
PAGES = {
    "page of the run": "https://www.fda.gov/science-research/pediatrics/fda-pediatric-safety-communications",
    "alert": DRUGS + "fda-recommends-thyroid-monitoring-babies-and-young-children-who-receive-injections-iodine-containing",
    "dead": DRUGS + "pdl-219-this-page-does-not-exist",
}


def clean(text: str) -> str:
    """One printable line, so nothing a page sends can reach the log as a workflow command."""
    return "".join(c if c.isprintable() else " " for c in text).replace("::", ": :")[:200]


def on_fda(url: str) -> bool:
    u = urllib.parse.urlsplit(url)
    return u.scheme == "https" and (u.hostname or "").endswith(".fda.gov")


for name, url in PAGES.items():
    for hop in range(6):
        try:
            r = collect._open(url, CONFIG)
        except urllib.error.HTTPError as e:
            r = e
        except Exception as e:
            print(f"{name} | hop {hop} | {type(e).__name__} {clean(str(e))}")
            break
        with r:
            try:
                body = r.read(CONFIG["maxResponseBytes"])
            except Exception as e:
                body = b""
                print(f"{name} | hop {hop} | body: {type(e).__name__}")
            title = re.search(rb"<title>(.*?)</title>", body, re.S)
            target = collect._redirect_target(url, r.headers.get("Location"))
            print(" | ".join((name, f"hop {hop}", str(r.code), f"server {clean(r.headers.get('Server') or '-')}",
                              f"{len(body)} bytes",
                              "title " + clean(html.unescape(title[1].decode("utf-8", "replace")).strip() if title else "-"),
                              "to " + clean(target or "-"))), flush=True)
        if not (300 <= r.code < 400 and target):
            break
        if not on_fda(target):
            print(f"{name} | target outside fda.gov, not fetched")
            break
        url = target
    time.sleep(1)
