"""Run a trained name model over text. Needs only torch and transformers."""

import torch

LABELS = ["O", "B-PER", "I-PER"]
MAX_LENGTH = 256


@torch.inference_mode()
def predict(model, tokenizer, text: str, device: str = "cpu") -> list[tuple[int, int, float]]:
    """Return (start, end, confidence) per name. Long text is read in overlapping windows."""
    enc = tokenizer(text, truncation=True, max_length=MAX_LENGTH, stride=64, padding=True,
                    return_overflowing_tokens=True, return_offsets_mapping=True,
                    return_tensors="pt")
    offsets = enc.pop("offset_mapping").tolist()
    enc.pop("overflow_to_sample_mapping", None)
    probs = model(**enc.to(device)).logits.softmax(-1).cpu()

    tokens: dict[tuple[int, int], tuple[int, float]] = {}
    for window, spans in zip(probs, offsets, strict=True):
        for p, (start, end) in zip(window, spans, strict=True):
            if start < end:
                label = int(p.argmax())
                if (start, end) not in tokens or label:  # a name in either window counts
                    tokens[(start, end)] = (label, float(p[label]))

    names: list[list] = []
    open_name = False
    for (start, end), (label, confidence) in sorted(tokens.items()):
        if not label:
            open_name = False
            continue
        # I- continues a name; so does a B- that splits one word
        if open_name and (label == 2 or start == names[-1][1]):
            names[-1][1] = end
            names[-1][2].append(confidence)
        else:
            names.append([start, end, [confidence]])
        open_name = True

    result = []
    for start, end, scores in names:
        value = text[start:end]
        start += len(value) - len(value.lstrip(" \n\t,;:([<-"))
        end -= len(value) - len(value.rstrip(" \n\t,;:)]>-"))
        if end > start:
            result.append((start, end, sum(scores) / len(scores)))
    return result
