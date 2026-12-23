#!/usr/bin/env python3
"""Read-only, fail-closed historical signal audit for JANUS CHRONOS/AGAPE.

Input manifest: {"records":[{"event_id":"...", "source_commit":"40-hex",
"decision_at_utc":"ISO8601", "signals":[{"path":"repo/path",
"sha256":"64-hex", "published_at_utc":"ISO8601",
"publication_proof_ref":"..."}]}]}.
Publication timestamps MUST have independent evidence; caller assertions are not proof.
No git writes, Actions dispatch, network calls, or gradient updates.
"""
import argparse
import datetime as dt
import hashlib
import json
import pathlib
import re
import subprocess

SHA40 = re.compile(r"[a-f0-9]{40}\Z")
SHA64 = re.compile(r"[a-f0-9]{64}\Z")

def utc(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.astimezone(dt.timezone.utc) if parsed.tzinfo else None
    except ValueError:
        return None

def audit(manifest, repo):
    output = []
    for record in manifest.get("records", []):
        commit = record.get("source_commit", "")
        decision = utc(record.get("decision_at_utc"))
        for signal in record.get("signals", []):
            path = signal.get("path", "")
            expected = signal.get("sha256", "")
            result = {"event_id": record.get("event_id"), "source_commit": commit,
                      "path": path, "expected_sha256": expected,
                      "sha256_status": "INVALID", "temporal_status": "HOLD",
                      "admission": "HOLD"}
            if not (isinstance(commit, str) and SHA40.fullmatch(commit)
                    and isinstance(path, str) and path and not path.startswith("/")
                    and ".." not in pathlib.PurePosixPath(path).parts
                    and isinstance(expected, str) and SHA64.fullmatch(expected)):
                output.append(result)
                continue
            try:
                raw = subprocess.run(["git", "-C", str(repo), "show", f"{commit}:{path}"],
                                     capture_output=True, timeout=15, check=True).stdout
                actual = hashlib.sha256(raw).hexdigest()
                result["actual_sha256"] = actual
                result["sha256_status"] = "MATCH" if actual == expected else "MISMATCH"
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError):
                result["sha256_status"] = "SOURCE_UNAVAILABLE"
            published = utc(signal.get("published_at_utc"))
            proof = signal.get("publication_proof_ref")
            # A timestamp and a string proof reference are NOT independently verified.
            if decision and published and published > decision:
                result["temporal_status"] = "LATE_PUBLICATION_CLAIM"
            elif decision and published and proof:
                result["temporal_status"] = "CLAIMED_BEFORE_CUTOFF_UNATTESTED"
            output.append(result)
    return {"schema": "janus.chronos.agape.mass_signal_audit.v1",
            "status": "READ_ONLY_FAIL_CLOSED", "records": output,
            "counts": {"total": len(output),
                       "sha256_match": sum(x["sha256_status"] == "MATCH" for x in output),
                       "admitted": 0},
            "note": "Hash match proves bytes at commit only. Independent publication and outcome attestation is separate; no record is admitted."}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    manifest = json.loads(pathlib.Path(args.manifest).read_text(encoding="utf-8"))
    result = audit(manifest, pathlib.Path(args.repo))
    pathlib.Path(args.output).write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

if __name__ == "__main__":
    main()
