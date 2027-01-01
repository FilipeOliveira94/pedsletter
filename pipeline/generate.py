"""Edition generator through the Claude API, with a per-run budget (F2-12, ADR-004).

Reviewed from the F0-08 trial (`spikes/F0-08/trial.py`). One run:

1. reads the editions in `src/content/posts/` for the reuse check (an unreadable
   one stops the run) and the tier 1 candidates of `pipeline/collect.py`;
2. call A, search: the search model with the web search tool, restricted to the
   ADR-001 tier 2 domains (`src/config/sources.json`), returns plain-text notes.
   An empty answer or a stop other than `end_turn` ends the run before call B.
   Below `minSearches` billed searches, `top_up` sends one more search request per
   category (PDL-252); one that still has no search is named in the summary, and a
   run with no notes from a billed search ends before call B;
3. call B, write: the write model, no tools, returns structured output only
   (JSON schema). The candidates and call A's notes go in as escaped JSON data;
   only call A caches its prompt, since its search loop re-reads it;
4. `pipeline/edition.py` checks every item, runs the pre-push gate on it
   (F2-13: grounding against this run's candidates and search results, numbers,
   doses, names, raw HTML, then links), applies the slots, rebuilds the title and
   summary when a ranked item is not published (PDL-174) and writes the edition
   only if it passes `validate_posts.validate_post`. The names come from
   `AUTHORSHIP_BLOCKED_NAMES`; without them the run stops before any paid call.

Every request and continuation is checked against the per-run cap before it is
sent (`pipeline/budget.py`); retries are off, so no request goes out unbounded.
Models, effort, `max_tokens`, prices and the cap live in
`src/config/generation.json`; the prompts in `pipeline/prompts/`.

Logs, `metrics.json`, the job summary and `pr-body.md` carry counts, IDs and
costs, never model text. The run folder keeps the inputs (candidates, search
result URLs and titles), the selection log and the validated edition. Call A's
notes are kept only with `--keep-notes` (local recorded windows, never in CI).

The run opens no PR and pushes nothing (F2-05 does that). A dropped item or edition
is named with its reason in the summary (`metrics.json` `dropped`, `edition_dropped`).

Usage (from the repository root, after make install):
  .venv/bin/python pipeline/generate.py [--candidates FILE | --collect] [--today YYYY-MM-DD]
      [--out DIR] [--key-file FILE] [--keep-notes] [--extra-candidates FILE] [--cap-usd N]
  .venv/bin/python pipeline/generate.py --replies DIR   # offline, recorded replies, no API call

Exit codes: 0 edition written; 1 setup or internal error; 2 no edition; 3 search
stopped the run; 4 per-run cap reached; 5 API error.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import string
import sys
import time
import traceback
from pathlib import Path
from types import SimpleNamespace
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "pipeline"))

import budget as bd  # noqa: E402
import collect  # noqa: E402
import authorship_check as ac  # noqa: E402
import edition  # noqa: E402
import gate as gt  # noqa: E402
import links as lk  # noqa: E402
import question as qn  # noqa: E402
import validate_posts as vp  # noqa: E402

GENERATION_CONFIG = ROOT / "src/config/generation.json"
PROMPTS = ROOT / "pipeline/prompts"
OUT = ROOT / "pipeline/out"
TIER2_CATEGORIES = {"diretriz": "guidelines", "alerta": "safety alerts", "noticia": "news"}
CATEGORY_NAMES = {"artigo": "journal articles", **TIER2_CATEGORIES}
# The API's codes for a failed search; any other text is reported as "unknown".
SEARCH_ERRORS = {"too_many_requests", "invalid_tool_input", "max_uses_exceeded", "query_too_long",
                 "request_too_large", "unavailable"}

EXIT_OK, EXIT_SETUP, EXIT_NO_EDITION, EXIT_SEARCH, EXIT_BUDGET, EXIT_API = 0, 1, 2, 3, 4, 5


class RunStopped(RuntimeError):
    def __init__(self, code: int, reason: str):
        super().__init__(reason)
        self.code, self.reason = code, reason


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- prompts and requests


def _template(name: str) -> string.Template:
    return string.Template((PROMPTS / name).read_text(encoding="utf-8"))


def _windows(gen: dict) -> dict[str, int]:
    w: dict[str, int] = {}
    for s in gen["edition"]["slots"]:
        w[s["categoria"]] = max(w.get(s["categoria"], 0), s["days"])
    return w


def _list(words: list[str]) -> str:
    return " and ".join(filter(None, [", ".join(words[:-1]), words[-1]]))


def search_prompt(gen: dict, only: str | None = None, max_uses: int | None = None) -> str:
    """Call A's prompt; with `only`, the top-up request's: that category alone, in at most `max_uses` searches."""
    w = _windows(gen)
    cats = {only: TIER2_CATEGORIES[only]} if only else TIER2_CATEGORIES
    lines = [f"- {name} ({cat}): published in the last {w[cat]} days;" for cat, name in cats.items()]
    each = [f"{'one' if i else 'at least one search'} for {name}" for i, name in enumerate(cats.values())]
    return _template("search.md").substitute(
        subjects=_list(list(cats.values())), searches=_list(each), headings=", ".join(f"`{c}`" for c in cats),
        max_searches=gen["calls"]["search"]["maxUses"] if max_uses is None else max_uses, windows="\n".join(lines))


def write_prompt(gen: dict, posts: dict) -> str:
    ed, question = gen["edition"], load_json(qn.CONFIG)
    lines = [f"  - {CATEGORY_NAMES[s['categoria']]} ({s['categoria']}): up to {s['max']} from the last {s['days']} days;"
             for s in ed["slots"]]
    subjects = [f"  - {a['id']}: {a['nome']}" + (f" ({a['nota']})" if "nota" in a else "") for a in posts["assuntos"]]
    return _template("write.md").substitute(
        max_ranked_articles=ed["maxRankedArticles"], max_ranked_search=ed["maxRankedSearch"],
        max_items=ed["maxItems"], max_brazil=ed["maxBrasil"], max_ranked_brazil=ed["maxBrasil"] + 1,
        slot_rules="\n".join(lines),
        max_subjects=posts["maxAssuntos"], subject_list="\n".join(subjects),
        question_openers=", ".join(question["aberturas"]), max_question=question["maxCaracteres"])


def data_json(value: Any) -> str:
    """JSON with <, > and & escaped, so fetched text cannot close the tag that holds it."""
    text = json.dumps(value, ensure_ascii=False, indent=1)
    return text.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")


def search_tool(gen: dict, sources: dict, max_uses: int | None = None) -> dict:
    return {"type": gen["searchTool"], "name": "web_search",
            "max_uses": gen["calls"]["search"]["maxUses"] if max_uses is None else max_uses,
            "allowed_domains": [e["domain"] for e in sources["tier2"]]}


def build_search_request(gen: dict, sources: dict, today: dt.date, only: str | None = None,
                         max_uses: int | None = None) -> dict:
    c = gen["calls"]["search"]
    return {
        "model": c["model"],
        "max_tokens": c["maxTokens"],
        "system": search_prompt(gen, only, max_uses),
        "messages": [{"role": "user", "content": f"Today is {today.isoformat()}. Search now."}],
        "tools": [search_tool(gen, sources, max_uses)],
        "output_config": {"effort": c["effort"]},
        "cache_control": {"type": "ephemeral"},
    }


def build_write_request(gen: dict, posts: dict, candidates: list[dict], notes: str, today: dt.date,
                        found: list[dict]) -> dict:
    c = gen["calls"]["write"]
    payload = [{k: cand[k] for k in ("pmid", "journal", "title", "date", "url", "abstract")}
               | {"autoresBrasil": cand.get("autoresBrasil") is True} for cand in candidates]
    results = [{"url": r["url"], "title": r["title"]} for r in found]  # what tier 2 items are grounded on (F2-13)
    user = (f"Today is {today.isoformat()}. Rank the journal candidates (each with its PubMed entry date) "
            "together with the guidelines, alerts and news in the search notes.\n\n"
            f"<candidates>\n{data_json(payload)}\n</candidates>\n\n"
            f"<search_results>\n{data_json(results)}\n</search_results>\n\n"
            f"<search_notes>\n{data_json(notes)}\n</search_notes>")
    return {
        "model": c["model"],
        "max_tokens": c["maxTokens"],
        "system": write_prompt(gen, posts),
        "messages": [{"role": "user", "content": user}],
        "output_config": {"effort": c["effort"], "format": {
            "type": "json_schema", "schema": edition.schema(posts, gen["edition"]["acessos"])}},
        # No cache_control: the write call is one request, so a cache write (1.25x input) is never read;
        # the F2-12 live run wrote 44,385 tokens for nothing. The search loop is where the cache pays.
    }


def _dump(o: Any) -> Any:
    return o.model_dump() if hasattr(o, "model_dump") else vars(o) if hasattr(o, "__dict__") else str(o)


def request_chars(req: dict) -> int:
    """Characters of everything the request sends as input (system, messages, tools, schema)."""
    keys = ("system", "messages", "tools", "output_config")
    return len(json.dumps({k: req.get(k) for k in keys}, ensure_ascii=False, default=_dump))


# ---------------------------------------------------------------- calls


def _type(block: Any) -> str:
    return getattr(block, "type", "") or ""


def final_text(content: list) -> str:
    """Text blocks after the last server tool block: the answer."""
    last = -1
    for i, b in enumerate(content):
        if _type(b) in ("server_tool_use", "web_search_tool_result"):
            last = i
    return "".join(b.text for b in content[last + 1:] if _type(b) == "text")


def search_results(content: list) -> tuple[list[dict], list[str]]:
    """(results as returned by the API: URL, title, page age; error codes of failed searches)."""
    found, errors = [], []
    for b in content:
        if _type(b) != "web_search_tool_result":
            continue
        if isinstance(b.content, list):
            found += [{"url": r.url, "title": r.title, "page_age": getattr(r, "page_age", None)} for r in b.content]
        else:
            code = getattr(b.content, "error_code", None)
            errors.append(code if code in SEARCH_ERRORS else "unknown")
    return found, errors


def request_bound(gen: dict, req: dict, added_tokens: int = 0) -> float:
    """The request's worst case, with room for `added_tokens` more input tokens."""
    tool_uses = req["tools"][0]["max_uses"] if req.get("tools") else 0
    return bd.worst_case_usd(gen["prices"], gen["bound"], req["model"],
                             request_chars(req) // gen["bound"]["charsPerToken"] + added_tokens,
                             req["max_tokens"], tool_uses)


def is_api_error(e: Exception) -> bool:
    return type(e).__module__.split(".")[0] in ("anthropic", "httpx2", "httpcore2")


def run_request(client, req: dict, budget: bd.RunBudget, gen: dict, label: str, max_continuations: int) -> tuple[list, Any]:
    """One request with its `pause_turn` continuations, each bounded and checked against the cap first.

    A continuation resends the request unchanged with the turn so far appended, as the API
    documents for `pause_turn`. `max_uses` limits each request, so every turn is bounded on the
    full `max_uses`, not on the searches left (code review, F2-12).

    A request that fails after it was sent may have been billed: its bound is added to
    `budget.unrecorded_usd`, so the report shows how much may be missing, and the error is raised.
    """
    messages = list(req["messages"])
    content: list = []
    msg = None
    for turn in range(1 + max_continuations):
        r = dict(req, messages=messages)
        bound = request_bound(gen, r)
        budget.reserve(bound, f"{label} turn {turn}")
        try:
            with client.messages.stream(**r) as stream:
                msg = stream.get_final_message()
        except Exception:
            budget.unrecorded(label, r["model"], turn, bound)
            raise
        total, steps = bd.usage_from_message(msg)
        row = budget.add(label, r["model"], turn, msg.stop_reason, bound, total, steps)
        row.update(message_id=getattr(msg, "id", None), request_id=getattr(msg, "_request_id", None))
        content.extend(msg.content)
        print(f"{label} turn {turn}: stop_reason={msg.stop_reason} searches={total['web_search_requests']} "
              f"cost US${row['cost_usd']:.4f} (bound US${bound:.4f}); run US${budget.spent:.4f}")
        if msg.stop_reason != "pause_turn":
            break
        messages = messages + [{"role": "assistant", "content": msg.content}]
    return content, msg


def top_up_uses(gen: dict, searches: int) -> int:
    """`max_uses` of each top-up request, so that the whole run stays within the search call's `maxUses`."""
    return (gen["calls"]["search"]["maxUses"] - searches) // len(TIER2_CATEGORIES)


def top_up(client, gen: dict, sources: dict, today: dt.date, budget: bd.RunBudget, searches: int,
           write_request) -> tuple[str, list[dict], list[str], dict[str, str]]:
    """One fresh search request per category, after a search call that made only `searches` (PDL-252).

    All categories run: the count does not say which one was skipped. Returns the covered categories' notes and
    results, the failed searches' codes, and each category's outcome. A category is covered when its request ended
    with `end_turn`, notes and a billed search, even if nothing was in its window; any other outcome starts with
    "fell short" and never ends the run. A request goes out only if the write call (`write_request(notes, found)`)
    still fits under the cap after it, with room for one more answer of `maxTokens`. There is no second try and no
    continuation. A timeout ends the top-up, since another one could use up the job's time limit.
    """
    notes, found, failed, outcome = "", [], [], {}
    timed_out = False
    for cat in TIER2_CATEGORIES:
        if timed_out:
            outcome[cat] = "fell short, not sent after a timeout"
            continue
        label = f"search top-up {cat}"
        req = build_search_request(gen, sources, today, cat, top_up_uses(gen, searches))
        write_bound = request_bound(gen, write_request(notes, found), req["max_tokens"])
        try:
            budget.reserve(request_bound(gen, req) + write_bound, f"{label} and the write call")
            content, msg = run_request(client, req, budget, gen, label, 0)
        except bd.BudgetExceeded:
            outcome[cat] = "fell short, not sent, no room under the per-run cap"
            continue
        except Exception as e:  # noqa: BLE001 - only an API error is a category lost; anything else ends the run
            if not is_api_error(e):
                raise
            outcome[cat] = "fell short, API error"
            timed_out = "Timeout" in type(e).__name__
            continue
        results, errors = search_results(content)
        failed += errors
        text, made = final_text(content), budget.turns[-1]["web_search_requests"]
        if not made:
            outcome[cat] = "fell short, no search made"
        elif msg.stop_reason != "end_turn":
            outcome[cat] = f"fell short, stopped with {msg.stop_reason}"
        elif not text.strip():
            outcome[cat] = "fell short, no notes"
        else:
            outcome[cat] = f"{made} search(es)"
            notes, found = f"{notes}\n\n{text}".strip(), found + results
    return notes, found, failed, outcome


def missing_headings(notes: str) -> list[str]:
    heads = {line.strip().strip("#*:_ ").lower() for line in notes.splitlines()}
    return [c for c in TIER2_CATEGORIES if c not in heads]


# ---------------------------------------------------------------- report


def _money(v: float | None) -> str:
    return "—" if v is None else f"US${v:.4f}"


def _top_up_row(outcome: dict[str, str] | None) -> str:
    if outcome is None:
        return "—"  # the run stopped before this was decided, or inside the top-up
    return "; ".join(f"{cat}: {text}" for cat, text in outcome.items()) or "not needed"


def _failed_searches_row(codes: list[str] | None) -> str:
    if not codes:
        return "—" if codes is None else "0"
    return f"{len(codes)} ({', '.join(sorted(set(codes)))})"


def report(metrics: dict) -> str:
    """The job summary and PR text: counts, IDs and costs only."""
    lines = [f"**Run {metrics['date']}:** {metrics['outcome']}", ""]
    if not metrics["turns"]:  # a run stopped before its first request: no calls table, only its header
        lines.append("No API request sent.")
    else:
        lines += ["| Call | Model | Turn | Stop | Input | Output | Cache write | Cache read | Searches | Cost | Bound |",
                  "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for t in metrics["turns"]:
        lines.append(f"| {t['call']} | {t['model']} | {t['turn']} | {t['stop_reason']} | {t['input_tokens']} | "
                     f"{t['output_tokens']} | {t['cache_creation_input_tokens']} | {t['cache_read_input_tokens']} | "
                     f"{t['web_search_requests']} | {_money(t['cost_usd'])} | {_money(t['bound_usd'])} |")
    u = metrics["usage"]
    lines += ["", "| Run total | Value |", "| --- | --- |",
              f"| Input tokens | {u['input_tokens']} |", f"| Output tokens | {u['output_tokens']} |",
              f"| Cache write tokens | {u['cache_creation_input_tokens']} |",
              f"| Cache read tokens | {u['cache_read_input_tokens']} |",
              f"| Searches | {u['web_search_requests']} |",
              f"| Search top-up | {_top_up_row(metrics['search_top_up'])} |",
              f"| Failed searches | {_failed_searches_row(metrics['failed_searches'])} |",
              f"| Estimated cost per run | {_money(metrics['run_cost_usd'])} |",
              f"| Estimated cost per accepted edition | {_money(metrics['cost_per_accepted_edition_usd'])} |",
              f"| Per-run cap | {_money(metrics['cap_usd'])} |",
              f"| Possibly billed, not recorded (failed requests, up to) | {_money(metrics['unrecorded_up_to_usd'])} |",
              f"| Candidates | {metrics['candidates']} |", f"| Search results | {metrics['search_results']} |",
              f"| Items ranked | {metrics['ranked']} |", f"| Items placed | {metrics['placed']} |",
              f"| Items tagged Brasil | {metrics['brazil_placed']} |",
              f"| Discussion question | {'from rank ' + str(metrics['question_rank']) if metrics['question_rank'] else 'none'} |"]
    if metrics["edition_accepted"]:
        lines.append("| Title and summary | "
                     + ("rebuilt by the script from the published items" if metrics["opening_rebuilt"]
                        else "written by the model") + " |")
    if metrics.get("dropped"):
        lines += ["", "| Dropped rank | Category | URL | Reason |", "| --- | --- | --- | --- |"]
        lines += [f"| {d['rank']} | {d.get('categoria') or '—'} | {d.get('url') or '—'} | {d['reason']} |"
                  for d in metrics["dropped"]]
    if metrics.get("link_notes"):
        lines += ["", "Link notes:"] + [f"- rank {n['rank']}: {n['note']}" for n in metrics["link_notes"]]
    if metrics.get("topic_notes"):
        lines += ["", "Topics left out of the title and summary:"]
        lines += [f"- rank {n['rank']}: {n['note']}" for n in metrics["topic_notes"]]
    if metrics.get("subject_notes"):
        lines += ["", "Subjects:"] + [f"- rank {n['rank']}: {n['note']}" for n in metrics["subject_notes"]]
    if metrics.get("brazil_notes"):
        lines += ["", "Brasil:"] + [f"- rank {n['rank']}: {n['note']}" for n in metrics["brazil_notes"]]
    if metrics.get("question_notes"):
        lines += ["", "Discussion question:"] + [f"- rank {n['rank']}: {n['note']}" for n in metrics["question_notes"]]
    if metrics["warnings"]:
        lines += ["", "Warnings:"] + [f"- {w}" for w in metrics["warnings"]]
    lines += ["", f"Prices checked on {metrics['prices_checked']}; message IDs in `metrics.json`."]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- run


def read_key(path: str | None) -> str:
    if path:
        if Path(path).resolve().is_relative_to(ROOT):
            raise RunStopped(EXIT_SETUP, "the key file must live outside the repository")
        key = Path(path).read_text(encoding="utf-8").strip()
    else:
        key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not key:
        raise RunStopped(EXIT_SETUP, "no API key: set ANTHROPIC_API_KEY or pass --key-file")
    return key


def load_candidates(args, today: dt.date | None, sources: dict, used: set[str]) -> tuple[list[dict], dt.date]:
    if args.collect:
        today = today or dt.date.today()
        cands, log = collect.collect(today, sources, collect.load_config(), used, collect.http_fetch(collect.load_config()))
        if log and all("error" in e for e in log):
            raise RunStopped(EXIT_SETUP, "collection: every journal failed")
    else:
        data = load_json(args.candidates)
        recorded = dt.date.fromisoformat(data["today"])
        if today and today != recorded:
            raise RunStopped(EXIT_SETUP, f"--today {today} differs from the candidates' date {recorded}")
        today, cands = recorded, data["candidates"]
    if args.extra_candidates:  # development only: the workflow never passes it
        cands = cands + load_json(args.extra_candidates)["candidates"]
    return cands, today


def selection_metrics(log: list[dict]) -> dict:
    """The dropped items, link, topic, subject, Brasil and question notes of the selection log, for the report: rank, category,
    the URL only when it passed the allow list (as in the log), and the reason; never model text."""
    brazil = [(r, r.get("placed", "")) for r in log if "brasil" in r]
    return {"dropped": [{"rank": r["rank"], "categoria": r.get("categoria"), "url": r.get("url"),
                         "reason": r["dropped"]} for r in log if "dropped" in r],
            "link_notes": [{"rank": r["rank"], "note": r["link"]} for r in log if "link" in r],
            "topic_notes": [{"rank": r["rank"], "note": r["tema"]} for r in log if "tema" in r],
            "subject_notes": [{"rank": r["rank"], "note": r["assuntos"]} for r in log if "assuntos" in r],
            "question_rank": next((r["rank"] for r in log if r.get("pergunta") is True), None),
            "question_notes": [{"rank": r["rank"], "note": r["pergunta"]} for r in log if isinstance(r.get("pergunta"), str)],
            "brazil_placed": sum(1 for r, placed in brazil
                                 if r["brasil"] is True and placed and not placed.startswith("not placed")),
            "brazil_notes": [{"rank": r["rank"], "note": placed if r["brasil"] is True else r["brasil"]}
                             for r, placed in brazil if r["brasil"] is not True or "over the limit" in placed]}


def lower_cap(value: str, config_cap: float) -> float:
    """A per-run cap for one run (the workflow's `cap_usd` dispatch input, F2-09): only ever lower."""
    try:
        cap = float(value)
    except ValueError:
        cap = math.nan
    if not (math.isfinite(cap) and 0 < cap <= config_cap):
        raise RunStopped(EXIT_SETUP, f"--cap-usd must be a number above 0 and at most the config cap "
                                     f"US${config_cap:.2f}; no request sent")
    return cap


def run(args, client=None, links=None) -> int:
    gen = load_json(GENERATION_CONFIG)
    sources = vp.load_config(vp.SOURCES_CONFIG)
    posts = vp.load_config(vp.POSTS_CONFIG)
    warnings: list[str] = []
    cap = gen["budget"]["perRunCapUsd"]
    if getattr(args, "cap_usd", None) is not None:
        cap = lower_cap(args.cap_usd, cap)
        warnings.append(f"per-run cap lowered to US${cap:.2f} for this run (--cap-usd)")
    budget = bd.RunBudget(gen["prices"], cap)
    out = args.out or OUT / dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    metrics: dict = {"date": None, "outcome": "", "turns": budget.turns, "warnings": warnings,
                     "models": {k: gen["calls"][k]["model"] for k in gen["calls"]},
                     "efforts": {k: gen["calls"][k]["effort"] for k in gen["calls"]},
                     "cap_usd": budget.cap, "prices_checked": gen["prices"]["checkedOn"],
                     "candidates": 0, "search_results": 0, "search_top_up": None, "failed_searches": None,
                     "ranked": 0, "placed": 0, "dropped": [], "link_notes": [],
                     "topic_notes": [], "subject_notes": [], "brazil_placed": 0, "brazil_notes": [],
                     "question_rank": None, "question_notes": [],
                     "opening_rebuilt": False,
                     "edition_dropped": None}
    code = EXIT_OK
    started = time.monotonic()
    try:
        try:
            used = collect.used_keys(ROOT / posts["dir"] if args.posts is None else args.posts)
        except collect.UnreadableEdition as e:
            raise RunStopped(EXIT_SETUP, f"an edition cannot be read ({e}); fix it first (make validate-posts)")
        today = args.today
        candidates, today = load_candidates(args, today, sources, used)
        metrics.update(date=today.isoformat(), candidates=len(candidates))
        out.mkdir(parents=True, exist_ok=True)
        (out / "candidates.json").write_text(json.dumps({"today": today.isoformat(), "candidates": candidates},
                                                        ensure_ascii=False, indent=1), encoding="utf-8")
        try:
            gate = gt.Gate.load(today.year + 1)
        except ac.SetupError as e:  # the names check cannot run: stop before any paid call
            raise RunStopped(EXIT_SETUP, f"names check: {e}") from None
        if links is None:
            links = lk.Links(sources)
        if client is None:
            import anthropic

            client = anthropic.Anthropic(api_key=read_key(args.key_file), max_retries=0)  # a retry is unbounded spend

        s = gen["calls"]["search"]
        content, msg = run_request(client, build_search_request(gen, sources, today), budget, gen, "search",
                                   s["maxContinuations"])
        found, failed = search_results(content)
        notes = final_text(msg.content)
        metrics["failed_searches"] = failed

        def keep_search() -> None:
            metrics["search_results"] = len(found)
            (out / "search_results.json").write_text(json.dumps(found, ensure_ascii=False, indent=1), encoding="utf-8")
            if args.keep_notes:
                (out / "search_notes.txt").write_text(notes, encoding="utf-8")

        keep_search()
        searches = sum(t["web_search_requests"] for t in budget.turns)
        if msg.stop_reason != "end_turn" or not notes.strip():
            raise RunStopped(EXIT_SEARCH, f"search call ended with stop_reason={msg.stop_reason} and "
                                          f"{len(notes)} characters of notes; write call not made")

        def write_request(notes: str, found: list[dict]) -> dict:
            return build_write_request(gen, posts, candidates, notes, today, found)

        if searches >= s["minSearches"]:
            metrics["search_top_up"] = {}
        else:
            if searches == 0:  # notes that no search supports
                notes, found = "", []
            first = notes, found
            more, more_found, more_failed, outcome = top_up(
                client, gen, sources, today, budget, searches,
                lambda n, f: write_request(f"{first[0]}\n\n{n}", first[1] + f))
            failed += more_failed
            notes, found = f"{notes}\n\n{more}".strip(), found + more_found
            if more and first[0]:
                try:
                    budget.reserve(request_bound(gen, write_request(notes, found)), "write call with the top-up")
                except bd.BudgetExceeded:
                    notes, found = first
                    outcome = {c: o if o.startswith("fell short") else
                               "fell short, notes left out, no room under the per-run cap" for c, o in outcome.items()}
            metrics["search_top_up"] = outcome
            keep_search()
            if short := [c for c, o in outcome.items() if o.startswith("fell short")]:
                warnings.append(f"{searches} billed search(es) in the search call, and the top-up fell short for: "
                                f"{', '.join(short)}")
            if not notes:
                raise RunStopped(EXIT_SEARCH, "no notes from a billed search, top-up included; write call not made")
        if missing := missing_headings(notes):
            warnings.append(f"search notes have no heading for: {', '.join(missing)}")

        _, msg = run_request(client, write_request(notes, found), budget, gen, "write", 0)
        if msg.stop_reason != "end_turn":
            raise RunStopped(EXIT_NO_EDITION, f"write call ended with stop_reason={msg.stop_reason}; no edition")
        try:
            md, log = edition.build(final_text(msg.content), candidates, sources, posts, gen, used, today,
                                    gate, found, links)
        except edition.InvalidEdition as e:
            log = getattr(e, "log", [])
            metrics.update(ranked=len(log), edition_dropped=str(e), **selection_metrics(log) | {"brazil_placed": 0, "question_rank": None})
            if log:
                (out / "selection.json").write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding="utf-8")
            raise RunStopped(EXIT_NO_EDITION, f"no edition: {e}")
        (out / "selection.json").write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding="utf-8")
        (out / edition.file_name(today)).write_text(md, encoding="utf-8")
        metrics.update(selection_metrics(log))
        metrics.update(ranked=len(log), placed=sum(1 for r in log if r.get("placed") and not r["placed"].startswith("not placed")),
                       outcome=f"edition {edition.file_name(today)} written")
        metrics["opening_rebuilt"] = metrics["placed"] < metrics["ranked"]
    except RunStopped as e:
        code, metrics["outcome"] = e.code, f"stopped: {e.reason}"
    except bd.BudgetExceeded as e:
        code, metrics["outcome"] = EXIT_BUDGET, f"stopped at the per-run cap: {e}"
        warnings.append("per-run cap reached; no edition and no PR")
    except Exception as e:  # noqa: BLE001 - the run ends without an edition and without printing e's text
        if is_api_error(e):
            status = getattr(e, "status_code", None)
            rid = getattr(getattr(e, "response", None), "headers", {}).get("request-id") if status else None
            code, metrics["outcome"] = EXIT_API, f"stopped: API error {type(e).__name__} status={status} request_id={rid}"
        else:
            # The message could quote model text, so only the type and the code location are reported.
            where = "; ".join(f"{Path(f.filename).name}:{f.lineno}" for f in traceback.extract_tb(e.__traceback__)[-3:])
            code, metrics["outcome"] = EXIT_SETUP, f"stopped: internal error {type(e).__name__} at {where}"
    wall = round(time.monotonic() - started, 1)
    accepted = code == EXIT_OK
    metrics.update(usage=budget.usage, run_cost_usd=round(budget.spent, 6), wall_clock_s=wall,
                   unrecorded_up_to_usd=round(budget.unrecorded_usd, 6),
                   cost_per_accepted_edition_usd=round(budget.spent, 6) if accepted else None,
                   edition_accepted=accepted)
    text = report(metrics)
    if out.exists():
        (out / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=1), encoding="utf-8")
        (out / "summary.md").write_text(text, encoding="utf-8")
        if accepted:
            (out / "pr-body.md").write_text(text, encoding="utf-8")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(text)
    for w_ in warnings:
        print(f"::warning::{w_}")
    print(f"generate: {metrics['outcome']}; run cost {_money(budget.spent)}; {wall}s; out: {out}")
    return code


# ---------------------------------------------------------------- offline replies


class ReplayClient:
    """Answers each request in order from recorded replies (`--replies DIR`): no network, no cost.

    DIR holds search.json and write.json, each {"stop_reason", "text", "usage", "results"?}. search.json needs at
    least `minSearches` searches: there is no reply for the top-up requests.
    """

    def __init__(self, folder: Path):
        self.replies = [load_json(folder / "search.json"), load_json(folder / "write.json")]
        self.requests: list[dict] = []
        self.messages = self

    def stream(self, **req):
        self.requests.append(req)
        r = self.replies.pop(0)
        content = []
        if r.get("results"):
            content.append(SimpleNamespace(type="server_tool_use"))
            content.append(SimpleNamespace(type="web_search_tool_result", content=[
                SimpleNamespace(url=x["url"], title=x["title"], page_age=x.get("page_age")) for x in r["results"]]))
        content.append(SimpleNamespace(type="text", text=r["text"]))
        u = r["usage"]
        usage = SimpleNamespace(**{k: u.get(k, 0) for k in bd.USAGE_KEYS[:4]},
                                server_tool_use=SimpleNamespace(web_search_requests=u.get("web_search_requests", 0)))
        msg = SimpleNamespace(id="replay", content=content, stop_reason=r["stop_reason"], usage=usage)

        class _Stream:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def get_final_message(self):
                return msg

        return _Stream()


def main(argv: list[str] | None = None, client=None, links=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    src = p.add_mutually_exclusive_group()
    src.add_argument("--candidates", type=Path, default=collect.DEFAULT_OUT, help="the collector's output")
    src.add_argument("--collect", action="store_true", help="run the collector first (network, free)")
    p.add_argument("--today", type=dt.date.fromisoformat, default=None)
    p.add_argument("--out", type=Path, default=None, help="run folder (default pipeline/out/<UTC stamp>)")
    p.add_argument("--posts", type=Path, default=None, help="editions folder (default from src/config/posts.json)")
    p.add_argument("--key-file", default=None, help="file holding the API key, outside the repository")
    p.add_argument("--keep-notes", action="store_true", help="keep call A's notes (local recorded windows only)")
    p.add_argument("--extra-candidates", type=Path, default=None, help="development only: add these candidates")
    p.add_argument("--replies", type=Path, default=None, help="offline: answer from recorded replies, no API call")
    p.add_argument("--cap-usd", default=None, help="a lower per-run cap for this run only (the low-budget trial)")
    args = p.parse_args(argv)
    if args.replies:  # fictional replies and links: no network either
        client, links = ReplayClient(args.replies), lk.OfflineLinks()
    try:
        return run(args, client, links)
    except RunStopped as e:  # raised before the run folder exists
        print(f"generate: {e.reason}", file=sys.stderr)
        return e.code


if __name__ == "__main__":
    sys.exit(main())
