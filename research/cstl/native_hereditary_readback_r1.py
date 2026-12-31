"""Adapter of the preserved CSTL validator to one real Native Model custody case.
Read-only: no training, checkpoint deserialization, grading or promotion.
"""
import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess

from janus_cstl_validator_v1 import validate_packet

SPEC = Path("data/JANUS-CSTL-NATIVE-HEREDITARY-TRANSITION-AUDIT-R1-2026-12-31.json")
OUT = Path("cstl-native-hereditary-receipt.json")


def require(ok, code):
    if not ok:
        raise ValueError(code)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def blob(raw):
    return hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()


def seal(obj):
    return sha(json.dumps(obj, sort_keys=True, ensure_ascii=False,
                          separators=(",", ":"), allow_nan=False).encode())


def check_seal(obj, expected):
    require(obj.get("sha256") == expected ==
            seal({k: v for k, v in obj.items() if k != "sha256"}), "RECEIPT_SEAL")


def api(path, raw=False):
    args = ["gh", "api"]
    if raw:
        args += ["-H", "Accept: application/vnd.github.raw+json"]
    return subprocess.check_output(args + [path], timeout=90)


def main():
    spec = json.loads(SPEC.read_bytes())
    n = spec["native"]
    repo, commit = n["repository"], n["commit"]
    require(repo == "Hawkar-usls/Janus-Demiurge" and len(commit) == 40, "SOURCE_SCOPE")
    ancestor = spec["ancestor"]
    require(blob(Path(ancestor["path"]).read_bytes()) == ancestor["blob"], "CSTL_ANCESTOR")
    law = json.loads(Path(ancestor["path"]).read_bytes())
    require(law["immutable_ancestor_policy"]["bd101_ancestor"]["blob_sha"] ==
            ancestor["bd101_blob"], "BD101_BINDING")
    require(blob(Path(__file__).with_name("janus_cstl_validator_v1.py").read_bytes()) ==
            ancestor["validator_blob"], "VALIDATOR_PIN")
    hashes, payloads = {}, {}
    for role, pin in n["inputs"].items():
        endpoint = f"repos/{repo}/contents/{pin['path']}?ref={commit}"
        if role in ("parent", "candidate"):
            # gh's raw response can attempt UTF-8 transformation of binary
            # checkpoint bytes. Use Git's lossless JSON/base64 representation.
            meta = json.loads(api(endpoint))
            require(meta["sha"] == pin["blob"] and meta["type"] == "file",
                    "CHECKPOINT_PATH_BINDING:" + role)
            obj = json.loads(api(f"repos/{repo}/git/blobs/{pin['blob']}"))
            require(obj["sha"] == pin["blob"] and obj["encoding"] == "base64" and
                    obj["size"] == meta["size"] and 0 < obj["size"] <= 5_000_000,
                    "CHECKPOINT_BLOB_METADATA:" + role)
            raw = base64.b64decode("".join(obj["content"].split()), validate=True)
            require(len(raw) == meta["size"], "CHECKPOINT_BLOB_SIZE:" + role)
        else:
            raw = api(endpoint, raw=True)
        require(0 < len(raw) <= 5_000_000 and blob(raw) == pin["blob"],
                "SOURCE_BLOB_MISMATCH:" + role)
        h = sha(raw)
        require("sha256" not in pin or h == pin["sha256"], "SOURCE_SHA_MISMATCH:" + role)
        hashes[role] = {"path": pin["path"], "blob": pin["blob"], "sha256": h}
        if role in ("state", "custody", "training", "organic", "brain", "continuity"):
            payloads[role] = json.loads(raw)
    state, c, t, o, b, continuity = (payloads[k] for k in
        ("state", "custody", "training", "organic", "brain", "continuity"))
    parent, child = hashes["parent"]["sha256"], hashes["candidate"]["sha256"]
    require(parent != child and state["checkpoint_sha256"] == parent and
            state["status"] == "NATIVE_MODEL_PROMOTED" and
            state["promotion_count"] == n["generation"] and
            state.get("rollback_count", 0) == 0, "INCUMBENT_IDENTITY")
    check_seal(c, n["custody_record_digest"])
    check_seal(o, n["organic_record_digest"])
    require(all(x == parent for x in (c["baseline_sha256"], t["parent_checkpoint_sha256"],
            o["observations"]["parent"], b["checkpoint_sha256"])) and
            all(x == child for x in (c["candidate_sha256"], t["candidate_checkpoint_sha256"],
            o["observations"]["candidate"])), "CANDIDATE_PARENT_BINDING")
    for role, filename in (("candidate", "candidate.pt"), ("training", "training-receipt.json"),
                           ("brain", "brain-base.json"), ("continuity", "continuity-receipt.json")):
        require(c["files"][filename] == hashes[role]["sha256"], "CUSTODY_FILE:" + role)
    require(o["observations"]["training_receipt_sha256"] == hashes["training"]["sha256"] and
            o["observations"]["generation67_input_custody"]["custody_sha256"] == c["sha256"] and
            c["continuity_manifest_sha256"] == continuity["manifest_sha256"] and
            t["continuity"]["receipt"] == continuity and continuity["promotion_authority"] is False,
            "CONTINUITY_RECEIPT_BINDING")
    run_id = n["producer_run"]
    run = json.loads(api(f"repos/{repo}/actions/runs/{run_id}"))
    require(str(run["id"]) == run_id and run["head_branch"] == "main" and
            run["status"] == "completed" and run["conclusion"] == "success" and
            run["run_attempt"] == 1 and run["head_sha"] == n["producer_run_head"] and
            c["producer_run"] == o["run"] == run_id and c["producer_attempt"] == o["attempt"] == "1",
            "ORIGINAL_RUN_BINDING")
    require(c["producer_head"] == b["head_sha"] == n["producer_checkout_head"], "CHECKOUT_HEAD_BINDING")
    comparison = json.loads(api(f"repos/{repo}/compare/{run['head_sha']}...{b['head_sha']}"))
    require(comparison["status"] == "ahead" and comparison["ahead_by"] == 1 and
            comparison["behind_by"] == 0 and comparison["merge_base_commit"]["sha"] == run["head_sha"],
            "RUN_HEAD_CHECKOUT_RELATION")
    history = [h for h in state["history"] if h.get("run_id") == run_id]
    require(len(history) == 1 and history[0]["status"] == "REJECTED" and
            history[0]["checkpoint_sha256"] == parent and history[0]["organic_admission_sha256"] == o["sha256"],
            "HISTORICAL_AUTHORITY_STATE")
    proof = o["observations"]["generation67_proof"]
    require(o["status"] == "HOLD" and o["production_admission"] is False and
            c["production_authority"] is False and c["successor_selected"] is False and
            c["parent_optimizer_rng_provenance_established"] is False and
            c["independent_exam"] is False and proof["independent_exam"] is False and
            proof["production_authority"] is False and proof["candidate_checkpoint_sha256"] == child and
            set(o["exams"]) == {"HEREDITY", "RETENTION", "INDIVIDUALITY", "SYMBIOSIS",
                               "AUTONOMY", "INDEPENDENCE", "CONTINUITY"} and
            set(proof["exams"]) == {"ACQUISITION", "RETENTION", "APPLICATION", "HEREDITY", "AUTONOMY"} and
            all(v["status"] == "HOLD" for v in o["exams"].values()) and
            all(v["status"] == "HOLD" for v in proof["exams"].values()), "AUTHORITY_HOLD")
    require(t["status"] == "PROMOTED" and t["promotion_gate"]["promote"] is True,
            "LOCAL_METRIC_SCOPE")
    binding = seal({"parent": parent, "candidate": child, "run": run_id, "attempt": 1})
    # Four observed stages refer to an attempted AUTHORITATIVE transition.
    # The real training steps can precede this evaluation but cannot imply
    # that an authoritative generation transition executed.
    stages = {
        "knowledge": {"receipt_id": "knowledge:" + hashes["training"]["sha256"],
            "evidence_ref": hashes["training"]["sha256"], "verified": True},
        "embodiment": {"receipt_id": "embodiment:" + child, "carrier_ref": child,
            "encoding_ref": hashes["custody"]["sha256"],
            "knowledge_ref": "knowledge:" + hashes["training"]["sha256"], "verified": True},
        "identity_binding": {"receipt_id": "identity:" + binding, "subject_id": parent,
            "binding_id": binding, "provenance_ref": hashes["custody"]["sha256"],
            "embodiment_ref": "embodiment:" + child, "verified": True},
        "context": {"receipt_id": "context:" + hashes["organic"]["sha256"],
            "context_id": run_id + ":1", "binding_id": binding,
            "identity_ref": "identity:" + binding, "verified": True},
        "authorization": {"receipt_id": "authorization:" + o["sha256"],
            "authorization_id": o["sha256"], "binding_id": binding,
            "context_ref": "context:" + hashes["organic"]["sha256"],
            "authorization_basis": "ORGANIC_CONTINUITY_HOLD",
            "granted": False, "verified": True},
    }
    packet = {"packet_id": "CSTL-native-" + binding, "impact_level": "HIGH", "stages": stages}
    result = validate_packet(packet)
    require(result["decision"] == spec["expected"]["reference_decision"] and
            result["first_gap"] == spec["expected"]["first_gap"] and
            result["authoritative_state_committed"] is False, "CSTL_UNEXPECTED_ADMISSION")
    report = {
        "schema": "janus.cstl.native_hereditary_readback.receipt.r1",
        "scope": "actual historical reserved G66 candidate; not the later G67 candidate",
        "status": "REAL_READBACK_VERIFIED_TRANSITION_HOLD",
        "run_id": os.environ["GITHUB_RUN_ID"], "registry_commit": os.environ["GITHUB_SHA"],
        "native_commit": commit, "protocol_sha256": sha(SPEC.read_bytes()),
        "adapter_sha256": sha(Path(__file__).read_bytes()),
        "source_files": hashes, "producer_run": run_id,
        "producer_run_head": run["head_sha"], "producer_checkout_head": b["head_sha"],
        "producer_checkout_ahead_by": comparison["ahead_by"],
        "incumbent_generation": state["promotion_count"], "parent_sha256": parent,
        "candidate_sha256": child, "unchanged_champion_sha256": parent,
        "local_training_gate": t["status"], "local_historical_steps": t["continuity"]["new_steps"],
        "organic_status": o["status"], "organic_exams": o["exams"],
        "generation_proof_exams": proof["exams"], "cstl_packet": packet, "cstl_result": result,
        "survive_status": "NOT_ESTABLISHED", "independent_maat_status": "HOLD",
        "parent_optimizer_rng_inheritance": "NOT_ESTABLISHED",
        "native_runtime_integration": False, "weight_updates": 0, "production_authority": False,
        "scientific_skill_test": "NOT_RUN", "promotion_performed": False,
    }
    report["sha256"] = seal(report)
    OUT.write_text(json.dumps(report, sort_keys=True, indent=2) + "\n")
    print("CSTL_NATIVE_READBACK=PASS_OBSERVATION_ONLY;TRANSITION=HOLD")


if __name__ == "__main__":
    main()
