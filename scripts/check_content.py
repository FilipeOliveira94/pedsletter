"""The pre-push gate's content checks again, on the PR (F2-13).

The generation job checks each item before any push (`pipeline/gate.py`,
`pipeline/links.py`); this script repeats on the edition files what they alone,
plus free public lookups, can show:

- offline, every edition in `src/content/posts/` that is not withdrawn: each body
  section maps to one frontmatter item by its `Fonte: <url>` line, and each item
  and the edition title and summary pass the raw HTML, dose and tier 2
  number checks (a number in a tier 2 `titulo` is only named in a note, unless it
  is the year the item's address ends in: the source title any other must come
  from is not in the PR);
- offline too, every reader comment, in withdrawn editions as well, since their
  files are public (PDL-160): its shape (`validate_posts.comment_errors`) and
  what it may not hold (`pipeline/comments.py`); the approved answers to the
  edition's discussion question get the same check;
- offline too, the discussion question (PDL-165): its shape in every edition, and
  in one that is not withdrawn the job's own check (`pipeline/question.py`);
- with `--online-since REF`, for the editions added or changed since REF (CI
  passes the PR merge commit's first parent): the link checks, and each journal
  article's numbers against its abstract fetched again from PubMed (the PMID of
  a PubMed URL, or `esearch <doi>[doi]` for a doi.org URL).

Not repeated here: grounding, and a tier 2 `titulo`'s numbers (PDL-153, except the year its address ends in,
PDL-236), against the run's candidates and search results,
which are not in the PR; the job is the only place it runs. The names check runs
in the `authorship` job (F1-06) over the whole repository and the built site.

With `--staged` it reads the staged editions of this checkout instead of the
folder, offline: the pre-commit hook runs it, so a blocked comment never reaches
a commit.

Output names the file, the item and the check, never the text that failed.
Exit 0 when every edition passes, 1 on a finding, 2 on a setup error.

Run: make content-check [CONTENT_ARGS="--online-since origin/main"]
"""

from __future__ import annotations

import argparse
import datetime as dt
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import unquote, urlsplit

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "pipeline"))

import authorship_check as ac  # noqa: E402
import comments as cm  # noqa: E402
import edition  # noqa: E402
import gate as gt  # noqa: E402
import links as lk  # noqa: E402
import question as qn  # noqa: E402
import validate_posts as vp  # noqa: E402

LABELS = {label: key for key, label in edition.BODY_FIELDS}
BODY_LINE = re.compile(r"^\*\*(.+?):\*\* (.*)$")
FONTE = re.compile(r"^Fonte: <(.+)>$")
UNESCAPE = re.compile(r"\\(.)")  # the generator escapes Markdown characters with a backslash
NO_NAMES = ac.Rules(terms=(), names=())  # names: the authorship job
SOURCES = vp.load_config(vp.SOURCES_CONFIG)


def unescape(text: str) -> str:
    return UNESCAPE.sub(r"\1", text)


def body_of(text: str) -> str:
    m = vp.FRONTMATTER.match(text)
    return text[m.end():] if m else ""


def parse_body(body: str) -> tuple[str, list[dict], list[str]]:
    """(opening text, sections, problems). Each section: heading, its labelled fields, its URL."""
    opening: list[str] = []
    sections: list[dict] = []
    problems: list[str] = []
    for line in body.splitlines():
        line = line.strip()
        if line.startswith("## "):
            sections.append({"heading": unescape(line[3:]), "fields": {}, "url": None})
            continue
        if not line:
            continue
        if not sections:
            opening.append(unescape(line))
            continue
        s = sections[-1]
        if (m := FONTE.match(line)) and s["url"] is None:
            s["url"] = m.group(1)
        elif (m := BODY_LINE.match(line)) and m.group(1) in LABELS and LABELS[m.group(1)] not in s["fields"]:
            s["fields"][LABELS[m.group(1)]] = unescape(m.group(2))
        else:  # including a second Fonte or label line, which the site would show unchecked
            problems.append(f"section {len(sections)}: a line outside the generated format")
    return " ".join(opening), sections, problems


def items_with_text(fm: dict, body: str) -> tuple[list[dict], list[str]]:
    """Each frontmatter item with its body fields, matched by URL; and the mapping problems. The
    opening must be the frontmatter `resumo` and each heading its item's `titulo`, as the generator
    writes them, so the checks on those fields cover the text the site shows."""
    opening, sections, problems = parse_body(body)
    if opening != edition.one_line(str(fm.get("resumo") or "")):
        problems.append("the opening paragraph differs from resumo")
    by_url = {s["url"]: s for s in sections if s["url"]}
    if len(by_url) != len(sections):
        problems.append("a section has no Fonte line, or two sections share one")
    items = []
    for i, it in enumerate(fm["artigos"]):
        s = by_url.pop(it.get("url"), None)
        if s is None:
            problems.append(f"artigos[{i}]: no body section with its URL")
            continue
        if s["heading"] != edition.one_line(str(it.get("titulo") or "")):
            problems.append(f"artigos[{i}]: body heading differs from titulo")
            continue
        missing = [k for k, _ in edition.BODY_FIELDS if k not in s["fields"]]
        if missing:
            problems.append(f"artigos[{i}]: body section lacks {', '.join(missing)}")
            continue
        items.append({**{k: str(it.get(k) or "") for k in ("categoria", "titulo", "tipo", "fonte", "url")},
                      **s["fields"]})
    if by_url:
        problems.append(f"{len(by_url)} body section(s) map to no item")
    return items, problems


def check_comments(name: str, fm: dict, body: str, check: cm.CommentCheck) -> list[str]:
    """Findings on the edition's reader comments (PDL-160) and on the answers to its question (PDL-165): the item
    and the comment by position, never the text."""
    findings = [f"{name}: {e}" for e in vp.comment_errors(fm)]
    sections = {s["url"]: s for s in parse_body(body)[1]}
    question = fm["pergunta"] if isinstance(fm.get("pergunta"), dict) else {}
    texts = {}  # an item's address -> its published text
    lists = [("pergunta", question, question.get("url"))]
    for i, it in enumerate(fm["artigos"]):
        if not isinstance(it, dict):
            continue
        s = sections.get(it.get("url"), {"fields": {}})
        texts[str(it.get("url"))] = " ".join([*(str(it.get(k) or "") for k in ("titulo", "fonte", "tipo")), *s["fields"].values()])
        lists.append((f"artigos[{i}]", it, it.get("url")))
    for at, holder, url in lists:
        found = holder.get("comentarios")
        for n, c in enumerate(found if isinstance(found, list) else []):
            if isinstance(c, dict) and isinstance(c.get("texto"), str) and (why := check.reason(c["texto"], texts.get(str(url), ""))):
                findings.append(f"{name}: {at}.comentarios[{n}]: {why}")
    return findings


def question_reason(fm: dict, items: list[dict], gate: gt.Gate) -> str | None:
    """Why the discussion question cannot be published (PDL-165), or None: the job's check, on the same item text."""
    question = fm.get("pergunta")
    if not isinstance(question, dict):  # absent, or an error of vp.question_errors
        return None
    about = next((it for it in items if it["url"] == question.get("url")), None)
    if about is None:
        return "its url is no item's"
    return qn.QuestionCheck.load().reason(question.get("texto"), qn.item_text(about), gate)


def article_record(url: str, links: lk.Links) -> tuple[str | None, dict | None]:
    """(reason, PubMed record) for a journal article URL: doi.org (DOI checked, PMID by esearch) or PubMed."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if host in vp.DOI_HOSTS:
        doi = unquote(parts.path[1:])
        if why := links.doi(doi):
            return why, None
        why, pmid = links.pmid_for_doi(doi)
        if why:
            return why, None
    elif host == vp.PUBMED_HOST and (m := vp.PUBMED_PATH.fullmatch(parts.path)):
        pmid = m.group(1)
    else:
        return "a journal article URL must be doi.org or PubMed", None
    return links.record(pmid)


def check_edition(name: str, text: str, links: lk.Links | None) -> tuple[list[str], list[str]]:
    """(findings, notes) for one edition; `links` None is the offline check."""
    fm = yaml.safe_load(vp.FRONTMATTER.match(text).group(1))
    when = vp._as_date(fm.get("data")) or dt.date.today()
    gate = gt.Gate.load(when.year + 1, rules=NO_NAMES)
    items, problems = items_with_text(fm, body_of(text))
    findings = [f"{name}: {p}" for p in problems]
    notes: list[str] = []
    sources: list[str] | None = [] if links else None
    for i, it in enumerate(items):
        source = None
        if links:
            if it["categoria"] == "artigo":
                why, rec = article_record(it["url"], links)
                source = gt.article_source(rec) if rec else None
                if sources is not None and source:
                    sources.append(source)
            elif why := vp.check_url(it["url"], SOURCES):  # never fetch an off-list URL
                why = f"url {why}"
            else:
                why, note = links.page(it["url"])
                if note:
                    notes.append(f"{name}: artigos[{i}]: {note}")
            if why:
                findings.append(f"{name}: artigos[{i}]: link: {why}")
                continue
        if why := gate.content_reason(it, source, None):
            findings.append(f"{name}: artigos[{i}]: content: {why}")
        elif it["categoria"] != "artigo" and gt.title_ungrounded(it["titulo"], (), gate.max_year, it["url"]):
            notes.append(f"{name}: artigos[{i}]: number in a tier 2 titulo, checked only by the generation job")
    if why := gate.edition_reason(fm, sources):
        findings.append(f"{name}: edition fields: {why}")
    if why := question_reason(fm, items, gate):
        findings.append(f"{name}: pergunta: {why}")
    return findings, notes


def changed_since(ref: str, folder: Path) -> set[str]:
    out = subprocess.run(["git", "diff", "--name-only", "--diff-filter=AMR", ref, "HEAD", "--", str(folder)],
                         capture_output=True, text=True, check=True, cwd=ROOT).stdout
    return {Path(p).name for p in out.splitlines() if p.endswith(".md")}


def write_staged(folder: Path) -> None:
    """The staged version of each added or changed edition, under its own name."""
    posts = vp.load_config(vp.POSTS_CONFIG)["dir"]
    names = subprocess.run(["git", "diff", "--cached", "--name-only", "-z", "--diff-filter=ACMRT", "--", posts],
                           capture_output=True, check=True, cwd=ROOT).stdout.decode("utf-8")
    for path in filter(None, names.split("\0")):
        blob = subprocess.run(["git", "cat-file", "blob", f":{path}"], capture_output=True, check=True, cwd=ROOT).stdout
        (folder / Path(path).name).write_bytes(blob)


def main(argv: list[str] | None = None, links: lk.Links | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("folder", nargs="?", type=Path, default=None)
    p.add_argument("--online-since", default=None, help="git ref: editions changed since it get the network checks")
    p.add_argument("--online", nargs="*", default=None, help="file names to check online (tests)")
    p.add_argument("--staged", action="store_true", help="the staged editions instead of the folder, offline (pre-commit hook)")
    args = p.parse_args(argv)
    if args.staged:
        if args.folder or args.online_since or args.online is not None:
            p.error("--staged takes no folder and no network check")
        with tempfile.TemporaryDirectory() as tmp:
            try:
                write_staged(Path(tmp))
            except (subprocess.CalledProcessError, OSError, UnicodeDecodeError) as e:
                print(f"content-check: cannot read the staged editions ({type(e).__name__})", file=sys.stderr)
                return 2
            return main([tmp])
    posts = vp.load_config(vp.POSTS_CONFIG)
    folder = args.folder or ROOT / posts["dir"]
    try:
        online = set(args.online or []) | (changed_since(args.online_since, folder) if args.online_since else set())
    except (subprocess.CalledProcessError, OSError) as e:
        print(f"content-check: cannot list the changed editions ({type(e).__name__})", file=sys.stderr)
        return 2
    if online and links is None:
        links = lk.Links(vp.load_config(vp.SOURCES_CONFIG))
    findings: list[str] = []
    comment_check = cm.CommentCheck.load()
    files = sorted(folder.glob("*.md")) if folder.is_dir() else []
    for f in files:
        fm, problem = vp.read_frontmatter(f)
        if problem:
            findings.append(problem)
            continue
        if not isinstance(fm, dict) or not isinstance(fm.get("artigos"), list):
            findings.append(f"{f.name}: no artigos list (make validate-posts)")
            continue
        text = f.read_text(encoding="utf-8")
        findings += [f"{f.name}: {e}" for e in vp.question_errors(fm)]
        findings += check_comments(f.name, fm, body_of(text), comment_check)
        if fm.get("status") == "retirado":
            continue
        got, notes = check_edition(f.name, text, links if f.name in online else None)
        findings += got
        for n in notes:
            print(f"note: {n}")
    for line in findings:
        print(line, file=sys.stderr)
    if findings:
        print(f"content-check: {len(findings)} finding(s) in {folder}", file=sys.stderr)
        return 1
    print(f"content-check: {len(files)} file(s) OK in {folder} ({len(online & {f.name for f in files})} checked online)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
