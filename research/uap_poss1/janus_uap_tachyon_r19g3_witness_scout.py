"""Native second-observer discovery and strict hypothesis routing."""
import hashlib,importlib.util,json,pathlib,sys,subprocess
R=pathlib.Path(__file__).resolve().parents[2];U=R/"registry/uap";O=U/"r19g3-spectral"
P=U/"JANUS-UAP-TACHYON-R1.9G.3-REAL-SPECTRAL-DISCRIMINATION-CONTRACT-2026-12-01-v1.0.json";p=json.loads(P.read_text());b=p["beetle"]
lapis=pathlib.Path(sys.argv[1]);topa=pathlib.Path(sys.argv[2])
for root,commit,path,blob in [(lapis,b["commit"],"tools/universal_beetle.py",b["blob"]),(topa,b["topa_commit"],"integrations/janus-distributed-ai-swarm/topa_epistemic_router.py",b["topa_blob"])]:
    for args,expected in [(("rev-parse","HEAD"),commit),(("hash-object",path),blob)]:
        if subprocess.check_output(["git","-C",str(root),*args],text=True).strip()!=expected:raise RuntimeError("PIN")
sys.path.insert(0,str(lapis.resolve()/"tools"));import universal_beetle as beetle
import beetle_shard_store as shards
spec=importlib.util.spec_from_file_location("topa",topa/"integrations/janus-distributed-ai-swarm/topa_epistemic_router.py");m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.self_test();router=m.TOPAEpistemicRouter()
O.mkdir(exist_ok=True);state=beetle.State(O/"witness-scout")
d={"id":"uap_same_event_witness","title":"FRB 20200120E same event EVN or CHIME witness","enabled":True,"min_score":1,"keywords":["20200120e","20200120","effelsberg","precise","vlbi","evn"],"priority_keywords":["20200120e"],"target_repositories":["Hawkar-usls/janus-meta-registry"],"sources":[{"kind":"arxiv","enabled":True,"query":'all:"FRB 20200120E" AND (all:"EVN" OR all:"VLBI" OR all:"CHIME")',"max_results":12},{"kind":"zenodo","enabled":True,"query":'"FRB 20200120E" AND ("EVN" OR "VLBI" OR "CHIME")',"max_results":12}]}
cfg={"global_budget":{"max_requests_per_run":4,"max_new_candidates_per_run":24,"max_metadata_bytes_per_run":3000000},"directions":[d]}
summary=beetle.run_scout(cfg,state,d["id"])
rows=list(map(json.loads,shards.iter_lines(state.root,"candidates")))
claims=[]
def add(i,text,urls,tests,alternatives):
    e={"claim_id":i,"origin_agent_id":"R19G3","claim_text":text,"claim_kind":"HYPOTHESIS","evidence_class":"HYPOTHESIS_ONLY","status":"HYPOTHESIS_ONLY","source_pointers":urls,"provenance_channel":"MODEL_INFERENCE","alternative_hypotheses":alternatives,"falsification_tests":tests}
    a=router.validate(e);claims.append({"envelope":e,"assessment":a})
for r in rows:add(r["candidate_id"],"Investigate "+r["title"],[r["url"]],["Match event-level barycentric timestamp, observation band, telescope, and independently calibrated clock; acquire actual samples"],["different repeat burst","shared backend or data copy","no usable second detection"])
add("B4-morphology","Test whether B4 structure requires more than ordinary emission, dispersion and instrumental response",["https://doi.org/10.5281/zenodo.13359005"],["Compare residual DM and forward/reversed profile on matched windows; use independent clocks and raw voltages for physical claims"],["intrinsic substructure","scattering","instrument response","dedispersion error"])
add("PR135-optical","Test periodic brightness against conventional moving objects",["https://zenodo.org/records/24406462"],["Replay pixel photometry at several apertures, compare published tracks and control clips; independent distance needed for speed"],["wingbeat","pixel phase","camera motion","unidentified conventional object"])
add("ICARUS-table","Resolve published arithmetic discrepancies without changing original table",["https://arxiv.org/abs/1203.3433v3"],["Compare final journal table and any erratum, request original timing corrections"],["typographical discrepancy","unprinted precision or correction","transcription error"])
result={"schema":"janus.uap.witness_scout.v1","summary":summary,"candidates":rows,"topa_claims":claims,"independent_witness_verified":False,"physical_admission":False}
(O/"witness-scout.json").write_text(json.dumps(result,indent=2,ensure_ascii=False)+"\n")
print(json.dumps({"candidates":len(rows),"topa_claims":len(claims),"summary":summary,"independent_witness_verified":False}),flush=True)
