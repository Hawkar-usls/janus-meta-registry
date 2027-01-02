"""Registry-owned pull relay: verify original bytes, immutable write, read-back.

No token is passed to source repository. Every original outcome is retained.
Archive != training admission. Only same-repository source artifacts are accepted.
"""
import base64
import hashlib
import io
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
import zipfile

SOURCE = "Hawkar-usls/Janus-Demiurge"
REGISTRY = "Hawkar-usls/janus-meta-registry"
PREFIX = "conductor-registry-candidate-"
API = "https://api.github.com/repos/"


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def request(path, token, method="GET", body=None, binary=False):
    url = API + path
    headers = {"Accept": "application/vnd.github+json",
               "Authorization": "Bearer " + token, "User-Agent": "JANUS-RECEIPT-ARCHIVE"}
    data = None if body is None else json.dumps(body, sort_keys=True).encode()
    if data is not None:
        headers["Content-Type"] = "application/json"
    with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers, method=method), timeout=30) as response:
        raw = response.read(2000001)
    if len(raw) > 2000000:
        raise ValueError("RESPONSE_TOO_LARGE")
    return raw if binary else json.loads(raw)


def download_artifact_zip(artifact_id, token):
    """Follow GitHub's signed archive redirect without forwarding API token."""
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None

    url = API + SOURCE + "/actions/artifacts/" + str(artifact_id) + "/zip"
    req = urllib.request.Request(url, headers={
        "Authorization": "Bearer " + token,
        "Accept": "application/vnd.github+json",
        "User-Agent": "JANUS-RECEIPT-ARCHIVE"})
    try:
        urllib.request.build_opener(NoRedirect()).open(req, timeout=30)
    except urllib.error.HTTPError as exc:
        if exc.code not in (301, 302, 303, 307, 308):
            raise
        signed = exc.headers.get("Location", "")
        parsed = urllib.parse.urlparse(signed)
        if parsed.scheme != "https" or not parsed.hostname or not (parsed.hostname.endswith(".blob.core.windows.net") or parsed.hostname.endswith(".actions.githubusercontent.com") or parsed.hostname == "objects.githubusercontent.com"):
            raise ValueError("INVALID_SIGNED_ARTIFACT_URL")
        with urllib.request.urlopen(urllib.request.Request(signed, headers={
            "User-Agent": "JANUS-RECEIPT-ARCHIVE"}), timeout=30) as response:
            raw = response.read(2000001)
        if len(raw) > 2000000:
            raise ValueError("ARTIFACT_TOO_LARGE")
        return raw
    raise ValueError("ARTIFACT_REDIRECT_MISSING")


def validate(raw, run_id, artifact_name):
    receipt = json.loads(raw)
    if receipt.get("schema") != "janus.conductor.registry_receipt.v1":
        raise ValueError("SCHEMA_MISMATCH")
    src = receipt.get("source", {})
    if src.get("repository") != SOURCE or str(src.get("run_id")) != str(run_id):
        raise ValueError("SOURCE_MISMATCH")
    if src.get("artifact_name") != "conductor-r2-organism-observation-" + str(run_id):
        raise ValueError("ORIGINAL_ARTIFACT_MISMATCH")
    if artifact_name != PREFIX + str(run_id):
        raise ValueError("CANDIDATE_ARTIFACT_MISMATCH")
    original = base64.b64decode(receipt["original_base64"], validate=True)
    if not original or len(original) > 786432 or len(original) != receipt["original_size_bytes"] or digest(original) != receipt["original_sha256"]:
        raise ValueError("ORIGINAL_SHA256_MISMATCH")
    state = json.loads(original)
    if not isinstance(state, dict):
        raise ValueError("INVALID_ORIGINAL_STATE")
    for key, expected in (("repository", SOURCE), ("run_id", str(run_id)),
                          ("run_attempt", str(src.get("run_attempt")))):
        if key in state and str(state[key]) != expected:
            raise ValueError("STATE_IDENTITY_MISMATCH")
    if receipt.get("authority") != "ARCHIVE_CANDIDATE_ONLY" or receipt.get("training_admission") != "HOLD_PENDING_SOURCE_AND_EXAM_ISOLATION" or receipt.get("independent_maat") is not False:
        raise ValueError("TRAINING_GATE_MISMATCH")
    return receipt




def validate_r2_candidate(raw, run_id, artifact_name, *, source_head_sha=None):
    """Validate R2 custody candidate separately; do not reinterpret v1 receipts.

    This is archive eligibility only, not a SURVIVE/MAAT or training grant.
    """
    if not isinstance(raw, bytes) or not raw or len(raw) > 786432:
        raise ValueError("R2_BYTES")
    item = json.loads(raw)
    if not isinstance(item, dict) or item.get("schema") != "janus.conductor.r2.registry_custody_candidate.v1":
        raise ValueError("R2_SCHEMA")
    if item.get("source_repository") != SOURCE or type(item.get("source_run_id")) is not int or str(item["source_run_id"]) != str(run_id):
        raise ValueError("R2_SOURCE")
    if type(item.get("source_run_attempt")) is not int or item["source_run_attempt"] < 1:
        raise ValueError("R2_ATTEMPT")
    if item.get("source_artifact_name") != artifact_name or artifact_name != "conductor-r2-organism-observation-" + str(run_id):
        raise ValueError("R2_ARTIFACT")
    head = item.get("source_head_sha")
    if not isinstance(head, str) or not re.fullmatch(r"[0-9a-f]{40}", head) or (source_head_sha is not None and head != source_head_sha):
        raise ValueError("R2_HEAD")
    if not isinstance(item.get("source_receipt_sha256"), str) or not re.fullmatch(r"[0-9a-f]{64}", item["source_receipt_sha256"]):
        raise ValueError("R2_RECEIPT_HASH")
    if item.get("registry_repository") != REGISTRY or item.get("registry_workflow") != ".github/workflows/conductor-receipt-archive.yml":
        raise ValueError("R2_CUSTODY_ROUTE")
    if item.get("registry_admission") != "HOLD_PENDING_REGISTRY_SCHEMA_AND_REMOTE_READBACK":
        raise ValueError("R2_ADMISSION")
    if item.get("survive") != "NOT_EXAMINED" or item.get("maat") != "NOT_EXAMINED":
        raise ValueError("R2_EXAM")
    if item.get("promotion_authority") is not False or item.get("dispatch_authority") is not False:
        raise ValueError("R2_AUTHORITY")
    return item


def validate_ocean_pair(ocean_raw, return_raw):
    """Strict read-only Ocean observation; never MAAT admission."""
    ocean = json.loads(ocean_raw)
    back = json.loads(return_raw)
    if ocean.get("schema") != "janus.ocean.existing_receipt_confluence.r1" or back.get("schema") != "janus.ocean.r3.confluence_return_witness.r1":
        raise ValueError("OCEAN_SCHEMA_MISMATCH")
    if ocean.get("status") != "OBSERVATION_ONLY" or back.get("status") != "OBSERVED_HOLD":
        raise ValueError("OCEAN_OBSERVATION_ONLY")
    for obj in (ocean, back):
        if obj.get("training_authorized") is not False or obj.get("promotion_authority") is not False:
            raise ValueError("OCEAN_AUTHORITY")
    if ocean.get("new_scheduler") is not False or ocean.get("independent_exam") is not False or back.get("registry_chronology_changed") is not False:
        raise ValueError("OCEAN_SCOPE")
    rows = ocean.get("sources")
    if not isinstance(rows, list) or len(rows) != 1 or ocean.get("source_count") != 1:
        raise ValueError("OCEAN_SOURCE_COUNT")
    src = rows[0]
    if src.get("role") != "native_anchor" or src.get("source_schema") != "janus.g68.independent_survive_maat_entry.r1":
        raise ValueError("OCEAN_SOURCE_ROLE")
    candidate = src.get("candidate_sha256")
    if not isinstance(candidate, str) or not re.fullmatch(r"[0-9a-f]{64}", candidate) or back.get("candidate_sha256") != candidate:
        raise ValueError("OCEAN_CANDIDATE_IDENTITY")
    if not re.fullmatch(r"[0-9a-f]{64}", str(src.get("bytes_sha256", ""))):
        raise ValueError("OCEAN_SOURCE_DIGEST")
    if back.get("consumer") != "experiments/ocean_transformer/ocean_r3_registry_bridge.py":
        raise ValueError("OCEAN_CONSUMER")
    for key in ("survive_status", "maat_status"):
        if src.get(key) != "HOLD" or back.get(key) != "HOLD":
            raise ValueError("OCEAN_INDEPENDENT_GATE_HOLD")
    if src.get("reported_status") != "HOLD":
        raise ValueError("OCEAN_REPORTED_HOLD")
    return candidate


def archive_ocean(run_id, source_token, token):
    """Registry-owned opt-in relay, same writer and same main-only lock."""
    if not re.fullmatch(r"[0-9]{8,20}", str(run_id)):
        raise ValueError("OCEAN_RUN_ID")
    run = request(SOURCE + "/actions/runs/" + str(run_id), source_token)
    if run.get("status") != "completed" or run.get("conclusion") != "success" or run.get("head_repository", {}).get("full_name") != SOURCE:
        raise ValueError("OCEAN_RUN_NOT_VERIFIED")
    if run.get("name") != "JANUS Ocean Hereditary Receipt Join CI":
        raise ValueError("OCEAN_WORKFLOW_IDENTITY")
    artifacts = request(SOURCE + "/actions/runs/" + str(run_id) + "/artifacts?per_page=100", source_token)["artifacts"]
    matching = [a for a in artifacts if a["name"] == "janus-ocean-g68-a-confluence-" + str(run_id) and not a["expired"]]
    if len(matching) != 1:
        raise ValueError("OCEAN_ARTIFACT_IDENTITY")
    a = matching[0]
    zipraw = download_artifact_zip(a["id"], source_token)
    if "sha256:" + digest(zipraw) != a.get("digest"):
        raise ValueError("OCEAN_ZIP_SHA256")
    with zipfile.ZipFile(io.BytesIO(zipraw)) as z:
        if sorted(z.namelist()) != ["ocean-receipt.json", "registry-bridge-return.json"]:
            raise ValueError("OCEAN_ZIP_LAYOUT")
        if any(i.file_size > 100000 or i.is_dir() for i in z.infolist()):
            raise ValueError("OCEAN_ZIP_SIZE")
        ocean_raw = z.read("ocean-receipt.json")
        return_raw = z.read("registry-bridge-return.json")
    candidate = validate_ocean_pair(ocean_raw, return_raw)
    # Persist both original byte streams in a single create-once JSON envelope.
    path = "data/ocean/OCEAN-" + str(run_id) + "-" + str(run["run_attempt"]) + ".json"
    envelope = {"schema": "janus.ocean.immutable_pair_archive.r1",
                "source_repository": SOURCE, "source_run_id": run_id,
                "source_run_attempt": run["run_attempt"],
                "source_head_sha": run["head_sha"],
                "artifact_id": a["id"], "artifact_digest": a["digest"],
                "candidate_sha256": candidate, "training_authorized": False,
                "promotion_authority": False,
                "receipts": {
                    "ocean-receipt.json": {"sha256": digest(ocean_raw), "base64": base64.b64encode(ocean_raw).decode()},
                    "registry-bridge-return.json": {"sha256": digest(return_raw), "base64": base64.b64encode(return_raw).decode()}}}
    raw = (json.dumps(envelope, sort_keys=True, indent=2) + "\n").encode()
    try:
        old = request(REGISTRY + "/contents/" + path + "?ref=main", token)
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            raise
    else:
        existing = base64.b64decode("".join(old["content"].split()), validate=True)
        if existing != raw:
            raise ValueError("OCEAN_IMMUTABLE_COLLISION")
        print("OCEAN_ALREADY_ARCHIVED_VERIFIED", path, digest(raw))
        return
    request(REGISTRY + "/contents/" + path, token, "PUT", {
        "branch": "main", "message": "Archive immutable Ocean witness pair " + str(run_id),
        "content": base64.b64encode(raw).decode()})
    saved = request(REGISTRY + "/contents/" + path + "?ref=main", token)
    restored = base64.b64decode("".join(saved["content"].split()), validate=True)
    if restored != raw or digest(restored) != digest(raw):
        raise ValueError("OCEAN_READBACK_SHA256")
    validate_ocean_pair(
        base64.b64decode(json.loads(restored)["receipts"]["ocean-receipt.json"]["base64"]),
        base64.b64decode(json.loads(restored)["receipts"]["registry-bridge-return.json"]["base64"]))
    print("OCEAN_ARCHIVED_AND_READBACK_VERIFIED", path, digest(raw))



def archive_eye_r3(token):
    """Registry-owned EYE R3 intake; no new writer or training authority."""
    runs = request(REGISTRY + "/actions/workflows/eye-r3-hidden-machine-miner.yml/runs?per_page=20", token)["workflow_runs"]
    for run in runs:
        if run.get("status") != "completed" or run.get("conclusion") != "success":
            continue
        if run.get("head_repository", {}).get("full_name") != REGISTRY:
            continue
        rid = run["id"]
        artifacts = request(REGISTRY + "/actions/runs/" + str(rid) + "/artifacts?per_page=100", token)["artifacts"]
        matches = [a for a in artifacts if a["name"] == "eye-r3-hidden-machine-" + str(rid) and not a["expired"]]
        if len(matches) != 1:
            continue
        a = matches[0]
        zipraw = download_registry_artifact_zip(a["id"], token)
        if "sha256:" + digest(zipraw) != a.get("digest"):
            raise ValueError("EYE_ARTIFACT_DIGEST")
        with zipfile.ZipFile(io.BytesIO(zipraw)) as z:
            names = sorted(z.namelist())
            expected = sorted(["EYE-R3-HIDDEN-MACHINE-CANDIDATES.json", "EYE-R3-MACHINE-CATALOG.json",
                               "EYE-R3-PALOMAR-MUSIC-GENESIS-CONSTELLATION.json", "EYE-R3-RECEIPT.json"])
            if names != expected or any(i.is_dir() or i.file_size > 500000 for i in z.infolist()):
                raise ValueError("EYE_ARTIFACT_LAYOUT")
            originals = {name: z.read(name) for name in names}
        receipt = json.loads(originals["EYE-R3-RECEIPT.json"])
        if not isinstance(receipt, dict) or receipt.get("status") not in (
                "CANDIDATE_FOUND__VERIFY_REQUIRED", "HOLD", "CANDIDATE_ONLY__INDEPENDENT_VERIFY_REQUIRED"):
            raise ValueError("EYE_EPISTEMIC_STATUS")
        head = request(REGISTRY + "/git/ref/heads/main", token)["object"]["sha"]
        if head != run["head_sha"]:
            # Source has moved: preserve source evidence, but never label it current.
            status = "HOLD_STALE_SOURCE"
        else:
            status = "ARCHIVED_SOURCE_CURRENT_AT_READ"
        envelope = {"schema": "janus.eye_r3.registry_archive.v1", "status": status,
                    "source_repository": REGISTRY, "source_run_id": rid,
                    "source_run_attempt": run["run_attempt"], "source_head_sha": run["head_sha"],
                    "observed_main_sha": head, "artifact_id": a["id"], "artifact_digest": a["digest"],
                    "scientific_pass": False, "training_authorized": False, "promotion_authority": False,
                    "files": {name: {"sha256": digest(raw), "base64": base64.b64encode(raw).decode()}
                              for name, raw in originals.items()}}
        raw = (json.dumps(envelope, sort_keys=True, indent=2) + "\n").encode()
        path = "data/eye/r3/EYE-R3-" + str(rid) + "-" + str(run["run_attempt"]) + ".json"
        try:
            existing = request(REGISTRY + "/contents/" + path + "?ref=main", token)
        except urllib.error.HTTPError as exc:
            if exc.code != 404:
                raise
        else:
            old = base64.b64decode("".join(existing["content"].split()), validate=True)
            if old != raw:
                raise ValueError("EYE_IMMUTABLE_COLLISION")
            print("EYE_ALREADY_ARCHIVED_VERIFIED", path, digest(raw))
            continue
        request(REGISTRY + "/contents/" + path, token, "PUT", {
            "branch": "main", "message": "Archive immutable EYE R3 evidence " + str(rid),
            "content": base64.b64encode(raw).decode()})
        saved = request(REGISTRY + "/contents/" + path + "?ref=main", token)
        restored = base64.b64decode("".join(saved["content"].split()), validate=True)
        if restored != raw or digest(restored) != digest(raw):
            raise ValueError("EYE_READBACK_SHA256")
        print("EYE_ARCHIVED_READBACK_VERIFIED", path, digest(raw), status)


def download_registry_artifact_zip(artifact_id, token):
    """Reuse the existing redirect and digest rules with registry as source."""
    global SOURCE
    previous = SOURCE
    try:
        SOURCE = REGISTRY
        return download_artifact_zip(artifact_id, token)
    finally:
        SOURCE = previous

def main():
    if os.environ.get("GITHUB_REPOSITORY") != REGISTRY or os.environ.get("GITHUB_REF") != "refs/heads/main":
        raise ValueError("REGISTRY_MAIN_ONLY")
    token = os.environ["GITHUB_TOKEN"]
    source_token = os.environ.get("SOURCE_ACTIONS_READ_TOKEN")
    if not source_token:
        raise ValueError("SOURCE_ACTIONS_READ_TOKEN_REQUIRED_NO_CROSS_REPO_ACCESS_ASSUMED")
    if os.environ.get("EYE_R3_ARCHIVE") == "1":
        archive_eye_r3(token)
        return
    ocean_run = os.environ.get("OCEAN_ARCHIVE_RUN_ID", "").strip()
    if ocean_run:
        archive_ocean(ocean_run, source_token, token)
        return
    runs = request(SOURCE + "/actions/workflows/janus-demiurge-conductor.yml/runs?per_page=30", source_token)["workflow_runs"]
    archived = 0
    for run in runs:
        if run["status"] != "completed":
            continue
        rid = run["id"]
        if run["event"] != "pull_request" or run.get("head_repository", {}).get("full_name") != SOURCE:
            continue
        artifacts = request(SOURCE + "/actions/runs/" + str(rid) + "/artifacts?per_page=100", source_token)["artifacts"]
        for a in artifacts:
            if a["name"] != PREFIX + str(rid) or a["expired"]:
                continue
            path = "data/conductor/CONDUCTOR-" + str(rid) + "-" + str(run["run_attempt"]) + ".json"
            try:
                old = request(REGISTRY + "/contents/" + path, token)
                if old.get("path") == path:
                    existing = base64.b64decode("".join(old["content"].split()), validate=True)
                    validate(existing, rid, a["name"])
                    print("ALREADY_ARCHIVED_VERIFIED", path, digest(existing))
                    continue
                raise ValueError("ARCHIVE_PATH_CONFLICT")
            except urllib.error.HTTPError as exc:
                if exc.code != 404:
                    raise
            zipraw = download_artifact_zip(a["id"], source_token)
            if not re.fullmatch(r"sha256:[0-9a-f]{64}", a.get("digest", "")) or "sha256:" + digest(zipraw) != a["digest"]:
                raise ValueError("ARTIFACT_ZIP_DIGEST_MISMATCH")
            with zipfile.ZipFile(io.BytesIO(zipraw)) as z:
                if z.namelist() != ["conductor-registry-candidate.json"] or z.infolist()[0].file_size > 1500000:
                    raise ValueError("ARTIFACT_ZIP_LAYOUT")
                raw = z.read("conductor-registry-candidate.json")
            receipt = validate(raw, rid, a["name"])
            # Persist original receipt verbatim, including negative outcomes.
            result = request(REGISTRY + "/contents/" + path, token, "PUT", {
                "branch": "main", "message": "Archive verified CONDUCTOR receipt " + str(rid),
                "content": base64.b64encode(raw).decode()})
            saved = request(REGISTRY + "/contents/" + path + "?ref=main", token)
            restored = base64.b64decode("".join(saved["content"].split()), validate=True)
            if restored != raw or digest(restored) != digest(raw):
                raise ValueError("REGISTRY_READBACK_SHA256_MISMATCH")
            validate(restored, rid, a["name"])
            print("ARCHIVED_AND_READBACK_VERIFIED", path, receipt["original_sha256"], result["commit"]["sha"])
            archived += 1
    print("ARCHIVE_RELAY_COMPLETE", archived, "TRAINING_ADMISSION_HOLD")


if __name__ == "__main__":
    main()
