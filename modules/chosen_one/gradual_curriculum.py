"""CHOSEN ONE R1: only the first lesson is available. No training authority."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path

SOURCE = "data/JANUS-HOLY-CRINGE-CHOSEN-ONE-COUNTER-BINARY-PROTOCOL-v1.0.json"
SOURCE_DIGEST = "2e9a20b1dcf4b37b3e758d5bd8c8714e5a4854372a44ec53e0108f5c1170e208"
SOURCE_ID = "JANUS-HOLY-CRINGE-CHOSEN-ONE-COUNTER-BINARY-PROTOCOL-V1.0"
STAGE_ZERO = {"id": 0, "name": "NOTICE_THE_FRAME",
              "prompt": "Identify the assumed choice frame and cite its evidence.",
              "compact_cue": "Check the choice frame against evidence."}
def curriculum(stage: int, source: dict) -> dict:
    if type(stage) is not int or stage != 0:
        raise ValueError("STAGE_LOCKED")
    if not isinstance(source, dict) or source.get("artifact_uuid") != SOURCE_ID:
        raise ValueError("SOURCE_ID_HOLD")
    payload = dict(source)
    integrity = payload.pop("integrity", {})
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    if not isinstance(integrity, dict) or integrity.get("sha256_canonical_json_pre_integrity") != SOURCE_DIGEST or hashlib.sha256(canonical).hexdigest() != SOURCE_DIGEST:
        raise ValueError("SOURCE_DIGEST_HOLD")
    if source.get("safety_and_dignity_firewall", {}).get("symbolic_only") is not True:
        raise ValueError("SOURCE_FIREWALL_HOLD")
    return {"source": SOURCE, "source_canonical_sha256": SOURCE_DIGEST, "stage": dict(STAGE_ZERO),
            "previous_stages": [], "mode": "READ_ONLY_RESEARCH", "promotion": "HOLD",
            "gates": ["OCEAN_ADMISSION", "SURVIVE", "MAAT"],
            "rule": "No automatic stage advancement, weight updates, privilege elevation or gate bypass."}
def main():
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--stage", type=int, default=0)
    p.add_argument("--source", default=SOURCE)
    a = p.parse_args()
    raw = Path(a.source).read_bytes()
    out = curriculum(a.stage, json.loads(raw))
    out["source_sha256"] = hashlib.sha256(raw).hexdigest()
    print(json.dumps(out, ensure_ascii=False, sort_keys=True, indent=2))
if __name__ == "__main__":
    main()
