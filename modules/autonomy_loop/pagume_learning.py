"""PAGUME: bounded read-only reconciliation of actual learning-source debt.
No dispatch, execution, data admission, model changes or authority.
"""
import json
from datetime import datetime, timezone
from pathlib import Path
import re
import time
import os
from urllib.error import HTTPError
from urllib.request import Request
from runtime import PublicGitHub, digest, encode, Hold, MAX_BYTES

QUEUE = "demiurge/conductor/state/LIVE_EXPERIENCE_INTAKE_R1/latest.json"
OUT = Path("data/autonomy_loop/PAGUME_LEARNING_LATEST.json")
MANIFEST = "organism/JANUS_ORGANISM_v1.json"
ARCHIVE = Path("data/autonomy_loop/pagume_source_archive")
CONTROL_ARCHIVE = Path("data/autonomy_loop/pagume_control_archive")
QUEUE_CAP = 512  # verified upstream capacity; not the transport window
AUDIT = Path("data/autonomy_loop/audits/JANUS-HARBINGER-ARCUS-G2-SOURCE-DISCOVERY-2026-12-15.json")
WINDOW = 128  # transport window only; no global discovered-source count cap
MAX_READS = 12  # each existing observer pass, not lifetime coverage
MAX_SCAN_SECONDS = 90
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

def normalize_hint(source):
    """Legacy audit controls inherit only missing repository scope as a hint.
    Keep original archive bytes; the consumer must re-read run and jobs.
    Explicit contradictory scope is never rewritten.
    """
    need(isinstance(source,dict),"HINT_SCHEMA")
    control=source.get("control")
    if control is None:return source
    need(isinstance(control,dict),"CONTROL_SCHEMA")
    repo=source.get("repository")
    need(isinstance(repo,str) and re.fullmatch(r"Hawkar-usls/[A-Za-z0-9_.-]{1,100}",repo),"HINT_REPO")
    need(control.get("repository",repo)==repo and control.get("workflow")==source.get("workflow"),"CONTROL_SCOPE")
    return {**source,"control":{**control,"repository":repo}}

def http_hold(exc):
    """Record status without retaining response body, token or arbitrary headers."""
    remaining=exc.headers.get("X-RateLimit-Remaining","") if exc.headers else ""
    retry=exc.headers.get("Retry-After","") if exc.headers else ""
    return {"error":"HTTPError","http_status":exc.code,
            "rate_remaining":int(remaining) if remaining.isdigit() else None,
            "retry_after_seconds":int(retry) if retry.isdigit() else None,
            "stop_pass":exc.code in (401,403,429)}

def members(client):
    pin=client.pin("Janus","main")
    m,raw,blob=client.file("Janus",pin,MANIFEST)
    need(m.get("schema")=="janus.organism.v1" and m.get("canonical_repository")=="Hawkar-usls/Janus","MANIFEST_BIND")
    rows=m["members"]
    need(isinstance(rows,dict) and 1<=len(rows)<=100,"MANIFEST_SIZE")
    # Public canonical members only; no private locator, discovery outside owner,
    # arbitrary URLs, writes, credentials changes or workflow dispatch.
    names=set()
    for row in rows.values():
        if not isinstance(row,dict) or row.get("class")=="PRIVATE_GATED":continue
        name=row.get("repo")
        if isinstance(name,str) and re.fullmatch(r"Hawkar-usls/[A-Za-z0-9_.-]{1,100}",name):
            names.add(name.split("/",1)[1])
    need(bool(names),"EMPTY_MEMBERS")
    return sorted(names),{"commit":pin,"blob":blob,"content_sha256":raw}

def scan(client, repo, admitted, label, page):
    need(repo in admitted and label in ("success","failure") and type(page) is int and 1<=page<=1000,"SCAN_SCOPE")
    path="/actions/runs?branch=main&status="+label+"&per_page=30&page="+str(page)
    # Same public API transport and no extra credential scope. Public reads
    # only, for manifest-admitted repositories; no redirects.
    headers={"Accept":"application/vnd.github+json","User-Agent":"JANUS-PAGUME/3"}
    # Use the same already supplied GitHub token as the existing observer.
    # Never rotate credentials, retry with anonymous access or evade rate limits.
    token=os.environ.get("GH_TOKEN","")
    if token:headers["Authorization"]="Bearer "+token
    request=Request("https://api.github.com/repos/Hawkar-usls/"+repo+path,headers=headers)
    with client.opener.open(request,timeout=15) as response:
        raw=response.read(MAX_BYTES+1)
    need(0<len(raw)<=MAX_BYTES,"SCAN_SIZE")
    obj=json.loads(raw)
    need(isinstance(obj,dict) and isinstance(obj.get("workflow_runs"),list)
         and len(obj["workflow_runs"])<=30,"SCAN_BOUND")
    return obj["workflow_runs"]

def archive_hint(x):
    # Each immutable source hint is its own bounded record; no silent eviction.
    ident=key(x)
    path=ARCHIVE/(digest(ident)+".json")
    ARCHIVE.mkdir(parents=True,exist_ok=True)
    if path.exists():
        old=json.loads(path.read_bytes())
        need(old.get("sha256")==digest({k:v for k,v in old.items() if k!="sha256"})
             and key(old["hint"])==ident,"ARCHIVE_BIND")
        need(all(old["hint"].get(k)==x.get(k) for k in ("repository","run_id","run_attempt","head","workflow","created_at","source_conclusion")),"HINT_CONFLICT")
        return old["hint"]
    obj={"schema":"janus.pagume.source_hint.v1","hint":x,"authority":False}
    with path.open("x",encoding="utf-8") as f:f.write(encode({**obj,"sha256":digest(obj)}).decode("utf-8"))
    return x

def queue_roots(q):
    """Follow the upstream bounded capacity contract, not a stale magic cap."""
    roots=q["roots"]
    cap=q.get("candidate_capacity",256)
    need(type(cap) is int and 256<=cap<=QUEUE_CAP and isinstance(roots,list)
         and q["candidate_groups"]==len(roots)<=cap,"QUEUE_BOUND")
    if "capacity_remaining" in q:
        need(q["capacity_remaining"]==cap-len(roots),"QUEUE_CAPACITY_BIND")
    return roots,cap

def control_matches(hint,control,cutoff):
    """A control is still only a discovery hint, never a verified class label."""
    try:
        if not isinstance(control,dict):return False
        return (control["repository"]==hint["repository"] and control["workflow"]==hint["workflow"]
                and control["source_conclusion"]=="success" and control["run_attempt"]==1
                and type(control["run_id"]) is int and control["run_id"]>0
                and control["run_id"]!=hint["run_id"] and control["head"]!=hint["head"]
                and re.fullmatch(r"[0-9a-f]{40}",control["head"]) is not None
                and instant(control["created_at"])>cutoff and instant(hint["created_at"])>cutoff)
    except (ValueError,TypeError,KeyError,AttributeError):
        return False

def reconcile_control(hint,controls,cutoff):
    """Refresh absent/stale controls without changing immutable failure bytes."""
    original=normalize_hint(hint)
    eligible=[v for v in [original.get("control"),*controls] if control_matches(original,v,cutoff)]
    best=min(eligible,key=lambda v:(v["created_at"],v["run_id"])) if eligible else None
    return {**original,"control":best}

def control_record(hint,cutoff):
    control=hint.get("control")
    if not control_matches(hint,control,cutoff):return
    failure={k:hint[k] for k in ("repository","run_id","run_attempt","head","workflow","created_at","source_conclusion")}
    obj={"schema":"janus.pagume.control_hint.v1","failure":failure,"control":control,"authority":False}
    obj={**obj,"sha256":digest(obj)}
    path=CONTROL_ARCHIVE/(digest([key(failure),key(control)])+".json")
    CONTROL_ARCHIVE.mkdir(parents=True,exist_ok=True)
    if path.exists():
        need(json.loads(path.read_bytes())==obj,"CONTROL_ARCHIVE_CONFLICT")
    else:
        with path.open("x",encoding="utf-8") as f:f.write(encode(obj).decode("utf-8"))

def archived_controls(debt,cutoff):
    """Replay late control overlays; a historical null remains immutable."""
    for path in sorted(CONTROL_ARCHIVE.glob("*.json")):
        need(not path.is_symlink() and 0<path.stat().st_size<=32768,"CONTROL_ARCHIVE_SIZE")
        obj=json.loads(path.read_bytes())
        need(obj.get("schema")=="janus.pagume.control_hint.v1" and obj.get("authority") is False
             and obj.get("sha256")==digest({k:v for k,v in obj.items() if k!="sha256"}),"CONTROL_ARCHIVE_SEAL")
        failure=obj["failure"]
        k=key(failure)
        if k in debt:
            need(all(debt[k][f]==failure[f] for f in ("repository","run_id","run_attempt","head","workflow","created_at","source_conclusion")),"CONTROL_FAILURE_BIND")
            debt[k]=reconcile_control(debt[k],[obj["control"]],cutoff)

def collect(client):
    pin=client.pin("Janus-Demiurge","main")
    q,raw,blob=client.file("Janus-Demiurge",pin,QUEUE)
    need(q.get("schema")=="janus.live_experience.intake.r1"
         and q.get("sha256")==digest({k:v for k,v in q.items() if k!="sha256"})
         and q.get("authority") is False and q.get("training_admitted") is False,"QUEUE_BIND")
    roots,capacity=queue_roots(q)
    seen={x["repository"]+":"+str(x["run"]) for x in roots}
    cutoff=instant(q["freshness"]["cutoff"])
    debt={};holds=[];scans=[];prior={}
    admitted,manifest=members(client)
    cursor={}
    started=time.monotonic();reads=0
    if OUT.exists():
        prior=json.loads(OUT.read_bytes())
        need(prior.get("schema")==SCHEMA and prior.get("sha256")==digest({k:v for k,v in prior.items() if k!="sha256"}),"PRIOR_BIND")
        need(isinstance(prior["pending"],list) and len(prior["pending"])<=WINDOW,"PRIOR_BOUND")
        cursor=prior.get("scan_cursor",{})
        for x in prior["pending"]:
            archive_hint(x)
            control_record(normalize_hint(x),cutoff)
    # A newly published learning generation starts its own source epoch.
    epoch_changed=prior.get("queue",{}).get("freshness",{}).get("cutoff")!=q["freshness"]["cutoff"]
    if epoch_changed:cursor={}
    # Seed the already reviewed historical discovery, as hints only.
    if AUDIT.exists():
        a=json.loads(AUDIT.read_bytes())
        need(a.get("authority") is False and len(a["sources"])<=16,"AUDIT_BOUND")
        for x in a["sources"]:
            if key(x) not in seen and instant(x["created_at"])>cutoff:
                archive_hint({k:x[k] for k in ("repository","run_id","run_attempt","head","workflow","created_at","source_conclusion","control")})
    for path in sorted(ARCHIVE.glob("*.json")):
        need(not path.is_symlink() and 0<path.stat().st_size<=32768,"ARCHIVE_SIZE")
        record=json.loads(path.read_bytes())
        need(record.get("schema")=="janus.pagume.source_hint.v1" and record.get("authority") is False
             and record.get("sha256")==digest({k:v for k,v in record.items() if k!="sha256"}),"ARCHIVE_SEAL")
        x=normalize_hint(record["hint"])
        if key(x) not in seen and instant(x["created_at"])>cutoff:
            debt[key(x)]=reconcile_control(x,[],cutoff)
    archived_controls(debt,cutoff)
    # Fair oldest-first rotation. More uncovered source families raises scan
    # breadth; accumulated undelivered debt reduces new collection pressure.
    n=prior.get("cycle",0)+1
    need(type(n) is int and n>0,"SCAN_CYCLE")
    budget=12 if len(debt)<16 else 8 if len(debt)<64 else 4
    ranked=sorted(admitted,key=lambda r:(cursor.get(r,{}).get("last_cycle",0),r!="Janus-Demiurge",r))
    # Failed attempts are not coverage. Preserve successful scans explicitly.
    covered=set(prior.get("successfully_scanned_repositories",[]))
    if "successfully_scanned_repositories" not in prior:
        covered.update(x["repository"] for x in prior.get("scans",[]))
        # R2 cycle 1 successful sources were not retained in cycle 2 scans;
        # do not infer success from the cursor alone.
    epoch_covered=set() if epoch_changed else set(prior.get("epoch_successfully_scanned",[]))
    stop_reason=None
    # Every selected organ receives a fresh page; alternate deeper pages
    # across successive visits, to cover old eligible events as well.
    for repo in ranked:
        if reads+2>min(budget,MAX_READS) or time.monotonic()-started>=MAX_SCAN_SECONDS:break
        state=cursor.get(repo,{})
        page=state.get("next_page",2)
        need(type(page) is int and 2<=page<=1000,"SCAN_CURSOR")
        cursor[repo]={"last_cycle":n,"next_page":page}
        try:
            found={"success":[],"failure":[]};deep=False;raw_counts=[]
            for label in ("success","failure"):
                reads+=1;rows=scan(client,repo,admitted,label,1)
                raw_counts.append(len(rows))
                for row in rows:
                    try:found[label].append(identity(repo,row,label,cutoff))
                    except (ValueError,TypeError,KeyError,AttributeError):continue
            if set(admitted)<=epoch_covered and reads+2<=min(budget,MAX_READS) and time.monotonic()-started<MAX_SCAN_SECONDS:
                deep=True;exhausted=True
                for label in ("success","failure"):
                    reads+=1;rows=scan(client,repo,admitted,label,page)
                    eligible=[]
                    for row in rows:
                        try:eligible.append(identity(repo,row,label,cutoff))
                        except (ValueError,TypeError,KeyError,AttributeError):continue
                    found[label].extend(eligible)
                    if len(rows)==30 and eligible:exhausted=False
                cursor[repo]["next_page"]=2 if exhausted or page==1000 else page+1
            # Keep failures even without an observed comparable control:
            # absence of a control is a pending state, never a training label.
            for x in found["failure"]:
                if key(x) in seen:continue
                if key(x) not in debt:
                    hint=reconcile_control({**x,"control":None},found["success"],cutoff)
                    debt[key(x)]=reconcile_control(archive_hint(hint),found["success"],cutoff)
            # Late successes can close an older failure hint even if it is
            # no longer in the current failure page. Publish only exact
            # distinct-head, same-workflow, post-cutoff control hints.
            for k,hint in tuple(debt.items()):
                if hint["repository"]!="Hawkar-usls/"+repo:continue
                updated=reconcile_control(hint,found["success"],cutoff)
                if updated.get("control") is not None:
                    control_record(updated,cutoff)
                debt[k]=updated
            scans.append({"repository":repo,"success_hints":len(found["success"]),"failure_hints":len(found["failure"]),"deep_page":page if deep else None})
            covered.add(repo)
            epoch_covered.add(repo)
        except HTTPError as exc:
            detail=http_hold(exc)
            holds.append({"repository":repo,**detail})
            if detail["stop_pass"]:
                stop_reason="HTTP_"+str(exc.code)
                break
        except (ValueError,TypeError,KeyError,OSError,AttributeError) as e:
            holds.append({"repository":repo,"error":type(e).__name__})
    pending_all=sorted(debt.values(),key=lambda x:(x.get("control") is None,x["created_at"],key(x)))
    pending=pending_all[:WINDOW]
    result={"schema":SCHEMA,"observed_at":datetime.now(timezone.utc).isoformat(),
            "queue":{"commit":pin,"blob":blob,"content_sha256":raw,"sha256":q["sha256"],
                     "candidate_groups":q["candidate_groups"],"candidate_tasks":q["candidate_tasks"],
                     "candidate_capacity":capacity,
                     "freshness":q["freshness"],"gradient_updates_new":q["gradient_updates_new"]},
            "pending":pending,"pending_count":len(pending_all),"transport_window":WINDOW,
            "remaining_outside_window":len(pending_all)-len(pending),"scans":scans,"holds":holds,
            "manifest":manifest,"admitted_repositories":admitted,"cycle":n,"scan_cursor":cursor,
            "read_budget":budget,"reads_used":reads,"scope_limit":"BOUNDED_PASS__NO_FIXED_LIFETIME_SOURCE_COUNT",
            "successfully_scanned_repositories":sorted(covered.intersection(admitted)),
            "scan_stop_reason":stop_reason,"legacy_control_scope_normalized":True,
            "epoch_successfully_scanned":sorted(epoch_covered.intersection(admitted)),
            "epoch_reset":epoch_changed,"control_overlays":sum(x["control"] is not None for x in pending_all),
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
