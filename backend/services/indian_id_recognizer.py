"""Presidio recognizers for Indian IDs, mobile numbers and labelled names.

Scores are set so that a match clears the 0.7 default threshold only when its
structure (checksum, state code, year) or nearby words support it.
"""

import re

from presidio_analyzer import EntityRecognizer, RecognizerResult

STATE_CODES = (
    "AN AP AR AS BR CG CH DD DL DN GA GJ HP HR JH JK KA KL LA LD MH ML MN MP MZ "
    "NL OD OR PB PY RJ SK TN TR TS TG UK UA UP WB"
).split()

_D = [
    [(i + j) % 5 if i < 5 and j < 5
     else (i + j - 5) % 5 + 5 if i < 5
     else (i - j) % 5 + 5 if j < 5
     else (i - j) % 5
     for j in range(10)]
    for i in range(10)
]
_P = [list(range(10))]
for _ in range(7):
    _P.append([[1, 5, 7, 6, 2, 8, 3, 0, 9, 4][x] for x in _P[-1]])


def aadhaar_checksum_ok(number: str) -> bool:
    """Verhoeff check over the 12 digits, ignoring separators."""
    digits = [int(c) for c in number if c.isdigit()]
    check = 0
    for i, digit in enumerate(reversed(digits)):
        check = _D[check][_P[i % 8][digit]]
    return len(digits) == 12 and check == 0


class RegexRecognizer(EntityRecognizer):
    """One regular expression plus a scoring rule. Group "v", if present, is the value."""

    entity = ""
    regex: re.Pattern = re.compile(r"(?!)")
    subtype: str | None = None

    def __init__(self) -> None:
        super().__init__(supported_entities=[self.entity], name=type(self).__name__)

    def load(self) -> None:
        """Nothing to load; required by Presidio."""

    def score(self, value: str, before: str) -> float:
        """Confidence for ``value``; ``before`` is the text just before it on the same line."""
        raise NotImplementedError

    def analyze(self, text, entities, nlp_artifacts=None) -> list[RecognizerResult]:
        if self.entity not in entities:
            return []
        results = []
        for match in self.regex.finditer(text):
            start, end = match.span("v" if "v" in self.regex.groupindex else 0)
            before = text[max(0, start - 40):start].rsplit("\n", 1)[-1].lower()
            score = self.score(text[start:end], before)
            if score > 0:
                results.append(
                    RecognizerResult(
                        self.entity, start, end, score,
                        recognition_metadata={"subtype": self.subtype} if self.subtype else {},
                    )
                )
        return results


class AadhaarRecognizer(RegexRecognizer):
    """12 digits, optionally grouped. Needs a valid checksum or an Aadhaar label.

    The label fallback matters for OCR, where one misread digit breaks the checksum.
    """

    entity, subtype = "AADHAAR", "IndianGovtID"
    regex = re.compile(r"(?<![\d-])[2-9]\d{3}[ \t-]{0,2}\d{4}[ \t-]{0,2}\d{4}(?![\d-])")
    label = re.compile(r"aadh?aa?r|\buid(ai)?\b|आधार")

    def score(self, value: str, before: str) -> float:
        labelled = bool(self.label.search(before))
        if aadhaar_checksum_ok(value):
            return 1.0 if labelled else 0.9
        return 0.75 if labelled else 0.0


class PANRecognizer(RegexRecognizer):
    """Five letters, four digits, one letter; the 4th letter is a holder type."""

    entity, subtype = "PAN", "IndianGovtID"
    regex = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b", re.I)

    def score(self, value: str, before: str) -> float:
        return 0.95 if value[3].upper() in "ABCFGHJLPT" else 0.75


class DrivingLicenseRecognizer(RegexRecognizer):
    """State, RTO code, optional letters, year and 7-digit serial, with any separators."""

    entity, subtype = "DRIVING_LICENSE", "IndianGovtID"
    regex = re.compile(
        rf"\b(?:{'|'.join(STATE_CODES)})[ -]?\d{{2}}[ -]?(?:[A-Z]{{1,2}}[ -]?)?"
        r"(?:19|20)\d{2}[ -]?\d{7}\b",
        re.I,
    )

    def score(self, value: str, before: str) -> float:
        return 0.9


class IndianMobileRecognizer(RegexRecognizer):
    """10-digit Indian mobile number. Bare digits labelled as something else are skipped."""

    entity = "PHONE_NUMBER"
    regex = re.compile(r"(?<![\w+])(?:\+?91[ -]?|0)?[6-9]\d{4}[ -]?\d{5}(?![\w-])")
    other = re.compile(r"account|a/c|order|invoice|track|shipment|ticket|reference|\bref\b")
    phone = re.compile(r"phone|mobile|contact|whats ?app|call|\btel")

    def score(self, value: str, before: str) -> float:
        if value.startswith("+91") or self.phone.search(before):
            return 0.9
        return 0.0 if self.other.search(before) else 0.75


class LabelledNameRecognizer(RegexRecognizer):
    """Capitalised words after a form label, which the statistical model often misses."""

    entity = "PERSON"
    regex = re.compile(
        r"(?i:\b(?:name|applicant|employee|proprietor|holder|nominee|guardian|father|mother)"
        r"(?:'s name)?)[ \t]*[:\-][ \t]*(?:(?:Mr|Mrs|Ms|Dr|Shri|Smt)\.? )?"
        r"(?P<v>[A-Z][A-Za-z.']+(?: [A-Z][A-Za-z.']*){0,3})"
    )

    def score(self, value: str, before: str) -> float:
        return 0.85


def get_indian_id_recognizers() -> list[EntityRecognizer]:
    """All custom recognizers."""
    return [
        AadhaarRecognizer(),
        PANRecognizer(),
        DrivingLicenseRecognizer(),
        IndianMobileRecognizer(),
        LabelledNameRecognizer(),
    ]


# --- OCR text only -------------------------------------------------------------
# Tesseract swaps O/0 and I/1, and inserts spaces or dots inside numbers. These
# patterns accept that, at the cost of more false alarms, so typed text skips them.

_OCR_DIGIT = r"[0-9OoQIl|SB]"
_OCR_FIX = str.maketrans("OoQIl|SB", "00011158")


def _digits(value: str) -> int:
    return sum(c.isdigit() for c in value)


class OcrAadhaarRecognizer(AadhaarRecognizer):
    """Aadhaar with misread digits or stray separators."""

    regex = re.compile(rf"(?<!\w)(?:{_OCR_DIGIT}[ .\-]{{0,2}}){{11}}{_OCR_DIGIT}(?!\w)")

    def score(self, value: str, before: str) -> float:
        if _digits(value) < 9:
            return 0.0
        return min(super().score(value.translate(_OCR_FIX), before), 0.8)


class OcrPANRecognizer(PANRecognizer):
    """PAN with misread digits, a digit as last letter, or one doubled letter."""

    regex = re.compile(rf"\b[A-Z]{{5,6}}{_OCR_DIGIT}{{4}}[A-Z0-9]\b")

    def score(self, value: str, before: str) -> float:
        return 0.75 if _digits(value) >= 2 else 0.0


class OcrDrivingLicenseRecognizer(DrivingLicenseRecognizer):
    """Licence number with misread digits or stray separators."""

    regex = re.compile(
        rf"\b(?:{'|'.join(STATE_CODES)})(?:[ .\-]{{0,2}}{_OCR_DIGIT}){{2}}"
        rf"(?:[ .\-]?[A-Z]{{1,2}})?(?:[ .\-]{{0,2}}{_OCR_DIGIT}){{11}}(?!\w)"
    )

    def score(self, value: str, before: str) -> float:
        return 0.75 if _digits(value) >= 9 else 0.0


class OcrMobileRecognizer(IndianMobileRecognizer):
    """Mobile number with misread digits or stray separators."""

    regex = re.compile(
        rf"(?<!\w)(?:\+?9[1Il][ .\-]{{0,2}})?[6-9](?:[ .\-]{{0,2}}{_OCR_DIGIT}){{9}}(?!\w)"
    )

    def score(self, value: str, before: str) -> float:
        return min(super().score(value, before), 0.75) if _digits(value) >= 8 else 0.0


class OcrEmailRecognizer(RegexRecognizer):
    """Email address with a stray space inside it."""

    entity = "EMAIL_ADDRESS"
    regex = re.compile(
        r"(?:[\w+\-]*[.\d][\w.+\-]* )?[\w.+\-]+ ?@ ?[\w\-]+(?: ?\. ?[\w\-]+)+"
    )

    def score(self, value: str, before: str) -> float:
        return 0.8


OCR_RECOGNIZERS = [
    OcrAadhaarRecognizer(),
    OcrPANRecognizer(),
    OcrDrivingLicenseRecognizer(),
    OcrMobileRecognizer(),
    OcrEmailRecognizer(),
]
