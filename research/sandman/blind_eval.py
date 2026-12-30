"""Provenance-gated baseline only. Native Model must be evaluated separately on frozen checkpoint outputs. Never trains or admits data."""
import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

CLASSES = ("DESIRE", "FORECAST", "OBSERVATION", "MIXED", "UNCERTAIN")
RULES = {
    "DESIRE": r"\b(want|wish|hope|would like|please)\b",
    "FORECAST": r"\b(will|predict|expect|likely|tomorrow)\b",
    "OBSERVATION": r"\b(saw|observed|measured|recorded|happened)\b",
}
def baseline(text):
    hits = [k for k, p in RULES.items() if re.search(p, text, re.I)]
    return hits[0] if len(hits) == 1 else ("MIXED" if len(hits) > 1 else "UNCERTAIN")

def candidate(text):
    # Conservative distinction: wishes remain wishes even when future tense is used.
    desire = bool(re.search(RULES["DESIRE"], text, re.I))
    forecast = bool(re.search(RULES["FORECAST"], text, re.I))
    observation = bool(re.search(RULES["OBSERVATION"], text, re.I))
    if desire and forecast and not observation:
        forecast = False
    hits = [k for k, yes in [("DESIRE", desire), ("FORECAST", forecast), ("OBSERVATION", observation)] if yes]
    return hits[0] if len(hits) == 1 else ("MIXED" if len(hits) > 1 else "UNCERTAIN")

def evaluate(records):
    if not records:
        raise ValueError("empty corpus")
    ids = set()
    for r in records:
        if not all(k in r for k in ("id", "text", "label", "source_uri", "source_sha256", "license", "split", "annotator_ids", "annotation_agreement", "source_document_id")):
            raise ValueError("missing provenance/label")
        if r["id"] in ids or r["label"] not in CLASSES or r["split"] != "holdout":
            raise ValueError("duplicate id, unknown class or non-holdout item")
        if hashlib.sha256(r["text"].encode()).hexdigest() != r["source_sha256"]:
            raise ValueError("SHA256 mismatch")
        if not isinstance(r["annotator_ids"], list) or len(set(r["annotator_ids"])) < 2 or r["annotation_agreement"] is not True:
            raise ValueError("independent double annotation required")
        if not isinstance(r["source_document_id"], str) or not r["source_document_id"].strip():
            raise ValueError("source document ID required")
        ids.add(r["id"])
    results = {}
    for name, fn in [("keyword_baseline", baseline)]:
        predictions = [fn(r["text"]) for r in records]
        gold = [r["label"] for r in records]
        per_class = {}
        for c in CLASSES:
            tp = sum(g == c and p == c for g, p in zip(gold, predictions))
            fp = sum(g != c and p == c for g, p in zip(gold, predictions))
            fn = sum(g == c and p != c for g, p in zip(gold, predictions))
            precision = tp / (tp + fp) if tp + fp else 0
            recall = tp / (tp + fn) if tp + fn else 0
            per_class[c] = {"precision": precision, "recall": recall,
                            "f1": 2 * precision * recall / (precision + recall) if precision + recall else 0,
                            "support": gold.count(c)}
        results[name] = {"macro_f1": sum(v["f1"] for v in per_class.values()) / len(CLASSES),
                         "per_class": per_class,
                         "confusion": {g: dict(Counter(p for actual, p in zip(gold, predictions) if actual == g)) for g in CLASSES}}
    return {"n": len(records), "results": results, "native_model_result": None, "native_model_status": "HOLD_NO_CHECKPOINT_INFERENCE", "admission": "HOLD", "training_allowed": False}

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("jsonl", type=Path)
    args = parser.parse_args()
    rows = [json.loads(s) for s in args.jsonl.read_text().splitlines() if s.strip()]
    print(json.dumps(evaluate(rows), indent=2))
