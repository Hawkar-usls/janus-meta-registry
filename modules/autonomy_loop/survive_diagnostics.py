"""SURVIVE: historical anti-regression diagnostics in the existing observer.
No training, model calls, policy edits, dispatch or promotion.
"""
import json
import math
import re
from pathlib import Path
from datetime import datetime, timezone
from runtime import PublicGitHub, digest, encode, Hold

REPO="Janus-Demiurge"
PLAN=Path("data/autonomy_loop/audits/JANUS-SURVIVE-HISTORICAL-INTEGRATION-R1-2026-12-15.json")
OUT=Path("data/autonomy_loop/SURVIVE_LATEST.json")
STATE="janus_model/state/JANUS_MODEL_STATE.json"
SCOUT="scout_swarm/state/SCOUT_SWARM_STATUS-v1.json"

def need(ok,why):
    if not ok: raise Hold(why)

def classify(report):
    snap=report.get("repository_snapshot") or {}
    pre=report.get("model_preflight") or {}
    valid=bool(re.fullmatch(r"[0-9a-f]{40}",str(snap.get("target_commit","")))) and not snap.get("snapshot_error")
    if not valid:return "TARGET_TRANSPORT_OR_EVIDENCE_HOLD"
    if pre.get("status")=="SKIPPED_POLICY":return "SHARED_POLICY_HOLD"
    if pre.get("status")=="QUOTA_EXHAUSTED":return "QUOTA_HOLD"
    if report.get("status")=="OBSERVED_REPOSITORY_STATE" and not report.get("model_error"):
        a=report.get("analysis") or {}
        if isinstance(a.get("summary"),str) and a["summary"].strip() and isinstance(a.get("observations"),list):return "SYNTHESIS_REPORTED"
    return "SYNTHESIS_UNKNOWN_OR_FAILED"

def compare(state,receipt):
    parent=receipt.get("parent_checkpoint_sha256")
    current=state.get("checkpoint_sha256")
    need(isinstance(current,str) and re.fullmatch(r"[0-9a-f]{64}",current),"CURRENT_CHECKPOINT")
    metrics={}
    for lane in ("eval","anchor_eval"):
        before=receipt.get("incumbent_"+lane+"_loss")
        after=receipt.get("candidate_"+lane+"_loss")
        need(all(type(v) in (float,int) and math.isfinite(v) and v>0 for v in (before,after)),"LOSS")
        metrics[lane]={"incumbent":before,"candidate":after,"relative_regression":(after-before)/before}
    c=receipt.get("continuity") or {}
    steps=c.get("new_steps")
    need(type(steps) is int and steps>=0,"STEP_COUNT")
    return {"metrics":metrics,"source_gradient_steps":steps,"parent_equals_current":parent==current,
            "receipt_status":receipt.get("status"),"state_status":state.get("last_training_status"),
            "current_checkpoint":current,"candidate_checkpoint":receipt.get("candidate_checkpoint_sha256"),
            "rejected_parent_retained":receipt.get("status")=="REJECTED" and parent==current,
            "promotion_reason":receipt.get("promotion_reason"),
            "scope":"REPORTED_TRAINING_RECEIPT__NOT_NEW_TRAINING_OR_TENSOR_REPLAY"}

def collect(client):
    plan=json.loads(PLAN.read_bytes())
    need(plan.get("authority") is False and plan.get("schema")=="janus.survive.historical.integration.r1","PLAN")
    pin=client.pin(REPO,"main")
    refs=[]
    def read(path):
        obj,raw,blob=client.file(REPO,pin,path)
        refs.append({"path":path,"commit":pin,"blob":blob,"content_sha256":raw})
        return obj
    state=read(STATE)
    receipt_path=state.get("last_training_receipt","")
    need(isinstance(receipt_path,str) and re.fullmatch(r"janus_model/receipts/training-[0-9]+\.json",receipt_path),"TRAIN_RECEIPT_PATH")
    neural=compare(state,read(receipt_path))
    s=read(SCOUT)
    run=str(s.get("run_id",""))
    need(re.fullmatch(r"[0-9]+",run),"SCOUT_RUN")
    ids=s.get("agents_snapshot_observed_ids",[])
    need(isinstance(ids,list) and len(ids)<=32 and len(ids)==len(set(ids)),"SCOUT_BOUND")
    rows=[];counts={}
    for aid in ids:
        need(isinstance(aid,str) and re.fullmatch(r"SCOUT_[A-Z0-9_]{1,80}",aid),"AGENT_ID")
        try:
            report=read("scout_swarm/outbox/runs/"+run+"/"+aid+".json")
            need(report.get("agent_id")==aid,"AGENT_BIND")
            kind=classify(report)
        except (ValueError,TypeError,KeyError,OSError,AttributeError):
            kind="SOURCE_READ_HOLD"
        counts[kind]=counts.get(kind,0)+1
        rows.append({"agent":aid,"classification":kind,"individual_weight_regression":"UNKNOWN_NOT_MEASURED"})
    result={"schema":"janus.survive.diagnostic.r1","observed_at":datetime.now(timezone.utc).isoformat(),
            "observer_run":__import__("os").environ.get("GITHUB_RUN_ID"),
            "plan_sha256":digest(plan),"historical_mechanisms":len(plan["mechanisms"]),
            "source_commit":pin,"source_refs":refs,"scout_run":run,"scout_observed_at":s.get("updated_at_utc"),
            "agents_expected":s.get("agents_expected"),"agents_checked":len(rows),"classifications":counts,"agents":rows,
            "neural":neural,"status":"SOURCE_BOUND_DIAGNOSTICS_ONLY",
            "authority":False,"production_promotion":False,"gradient_updates_new":0,"external_model_calls":0,
            "gs_delta":0,"independent_exam":False,
            "next":"Review shared policy or transport blockers separately from neural retention; require matched prospective evidence for repairs."}
    return {**result,"sha256":digest(result)}

def main():
    result=collect(PublicGitHub())
    OUT.parent.mkdir(parents=True,exist_ok=True)
    tmp=OUT.with_suffix(".tmp")
    tmp.write_bytes(encode(result));tmp.replace(OUT)
    print("SURVIVE_R1",json.dumps({"classifications":result["classifications"],"neural":result["neural"],"sha256":result["sha256"]},sort_keys=True))

if __name__=="__main__":main()
