#!/usr/bin/env python3
"""Measure leakage on synthetic scans: draw a page, degrade it, OCR it, redact it.

Usage:  python -m eval.evaluate_scans [--docs 40] [--seed 7] [--json report.json]

A value counts as leaked if its letters and digits appear in the redacted text. A
value OCR misread is reported separately: it is garbled, but parts may be readable.
"""

import argparse
import io
import json
import random
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from backend.core.types import RedactionLevel
from backend.services.document_processor import DocumentProcessor
from backend.services.pii_detector import get_detector
from backend.services.redaction_engine import RedactionEngine
from eval.dataset import SPLITS, TEMPLATES, generate


def squash(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def scan(text: str, seed: int) -> bytes:
    """Slightly tilted, blurred, speckled page."""
    r = random.Random(seed)
    lines = text.splitlines()
    page = Image.new("L", (1650, 200 + 80 * len(lines)), 250)
    draw = ImageDraw.Draw(page)
    font = ImageFont.load_default(size=r.choice([34, 38, 42]))
    for i, line in enumerate(lines):
        draw.text((100, 80 + 80 * i), line, fill=40, font=font)
    page = page.rotate(r.uniform(-1.2, 1.2), fillcolor=250, resample=Image.BICUBIC)
    page = page.filter(ImageFilter.GaussianBlur(r.uniform(0.3, 1.3)))
    draw = ImageDraw.Draw(page)
    for _ in range(600):
        draw.point((r.randrange(page.width), r.randrange(page.height)), fill=r.randrange(120))
    buffer = io.BytesIO()
    page.save(buffer, "JPEG", quality=70)
    return buffer.getvalue()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--docs", type=int, default=40)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--split", choices=SPLITS, default="final")
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()

    docs = [d for d in generate(args.docs, args.seed, args.split) if d["spans"]]
    images = [scan(d["text"], args.seed + i) for i, d in enumerate(docs)]
    processor = DocumentProcessor()
    with ThreadPoolExecutor(4) as pool:
        texts = list(pool.map(lambda i: processor.extract_text(i, "scan.jpg").text, images))

    def detect(text: str):
        return get_detector().detect(text, ocr=True).entities

    engine = RedactionEngine()
    gold, misread, leaked = Counter(), Counter(), Counter()
    for doc, text in zip(docs, texts, strict=True):
        result, _ = engine.redact_and_verify(
            text, detect(text), RedactionLevel.FULL, detect
        )
        for start, end, kind in doc["spans"]:
            value = squash(doc["text"][start:end])
            gold[kind] += 1
            misread[kind] += value not in squash(text)
            leaked[kind] += value in squash(result.redacted_text)

    report = {
        "dataset": {"type": "synthetic scans", "split": args.split, "documents": len(docs),
                    "seed": args.seed, "entities": gold.total()},
        "per_type": {
            k: {"gold": gold[k], "leaked": leaked[k], "misread_by_ocr": misread[k]}
            for k in TEMPLATES
        },
        "leak_rate": round(leaked.total() / gold.total(), 4),
        "misread_rate": round(misread.total() / gold.total(), 4),
    }
    output = json.dumps(report, indent=2)
    print(output)
    if args.json:
        args.json.write_text(output + "\n")


if __name__ == "__main__":
    main()
