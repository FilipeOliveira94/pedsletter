"""Recorded windows through the F2-13 gate, as one Message Batch of write calls (F2-17).

A local development tool: no workflow runs it. Each window is a folder under
`pipeline/out/F2-17/<name>/` (git-ignored) with the inputs of one run's write call:
`candidates.json` (with `today`), `search_results.json` and `search_notes.txt`.

  import   copy a recorded run's inputs into a window folder (free; `--drop PMID`
           leaves a candidate out, such as the F2-12 live run's fictional one)
  window   collect today's candidates (free) and make one search call (PAID),
           within the per-run cap; no write call
  submit   build each window's write request exactly as `generate.py` does, reserve
           the batch's worst case at the batch rate against the per-run cap, and
           send one Message Batch (PAID); `batch.json` keeps its ID
  results  wait for the batch to end, keep each window's output locally
           (`output.json`, never logged) and price it at the batch rate
  gate     run `edition.build` (the F2-13 gate, live links) on each saved output and
           write `selection.json`, the edition when one passes, and `metrics.json`
           with counts, IDs, costs and each drop with its reason (free; re-runnable)

Logs and `metrics.json` carry counts, IDs and reasons, never model text. Results are
matched to windows by `custom_id`; an errored, canceled or expired result is
recorded, not retried. The names check must be set up (AUTHORSHIP_BLOCKED_NAMES)
before any paid call.

Usage (from the repository root, after make install):
  .venv/bin/python pipeline/batch_windows.py import SRC NAME [--today YYYY-MM-DD] [--drop PMID ...]
  .venv/bin/python pipeline/batch_windows.py window NAME [--key-file FILE]
  .venv/bin/python pipeline/batch_windows.py submit NAME [NAME ...] [--key-file FILE]
  .venv/bin/python pipeline/batch_windows.py results [--key-file FILE] [--poll-seconds N]
  .venv/bin/python pipeline/batch_windows.py gate
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "pipeline"))

import authorship_check as ac  # noqa: E402
import budget as bd  # noqa: E402
import collect  # noqa: E402
import edition  # noqa: E402
import gate as gt  # noqa: E402
import generate as g  # noqa: E402
import links as lk  # noqa: E402
import validate_posts as vp  # noqa: E402

OUT = ROOT / "pipeline/out/F2-17"
NAME = re.compile(r"[A-Za-z0-9_-]{1,64}")  # a batch custom_id
# A link drop that says more about the network than about the link (plan: an infrastructure drop).
INFRA = re.compile(r"answered (5\d\d|429|URLError|TimeoutError|OSError|FetchError)|\((URLError|TimeoutError|OSError)\)")


MAX_RATE_LIMITED_READS = 30


class Stop(RuntimeError):
    pass


def _write(path: Path, data) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def _name(name: str) -> str:
    if not NAME.fullmatch(name):
        raise Stop(f"window name {name!r}: letters, digits, '-' and '_' only (a batch custom_id)")
    return name


def load_window(folder: Path) -> tuple[dt.date, list[dict], list[dict], str]:
    data = g.load_json(folder / "candidates.json")
    found = json.loads((folder / "search_results.json").read_text(encoding="utf-8"))
    notes = (folder / "search_notes.txt").read_text(encoding="utf-8")
    return dt.date.fromisoformat(data["today"]), data["candidates"], found, notes


def import_window(src: Path, dest: Path, today: dt.date | None, drop: set[str]) -> dict:
    data = g.load_json(src / "candidates.json")
    recorded = data.get("today")
    if recorded and today and today.isoformat() != recorded:
        raise Stop(f"--today {today} differs from the recorded date {recorded}")
    if not (recorded or today):
        raise Stop(f"{src / 'candidates.json'} has no 'today': pass --today")
    cands = [c for c in data["candidates"] if c["pmid"] not in drop]
    if missing := drop - {c["pmid"] for c in data["candidates"]}:
        raise Stop(f"--drop {', '.join(sorted(missing))}: no such candidate")
    notes = (src / "search_notes.txt").read_text(encoding="utf-8")
    found = json.loads((src / "search_results.json").read_text(encoding="utf-8"))
    if not notes.strip() or not found:
        raise Stop(f"{src}: empty search notes or results")
    dest.mkdir(parents=True, exist_ok=True)
    _write(dest / "candidates.json", {"today": recorded or today.isoformat(), "candidates": cands})
    _write(dest / "search_results.json", found)
    (dest / "search_notes.txt").write_text(notes, encoding="utf-8")
    meta = {"source": src.name, "candidates": len(cands), "dropped_candidates": sorted(drop),
            "search_results": len(found)}
    _write(dest / "window.json", meta)
    return meta


def names_check() -> gt.Gate:
    try:
        return gt.Gate.load(dt.date.today().year + 1)
    except ac.SetupError as e:
        raise Stop(f"names check: {e}; no paid call made") from None


def new_window(dest: Path, client, posts_dir: Path) -> dict:
    """Today's candidates and one search call, checked as `generate.py` checks call A."""
    gen, sources = g.load_json(g.GENERATION_CONFIG), vp.load_config(vp.SOURCES_CONFIG)
    used = collect.used_keys(posts_dir)
    today = dt.date.today()
    cfg = collect.load_config()
    cands, log = collect.collect(today, sources, cfg, used, collect.http_fetch(cfg))
    if log and all("error" in e for e in log):
        raise Stop("collection: every journal failed; no paid call made")
    budget = bd.RunBudget(gen["prices"], gen["budget"]["perRunCapUsd"])
    s = gen["calls"]["search"]
    content, msg = g.run_request(client, g.build_search_request(gen, sources, today), budget, gen, "search",
                                 s["maxContinuations"])
    found, errors = g.search_results(content)
    notes = g.final_text(msg.content)
    searches = sum(t["web_search_requests"] for t in budget.turns)
    meta = {"source": "new search call", "candidates": len(cands), "search_results": len(found),
            "searches": searches, "search_errors": len(errors), "cost_usd": budget.spent, "turns": budget.turns}
    if msg.stop_reason != "end_turn" or not notes.strip() or searches == 0:
        raise Stop(f"search call: stop_reason={msg.stop_reason}, {searches} searches, {len(notes)} characters "
                   f"of notes (US${budget.spent:.4f} spent); window not kept")
    dest.mkdir(parents=True, exist_ok=True)
    _write(dest / "candidates.json", {"today": today.isoformat(), "candidates": cands})
    _write(dest / "search_results.json", found)
    (dest / "search_notes.txt").write_text(notes, encoding="utf-8")
    _write(dest / "window.json", meta)
    return meta


def submit(out: Path, names: list[str], client) -> dict:
    gen, posts = g.load_json(g.GENERATION_CONFIG), vp.load_config(vp.POSTS_CONFIG)
    w = gen["calls"]["write"]
    if (out / "batch.json").exists():
        raise Stop(f"{out / 'batch.json'} exists: a batch was already sent from this folder; nothing sent")
    if len(set(names)) != len(names):
        raise Stop("a window is named twice")
    requests, bounds = [], {}
    for name in names:
        today, cands, found, notes = load_window(out / _name(name))
        req = g.build_write_request(gen, posts, cands, notes, today, found)
        bounds[name] = bd.worst_case_usd(gen["prices"], gen["bound"], req["model"],
                                         g.request_chars(req) // gen["bound"]["charsPerToken"],
                                         req["max_tokens"], 0, batch=True)
        requests.append({"custom_id": name, "params": req})
    budget = bd.RunBudget(gen["prices"], gen["budget"]["perRunCapUsd"])
    total = round(sum(bounds.values()), 6)
    budget.reserve(total, f"batch of {len(names)} write calls")  # raises BudgetExceeded: nothing sent
    try:
        batch = client.messages.batches.create(requests=requests)
    except Exception:
        (out / "batch.json").write_text(json.dumps({"batch_id": None, "windows": names, "note":
            "create failed after sending; a batch may exist: check the Console before sending again"}), encoding="utf-8")
        raise
    meta = {"batch_id": batch.id, "windows": names, "model": w["model"], "effort": w["effort"],
            "bounds_usd": bounds, "bound_total_usd": total, "cap_usd": budget.cap,
            "submitted_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
    _write(out / "batch.json", meta)
    return meta


def fetch_results(out: Path, client, poll_seconds: float, sleep=time.sleep) -> dict:
    meta = g.load_json(out / "batch.json")
    if not meta.get("batch_id"):
        raise Stop("batch.json has no batch ID (create failed); check the Console")
    gen = g.load_json(g.GENERATION_CONFIG)
    def read(fn):
        """A status or results read is free, but the workspace's batch rate limit counts it: wait on a 429."""
        for _ in range(MAX_RATE_LIMITED_READS):
            try:
                return fn()
            except Exception as e:
                if type(e).__name__ != "RateLimitError":
                    raise
                print(f"batch {meta['batch_id']}: rate limited, waiting")
                sleep(poll_seconds)
        raise Stop(f"{MAX_RATE_LIMITED_READS} reads rate limited: check the workspace's Message Batches rate limit; "
                   "run `results` again later")

    while (b := read(lambda: client.messages.batches.retrieve(meta["batch_id"]))).processing_status != "ended":
        print(f"batch {meta['batch_id']}: {b.processing_status}")
        sleep(poll_seconds)
    budget = bd.RunBudget(gen["prices"], gen["budget"]["perRunCapUsd"])
    got: dict[str, dict] = {}
    sleep(poll_seconds)  # the last status read and the results read share the rate limit
    for r in read(lambda: list(client.messages.batches.results(meta["batch_id"]))):
        if r.custom_id not in meta["windows"] or r.custom_id in got:
            raise Stop(f"unexpected or repeated result custom_id {r.custom_id!r}")
        res = {"type": r.result.type}
        if r.result.type == "succeeded":
            m = r.result.message
            total, steps = bd.usage_from_message(m)
            row = budget.add("write", meta["model"], 0, m.stop_reason, meta["bounds_usd"][r.custom_id], total, steps,
                             batch=True)
            res.update(message_id=m.id, stop_reason=m.stop_reason, usage=total, cost_usd=row["cost_usd"])
            # The model's answer, kept locally (git-ignored) so the gate can run again with no paid call.
            _write(out / r.custom_id / "output.json", {"stop_reason": m.stop_reason, "text": g.final_text(m.content)})
        got[r.custom_id] = res
    for name in meta["windows"]:
        got.setdefault(name, {"type": "missing"})
    ended = getattr(b, "ended_at", None)
    meta.update(results=got, cost_usd=round(budget.spent, 6),
                ended_at=ended.isoformat() if hasattr(ended, "isoformat") else ended)
    _write(out / "batch.json", meta)
    return meta


def _drops(log: list[dict]) -> list[dict]:
    rows = []
    for r in g.selection_metrics(log)["dropped"]:
        r["infrastructure"] = r["reason"].startswith("link:") and bool(INFRA.search(r["reason"]))
        rows.append(r)
    return rows


def run_gate(out: Path, gate: gt.Gate, links, posts_dir: Path) -> dict:
    meta = g.load_json(out / "batch.json")
    gen = g.load_json(g.GENERATION_CONFIG)
    sources, posts = vp.load_config(vp.SOURCES_CONFIG), vp.load_config(vp.POSTS_CONFIG)
    used = collect.used_keys(posts_dir)
    summary = {}
    for name in meta["windows"]:
        folder = out / name
        res = meta.get("results", {}).get(name, {"type": "missing"})
        row: dict = {"result": res["type"]}
        if res["type"] == "succeeded" and res["stop_reason"] == "end_turn":
            today, cands, found, _ = load_window(folder)
            text = g.load_json(folder / "output.json")["text"]
            row.update(candidates=len(cands), search_results=len(found))
            try:
                md, log = edition.build(text, cands, sources, posts, gen, used, today, gate, found, links)
                (folder / edition.file_name(today)).write_text(md, encoding="utf-8")
                row["outcome"] = f"edition {edition.file_name(today)} written"
            except edition.InvalidEdition as e:
                log = getattr(e, "log", [])
                row["outcome"] = f"no edition: {e}"
            _write(folder / "selection.json", log)
            row.update(ranked=len(log),
                       placed=sum(1 for r in log if r.get("placed") and not r["placed"].startswith("not placed")),
                       dropped=_drops(log), link_notes=g.selection_metrics(log)["link_notes"])
        elif res["type"] == "succeeded":
            row["outcome"] = f"no edition: write call ended with stop_reason={res['stop_reason']}"
        else:
            row["outcome"] = f"no edition: batch result {res['type']}"
        _write(folder / "metrics.json", row | {"batch_id": meta["batch_id"], "message_id": res.get("message_id"),
                                               "usage": res.get("usage"), "cost_usd": res.get("cost_usd")})
        summary[name] = row
        print(f"{name}: {row['outcome']}; ranked {row.get('ranked', 0)}, placed {row.get('placed', 0)}, "
              f"dropped {len(row.get('dropped', []))}")
    return summary


def _client(key_file: str | None):
    import anthropic

    return anthropic.Anthropic(api_key=g.read_key(key_file), max_retries=0)  # a retry is unbounded spend


def main(argv: list[str] | None = None, client=None, links=None, sleep=time.sleep) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--out", type=Path, default=OUT)
    p.add_argument("--posts", type=Path, default=None, help="editions folder (default from src/config/posts.json)")
    p.add_argument("--key-file", default=None, help="file holding the API key, outside the repository")
    sub = p.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("import")
    i.add_argument("src", type=Path)
    i.add_argument("name")
    i.add_argument("--today", type=dt.date.fromisoformat, default=None)
    i.add_argument("--drop", nargs="*", default=[], help="PMIDs to leave out")
    sub.add_parser("window").add_argument("name")
    sub.add_parser("submit").add_argument("names", nargs="+")
    sub.add_parser("results").add_argument("--poll-seconds", type=float, default=60.0)
    sub.add_parser("gate")
    a = p.parse_args(argv)
    posts_dir = a.posts or ROOT / vp.load_config(vp.POSTS_CONFIG)["dir"]
    try:
        if a.cmd == "import":
            print(json.dumps(import_window(a.src, a.out / _name(a.name), a.today, set(a.drop))))
        elif a.cmd == "window":
            names_check()
            dest = a.out / _name(a.name)
            meta = new_window(dest, client or _client(a.key_file), posts_dir)
            print(f"{a.name}: {meta['candidates']} candidates, {meta['search_results']} search results, "
                  f"{meta['searches']} searches, US${meta['cost_usd']:.4f}")
        elif a.cmd == "submit":
            names_check()
            meta = submit(a.out, a.names, client or _client(a.key_file))
            print(f"batch {meta['batch_id']} sent: {len(meta['windows'])} write calls, worst case "
                  f"US${meta['bound_total_usd']:.4f} at the batch rate (cap US${meta['cap_usd']:.2f})")
        elif a.cmd == "results":
            meta = fetch_results(a.out, client or _client(a.key_file), a.poll_seconds, sleep)
            print(f"batch {meta['batch_id']} ended: " + ", ".join(f"{k} {v['type']}" for k, v in meta["results"].items())
                  + f"; US${meta['cost_usd']:.4f} at the batch rate")
        else:
            run_gate(a.out, names_check(), links or lk.Links(vp.load_config(vp.SOURCES_CONFIG)), posts_dir)
    except (Stop, g.RunStopped) as e:
        print(f"batch_windows: {getattr(e, 'reason', e)}", file=sys.stderr)
        return 1
    except bd.BudgetExceeded as e:
        print(f"batch_windows: stopped at the per-run cap: {e}", file=sys.stderr)
        return 4
    except Exception as e:  # noqa: BLE001 - as generate.run: the type and place, never the message
        where = "; ".join(f"{Path(f.filename).name}:{f.lineno}" for f in traceback.extract_tb(e.__traceback__)[-3:])
        print(f"batch_windows: {type(e).__name__} at {where}; a request sent before it may have been billed",
              file=sys.stderr)
        return 5
    return 0


if __name__ == "__main__":
    sys.exit(main())
