#!/usr/bin/env python3
"""Measure detection quality, leakage after redaction, and latency on synthetic text.

Usage:  python -m eval.evaluate_detection --split final [--docs 200] [--seed 42]
            [--json report.json] [--max-id-leak 0] [--max-leak 0.05]

``--split realistic`` uses the invented documents in ``eval/realistic.py``
and ignores --docs and --seed.

Leakage is the share of true values still present in the verified, fully redacted
text. Exposure is stricter: it also counts a value of which any letter or digit
survived, such as a surname left behind. The --max options make the command fail, so CI can use it as a gate.
"""

import argparse
import json
import platform
import statistics
import sys
import time
from collections import Counter
from pathlib import Path

from backend.core.config import settings
from backend.core.types import RedactionLevel
from backend.services.pii_detector import get_detector
from backend.services.redaction_engine import RedactionEngine
from eval import realistic
from eval.dataset import SPLITS, TEMPLATES, generate

ID_TYPES = {"AADHAAR", "PAN", "DRIVING_LICENSE"}


def prf(tp: int, fp: int, fn: int) -> dict:
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * p * r / (p + r) if p + r else 0.0
    return {"precision": round(p, 3), "recall": round(r, 3), "f1": round(f1, 3)}


def evaluate(n_docs: int, seed: int, split: str) -> dict:
    detector, engine = get_detector(), RedactionEngine()
    detector.detect("warm up")  # exclude one-off model loading from latency
    tp, fp, fn, gold_count, leaked = Counter(), Counter(), Counter(), Counter(), Counter()
    exposed = Counter()
    latencies, failures = [], 0
    is_realistic = split == "realistic"
    docs = realistic.load() if is_realistic else generate(n_docs, seed, split)

    for doc in docs:
        text, gold = doc["text"], {tuple(s) for s in doc["spans"]}
        gold_count.update(k for _, _, k in gold)
        started = time.perf_counter()
        found = detector.detect(text).entities
        latencies.append((time.perf_counter() - started) * 1000)
        predicted = {(e.start_offset, e.end_offset, e.entity_type) for e in found}
        tp.update(k for _, _, k in predicted & gold)
        fp.update(k for _, _, k in predicted - gold)
        fn.update(k for _, _, k in gold - predicted)
        try:
            result, _ = engine.redact_and_verify(
                text, found, RedactionLevel.FULL, lambda t: detector.detect(t).entities
            )
        except Exception as e:  # counted, not hidden; nothing is released for these
            print(f"failure: {type(e).__name__}", file=sys.stderr)
            failures += 1
            continue
        leaked.update(k for s, e, k in gold if text[s:e] in result.redacted_text)
        hidden = {i for start, end, _, _ in result.spans for i in range(start, end)}
        exposed.update(
            k for s, e, k in gold if any(text[i].isalnum() and i not in hidden for i in range(s, e))
        )

    ids = sum(gold_count[k] for k in ID_TYPES)
    return {
        "dataset": {
            **(
                {"type": "invented, AI-drafted", "sha256": realistic.digest()}
                if is_realistic
                else {"type": "synthetic", "seed": seed}
            ),
            "split": split, "documents": len(docs), "entities": gold_count.total(),
        },
        "matching": "exact span and type",
        "spacy_model": settings.SPACY_MODEL,
        "per_type": {
            k: {"gold": gold_count[k], **prf(tp[k], fp[k], fn[k]),
                "leak_rate": round(leaked[k] / gold_count[k], 3),
                "exposure_rate": round(exposed[k] / gold_count[k], 3)}
            for k in TEMPLATES
        },
        "micro": prf(tp.total(), fp.total(), fn.total()),
        "leak_rate": round(leaked.total() / gold_count.total(), 4),
        "exposure_rate": round(exposed.total() / gold_count.total(), 4),
        "id_leak_rate": round(sum(leaked[k] for k in ID_TYPES) / ids, 4),
        "blocked_documents": failures,
        "detect_latency_ms": {
            "p50": round(statistics.median(latencies), 1),
            "p95": round(statistics.quantiles(latencies, n=100, method="inclusive")[94], 1),
        },
        "machine": f"{platform.system()} {platform.machine()}, Python {platform.python_version()}",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--docs", type=int, default=200)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--split", choices=[*SPLITS, "realistic"], default="dev")
    parser.add_argument("--json", type=Path, help="also write the report to this file")
    parser.add_argument("--max-id-leak", type=float, default=1.0)
    parser.add_argument("--max-leak", type=float, default=1.0)
    args = parser.parse_args()

    report = evaluate(args.docs, args.seed, args.split)
    output = json.dumps(report, indent=2)
    print(output)
    if args.json:
        args.json.write_text(output + "\n")
    if report["id_leak_rate"] > args.max_id_leak or report["leak_rate"] > args.max_leak:
        sys.exit("Leak rate is above the allowed maximum")


if __name__ == "__main__":
    main()
