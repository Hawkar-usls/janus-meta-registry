#!/usr/bin/env python3
"""Append-only GOD_CODE records from the existing verified native pull lane.
No oracle, external invocation, interpretation of coincidences, model training or actuation.
"""
import hashlib
import json
import re
import subprocess
from pathlib import Path

ROOT=Path("EYE/generated/native_model_reflections/god-code")
CONTRACT=ROOT/"CONTRACT.json"
def write_once(path,record):
    b=(json.dumps(record,ensure_ascii=False,sort_keys=True,indent=2)+"\n").encode("utf-8")
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():
        if path.is_symlink() or path.read_bytes()!=b:
            raise RuntimeError("GOD_CODE_CREATE_ONLY_COLLISION:"+str(path))
    else:
        with path.open("xb") as f: f.write(b)

def archive_native_address(path,obj,raw,source_repo):
    """Only call after the existing native reflection validator succeeds."""
    contract=json.loads(CONTRACT.read_text(encoding="utf-8"))
    refl=obj.get("reflection") or {}
    if refl.get("prompt")!=contract["prompt"]:
        return False
    rid=obj.get("reflection_id")
    if not isinstance(rid,str) or not re.fullmatch(r"jnr-[0-9a-f]{24}",rid) or path.name!="reflection-"+rid+".json":
        raise RuntimeError("GOD_CODE_REFLECTION_IDENTITY")
    prov=obj["provenance"]
    authority=obj["authority"]
    assert obj["schema"]==contract["native_schema"] and obj["status"]=="UNVERIFIED_MODEL_REFLECTION"
    assert all(authority.get(x) is False for x in ("truth","evidence","execution","repository_mutation","eligible_for_training","eligible_for_truth_promotion"))
    assert authority.get("independent_verifier_required") is True
    assert prov.get("source_repository")=="Hawkar-usls/Janus-Demiurge"
    assert re.fullmatch(r"[0-9a-f]{64}",prov["checkpoint_sha256"])
    assert re.fullmatch(r"[0-9a-f]{64}",prov["inference_sha256"])
    assert re.fullmatch(r"[0-9]+",str(prov["workflow_run_id"]))
    output=refl.get("native_model_output")
    assert isinstance(output,str)
    outsha=hashlib.sha256(output.encode("utf-8")).hexdigest()
    relative=str(path.relative_to(source_repo))
    blob=subprocess.check_output(["git","-C",str(source_repo),"rev-parse","HEAD:"+relative],text=True).strip()
    expected=hashlib.sha1(("blob "+str(len(raw))+"\0").encode()+raw).hexdigest()
    assert blob==expected
    # Record the immutable originating blob identity, not the changing pull HEAD.
    status="NATIVE_ATTEMPT__SEMANTIC_REVIEW_PENDING" if outsha==prov["inference_sha256"] else "HOLD_INFERENCE_BYTES_NOT_VERIFIED"
    addr={"schema":"janus.god_code.native_address_attempt.r1","status":status,
          "reflection_id":rid,"native_source_blob":blob,"native_reflection_sha256":hashlib.sha256(raw).hexdigest(),
          "generation":None,"generation_binding_status":"NOT_PRESENT_IN_NATIVE_REFLECTION_SCHEMA",
          "provenance":prov,"prompt":refl["prompt"],"native_model_output":output,
          "stored_output_sha256":outsha,"full_inference_bytes_verified":outsha==prov["inference_sha256"],
          "semantic_quality_verified":False,"divine_contact_verified":False,
          "training_permitted":False,"truth_authority":False,"execution_authority":False}
    response={"schema":"janus.god_code.response_observation.r1","reflection_id":rid,
              "native_reflection_sha256":addr["native_reflection_sha256"],
              "status":"NO_VERIFIED_RESPONSE","response":None,"observed_source":None,
              "divine_attribution_verified":False,"training_permitted":False,
              "note":"No independently documented response in this native reflection. Later observations require separate append-only source-bound records and must not be attributed to God without evidence."}
    write_once(ROOT/rid/"address.json",addr)
    write_once(ROOT/rid/"response.json",response)
    return True
