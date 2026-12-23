#!/usr/bin/env python3
"""Append-only decision provenance event writer for future JANUS workflows.

This module does not infer decision timestamps from cycle or commit timestamps.
Use at the actual signal read and decision point, then upload JSONL as an
independent Actions artifact. Never feed this stream into training automatically.
"""
import datetime
import hashlib
import json
import os
import pathlib
import re

SHA40 = re.compile(r"^[0-9a-f]{40}$")
SHA64 = re.compile(r"^[0-9a-f]{64}$")
KINDS = {"SIGNAL_READ", "DECISION_COMMITTED"}


def emit(path, *, kind, cycle_id, decision_id, source_run_id,
         source_commit, signal_path=None, signal_bytes=None,
         signal_sha256=None, decision_payload_sha256=None):
    if kind not in KINDS:
        raise ValueError("unsupported event")
    if not all(isinstance(v, str) and v for v in (cycle_id, decision_id, source_run_id)):
        raise ValueError("cycle, decision and run IDs required")
    if not isinstance(source_commit, str) or not SHA40.fullmatch(source_commit):
        raise ValueError("exact source commit required")
    if kind == "SIGNAL_READ":
        if not isinstance(signal_path, str) or not signal_path:
            raise ValueError("signal path required")
        if signal_bytes is None:
            raise ValueError("signal bytes from actual read required")
        digest = hashlib.sha256(signal_bytes).hexdigest()
        if signal_sha256 is not None and digest != signal_sha256:
            raise ValueError("signal digest mismatch")
    else:
        if not isinstance(decision_payload_sha256, str) or not SHA64.fullmatch(decision_payload_sha256):
            raise ValueError("decision payload SHA256 required")
        digest = None
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    event = {
        "schema": "janus.chronos.agape.decision_provenance_event.v1",
        "event": kind,
        "observed_at_utc": now,
        "cycle_id": cycle_id,
        "decision_id": decision_id,
        "source_run_id": source_run_id,
        "source_commit": source_commit,
        "signal_path": signal_path if kind == "SIGNAL_READ" else None,
        "signal_sha256": digest,
        "decision_payload_sha256": decision_payload_sha256 if kind == "DECISION_COMMITTED" else None,
        "authority_delta": 0,
        "training_admitted": False,
        "exam_eligible": False,
    }
    payload = json.dumps(event, sort_keys=True, separators=(",", ":"))
    event["event_sha256"] = hashlib.sha256(payload.encode()).hexdigest()
    target = pathlib.Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    # O_APPEND is append-only for this process; artifact custody still requires
    # an independently preserved GitHub Actions upload receipt.
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        os.write(fd, (json.dumps(event, sort_keys=True) + "\n").encode())
        os.fsync(fd)
    finally:
        os.close(fd)
    return event
