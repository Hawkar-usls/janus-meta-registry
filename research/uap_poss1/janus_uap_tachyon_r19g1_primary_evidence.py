"""Primary-data acquisition and recurring native scout. No automatic physical admission."""
import csv,hashlib,importlib.util,json,os,pathlib,re,shutil,subprocess,sys,urllib.parse
import requests
R=pathlib.Path(__file__).resolve().parents[2];U=R/"registry/uap";O=U/"r19g1-primary-evidence";P=U/"JANUS-UAP-TACHYON-R1.9G.1-PRIMARY-EVIDENCE-CONTRACT-2026-12-01-v1.0.json"
p=json.loads(P.read_text());lapis=pathlib.Path(sys.argv[1]).resolve();topa=pathlib.Path(sys.argv[2]).resolve()
def require(ok,msg):
    if not ok:raise RuntimeError(msg)
def canon(z):return json.dumps(z,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()
def sha(z):return hashlib.sha256(z).hexdigest()
def write(f,z):f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(canon(z)+b"\n")
def git(r,*a):return subprocess.check_output(["git","-C",str(r),*a],text=True).strip()
for r,commit,path,blob in [(lapis,p["pins"]["lapis"],"tools/universal_beetle.py",p["pins"]["beetle_blob"]),(topa,p["pins"]["topa"],"integrations/janus-distributed-ai-swarm/topa_epistemic_router.py",p["pins"]["topa_blob"])]:
    require(git(r,"rev-parse","HEAD")==commit and git(r,"hash-object",path)==blob,"PIN")
sys.path.insert(0,str(lapis/"tools"))
import universal_beetle as beetle
import beetle_shard_store as shards
s=importlib.util.spec_from_file_location("topa",topa/"integrations/janus-distributed-ai-swarm/topa_epistemic_router.py");m=importlib.util.module_from_spec(s);s.loader.exec_module(m);m.self_test();router=m.TOPAEpistemicRouter()
O.mkdir(exist_ok=True);state_dir=O/"state"
if not state_dir.exists():shutil.copytree(U/"r19g0-beetle-topa/isolated-state",state_dir)
state=beetle.State(state_dir)
rules={
"FIELD_INSTABILITY":r"tachyonic instabilit|tachyon.free|tachyon condensation|tachyonic mass",
"TACHYON_PARTICLE":r"tachyon particle|tachyonic particle|superluminal particle|faster.than.light particle",
"PHASE_GROUP_VELOCITY":r"phase velocity|group velocity|anomalous dispersion|fast light|slow light",
"FTL_INFORMATION":r"superluminal (?:information|signal|communication)|faster.than.light (?:information|signal|communication)|signal front|front velocity",
"RETROCAUSAL_EXPERIMENT":r"retrocausal.{0,60}(?:experiment|test|measurement)|(?:experiment|test|measurement).{0,60}retrocausal|delayed.choice|causal inequality",
"INSTRUMENTAL_CONTROL":r"clock synchron|time transfer|radar calibration|instrumental.{0,30}(?:error|calibration)|systematic error",
"UAP_PRIMARY":r"unidentified (?:anomalous|aerial) phenomena|galileo project|pursue.{0,30}video|military infrared video",
"RADIO_OBSERVATION":r"fast radio burst|frb\s*20\d+|chime/frb"}
def classify(row):
    t=(row.get("title","")+" "+row.get("summary","")).lower()
    tags=[k for k,v in rules.items() if re.search(v,t)]
    # A keyword match is a routing label, never a proof of an experiment.
    return tags or ["CONTEXT_ONLY"]
for text,expected in [("tachyonic instability in a scalar field","FIELD_INSTABILITY"),("hypothetical superluminal particle","TACHYON_PARTICLE"),("anomalous dispersion and group velocity","PHASE_GROUP_VELOCITY"),("superluminal information transfer","FTL_INFORMATION"),("retrocausal experiment with delayed choice","RETROCAUSAL_EXPERIMENT"),("philosophy of time","CONTEXT_ONLY")]:
    require(expected in classify({"title":text}),"TRIAGE_CONTROL")
base=json.loads((lapis/"data/beetle/directions.json").read_text())
lanes=[
("FORWARD",["unidentified anomalous phenomena","Galileo Project","infrared video","radar"],'all:"unidentified anomalous phenomena" OR all:"Galileo Project"','"Galileo Project" OR "unidentified anomalous phenomena"'),
("REVERSE",["fast radio burst","FRB","VLBI","outrigger","simultaneous"],'all:"fast radio burst" AND (all:"simultaneous" OR all:"VLBI" OR all:"outrigger")','"fast radio burst" AND ("simultaneous" OR "VLBI")'),
("COUNTEREVIDENCE",["clock synchronization","time transfer","group velocity","calibration"],'all:"time transfer" OR all:"clock synchronization" OR all:"group velocity"','"time transfer" OR "clock synchronization"'),
("CONTROL",["tachyon particle","tachyonic particle","superluminal signal","front velocity","retrocausal","delayed choice","signal velocity"],'all:"tachyon particle" OR all:"superluminal signal" OR all:"front velocity" OR all:"retrocausality"','"superluminal signal" OR "tachyon particle" OR "retrocausality"')]
before={r["candidate_id"] for r in map(json.loads,shards.iter_lines(state.root,"candidates"))}
# R2: global bounded transport, persisted source cooldown and native candidate intake.
from beetle_r2_homeostasis import Scout, aliases, LIMITS
require((O/"latest.json").exists(),"PREVIOUS_ACQUISITION_REQUIRED")
health_path=O/"source-health-r2.json"
health=json.loads(health_path.read_text()) if health_path.exists() else {}
known=set()
for old in map(json.loads,shards.iter_lines(state.root,"candidates")):known.update(aliases(old))
directions=[{"id":"uap_tachyon::"+lens,"title":lens,"keywords":kw,"priority_keywords":kw[:2],"min_score":1,"aq":aq,"zq":zq} for lens,kw,aq,zq in lanes]
native_budget=beetle.Budget(max_requests=LIMITS["requests"],max_new_items=LIMITS["items"],max_metadata_bytes=LIMITS["bytes"])
with requests.Session() as metadata_session:
    metadata_session.headers["User-Agent"]="JANUS research metadata scout/2.0"
    scout=Scout(metadata_session,health,known,lambda direction,item:beetle.record_candidate(state,native_budget,direction,item))
    summary=scout.run(directions)
    for lens,outcome in summary.items():state.receipt("R2_SOURCE_COVERAGE",{"lane":lens,**outcome})
    state.save()
    write(health_path,health)
    write(O/"r2-homeostasis-receipt.json",{"schema":"janus.beetle.homeostasis.r2","usage":scout.used,"limits":LIMITS,"source_health":health,"coverage":summary,"physical_admission":False})
rows=list(map(json.loads,shards.iter_lines(state.root,"candidates")));require(len(rows)==len({r["candidate_id"] for r in rows}) and before<={r["candidate_id"] for r in rows},"LEDGER_LOSS")
def identity(r):
    u=urllib.parse.urlparse(r["url"]);path=u.path.rstrip("/")
    if "arxiv.org" in (u.hostname or ""):return "arxiv:"+re.sub(r"v\d+$","",path.split("/abs/")[-1])
    if "zenodo.org" in (u.hostname or ""):return "zenodo:"+path.split("/")[-1]
    return u.scheme+"://"+str(u.hostname)+path
groups={}
for r in rows:
    key=identity(r);g=groups.setdefault(key,{"source_identity":key,"versions":[]})
    tags=classify(r)
    e={"claim_id":r["candidate_id"],"origin_agent_id":"UNIVERSAL_BEETLE","claim_text":"Investigate source; triage only","raw_claim_text":r["title"],"claim_kind":"HYPOTHESIS","evidence_class":"HYPOTHESIS_ONLY","status":"HYPOTHESIS_ONLY","source_pointers":[r["url"]],"provenance_channel":"MODEL_INFERENCE","alternative_hypotheses":["ordinary process","instrument error","insufficient data"],"falsification_tests":["Acquire measurements and calibrated independent controls"]}
    a=router.assess(e);require(a["admissible"] and not a["world_truth_implied"],"TOPA")
    g["versions"].append({"id":r["candidate_id"],"url":r["url"],"title":r["title"],"labels":tags,"candidate_sha256":sha(canon(r)),"assessment":a})
write(O/"candidate-registry.json",list(groups.values()))
# Acquisition is explicit and bounded. Never run downloaded code or extract archives.
raw=pathlib.Path("/tmp/r19g1-raw");raw.mkdir(exist_ok=True);remaining=p["max_total_download_bytes"]
session=requests.Session();session.headers["User-Agent"]="JANUS research reproducibility scout/1.0"
def get(url,limit):
    global remaining
    require(urllib.parse.urlparse(url).scheme=="https" and urllib.parse.urlparse(url).hostname=="zenodo.org","SOURCE")
    with session.get(url,timeout=(10,45),stream=True,allow_redirects=False) as r:
        r.raise_for_status();require(r.status_code==200,"HTTP_REDIRECT")
        buf=bytearray()
        for chunk in r.iter_content(65536):
            remaining-=len(chunk)
            require(len(buf)+len(chunk)<=limit and remaining>=0,"BYTE_LIMIT")
            buf.extend(chunk)
        return bytes(buf)
previous=json.loads((O/"latest.json").read_text()) if (O/"latest.json").exists() else None
receipts=previous["acquisition"] if previous else []
for target in ([] if previous else p["sources"]):
    t={"target":target["id"],"route":target["route"],"scope":target["scope"],"records":[],"physical_admission":False}
    for rid in target["records"]:
        rec={"record":rid,"files":[]}
        try:
            meta=get("https://zenodo.org/api/records/"+str(rid),2000000);j=json.loads(meta);rec["metadata_sha256"]=sha(meta);rec["title"]=j.get("metadata",{}).get("title");rec["doi"]=j.get("doi")
            require(str(j.get("id"))==str(rid),"RECORD_ID")
            fs=j.get("files",[]);rec["inventory"]=[{"name":f.get("key"),"size":f.get("size"),"checksum":f.get("checksum")} for f in fs]
            def select(f):
                n=f["key"].lower()
                if target["id"]=="PR135":return n=="sha256sums" or n.endswith(".csv") or n=="dod_111985782.mp4" or (n.startswith("flyer") and n.endswith(".mp4"))
                return n.endswith((".fits",".fit",".fil",".h5",".hdf5",".npz",".npy",".csv",".txt",".dat",".ar",".pfd",".zip",".gz"))
            chosen=sorted([f for f in fs if select(f)],key=lambda f:(f["key"].lower()!="sha256sums",not f["key"].lower().endswith(".csv"),f.get("size",0)))
            manifests={}
            for f in chosen:
                n=f["key"];size=int(f["size"]);entry={"name":n,"declared_size":size,"checksum":f.get("checksum")}
                try:
                    require(pathlib.Path(n).name==n and n not in (".",".."),"NAME")
                    if size>p["max_file_bytes"] or size>remaining:raise RuntimeError("BUDGET_HOLD")
                    # Canonical version-specific file URL, not links supplied by a document.
                    url="https://zenodo.org/records/"+str(rid)+"/files/"+urllib.parse.quote(n,safe="")
                    b=get(url,min(size,p["max_file_bytes"]));require(len(b)==size,"SIZE")
                    expected=f.get("checksum","");require(expected.startswith("md5:") and hashlib.md5(b).hexdigest()==expected[4:],"PUBLISHER_MD5")
                    digest=sha(b)
                    if n.lower()=="sha256sums":
                        for line in b.decode().splitlines():
                            match=re.match(r"^([a-fA-F0-9]{64})\s+[* ]?(.+)$",line)
                            if match:manifests[pathlib.Path(match[2]).name]=match[1].lower()
                    if n in manifests:require(digest==manifests[n],"PUBLISHER_SHA256")
                    dest=raw/str(rid)/n;dest.parent.mkdir(exist_ok=True);dest.write_bytes(b)
                    entry.update(status="ACQUIRED_CHECKSUM_MATCH",sha256=digest,publisher_sha256_match=n in manifests)
                    if n.lower().endswith(".csv") and len(b)<=2000000:
                        q=O/"verified-tables"/str(rid)/n;q.parent.mkdir(parents=True,exist_ok=True);q.write_bytes(b)
                    if n.lower().endswith(".csv"):
                        reader=csv.reader(b.decode("utf-8-sig",errors="replace").splitlines());header=next(reader,[]);entry["csv"]={"columns":header,"rows":sum(1 for _ in reader)}
                except Exception as ex:entry.update(status="HOLD",error=str(ex))
                rec["files"].append(entry)
            rec["status"]="INVENTORY_ACQUIRED"
        except Exception as ex:rec.update(status="HOLD",error=str(ex))
        t["records"].append(rec)
    receipts.append(t)
# Routing envelopes carry evidence references only; no claim of completed native downstream inference.
routes=[{"target":t["target"],"organs":t["route"],"files":[{"record":r["record"],"name":f["name"],"sha256":f["sha256"]} for r in t["records"] for f in r["files"] if f["status"]=="ACQUIRED_CHECKSUM_MATCH"],"status":"QUEUED_FOR_RESEARCH_REVIEW","physical_admission":False} for t in receipts]
run=os.environ.get("GITHUB_RUN_ID","local");result={"schema":"janus.uap.primary_evidence_hunt.result.v1","status":"DISCOVERY_AND_ACQUISITION_DIAGNOSTIC__PHYSICAL_HOLD","run_id":run,"historical_candidates":len(before),"new_candidates":len(rows)-len(before),"total_candidates":len(rows),"canonical_source_groups":len(groups),"scout":summary,"acquisition":receipts,"open_targets":p["open_targets"],"routes":routes,"verified_file_count":sum(len(x["files"]) for x in routes),"acquisition_reused":bool(previous),"remaining_download_budget":remaining,"production":False,"live_cortex_write":False,"physical_admission":False}
write(O/"runs"/(run+".json"),result);write(O/"latest.json",result)
print(json.dumps({k:v for k,v in result.items() if k not in ("acquisition","routes")},ensure_ascii=False),flush=True)
