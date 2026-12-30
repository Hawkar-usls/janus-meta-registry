"""SANDMAN R1: deterministic semantic extraction; no model training or OCEAN admission."""
import re
from dataclasses import dataclass, asdict

PATTERNS = {
    "REQUEST": r"mr\. sandman|bring (?:me|us) a dream",
    "SPECIFICATION": r"cutest|two lips|pair of eyes|wavy hair|lonely heart",
    "LONELINESS": r"so alone|don't have nobody|lonesome nights",
    "ACTIVATION": r"magic beam",
    "COLLECTIVE_SHIFT": r"bring us|give him",
}
FUTURE_TERMS = re.compile(r"\b(will|shall|tomorrow|next week|going to)\b", re.I)
OBSERVED_TERMS = re.compile(r"\b(observed|measured|recorded|happened|occurred)\b", re.I)

@dataclass(frozen=True)
class Finding:
    label: str
    evidence_line: int
    excerpt: str

def analyze(text: str) -> dict:
    if not isinstance(text, str) or not text.strip():
        raise ValueError("nonempty text required")
    lines = [s.strip() for s in text.splitlines() if s.strip()]
    findings = []
    for i, line in enumerate(lines, 1):
        for label, pattern in PATTERNS.items():
            if re.search(pattern, line, re.I):
                findings.append(asdict(Finding(label, i, line[:160])))
    repeated = {}
    for line in lines:
        key = re.sub(r"\s*\([^)]*\)", "", line).strip().casefold()
        if key:
            repeated[key] = repeated.get(key, 0) + 1
    # Distinguish wishes, forecasts and observations. Never infer a forecast from a wish.
    labels = sorted({f["label"] for f in findings})
    epistemic = {
        "wish_or_imagined": bool(set(labels) & {"REQUEST", "SPECIFICATION"}),
        "forecast_claim_present": bool(FUTURE_TERMS.search(text)),
        "observation_claim_present": bool(OBSERVED_TERMS.search(text)),
        "verified_real_world_event": False,
    }
    return {"schema": "janus.sandman.semantic_extraction.v1",
            "labels": labels, "findings": findings,
            "repeated_line_types": sum(n > 1 for n in repeated.values()),
            "epistemic": epistemic, "admission": "HOLD",
            "training_allowed": False}

if __name__ == "__main__":
    import json, sys
    print(json.dumps(analyze(sys.stdin.read()), ensure_ascii=False, indent=2))
