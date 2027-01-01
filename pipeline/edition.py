"""From the write call's structured output to a validated edition file (F2-12).

The model's output is untrusted: only the schema's keys are accepted, every
value must be text, and an item that breaks a rule is dropped and logged, never
repaired. For a journal article the script, not the model, sets `url`, `fonte`,
`publicadoEm` and `acesso` from the collected candidate the item names in
`candidato`; an item naming no collected candidate is dropped. A guideline,
alert or news item keeps the model's URL and date: its URL must pass the
ADR-001 allow list (`validate_posts.check_url`) and its date its category
window. Nothing outside the model checks a tier 2 date against the page yet.

The pre-push gate (F2-13) then checks each item: grounding, list pages (PDL-220),
numbers, doses, names and raw HTML (`pipeline/gate.py`), then its links (`pipeline/links.py`).
An item that fails is dropped and logged with the reason. After the slots, the
edition title and summary go through the same content checks; a failure
there means no edition.

The model writes the edition title and summary before any of this, so they can
describe an item that is not published. When a ranked item is dropped or left out,
the script rebuilds both from the published items' topics (`tema`), with no count
(PDL-174). A topic that breaks a rule is left out of the text and noted in the log;
its item still publishes.

Each item's subjects (`assuntos`, PDL-180) come from the fixed list in
`src/config/posts.json`. The script keeps the listed ones, up to `maxAssuntos`, and
notes the rest in the log as counts; a bad or missing subject never drops the item.

`brasil` (PDL-154) says that an article's study was done in Brazil. The script keeps it
only when the collector's `autoresBrasil` or the title or abstract supports it, notes why
otherwise, and places at most `maxBrasil` such studies, more only to reach `minItems`.

`pergunta` (PDL-165) is one discussion question per item. The edition gets the one of its
best-ranked published item whose question passes `pipeline/question.py`, so it is never about an
item left out; the log notes why a better-ranked one was not used. With none, the edition has none.

The script applies the edition slots from `src/config/generation.json` to the
model's ranking (G0, 2026-11-27) and keeps a selection log: one row per ranked
item, placed or dropped, with the reason. The frontmatter is written with
`yaml.safe_dump`. In the body, each text field is collapsed to one line, so it
cannot open a heading, a list or a block, and its Markdown characters are
escaped, so it cannot open a link or emphasis. An item whose text carries a URL,
a `www.` host or an e-mail address is dropped, since GFM would link it. A URL
must also be made of characters that cannot break its autolink. The finished file must pass
`validate_posts.validate_post`, or nothing is written.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import validate_posts as vp  # noqa: E402

sys.path.insert(0, str(ROOT / "pipeline"))
import gate as gt  # noqa: E402
import question as qn  # noqa: E402

# tituloOriginal: the source's own title as the model copied it, for the grounding check; never published.
# tema: the item's topic in a few words, published only in a rebuilt title or summary. Last, so the model writes
# it after the item's text.
ITEM_FIELDS = ("categoria", "tipo", "titulo", "tituloOriginal", "fonte", "url", "publicadoEm", "acesso",
               "porqueImporta", "oQueFoiFeito", "resultado", "limitacoes", "candidato", "tema")
# The one item field that is not text, after `tema`. Never a reason to drop the item, so not in ITEM_FIELDS.
SUBJECTS_FIELD = "assuntos"
# A study done in Brazil (PDL-154): a boolean, and like the subjects never a reason to drop the item.
BRAZIL_FIELD = "brasil"
# The item's discussion question (PDL-165): never a reason to drop the item either, whatever its type.
QUESTION_FIELD = "pergunta"
NAMES_BRAZIL = re.compile(r"\bbra[sz]il(?:ians?|eir[oa]s?)?\b(?![\s-]+nuts?\b)", re.IGNORECASE)  # not the nut
BODY_FIELDS = (("porqueImporta", "Por que importa"), ("oQueFoiFeito", "O que foi feito"),
               ("resultado", "Resultado"), ("limitacoes", "Limitações"))
REQUIRED_TEXT = ("categoria", "tipo", "titulo", "tituloOriginal", "fonte", "url", "acesso",
                 "porqueImporta", "oQueFoiFeito", "resultado", "limitacoes")
EDITION_FIELDS = ("titulo", "resumo", "artigos")
ARTICLE_ACCESS = "apenas resumo"  # the collector reads only the abstract (F2-11)
# A URL goes into the body as an autolink, so it may hold only URL characters that cannot close
# the autolink or start Markdown: no <, >, [, ], quotes, backticks or braces.
SAFE_URL = re.compile(r"[A-Za-z0-9\-._~:/?#@!$&()*+,;=%]+")
# GFM turns a URL, a www. host or an e-mail address in plain text into a live link; the only link an
# item carries is its source, so text with one is dropped.
LINK_IN_TEXT = re.compile(r"://|\bwww\.|[\w.+-]+@[\w-]+\.[\w.]+", re.IGNORECASE)
MD_SPECIAL = re.compile(r"([\\`*_\[\]<>~])")
LINE_START = re.compile(r"^([#+=|-]|\d+(?=[.)]))")  # a heading, list item, setext rule or table at line start
TEXT_FIELDS = ("titulo", "fonte", "tipo", "porqueImporta", "oQueFoiFeito", "resultado", "limitacoes")
# The rebuilt title and summary (PDL-174): each category's label, one item and more.
OPENING_LABELS = {"artigo": ("artigo", "artigos"), "diretriz": ("diretriz", "diretrizes"),
                  "alerta": ("alerta", "alertas"), "noticia": ("notícia", "notícias")}
TITLE_PREFIX = "Pediatria em foco: "
TITLE_TOPICS, TITLE_MAX = 3, 150  # the first topic always goes in; the next ones only while the title fits
TOPIC_MAX = 80
# "três coortes", "seis novos estudos": a count written as words, up to three words before the noun.
# "dois anos" is not one.
TOPIC_COUNT = re.compile(
    r"\b(?:dois|duas|três|quatro|cinco|seis|sete|oito|nove|dez|onze|doze|treze|quatorze|catorze|quinze|dezesseis|"
    r"dezessete|dezoito|dezenove|vinte|trinta|dezenas?|várias|vários)\s+(?:[\w-]+\s+){0,3}"
    r"(?:estudo|artigo|ensaio|coorte|met(?:a-?)?an[áa]lise|revis|relato|ite[mn]|documento|recomenda|diretriz|alerta|notícia|"
    r"trabalho|pesquisa|publicaç)",
    re.IGNORECASE)


class InvalidEdition(ValueError):
    pass


def schema(posts: dict, acessos: list[str]) -> dict:
    """The JSON schema sent as the write call's output format. The API refuses `maxItems`, so
    `item_subjects` applies the limit."""
    return {
        "type": "object",
        "additionalProperties": False,
        "required": list(EDITION_FIELDS),
        "properties": {
            "titulo": {"type": "string"},
            "resumo": {"type": "string"},
            "artigos": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": [*ITEM_FIELDS, SUBJECTS_FIELD, BRAZIL_FIELD, QUESTION_FIELD],
                    "properties": {
                        **{k: {"type": "string"} for k in ITEM_FIELDS},
                        "categoria": {"type": "string", "enum": list(posts["categorias"])},
                        "acesso": {"type": "string", "enum": list(acessos)},
                        SUBJECTS_FIELD: {"type": "array", "items": {
                            "type": "string", "enum": [a["id"] for a in posts["assuntos"]]}},
                        BRAZIL_FIELD: {"type": "boolean"},
                        QUESTION_FIELD: {"type": "string"},
                    },
                },
            },
        },
    }


def one_line(value: str) -> str:
    return " ".join(value.split())


def md(value: str) -> str:
    """Model text for the Markdown body: one line, with every character that could start a link,
    an autolink, emphasis or code escaped. Raw HTML is shown as text by the site (F1-04) anyway."""
    text = MD_SPECIAL.sub(r"\\\1", one_line(value))
    m = LINE_START.match(text)
    if m and m.group(1).isdigit():
        return text[:m.end()] + "\\" + text[m.end():]  # "1." -> "1\."
    return LINE_START.sub(r"\\\1", text)


def parse_output(text: str) -> dict:
    """The edition-level fields, checked; items are checked one by one in `check_item`."""
    try:
        resp = json.loads(text)
    except json.JSONDecodeError as e:
        raise InvalidEdition(f"output is not JSON ({e.msg})") from None
    if not isinstance(resp, dict) or set(resp) != set(EDITION_FIELDS):
        raise InvalidEdition("output keys differ from the schema")
    for k in ("titulo", "resumo"):
        if not isinstance(resp[k], str) or not one_line(resp[k]):
            raise InvalidEdition(f"{k} is not non-empty text")
        if LINK_IN_TEXT.search(resp[k]):
            raise InvalidEdition(f"{k} carries a link")
    if not isinstance(resp["artigos"], list):
        raise InvalidEdition("artigos is not a list")
    return resp


def check_item(item: object, categorias: list[str], acessos: list[str]) -> str | None:
    """Why the item breaks the schema, or None."""
    if not isinstance(item, dict):
        return "not an object"
    if set(item) - {SUBJECTS_FIELD, BRAZIL_FIELD, QUESTION_FIELD} != set(ITEM_FIELDS):
        return "keys differ from the schema"
    if not all(isinstance(item[k], str) for k in ITEM_FIELDS):
        return "a field is not text"
    for k in REQUIRED_TEXT:
        if not one_line(item[k]):
            return f"empty {k}"
    if item["categoria"] not in categorias:
        return "unknown categoria"
    if item["acesso"] not in acessos:
        return "unknown acesso"
    if any(LINK_IN_TEXT.search(item[k]) for k in TEXT_FIELDS):
        return "a text field carries a link"
    return None


def item_subjects(raw: object, posts: dict) -> tuple[list[str], str | None]:
    """(the listed subjects among the model's values, as the list spells them; what to record, in counts only).
    The API may change the capitals of an enum value, so they are compared without case."""
    listed = {a["id"].casefold(): a["id"] for a in posts["assuntos"]}
    notes = [] if isinstance(raw, list) else ["not a list"]
    values = raw if isinstance(raw, list) else []
    known = [listed.get(one_line(v).casefold()) if isinstance(v, str) else None for v in values]
    kept = list(dict.fromkeys(k for k in known if k))
    limit = posts["maxAssuntos"]
    if off := known.count(None):
        notes.append(f"{off} outside the list")
    if len(kept) > limit:
        notes.append(f"{len(kept) - limit} over the limit of {limit}")
    if not kept:
        notes.append("no subject")
    return kept[:limit], "; ".join(notes) or None


def done_in_brazil(raw: object, cand: dict | None) -> tuple[bool, str | None]:
    """(whether the item keeps the flag, why a flag was not kept). `cand` is the article's candidate, None for a
    guideline, alert or news item."""
    if not isinstance(raw, bool):
        return False, "no tag: the flag is not true or false"
    if not raw:
        return False, None
    if cand is None:
        return False, "no tag: only an artigo item can have it"
    if cand.get("autoresBrasil") is True or NAMES_BRAZIL.search(f"{cand['title']} {cand['abstract']}"):
        return True, None
    return False, "no tag: neither the authors nor the abstract place the study in Brazil"


def _age(when: str, today: dt.date) -> int | None:
    try:
        return (today - dt.date.fromisoformat(when)).days
    except (TypeError, ValueError):
        return None


def prepare_items(ranked: list, candidates: list[dict], sources: dict, used: set[str], categorias: list[str],
                  acessos: list[str], today: dt.date, windows: dict[str, int], gate: gt.Gate,
                  results: dict[str, dict[str, set[str]]]) -> tuple[list[tuple], list[dict]]:
    """Check each ranked item, the content gate included (not its links). Returns (eligible
    (rank index, item, age), selection log)."""
    by_pmid = {c["pmid"]: c for c in candidates}
    log: list[dict] = []
    eligible = []
    seen: set[str] = set()
    for i, raw in enumerate(ranked):
        row: dict = {"rank": i + 1}
        log.append(row)
        why = check_item(raw, categorias, acessos)
        if why:
            row["dropped"] = f"schema: {why}"
            continue
        item = {k: one_line(raw[k]) for k in ITEM_FIELDS}
        row["categoria"] = item["categoria"]
        if item["categoria"] == "artigo":
            c = by_pmid.get(item["candidato"])
            if c is None:
                row["dropped"] = "not a collected candidate"
                continue
            item.update(url=c["url"], fonte=c["journal"], publicadoEm=c["date"], acesso=ARTICLE_ACCESS)
        else:
            item["candidato"] = ""
            item["url"] = vp.resolving_url(item["url"], sources)
        reason = vp.check_url(item["url"], sources)
        if not reason and not SAFE_URL.fullmatch(item["url"]):
            reason = "has a character that cannot go in the body"
        if not reason and item["categoria"] != "artigo" and \
                (vp.urlsplit(item["url"]).hostname or "") in sources["tier1"]["hosts"]:
            reason = "is a tier 1 host on an item that is not a collected article"
        if reason:
            row["dropped"] = f"url: {reason}"  # the URL itself is not logged: it is model text
            continue
        cand = by_pmid.get(item["candidato"]) if item["categoria"] == "artigo" else None
        if why := gt.grounding_reason(item, cand, results):
            row["dropped"] = f"grounding: {why}"  # an ungrounded URL is model text: not logged
            continue
        # Grounding passed, so a tier 2 item's URL and title are both among the results.
        titles = results[item["url"]][gt.norm_title(item["tituloOriginal"])] if cand is None else None
        if why := gate.url_reason(item["url"]):
            row["dropped"] = f"content: {why}"  # the URL holds the name: not logged
            continue
        row["url"] = item["url"]  # a candidate's or a search result's URL, with no blocked name or term
        if cand is None and gate.is_list_page(item["url"], sources):
            row["dropped"] = "list page"
            continue
        keys = vp.url_keys(item["url"])
        if keys & used:
            row["dropped"] = "used by an earlier edition"
            continue
        if keys & seen:
            row["dropped"] = "duplicate in this run"
            continue
        seen |= keys
        age = _age(item["publicadoEm"], today)
        window = windows[item["categoria"]]
        if age is None:
            row["dropped"] = "no publication date"
        elif age < 0 or age > window:
            row["dropped"] = f"{age} days old, outside the {window}-day window"
        elif why := gate.content_reason(item, gt.article_source(cand) if cand else None, titles):
            row["dropped"] = f"content: {why}"
        else:
            row["age_days"] = age
            item[BRAZIL_FIELD], note = done_in_brazil(raw.get(BRAZIL_FIELD), cand)
            if note or item[BRAZIL_FIELD]:
                row[BRAZIL_FIELD] = note or True
            eligible.append((i, item, age))
    return eligible, log


def select(eligible: list[tuple], slots: list[dict], max_items: int, categorias: list[str],
           log: list[dict], max_brazil: int, min_items: int) -> list[dict]:
    """Apply the slots to the eligible items, in rank order (the trial's rule, F0-08). An item that would be the
    study done in Brazil number `max_brazil` + 1 is passed over, unless the edition would miss `min_items`."""
    used = [0] * len(slots)
    chosen: dict[int, str] = {}
    items = {i: it for i, it, _ in eligible}
    over: set[int] = set()  # passed over for the limit alone
    limit = f"over the limit of {max_brazil} studies done in Brazil"

    def passed_over(i: int) -> bool:
        if items[i].get(BRAZIL_FIELD) and sum(1 for c in chosen if items[c].get(BRAZIL_FIELD)) >= max_brazil:
            over.add(i)
            return True
        return False

    def take_slot(i: int, it: dict, age: int) -> None:
        for n, s in enumerate(slots):
            if s["categoria"] == it["categoria"] and age <= s["days"] and used[n] < s["max"]:
                if passed_over(i):
                    return
                used[n] += 1
                chosen[i] = f"{s['categoria']} slot, {s['days']} days"
                return

    firsts: dict[str, tuple] = {}
    for e in eligible:
        firsts.setdefault(e[1]["categoria"], e)
    for i, it, age in sorted(firsts.values(), key=lambda e: e[0]):  # each category's best item first
        if len(chosen) < max_items:
            take_slot(i, it, age)
    for i, it, age in eligible:  # then the other in-cap items, in rank order
        if len(chosen) < max_items and i not in chosen:
            take_slot(i, it, age)
    for i, _, _ in eligible:  # then free places, in rank order
        if len(chosen) < max_items and i not in chosen and not passed_over(i):
            chosen[i] = "free place"
    for i in sorted(over):
        if len(chosen) < min_items:
            chosen[i] = f"{limit}, to reach the {min_items}-item minimum"
    for i in items:
        log[i]["placed"] = chosen.get(i) or "not placed: " + (
            limit if i in over else "edition full or category over its cap")
    order = sorted(chosen, key=lambda i: (categorias.index(items[i]["categoria"]), i))
    return [items[i] for i in order]


def topic(item: dict) -> str:
    return one_line(item["tema"]).rstrip(" .;,")


def topic_reason(tema: str, gate: gt.Gate) -> str | None:
    """Why a topic cannot go in the edition's title and summary, or None."""
    if not tema:
        return "empty"
    if len(tema) > TOPIC_MAX:
        return f"over {TOPIC_MAX} characters"
    if LINK_IN_TEXT.search(tema):
        return "a link"
    if gt.numbers(tema):
        return "a number"
    if TOPIC_COUNT.search(tema):
        return "a count"
    why = gate.edition_reason({"titulo": tema, "resumo": ""}, None)
    return why.replace("titulo", "tema") if why else None


def _join(parts: list[str]) -> str:
    return parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} e {parts[-1]}"


def rebuild_opening(items: list[dict], gate: gt.Gate) -> tuple[dict[str, str], dict[int, str]]:
    """(titulo and resumo that name only these items, {index of an item whose topic is not used: why})."""
    notes: dict[int, str] = {}
    topics: dict[str, list[str]] = {}  # category -> its usable topics, in the edition's order
    placed: dict[str, int] = {}
    seen: set[str] = set()
    for i, it in enumerate(items):
        cat, tema = it["categoria"], topic(it)
        topics.setdefault(cat, [])
        placed[cat] = placed.get(cat, 0) + 1
        if why := topic_reason(tema, gate):
            notes[i] = f"not used: {why}"
        elif tema.casefold() not in seen:
            seen.add(tema.casefold())
            topics[cat].append(tema)
    groups = []
    for cat, temas in topics.items():
        label = OPENING_LABELS[cat][placed[cat] > 1]
        groups.append(f"{label} sobre {_join(temas)}" if temas else label)
    every = [t for temas in topics.values() for t in temas]
    n = min(TITLE_TOPICS, len(every))
    while n > 1 and len(TITLE_PREFIX + _join(every[:n])) > TITLE_MAX:
        n -= 1
    return {"titulo": TITLE_PREFIX + _join(every[:n] or groups),
            "resumo": f"Edição com {'; '.join(groups) if every else _join(groups)}."}, notes


def choose_question(ranked: list, items: list[dict], rows: dict[str, dict], gate: gt.Gate) -> dict[str, str] | None:
    """The question of the best-ranked published item that has a usable one, with that item's address; None without
    one. `rows` are the items' log rows by URL: each item tried gets True or why its question is not used."""
    check = qn.QuestionCheck.load()
    for it in sorted(items, key=lambda it: rows[it["url"]]["rank"]):
        row = rows[it["url"]]
        raw = ranked[row["rank"] - 1].get(QUESTION_FIELD)
        if why := check.reason(raw, qn.item_text(it), gate):
            row[QUESTION_FIELD] = f"not used: {why}"
            continue
        row[QUESTION_FIELD] = True
        return {"texto": one_line(raw), "url": it["url"]}
    return None


def render(resp: dict, items: list[dict], today: dt.date, question: dict[str, str] | None = None) -> str:
    front = {
        "titulo": one_line(resp["titulo"]),
        "data": today,
        "resumo": one_line(resp["resumo"]),
        "status": "publicado",
        "artigos": [
            {
                "titulo": it["titulo"],
                "fonte": it["fonte"],
                "url": it["url"],
                "publicadoEm": dt.date.fromisoformat(it["publicadoEm"]),
                "tipo": it["tipo"],
                "categoria": it["categoria"],
                "acesso": it["acesso"],
                **({BRAZIL_FIELD: True} if it.get(BRAZIL_FIELD) is True else {}),
                **({SUBJECTS_FIELD: it[SUBJECTS_FIELD]} if it.get(SUBJECTS_FIELD) else {}),
            }
            for it in items
        ],
        **({QUESTION_FIELD: question} if question else {}),
    }
    head = yaml.safe_dump(front, sort_keys=False, allow_unicode=True, default_flow_style=False, width=10**6)
    body = ["", md(front["resumo"]), ""]
    for it in items:
        body += [f"## {md(it['titulo'])}", ""]
        body += [f"**{label}:** {md(it[k])}" for k, label in BODY_FIELDS]
        body += ["", f"Fonte: <{it['url']}>", ""]
    return "---\n" + head + "---\n" + "\n".join(body)


def file_name(today: dt.date) -> str:
    return f"{today.isoformat()}-resumo.md"


def check_links(eligible: list[tuple], candidates: list[dict], links, log: list[dict]) -> list[tuple]:
    """The eligible items whose links pass; the others are dropped in the log. A note (a host that
    refused the script, an offline replay) goes in the item's log row."""
    by_pmid = {c["pmid"]: c for c in candidates}
    kept = []
    for e in eligible:
        i, it, _ = e
        why, note = links.check(it, by_pmid.get(it["candidato"]) if it["categoria"] == "artigo" else None)
        if note:
            log[i]["link"] = note
        if why:
            log[i]["dropped"] = f"link: {why}"
            log[i].pop("age_days", None)
        else:
            kept.append(e)
    return kept


def build(text: str, candidates: list[dict], sources: dict, posts: dict, gen: dict, used: set[str],
          today: dt.date, gate: gt.Gate, found: list[dict], links) -> tuple[str, list[dict]]:
    """(edition Markdown, selection log). Raises InvalidEdition with no file to write.
    `found` are the run's search results, `links` a `links.Links` (or its offline stand-in)."""
    ed = gen["edition"]
    resp = parse_output(text)
    windows: dict[str, int] = {}
    for s in ed["slots"]:
        windows[s["categoria"]] = max(windows.get(s["categoria"], 0), s["days"])
    # The search returns some SBP pages on the bare host, which does not resolve (PDL-152). The results
    # and the items (prepare_items) move to www. alike, so a URL must still equal a search result.
    found = [{**r, "url": vp.resolving_url(r["url"], sources)} if isinstance(r.get("url"), str) else r for r in found]
    eligible, log = prepare_items(resp["artigos"], candidates, sources, used, posts["categorias"],
                                  ed["acessos"], today, windows, gate, gt.results_by_url(found))
    eligible = check_links(eligible, candidates, links, log)
    items = select(eligible, ed["slots"], ed["maxItems"], posts["categorias"], log,
                   ed["maxBrasil"], ed["minItems"])
    if len(items) < ed["minItems"]:
        err = InvalidEdition(f"{len(items)} valid item(s) placed, below the {ed['minItems']}-item minimum")
        err.log = log  # type: ignore[attr-defined]
        raise err
    rows = {r["url"]: r for r in log if "dropped" not in r}  # one row per URL: a repeated one is dropped
    for it in items:
        row = rows[it["url"]]
        it[SUBJECTS_FIELD], note = item_subjects(resp["artigos"][row["rank"] - 1].get(SUBJECTS_FIELD), posts)
        if note:
            row[SUBJECTS_FIELD] = note
    if len(items) < len(log):  # a ranked item is not in the edition: the model's title and summary may name it
        opening, notes = rebuild_opening(items, gate)
        resp = {**resp, **opening}
        for i, note in notes.items():
            rows[items[i]["url"]]["tema"] = note
    by_pmid = {c["pmid"]: c for c in candidates}
    placed = [gt.article_source(by_pmid[it["candidato"]]) for it in items if it["categoria"] == "artigo"]
    if why := gate.edition_reason(resp, placed):
        err = InvalidEdition(f"edition fields: {why}")
        err.log = log  # type: ignore[attr-defined]
        raise err
    md = render(resp, items, today, choose_question(resp["artigos"], items, rows, gate))
    fm = yaml.safe_load(vp.FRONTMATTER.match(md).group(1))
    errors = vp.validate_post(file_name(today), fm, posts, sources)
    if errors:
        err = InvalidEdition(f"{len(errors)} validation error(s) in the rendered file")
        err.log = log  # type: ignore[attr-defined]
        err.errors = errors  # type: ignore[attr-defined]
        raise err
    return md, log
