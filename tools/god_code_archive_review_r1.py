#!/usr/bin/env python3
"""Review exact previously acquired R1 bytes; no upstream download, training or main writes."""
import argparse
import hashlib
import json
import re
import zipfile
from pathlib import Path
from tools.god_code_religious_intake_r1 import MANIFEST, parse_source

ARTIFACT_SHA = "70427712cfccf11b848a0c8c46c6ead57fdaa4acb2f3c1fbace253f0062b6b7f"
AUDIT_SHA = "ec8a2b3e06ff4d41ad232d46f1e5bd0b394d98117e6e3e1a7f5d69e3bd3c8e85"
BASE = "99cc4e9d65bb2f806140fdb6e31ead420afb96c8"
RUN = 51952173460
ARTIFACT = 17912849901
def sha(b): return hashlib.sha256(b).hexdigest()
def put(out, name, data):
    p=out/name
    p.parent.mkdir(parents=True,exist_ok=True)
    if p.exists():
        assert p.is_file() and not p.is_symlink() and p.read_bytes()==data, ("ARCHIVE_COLLISION",name)
    else:
        with p.open("xb") as f: f.write(data)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--zip",required=True,type=Path)
    ap.add_argument("--out",required=True,type=Path)
    a=ap.parse_args()
    assert a.zip.stat().st_size <= 25*1024*1024
    assert sha(a.zip.read_bytes())==ARTIFACT_SHA, "ARTIFACT_ARCHIVE_SHA_MISMATCH"
    manifest_bytes=MANIFEST.read_bytes()
    m=json.loads(manifest_bytes)
    assert m["training_permitted"] is False and m["production_authority"] is False
    sources={x["id"]:x for x in m["source_acquisition"]["sources"]}
    assert len(sources)==15
    expected={"receipt.json","registry-audit.json"}
    for s in sources.values():
        expected.add("source-documents/"+s["id"]+".json")
        expected.add("raw/"+s["id"]+(".zip" if s["format"]=="ebible_chapters_zip" else ".txt"))
    with zipfile.ZipFile(a.zip) as z:
        rows=[x for x in z.infolist() if not x.is_dir()]
        assert len(rows)==len(expected) and {x.filename for x in rows}==expected, "ARTIFACT_MEMBER_IDENTITY"
        assert sum(x.file_size for x in rows)<160*1024*1024
        assert all(x.file_size<=64*1024*1024 for x in rows)
        receipt_bytes=z.read("receipt.json"); receipt=json.loads(receipt_bytes)
        audit_bytes=z.read("registry-audit.json"); audit=json.loads(audit_bytes)
        assert receipt["schema"]=="janus.god_code.religious_intake_receipt.r1"
        assert receipt["manifest_sha256"]==sha(manifest_bytes)
        assert receipt["sources_planned"]==receipt["sources_acquired"]==15 and receipt["sources_hold"]==0
        assert receipt["training_permitted"] is False and receipt["production_authority"] is False
        assert sha(audit_bytes)==AUDIT_SHA==receipt["audit"]["sha256"]
        assert audit["schema"]=="janus.god_code.registry_lexical_audit.r1"
        assert audit["base_commit"]==BASE and audit["all_entries_accounted"] is True
        assert audit["tracked_entries"]==13401 and audit["matched_paths"]==1144
        assert sum(audit["category_counts"].values())==audit["tracked_entries"]
        assert len(audit["matches"])==audit["matched_paths"]
        records={r["id"]:r for r in receipt["receipts"]}
        assert set(records)==set(sources)
        for ident,s in sources.items():
            assert re.fullmatch(r"[a-z0-9-]+",ident)
            r=records[ident]; assert r["status"]=="ACQUIRED"
            jname="source-documents/"+ident+".json"
            assert r["json_path"]==jname
            jb=z.read(jname); doc=json.loads(jb)
            raw=z.read("raw/"+ident+(".zip" if s["format"]=="ebible_chapters_zip" else ".txt"))
            assert sha(jb)==r["json_sha256"]
            assert sha(raw)==doc["source_sha256"]==r["sha256"] and len(raw)==doc["source_bytes"]==r["source_bytes"]
            assert doc["source"]==s and doc["training_permitted"] is False and doc["factual_claims_verified"] is False
            assert doc["schema"]=="janus.god_code.source_document.r1"
            assert parse_source(s,raw)==doc["content"]
            put(a.out, "source-documents/"+ident+".json", jb)
            print("VERIFIED SOURCE",ident,len(raw),sha(raw))
        put(a.out,"registry-audit.json",audit_bytes)
        put(a.out,"receipt.json",receipt_bytes)
    proof={"schema":"janus.god_code.archive_review.r1","status":"BYTE_AND_PROVENANCE_REVERIFIED__QUARANTINE_ONLY",
           "source_run_id":RUN,"source_artifact_id":ARTIFACT,"archive_sha256":ARTIFACT_SHA,
           "manifest_sha256":sha(manifest_bytes),"source_receipt_sha256":sha(receipt_bytes),
           "audit_sha256":AUDIT_SHA,"audit_base_commit":BASE,"source_documents":15,
           "training_permitted":False,"production_authority":False,
           "license_and_edition_semantic_review":"REQUIRED_BEFORE_ADMISSION",
           "native_address":"NOT_RUN","divine_response":"NOT_VERIFIED"}
    put(a.out,"archive-review.json",(json.dumps(proof,sort_keys=True,indent=2)+"\n").encode())
    print("GOD_CODE_ARCHIVE_REVERIFICATION_PASS",json.dumps(proof,sort_keys=True))
if __name__=="__main__": main()
