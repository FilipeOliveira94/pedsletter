"""Run guard of the Generate edition workflow (F2-09): one run date, and no paid step when the day is done.

The first step of the `generate` job, before any network or paid step. It:

1. sets the run date: today in the `timeZone` of src/config/publishing.json (Brasília), which the
   workflow passes to the collector; the candidates file carries it to the generator, which names
   the edition by it, and the publish step checks the name;
2. stops the run when the day's edition is already on `main` (published or withdrawn);
3. stops it when the branch `edition/YYYY-MM-DD` exists (an open, parked or leftover App PR);
4. for a scheduled run only, stops it when an earlier scheduled run of this workflow (a lower run
   number) started the same day, whatever its outcome. Only earlier runs count, so of two runs
   that exist at once (GitHub delayed the first until the backup's time) the first goes on: the
   second cron is a backup for a run GitHub dropped or delayed, not a retry, so each slot makes at
   most one paid run. A manual dispatch skips this check.

A scheduled run is a `schedule` event (GitHub's crons, removed from the workflow on 2026-12-12) or a dispatch with the input
`trigger=schedule` (RUN_TRIGGER), which the external trigger sends (PDL-117, a Cloudflare Worker).
The REST API returns no run inputs, so an earlier such dispatch is recognised by its run-name,
`scheduledDispatchTitle` in src/config/publishing.json. Run numbers are shared by every event of the
workflow, so "the lower number goes on" holds between the Worker's runs and GitHub's.

A stop writes `go=false` and the reason to the job summary and exits 0, so the run ends green with
nothing done. Any API answer it cannot read exits 1 before any paid step (fail closed). It uses the
workflow's read-only token (contents and actions read), never the App token or the API key.

Usage: python3 pipeline/run_guard.py   (env: GITHUB_TOKEN, GITHUB_REPOSITORY, GITHUB_EVENT_NAME,
GITHUB_RUN_NUMBER, GITHUB_OUTPUT; RUN_TRIGGER, GITHUB_STEP_SUMMARY and GITHUB_API_URL when set)
Exit codes: 0 verdict written (go=true or go=false); 1 API error; 2 setup error (including a
RUN_TRIGGER other than empty, `manual` or `schedule`).
Standard library only.
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))

import publish  # noqa: E402

load_config = publish.load_config


@dataclass
class Verdict:
    date: str
    go: bool
    reason: str = ""


def run_date(now: dt.datetime, tz: str) -> dt.date:
    return now.astimezone(ZoneInfo(tz)).date()


def branch_exists(gh: publish.GitHub, branch: str) -> bool:
    status, data = gh.request("GET", f"/repos/{gh.repo}/git/ref/heads/{quote(branch)}")
    if status not in (200, 404):
        raise publish._fail(f"look for the branch {branch}", status, data)
    return status == 200


TRIGGERS = ("", "manual", "schedule")  # RUN_TRIGGER: empty on a `schedule` event (no cron left since 2026-12-12), else the dispatch input


def is_scheduled(event: str, trigger: str) -> bool:
    return event == "schedule" or (event == "workflow_dispatch" and trigger == "schedule")


def counts_as_scheduled(r: dict, marker: str) -> bool:
    """An earlier run that counts: a `schedule` event, or a dispatch whose run-name is the marker."""
    return r.get("event") == "schedule" or (r.get("event") == "workflow_dispatch" and r.get("display_title") == marker)


def earlier_scheduled_run(gh: publish.GitHub, workflow: str, date: dt.date, tz: str, own_run: int,
                          marker: str) -> int | None:
    """The number of a scheduled run of `workflow` (a `schedule` event or a dispatch titled `marker`)
    created on `date` in `tz` with a lower run number than `own_run` (GitHub numbers a workflow's
    runs 1, 2, 3... across events), or None."""
    start = dt.datetime.combine(date, dt.time(), ZoneInfo(tz)).astimezone(dt.timezone.utc)
    created = quote(">=" + start.strftime("%Y-%m-%dT%H:%M:%SZ"), safe="")
    status, data = gh.request("GET", f"/repos/{gh.repo}/actions/workflows/{quote(workflow)}/runs"
                                     f"?created={created}&per_page=100")
    runs = data.get("workflow_runs")
    if status != 200 or not isinstance(runs, list):
        raise publish._fail(f"list the scheduled runs of {workflow}", status, data)
    for r in runs:
        try:
            when = dt.datetime.fromisoformat(str(r["created_at"]).replace("Z", "+00:00"))
            number = int(r["run_number"])
        except (KeyError, TypeError, ValueError):
            raise publish.Stop(f"a run of {workflow} has no readable run number or creation time")
        if number < own_run and counts_as_scheduled(r, marker) and run_date(when, tz) == date:
            return number
    return None


def check(gh: publish.GitHub, cfg: dict, posts_dir: str, now: dt.datetime, event: str, own_run: int,
          trigger: str = "") -> Verdict:
    date = run_date(now, cfg["timeZone"])
    day = date.isoformat()
    path = f"{posts_dir}/{publish.edition_name(day)}"
    if publish.edition_on_base(gh, cfg["baseBranch"], path):
        return Verdict(day, False, f"{path} is already on {cfg['baseBranch']}")
    branch = cfg["branchPrefix"] + day
    if branch_exists(gh, branch):
        return Verdict(day, False, f"the branch {branch} exists (an edition PR, or a branch left by an earlier run)")
    if is_scheduled(event, trigger):
        number = earlier_scheduled_run(gh, cfg["workflowFile"], date, cfg["timeZone"], own_run,
                                       cfg["scheduledDispatchTitle"])
        if number is not None:
            return Verdict(day, False, f"scheduled run #{number} already ran on {day} (dispatch by hand to run again)")
    return Verdict(day, True)


def main(argv: list[str] | None = None, env: dict | None = None, gh: publish.GitHub | None = None,
         now: dt.datetime | None = None) -> int:
    env = os.environ if env is None else env
    argparse.ArgumentParser(description=__doc__.split("\n")[0]).parse_args(argv)
    keys = ("GITHUB_TOKEN", "GITHUB_REPOSITORY", "GITHUB_EVENT_NAME", "GITHUB_RUN_NUMBER", "GITHUB_OUTPUT")
    missing = [k for k in keys if not env.get(k, "").strip()]
    if missing or not env["GITHUB_RUN_NUMBER"].isdigit():
        print(f"::error::run guard: {', '.join(missing) or 'GITHUB_RUN_NUMBER'} not set; nothing runs")
        return 2
    trigger = env.get("RUN_TRIGGER", "")
    if trigger not in TRIGGERS:
        print("::error::run guard: RUN_TRIGGER must be empty, manual or schedule; nothing runs")
        return 2
    cfg = load_config()
    posts_dir = load_config(publish.POSTS_CONFIG)["dir"]
    gh = gh or publish.GitHub(env.get("GITHUB_API_URL") or cfg["apiUrl"], env["GITHUB_REPOSITORY"], env["GITHUB_TOKEN"])
    try:
        verdict = check(gh, cfg, posts_dir, now or dt.datetime.now(dt.timezone.utc), env["GITHUB_EVENT_NAME"],
                        int(env["GITHUB_RUN_NUMBER"]), trigger)
    except publish.Stop as e:
        print(f"::error::run guard: {e}; nothing runs")
        return 1
    with open(env["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
        f.write(f"date={verdict.date}\ngo={'true' if verdict.go else 'false'}\n")
    if verdict.go:
        print(f"run guard: run date {verdict.date}; no edition yet, the run goes on")
    else:
        print(f"run guard: {verdict.reason}; nothing to do")
        if env.get("GITHUB_STEP_SUMMARY"):
            with open(env["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
                f.write(f"## Generation skipped\n\nRun date {verdict.date}: {verdict.reason}; nothing to do.\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
