"""Opens one `gate-drop` GitHub issue for a run that dropped an item or the edition (F2-19).

Runs in the `report` job of the Generate edition workflow, only when the
`generate` job said it dropped something. It reads `metrics.json` from the run
folder that job uploaded and opens one issue with the App token (issues write
only): the run date and link, whether the edition was written, and per drop the
rank, category, URL, check and reason. Never model text, a summary or an abstract:
the reasons are the gate's fixed strings, which name the check and the field.
The one reason that quotes a run value, the host of a URL the allow list refused
(`scripts/validate_posts.py`), is a URL the model chose: its host is replaced.

A URL is shown only when it is a plain https URL (the edition's safe-URL rule)
that passes the F1-06 names check on its own; otherwise "—". The selection log
already keeps a URL only after it passed that check; this is the backstop.

The title and body go through the names check (`AUTHORSHIP_BLOCKED_NAMES`)
just before they are sent. Any finding, or no names to check with, sends
nothing; the job summary says why, naming only the line and the list position.

The token comes from `BOT_TOKEN` and goes only into the Authorization header.

Usage: python3 pipeline/drop_report.py --run-dir DIR [--dry-run]
  (env: BOT_TOKEN, GITHUB_REPOSITORY, GITHUB_SERVER_URL, GITHUB_RUN_ID, AUTHORSHIP_BLOCKED_NAMES;
  GITHUB_API_URL and GITHUB_STEP_SUMMARY when set). --dry-run prints the title and body
  after the names check and sends nothing; it needs no token.
Exit codes: 0 issue opened, or no drops; 1 names check failed, unreadable run or API error;
2 setup error. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "pipeline"))

import authorship_check as ac  # noqa: E402
import publish  # noqa: E402

POSTS_CONFIG = ROOT / "src/config/posts.json"
# The same characters as edition.SAFE_URL (a test keeps them equal); edition.py needs PyYAML, this job does not.
SAFE_URL = re.compile(r"[A-Za-z0-9\-._~:/?#@!$&()*+,;=%]+")
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
MODEL_HOST = re.compile(r"\bhost \S+ is ")
REPO = re.compile(r"[\w.-]+/[\w.-]+")
CHECKS = ("schema", "url", "grounding", "content", "link", "edition fields")
TRIAGE = ('Triage: judge each drop a correct or a wrong block (docs/operations.md, "Triage after each run"). '
          "Close this issue when every block is correct; on a wrong block, link the new roadmap issue here.")


def split_reason(reason: str, default: str = "selection") -> tuple[str, str]:
    """(check, reason): the gate's prefix, or `default` for the reasons that carry none."""
    for check in CHECKS:
        if reason.startswith(check + ": "):
            return check, reason[len(check) + 2:]
    return default, reason


def cell(text: str) -> str:
    """A reason as a code span in a table cell: no Markdown, no `#n` reference, no broken row, no model host."""
    text = " ".join(MODEL_HOST.sub("host (not shown) is ", text).replace("`", "'").replace("|", "\\|").split())
    return f"`{text}`" if text else "—"


def safe_url(url: object, rules: ac.Rules) -> str | None:
    if not isinstance(url, str) or not url.startswith("https://") or not SAFE_URL.fullmatch(url):
        return None
    return None if ac.scan_text(url, "url", rules) else url


def rows(metrics: dict, categorias: list[str], rules: ac.Rules) -> list[str]:
    out = []
    for d in metrics.get("dropped") or []:
        check, why = split_reason(str(d.get("reason", "")))
        cat = d.get("categoria") if d.get("categoria") in categorias else "—"
        url = safe_url(d.get("url"), rules)
        rank = d.get("rank") if isinstance(d.get("rank"), int) else "—"
        out.append(f"| {rank} | {cat} | {f'<{url}>' if url else '—'} | {check} | {cell(why)} |")
    if metrics.get("edition_dropped"):
        check, why = split_reason(str(metrics["edition_dropped"]), "edition")
        out.append(f"| — | edition | — | {check} | {cell(why)} |")
    return out


def render(metrics: dict, run_url: str, table: list[str]) -> tuple[str, str]:
    date = str(metrics.get("date"))
    if not DATE.fullmatch(date):
        raise publish.Stop("metrics.json has no run date")
    edition = "written" if metrics.get("edition_accepted") is True else "not written"
    body = "\n".join([f"Run of {date}: {run_url}", "", f"Edition: {edition}", "",
                      "| Rank | Category | URL | Check | Reason |", "| --- | --- | --- | --- | --- |",
                      *table, "", TRIAGE, ""])
    return f"Gate drops: run {date}", body


def summarize(path: Path | None, line: str) -> None:
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"\n**Drop report:** {line}\n")


def report(gh: publish.GitHub | None, run_dir: Path, run_url: str, rules: ac.Rules,
           summary: Path | None = None, label: str = "gate-drop") -> int:
    """Opens the issue (or, with gh None, prints it). Returns the exit code."""
    try:
        try:
            metrics = json.loads((run_dir / "metrics.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise publish.Stop(f"no readable metrics.json in {run_dir}") from None
        table = rows(metrics, json.loads(POSTS_CONFIG.read_text(encoding="utf-8"))["categorias"], rules)
        if not table:
            print("drop-report: no drops; no issue")
            summarize(summary, "no drops; no issue opened.")
            return 0
        title, body = render(metrics, run_url, table)
        if found := ac.scan_text(title + "\n" + body, "issue", rules):
            where = "; ".join(f"{'title' if f.line == 1 else f'body line {f.line - 1}'} {f.kind} #{f.index}"
                              for f in found)
            print(f"::error::drop-report: names check failed ({where}); no issue opened")
            summarize(summary, f"names check failed ({where}); no issue opened. Triage this run from its summary.")
            return 1
        if gh is None:
            print(title, body, sep="\n\n")
            return 0
        status, data = gh.request("POST", f"/repos/{gh.repo}/issues", {"title": title, "body": body,
                                                                       "labels": [label]})
        if status != 201:
            raise publish.Stop(f"open the issue: HTTP {status} {str(data.get('message', ''))[:200]}".rstrip())
        print(f"drop-report: opened {data.get('html_url')}")
        if label not in {str(lb.get("name")) for lb in data.get("labels") or [] if isinstance(lb, dict)}:
            print(f"::warning::drop-report: issue #{data.get('number')} has no {label} label; "
                  f"create it (docs/accounts.md)")
        summarize(summary, f"opened issue #{data.get('number')} ({len(table)} drop(s)).")
        return 0
    except publish.Stop as e:
        print(f"::error::drop-report: {e}")
        summarize(summary, f"no issue opened: {e}")
        return 1


def main(argv: list[str] | None = None, env: dict | None = None, opener=None) -> int:
    env = os.environ if env is None else env
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--run-dir", type=Path, required=True)
    ap.add_argument("--dry-run", action="store_true", help="print the title and body; send nothing")
    args = ap.parse_args(argv)
    try:
        rules = ac.load_rules(env)
    except ac.SetupError as e:
        print(f"::error::drop-report: names check: {e}; no issue opened")
        return 2
    if args.dry_run:
        return report(None, args.run_dir, "(run link)", rules)
    need = ("BOT_TOKEN", "GITHUB_REPOSITORY", "GITHUB_SERVER_URL", "GITHUB_RUN_ID")
    if missing := [k for k in need if not env.get(k, "").strip()]:
        print(f"::error::drop-report: {', '.join(missing)} not set; no issue opened")
        return 2
    server, repo, run_id = env["GITHUB_SERVER_URL"].rstrip("/"), env["GITHUB_REPOSITORY"], env["GITHUB_RUN_ID"]
    if not (server.startswith("https://") and SAFE_URL.fullmatch(server) and REPO.fullmatch(repo)
            and run_id.isascii() and run_id.isdigit()):
        print("::error::drop-report: GITHUB_SERVER_URL, GITHUB_REPOSITORY or GITHUB_RUN_ID is malformed; "
              "no issue opened")
        return 2
    cfg = publish.load_config()
    gh = publish.GitHub(env.get("GITHUB_API_URL") or cfg["apiUrl"], repo, env["BOT_TOKEN"])
    if opener is not None:
        gh.opener = opener
    summary = Path(env["GITHUB_STEP_SUMMARY"]) if env.get("GITHUB_STEP_SUMMARY") else None
    return report(gh, args.run_dir, f"{server}/{repo}/actions/runs/{run_id}", rules, summary,
                  cfg["dropReportLabel"])


if __name__ == "__main__":
    sys.exit(main())
