"""Validate the frontmatter of every edition before it reaches `main` (F2-01).

Rules, from ADR-003 and the F2-01 acceptance:

- the file is named `YYYY-MM-DD-resumo.md` and its `data` is that date;
- `titulo` and `resumo` are non-empty text, `data` a date, `tags` (optional) a
  list of text;
- `status` is one of the values in `src/config/posts.json`; `status: retirado`
  needs a non-empty `motivoRetirada`;
- `artigos` is a non-empty list; each item has non-empty text `titulo`,
  `fonte`, `url`, `tipo` and `acesso`, a `categoria` from
  `src/config/posts.json`, and an optional date `publicadoEm`;
- each `url` is `https://`, with no user, password, port, backslash or `.`/`..`
  path segment (raw or percent-encoded), on a plain DNS host that
  `src/config/sources.json` allows (ADR-001).

Every error names the file and the field, for example
`2026-12-01-resumo.md: artigos[2].url: missing`. The generation job (F2-12,
F2-13) calls `validate_post` on its own output before any push; CI runs this
script on the PR.

Run: make validate-posts  (exit 0 when every file passes, 1 otherwise)
"""

from __future__ import annotations

import datetime as dt
import json
import re
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

import yaml

ROOT = Path(__file__).resolve().parent.parent
POSTS_CONFIG = ROOT / "src/config/posts.json"
SOURCES_CONFIG = ROOT / "src/config/sources.json"

FILE_NAME = re.compile(r"^(\d{4}-\d{2}-\d{2})-resumo\.md$")
FRONTMATTER = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n?", re.DOTALL)
ITEM_TEXT_FIELDS = ("titulo", "fonte", "url", "tipo", "acesso")
# A plain DNS name: lowercase labels of letters, digits and inner hyphens, with
# no trailing dot. Rejects `\`, `%` and anything else a browser could read as
# a different host (`https://evil.com\.who.int/` opens evil.com).
HOST = re.compile(r"^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9-]{2,63}$")


def load_config(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _is_text(value: object) -> bool:
    return isinstance(value, str) and value.strip() != ""


def _as_date(value: object) -> dt.date | None:
    """A YAML date or datetime, or an ISO date string (Astro coerces both)."""
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    if isinstance(value, str):
        try:
            return dt.date.fromisoformat(value.strip()[:10])
        except ValueError:
            return None
    return None


def host_allowed(host: str, path: str, sources: dict) -> bool:
    """Whether a lowercase host and a path fall on an ADR-001 source."""
    if host in sources["tier1"]["hosts"]:
        return True
    for entry in sources["tier2"]:
        domain = entry["domain"]
        if "/" in domain:
            scope = "/" + domain.split("/", 1)[1]
            if host == entry["host"] and (path == scope or path.startswith(scope + "/")):
                return True
        elif host == domain or host.endswith("." + domain):
            return True
    return False


def check_url(url: str, sources: dict) -> str | None:
    """The reason a URL is refused, or None when it is allowed."""
    if any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in url):
        return "has whitespace or a control character"
    if "\\" in url:
        return "has a backslash"
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return "is not a valid URL"
    if parts.scheme != "https":
        return "must start with https://"
    if parts.username is not None or parts.password is not None or port is not None:
        return "must have no user, password or port"
    host = parts.hostname or ""
    if not HOST.fullmatch(host):
        return f"host {host or '(none)'} is not a plain DNS name"
    # A browser collapses . and .. segments, so /saude/../x leaves the scope.
    if any(seg in (".", "..") for seg in unquote(parts.path).split("/")):
        return "has a . or .. path segment"
    if not host_allowed(host, parts.path, sources):
        return f"host {host or '(none)'} is not an ADR-001 source (src/config/sources.json)"
    return None


def validate_post(name: str, fm: object, posts: dict, sources: dict) -> list[str]:
    """Every error in one edition's frontmatter, each prefixed with the file name."""
    errors: list[str] = []

    def err(field: str, message: str) -> None:
        errors.append(f"{name}: {field}: {message}")

    match = FILE_NAME.match(name)
    if not match:
        errors.append(f"{name}: file name must be YYYY-MM-DD-resumo.md")
    if not isinstance(fm, dict):
        errors.append(f"{name}: frontmatter must be a YAML mapping")
        return errors

    for field in ("titulo", "resumo"):
        if field not in fm:
            err(field, "missing")
        elif not _is_text(fm[field]):
            err(field, "must be non-empty text")

    if "data" not in fm:
        err("data", "missing")
    else:
        when = _as_date(fm["data"])
        if when is None:
            err("data", "must be a date (YYYY-MM-DD)")
        elif match and when.isoformat() != match.group(1):
            err("data", f"{when.isoformat()} does not match the file name date {match.group(1)}")

    tags = fm.get("tags")
    if tags is not None and not (isinstance(tags, list) and all(_is_text(t) for t in tags)):
        err("tags", "must be a list of non-empty text")

    status = fm.get("status")
    if "status" not in fm:
        err("status", "missing")
    elif status not in posts["status"]:
        err("status", f"must be one of {', '.join(posts['status'])}")
    if status == "retirado" and not _is_text(fm.get("motivoRetirada")):
        err("motivoRetirada", "required when status is retirado")
    elif fm.get("motivoRetirada") is not None and not isinstance(fm["motivoRetirada"], str):
        err("motivoRetirada", "must be text")

    if "artigos" not in fm:
        err("artigos", "missing")
        return errors
    artigos = fm["artigos"]
    if not isinstance(artigos, list) or not artigos:
        err("artigos", "must be a non-empty list")
        return errors

    for i, item in enumerate(artigos):
        at = f"artigos[{i}]"
        if not isinstance(item, dict):
            err(at, "must be a mapping")
            continue
        for field in ITEM_TEXT_FIELDS:
            if field not in item:
                err(f"{at}.{field}", "missing")
            elif not _is_text(item[field]):
                err(f"{at}.{field}", "must be non-empty text")
        if "categoria" not in item:
            err(f"{at}.categoria", "missing")
        elif item["categoria"] not in posts["categorias"]:
            err(f"{at}.categoria", f"must be one of {', '.join(posts['categorias'])}")
        if item.get("publicadoEm") is not None and _as_date(item["publicadoEm"]) is None:
            err(f"{at}.publicadoEm", "must be a date (YYYY-MM-DD)")
        url = item.get("url")
        if _is_text(url):
            reason = check_url(url, sources)
            if reason:
                err(f"{at}.url", reason)
    return errors


def validate_file(path: Path, posts: dict, sources: dict) -> list[str]:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return [f"{path.name}: cannot read: {exc}"]
    block = FRONTMATTER.match(text)
    if not block:
        return [f"{path.name}: no frontmatter between --- lines at the top"]
    try:
        fm = yaml.safe_load(block.group(1))
    except yaml.YAMLError as exc:
        return [f"{path.name}: frontmatter is not valid YAML: {exc}"]
    return validate_post(path.name, fm, posts, sources)


def main(argv: list[str]) -> int:
    posts = load_config(POSTS_CONFIG)
    sources = load_config(SOURCES_CONFIG)
    folder = Path(argv[0]) if argv else ROOT / posts["dir"]
    files = sorted(folder.glob("*.md")) if folder.is_dir() else []
    errors = [e for f in files for e in validate_file(f, posts, sources)]
    for line in errors:
        print(line, file=sys.stderr)
    if errors:
        print(f"validate-posts: {len(errors)} error(s) in {folder}", file=sys.stderr)
        return 1
    print(f"validate-posts: {len(files)} file(s) OK in {folder}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
