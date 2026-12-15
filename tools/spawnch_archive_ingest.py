"""Bounded public stress evidence ingestion, immutable per run/attempt.
Read only registered SPAWNCH and native-world workflows. Never execute their logs.
No remote writes; optional persistence is limited to the local archive branch."""
import argparse,base64,hashlib,json,pathlib,re,subprocess,sys
SOURCES={
 "Hawkar-usls/Demi_Head":("spawnch-r1.yml","spawnch-pulse-r11.yml","spawnch-elastic-r12.yml","spawnch-elastic-memory-r13.yml","spawnch-adaptive-endurance-r14.yml","spawnch-rubicon-adaptation-r15.yml","spawnch-continuous-r16.yml","spawnch-homeostasis-r17.yml"),
 "Hawkar-usls/Janus-Demiurge":("native-world-capacity-r18.yml","spawnch-total-organ-r18.yml",),
 "Hawkar-usls/Janus_Genesis":("spawnch-agent-evolution-r19.yml","spawnch-free-civilization-r1.yml"),
}
DEST="Hawkar-usls/janus-meta-registry"
STATE="janus/spawnch-stress-ledger"
START_ID=48286984136
LIMIT=12
MARKER=re.compile(r"\b(NATIVE_WORLD_(?:TIER|CAPACITY|STOP)|SPAWNCH_(?:TIER|RESULT|PULSE|PULSE_RESULT|FREE_CIV_R1_RESULT|R1[2-9]_(?:RESULT|DECISION|PULSE|ARM|CYCLE|MEMORY|ORGANS|FORECAST|SUMMARY|WORLD|MODULES|AGENT_SAMPLE)))\s+(\{.*\}|\[.*\])\s*$")
def gh(args,timeout=40):
    return subprocess.run(["gh",*args],check=True,capture_output=True,text=True,timeout=timeout).stdout
def api(path):
    return json.loads(gh(["api",path]))
def canonical(x):
    return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def extract(log):
    rows=[]
    for line in log.splitlines():
        match=MARKER.search(line)
        if not match:continue
        try:
            data=json.loads(match[2])
            # Only explicitly named public research telemetry; no arbitrary log lines.
            if len(canonical(data))>100000:continue
            rows.append({"marker":match[1],"data":data})
        except (ValueError,TypeError):continue
    return rows
def path_for(repo,run,attempt):
    if repo not in SOURCES or type(run) is not int or run<=0 or type(attempt) is not int or attempt<=0:raise ValueError("source")
    return f"registry/spawnch/runs/{run:014d}-{attempt:03d}-{repo.split('/')[1]}.json"
def collect():
    head=api(f"repos/{DEST}/git/ref/heads/{STATE}")["object"]["sha"]
    tree=api(f"repos/{DEST}/git/trees/{head}?recursive=1")
    if tree["truncated"]:raise ValueError("archive tree truncated")
    existing={x["path"] for x in tree["tree"]}
    pending=[];unknown=[]
    for repo,names in SOURCES.items():
        try:
            pages=json.loads(gh(["api","--paginate","--slurp",f"repos/{repo}/actions/workflows?per_page=100"]))
            ws={w["path"].split("/")[-1]:w["id"] for page in pages for w in page["workflows"]}
        except Exception:
            unknown.append({"repo":repo,"status":"WORKFLOW_INVENTORY_UNKNOWN"});continue
        for name in names:
            if name not in ws:
                unknown.append({"repo":repo,"workflow":name,"status":"NOT_REGISTERED"});continue
            try:
                # Include all completed runs within the current 30-day evidence window.
                # Catch up oldest first; refuse silent truncation above GitHub search cap.
                from datetime import datetime,timezone,timedelta
                since=(datetime.now(timezone.utc)-timedelta(days=30)).strftime("%Y-%m-%d")
                pages=json.loads(gh(["api","--paginate","--slurp",f"repos/{repo}/actions/workflows/{ws[name]}/runs?status=completed&created=%3E%3D{since}&per_page=100"],60))
                runs=[r for page in pages for r in page["workflow_runs"]]
                if len(runs)!=pages[0]["total_count"]:raise ValueError("incomplete listing")
                for r in runs:
                    if r["id"]<START_ID or (r["id"]==START_ID and r["run_attempt"]==1):continue
                    path=path_for(repo,r["id"],r["run_attempt"])
                    if path not in existing:pending.append((r["id"],r["run_attempt"],repo,name,path,r))
            except Exception:
                unknown.append({"repo":repo,"workflow":name,"status":"RUN_LIST_UNKNOWN"})
    pending.sort(key=lambda x:(x[0],x[1],x[2]))
    entries=[]
    for run,attempt,repo,name,path,r in pending[:LIMIT]:
        try:
            records=extract(gh(["run","view",str(run),"--repo",repo,"--attempt",str(attempt),"--log"],60))
        except Exception:
            unknown.append({"repo":repo,"run_id":run,"attempt":attempt,"status":"LOG_UNAVAILABLE_RETRY"});continue
        body={"schema":"janus.spawnch.stress.run.v1","repository":repo,"workflow":name,"run_id":run,
              "attempt":attempt,"event":r["event"],"head_sha":r["head_sha"],"conclusion":r["conclusion"],
              "source_url":f"https://github.com/{repo}/actions/runs/{run}","records":records,
              "evidence_status":"STRUCTURED_LOG" if records else "NO_STRUCTURED_RECORDS",
              "production_admission":"HOLD","p_vs_np":"OPEN"}
        body["receipt_sha256"]=hashlib.sha256(canonical(body)).hexdigest()
        entries.append({"path":path,"record":body})
    return {"schema":"janus.spawnch.archive.batch.v1","entries":entries,"unknown":unknown,"pending_count":len(pending),"bounded_limit":LIMIT}
def persist(batch):
    if batch["schema"]!="janus.spawnch.archive.batch.v1" or len(batch["entries"])>LIMIT:raise ValueError("batch")
    for e in batch["entries"]:
        r=e["record"];path=path_for(r["repository"],r["run_id"],r["attempt"])
        if path!=e["path"] or r["workflow"] not in SOURCES[r["repository"]]:raise ValueError("route")
        if r["receipt_sha256"]!=hashlib.sha256(canonical({k:v for k,v in r.items() if k!="receipt_sha256"})).hexdigest():raise ValueError("digest")
        # Create-only: no SHA, no overwrite. Concurrent creation fails closed.
        payload={"branch":STATE,"message":f"SPAWNCH archive run {r['run_id']} attempt {r['attempt']}","content":base64.b64encode(canonical(r)).decode()}
        subprocess.run(["gh","api","--method","PUT",f"repos/{DEST}/contents/{path}","--input","-"],input=json.dumps(payload),text=True,capture_output=True,check=True,timeout=40)
def main():
    a=argparse.ArgumentParser();a.add_argument("mode",choices=["collect","persist"]);a.add_argument("file",type=pathlib.Path);p=a.parse_args()
    if p.mode=="collect":
        b=collect();p.file.write_bytes(canonical(b));print("SPAWNCH_ARCHIVE_BATCH",json.dumps({k:v for k,v in b.items() if k!="entries"}),flush=True)
    else:persist(json.loads(p.file.read_bytes()))
if __name__=="__main__":main()
