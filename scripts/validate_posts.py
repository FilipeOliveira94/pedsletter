"""Validate the frontmatter of every edition before it reaches `main` (F2-01).

Rules, from ADR-003 and the F2-01 acceptance:

- the file is named `YYYY-MM-DD-resumo.md` and its `data` is that date;
- `titulo` and `resumo` are non-empty text, `data` a date;
- `status` is one of the values in `src/config/posts.json`; `status: retirado`
  needs a non-empty `motivoRetirada`;
- `artigos` is a non-empty list; each item has non-empty text `titulo`,
  `fonte`, `url`, `tipo` and `acesso`, a `categoria` from
  `src/config/posts.json`, and an optional date `publicadoEm`;
- an item's `assuntos` (optional, PDL-180) is a list of one to `maxAssuntos`
  different subjects from `src/config/posts.json`, spelled as there. An
  edition-level `tags`, which editions had before it, is ignored;
- an item's `brasil` (optional, PDL-154) is `true`, on an `artigo` only: the study
  was done in Brazil;
- an item's `comentarios` (optional; PDL-160) is a non-empty list of comments,
  each with `texto` (one paragraph, up to `maxCaracteres`) and an optional `uf`
  from `src/config/comments.json`, and no other key; a key that looks like
  `comentarios` misspelled or in another place is an error, since its text would
  reach the repository unchecked (what the text may hold is
  `pipeline/comments.py`);
- the edition's `pergunta` (optional, PDL-165) is its discussion question: `texto`,
  one paragraph; `url`, the address of the item it is about, which must be one of
  `artigos`; and optional `comentarios`, the approved answers, shaped as an item's.
  A key that looks like `pergunta` misspelled or in an item is an error too (what
  the question may hold is `pipeline/question.py`);
- no mapping has the same key twice: YAML would keep the last one in silence;
- each `url` is `https://`, with no user, password, port, backslash or `.`/`..`
  path segment (raw or percent-encoded), on a plain DNS host that
  `src/config/sources.json` allows (ADR-001).

Reuse (F2-11), against every other edition in the folder with an earlier
`data`: an item already used by a `publicado` edition is a warning; an item
from a `retirado` edition is an error. A `retirado` edition is not checked.
Items match by `url_keys`: the normalised URL (an SBP one without its `nonce`),
plus the DOI of a doi.org URL and the PMID of a PubMed URL. The collector
(`pipeline/collect.py`) drops a candidate that matches any edition, published
or withdrawn.

Every error names the file and the field, for example
`2026-12-01-resumo.md: artigos[2].url: missing`. The generation job (F2-12,
F2-13) calls `validate_post` on its own output before any push; CI runs this
script on the PR.

Run: make validate-posts  (exit 0 when every file passes, warnings included;
1 otherwise)
"""

from __future__ import annotations

import datetime as dt
import difflib
import json
import re
import sys
import unicodedata
from pathlib import Path
from urllib.parse import unquote, urlsplit, urlunsplit

import yaml

ROOT = Path(__file__).resolve().parent.parent
POSTS_CONFIG = ROOT / "src/config/posts.json"
SOURCES_CONFIG = ROOT / "src/config/sources.json"
COMMENTS_CONFIG = ROOT / "src/config/comments.json"

FILE_NAME = re.compile(r"^(\d{4}-\d{2}-\d{2})-resumo\.md$")
FRONTMATTER = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n?", re.DOTALL)
ITEM_TEXT_FIELDS = ("titulo", "fonte", "url", "tipo", "acesso")
# A plain DNS name: lowercase labels of letters, digits and inner hyphens, with
# no trailing dot. Rejects `\`, `%` and anything else a browser could read as
# a different host (`https://evil.com\.who.int/` opens evil.com).
HOST = re.compile(r"^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9-]{2,63}$")
DOI_HOSTS = ("doi.org", "dx.doi.org")
PUBMED_HOST = "pubmed.ncbi.nlm.nih.gov"
SBP_DOMAIN = "sbp.com.br"
PUBMED_PATH = re.compile(r"/0*(\d+)/?")  # fullmatch; leading zeros dropped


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


def resolving_url(url: str, sources: dict) -> str:
    """The URL on a host that resolves: an allowed URL on the bare domain of a `wwwOnly`
    source moves to its `www.` host (PDL-152). Any other URL, a refused one included,
    comes back unchanged, so `check_url` still refuses what it refused."""
    if check_url(url, sources) is not None:
        return url
    parts = urlsplit(url)
    if not any(e.get("wwwOnly") and e["domain"] == parts.hostname for e in sources["tier2"]):
        return url
    return url.replace(parts.netloc, f"www.{parts.hostname}", 1)  # the scheme never holds the host


def url_keys(url: str) -> set[str]:
    """What identifies an item's source: the URL with a lowercase scheme and host,
    `dx.doi.org` read as `doi.org`, no fragment and no trailing slash (the query
    stays, but for the `nonce` of an SBP download link, which changes from one
    search to the next); plus `doi:<lowercase DOI>` for a doi.org URL and
    `pmid:<n>` for a PubMed page. Two items are the same source when their keys meet."""
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return {url}
    host = (parts.hostname or "").lower()
    if host in DOI_HOSTS:
        host = "doi.org"
    path = parts.path.rstrip("/")
    query = parts.query
    if host == SBP_DOMAIN or host.endswith("." + SBP_DOMAIN):
        query = "&".join(p for p in query.split("&") if p.partition("=")[0] != "nonce")
    keys = {urlunsplit((parts.scheme.lower(), host, path, query, ""))}
    if host == "doi.org" and path.startswith("/10."):
        keys.add("doi:" + unquote(path[1:]).lower())
    pmid = PUBMED_PATH.fullmatch(parts.path) if host == PUBMED_HOST else None
    if pmid:
        keys.add("pmid:" + pmid.group(1))
    return keys


def edition_keys(fm: object) -> set[str]:
    """Every source key of an edition's items; empty for a malformed one."""
    items = fm.get("artigos") if isinstance(fm, dict) else None
    if not isinstance(items, list):
        return set()
    return {k for it in items if isinstance(it, dict) and _is_text(it.get("url")) for k in url_keys(it["url"])}


def check_reuse(name: str, fm: object, editions: dict[str, object]) -> tuple[list[str], list[str]]:
    """Warnings and errors for an edition's items already used by the other
    editions (`editions` maps file name to frontmatter; `name` itself is
    skipped). Only editions with an earlier `data` count, so withdrawing a
    later edition never breaks an earlier one."""
    warnings: list[str] = []
    errors: list[str] = []
    if not isinstance(fm, dict) or fm.get("status") != "publicado":
        return warnings, errors
    when = _as_date(fm.get("data"))
    items = fm.get("artigos")
    if when is None or not isinstance(items, list):
        return warnings, errors
    earlier = []
    for other, ofm in sorted(editions.items()):
        if other == name or not isinstance(ofm, dict):
            continue
        odate = _as_date(ofm.get("data"))
        if odate is not None and odate < when:
            earlier.append((other, ofm.get("status"), edition_keys(ofm)))
    for i, item in enumerate(items):
        if not isinstance(item, dict) or not _is_text(item.get("url")):
            continue
        keys = url_keys(item["url"])
        for other, status, okeys in earlier:
            if not keys & okeys:
                continue
            if status == "retirado":
                errors.append(f"{name}: artigos[{i}].url: from the withdrawn edition {other}")
            else:
                warnings.append(f"{name}: artigos[{i}].url: already used in {other}")
    return warnings, errors


def subjects_reason(value: object, posts: dict) -> str | None:
    """Why an item's `assuntos` is not valid, or None."""
    limit = posts["maxAssuntos"]
    if not (isinstance(value, list) and 1 <= len(value) <= limit and all(isinstance(v, str) for v in value)
            and len(set(value)) == len(value)):
        return f"must be a list of 1 to {limit} different subjects"
    if set(value) - {a["id"] for a in posts["assuntos"]}:
        return "not in the subject list of src/config/posts.json"
    return None


def _like_comments(key: object) -> bool:
    """Whether a key could be `comentarios` misspelled: "comentario", "Comentários", "cometarios", "comments"."""
    plain = "".join(c for c in unicodedata.normalize("NFKD", str(key).casefold()) if unicodedata.category(c) != "Mn")
    return plain.startswith("com") or difflib.SequenceMatcher(None, plain, "comentarios").ratio() >= 0.7


def _comment_list_errors(found: object, at: str, cfg: dict) -> list[str]:
    """Every error in the shape of one `comentarios` list, which sits at `at`."""
    if not isinstance(found, list) or not found:
        return [f"{at}.comentarios: must be a non-empty list"]
    errors = []
    for n, c in enumerate(found):
        here = f"{at}.comentarios[{n}]"
        if not isinstance(c, dict):
            errors.append(f"{here}: must be a mapping with texto and uf")
            continue
        if set(c) - {"texto", "uf"}:
            errors.append(f"{here}: only texto and uf are published")
        texto = c.get("texto")
        if not _is_text(texto):
            errors.append(f"{here}.texto: must be non-empty text")
        elif len(texto.strip().splitlines()) > 1:
            errors.append(f"{here}.texto: must be one paragraph (use >-)")
        elif len(texto.strip()) > cfg["maxCaracteres"]:
            errors.append(f"{here}.texto: over {cfg['maxCaracteres']} characters")
        if "uf" in c and c["uf"] not in cfg["ufs"]:
            errors.append(f"{here}.uf: must be a state of src/config/comments.json; leave it out when the reader gave none")
    return errors


def comment_errors(fm: object, comments: dict | None = None) -> list[str]:
    """Every error in the shape of an edition's reader comments (PDL-160) and of the approved answers to its
    question (PDL-165), as "field: message"."""
    cfg = load_config(COMMENTS_CONFIG) if comments is None else comments
    if not isinstance(fm, dict):
        return []
    misplaced = "not a field; a comment goes in its item's comentarios"
    # The key itself is not printed: it could be the reader's text.
    errors = [f"frontmatter key {n}: {misplaced}" for n, k in enumerate(fm, 1) if _like_comments(k)]
    items = fm.get("artigos")
    for i, item in enumerate(items if isinstance(items, list) else []):
        if not isinstance(item, dict):
            continue
        at = f"artigos[{i}]"
        errors += [f"{at} key {n}: {misplaced}" for n, k in enumerate(item, 1) if k != "comentarios" and _like_comments(k)]
        if "comentarios" in item:
            errors += _comment_list_errors(item["comentarios"], at, cfg)
    question = fm.get("pergunta")
    if isinstance(question, dict) and "comentarios" in question:
        errors += _comment_list_errors(question["comentarios"], "pergunta", cfg)
    return errors


def _like_question(key: object) -> bool:
    """Whether a key could be `pergunta` misspelled: "Pergunta", "perguntas", "questão"."""
    plain = "".join(c for c in unicodedata.normalize("NFKD", str(key).casefold()) if unicodedata.category(c) != "Mn").strip()
    return plain.startswith(("perg", "quest")) or difflib.SequenceMatcher(None, plain, "pergunta").ratio() >= 0.75


def question_errors(fm: object) -> list[str]:
    """Every error in the shape of an edition's discussion question (PDL-165), as "field: message". What its text
    may hold is `pipeline/question.py`."""
    if not isinstance(fm, dict):
        return []
    misplaced = "not a field; a question goes in the edition's pergunta"
    items = [it if isinstance(it, dict) else {} for it in fm["artigos"]] if isinstance(fm.get("artigos"), list) else []
    # As in comment_errors, the key is not printed.
    errors = [f"frontmatter key {n}: {misplaced}" for n, k in enumerate(fm, 1) if k != "pergunta" and _like_question(k)]
    errors += [f"artigos[{i}] key {n}: {misplaced}" for i, it in enumerate(items) for n, k in enumerate(it, 1) if _like_question(k)]
    if "pergunta" not in fm:
        return errors
    question = fm["pergunta"]
    if not isinstance(question, dict):
        return [*errors, "pergunta: must be a mapping with texto and url"]
    if set(question) - {"texto", "url", "comentarios"}:
        errors.append("pergunta: only texto, url and comentarios are published")
    texto = question.get("texto")
    if not _is_text(texto):
        errors.append("pergunta.texto: must be non-empty text")
    elif len(texto.strip().splitlines()) > 1:
        errors.append("pergunta.texto: must be one paragraph")
    url = question.get("url")
    if not _is_text(url) or url not in [it.get("url") for it in items]:
        errors.append("pergunta.url: must be the url of one of artigos")
    return errors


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

    status = fm.get("status")
    if "status" not in fm:
        err("status", "missing")
    elif status not in posts["status"]:
        err("status", f"must be one of {', '.join(posts['status'])}")
    if status == "retirado" and not _is_text(fm.get("motivoRetirada")):
        err("motivoRetirada", "required when status is retirado")
    elif fm.get("motivoRetirada") is not None and not isinstance(fm["motivoRetirada"], str):
        err("motivoRetirada", "must be text")

    errors += [f"{name}: {e}" for e in (*comment_errors(fm), *question_errors(fm))]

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
        if "assuntos" in item and (reason := subjects_reason(item["assuntos"], posts)):
            err(f"{at}.assuntos", reason)
        if "brasil" in item:
            if item["brasil"] is not True:
                err(f"{at}.brasil", "must be true; leave the field out otherwise")
            elif item.get("categoria") != "artigo":
                err(f"{at}.brasil", "only for an item of categoria artigo")
        url = item.get("url")
        if _is_text(url):
            reason = check_url(url, sources)
            if reason:
                err(f"{at}.url", reason)
    return errors


TWICE = "the same key twice"


class _Loader(yaml.SafeLoader):
    """The safe loader, but a repeated key is an error."""

    def construct_mapping(self, node, deep=False):
        seen: set[str] = set()
        for key, _ in node.value:
            if not isinstance(key, yaml.ScalarNode):
                continue
            if key.value in seen:
                raise yaml.constructor.ConstructorError(None, None, TWICE, key.start_mark)
            seen.add(key.value)
        return super().construct_mapping(node, deep)


def read_frontmatter(path: Path) -> tuple[object, str | None]:
    """The parsed frontmatter, or None and the reason it cannot be read."""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return None, f"{path.name}: cannot read: {exc}"
    block = FRONTMATTER.match(text)
    if not block:
        return None, f"{path.name}: no frontmatter between --- lines at the top"
    try:
        return yaml.load(block.group(1), Loader=_Loader), None  # a SafeLoader
    except yaml.YAMLError as exc:
        # The library's message can quote the line, which could be a reader's comment (PDL-160).
        mark = getattr(exc, "problem_mark", None)
        where = f"line {mark.line + 2}: " if mark else ""
        why = TWICE if getattr(exc, "problem", None) == TWICE else "check the quotes, the colons and the indentation"
        return None, f"{path.name}: frontmatter is not valid YAML: {where}{why}"


def validate_file(path: Path, posts: dict, sources: dict) -> list[str]:
    fm, problem = read_frontmatter(path)
    if problem:
        return [problem]
    return validate_post(path.name, fm, posts, sources)


def read_editions(folder: Path) -> dict[str, object]:
    """File name to frontmatter for every readable edition in the folder."""
    files = sorted(folder.glob("*.md")) if folder.is_dir() else []
    out = {}
    for f in files:
        fm, problem = read_frontmatter(f)
        if problem is None:
            out[f.name] = fm
    return out


def main(argv: list[str]) -> int:
    posts = load_config(POSTS_CONFIG)
    sources = load_config(SOURCES_CONFIG)
    folder = Path(argv[0]) if argv else ROOT / posts["dir"]
    files = sorted(folder.glob("*.md")) if folder.is_dir() else []
    errors = [e for f in files for e in validate_file(f, posts, sources)]
    editions = read_editions(folder)
    warnings = []
    for f in files:
        if f.name in editions:
            w, e = check_reuse(f.name, editions[f.name], editions)
            warnings += w
            errors += e
    for line in warnings:
        print(f"warning: {line}", file=sys.stderr)
    for line in errors:
        print(line, file=sys.stderr)
    if errors:
        print(f"validate-posts: {len(errors)} error(s) in {folder}", file=sys.stderr)
        return 1
    print(f"validate-posts: {len(files)} file(s) OK in {folder}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
