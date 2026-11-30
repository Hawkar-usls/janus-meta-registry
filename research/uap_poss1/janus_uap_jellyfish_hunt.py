"""Jellyfish-like UAP discovery and official-source acquisition, not physical inference."""
import hashlib,importlib.util,json,pathlib,re,subprocess,sys,urllib.parse,shutil
import requests
R=pathlib.Path(__file__).resolve().parents[2];U=R/"registry/uap";O=U/"jellyfish-morphology";O.mkdir(exist_ok=True)
P=U/"JANUS-UAP-JELLYFISH-MORPHOLOGY-FOCUS-2026-12-01-v1.0.json";p=json.loads(P.read_text());pins=p["pins"]
lapis=pathlib.Path(sys.argv[1]).resolve();topa=pathlib.Path(sys.argv[2]).resolve()
def require(v,m):
    if not v:raise RuntimeError(m)
def sha(b):return hashlib.sha256(b).hexdigest()
for root,commit,path,blob in [(lapis,pins["lapis"],"tools/universal_beetle.py",pins["beetle_blob"]),(topa,pins["topa"],"integrations/janus-distributed-ai-swarm/topa_epistemic_router.py",pins["topa_blob"])]:
    for args,want in [(("rev-parse","HEAD"),commit),(("hash-object",path),blob)]:
        require(subprocess.check_output(["git","-C",str(root),*args],text=True).strip()==want,"PIN")
sys.path.insert(0,str(lapis/"tools"))
import universal_beetle as beetle
import beetle_shard_store as shards
spec=importlib.util.spec_from_file_location("topa_native",topa/"integrations/janus-distributed-ai-swarm/topa_epistemic_router.py")
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.self_test();router=m.TOPAEpistemicRouter()
state_path=O/"state"
if not state_path.exists():shutil.copytree(U/"r19g1-primary-evidence/state",state_path)
state=beetle.State(state_path);before={r["candidate_id"] for r in map(json.loads,shards.iter_lines(state.root,"candidates"))}
lanes=[
("FORWARD",["jellyfish UAP","jellyfish UFO","Al Taqaddum","unidentified anomalous phenomena","unidentified aerial phenomena"],'all:"jellyfish UAP" OR all:"unidentified anomalous phenomena"','"jellyfish UAP" OR "jellyfish UFO" OR "Al Taqaddum"'),
("REVERSE",["infrared","aerial object","balloon","silhouette","triangulation"],'all:"infrared" AND (all:"aerial object" OR all:"balloon tracking")','"infrared" AND ("balloon" OR "aerial object")'),
("COUNTEREVIDENCE",["kite","balloon","wind","automatic gain","infrared"],'all:"infrared" AND (all:"automatic gain control" OR all:"balloon tracking")','"kite" AND ("wind" OR "tracking")'),
("CONTROL",["rocket plume","exhaust plume","balloon","optical flow","silhouette"],'all:"rocket plume" OR (all:"balloon" AND all:"optical tracking")','"rocket plume" OR "balloon tracking"')]
summaries={}
for lens,kw,aq,zq in lanes:
    d={"id":"uap_jellyfish::"+lens,"title":lens,"enabled":True,"min_score":1,"keywords":kw,"priority_keywords":kw[:2],"target_repositories":["Hawkar-usls/janus-meta-registry"],"mirror_lens":lens,"sources":[{"kind":"arxiv","enabled":True,"query":aq,"max_results":8},{"kind":"zenodo","enabled":True,"query":zq,"max_results":8}]}
    summaries[lens]=beetle.run_scout({"global_budget":{"max_requests_per_run":4,"max_new_candidates_per_run":16,"max_metadata_bytes_per_run":2000000},"directions":[d]},state,d["id"])
rows=list(map(json.loads,shards.iter_lines(state.root,"candidates")));ids={r["candidate_id"] for r in rows};require(len(ids)==len(rows) and before<=ids,"LEDGER")
new=[r for r in rows if r["candidate_id"] not in before]
def identity(r):
    u=urllib.parse.urlparse(r["url"]);path=u.path.rstrip("/")
    if u.hostname in ("arxiv.org","export.arxiv.org"):return "arxiv:"+re.sub(r"v\d+$","",path.split("/abs/")[-1])
    if u.hostname in ("zenodo.org","www.zenodo.org"):return "zenodo:"+path.split("/")[-1]
    return u.scheme+"://"+str(u.hostname)+path
old_keys={identity(r) for r in rows if r["candidate_id"] in before};seen=set(old_keys)
records=[];claims=[]
def assess(i,title,urls,alts,tests):
    e={"claim_id":i,"origin_agent_id":"UAP_JELLYFISH","claim_text":title,"raw_claim_text":title,"claim_kind":"HYPOTHESIS","evidence_class":"HYPOTHESIS_ONLY","status":"HYPOTHESIS_ONLY","source_pointers":urls,"provenance_channel":"MODEL_INFERENCE","alternative_hypotheses":alts,"falsification_tests":tests}
    a=router.validate(e);require(a["admissible"] and not a["world_truth_implied"],"TOPA")
    claims.append({"envelope":e,"assessment":a})
for c in p["cases"]:assess(c["id"],"Investigate morphology and test explanations for "+c["id"],c["sources"],c["alternatives"],[c["test"]])
for r in new:
    key=identity(r);repeat=key in seen;seen.add(key)
    records.append({"source_identity":key,"duplicate_identity":repeat,"candidate":r,"candidate_sha256":sha(json.dumps(r,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode())})
    assess(r["candidate_id"],"Investigate source "+r["title"],[r["url"]],["ordinary airborne object","illumination or sensor processing","insufficient evidence"],["Recover original event date, media, geometry, timing and alternative controls; do not count repetitions as independent"])
# Read public pages only, no embedded code execution, no large video downloads.
receipts=[];remaining=8000000
for target in p["targets"]:
    rec={"id":target["id"],"url":target["url"]}
    try:
        with requests.get(target["url"],timeout=(10,30),stream=True,allow_redirects=False,headers={"User-Agent":"JANUS public scientific provenance inventory/1.0"}) as resp:
            rec.update(http=resp.status_code,content_type=resp.headers.get("Content-Type"),location=resp.headers.get("Location"))
            require(resp.status_code==200,"HTTP:"+str(resp.status_code));buf=bytearray()
            for chunk in resp.iter_content(65536):
                remaining-=len(chunk);require(len(buf)+len(chunk)<=2500000 and remaining>=0,"BYTE_BUDGET");buf.extend(chunk)
            rec.update(bytes=len(buf),sha256=sha(buf),status="ACQUIRED_PUBLIC_BYTES")
            if target["id"]=="official_report":
                require(bytes(buf).startswith(b"%PDF-"),"NOT_PDF");(O/"AARO_Al_Taqaddam_Case_Resolution_Final.pdf").write_bytes(buf)
            if target["id"]=="official_video_page":
                # Record media link candidates from source page, not downloaded footage.
                html=bytes(buf).decode("utf-8",errors="replace")
                links=re.findall(r'https?[^"<>\s]+(?:\.mp4|\.m3u8)(?:\?[^"<>\s]*)?',html,re.I)
                rec["media_link_candidates"]=sorted(set(links))[:30]
    except Exception as ex:rec.update(status="HOLD",error=type(ex).__name__+":"+str(ex))
    receipts.append(rec)
out={"schema":"janus.uap.jellyfish_hunt.result.v1","status":"DISCOVERY_ONLY__PHYSICAL_HOLD","contract_sha256":sha(P.read_bytes()),"prior_candidates":len(before),"new_native_candidates":len(new),"new_source_identities":sum(not r["duplicate_identity"] for r in records),"total_candidates":len(rows),"summaries":summaries,"case_registry":p["cases"],"candidate_records":records,"source_receipts":receipts,"topa_claims":claims,"raw_video_replay":False,"independent_event_count_established":False,"physical_admission":False,"production":False,"live_cortex_write":False}
(O/"result.json").write_text(json.dumps(out,indent=2,ensure_ascii=False,allow_nan=False)+"\n")
print(json.dumps({k:v for k,v in out.items() if k not in ("candidate_records","topa_claims","case_registry")},ensure_ascii=False),flush=True)
