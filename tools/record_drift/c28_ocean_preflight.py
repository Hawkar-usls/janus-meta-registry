#!/usr/bin/env python3
"""Read-only C28 provenance/holdout preflight. Never admits data to OCEAN."""
import argparse
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
PREFIX = "JANUS-RECORD-DRIFT-JOURNAL-"
CUTOFF = datetime.fromisoformat("2026-12-31T00:00:00+00:00")


def dt(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc)


def github_run(repo, run_id, token):
    url = f"https://api.github.com/repos/{repo}/actions/runs/{run_id}"
    req = Request(url, headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    with urlopen(req, timeout=20) as response:
        return json.load(response)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify-actions", action="store_true")
    parser.add_argument("--output", default="")
    args = parser.parse_args()
    token = os.getenv("GITHUB_TOKEN")
    repo = os.getenv("GITHUB_REPOSITORY", "Hawkar-usls/janus-meta-registry")
    if args.verify_actions and not token:
        raise SystemExit("HOLD: GITHUB_TOKEN required for independent Actions verification")
    rows, errors, seen = [], [], set()
    paths = sorted((ROOT / "registry/record_drift").glob(PREFIX + "*.json"))
    for path in paths:
        try:
            raw = path.read_bytes()
            j = json.loads(raw)
            c = j.get("global_controls", {}).get("C28_SCHEDULER_LATENCY")
            if not c or c.get("state") != "SUPPORTED_AND_CAPTURED":
                continue
            run = j["global_controls"]["C00_EXPERIMENT"]
            rid = str(run["github_run_id"])
            key = (repo, rid, str(run.get("github_run_attempt", "1")))
            if key in seen:
                raise ValueError("duplicate run identity")
            seen.add(key)
            expected, created = dt(c["expected_schedule_utc"]), dt(c["run_created_at_utc"])
            started, observer = dt(c["run_started_at_utc"]), dt(c["observer_start_utc"])
            checks = (
                abs((created - expected).total_seconds() - c["scheduler_materialization_delay_seconds"]) < 0.001,
                abs((started - created).total_seconds() - c["runner_queue_after_creation_seconds"]) < 0.001,
                abs((observer - created).total_seconds() - c["observer_start_after_creation_seconds"]) < 0.01,
            )
            if not all(checks):
                raise ValueError("timestamp arithmetic mismatch")
            if c["trigger_event"] != "schedule" or run["trigger_event"] != "schedule":
                raise ValueError("not a schedule event")
            if args.verify_actions:
                live = github_run(repo, rid, token)
                if str(live["id"]) != rid or live["event"] != "schedule":
                    raise ValueError("GitHub Actions identity mismatch")
                if live["head_sha"] != run["github_sha"]:
                    raise ValueError("GitHub Actions head SHA mismatch")
                if dt(live["created_at"]) != created:
                    raise ValueError("GitHub Actions creation timestamp mismatch")
            rows.append({
                "path": path.relative_to(ROOT).as_posix(),
                "sha256_raw": hashlib.sha256(raw).hexdigest(),
                "github_run_id": rid,
                "github_run_attempt": key[2],
                "github_sha": run["github_sha"],
                "expected_utc": expected.isoformat(),
                "created_utc": created.isoformat(),
                "delay_seconds": c["scheduler_materialization_delay_seconds"],
                "partition": "SEALED_FUTURE_HOLDOUT" if max(expected, created, started, observer) >= CUTOFF else "HISTORICAL_CANDIDATE",
            })
        except Exception as exc:
            errors.append({"path": path.relative_to(ROOT).as_posix(), "error": str(exc)})
    rows.sort(key=lambda r: (r["expected_utc"], r["github_run_id"]))
    report = {
        "schema": "janus.c28_read_only_preflight.v1",
        "cutoff_utc": CUTOFF.isoformat(),
        "status": "HOLD" if errors or not args.verify_actions or not rows else "SOURCE_CHECKS_PASS_OCEAN_STILL_HOLD",
        "actions_verified": bool(args.verify_actions),
        "file_count": len(paths),
        "c28_rows": len(rows),
        "historical_count": sum(r["partition"] == "HISTORICAL_CANDIDATE" for r in rows),
        "sealed_future_count": sum(r["partition"] == "SEALED_FUTURE_HOLDOUT" for r in rows),
        "errors": errors,
        "rows": rows,
        "ocean_admission": "HOLD_REQUIRES_INDEPENDENT_EXISTING_GATE",
        "native_learning": "HOLD",
    }
    result = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        Path(args.output).write_text(result, encoding="utf-8")
    else:
        print(result)
    if errors or not args.verify_actions or not rows:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
