"""Native Beetle -> native TOPA, isolated discovery only."""
import hashlib,importlib.util,json,pathlib,subprocess,sys,urllib.parse
R=pathlib.Path(__file__).resolve().parents[2];U=R/"registry/uap"
P=U/"JANUS-UAP-TACHYON-R1.9G.0-BEETLE-TOPA-CONTRACT-2026-11-29-v1.0.json"
O=U/"r19g0-beetle-topa";p=json.loads(P.read_text())
lapis=pathlib.Path(sys.argv[1]).resolve();topa=pathlib.Path(sys.argv[2]).resolve()
def require(ok,msg):
    if not ok:raise RuntimeError(msg)
def canon(z):return json.dumps(z,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()
def dig(z):return hashlib.sha256(canon(z)).hexdigest()
def git(root,*args):return subprocess.check_output(["git","-C",str(root),*args],text=True).strip()
for key,root,path in (("beetle",lapis,"tools/universal_beetle.py"),("topa",topa,"integrations/janus-distributed-ai-swarm/topa_epistemic_router.py")):
    require(git(root,"rev-parse","HEAD")==p["pins"][key]["commit"],"COMMIT_PIN")
    require(git(root,"hash-object",path)==p["pins"][key]["source_blob"],"SOURCE_PIN")
sys.path.insert(0,str(lapis/"tools"))
import universal_beetle as beetle
import beetle_shard_store as shards
spec=importlib.util.spec_from_file_location("native_topa",topa/"integrations/janus-distributed-ai-swarm/topa_epistemic_router.py")
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
router=module.TOPAEpistemicRouter();module.self_test()
O.mkdir(parents=True,exist_ok=True)
state=beetle.State(O/"isolated-state")
base=json.loads((lapis/"data/beetle/directions.json").read_text())
base["global_budget"]=p["budget"];base["grazer_tasks"]=[]
base["directions"]=[{"id":"uap_tachyon::"+l["lens"],"title":l["topic"],"enabled":True,"priority":90,"min_score":1,"mirror_lens":l["lens"],"keywords":l["terms"],"priority_keywords":l["terms"][:2],"target_repositories":["Hawkar-usls/janus-meta-registry"],"sources":[{"kind":"arxiv","enabled":True,"query":l["arxiv"],"max_results":6},{"kind":"zenodo","enabled":True,"query":l["zenodo"],"max_results":6}]} for l in p["lanes"]]
(O/"effective-directions.json").write_bytes(canon(base))
# Run each native scout with a per-lane allocation to prevent one lane starving others.
summaries={}
for lane in base["directions"]:
    cfg={**base,"directions":[lane],"global_budget":{"max_requests_per_run":4,"max_new_candidates_per_run":12,"max_metadata_bytes_per_run":1250000}}
    summaries[lane["id"]]=beetle.run_scout(cfg,state,lane["id"])
rows=[json.loads(line) for line in shards.iter_lines(state.root,"candidates") if line.strip()]
require(len(rows)==len({x["candidate_id"] for x in rows}),"DEDUPE")
tests_by_lane={
"FORWARD":["Acquire original calibrated radar/optical arrays, timebase, geometry and uncertainties; independently compare conventional trajectories."],
"REVERSE":["Obtain simultaneous independent raw observations and verify common event identity, clock traceability and selection effects."],
"COUNTEREVIDENCE":["Measure instrumental calibration and test hidden shared reference errors with negative controls."],
"CONTROL":["Distinguish signal front from phase/group velocity; test standard causal models and predeclared null controls."]}
def envelope(row):
    lane=row["direction_id"].split("::")[-1]
    url=row["url"];u=urllib.parse.urlparse(url)
    require(u.scheme=="https" and u.hostname in {"arxiv.org","export.arxiv.org","zenodo.org","www.zenodo.org"},"UNEXPECTED_SOURCE")
    require(row["epistemic_status"]=="DISCOVERY_CANDIDATE__NOT_VERIFIED__NO_PROOF_AUTHORITY","AUTHORITY")
    return {"claim_id":row["candidate_id"],"origin_agent_id":"UNIVERSAL_BEETLE","claim_text":"Investigate the source as a candidate for "+lane,"raw_claim_text":row["title"],"claim_kind":"HYPOTHESIS","evidence_class":"HYPOTHESIS_ONLY","status":"HYPOTHESIS_ONLY","source_pointers":[url],"provenance_channel":"MODEL_INFERENCE","firsthand_status":"UNKNOWN","alternative_hypotheses":["ordinary physical process","instrumental error","insufficient data"],"falsification_tests":tests_by_lane[lane]}
out=[]
for row in rows:
    e=envelope(row);a=router.assess(e)
    out.append({"candidate":row,"candidate_sha256":dig(row),"envelope":e,"assessment":a,"scientific_admission":False})
fixture={"claim_id":"negative-control","origin_agent_id":"TEST","claim_text":"hypothesis","claim_kind":"HYPOTHESIS","evidence_class":"HYPOTHESIS_ONLY","status":"HYPOTHESIS_ONLY","source_pointers":["https://example.org/control"],"falsification_tests":["test alternative"]}
neg={name:router.assess({**fixture,**changes}) for name,changes in {"heuristic":{"heuristic_score":100},"no_falsification":{"falsification_tests":[]},"false_independence":{"independent_replication":True},"promotion":{"status":"SOURCE_BOUND_FACT"}}.items()}
gates={"native_pins":True,"four_lanes_attempted":len(summaries)==4,"dedupe":True,"all_candidates_hypothesis_only":all(r["assessment"]["admissible"] and not r["assessment"]["world_truth_implied"] and r["assessment"]["status"]=="HYPOTHESIS_ONLY" for r in out),"negative_controls":all(not a["admissible"] for a in neg.values()),"nonempty_live_scout":len(rows)>0}
result={"schema":"janus.uap.beetle_topa.result.v1","status":"ISOLATED_NATIVE_BRIDGE_PASS__DISCOVERY_ONLY" if all(gates.values()) else "BRIDGE_HOLD","contract_sha256":hashlib.sha256(P.read_bytes()).hexdigest(),"pins":p["pins"],"scout":summaries,"candidates":len(rows),"gates":gates,"negative_controls":neg,"candidate_registry":out,"scientific_admission":False,"production":False,"live_cortex_write":False,"external_effect_authority_delta":0}
(O/"result.json").write_text(json.dumps(result,indent=2,ensure_ascii=False)+"\n")
print(json.dumps({k:v for k,v in result.items() if k not in ("candidate_registry","negative_controls")},ensure_ascii=False),flush=True)
if not all(gates.values()):raise SystemExit(1)
