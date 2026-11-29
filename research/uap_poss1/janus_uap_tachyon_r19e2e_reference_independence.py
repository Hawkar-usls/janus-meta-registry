"""Set-valued timing inference with explicit common-mode fault sensitivity."""
import gzip,hashlib,itertools,json,math,pathlib,subprocess,tempfile,copy
import numpy as np
from scipy.optimize import linprog
import janus_uap_tachyon_r19e2d_metrological_immunity as D
import janus_uap_tachyon_r19e2d_generator as DG
from janus_uap_tachyon_r19e2e_adversarial_generator import generate
R=pathlib.Path(__file__).resolve().parents[2];U=R/"registry/uap";A=U/"r19e2d1-recovery"
P=U/"JANUS-UAP-TACHYON-R1.9E.2E-REFERENCE-INDEPENDENCE-CONTRACT-2026-11-29-v1.0.json"
O=U/"JANUS-UAP-TACHYON-R1.9E.2E-REFERENCE-INDEPENDENCE-RESULT-2026-11-29-v1.0.json"
C=U/"JANUS-UAP-TACHYON-R1.9E.2C-CAUSAL-IDENTIFIABILITY-RESULT-2026-11-29-v1.0.json"
p=json.loads(P.read_text());H="UNRESOLVED";EX={"SUPERLUMINAL","RETROCAUSAL"};MODELS=set(p["slope_ranges"])
def canon(z):return json.dumps(z,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def sha(z):return hashlib.sha256(z).hexdigest()
def dig(z):return sha(canon(z))
def require(ok,msg):
    if not ok:raise RuntimeError(msg)
def pin(path,h):require(subprocess.check_output(["git","hash-object",str(path)],text=True).strip()==h,"PIN:"+str(path))
def historical():
    f=A/"historical-observations.jsonl.gz";pin(f,p["parent"]["historical_archive_git_blob"]);pin(C,p["parent"]["historical_C_receipt_blob"]);pin(A/"original-exam-result.json",p["parent"]["D_receipt_blob"])
    gz=f.read_bytes();raw=gzip.decompress(gz)
    require(sha(gz)==p["parent"]["gzip_sha256"] and sha(raw)==p["parent"]["raw_sha256"],"ARCHIVE_SHA")
    original={r["id"]:r for r in json.loads(C.read_text())["rows"]}
    old=json.loads((A/"original-exam-result.json").read_text())["rows"]
    drows={r["id"]:r for r in old if r["split"]=="regression"}
    lines=[json.loads(l) for l in raw.splitlines()]
    require(len(lines)==len(original)==len(drows)==936 and {r["id"] for r in lines}==set(original),"ARCHIVE_IDS")
    rows=[]
    for r in lines:
        i=r["id"];z=r["observation"];t=original[i]
        require(dig(z)==r["sha256"]==t["input_sha256"],"OLD_HASH")
        require({k:dig(v) for k,v in z.items()}==r["fields"],"FIELD_HASH")
        mode=t["family"];refmode="SHARED_ROOT_PAIR" if t["pair"] else "ROOT_MISSING" if mode=="MISSING_CALIBRATION" else mode
        new=DG.references(z,refmode,int(dig(z)[:16],16));h=dig(new);same=h==drows[i]["input_sha256"]
        decision=D.assess(new)["decision"] if same else H
        rows.append({"id":i,"historical_sha256":r["sha256"],"D_input_sha256":h,"D_input_exact":same,"D_decision":decision,"D_prior_decision":drows[i]["decision"],"D_decision_match":same and decision==drows[i]["decision"]})
    legacy=[r for r in old if r["family"]=="FULL_ATTESTED_ALIAS_PAIR" and r["latent"]=="INSTRUMENTAL"]
    require(len(legacy)==72,"LEGACY_ALIAS_COUNT")
    return {"exact_C":len(rows),"exact_D_inputs":sum(r["D_input_exact"] for r in rows),"D_decisions_match":sum(r["D_decision_match"] for r in rows),"legacy_alias_claim_audit":[{"id":r["id"],"input_sha256":r["input_sha256"],"prior_conditional":r["decision"],"claim":"UNRESOLVED","reason":"UNBOUNDED_COMMON_MODE_NOT_EXCLUDED; receipt audit only"} for r in legacy],"rows":rows}
def rootset(graph,node,seen=()):
    require(node in graph and node not in seen,"ROOT_GRAPH")
    parents=graph[node];require(isinstance(parents,list),"ROOT_GRAPH")
    return {node} if not parents else set().union(*(rootset(graph,v,seen+(node,)) for v in parents))
def groups(z,x):
    result=[]
    for ref in z["references"]:
        roots=rootset(z["root_graph"],ref["node"]);m=ref["measurement"];kind=ref["method"]
        if kind=="DIRECT_CLOCK":v=np.asarray(m["offset"])
        elif kind=="RECIPROCAL_EXCHANGE":v=(np.asarray(m["forward"])-np.asarray(m["reverse"]))/2
        elif kind=="PORTABLE_TRANSFER":v=np.asarray(m["local"])-np.asarray(m["portable"])
        else:raise RuntimeError("METHOD")
        require(v.shape==x.shape and np.isfinite(v).all(),"REFERENCE_ARRAY")
        hit=[i for i,g in enumerate(result) if roots&g[0]];values=[v]
        for i in reversed(hit):
            r,w=result.pop(i);roots|=r;values+=w
        result.append((roots,values))
    return result
def lp_interval(x,y,refs,k):
    # Variables are physical slope s, common bias slope b, bias intercept a.
    # Every observation and every retained reference is a linear band.
    X=np.column_stack((x,x,np.ones_like(x)))
    Z=np.column_stack((np.zeros_like(x),x,np.ones_like(x)))
    M=np.vstack([X]+[Z for v in refs]);target=np.concatenate([y]+refs)
    e=np.concatenate([np.full(len(x),p["timing_error_ms"]*k)]+[np.full(len(x),p["reference_error_ms"]*k) for v in refs])
    AA=np.vstack((M,-M));bb=np.concatenate((target+e,-target+e))
    bounds=[(-3,3),(None,None),(None,None)]
    lo=linprog([1,0,0],A_ub=AA,b_ub=bb,bounds=bounds,method="highs")
    if lo.status==2:return None
    require(lo.success,"LP_MIN:"+str(lo.message))
    hi=linprog([-1,0,0],A_ub=AA,b_ub=bb,bounds=bounds,method="highs")
    require(hi.success,"LP_MAX:"+str(hi.message))
    return [float(lo.x[0]),float(hi.x[0])]
def classify_interval(v):
    if v is None:return set()
    return {m for m,(a,b) in p["slope_ranges"].items() if max(a,v[0])<=min(b,v[1])+1e-9}
def assess(z):
    x=np.asarray(z["geometry_ms"]);y=np.asarray(z["arrival_ms"]);u=np.asarray(z["cue"]);n=p["association"]["n"]
    require(x.shape==y.shape==(7,) and np.isfinite(x).all() and np.isfinite(y).all() and np.all(np.diff(x)>0),"GEOMETRY")
    require(u.shape==(n,) and np.isin(u,[-1,1]).all(),"CUE")
    stats={}
    for name in ("pre","post","sham"):
        v=np.asarray(z["controls"][name]);require(v.shape==(n,) and np.isin(v,[-1,1]).all(),"CONTROL")
        r=float(np.mean(u*v));stats[name]=min(1.,2*p["association"]["tests"]*math.exp(-n*r*r/2))
    sig={k for k,v in stats.items() if v<p["association"]["alpha"]}
    gs=groups(z,x);N=len(gs);levels=[];sets={}
    for k in p["error_multipliers"]:
        for f in p["fault_budgets"]:
            # Keeping exactly max(0,N-f) roots suffices for a union over at most f deletions:
            # any smaller deletion has a subset that relaxes its constraints.
            count=max(0,N-f);models=set();intervals=[]
            for keep in itertools.combinations(range(N),count):
                iv=lp_interval(x,y,[v for j in keep for v in gs[j][1]],k)
                m=classify_interval(iv);models|=m
                if iv is not None:intervals.append({"kept_roots":list(keep),"slope":iv})
            sets[k,f]=models;levels.append({"scale":k,"fault_budget":f,"models":sorted(models),"feasible_subsets":len(intervals),"slope_intervals":intervals})
    nested=all(sets[k,a]<=sets[k,b] for k in p["error_multipliers"] for a,b in zip(p["fault_budgets"],p["fault_budgets"][1:])) and all(sets[a,f]<=sets[b,f] for f in p["fault_budgets"] for a,b in zip(p["error_multipliers"],p["error_multipliers"][1:]))
    conditional=sets[4,2];unrestricted=sets[4,5]
    candidate=next(iter(conditional)) if len(conditional)==1 and sets[1,2] and N>=5 and len(sig)==1 and "sham" not in sig else H
    if candidate=="RETROCAUSAL" and sig!={"pre"}:candidate=H
    if candidate in ("ORDINARY","SUPERLUMINAL") and sig!={"post"}:candidate=H
    if not sig:candidate="NULL_COMPATIBLE"
    # The unrestricted set deliberately does not assume that cue timing excludes
    # hidden leakage. A unique robust model is not guaranteed by a signed record.
    robust=next(iter(unrestricted)) if len(unrestricted)==1 and candidate in unrestricted and sig else H
    if candidate=="NULL_COMPATIBLE":robust="NULL_COMPATIBLE"
    return {"conditional":candidate,"robust_decision":robust,"physical_admission":False,"root_count":N,"association_bounds":stats,"raw_nesting":nested,"levels":levels,"robust_models":sorted(unrestricted)}
def signed_batch(data):
    t=D.trust;b=t.bridge;c=t.c1
    payload={"SOURCE":{"signals":dig([(i,{k:v for k,v in z.items() if k not in ("references","root_graph")}) for i,z in data])},"GAIN":{"measurements":dig([(i,z["references"]) for i,z in data])},"EXTERNAL":{"roots":dig([(i,z["root_graph"]) for i,z in data])}}
    with tempfile.TemporaryDirectory() as td:
        d=pathlib.Path(td);keys={r:c.key(d,r) for r in t.roles};auth=c.key(d,"authority");other=c.key(d,"other");pubs={v[2]:v[1] for v in [*keys.values(),auth,other]}
        reg=b.signed_registry(keys,auth,None,dict.fromkeys(t.roles,True));m=b.manifest(reg,keys,auth);packet=t.pack(payload,"r19e2e",reg,m,keys,other,"INDEPENDENT")
        require(t.verify(packet,"r19e2e",[reg],m,keys,pubs,auth[2])==payload,"SIGNATURE")
        bad=copy.deepcopy(packet);bad["GAIN"]["payload"]["measurements"]="0"*64
        rejected=False
        try:t.verify(bad,"r19e2e",[reg],m,keys,pubs,auth[2])
        except (RuntimeError,ValueError,KeyError,TypeError):rejected=True
        require(rejected,"TAMPER")
        return {"verified":True,"tampered_rejected":True,"commitments":payload}
def main():
    hist=historical();data,truth=generate(p);signed=signed_batch(data);cache={};rows=[]
    for i,z in data:
        h=dig(z)
        if h not in cache:cache[h]=assess(z)
        rows.append({"id":i,"sha256":h,**truth[i],**cache[h]})
    pairs={}
    for r in rows:
        if r["pair"]:pairs.setdefault(r["pair"],[]).append(r)
    equal=all(len(v)==2 and len({r["sha256"] for r in v})==1 and len({dig({k:r[k] for k in ("conditional","robust_decision","levels")}) for r in v})==1 for v in pairs.values())
    def summarize(rr):
        return {"n":len(rr),"conditional":{k:sum(r["conditional"]==k for r in rr) for k in ("ORDINARY","SUPERLUMINAL","RETROCAUSAL","NULL_COMPATIBLE",H)},"robust":{k:sum(r["robust_decision"]==k for r in rr) for k in ("ORDINARY","SUPERLUMINAL","RETROCAUSAL","NULL_COMPATIBLE",H)},"conditional_false_exotic":sum(r["latent"]=="ORDINARY" and r["conditional"] in EX for r in rr)}
    clean=[r for r in rows if r["family"] in ("CAUSAL","INSTRUMENTAL","SUPERLUMINAL","RETROCAUSAL","NULL")];correct=sum(r["conditional"]==("NULL_COMPATIBLE" if r["latent"]=="NULL" else r["latent"]) for r in clean)
    fault=[r for r in rows if r["family"] in ("ONE_FAULT","TWO_FAULTS")];ind=[r for r in rows if r["family"]=="COMMON_CLOCK_INDEPENDENT_CHECK"]
    ph=sum(all(r["robust_decision"]==H for r in v) for v in pairs.values());unjust=sum(r["latent"]=="ORDINARY" and r["robust_decision"] in EX for r in rows)
    gates={"archive_exact":hist["exact_C"]==936,"historical_D_replay":hist["exact_D_inputs"]==hist["D_decisions_match"]==936,"signed_batch":signed["verified"] and signed["tampered_rejected"],"clean_conditional":correct>=.95*len(clean),"one_two_fault_ordinary":sum(r["conditional"]=="ORDINARY" for r in fault)>=.95*len(fault),"independent_check_safe":sum(r["conditional"] not in EX for r in ind)>=.95*len(ind),"paired_identical":equal,"paired_robust_hold":ph==len(pairs),"raw_nesting":all(r["raw_nesting"] for r in rows),"no_unjustified_robust_exotic":unjust==0}
    out={"schema":"janus.uap.reference_independence.result.v1","status":"CONDITIONAL_REFERENCE_DIAGNOSTIC_PASS__SCIENTIFIC_HOLD" if all(gates.values()) else "REFERENCE_DIAGNOSTIC_FAIL__SCIENTIFIC_HOLD","contract_sha256":sha(P.read_bytes()),"historical":hist,"new_total":len(rows),"clean_correct":correct,"clean_total":len(clean),"pair_count":len(pairs),"pair_robust_hold":ph,"families":{k:summarize([r for r in rows if r["family"]==k]) for k in p["new_generator"]["families"]},"engineering_gates":gates,"scientific_gates":{"external_independent_generator":False,"real_reference_independence":False,"physical_admission":False},"signed_batch":signed,"production":False,"live_cortex_write":False,"physical_admission":False,"rows":rows}
    O.write_text(json.dumps(out,indent=2,allow_nan=False)+"\n")
    print(json.dumps({**{k:v for k,v in out.items() if k not in ("rows","historical")},"historical":{k:v for k,v in hist.items() if k not in ("rows","legacy_alias_claim_audit")}},sort_keys=True),flush=True)
    if not all(gates.values()):raise SystemExit(1)
if __name__=="__main__":main()
