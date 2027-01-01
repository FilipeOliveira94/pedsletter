"""Pre-push content gate (F2-13): grounding, numbers, doses, names and raw HTML.

Deterministic and offline: no model call and no network (the link checks are in
`pipeline/links.py`). The generation job runs it on each item before the slots
(`pipeline/edition.py`); CI runs the checks the edition file alone supports again
on the PR (`scripts/check_content.py`).

- Grounding: a journal article names a collected candidate, and the model's copy
  of the source title (`tituloOriginal`, never published) matches that
  candidate's title. A guideline, alert or news item has a URL that equals one
  search result of the same run, and `tituloOriginal` matches that result's
  title. Titles match ignoring case, accents, punctuation and whitespace.
- Numbers: a number is digits joined by single separators (comma, dot, middle
  dot, or a space before a group of three digits), read every way the separators
  allow ("1·4" = "1,4", "3 643 376" = "3.643.376"). A decimal with no leading zero
  gets one before any rule reads the text (".18" = "0,18", never 18; PDL-188), and
  a number that starts with 0 is never thousands. A journal article's numbers
  must each share a reading with a number of its abstract or title. A guideline,
  alert or news item carries no number except dates (D3); its `titulo` may also
  carry a number of the source's own title, the raw title of the search result
  that grounding matched (PDL-153). In that title a date gives only its year
  ("30/11/2026" does not ground "30 casos"). That `titulo` may also carry the year
  that ends the item's own address after the word "atualizacao"
  ("...-atualizacao-2026/"), written as those four digits (PDL-236). Digits glued
  to a letter or to "letter-" (COVID-19, H5N1, IL-6) are part of a name, not a number (Filipe's
  decision of 2026-11-29). A shortened year range in an article's source
  ("2000-21", "2000–21", "2000/21") also gives its end year, 2021, when
  the first year is from 1900 to the run's year and the two digits give a
  later year in the same century (F2-18); "5-12", "2021-19" and a date
  ("2001-11-30") give nothing, while a year and month ("2005-12") read as a range.
  A number from 21 to 99 in words that opens a sentence of an article's source
  ("RESULTS: Ninety-four patients") is its figure, 94 (PDL-259); no other number in
  words is. A date there ("December 8, 2020", "2026-11-30", "12/31/2021") gives
  its year as a number, and its day and month only to the same date in the summary
  ("8 de dezembro"), never to "8 casos" (PDL-259).
- Doses: the patterns of `src/config/dose-patterns.json` (F1-04). A sentence
  with a dose passes only with an attribution phrase of
  `src/config/content-gate.json` in the same sentence; any dose in a guideline,
  alert or news item drops it (D8, amended in F0-11). An attributed dose still
  goes through the number check.
- Names and terms: `authorship_check.scan_text` (F1-06) on every published field.
- List pages (tier 2, PDL-220): an address that is a source's home page, or whose last path segment
  is on `listPages.names` of `src/config/content-gate.json`. It reads the address only, never the page.
- Raw HTML: a `<` that could open a tag, a comment or a declaration.

Every reason names the check and the field, never the text that failed it.
"""

from __future__ import annotations

import json
import re
import sys
import unicodedata
import urllib.parse
from dataclasses import dataclass
from pathlib import Path
from typing import Collection, Iterable, Mapping
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import authorship_check as ac  # noqa: E402

CONTENT_GATE = ROOT / "src/config/content-gate.json"
DOSE_PATTERNS = ROOT / "src/config/dose-patterns.json"

# The published text fields of an item, in the order they are checked.
ITEM_TEXT = ("titulo", "tipo", "fonte", "porqueImporta", "oQueFoiFeito", "resultado", "limitacoes")
EDITION_TEXT = ("titulo", "resumo")

SPACES = "    "
_SEP = rf"(?:[.,·]|[{SPACES}](?=[0-9]{{3}}(?![0-9])))"
# No letter or digit right before (H5N1, β2), and no capital letter and hyphen either (COVID-19,
# IL-6): those are names. "pós-37" stays a number.
NUMBER = re.compile(rf"(?<![^\W_])(?<![A-ZÀ-ÖØ-Þ][-‐‑])[0-9]+(?:{_SEP}[0-9]+)*")
_SPLIT = re.compile(rf"[.,·{SPACES}]")
_DASH = r"\-‐‑‒–—−"
# A decimal with no leading zero (".18", "·18"): the mark starts the text or follows a space, a sign, an opening
# bracket or quote, or a digit and a slash (".04/.18"). After anything else (a letter, ")", "%", a digit) it is a
# full stop, and ".18.2" is a version.
BARE_DECIMAL = re.compile(rf"(?:(?<![^\s=<>≤≥≦≧⩽⩾≲≈≃∼~±×+(\[“‘«,;:{_DASH}])|(?<=[0-9]/))"
                          r"([.·])(?=[0-9]+(?![0-9]|[.·][0-9]))")
# Numbers written with nothing but a comma between them: "0.75,0.97", "1,0.75" and, with decimal commas, "0,75,0,97".
_DOT_LIST = re.compile(r"(?=[0-9,]+[.·])[0-9]+(?:[.·][0-9]+)?(?:,[0-9]+(?:[.·][0-9]+)?)+")
_COMMA_LIST = re.compile(r"0,[0-9]+(?:,0,[0-9]+)+")
MONTHS = "janeiro|fevereiro|março|marco|abril|maio|junho|julho|agosto|setembro|outubro|novembro|dezembro"
# A full stop glued to a date goes with it: alone before the next number it would read as a decimal mark.
_STOP = r"(?:[.·](?=[0-9]))?"
DATE = re.compile(
    r"(?:(?<![0-9])[0-9]{4}-[0-9]{2}-[0-9]{2}(?![0-9])"
    # Never from inside a decimal that starts with 0: "0,5/10/20".
    r"|(?<![0-9])(?<!(?<![0-9])0[.,·])[0-9]{1,2}/[0-9]{1,2}/(?:[0-9]{4}|[0-9]{2})(?![0-9])"
    rf"|(?<![0-9])(?:[12][0-9]|3[01]|0?[1-9])[º°o]?\s+de\s+(?:{MONTHS})(?:\s+de\s+[0-9]{{4}})?(?![0-9])"
    rf"|\b(?:{MONTHS})\s+de\s+[0-9]{{4}}(?![0-9])){_STOP}",
    re.IGNORECASE,
)
# The dates of a source title, wider than DATE because what this misses can ground a wrong number: any
# separator, two or more days ("29 e 30 de novembro"), a short month name, and a day and month alone (30/11).
_DS = rf"\s*[./⁄∕{_DASH}]\s*"
_DAY = r"(?:3[01]|[12][0-9]|0?[1-9])(?:\.?[º°o])?"
# Starts at a whole number, never inside "40,5". Bounded, so a long title stays cheap to read.
_DAYS = rf"(?<![0-9])(?<![0-9][.,·]){_DAY}(?:\s*(?:[,;&/{_DASH}]|e|ou|a|à|ao|até|ate)\s*{_DAY}){{0,9}}"
_MONTH = r"(?:1[0-2]|0?[1-9])"
_MONTH_NAME = rf"(?:{MONTHS}|jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez)(?![^\W\d_])"
SOURCE_DATE = re.compile(
    rf"(?:(?<![0-9])[0-9]{{4}}{_DS}(?:{_MONTH}|{_MONTH_NAME}\.?){_DS}{_DAY}(?![0-9])"
    rf"|{_DAYS}{_DS}{_MONTH}{_DS}(?:[0-9]{{4}}|[0-9]{{2}})(?![0-9])"
    rf"|{_DAYS}(?:{_DS}|\s*(?:de\s+)?){_MONTH_NAME}"
    rf"(?:\.?{_DS}(?:[0-9]{{4}}|[0-9]{{2}})(?![0-9])|\.?\s*(?:de\s+)?[0-9]{{4}}(?![0-9]))?"
    rf"|{_DAYS}\s*[/⁄∕]\s*{_MONTH}(?![.,·]?[0-9])"
    rf"|{DATE.pattern}){_STOP}",
    re.IGNORECASE,
)
YEAR_AFTER = re.compile(rf"\b(?:em|de|desde|até|ate)\s+([0-9]{{4}})(?![0-9]){_STOP}", re.IGNORECASE)
FIRST_YEAR = 2000
# The year an update's address ends in (PDL-236): the last thing in the path, right after the whole word.
URL_YEAR = re.compile(r"[/-]atualizacao-([0-9]{4})/?\Z")
# A four-digit year, a hyphen, en dash or slash, and two digits; not part of a longer number, a name
# or a date ("2001-11-30", "2003/04/15", "15/2000-21"). A year and month alone ("2005-12", "2000/12")
# still read as a range: an abstract rarely writes a month that way, and "2005/06" is a season.
_RANGE_SEP = r"\-‐‑–/"  # escaped hyphen: the class is joined with others
YEAR_RANGE = re.compile(rf"(?<![^\W_])(?<![0-9][.,·{_RANGE_SEP}])([0-9]{{4}})[{_RANGE_SEP}]([0-9]{{2}})"
                        rf"(?![0-9]|[.,·{_RANGE_SEP}][0-9])")
RANGE_FIRST_YEAR = 1900
# The dates of an article's abstract (PDL-259): their day and month ground only that same date, never another number.
# A month is capitalized ("may 8" is a verb), and a comma never joins two days: "On April 14, 30 children" has 30.
_MONTHS3 = {m: i % 12 + 1 for i, m in enumerate(
    "jan feb mar apr may jun jul aug sep oct nov dec jan fev mar abr mai jun jul ago set out nov dez".split())}
# Only a short month has a full stop: "until September. 12 patients left" has 12.
_EN_MONTH = (r"(?:(?:January|February|March|April|May|June|July|August|September|October|November|December)(?![^\W\d_])"
             r"|(?:Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept?|Oct|Nov|Dec)(?![^\W\d_])\.?)")
_EN_DAY = r"(?:3[01]|[12][0-9]|0?[1-9])(?:st|nd|rd|th)?(?![^\W_])"
# Atomic: when the last number is not a day ("In March 10-15% had it"), the first is not one either.
_EN_DAYS = rf"(?>{_EN_DAY}(?:\s*(?:[{_DASH}]|and|to|through|until)\s*{_EN_DAY}){{0,9}})"
_YEAR = r"(?:19|20)[0-9]{2}(?![0-9])"
# Not inside a number, nor the digits of a name (H1N1, COVID-19), as in NUMBER.
_NOT_IN_NUMBER = r"(?<![^\W_])(?<![0-9][.,·])(?<!(?-i:[A-ZÀ-ÖØ-Þ])[-‐‑])"
ARTICLE_DATE = re.compile(
    # December 8, 2020; April 15 to 27; March 3-June 30; 08-Dec-2020. Not "May 1,200", "May 10 000", "May 8.5",
    # "May 12%" or "May 8-year-olds".
    rf"(?:\b(?P<m1>{_EN_MONTH})(?:\s+|[-‐‑/])(?P<d1>{_EN_DAYS})"
    rf"(?![.·][0-9]|(?:,|\s*[{_DASH}]\s*)(?!{_YEAR})[0-9]|\s*%|[-‐‑](?!{_EN_MONTH})[^\W\d_]|[{SPACES}][0-9]{{3}}(?![0-9]))"
    rf"(?:(?:\s*,\s*|\s+)(?P<y1>{_YEAR}))?"
    rf"|{_NOT_IN_NUMBER}(?P<d2>{_EN_DAYS})(?:\s+(?:of\s+)?|[-‐‑/])(?P<m2>{_EN_MONTH})"
    rf"(?:(?:\s*,\s*|\s+|[-‐‑/])(?P<y2>{_YEAR}))?){_STOP}")
# Dates in digits, in an abstract or a summary: one separator throughout and a year of four digits, so a ratio
# ("1/3") and a dose list ("5/10/20 mg") stay numbers.
_YMD = rf"(?P<y3>(?:19|20)[0-9]{{2}})(?P<s3>[./{_DASH}])(?P<b3>{_MONTH})(?P=s3)(?P<c3>3[01]|[12][0-9]|0?[1-9])"
_DMY = rf"(?P<b4>[0-3]?[0-9])(?P<s4>[./{_DASH}])(?P<c4>[0-3]?[0-9])(?P=s4)(?P<y4>{_YEAR})"
DIGIT_DATE = re.compile(rf"{_NOT_IN_NUMBER}(?:{_YMD}|{_DMY})(?![0-9]){_STOP}")
# A comma joins two days only with a space after it: "2,8 de dezembro" is a decimal.
SUMMARY_DATE = re.compile(
    rf"{_NOT_IN_NUMBER}(?P<d>{_DAY}(?:(?:\s*[&/{_DASH}]\s*|\s*[,;]\s+|\s+(?:e|ou|a|à|ao|até)\s+(?:o\s+)?(?:dia\s+)?){_DAY}){{0,9}})"
    rf"(?:\s+(?:de\s+)?|[-‐‑/])(?P<m>{_MONTH_NAME})\.?(?:(?:\s+(?:de\s+)?|[-‐‑/])(?P<y>{_YEAR}))?{_STOP}", re.IGNORECASE)
# A day and month alone, two digits each so that "1/3" stays a ratio. Read only against a date the source has in digits.
SHORT_DATE = re.compile(r"(?<![0-9])(?<![0-9][./,·])([0-3][0-9])/([01][0-9])(?![0-9/]|[.,·][0-9])")
# A number from 21 to 99 in words where an article opens a sentence with it ("RESULTS: Ninety-four patients"), the only
# form a run has shown (PDL-259). What follows must be a word that cannot make it another number: not "Ninety-four
# thousand", "point five", "and a half", "½", "hundredths", "Twenty-five to thirty thousand" or "Twenty-one
# December". "Twenty four-month-old infants" (20 of them) has no first hyphen.
_UNITS = {w: i for i, w in enumerate("one two three four five six seven eight nine".split(), 1)}
_TENS = {w: 10 * i for i, w in enumerate("Twenty Thirty Forty Fifty Sixty Seventy Eighty Ninety".split(), 2)}
_NUMBER_WORD = "|".join((*_UNITS, *(t.lower() for t in _TENS), "zero|ten|eleven|twelve|[a-z]+teen",
                         "(?:dozen|hundred|thousand|million|billion|trillion|lakh|crore)s?"))
_PART_WORD = (r"hal(?:f|ves)|quarters?|thirds?|[a-z]*(?:first|second|fourth|fifth|sixth|seventh|eighth|ninth|tenth"
              r"|eleventh|twelfth|teenth|tieth|hundredth|thousandth|millionth)s?")
WORD_NUMBER = re.compile(rf"(?:\A|\n|[.:!?]\s+)({'|'.join(_TENS)})[-‐‑]({'|'.join(_UNITS)})(?=\s+[^\W\d_])"
                         rf"(?!\s+(?:(?i:and|or|to|through|until|point|times|[kx]|{_NUMBER_WORD}|{_PART_WORD})\b|(?:of\s+)?{_EN_MONTH}))")
SENTENCE_END = re.compile(r"(?<=[.!?;])\s+")
RAW_HTML = re.compile(r"<[A-Za-z/!?]")
# Cyrillic letters look like Latin ones (а, е, о, м) and could hide a unit from the dose screen.
CYRILLIC = re.compile(r"[Ѐ-ԯᲀ-᲏ⷠ-ⷿꙀ-ꚟ]")


def clean(text: str) -> str:
    """NFKC (full-width letters and digits, ½, m² read as plain ones), invisible format characters
    (zero-width space, soft hyphen) dropped, and every other decimal digit (Arabic-Indic) written
    as an ASCII one, so no number or unit slips past."""
    text = unicodedata.normalize("NFKC", text)
    return "".join(c if c.isascii() else str(unicodedata.decimal(c)) if unicodedata.category(c) == "Nd" else c
                   for c in text if unicodedata.category(c) != "Cf")


def normalized(text: str) -> str:
    """The cleaned text with every decimal's leading zero written (".18" is "0.18"). Every rule that reads a
    number, a date or a dose starts here, so none of them takes ".18" for 18 or misses ".5 mg/kg"."""
    return BARE_DECIMAL.sub(r"0\1", clean(text))


def norm_title(text: str) -> str:
    bare = "".join(c for c in unicodedata.normalize("NFKD", clean(text)) if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[\W_]+", " ", bare.casefold()).split())


# ---------------------------------------------------------------- numbers


def _plain(whole: str, frac: str = "") -> str:
    """A number written one way: no leading zeros, a dot as decimal mark, its decimals as written
    (so 1.500 stays apart from 1.5: in Portuguese 1.500 may be fifteen hundred)."""
    return (whole.lstrip("0") or "0") + ("." + frac if frac else "")  # no int(): any length is fine


def readings(token: str) -> set[str]:
    """Every number the token's separators allow: all of them as thousands separators (groups of
    three after a first group of one to three digits), or the last one as the decimal mark (never
    a space) with the others as thousands separators. A first group that starts with 0 is never
    thousands: "0.180" is not 180. Empty when no reading fits."""
    parts, seps = _SPLIT.split(token), _SPLIT.findall(token)
    if not seps:
        return {_plain(token)}
    vals: set[str] = set()
    lead = 1 <= len(parts[0]) <= 3 and parts[0][0] != "0"
    if lead and all(len(p) == 3 for p in parts[1:]):
        vals.add(_plain("".join(parts)))
    if seps[-1] not in SPACES and (len(parts) == 2 or (lead and all(len(p) == 3 for p in parts[1:-1]))):
        vals.add(_plain("".join(parts[:-1]), parts[-1]))
    return vals


def _token_numbers(token: str) -> list[set[str]]:
    """The readings of each number in a token. One that fits no single number is split: at its spaces
    ("0.75 300"), at the commas of a list ("0.75,0.97"), or else into its separate groups."""
    if r := readings(token):
        return [r]
    parts = re.split(f"[{SPACES}]", token)
    if len(parts) == 1 and _DOT_LIST.fullmatch(token):
        parts = token.split(",")
    elif len(parts) == 1 and _COMMA_LIST.fullmatch(token):
        parts = re.findall("0,[0-9]+", token)
    if len(parts) == 1:
        return [{_plain(p)} for p in _SPLIT.split(token)]
    return [r for p in parts for r in _token_numbers(p)]


def numbers(text: str) -> list[set[str]]:
    """The readings of each number in the text."""
    return [r for m in NUMBER.finditer(normalized(text)) for r in _token_numbers(m.group(0))]


def range_end_years(source: str, max_year: int) -> set[str]:
    """The end year of each shortened year range of the source: "2000-21" gives "2021"."""
    out = set()
    for m in YEAR_RANGE.finditer(clean(source)):
        first = int(m.group(1))
        end = first // 100 * 100 + int(m.group(2))
        if RANGE_FIRST_YEAR <= first <= max_year and end > first:
            out.add(str(end))
    return out


def word_numbers(source: str) -> set[str]:
    """The figure of each number the source opens a sentence with in words: "Ninety-four patients" gives "94"."""
    return {str(_TENS[ten] + _UNITS[unit]) for ten, unit in WORD_NUMBER.findall(normalized(source))}


Day = tuple[int, int, str | None]  # day, month, and the year when the date has one


def _days(days: str, month: str, year: str | None) -> set[Day]:
    return {(int(d), _MONTHS3[month[:3].lower()], year) for d in re.findall("[0-9]+", days)}


def _digit_days(m: re.Match[str], day_first: bool = False) -> set[Day]:
    """The day a date in digits names. "12/07/2021" may be either order in an abstract; a summary is `day_first`."""
    if m["y3"]:
        return {(int(m["c3"]), int(m["b3"]), m["y3"])}
    pairs = [(int(m["b4"]), int(m["c4"]))] + ([] if day_first else [(int(m["c4"]), int(m["b4"]))])
    return {(d, mo, m["y4"]) for d, mo in pairs if 1 <= d <= 31 and 1 <= mo <= 12}


def split_dates(source: str) -> tuple[str, set[Day]]:
    """An article's source with each date reduced to its year, and the days those dates name."""
    days: set[Day] = set()

    def words(m: re.Match[str]) -> str:
        days.update(_days(m["d1"] or m["d2"], m["m1"] or m["m2"], year := m["y1"] or m["y2"]))
        return f" | {year or ''} | "  # the bars keep the year apart from the numbers around it

    def digits(m: re.Match[str]) -> str:
        found = _digit_days(m)
        days.update(found)
        return f" | {m['y3'] or m['y4']} | " if found else m[0]

    return ARTICLE_DATE.sub(words, DIGIT_DATE.sub(digits, normalized(source))), days


def without_source_dates(text: str, source: str, years: bool = True) -> str:
    """The text with each day that is a date of the source taken out. A day that is not in the source, or is there
    with another year, stays; so does the year, to be checked as a number. With `years`
    off, the year of a date `without_dates` knows is free: it goes too, and the day matches in any year."""
    days = split_dates(source)[1]

    def known(day: Day) -> bool:
        return any(day[:2] == d[:2] and (not years or None in (day[2], d[2]) or day[2] == d[2]) for d in days)

    def year(m: re.Match[str], y: str | None) -> str:
        return y or "" if years or not DATE.search(m[0]) else ""

    def words(m: re.Match[str]) -> str:
        found = [day for d in re.findall("[0-9]+", m["d"]) for day in _days(d, m["m"], m["y"])]
        left = [str(d[0]) for d in found if not known(d)]
        if len(left) == len(found):
            return m[0]
        # `without_dates` reads the last day of a list as the date, so only an unknown last day keeps its month.
        tail = m[0][m.end("d") - m.start():] if not years and not known(found[-1]) else ""
        return f" | {' | '.join(left)}{tail} | {year(m, m['y'])} | "

    def digits(m: re.Match[str]) -> str:
        found = _digit_days(m, day_first=True)
        return f" | {year(m, m['y3'] or m['y4'])} | " if found and all(map(known, found)) else m[0]

    in_digits = {d[:2] for m in DIGIT_DATE.finditer(normalized(source)) for d in _digit_days(m)}
    text = SHORT_DATE.sub(lambda m: " | " if (int(m[1]), int(m[2])) in in_digits else m[0],
                          DIGIT_DATE.sub(digits, normalized(text)))
    return SUMMARY_DATE.sub(words, text)


def ungrounded(text: str, source: str, max_year: int) -> int:
    """How many numbers of the text share no reading with a number of the source. Its numbers include the end
    year of a shortened year range and a number in words that opens a sentence; the day and month of its dates
    ground only the same date."""
    known = set().union(*numbers(split_dates(source)[0]), range_end_years(source, max_year), word_numbers(source))
    return sum(1 for r in numbers(without_source_dates(text, source)) if not r & known)


def without_dates(text: str, max_year: int) -> str:
    text = DATE.sub(" ", normalized(text))
    return YEAR_AFTER.sub(lambda m: " " if FIRST_YEAR <= int(m.group(1)) <= max_year else m.group(0), text)


def non_date_numbers(text: str, max_year: int) -> int:
    return len(numbers(without_dates(text, max_year)))


def title_numbers(title: str) -> set[str]:
    """The readings of a source title's numbers; a date gives only its four-digit year."""
    # The bars keep a year apart from the numbers around it: "5 300" would read as 5300.
    bare = SOURCE_DATE.sub(lambda m: f" | {' '.join(re.findall('[0-9]{4}', m[0]))} | ", normalized(title))
    return set().union(*numbers(bare))


def url_year(url: str, max_year: int) -> str | None:
    """The year of the document in an address that ends in "atualizacao-<year>", or None."""
    try:
        m = URL_YEAR.search(urlsplit(url).path)
    except ValueError:  # a malformed address (CI reads hand-edited ones)
        return None
    return m.group(1) if m and FIRST_YEAR <= int(m.group(1)) <= max_year else None


def title_ungrounded(titulo: str, source_titles: Collection[str], max_year: int, url: str = "") -> int:
    """How many numbers of a tier 2 `titulo`, dates aside, are neither in the source's title nor the year
    its address (`url`, which grounding matched) ends in. Source titles that normalize alike ("1,5" and
    "1 5") must all have the number. The year counts only as four plain digits: "2.026" is a quantity."""
    known = set.intersection(*map(title_numbers, source_titles)) if source_titles else set()
    year = url_year(url, max_year)
    return sum(1 for m in NUMBER.finditer(normalized(without_dates(titulo, max_year))) if m.group(0) != year
               for r in _token_numbers(m.group(0)) if not r & known)


# ---------------------------------------------------------------- doses


def load_dose(path: Path = DOSE_PATTERNS) -> re.Pattern[str]:
    cfg = json.loads(path.read_text(encoding="utf-8"))
    flags = re.IGNORECASE if "i" in cfg["flags"] else 0
    return re.compile("|".join(f"(?:{p})" for p in cfg["patterns"]), flags)


def attribution_pattern(phrases: Iterable[str]) -> re.Pattern[str]:
    alts = [r"\s+".join(re.escape(w) for w in p.split()) for p in phrases if p.split()]
    if not alts:
        raise ValueError("the attribution list is empty")
    return re.compile(rf"(?<![^\W_])(?:{'|'.join(alts)})(?![^\W_])", re.IGNORECASE)


def sentences(text: str) -> list[str]:
    return [s for s in SENTENCE_END.split(" ".join(normalized(text).split())) if s]


# ---------------------------------------------------------------- the gate


@dataclass(frozen=True)
class Gate:
    dose: re.Pattern[str]
    attribution: re.Pattern[str]
    rules: ac.Rules
    max_year: int
    list_names: frozenset[str]
    home_languages: frozenset[str]

    @classmethod
    def load(cls, max_year: int, rules: ac.Rules | None = None,
             environ: Mapping[str, str] | None = None) -> "Gate":
        """The gate with the names from the environment (raises `authorship_check.SetupError`
        when they are missing), unless `rules` is given."""
        cfg = json.loads(CONTENT_GATE.read_text(encoding="utf-8"))
        return cls(load_dose(), attribution_pattern(cfg["attribution"]),
                   rules if rules is not None else ac.load_rules(environ), max_year,
                   frozenset(cfg["listPages"]["names"]), frozenset(cfg["listPages"]["languages"]))

    def has_dose(self, text: str) -> bool:
        return bool(self.dose.search(normalized(text)))

    def unattributed_dose(self, text: str) -> bool:
        return any(self.dose.search(s) and not self.attribution.search(s) for s in sentences(text))

    def _names(self, field: str, text: str) -> str | None:
        found = ac.scan_text(text, field, self.rules)
        return f"names check: {field} {found[0].kind} #{found[0].index}" if found else None

    def url_reason(self, url: str) -> str | None:
        """The names check on a URL alone, before the URL is logged."""
        return self._names("url", url)

    def is_list_page(self, url: str, sources: Mapping) -> bool:
        """Whether an allowed tier 2 URL is a source's home page or a known list page (PDL-220)."""
        parts = urllib.parse.urlsplit(url)
        path = [s for s in urllib.parse.unquote(parts.path).lower().split("/") if s]
        if path and path[-1] in self.list_names:
            return True
        roots = [e["domain"].split("/")[1:] for e in sources["tier2"] if e.get("host") == parts.hostname]
        root = next((r for r in roots if r == path[:len(r)]), [])
        rest = path[len(root):]
        # SBP serves its documents at /?acervo_download=1&post_id=...: a query is never a home page.
        return not parts.query and (not rest or (len(rest) == 1 and rest[0] in self.home_languages))

    def content_reason(self, item: Mapping[str, str], source: str | None,
                       source_titles: Collection[str] | None) -> str | None:
        """Why the item's published text breaks a content rule, or None. `source` is a journal
        article's abstract and title; None skips the number check of an article (CI offline).
        `source_titles` are the raw titles a tier 2 item was grounded on; None skips the number check
        of its `titulo` alone (CI: the search results are not in the PR). The job always gives them."""
        tier1 = item["categoria"] == "artigo"
        for f in ITEM_TEXT:
            if RAW_HTML.search(item[f]):
                return f"raw HTML in {f}"
            if CYRILLIC.search(item[f]):
                return f"Cyrillic letter in {f}"
        for f in (*ITEM_TEXT, "url"):
            if why := self._names(f, item[f]):
                return why
        for f in ITEM_TEXT:
            if not tier1 and self.has_dose(item[f]):
                return f"dose in a tier 2 item ({f})"
            if tier1 and self.unattributed_dose(item[f]):
                return f"unattributed dose in {f}"
        for f in ITEM_TEXT:
            if tier1 and source is not None and (n := ungrounded(item[f], source, self.max_year)):
                return f"{n} number(s) in {f} not in the abstract"
            if not tier1 and f == "titulo":
                if source_titles is not None and (
                        n := title_ungrounded(item[f], source_titles, self.max_year, item["url"])):
                    return f"{n} number(s) in {f} neither a date nor in the source title"
            elif not tier1 and (n := non_date_numbers(item[f], self.max_year)):
                return f"{n} number(s) other than a date in {f}"
        return None

    def edition_reason(self, fields: Mapping[str, object], sources: list[str] | None) -> str | None:
        """Why the edition title or summary breaks a content rule, or None. Any dose there
        stops the edition (no item to drop); a number must be a date or appear in `sources`, the
        placed articles' abstracts and titles (None skips the number check: CI offline)."""
        texts = [(f, str(fields[f])) for f in EDITION_TEXT]
        joined = "\n".join(sources or [])
        for f, text in texts:
            if RAW_HTML.search(text):
                return f"raw HTML in {f}"
            if CYRILLIC.search(text):
                return f"Cyrillic letter in {f}"
            if why := self._names(f, text):
                return why
            if self.has_dose(text):
                return f"dose in {f}"
            # Any date is free here; the source's own go first, so that "8 a 12 de dezembro" leaves no 8 behind.
            if sources is not None and (n := ungrounded(
                    without_dates(without_source_dates(text, joined, years=False), self.max_year), joined, self.max_year)):
                return f"{n} number(s) in {f} neither a date nor in a placed article"
        return None


def grounding_reason(item: Mapping[str, str], candidate: Mapping[str, str] | None,
                     results: Mapping[str, Collection[str]]) -> str | None:
    """Why the item is not one of this run's candidates or search results, or None."""
    title = norm_title(item["tituloOriginal"])
    if item["categoria"] == "artigo":
        if candidate is None:
            return "not a collected candidate"
        return None if title == norm_title(candidate["title"]) else "tituloOriginal differs from the candidate's title"
    titles = results.get(item["url"])
    if titles is None:
        return "URL not among this run's search results"
    return None if title in titles else "tituloOriginal differs from the search result's title"


def results_by_url(found: Iterable[Mapping[str, object]]) -> dict[str, dict[str, set[str]]]:
    """Search results as URL -> normalized title -> raw titles (one URL may come back under several
    titles). Grounding matches the normalized one; the number check reads the raw ones, because
    normalizing turns "1,5" into "1 5" and COVID-19 into "covid 19"."""
    out: dict[str, dict[str, set[str]]] = {}
    for r in found:
        if isinstance(r.get("url"), str):
            title = str(r.get("title") or "")
            out.setdefault(r["url"], {}).setdefault(norm_title(title), set()).add(title)
    return out


def article_source(candidate: Mapping[str, str]) -> str:
    """The text an article is checked against. The line break marks the abstract's first word as an opening one."""
    return f"{candidate['title']}\n{candidate['abstract']}"
