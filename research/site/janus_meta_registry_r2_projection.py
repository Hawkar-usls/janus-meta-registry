#!/usr/bin/env python3
"""R2 read-only views of the existing pinned HRAiN full-memory catalog.

No source JSON is parsed, rewritten, promoted, or admitted by this adapter.
"""
import argparse
import hashlib
import json
from pathlib import Path

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def project(root):
    root = Path(root)
    manifest_raw = (root / "manifest.json").read_bytes()
    m = json.loads(manifest_raw)
    assert m["schema"] == "janus.hrain.full_memory_manifest.v1"
    assert m["coverage"]["coverage_complete"] is True
    assert m["authority"]["read_only"] is True
    assert m["authority"]["claim_promotion_authority_granted"] is False
    assert m["historical_lineage_included"] is False
    knowledge, provenance, exams = [], [], []
    seen = set()
    held = set(m["coverage"]["held_reflection_excluded_paths"])
    excluded_prefix = m["coverage"]["generated_self_export_prefix"]
    for shard in m["sharding"]["shards"]:
        assert shard["path"].endswith(f"/{shard['index']:04d}.json")
        raw = (root / "shards" / f"{shard['index']:04d}.json").read_bytes()
        assert sha(raw) == shard["sha256"], "SHARD_SHA256_MISMATCH"
        s = json.loads(raw)
        assert s["source_commit"] == m["source_commit"]
        assert s["shard_index"] == shard["index"]
        assert len(s["objects"]) == shard["object_count"]
        assert s["objects"][0]["path"] == shard["first_path"]
        assert s["objects"][-1]["path"] == shard["last_path"]
        for offset, o in enumerate(s["objects"]):
            p = o["path"]
            assert p not in seen, "DUPLICATE_SOURCE_PATH"
            assert p not in held and not p.startswith(excluded_prefix), "EXCLUDED_SOURCE_PATH"
            assert o["read_only"] is True and o["scientific_authority_granted"] is False
            assert len(o["sha256"]) == 64 and len(o["git_blob_sha"]) == 40
            seen.add(p)
            ref = {"path": p, "shard": shard["index"], "offset": offset}
            knowledge.append({**ref, "memory_class": o["memory_class"], "namespace": o["namespace"],
                              "status": "INDEXED_NOT_VALIDATED"})
            provenance.append({**ref, "git_blob_sha": o["git_blob_sha"], "sha256": o["sha256"],
                               "source_commit": m["source_commit"], "source_url": o["github_url"],
                               "integrity": "CATALOG_SHARD_VERIFIED_SOURCE_BYTES_NOT_REFETCHED"})
            if p.lower().endswith(".json") and any(x in p.lower() for x in
                    ("observer", "ocean", "generation", "conductor", "maat", "survive", "exam", "receipt")):
                exams.append({**ref, "claim_id": None, "criterion": None, "evidence_ref": None,
                              "examiner_receipt": None, "structural_status": "PENDING",
                              "scientific_status": "PENDING", "survive_status": "PENDING",
                              "maat_status": "PENDING", "admission": "HOLD"})
    assert len(seen) == m["coverage"]["cataloged_blob_count"], "COVERAGE_MISMATCH"
    assert [x["path"] for x in knowledge] == sorted(seen), "ORDER_MISMATCH"
    base = {"source_commit": m["source_commit"], "catalog_digest": m["catalog_digest"],
            "manifest_sha256": sha(manifest_raw), "authority": "READ_ONLY_NO_CLAIM_PROMOTION"}
    return {name: {**base, "schema": f"janus.meta_registry.r2.{name}.v1", "entries": entries}
            for name, entries in (("knowledge", knowledge), ("provenance", provenance), ("exam", exams))}

def canonical(obj):
    return (json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":")) + "\n").encode()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default="assets/hrain-full-memory")
    parser.add_argument("--out", default="runtime/meta-registry-r2")
    args = parser.parse_args()
    views = project(args.root)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    receipt = {"schema": "janus.meta_registry.r2.structural_receipt.v1",
               "status": "PASS_READ_ONLY_PROJECTION_ONLY",
               "scientific_admission": "HOLD", "survive": "UNCHANGED", "maat": "UNCHANGED",
               "source_commit": views["knowledge"]["source_commit"],
               "catalog_digest": views["knowledge"]["catalog_digest"],
               "projections": {}}
    for name, view in views.items():
        data = canonical(view)
        (out / f"{name}.json").write_bytes(data)
        receipt["projections"][name] = {"count": len(view["entries"]), "sha256": sha(data)}
    (out / "receipt.json").write_bytes(canonical(receipt))
    print(json.dumps(receipt, sort_keys=True))

if __name__ == "__main__":
    main()
