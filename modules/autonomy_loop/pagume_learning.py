"""PAGUME: bounded read-only reconciliation of actual learning-source debt.
No dispatch, execution, data admission, model changes or authority.
"""
import json
from datetime import datetime, timezone
from pathlib import Path
import re
from runtime import PublicGitHub, digest, encode, Hold

QUEUE = "demiurge/conductor/state/LIVE_EXPERIENCE_INTAKE_R1/latest.json"
OUT = Path("data/autonomy_loop/PAGUME_LEARNING_LATEST.json")
REPOS = ("Janus-Demiurge", "janus-meta-registry")
AUDIT = Path("data/autonomy_loop/audits/JANUS-HARBINGER-ARCUS-G2-SOURCE-DISCOVERY-2026-12-15.json")
LIMIT = 128
SCHEMA = "janus.arcus.pagume.learning_debt.r1"

def need(ok, reason):
    if not ok: raise Hold(reason)

def instant(x):
    t=datetime.fromisoformat(x.replace("Z","+00:00"))
    need(t.tzinfo is not None,"TIMEZONE")
    return t

def identity(repo, row, conclusion, cutoff):
    full="Hawkar-usls/"+repo
    need(row.get("head_branch")=="main" and row.get("status")=="completed"
         and row.get("conclusion")==conclusion and row.get("run_attempt")==1
         and row.get("repository",{}).get("full_name")==full
         and row.get("head_repository",{}).get("full_name")==full
         and type(row.get("id")) is int and row["id"]>0
         and re.fullmatch(r"[0-9a-f]{40}",row.get("head_sha",""))
         and re.fullmatch(r"\.github/workflows/[A-Za-z0-9_.-]{1,120}\.ya?ml",row.get("path",""))
         and instant(row["created_at"])>cutoff,"RUN_HINT")
    return {"repository":full,"run_id":row["id"],"run_attempt":1,
            "head":row["head_sha"],"workflow":row["path"],
            "created_at":row["created_at"],"source_conclusion":conclusion}

def key(x):
    return x["repository"]+":"+str(x["run_id"])

def collect(client):
    pin=client.pin("Janus-Demiurge","main")
    q,raw,blob=client.file("Janus-Demiurge",pin,QUEUE)
    need(q.get("schema")=="janus.live_experience.intake.r1"
         and q.get("sha256")==digest({k:v for k,v in q.items() if k!="sha256"})
         and q.get("authority") is False and q.get("training_admitted") is False,"QUEUE_BIND")
    roots=q["roots"];need(isinstance(roots,list) and len(roots)<=256,"QUEUE_BOUND")
    seen={x["repository"]+":"+str(x["run"]) for x in roots}
    cutoff=instant(q["freshness"]["cutoff"])
    debt={};holds=[];scans=[]
    if OUT.exists():
        prior=json.loads(OUT.read_bytes())
        need(prior.get("schema")==SCHEMA and prior.get("sha256")==digest({k:v for k,v in prior.items() if k!="sha256"}),"PRIOR_BIND")
        need(len(prior["pending"])<=LIMIT,"PRIOR_BOUND")
        for x in prior["pending"]:
            if key(x) not in seen and instant(x["created_at"])>cutoff:debt[key(x)]=x
    # Seed the already reviewed historical discovery, as hints only.
    if AUDIT.exists():
        a=json.loads(AUDIT.read_bytes())
        need(a.get("authority") is False and len(a["sources"])<=16,"AUDIT_BOUND")
        for x in a["sources"]:
            if key(x) not in seen and instant(x["created_at"])>cutoff:
                debt.setdefault(key(x),{k:x[k] for k in ("repository","run_id","run_attempt","head","workflow","created_at","source_conclusion","control")})
    for repo in REPOS:
        try:
            found={}
            for label in ("success","failure"):
                response=client.get(repo,"/actions/runs?branch=main&status="+label+"&per_page=30")
                rows=response["workflow_runs"]
                need(isinstance(rows,list) and len(rows)<=30,"SCAN_BOUND")
                found[label]=[]
                for row in rows:
                    try:found[label].append(identity(repo,row,label,cutoff))
                    except (ValueError,TypeError,KeyError,AttributeError):continue
            for x in found["failure"]:
                if key(x) in seen or key(x) in debt:continue
                controls=[s for s in found["success"] if s["workflow"]==x["workflow"] and s["head"]!=x["head"]]
                if controls and len(debt)<LIMIT:
                    debt[key(x)]={**x,"control":min(controls,key=lambda s:(s["created_at"],s["run_id"]))}
            scans.append({"repository":repo,"success_hints":len(found["success"]),"failure_hints":len(found["failure"])})
        except (ValueError,TypeError,KeyError,OSError,AttributeError) as e:
            holds.append({"repository":repo,"error":type(e).__name__})
    need(len(debt)<=LIMIT,"DEBT_BOUND")
    pending=sorted(debt.values(),key=lambda x:(x["created_at"],key(x)))
    result={"schema":SCHEMA,"observed_at":datetime.now(timezone.utc).isoformat(),
            "queue":{"commit":pin,"blob":blob,"content_sha256":raw,"sha256":q["sha256"],
                     "candidate_groups":q["candidate_groups"],"candidate_tasks":q["candidate_tasks"],
                     "freshness":q["freshness"],"gradient_updates_new":q["gradient_updates_new"]},
            "pending":pending,"pending_count":len(pending),"scans":scans,"holds":holds,
            "capacity":LIMIT,"capacity_reached":len(pending)==LIMIT,
            "status":"HOLD_INTAKE_DELIVERY" if pending else "NO_PENDING_HINTS_IN_BOUNDED_SCAN",
            "next":"Existing intake must independently reread exact run and jobs; no automatic admission.",
            "scope":"SOURCE_HINTS_ONLY__NO_CAUSAL_OR_NEURAL_CREDIT",
            "authority":False,"training_admitted":False,"gradient_updates_new":0,
            "production_promotion":False}
    return {**result,"sha256":digest(result)}

def main():
    record=collect(PublicGitHub())
    OUT.parent.mkdir(parents=True,exist_ok=True)
    tmp=OUT.with_suffix(".tmp");tmp.write_bytes(encode(record));tmp.replace(OUT)
    print("PAGUME_LEARNING",json.dumps({k:record[k] for k in ("status","pending_count","holds","sha256")},sort_keys=True))

if __name__=="__main__":main()
