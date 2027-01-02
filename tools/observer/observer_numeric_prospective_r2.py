#!/usr/bin/env python3
"""OBSERVER R2: one prospective independent real stream, inherited exact R1 control."""
import argparse, collections, datetime as dt, hashlib, json, os, re, sys, time, urllib.parse, urllib.request
from pathlib import Path
from observer_numeric_recurrence_r1 import null_report, digest, encode, T, FULL
ROOT=Path(__file__).resolve().parents[2]
PROTOCOL=ROOT/"data/autonomy_loop/native_observer/JANUS_OBSERVER_NUMERIC_RECURRENCE_R2_PREREGISTRATION_20270102.json"
R1=Path(__file__).with_name("observer_numeric_recurrence_r1.py")
WORKFLOW=ROOT/".github/workflows/observer-numeric-prospective-r2.yml"
UA="JANUS-OBSERVER-R2/1.0 (https://github.com/Hawkar-usls/janus-meta-registry)"
DOMAIN=re.compile(r"^[a-z0-9-]+\.wikipedia\.org$")
COLS=["domain","revision_old","revision_new","length_old","length_new","revision_timestamp","source_meta_dt","event_sha256"]
def iso(s):return dt.datetime.fromisoformat(s.replace("Z","+00:00"))
def utc():return dt.datetime.now(dt.timezone.utc)
def sha(p):return digest(Path(p).read_bytes())
def dump(path,obj):
    b=encode(obj);Path(path).write_bytes(b);return digest(b)
def get(url,headers=None,timeout=25):
    req=urllib.request.Request(url,headers={"User-Agent":UA,**(headers or {})})
    with urllib.request.urlopen(req,timeout=timeout) as r:return json.load(r)
def gh(s):
    return get("https://api.github.com/repos/"+os.environ["GITHUB_REPOSITORY"]+"/"+s,
        {"Authorization":"Bearer "+os.environ["GH_TOKEN"],"Accept":"application/vnd.github+json"})
def runinfo():
    run=gh("actions/runs/"+os.environ["GITHUB_RUN_ID"])
    assert run["head_sha"]==os.environ["GITHUB_SHA"] and run["event"]=="push"
    assert str(run["id"])==os.environ["GITHUB_RUN_ID"]
    return run
def check_protocol():
    p=json.loads(PROTOCOL.read_bytes())
    assert p["source"]["url"]=="https://stream.wikimedia.org/v2/stream/recentchange"
    assert p["source"]["sample_size"]==1024 and p["source"]["block_size"]==64 and p["source"]["acquisition_seconds_max"]==360
    assert tuple(p["matching"]["target_integers"])==T and p["matching"]["whole_integer_secondary"]==FULL
    assert not any(p["authority"][k] for k in ("training_authorized","ocean_admission","promotion_allowed","survive_changed","maat_changed","schedule_changed","causal_claim"))
    return p
def bindings():
    return {"protocol_sha256":sha(PROTOCOL),"implementation_sha256":sha(__file__),"inherited_r1_sha256":sha(R1),"workflow_sha256":sha(WORKFLOW)}
def seal(out):
    p=check_protocol();r=runinfo()
    d={"schema":"janus.observer.r2.pre_source_seal.v1","run_id":r["id"],"run_created_at":r["created_at"],
       "head_sha":r["head_sha"],"run_attempt":r["run_attempt"],"bindings":bindings(),"source_observations":0}
    h=dump(out/"seal.json",d);print("OBSERVER_PRE_SOURCE_SEAL_SHA256="+h)
    print("OBSERVER_PRE_SOURCE_SEAL="+encode(d).decode().strip())
def seal_artifact(seal_path):
    s=json.loads(Path(seal_path).read_bytes());r=runinfo()
    assert s["head_sha"]==r["head_sha"] and s["run_id"]==r["id"] and s["run_created_at"]==r["created_at"]
    assert s["source_observations"]==0 and s["bindings"]==bindings()
    for _ in range(4):
        a=gh(f"actions/runs/{r['id']}/artifacts?name=observer-r2-presource-seal")["artifacts"]
        if len(a)==1:break
        time.sleep(2)
    assert len(a)==1 and not a[0]["expired"]
    a=a[0]
    assert iso(a["created_at"])>=iso(r["created_at"]) and a.get("digest","").startswith("sha256:")
    return {"id":a["id"],"created_at":a["created_at"],"digest":a["digest"],"seal_sha256":sha(seal_path),"run_created_at":r["created_at"],"head_sha":r["head_sha"],"run_id":r["id"]}
def parse_event(payload,cutoff,seen,rejections):
    try:
        e=json.loads(payload)
        if e.get("type")!="edit":rejections["not_edit"]+=1;return None
        domain=e.get("server_name","")
        if not isinstance(domain,str) or not DOMAIN.fullmatch(domain):rejections["not_wikipedia"]+=1;return None
        lengths=e.get("length",{}); rev=e.get("revision",{}); ts=e.get("timestamp")
        old,new,lo,ln=rev.get("old"),rev.get("new"),lengths.get("old"),lengths.get("new")
        if not (all(type(x) is int for x in (old,new,lo,ln,ts)) and min(old,new)>0 and min(lo,ln)>=0):
            rejections["missing_numeric_fields"]+=1;return None
        md=e.get("meta",{}).get("dt")
        if not isinstance(md,str):rejections["missing_meta_time"]+=1;return None
        a=dt.datetime.fromtimestamp(ts,dt.timezone.utc);b=iso(md)
        if not (a>cutoff and b>cutoff):rejections["not_after_seal"]+=1;return None
        future=utc()+dt.timedelta(seconds=60)
        if a>future or b>future:rejections["future_clock"]+=1;return None
        if (domain,new) in seen:rejections["duplicate_revision"]+=1;return None
        seen.add((domain,new))
        return [domain,old,new,lo,ln,ts,md,digest(payload)]
    except (ValueError,TypeError,AttributeError,OverflowError):rejections["malformed"]+=1;return None
def collect(seal_path,out):
    p=check_protocol();att=seal_artifact(seal_path);cutoff=iso(att["created_at"])
    started=utc();assert started>=cutoff
    deadline=time.monotonic()+360;rows=[];seen=set();reject=collections.Counter();err=None
    req=urllib.request.Request(p["source"]["url"],headers={"User-Agent":UA,"Accept":"text/event-stream","Accept-Encoding":"identity"})
    try:
        with urllib.request.urlopen(req,timeout=25) as stream:
            if "text/event-stream" not in stream.headers.get("Content-Type",""):raise RuntimeError("NOT_SSE")
            parts=[]
            while len(rows)<1024 and time.monotonic()<deadline:
                line=stream.readline()
                if not line:err="STREAM_EOF";break
                line=line.rstrip(b"\r\n")
                if line.startswith(b"data:"):parts.append(line[5:].lstrip(b" "))
                elif not line and parts:
                    row=parse_event(b"\n".join(parts),cutoff,seen,reject);parts=[]
                    if row is not None:rows.append(row)
    except Exception as exc:
        err=type(exc).__name__+": "+str(exc)[:240]
    d={"schema":"janus.observer.r2.real_edit_length_ledger.v1","columns":COLS,"server_seal":att,
       "started_utc":started.isoformat(),"ended_utc":utc().isoformat(),"accepted":len(rows),
       "rejected_counts":dict(reject),"source_error":err,"rows":rows,
       "privacy":"only revision IDs, language domain, numeric byte lengths, time, event payload SHA256; no author, title or comment retained"}
    h=dump(out/"ledger.json",d)
    print("OBSERVER_LEDGER_SHA256="+h);print("OBSERVER_COLLECTION="+json.dumps({k:v for k,v in d.items() if k!="rows"},sort_keys=True))
    for start in range(0,len(rows),64):print("OBSERVER_LEDGER_CHUNK="+json.dumps({"start":start,"rows":rows[start:start+64]},separators=(",",":")))
def verify(ledger_path,out):
    p=check_protocol();b=Path(ledger_path).read_bytes();d=json.loads(b);rows=d["rows"]
    assert d["columns"]==COLS and d["accepted"]==len(rows) and len(rows)<=1024
    assert d["server_seal"]["head_sha"]==os.environ["GITHUB_SHA"] and str(d["server_seal"]["run_id"])==os.environ["GITHUB_RUN_ID"]
    cutoff=iso(d["server_seal"]["created_at"])
    assert len({(r[0],r[2]) for r in rows})==len(rows)
    assert all(DOMAIN.fullmatch(r[0]) and dt.datetime.fromtimestamp(r[5],dt.timezone.utc)>cutoff and iso(r[6])>cutoff and all(type(r[i]) is int for i in (1,2,3,4,5)) and min(r[1:3])>0 and min(r[3:5])>=0 and re.fullmatch(r"[0-9a-f]{64}",r[7]) for r in rows)
    result={"schema":"janus.observer.numeric_recurrence.prospective_result.r2","status":"HOLD_INCOMPLETE_PROSPECTIVE_SAMPLE",
        "ledger_sha256":digest(b),"server_seal":d["server_seal"],"protocol":bindings(),"source":"https://stream.wikimedia.org/v2/stream/recentchange",
        "accepted":len(rows),"required":1024,"source_error":d["source_error"],"rejected_counts":d["rejected_counts"],
        "acquisition_start_utc":d["started_utc"],"acquisition_end_utc":d["ended_utc"],
        "first_source_revision_time":dt.datetime.fromtimestamp(rows[0][5],dt.timezone.utc).isoformat() if rows else None,
        "last_source_revision_time":dt.datetime.fromtimestamp(rows[-1][5],dt.timezone.utc).isoformat() if rows else None,
        "individual_value_counts":{str(n):sum(r[j]==n for r in rows for j in (3,4)) for n in (*T,FULL)},
        "source_verification":[],"authority":p["authority"],"claim_boundary":p["decision"]["inference_boundary"]}
    if len(rows)!=1024:
        h=dump(out/"result.json",result);print("OBSERVER_R2_RESULT_SHA256="+h);print("OBSERVER_R2_RESULT="+encode(result).decode().strip());return
    blocks=[]
    for start in range(0,1024,64):
        vals=sorted({r[j] for r in rows[start:start+64] for j in (3,4) if 100<=r[j]<=999})
        blocks.append({"path":f"block-{start//64+1:02}","lineage":f"block-{start//64+1:02}","integer":vals})
    report=null_report(blocks,"integer")
    target=set(T);direct=sum(target.issubset(set(x["integer"])) for x in blocks)
    assert direct==report["all_four_file_count"]
    mean=sum((300 in x["integer"])*sum(100<=n<=199 for n in x["integer"])*sum(200<=n<=299 for n in x["integer"])*sum(301<=n<=399 for n in x["integer"]) for x in blocks)/990000
    assert abs(mean-report["matched_reference"]["mean_all4_files"])<1e-10
    assert report["individual_file_counts"]=={str(n):sum(n in x["integer"] for x in blocks) for n in T}
    result["primary_report"]=report;result["arithmetic_recount"]="PASS";result["block_target_presence"]=[{"block":x["path"],"targets":sorted(target&set(x["integer"]))} for x in blocks]
    # Predeclared independent data retrieval: the first event of each fixed block.
    for i in range(0,1024,64):
        r=rows[i];domain,old,new,lo,ln,ts,_,_=r
        params=urllib.parse.urlencode({"action":"query","prop":"revisions","revids":f"{old}|{new}","rvprop":"ids|size|timestamp","format":"json","formatversion":"2","maxlag":"5"})
        record={"position":i,"domain":domain,"revision_old":old,"revision_new":new,"expected_sizes":[lo,ln],"status":"HOLD"}
        try:
            resp=get("https://"+domain+"/w/api.php?"+params)
            revs={x["revid"]:x for page in resp.get("query",{}).get("pages",[]) for x in page.get("revisions",[]) if "revid" in x}
            if old in revs and new in revs and "size" in revs[old] and "size" in revs[new] and "timestamp" in revs[new]:
                sizes=[revs[old]["size"],revs[new]["size"]];obs_ts=int(iso(revs[new]["timestamp"]).timestamp())
                record["observed_sizes"]=sizes;record["observed_revision_timestamp"]=obs_ts
                record["response_sha256"]=digest(encode(resp))
                record["status"]="PASS" if sizes==[lo,ln] and obs_ts==ts else "CONTRADICTION"
            else:record["error"]="REVISION_OR_FIELD_UNAVAILABLE"
        except Exception as exc:record["error"]=type(exc).__name__+": "+str(exc)[:160]
        result["source_verification"].append(record);time.sleep(.35)
    result["source_verified"]=sum(x["status"]=="PASS" for x in result["source_verification"])
    result["source_contradictions"]=sum(x["status"]=="CONTRADICTION" for x in result["source_verification"])
    result["sampling_integrity"]="PASS" if result["source_verified"]==16 else "HOLD"
    if result["source_verified"]!=16:result["status"]="HOLD_SOURCE_VERIFICATION"
    else:
        primary=report["matched_reference"]["tail_fraction"];sensitivity=report["sensitivity_fixed_101_and_300"]["tail_fraction"]
        result["status"]="NARROW_PROSPECTIVE_TRANSFER_ENRICHMENT" if direct>=2 and primary<=.01 and sensitivity<=.05 else "NO_SUPPORT_IN_NEW_STREAM"
    result["all_four_zero_or_sparse"]=direct<2
    h=dump(out/"result.json",result);print("OBSERVER_R2_RESULT_SHA256="+h);print("OBSERVER_R2_RESULT="+encode(result).decode().strip())
def main():
    ap=argparse.ArgumentParser();ap.add_argument("mode",choices=["seal","collect","verify"]);ap.add_argument("--output",required=True);ap.add_argument("--seal");ap.add_argument("--ledger");a=ap.parse_args()
    out=Path(a.output);out.mkdir(parents=True,exist_ok=True)
    if a.mode=="seal":seal(out)
    elif a.mode=="collect":collect(a.seal,out)
    else:verify(a.ledger,out)
if __name__=="__main__":main()
