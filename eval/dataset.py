"""Seeded generator for a SYNTHETIC labelled PII dataset (no real personal data).

Each document is a few lines built from templates. Gold spans are recorded as the
text is assembled. Templates include lines with and without context keywords, and
"hard negative" lines (order numbers, part codes) that must not be flagged.
"""

import random
import string

FIRST = ["Aarav", "Priya", "Rohan", "Ananya", "Vikram", "Sneha", "Arjun", "Kavya", "Rahul", "Meera"]
LAST = ["Sharma", "Iyer", "Patel", "Reddy", "Nair", "Gupta", "Menon", "Das", "Joshi", "Khan"]
STATES = ["MH", "DL", "KA", "TN", "KL", "GJ", "RJ", "UP", "WB", "TS"]


def _digits(r: random.Random, n: int) -> str:
    return "".join(r.choice(string.digits) for _ in range(n))


def _letters(r: random.Random, n: int) -> str:
    return "".join(r.choice(string.ascii_uppercase) for _ in range(n))


def _verhoeff_digit(number: str) -> str:
    """Check digit used by real Aadhaar numbers (Verhoeff algorithm)."""
    d = [[(i + j) % 5 if i < 5 and j < 5 else
          (i + j - 5) % 5 + 5 if i < 5 else
          (i - j) % 5 + 5 if j < 5 else
          (i - j) % 5 for j in range(10)] for i in range(10)]
    perm = [1, 5, 7, 6, 2, 8, 3, 0, 9, 4]
    check, row = 0, list(range(10))
    for digit in reversed(number + "0"):
        check = d[check][row[int(digit)]]
        row = [perm[x] for x in row]
    return str(next(x for x in range(10) if d[check][x] == 0))


def _value(r: random.Random, kind: str) -> str:
    if kind == "AADHAAR":
        raw = str(r.randint(2, 9)) + _digits(r, 10)
        raw += _verhoeff_digit(raw)
        sep = r.choice([" ", "-", ""])
        return sep.join([raw[:4], raw[4:8], raw[8:]])
    if kind == "PAN":
        # 4th letter is the holder type; "P" means an individual.
        return _letters(r, 3) + "P" + _letters(r, 1) + _digits(r, 4) + _letters(r, 1)
    if kind == "DRIVING_LICENSE":
        sep = r.choice([" ", "-", ""])
        return sep.join(
            [f"{r.choice(STATES)}{r.randint(1, 50):02d}", str(r.randint(2000, 2024)), _digits(r, 7)]
        )
    if kind == "EMAIL":
        return f"{r.choice(FIRST).lower()}.{r.choice(LAST).lower()}{r.randint(1, 99)}@example.com"
    if kind == "PHONE":
        number = str(r.randint(6, 9)) + _digits(r, 9)
        return r.choice([f"+91 {number[:5]} {number[5:]}", f"+91-{number}", number])
    if kind == "PERSON":
        return f"{r.choice(FIRST)} {r.choice(LAST)}"
    raise ValueError(kind)


TEMPLATES = {
    "AADHAAR": ["Aadhaar Number: {}", "UIDAI reference {} was verified.", "ID submitted: {}"],
    "PAN": ["PAN: {}", "Permanent Account Number {} is on file.", "Tax reference: {}"],
    "DRIVING_LICENSE": ["Driving License: {}", "DL No {}", "Vehicle permit holder: {}"],
    "EMAIL": ["Email: {}", "Send the report to {} by Friday."],
    "PHONE": ["Phone: {}", "Mobile number {}", "You can reach the applicant on {}."],
    "PERSON": ["Name: {}", "The form was signed by {} yesterday."],
}

# Phrasings kept aside: detector rules were never tuned against these.
HOLDOUT_TEMPLATES = {
    "AADHAAR": ["Aadhaar card - {}", "Identity proof number is {}.", "{} (Aadhaar)"],
    "PAN": ["PAN card {}", "Income tax ID: {}", "Kindly quote {} on the invoice."],
    "DRIVING_LICENSE": ["Licence No: {}", "Driver ID {}", "She showed {} at the checkpoint."],
    "EMAIL": ["E-mail ID - {}", "Copy {} on the thread."],
    "PHONE": ["Contact No: {}", "WhatsApp {}", "His number is {}."],
    "PERSON": ["Applicant: {}", "Please ask {} to countersign."],
}

FILLER = [
    "EMPLOYEE VERIFICATION FORM",
    "Please find the details below.",
    "This document is for internal processing only.",
    "Department: Engineering",
    "The request was approved after review.",
]


def _negative(r: random.Random) -> str:
    return r.choice(
        [
            f"Order ID: 1{_digits(r, 11)}",
            f"Shipment tracking {r.randint(2, 9)}{_digits(r, 11)}",
            f"Account reference {r.randint(6, 9)}{_digits(r, 9)}",
            f"Invoice total: Rs {r.randint(1000, 99999)}.00",
            f"Part code {_letters(r, 3)}-{_digits(r, 4)}",
            f"Ticket {_digits(r, 6)} closed on 12/03/2025",
            f"GSTIN reference 27{_letters(r, 5)}{_digits(r, 4)}{_letters(r, 1)}1Z{_letters(r, 1)}",
        ]
    )


def generate(n_docs: int = 200, seed: int = 42, holdout: bool = False) -> list[dict]:
    """Return ``[{"text": str, "spans": [(start, end, type), ...]}, ...]``."""
    r = random.Random(seed)
    templates = HOLDOUT_TEMPLATES if holdout else TEMPLATES
    docs = []
    for _ in range(n_docs):
        lines: list[tuple[str, str | None, str]] = [(r.choice(FILLER), None, "")]
        for kind in r.sample(list(templates), r.randint(0, 4)):
            value = _value(r, kind)
            lines.append((r.choice(templates[kind]), kind, value))
        lines += [(_negative(r), None, "") for _ in range(r.randint(0, 2))]
        r.shuffle(lines)

        text, spans = "", []
        for template, kind, value in lines:
            if kind:
                start = len(text) + template.index("{}")
                spans.append((start, start + len(value), kind))
                text += template.format(value) + "\n"
            else:
                text += template + "\n"
        docs.append({"text": text, "spans": spans})
    return docs
