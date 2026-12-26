"""Loader for the invented, labelled test set in ``realistic_docs.txt``.

The documents and labels were drafted by an AI assistant and need human review.

This is a TEST set. Never tune rules, choose thresholds or train on it.

The documents imitate real Indian paperwork but are invented: they are not collected
from real people. ``[[Asha Rao]]`` marks a name and ``[[PAN:^^^P^####^]]`` another type.
In ID and phone patterns ``#`` is a digit and ``^`` a letter, filled from a fixed seed, so
no plausible number is stored in the repository.

Labelling rules:
- Every mention of a person is labelled, including first names, initials and lower case.
- Titles (Dr., Shri, Mrs.) and notes in brackets are not part of the name.
- Streets, firms, institutions and places named after people are not labelled.
- ID numbers already masked in the source, such as XXXX XXXX 4410, are not labelled.
"""

import hashlib
import random
import re
from pathlib import Path

from eval.dataset import _verhoeff_digit

PATH = Path(__file__).with_name("realistic_docs.txt")
_MARK = re.compile(r"\[\[(?:(AADHAAR|PAN|DL|EMAIL|PHONE):)?(.+?)\]\]")
_TITLE = re.compile(
    r"^(?:(?:Mr|Mrs|Ms|Dr|Fr|Col|Shri|Smt|Thiru|Tmt|Late|Sardar|Baby of)\b\.? ?|\(Mrs\.\) )+"
)
_NOTE = re.compile(r"(?: \([^)]*\)| ji| Bhai Transport)$")


def digest() -> str:
    """Identifies the exact version of the test set a result was measured on."""
    return hashlib.sha256(PATH.read_bytes()).hexdigest()[:12]


def _fill(kind: str, pattern: str, r: random.Random) -> str:
    total, seen, digits, out = pattern.count("#"), 0, "", ""
    for c in pattern:
        if c == "#":
            seen += 1
            if kind == "AADHAAR" and seen == total:
                c = _verhoeff_digit(digits)
            elif seen == 1 and kind in ("AADHAAR", "PHONE"):
                c = str(r.randint(2 if kind == "AADHAAR" else 6, 9))
            else:
                c = str(r.randint(0, 9))
            digits += c
        elif c == "^":
            c = r.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
        out += c
    return out


def load() -> list[dict]:
    """Return ``[{"id", "text", "spans": [(start, end, type), ...]}, ...]``."""
    docs = []
    for block in re.split(r"^=== ", PATH.read_text(encoding="utf-8"), flags=re.M)[1:]:
        doc_id, body = block.split("\n", 1)
        r, text, spans, cursor = random.Random(doc_id), "", [], 0
        for match in _MARK.finditer(body):
            text += body[cursor : match.start()]
            kind, value = match.groups()
            lead = 0
            if kind is None:
                kind, label = "PERSON", value
                if title := _TITLE.match(label):
                    lead = title.end()
                label = _NOTE.sub("", label[lead:])
            else:
                if kind != "EMAIL":
                    value = _fill(kind, value, r)
                kind, label = "DRIVING_LICENSE" if kind == "DL" else kind, value
            start = len(text) + lead
            spans.append((start, start + len(label), kind))
            text += value
            cursor = match.end()
        docs.append({"id": doc_id.strip(), "text": text + body[cursor:], "spans": spans})
    return docs
