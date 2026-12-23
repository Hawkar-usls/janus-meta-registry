#!/usr/bin/env python3
"""Read-only per-occurrence provenance chain; never infer decision time from cycle time."""
import argparse
import collections
import hashlib
import json
import pathlib
import re
import subprocess
import zipfile

H40 = re.compile(r"^[0-9a-f]{40}$")
H64 = re.compile(r"^[0-9a-f]{64}$")

def git_bytes(repo, sha, path):
    p = subprocess.run(["git", "-C", repo, "show", sha + ":" + path],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
    return p.stdout if p.returncode == 0 else None

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--archive", required=True)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--output", required=True)
    args = ap.parse_args()
    records = []
    summary = collections.Counter()
    with zipfile.ZipFile(args.archive) as archive:
        for receipt in sorted(archive.namelist()):
            if not (receipt.startswith("demiurge/conductor/runs/") and receipt.endswith(".json")):
                continue
            try:
                cycle = json.loads(archive.read(receipt))
            except (ValueError, UnicodeError) as exc:
                records.append({"receipt": receipt, "status": "INVALID_RECEIPT", "error": str(exc)})
                summary["INVALID_RECEIPT"] += 1
                continue
            source_sha = cycle.get("source_sha")
            children = cycle.get("child_runs", [])
            if not isinstance(children, list):
                children = []
            child_refs = []
            for child in children:
                if isinstance(child, dict):
                    child_refs.append({k: child.get(k) for k in
                        ("run_id", "dispatch_started_at", "dispatch_source_sha", "child_head_sha", "child_url")
                        if k in child})
            decisions = cycle.get("decisions", [])
            if not isinstance(decisions, list):
                decisions = []
            for di, decision in enumerate(decisions):
                if not isinstance(decision, dict):
                    summary["INVALID_DECISION"] += 1
                    records.append({"receipt": receipt, "decision_index": di, "status": "INVALID_DECISION"})
                    continue
                signals = decision.get("signals", [])
                if not isinstance(signals, list):
                    signals = []
                for si, signal in enumerate(signals):
                    rec = {"receipt": receipt, "decision_index": di, "signal_index": si,
                           "cycle_source_sha": source_sha,
                           "cycle_created_at_context_only": cycle.get("created_at"),
                           "decision_step": decision.get("step"),
                           "decision_timestamp": decision.get("decided_at") or decision.get("decision_timestamp"),
                           "decision_git_sha": decision.get("source_sha") or decision.get("git_sha"),
                           "child_run_candidates_unlinked": child_refs,
                           "publication_receipt": None, "publication_before_decision": "UNPROVEN",
                           "eligible_exam": False}
                    if not isinstance(signal, dict):
                        rec["status"] = "INVALID_SIGNAL"
                    else:
                        path, digest = signal.get("path"), signal.get("sha256")
                        rec.update({"path": path, "expected_sha256": digest})
                        if path == "CONDUCTOR_VERIFIED_PREDECESSOR":
                            rec["status"] = "NON_FILE_SENTINEL"
                        elif not (isinstance(path, str) and path and not path.startswith("/")
                                  and ".." not in pathlib.PurePosixPath(path).parts
                                  and isinstance(digest, str) and H64.fullmatch(digest)):
                            rec["status"] = "INVALID_SIGNAL"
                        elif not isinstance(source_sha, str) or not H40.fullmatch(source_sha):
                            rec["status"] = "INVALID_CYCLE_SOURCE"
                        else:
                            raw = git_bytes(args.repo, source_sha, path)
                            rec["cycle_source_hash_status"] = ("UNAVAILABLE" if raw is None else
                                "MATCH" if hashlib.sha256(raw).hexdigest() == digest else "MISMATCH")
                            if raw is not None:
                                rec["cycle_source_actual_sha256"] = hashlib.sha256(raw).hexdigest()
                            # The cycle source is not the decision source. Never backfill with a later commit.
                            ref = rec["decision_git_sha"]
                            if isinstance(ref, str) and H40.fullmatch(ref):
                                exact = git_bytes(args.repo, ref, path)
                                rec["decision_ref_hash_status"] = ("UNAVAILABLE" if exact is None else
                                    "MATCH" if hashlib.sha256(exact).hexdigest() == digest else "MISMATCH")
                            else:
                                rec["decision_ref_hash_status"] = "NO_EXPLICIT_DECISION_SHA"
                            rec["status"] = "TEMPORAL_PROOF_GAP"
                    records.append(rec)
                    summary[rec["status"]] += 1
                    if "cycle_source_hash_status" in rec:
                        summary["cycle_source_" + rec["cycle_source_hash_status"]] += 1
                    if "decision_ref_hash_status" in rec:
                        summary["decision_ref_" + rec["decision_ref_hash_status"]] += 1
    report = {"schema": "janus.chronos.agape.per_signal_temporal_chain.v1",
              "status": "FAIL_CLOSED", "archive_sha256": hashlib.sha256(pathlib.Path(args.archive).read_bytes()).hexdigest(),
              "source_artifact_id": 16669302012, "counts": dict(summary),
              "record_count": len(records), "eligible_exam_samples": 0,
              "decision_publication_policy": "No decision timestamp or independent publication receipt is inferred from cycle created_at, Git commit time, or child dispatch.",
              "records": records}
    pathlib.Path(args.output).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"record_count": len(records), "counts": dict(summary), "eligible_exam_samples": 0}))

if __name__ == "__main__":
    main()
