#!/usr/bin/env python3
"""Build read-only historical signal manifest from genuine Actions ZIP and audit Git objects."""
import argparse
import collections
import hashlib
import json
import pathlib
import re
import subprocess
import zipfile

HEX40 = re.compile(r"^[0-9a-f]{40}$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--archive", required=True)
    p.add_argument("--repo", required=True)
    p.add_argument("--output", required=True)
    args = p.parse_args()
    pairs = {}
    sentinel_counts = collections.Counter()
    child_ids = set()
    receipts = 0
    malformed = []
    with zipfile.ZipFile(args.archive) as z:
        for name in sorted(z.namelist()):
            if not name.startswith("demiurge/conductor/runs/") or not name.endswith(".json"):
                continue
            try:
                obj = json.loads(z.read(name))
                sha = obj.get("source_sha", "")
                if not HEX40.fullmatch(sha):
                    malformed.append({"receipt": name, "reason": "invalid source SHA"})
                    continue
                receipts += 1
                for child in obj.get("child_runs", []):
                    if isinstance(child.get("run_id"), int):
                        child_ids.add(child["run_id"])
                for decision in obj.get("decisions", []):
                    for signal in decision.get("signals", []):
                        path = signal.get("path")
                        if path == "CONDUCTOR_VERIFIED_PREDECESSOR":
                            sentinel_counts[path] += 1
                            continue
                        digest = signal.get("sha256")
                        if not (isinstance(path, str) and path and not path.startswith("/")
                                and ".." not in pathlib.PurePosixPath(path).parts
                                and isinstance(digest, str) and HEX64.fullmatch(digest)):
                            malformed.append({"receipt": name, "reason": "invalid signal"})
                            continue
                        key = (path, digest)
                        entry = pairs.setdefault(key, {"path": path, "expected_sha256": digest,
                                                       "source_commits": set(), "occurrences": 0, "receipt_refs": set()})
                        entry["source_commits"].add(sha)
                        entry["receipt_refs"].add(name)
                        entry["occurrences"] += 1
            except (ValueError, KeyError, TypeError) as exc:
                malformed.append({"receipt": name, "reason": str(exc)})
    results = []
    for (path, digest), entry in sorted(pairs.items()):
        attempts = []
        status = "UNAVAILABLE"
        for sha in sorted(entry["source_commits"]):
            try:
                raw = subprocess.run(["git", "-C", args.repo, "show", f"{sha}:{path}"],
                                     capture_output=True, check=True, timeout=30).stdout
                actual = hashlib.sha256(raw).hexdigest()
                outcome = "MATCH" if actual == digest else "MISMATCH"
                attempts.append({"source_commit": sha, "status": outcome, "actual_sha256": actual})
                if outcome == "MATCH":
                    status = "MATCH"
                    break
                status = "MISMATCH"
            except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
                attempts.append({"source_commit": sha, "status": "UNAVAILABLE"})
        if status == "MISMATCH":
            status = "MISMATCH_AT_CYCLE_SOURCE__DECISION_REF_UNATTESTED"
        results.append({"path": path, "expected_sha256": digest,
                        "source_commits": sorted(entry["source_commits"]),
                        "occurrences": entry["occurrences"],
                        "receipt_refs": sorted(entry["receipt_refs"]),
                        "decision_asof_commit": "UNATTESTED",
                        "status": status, "attempts": attempts,
                        "publication_proof": "NOT_VERIFIED",
                        "independent_outcome": "NOT_VERIFIED", "admission": "HOLD"})
    counts = dict(collections.Counter(x["status"] for x in results))
    report = {"schema": "janus.chronos.agape.mass_actions_audit.v1",
              "status": "FAIL_CLOSED", "source_artifact_id": 16669302012,
              "archive_sha256": hashlib.sha256(pathlib.Path(args.archive).read_bytes()).hexdigest(),
              "unique_receipts": receipts, "unique_child_run_ids": len(child_ids),
              "unique_signal_pairs": len(results), "counts": counts,
              "excluded_non_file_sentinels": dict(sentinel_counts),
              "temporal_attestation": "NOT_VERIFIED",
              "malformed": malformed, "records": results,
              "publication_attestation": "NOT_RUN", "independent_actions_child_attestation": "NOT_RUN",
              "independent_scientific_outcomes": "NOT_VERIFIED",
              "eligible_exam_samples": 0, "cohort": "HOLD",
              "note": "A historical Git blob hash match alone cannot prove source availability before decision; workflow status is not scientific outcome."}
    pathlib.Path(args.output).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"unique_receipts": receipts, "unique_signal_pairs": len(results),
                      "counts": counts, "eligible_exam_samples": 0}))
    if not results or malformed or any(x["status"] != "MATCH" for x in results):
        raise SystemExit("Unresolved hashes, decision refs, or malformed signals; fail closed")

if __name__ == "__main__":
    main()
