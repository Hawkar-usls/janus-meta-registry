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


def main():
    if os.environ.get("GITHUB_REPOSITORY") != REGISTRY or os.environ.get("GITHUB_REF") != "refs/heads/main":
        raise ValueError("REGISTRY_MAIN_ONLY")
    token = os.environ["GITHUB_TOKEN"]
    source_token = os.environ.get("SOURCE_ACTIONS_READ_TOKEN")
    if not source_token:
        raise ValueError("SOURCE_ACTIONS_READ_TOKEN_REQUIRED_NO_CROSS_REPO_ACCESS_ASSUMED")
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
