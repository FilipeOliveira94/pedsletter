"""What a reader comment may not hold (PDL-160). Deterministic and offline.

A comment is a reader's text that Filipe approved. It sits in the edition's
frontmatter (`artigos[n].comentarios`), so it is public from the first push:
`scripts/check_content.py` runs this check on the staged edition before the
commit (`scripts/hooks/pre-commit`) and again on the PR. Its shape (fields, UF,
length) is `validate_posts.comment_errors`. The lists are in
`src/config/comments.json`.

Numbers pass, because the comment is the reader's own words (Filipe, 2026-12-23).
What fails:

- a dose, attributed to the article or not: the patterns of
  `src/config/dose-patterns.json`, a numeral or digits before a unit ("dez
  gotas") and an amount per kilo. A weight in grams from 400 g up is not a dose
  unless it is given ("500 g de ...", "400 g por dia");
- sensitive numbers: a date with its day, a phone, document or record number, a
  registration, and one patient's age ("menino de 7 anos";
  "crianças de 2 a 5 anos" passes);
- a link, a bare domain, an e-mail, an @handle, Markdown link syntax, raw HTML;
- a term of `src/config/authorship.json` (registration, form of address). The
  blocked names run in the `authorship` job and the commit hook;
- a name-like word: a capitalized word in mid-sentence that is not in the item's
  own text, a disease, an acronym or a listed word. It stops full names, cities,
  hospitals, signatures and initials.

By design these pass, and Filipe's read is the guard: a single name that opens a
sentence ("Maria discorda"), a name in lower case, one written as an acronym
("ANA discorda"), one right after a clinical term ("doença de Maria"), a day
written "23.12", which reads as a decimal, and a frequency with no amount ("de
8/8h"). Only `comentarios` is read: a YAML comment or a made-up key elsewhere in
the file is not.

Reasons name the check, never the text that failed it.
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import authorship_check as ac
import gate as gt

CONFIG = Path(__file__).resolve().parent.parent / "src/config/comments.json"

_DASHES = dict.fromkeys(map(ord, "‐‑‒–—−"), "-")
_MONTH = rf"(?:{gt.MONTHS}|jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez)(?![^\W\d_])"
_D, _M = r"(?:3[01]|[12][0-9]|0?[1-9])", r"(?:1[0-2]|0?[1-9])"
DATE = re.compile(
    # The two separators match, so "2.5-10.5" is a range and not a date.
    rf"(?<![0-9])(?:{_D}\s*([./\-⁄∕])\s*{_M}\s*\1\s*(?:[0-9]{{4}}|[0-9]{{2}})"
    rf"|{_M}\s*([./\-⁄∕])\s*{_D}\s*\2\s*[0-9]{{4}}|[0-9]{{4}}\s*([./\-⁄∕])\s*{_M}\s*\3\s*{_D})(?![0-9])"
    rf"|(?<![0-9]){_D}\.?[º°ªo]?(?:\s*de\s+|[\s/.\-]*){_MONTH}"
    r"|(?<![0-9/])[0-3]?[0-9]/0[1-9](?![0-9/])"
    r"|(?<![0-9/])(?:1[3-9]|2[0-9]|3[01])/1[0-2](?![0-9/])"
    # "em 12/3" is a day; "em 2/3 dos pacientes" is a share.
    rf"|\b(?:em|dia|desde|até|entre)\s+{_D}/{_M}(?![0-9/])"
    r"(?!\s+(?:d[aeo]s?\b|casos|pacientes|crianças|lactentes|estudos|serviços|mmhg|cmhg))",
    re.IGNORECASE)
PRESSURE = re.compile(r"\b(?:PA|press[ãa]o(?:\s+arterial)?)\s+(?:(?:de|em|era|é)\s+)?[0-9]{1,3}\s*/\s*[0-9]{1,3}(?![0-9/])", re.IGNORECASE)
# Digits joined by separators a phone or a document uses. It counts from eight digits up when one
# group has four, so blood pressures and short ranges pass; a year range, round numbers and dotted
# thousands are plain numbers.
RUN = re.compile(r"[0-9](?:[\s.()/\-]{0,3}[0-9])+")
_THOUSANDS = r"[1-9][0-9]{0,2}(?:[. ][0-9]{3})+"
_YEAR = r"(?:19|20)[0-9]{2}"
PLAIN_RUN = re.compile(rf"{_THOUSANDS}(?:\s*[-/]\s*{_THOUSANDS})?|{_YEAR}\s*[-/]\s*{_YEAR}")
# "1500-2500 casos", but not "Ligue 3050-4000".
ROUND_RANGE = re.compile(r"[0-9]{2}[05]0\s*-\s*[0-9]{2}[05]0(?=\s*(?:g\b|[^\W\d_]{4,}s\b))")
DOCUMENT = re.compile(r"(?<![0-9.,])(?:[0-9]{7,}|[0-9]{3}[. ]?[0-9]{3}[. ]?[0-9]{3}\s*[-/ ]\s*[0-9]{2}"
                      r"|[0-9]{1,2}\.[0-9]{3}\.[0-9]{3}-[0-9Xx]|[0-9]{2}\.?[0-9]{3}-[0-9]{3})(?![0-9])")
PATIENT = (r"menin[oa]|garot[oa]|paciente|crianca|lactente|bebe|adolescente|escolar|filh[oa]|net[oa]|sobrinh[oa]|jovem|rapaz|moca"
           r"|gemeos|gemeas|mae|caso")
# Of these, weeks are the gestational age: "RN de 34 semanas".
NEWBORN = r"gestante|rn|recem-nascid[oa]|neonato"
# What stands between the person and the age, and what makes the number a time or a group instead.
AGE_LINKS = r"de|com|do|da|sexo|masculin[oa]|feminin[oa]|cerca|quase|apenas|so|hoje|agora|tem|tinha|fez|completou|meus?|minhas?|ja"
NOT_AN_AGE = "".join(rf"(?<!\b{w}\s)" for w in ("ha", "por", "em", "a", "ate", "ou", "durante", "apos", "cada", "ultimos", "proximos",
                                                "primeiros", "menos de", "menor de", "mais de", "maior de", "acima de", "abaixo de",
                                                "partir de"))
NOT_AN_AGE_AFTER = r"(?!\s+(?:a\s+[0-9]|depois|antes|apos|atras|de\s+(?!idade\b|vida\b)))"
PER_KILO = re.compile(r"[0-9]\s*(?:/|por)\s*(?:kg|quilos?)\b", re.IGNORECASE)
# After a weight in grams: "500 g de ceftriaxona" and "400 gramas por dia" are doses all the same.
GIVEN = re.compile(r"\s*(?:/|de\s+(?!peso|idade|nascimento)|por\s+(?:dia|dose|kg|quilo)|ao\s+dia)", re.IGNORECASE)
WEIGHT = re.compile(rf"(?:([1-9][0-9]*|{_THOUSANDS})\s*(?:-|a|até)\s*)?([1-9][0-9]*|{_THOUSANDS})\s*(?:g|gramas)", re.IGNORECASE)
MIN_WEIGHT_G = 400
LINK = re.compile(r"[a-z][a-z0-9+.\-]*://|\bwww\.|@|\]\s*[(\[:]|\b(?:mailto|javascript):|[^\W_][\w\-]+\.[^\W\d_]{2,}"
                  r"|(?<![\w.])[^\W_]\.(?:me|co|com|br|net|org|io|ly|gl|app)\b|\barroba\b|\bponto\s+com\b|\w_\w"
                  r"|\b(?:insta(?:gram)?|face(?:book)?|twitter|tiktok|telegram|linkedin|youtube|whats(?:app)?|zap)\s*[:=]\s*[^\W\d]"
                  r"|\bmeu\s+(?:insta(?:gram)?|face(?:book)?|twitter|tiktok|telegram|linkedin|whats(?:app)?|zap)\s+é\b"
                  r"|\big\s*:\s*[^\W\d]", re.IGNORECASE)
WORD = re.compile(r"[^\W\d_][\w'’\-]*")
ACRONYM = re.compile(r"[A-ZÀ-ÖØ-Þ]{2,5}[0-9]*s?(?:-?[0-9]+[A-Z]?[0-9]*)?")
# "H5N1", "IgE", "SpO2", "HbA1c": no name is written so.
MARKER = re.compile(r"[A-Z][0-9]+[A-Za-z]?[0-9]*|[A-Z][a-z]{1,2}[A-Z][A-Z0-9]*[a-z]?")
ABBREVIATIONS = frozenset(("prof", "profa", "dr", "dra", "sr", "sra", "srta", "enf", "enfa"))
# "vitamina C.", "influenza A.": a letter that is not an initial.
LETTER_HEAD = re.compile(r"\b(?:vitaminas?|hepatites?|influenza|grupo|tipo|classe|categoria|grau|fator|prote[ií]na)\s+$",
                         re.IGNORECASE)
BIG_NUMERALS = ("cem", "cento", "duzentos", "trezentos", "quatrocentos", "quinhentos", "seiscentos", "setecentos",
                "oitocentos", "novecentos", "mil")
GRAMS = "gramas?"
PROFESSIONS = ("pediatr", "medic", "enferm", "neonat", "residente", "intensiv", "professor", "mae", "pai")
CLINICAL_SUFFIX = re.compile(r"[^\W\d_]{4,}(?:ite|ose|emia|patia|oma|v[ií]rus|virose|mabe|cilina|micina|xacino|azol|olona|sona|prazol|statina|terapia)s?", re.IGNORECASE)
# A term with its letters apart: "A B C" is read as "ABC" too.
SPACED = re.compile(r"(?<![^\W_])(?:[A-Za-z][\s.\-]+){2,}[A-Za-z](?![^\W_])")
# "unidades" of a hospital, not of insulin.
WARDS = (r"(?:neonata|basica|intensiva|hospital|pediatr|publica|privada|movei|do sus|da rede"
         r"|de (?:saude|terapia|internacao|atend|pronto|cuidad|emerg|urg|referencia))")
OPENERS = " \t\"'“”‘’«»()[]-*_…"


def bare(text: str) -> str:
    """Lower case without accents, for the word lists."""
    return "".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if unicodedata.category(c) != "Mn")


def _any(words: Iterable[str]) -> str:
    return "|".join(re.escape(w) for w in sorted(words, key=len, reverse=True))


def _is_weight(match: str) -> bool:
    m = WEIGHT.fullmatch(match.strip())
    return bool(m) and all(int(re.sub(r"\D", "", v)) >= MIN_WEIGHT_G for v in m.groups() if v)


@dataclass(frozen=True)
class CommentCheck:
    dose: re.Pattern[str]
    quantity: re.Pattern[str]
    label: re.Pattern[str]
    label_apart: re.Pattern[str]
    age: re.Pattern[str]
    day_in_words: re.Pattern[str]
    state_number: re.Pattern[str]
    listed: re.Pattern[str]
    clinical: re.Pattern[str]
    heads: frozenset[str]
    closings: frozenset[str]
    terms: ac.Rules

    @classmethod
    def load(cls, path: Path = CONFIG) -> "CommentCheck":
        cfg = json.loads(path.read_text(encoding="utf-8"))
        terms = json.loads(ac.CONFIG.read_text(encoding="utf-8"))["terms"]
        units, states = _any(map(bare, cfg["unidades"])), _any(cfg["ufs"])
        numerals = list(map(bare, cfg["numerais"]))
        number = rf"(?:[0-9]+(?:[.,][0-9]+)?|(?:{_any(numerals)}))"
        labels = _any(map(bare, cfg["rotulosSensiveis"]))
        heads = cfg["termosClinicos"]
        small = _any(n for n in numerals if n not in BIG_NUMERALS)
        return cls(
            dose=gt.load_dose(),
            # Digits before "gramas" are in the dose patterns; "mil gramas" is a weight.
            # Digits before "gramas" are in the dose patterns; "mil gramas" is a weight.
            quantity=re.compile(
                rf"(?:(?:\b(?:{_any(numerals)}|metade|terco|quarto)|[0-9])[\s)\-]*(?:(?:de|do|da|ou mais|ou menos|e meio|e meia)\s+)?(?:{units})"
                rf"|\b(?:{small})\s+{GRAMS}|\b(?:{_any(numerals)})\s+por\s+(?:kg|quilo)|(?:\b(?:{_any(numerals)})|[0-9])[\s\-]*(?:de\s+)?unidades(?!\s+{WARDS}))(?![^\W_])"
                r"(?!\s*(?:/|por)\s*[dm]?l\b)"),
            label=re.compile(rf"\b(?:{labels})\b[^\w]*(?:(?:n|no|numero|do sus|sus|{_any(map(bare, cfg['ufs']))})\b[^\w]*){{0,3}}[0-9]"),
            # Further apart, only a number that is not a year nor a count ("registro com 12345 pacientes").
            label_apart=re.compile(rf"\b(?:{labels})\b[^.!?;]{{0,30}}?(?<![0-9.,])(?!{_YEAR}(?![0-9]))[0-9]{{3,}}(?![0-9])(?!\s+[a-z]{{4,}}s\b)"),
            state_number=re.compile(rf"[0-9]{{3,}}\s*[-/]\s*(?:{states})\b|\b(?:{states})\s*[-/]?\s*[0-9]{{5,}}"
                                    rf"|(?<![0-9.,])(?!{_YEAR}\s)[0-9]{{4,}}\s+(?:{states})\b"),
            age=re.compile(
                rf"(?:\b(?:{PATIENT}|{NEWBORN})\b[\s,(]+(?:(?:{AGE_LINKS})[\s,(]+){{0,5}}{number}\s*"
                rf"(?:(?:anos?|mes|meses|dias?|semanas?\s+de\s+vida)\b|a\s*[0-9]+\s*m\b|[am](?=[,.;)]|$))"
                rf"|\b(?:{PATIENT})\b[\s,(]+(?:(?:{AGE_LINKS})[\s,(]+){{0,5}}{number}\s*semanas?\b"
                rf"|\b(?:{PATIENT}|{NEWBORN})\b[^.!?;]{{0,30}}?\b{NOT_AN_AGE}{number}\s*(?:anos?|(?:mes|meses|dias)\s+de\s+(?:idade|vida))\b){NOT_AN_AGE_AFTER}"),
            day_in_words=re.compile(rf"\b(?:{_any(numerals)}|primeiro)\s+de\s+{_MONTH}"),
            listed=re.compile(rf"(?<![\w\-])(?:{_any(cfg['palavras'] + cfg['doencas'] + cfg['vocabulario'])})(?![\w])", re.IGNORECASE),
            # "que mal Vicente" is not a disease.
            clinical=re.compile(rf"\b(?:(?:{_any(h for h in heads if h != 'mal')})(?:\s+de)?|mal\s+de)\s+$", re.IGNORECASE),
            heads=frozenset(map(bare, heads)),
            closings=frozenset(map(bare, cfg["fechos"])),
            terms=ac.Rules(terms=tuple(ac.compile_term(t) for t in terms), names=()),
        )

    def reason(self, text: str, item_text: str) -> str | None:
        """Why the comment cannot be published, or None. `item_text` is the item's own published text."""
        if gt.RAW_HTML.search(text) or gt.RAW_HTML.search(gt.clean(text)):
            return "raw HTML"
        if gt.CYRILLIC.search(text):
            return "Cyrillic letter"
        plain = " ".join(gt.normalized(text).translate(_DASHES).split())
        if LINK.search(plain):
            return "link or contact"
        joined = SPACED.sub(lambda m: re.sub(r"[\s.\-]", "", m[0]), plain)
        if any(ac.scan_text(t, "comment", self.terms) for t in (text, plain, joined)):
            return "authorship term"
        if why := self._sensitive_number(plain):
            return why
        if self._dose(plain):
            return "dose"
        if n := self.name_like(plain, item_text):
            return f"{n} name-like word(s)"
        return None

    def _dose(self, plain: str) -> bool:
        return (any(not _is_weight(m[0]) or GIVEN.match(plain, m.end()) for m in self.dose.finditer(plain))
                or bool(self.quantity.search(bare(plain)) or PER_KILO.search(plain)))

    def _sensitive_number(self, plain: str) -> str | None:
        low = bare(plain)
        if DATE.search(PRESSURE.sub(" ", plain)) or self.day_in_words.search(low):
            return "date with its day"
        if self.age.search(low):
            return "a patient's age"
        if any(p.search(low) for p in (self.label, self.label_apart)) or self.state_number.search(plain) or DOCUMENT.search(plain):
            return "document, record or contact number"
        if any(len(re.sub(r"\D", "", m[0])) >= 8 and re.search("[0-9]{4}", m[0]) and not PLAIN_RUN.fullmatch(m[0])
               and not ((r := ROUND_RANGE.match(plain, m.start())) and r.end() == m.end())
               for m in RUN.finditer(plain)):
            return "document, record or contact number"
        return None

    def name_like(self, plain: str, item_text: str) -> int:
        """How many capitalized words could name a person or a place."""
        known = {w for w in WORD.findall(" ".join(gt.clean(item_text).translate(_DASHES).split())) if len(w) > 1}
        listed = [m.span() for m in self.listed.finditer(plain)]
        words = list(WORD.finditer(plain))
        found = 0
        for i, m in enumerate(words):
            w, before, after = m[0], plain[:m.start()], plain[m.end():]
            if (not w[0].isupper() or w in known or bare(w) in self.heads
                    or any(a <= m.start() and m.end() <= b for a, b in listed)):
                continue
            elif CLINICAL_SUFFIX.fullmatch(w) or MARKER.fullmatch(w) or self.clinical.search(before):
                continue
            elif len(w) == 1:
                found += self._initial(before, after)
            elif ACRONYM.fullmatch(w):
                found += self._capitals(plain, words, i, known)
            else:
                found += not self._opens_sentence(before) or self._signs(w, before, after)
        return found

    @staticmethod
    def _initial(before: str, after: str) -> bool:
        """Whether a lone capital letter is an initial ("J. Silva"), not "vitamina C", "E. coli", "mmol/L" or "°C"."""
        if before and not (before[-1].isspace() or before[-1] in OPENERS + ",;:."):
            return False
        species = re.match(r"\.\s+([^\W\d_]{4,})", after)
        return after.startswith(".") and not (species and species[1].islower()) and not LETTER_HEAD.search(before)

    @staticmethod
    def _capitals(plain: str, words: list[re.Match[str]], i: int, known: set[str]) -> bool:
        """Whether an acronym stands beside another word in capitals, as "ANA SILVA" does."""
        beside = []
        if i:
            beside.append((words[i - 1][0], plain[words[i - 1].end():words[i].start()]))
        if i + 1 < len(words):
            beside.append((words[i + 1][0], plain[words[i].end():words[i + 1].start()]))
        return any(gap.isspace() and len(w) > 1 and w.isupper() and w not in known for w, gap in beside)

    def _opens_sentence(self, before: str) -> bool:
        head = before.rstrip(OPENERS)
        if not head:
            return True
        if head[-1] not in ".!?":
            return False
        last = WORD.search(head.split()[-1])
        if head[-1] != "." or not last:
            return True
        # The period of "Prof." or of an initial does not end a sentence.
        letter = len(last[0]) == 1 and last[0].isupper()
        return bare(last[0]) not in ABBREVIATIONS and not (letter and self._initial(head[:-1].removesuffix(last[0]), "."))

    def _signs(self, word: str, before: str, after: str) -> bool:
        """Whether the word closes the comment as a signature does: alone, or as in "Maria, SP"."""
        tail = re.fullmatch(r"\s*,\s*([^\W\d_]+)(?:\s+[^\W\d_]+)?[\s.!]*", after)
        alone = not after.strip(OPENERS + ".!?") or tail and (tail[1][0].isupper() or bare(tail[1]).startswith(PROFESSIONS))
        return bool(before.strip(OPENERS)) and bool(alone) and bare(word) not in self.closings
