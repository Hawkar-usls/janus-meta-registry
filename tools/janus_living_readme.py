#!/usr/bin/env python3
"""Read-only fleet README evidence census. No repository execution or writes."""
from __future__ import annotations
import argparse
import base64
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from janus_contour_inventory_audit import public_owner_repos, verify

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "agent-observatory/JANUS_CONTOUR_MANIFEST.json"
BEGIN = "<!-- JANUS-LIVING-README:BEGIN -->"
END = "<!-- JANUS-LIVING-README:END -->"
OWNER = "Hawkar-usls"
SHA = re.compile(r"[0-9a-f]{40}")
REPO = re.compile(r"Hawkar-usls/[A-Za-z0-9_.-]+")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
MAX_REPOS = 100

def api(path):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "JANUS-Living-README/1"}
    if os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    with urlopen(Request("https://api.github.com" + path, headers=headers), timeout=10) as r:
        return json.loads(r.read(4_000_000))

def optional(path, get):
    try:
        return get(path), "OBSERVED"
    except HTTPError as e:
        return None, "NOT_FOUND_OR_INACCESSIBLE" if e.code == 404 else "UNKNOWN"
    except (OSError, ValueError, TypeError):
        return None, "UNKNOWN"

def valid_sha(value):
    return isinstance(value, str) and SHA.fullmatch(value) is not None

def observe(repo, get=api):
    if not REPO.fullmatch(repo):
        raise ValueError("INVALID_REPO")
    row = {"repo": repo, "status": "UNKNOWN", "capability_attestation": "UNKNOWN"}
    prefix = "/repos/" + repo
    meta, _ = optional(prefix, get)
    if not isinstance(meta, dict) or meta.get("private") is not False or meta.get("full_name", "").lower() != repo.lower():
        return row
    branch = meta.get("default_branch")
    if not isinstance(branch, str) or not branch:
        return row
    commit, _ = optional(prefix + "/commits/" + quote(branch, safe=""), get)
    head = commit.get("sha") if isinstance(commit, dict) else None
    if not valid_sha(head):
        return row
    row.update(head_sha=head, status="SOURCE_OBSERVED", archived=meta.get("archived") is True)
    readme, state = optional(prefix + "/readme?ref=" + head, get)
    row["readme"] = "PRESENT" if isinstance(readme, dict) and valid_sha(readme.get("sha")) else ("UNKNOWN" if state == "OBSERVED" else state)
    if row["readme"] == "PRESENT":
        row["readme_blob_sha"] = readme["sha"]
    doc, state = optional(prefix + "/contents/PROJECT_STATUS.json?ref=" + head, get)
    row["project_status"] = state
    if isinstance(doc, dict):
        try:
            if doc.get("encoding") != "base64" or not valid_sha(doc.get("sha")):
                raise ValueError("UNBOUND_STATUS")
            data = json.loads(base64.b64decode(doc["content"], validate=False))
            reviewed = data.get("last_reviewed")
            row["project_status"] = "PRESENT"
            row["project_status_blob_sha"] = doc["sha"]
            if isinstance(reviewed, str) and DATE.fullmatch(reviewed):
                row["declared_last_reviewed"] = reviewed
        except (ValueError, TypeError, KeyError, AttributeError):
            row["project_status"] = "UNPARSEABLE"
    runs, state = optional(prefix + "/actions/runs?head_sha=" + head + "&per_page=20", get)
    row["ci_query"] = state
    row["exact_head_runs"] = []
    if isinstance(runs, dict) and isinstance(runs.get("workflow_runs"), list):
        for run in runs["workflow_runs"]:
            if not isinstance(run, dict) or run.get("head_sha") != head or type(run.get("id")) is not int:
                continue
            conclusion = run.get("conclusion")
            status = run.get("status")
            if conclusion not in (None, "success", "failure", "cancelled", "skipped", "timed_out", "neutral", "action_required", "stale", "startup_failure"):
                conclusion = "unknown"
            if status not in ("completed", "queued", "in_progress", "waiting", "pending", "requested"):
                status = "unknown"
            row["exact_head_runs"].append({"id": run["id"], "status": status, "conclusion": conclusion})
    else:
        row["ci_query"] = "UNKNOWN"
    return row

def census(manifest, public_names, get=api):
    verify(manifest)
    enrolled = {x["repo"] for x in manifest["repositories"]}
    known = {x["repo"] for x in manifest["repository_inventory"]}
    pending = {x["repo"] for x in manifest["repository_inventory"] if x.get("classification_basis") == "PENDING_CONTOUR_REVIEW_NOT_ENROLLED"}
    exclusions = set(manifest["private_or_nonpublic_exclusions"])
    public = {OWNER + "/" + n for n in public_names if isinstance(n, str) and REPO.fullmatch(OWNER + "/" + n)}
    if len(public) != len(public_names) or len(public) > MAX_REPOS:
        raise ValueError("PUBLIC_INVENTORY_INVALID_OR_OVER_LIMIT")
    observed = [observe(repo, get) for repo in sorted(enrolled & public - exclusions)]
    missing = sorted(enrolled - public)
    return {"schema": "janus.living_readme.census.v1",
            "observed_at_utc": datetime.now(timezone.utc).isoformat(),
            "authority": "PUBLIC_METADATA_ONLY_NOT_RUNTIME_ATTESTATION",
            "enrolled_count": len(enrolled), "rows": observed,
            "enrolled_unobserved": missing,
            "unclassified_public_candidates": sorted(((public - known) | (public & pending)) - exclusions),
            "private_repositories_observed": 0,
            "external_ai_calls": 0}

def patch_readme(original, body):
    if BEGIN in body or END in body:
        raise ValueError("NESTED_MARKER")
    if original.count(BEGIN) != original.count(END) or original.count(BEGIN) > 1:
        raise ValueError("INVALID_MARKER_COUNT")
    block = BEGIN + "\n" + body.rstrip() + "\n" + END
    if BEGIN not in original:
        return original + ("" if original.endswith("\n\n") else "\n" if original.endswith("\n") else "\n\n") + block + "\n"
    start, end = original.index(BEGIN), original.index(END)
    if end < start:
        raise ValueError("REVERSED_MARKERS")
    return original[:start] + block + original[end+len(END):]

def summary(report):
    lines = ["# JANUS Living README — read-only census", "",
             "Observation UTC: " + report["observed_at_utc"], "",
             "CI results are not proof of runtime capability. UNKNOWN is not PASS.", "",
             "| Repository | README | PROJECT_STATUS | Declared review | Exact HEAD CI runs (up to 20) | Capability |",
             "|---|---|---|---|---|---|"]
    for row in report["rows"]:
        counts = {}
        for run in row.get("exact_head_runs", []):
            state = run["conclusion"] or run["status"]
            counts[state] = counts.get(state, 0) + 1
        ci = ", ".join(k + ": " + str(v) for k,v in sorted(counts.items())) or "UNKNOWN"
        repo = row["repo"]
        url = "https://github.com/" + repo
        if row.get("head_sha"):
            url += "/tree/" + row["head_sha"]
        lines.append("| [" + repo + "](" + url + ") | " + row.get("readme", "UNKNOWN") + " | " +
                     row.get("project_status", "UNKNOWN") + " | " + row.get("declared_last_reviewed", "UNKNOWN") +
                     " | " + ci + " | UNKNOWN |")
    lines += ["", "Enrolled but not observed in public inventory: " + str(len(report["enrolled_unobserved"])),
              "", "Unclassified public repositories (review required, never auto-enrolled):"]
    lines += ["- " + x for x in report["unclassified_public_candidates"]]
    return "\n".join(lines) + "\n"

def self_test():
    repo = OWNER + "/Janus-Demiurge"
    h = "a"*40
    def mock(path):
        if path == "/repos/"+repo: return {"private": False, "full_name": repo, "default_branch": "main"}
        if "/commits/" in path: return {"sha": h}
        if "/readme?" in path: return {"sha": "b"*40}
        if "/contents/" in path: return {"sha": "c"*40, "encoding":"base64","content":base64.b64encode(b'{"last_reviewed":"2026-08-25"}').decode()}
        if "/actions/" in path: return {"workflow_runs":[{"id":1,"head_sha":h,"status":"completed","conclusion":"failure"},{"id":2,"head_sha":"d"*40,"status":"completed","conclusion":"success"}]}
        raise AssertionError(path)
    row = observe(repo, mock)
    assert row["readme"] == "PRESENT" and row["declared_last_reviewed"] == "2026-08-25"
    assert row["exact_head_runs"] == [{"id":1,"status":"completed","conclusion":"failure"}]
    assert row["capability_attestation"] == "UNKNOWN"
    assert observe(repo, lambda p: {"private":True})["status"] == "UNKNOWN"
    original = "# History\n\nDo not erase.\n"
    once = patch_readme(original, "First")
    twice = patch_readme(once, "Second")
    assert twice.startswith(original) and twice.count(BEGIN) == 1 and "First" not in twice
    assert patch_readme(twice,"Second") == twice
    for broken in [BEGIN, END, END+BEGIN, BEGIN+BEGIN+END+END]:
        try: patch_readme(broken,"x")
        except ValueError: pass
        else: raise AssertionError("FAIL_OPEN_MARKERS")
    manifest=json.loads(MANIFEST.read_text())
    report=census(manifest,["Janus-Demiurge","unclassified"],mock)
    assert report["unclassified_public_candidates"] == [OWNER+"/unclassified"]
    assert len(report["rows"]) == 1 and report["rows"][0]["capability_attestation"] == "UNKNOWN"
    print("LIVING_README_SELF_TEST=PASS")

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--self-test",action="store_true")
    parser.add_argument("--live",action="store_true")
    args=parser.parse_args()
    if args.self_test: self_test()
    if args.live:
        report=census(json.loads(MANIFEST.read_text()),public_owner_repos())
        Path("living-readme-census.json").write_text(json.dumps(report,indent=2)+"\n")
        Path("living-readme-census.md").write_text(summary(report))
        print("LIVING_README_PUBLIC_CENSUS_COMPLETE",len(report["rows"]))

if __name__=="__main__":
    main()
