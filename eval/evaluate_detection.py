#!/usr/bin/env python3
"""Measure PII detection quality, redaction leakage and latency on synthetic data.

Usage:  python eval/evaluate_detection.py [--docs 200] [--seed 42] [--json out.json]
Set SPACY_MODEL to compare NER models.
"""

import argparse
import json
import os
import platform
import statistics
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.core.types import RedactionLevel  # noqa: E402
from backend.services.pii_detector import PIIDetector  # noqa: E402
from backend.services.redaction_engine import RedactionEngine  # noqa: E402
from eval.dataset import TEMPLATES, generate  # noqa: E402

ALIASES = {"EMAIL_ADDRESS": "EMAIL", "PHONE_NUMBER": "PHONE"}


def percentile(values: list[float], q: int) -> float:
    return statistics.quantiles(values, n=100, method="inclusive")[q - 1]


def prf(tp: int, fp: int, fn: int) -> dict:
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * p * r / (p + r) if p + r else 0.0
    return {"precision": round(p, 3), "recall": round(r, 3), "f1": round(f1, 3)}


def evaluate(n_docs: int, seed: int, holdout: bool = False) -> dict:
    docs = generate(n_docs, seed, holdout)
    detector, engine = PIIDetector(), RedactionEngine()
    detector.detect("warm up")  # exclude one-off model loading from latency

    tp, fp, fn = Counter(), Counter(), Counter()
    latencies, failures, gold_total, leaked = [], 0, 0, 0

    for doc in docs:
        text, gold = doc["text"], {tuple(s) for s in doc["spans"]}
        gold_total += len(gold)
        started = time.perf_counter()
        try:
            found = detector.detect(text).entities
            redacted = engine.redact(text, found, RedactionLevel.FULL).redacted_text
        except Exception as exc:  # counted, not hidden
            print(f"failure: {type(exc).__name__}", file=sys.stderr)
            failures += 1
            fn.update(kind for _, _, kind in gold)
            continue
        latencies.append((time.perf_counter() - started) * 1000)

        predicted = {
            (e.start_offset, e.end_offset, ALIASES.get(e.entity_type, e.entity_type))
            for e in found
        }
        tp.update(k for _, _, k in predicted & gold)
        fp.update(k for _, _, k in predicted - gold)
        fn.update(k for _, _, k in gold - predicted)
        leaked += sum(text[s:e] in redacted for s, e, _ in gold)

    return {
        "dataset": {"type": "synthetic", "documents": n_docs, "seed": seed,
                    "templates": "holdout" if holdout else "dev", "entities": gold_total},
        "matching": "exact span and type",
        "spacy_model": os.getenv("SPACY_MODEL", "default"),
        "per_type": {
            k: {"gold": tp[k] + fn[k], **prf(tp[k], fp[k], fn[k])} for k in TEMPLATES
        },
        "micro": prf(sum(tp.values()), sum(fp.values()), sum(fn.values())),
        "full_redaction_leak_rate": round(leaked / gold_total, 3) if gold_total else 0.0,
        "latency_ms": {
            "p50": round(percentile(latencies, 50), 1),
            "p95": round(percentile(latencies, 95), 1),
        },
        "failure_rate": round(failures / n_docs, 3),
        "machine": f"{platform.system()} {platform.machine()}, Python {platform.python_version()}",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--docs", type=int, default=200)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--holdout", action="store_true", help="use the held-out phrasings")
    parser.add_argument("--json", type=Path, help="also write the report to this file")
    args = parser.parse_args()

    output = json.dumps(evaluate(args.docs, args.seed, args.holdout), indent=2)
    print(output)
    if args.json:
        args.json.write_text(output + "\n")


if __name__ == "__main__":
    main()
