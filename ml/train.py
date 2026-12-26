"""Fine-tune XLM-RoBERTa to find person names. Trains and selects on synthetic data only.

Usage:  python -m ml.train [--full] [--docs 8000] [--epochs 3]

Default is LoRA; --full updates every weight, for comparison. Runs are logged to MLflow.
The test set in eval/ is deliberately not read here.
"""

import argparse
import random
import time

import mlflow
import torch
from peft import LoraConfig, TaskType, get_peft_model
from torch.utils.data import DataLoader
from transformers import (
    AutoModelForTokenClassification,
    AutoTokenizer,
    get_linear_schedule_with_warmup,
    set_seed,
)

from ml.data import generate
from ml.ner import LABELS, MAX_LENGTH, predict

BASE = "xlm-roberta-base"


def encode(tokenizer, doc: dict) -> dict:
    """Tokenise one document and give each token a BIO label."""
    enc = tokenizer(doc["text"], truncation=True, max_length=MAX_LENGTH,
                    return_offsets_mapping=True)
    labels, inside = [], set()
    for start, end in enc.pop("offset_mapping"):
        if start == end:  # special token
            labels.append(-100)
            continue
        span = next(((s, e) for s, e in doc["spans"] if start < e and s < end), None)
        labels.append(0 if span is None else 2 if span in inside else 1)
        inside.add(span)
    return {**enc, "labels": labels}


def collate(tokenizer, batch: list[dict]) -> dict:
    width = max(len(x["input_ids"]) for x in batch)
    fill = {"input_ids": tokenizer.pad_token_id, "attention_mask": 0, "labels": -100}
    return {k: torch.tensor([x[k] + [v] * (width - len(x[k])) for x in batch])
            for k, v in fill.items()}


def score(model, tokenizer, docs: list[dict], device: str) -> dict:
    """Exact-span precision, recall and F1."""
    tp = fp = fn = 0
    for doc in docs:
        found = {(s, e) for s, e, _ in predict(model, tokenizer, doc["text"], device)}
        gold = set(map(tuple, doc["spans"]))
        tp, fp, fn = tp + len(found & gold), fp + len(found - gold), fn + len(gold - found)
    p, r = tp / max(tp + fp, 1), tp / max(tp + fn, 1)
    return {"dev_precision": p, "dev_recall": r, "dev_f1": 2 * p * r / max(p + r, 1e-9)}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--full", action="store_true", help="fine-tune all weights, no LoRA")
    ap.add_argument("--docs", type=int, default=8000)
    ap.add_argument("--dev-docs", type=int, default=400)
    ap.add_argument("--epochs", type=int, default=3)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--lr", type=float, help="default 1e-3 for LoRA, 3e-5 for full")
    ap.add_argument("--seed", type=int, default=13)
    ap.add_argument("--out")
    args = ap.parse_args()
    set_seed(args.seed)
    mode = "full" if args.full else "lora"
    lr = args.lr or (3e-5 if args.full else 1e-3)
    out = args.out or f"ml/models/{mode}"
    device = "mps" if torch.backends.mps.is_available() else "cpu"

    tokenizer = AutoTokenizer.from_pretrained(BASE)
    model = AutoModelForTokenClassification.from_pretrained(
        BASE, num_labels=len(LABELS), id2label=dict(enumerate(LABELS)),
        label2id={label: i for i, label in enumerate(LABELS)})
    if not args.full:
        model = get_peft_model(model, LoraConfig(
            task_type=TaskType.TOKEN_CLS, r=16, lora_alpha=32, lora_dropout=0.05,
            target_modules=["query", "value"]))
    model.to(device)

    train = [encode(tokenizer, d) for d in generate(args.docs, args.seed, "train")]
    dev = generate(args.dev_docs, args.seed, "dev")
    loader = DataLoader(train, batch_size=args.batch, shuffle=True,
                        collate_fn=lambda b: collate(tokenizer, b),
                        generator=torch.Generator().manual_seed(args.seed))
    trainable = [p for p in model.parameters() if p.requires_grad]
    optimizer = torch.optim.AdamW(trainable, lr=lr, weight_decay=0.01)
    steps = len(loader) * args.epochs
    schedule = get_linear_schedule_with_warmup(optimizer, steps // 10, steps)

    mlflow.set_tracking_uri("sqlite:///ml/mlflow.db")
    mlflow.set_experiment("name-ner")
    with mlflow.start_run(run_name=f"{mode}-{random.randrange(10_000)}"):
        mlflow.log_params({**vars(args), "lr": lr, "base": BASE, "device": device,
                           "trainable_params": sum(p.numel() for p in trainable)})
        best, started = -1.0, time.time()
        for epoch in range(args.epochs):
            model.train()
            total = 0.0
            for step, batch in enumerate(loader, 1):
                loss = model(**{k: v.to(device) for k, v in batch.items()}).loss
                loss.backward()
                torch.nn.utils.clip_grad_norm_(trainable, 1.0)
                optimizer.step()
                schedule.step()
                optimizer.zero_grad()
                total += loss.item()
                if step % 100 == 0:
                    print(f"epoch {epoch} step {step}/{len(loader)} loss {total / step:.4f} "
                          f"{time.time() - started:.0f}s", flush=True)
            model.eval()
            metrics = {"loss": total / len(loader), **score(model, tokenizer, dev, device)}
            mlflow.log_metrics(metrics, step=epoch)
            print(f"epoch {epoch} {metrics}", flush=True)
            if metrics["dev_f1"] > best:
                best = metrics["dev_f1"]
                if args.full:
                    model.save_pretrained(out)
                else:  # merge the adapters so serving needs no peft
                    import copy
                    copy.deepcopy(model).cpu().merge_and_unload().save_pretrained(out)
                tokenizer.save_pretrained(out)
        mlflow.log_metrics({"best_dev_f1": best, "train_seconds": time.time() - started})
    print("saved", out)


if __name__ == "__main__":
    main()
