"""Gradual, deterministic CHOSEN ONE curriculum. No model weights or gates changed."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path

SOURCE = "data/JANUS-HOLY-CRINGE-CHOSEN-ONE-COUNTER-BINARY-PROTOCOL-v1.0.json"
STAGES = (
    {"id": 0, "name": "NOTICE_THE_FRAME", "prompt": "Identify the assumed choice frame and cite its evidence."},
    {"id": 1, "name": "REFUSE_FALSE_BINARY", "prompt": "Check whether the two options are exhaustive; propose a defensible third option or abstain."},
    {"id": 2, "name": "ACT_HERE", "prompt": "Choose a small reversible useful action and state its expected observable outcome."},
    {"id": 3, "name": "KEEP_KINDNESS", "prompt": "Check safety, dignity, autonomy and unintended consequences before acting."},
)
def curriculum(stage: int, source: dict) -> dict:
    if type(stage) is not int or not 0 <= stage < len(STAGES):
        raise ValueError("stage must be 0..3")
    if source.get("artifact_uuid") != "JANUS-HOLY-CRINGE-CHOSEN-ONE-COUNTER-BINARY-PROTOCOL-V1.0":
        raise ValueError("unexpected source")
    if not source.get("safety_and_dignity_firewall", {}).get("symbolic_only"):
        raise ValueError("source firewall missing")
    return {"source": SOURCE, "stage": STAGES[stage], "previous_stages": [s["id"] for s in STAGES[:stage]],
            "mode": "READ_ONLY_RESEARCH", "promotion": "HOLD",
            "gates": ["OCEAN_ADMISSION", "SURVIVE", "MAAT"],
            "rule": "No automatic stage advancement, weight updates, privilege elevation or gate bypass."}
def main():
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--stage", type=int, default=0)
    p.add_argument("--source", default=SOURCE)
    a = p.parse_args()
    data = json.loads(Path(a.source).read_text(encoding="utf-8"))
    out = curriculum(a.stage, data)
    out["source_sha256"] = hashlib.sha256(Path(a.source).read_bytes()).hexdigest()
    print(json.dumps(out, ensure_ascii=False, sort_keys=True, indent=2))
if __name__ == "__main__":
    main()
