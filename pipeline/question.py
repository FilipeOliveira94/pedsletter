"""What the discussion question of an edition may not hold (PDL-165). Deterministic and offline.

The write model gives one question per ranked item (`pergunta`). The job publishes the one of the
best-ranked published item whose question passes this check (`edition.choose_question`), and none when
no question passes. `scripts/check_content.py` runs the same check on the PR, against the same item
text, so a question the job accepted never stops its edition there. The lists are in
`src/config/question.json`.

What fails:

- anything but one sentence that starts with a listed opener ("Como", "Quais") and ends in "?";
- any number, in digits or words, even one that is in the item: a question needs none. "um", "uma"
  and "meio" are ordinary words too, and "tipo 1" and "tipo 2" pass when the item has them;
- any dose, and the words "dose", "posologia" and "kg" on their own;
- a word that turns the question into advice ("devemos", "recomenda", "que tal") or that asks for one
  patient's case ("conte", "um caso");
- Markdown characters and invisible ones, which the page would show or obey: it prints the text as it is;
- raw HTML, Cyrillic letters and blocked names (`gate.Gate.edition_reason`), and links, forms of
  address and capitalized words that are not in the item (`comments.CommentCheck`).

It reads words, not meaning: a question that takes for granted something the item does not say
passes. The prompt asks for none.

Reasons name the check, never the text that failed it.
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

import comments as cm
import gate as gt

CONFIG = Path(__file__).resolve().parent.parent / "src/config/question.json"
# A sentence that ends before the last character. The period of "E. coli" does not end one.
ENDS_EARLIER = re.compile(r"(?<!\b[A-Z])[.…](?=\s)|[!?;:]")
MARKDOWN = re.compile(r"[*_`\[\]{}\\|~#]")
BETTER = r"melhor\s+(?:nao\s+)?\w+[aeiou]r"  # "melhor suspender", "melhor não usar"


def _words(words: list[str]) -> str:
    """The listed words as whole words, for text that went through `comments.bare`."""
    alts = (r"\s+".join(map(re.escape, cm.bare(w).split())) for w in sorted(words, key=len, reverse=True))
    return rf"(?<![\w])(?:{'|'.join(alts)})(?![\w])"


def item_text(item: Mapping[str, str]) -> str:
    """The item's published text. Its topic and the source's own title are not in the file, so the PR
    could not compare with them."""
    return " ".join(item[k] for k in gt.ITEM_TEXT)


@dataclass(frozen=True)
class QuestionCheck:
    limit: int
    opener: re.Pattern[str]
    dose: re.Pattern[str]
    number: re.Pattern[str]
    item_number: re.Pattern[str]
    advice: re.Pattern[str]
    case: re.Pattern[str]
    comment: cm.CommentCheck

    @classmethod
    def load(cls) -> "QuestionCheck":
        cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
        numerals = json.loads(cm.CONFIG.read_text(encoding="utf-8"))["numerais"]
        free = set(cfg["numerosLivres"])
        return cls(
            limit=cfg["maxCaracteres"],
            opener=re.compile(_words(cfg["aberturas"])),
            dose=re.compile(_words(cfg["dose"])),
            number=re.compile(_words([n for n in (*numerals, *cfg["numeros"]) if n not in free])),
            # "tipo 1" is not in "tipo 1,5".
            item_number=re.compile(_words(cfg["numerosDoItem"]) + r"(?![.,·/][0-9])", re.IGNORECASE),
            advice=re.compile(rf"{_words(cfg['conselho'])}|\b{BETTER}\b"),
            case=re.compile(_words(cfg["relato"])),
            comment=cm.CommentCheck.load(),
        )

    def reason(self, text: object, item: str, gate: gt.Gate) -> str | None:
        """Why the question cannot be published, or None. `item` is `item_text` of the item it is about."""
        text = " ".join(text.split()) if isinstance(text, str) else ""
        if not text:
            return "not text"
        if len(text) > self.limit:
            return f"over {self.limit} characters"
        # First: what these find would also fail a rule below, which would name the wrong cause.
        if why := gate.edition_reason({"titulo": text, "resumo": ""}, None):
            if not why.startswith("dose"):
                return why.replace("titulo", "pergunta")
        if any(unicodedata.category(c) in ("Cf", "Cc") for c in text):
            return "an invisible character"
        plain = gt.normalized(text)
        if cm.LINK.search(plain):
            return "link or contact"
        if MARKDOWN.search(plain):
            return "Markdown"
        if not plain.endswith("?") or ENDS_EARLIER.search(plain[:-1]):
            return "not one question"
        low = cm.bare(plain)
        if not self.opener.match(low):
            return "does not start as an open question"
        known = {" ".join(m[0].casefold().split()) for m in self.item_number.finditer(gt.normalized(item))}
        # In its own case: the gate reads "COVID-19" as a name by its capitals.
        rest = self.item_number.sub(lambda m: " " if " ".join(m[0].casefold().split()) in known else m[0], plain)
        if gt.numbers(rest) or self.number.search(cm.bare(rest)):
            return "a number"
        if self.dose.search(low) or gate.has_dose(text):
            return "a dose"
        if self.advice.search(low):
            return "advice"
        if self.case.search(low):
            return "asks for a case"
        return self.comment.reason(text, item)
