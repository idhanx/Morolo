"""Score the full redaction pipeline with a trained name model in place of spaCy's NER.

Usage:  python -m ml.evaluate MODEL_DIR [--split realistic] [--json report.json]

spaCy still tokenises and the rules (including labelled names) are unchanged.
"""

import argparse
import json
from pathlib import Path

from presidio_analyzer import EntityRecognizer, RecognizerResult
from transformers import AutoModelForTokenClassification, AutoTokenizer

from backend.services.pii_detector import get_detector
from eval import evaluate_detection
from ml.ner import predict


class ModelNameRecognizer(EntityRecognizer):
    def __init__(self, model_dir: str):
        self.tokenizer = AutoTokenizer.from_pretrained(model_dir)
        self.model = AutoModelForTokenClassification.from_pretrained(model_dir).eval()
        super().__init__(supported_entities=["PERSON"], name="ModelNameRecognizer")

    def load(self) -> None:
        """Loaded in __init__."""

    def analyze(self, text, entities, nlp_artifacts=None) -> list[RecognizerResult]:
        if "PERSON" not in entities:
            return []
        # Fixed score: the pipeline threshold is not tuned for this model's probabilities.
        return [RecognizerResult("PERSON", s, e, 0.85)
                for s, e, _ in predict(self.model, self.tokenizer, text)]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("model_dir")
    ap.add_argument("--split", default="realistic")
    ap.add_argument("--json", type=Path)
    args = ap.parse_args()

    detector = get_detector()
    registry = detector.analyzer.registry
    registry.remove_recognizer("SpacyRecognizer")
    registry.add_recognizer(ModelNameRecognizer(args.model_dir))
    report = evaluate_detection.evaluate(200, 42, args.split)
    report["name_model"] = args.model_dir
    output = json.dumps(report, indent=2)
    print(output)
    if args.json:
        args.json.write_text(output + "\n")


if __name__ == "__main__":
    main()
