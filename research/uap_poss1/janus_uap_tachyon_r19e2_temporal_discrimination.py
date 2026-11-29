"""Frozen synthetic diagnostic of temporal-model identifiability. Not evidence of new physics."""
import copy,hashlib,json,math,pathlib
import numpy as np
R=pathlib.Path(__file__).resolve().parents[2];U=R/"registry/uap"
P=U/"JANUS-UAP-TACHYON-R1.9E.2-TEMPORAL-DISCRIMINATION-CONTRACT-2026-11-29-v1.0.json"
O=U/"JANUS-UAP-TACHYON-R1.9E.2-TEMPORAL-DISCRIMINATION-RESULT-2026-11-29-v1.0.json"
p=json.loads(P.read_text())
LABELS=tuple(p["classes"]);HOLD="UNRESOLVED";n=p["trials_per_session"];lags=np.array(p["lag_bins"]);alpha=.01/2
def digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
def generate(rng,label):
    # The classifier receives only observations and synthetic quality/provenance flags.
    x=np.linspace(4,20,n)+rng.uniform(-.025,.025,n)
    g=x+rng.uniform(-.05,.05,n)
    slope={"CAUSAL":1.35,"INSTRUMENTAL":1.35,"SUPERLUMINAL":.55,"RETROCAUSAL":-.6,"RANDOM":0}[label]
    bias=float(rng.uniform(-30,-23)) if label=="INSTRUMENTAL" else float(rng.uniform(-.15,.15))
    true_bias=np.full(n,bias);clock=true_bias+rng.normal(0,.08,n)
    dt=slope*x+true_bias+rng.uniform(-.12,.12,n)
    if label=="RANDOM":dt=rng.uniform(-30,30,n)+true_bias
    cue=rng.choice([-1,1],n)
    response=rng.choice([-1,1],(n,len(lags)))
    if label!="RANDOM":
        j=int(rng.integers(len(lags)));response[:,j]=cue*np.where(rng.random(n)<.94,1,-1)
    return {"light_ms":g.tolist(),"delay_ms":dt.tolist(),"clock_ms":clock.tolist(),"cue":cue.tolist(),"response":response.tolist(),"clock_attested":True,"geometry_attested":True,"lineage_independent":True}
def classify(s):
    if not all(s.get(k) is True for k in ("clock_attested","geometry_attested","lineage_independent")):
        return HOLD,{"reason":"QUALITY_OR_PROVENANCE"}
    x=np.asarray(s["light_ms"],float);t=np.asarray(s["delay_ms"],float);b=np.asarray(s["clock_ms"],float)
    u=np.asarray(s["cue"]);v=np.asarray(s["response"])
    if any(z.shape!=(n,) or not np.isfinite(z).all() for z in (x,t,b,u)) or v.shape!=(n,len(lags)) or not np.isin(u,[-1,1]).all() or not np.isin(v,[-1,1]).all():
        return HOLD,{"reason":"INVALID_ARRAY"}
    r=np.abs(np.mean(u[:,None]*v,axis=0));j=int(np.argmax(r));bound=min(1.,2*len(lags)*math.exp(-n*float(r[j])**2/2))
    diag={"max_association":float(r[j]),"selected_lag_bin":int(lags[j]),"union_bound":bound}
    if bound>=alpha:
        return "RANDOM",{**diag,"reason":"NULL_COMPATIBLE_NOT_PROOF"}
    # Conservative interval from the two extreme independent geometry measurements.
    i0=int(np.argmin(x));i1=int(np.argmax(x));dx=float(x[i1]-x[i0]);dy=float((t-b)[i1]-(t-b)[i0])
    if dx<=.1:return HOLD,{**diag,"reason":"GEOMETRY_LEVER_ARM"}
    # Each timestamp has <=.12 ms modeled jitter plus .40 ms clock allowance.
    # Clock Gaussian allowance is probabilistic, not a deterministic guarantee.
    corners=[(dy+e)/(dx+g) for e in (-1.04,1.04) for g in (-.1,.1)]
    lo,hi=min(corners),max(corners)
    med=float(np.median(b));raw_med=float(np.median(t));diag.update(slope_interval=[lo,hi],clock_median_ms=med,raw_delay_median_ms=raw_med)
    if lo>1:
        if abs(med)>2:return "INSTRUMENTAL",diag
        if abs(med)<.5:return "CAUSAL",diag
    if lo>0 and hi<1 and abs(med)<.5:return "SUPERLUMINAL",diag
    if hi<0 and abs(med)<.5:return "RETROCAUSAL",diag
    return HOLD,{**diag,"reason":"OVERLAPPING_MODELS"}
def decide(pair):
    v=[classify(s) for s in pair];a=[x[0] for x in v]
    return (a[0] if a[0]==a[1] and a[0]!=HOLD else HOLD),[x[1] for x in v]
def run():
    rows=[];counter=[];hidden=[]
    for seed in p["seeds"]["held_out"]:
        rng=np.random.default_rng(seed)
        for label in LABELS:
            for i in range(p["n_per_class_per_seed"]):
                pair=[generate(rng,label) for _ in range(p["sessions"])]
                d,detail=decide(pair)
                rows.append({"seed":seed,"truth":label,"decision":d,"observation_sha256":digest(pair),"diagnostics":detail})
        # Exact observational equivalence: the same observed data can be assigned
        # exotic propagation or ordinary propagation plus an unobserved offset.
        for label in ("SUPERLUMINAL","RETROCAUSAL"):
            for i in range(12):
                pair=[generate(rng,label) for _ in range(2)]
                for s in pair:s["clock_attested"]=False
                alternate=copy.deepcopy(pair)
                # These observed arrays are identical under the two stipulated latent accounts.
                d,detail=decide(pair);d2,_=decide(alternate)
                counter.append({"seed":seed,"case":"UNOBSERVED_DISTANCE_DEPENDENT_BIAS","latent_hypotheses":[label,"INSTRUMENTAL"],"same_observation":digest(pair)==digest(alternate),"decision":d,"alternate_decision":d2,"pass":d==d2==HOLD})
        for flag in ("lineage_independent","geometry_attested"):
            pair=[generate(rng,"CAUSAL") for _ in range(2)]
            for s in pair:s[flag]=False
            d,_=decide(pair);counter.append({"seed":seed,"case":flag,"decision":d,"pass":d==HOLD})
        # Hidden common clock bias: identical measured delays and false calibration
        # can be generated by causal travel plus a distance-dependent timing error.
        # Hidden cue leakage likewise mimics the association. Truth differs, input does not.
        for label in ("SUPERLUMINAL","RETROCAUSAL"):
            for i in range(12):
                pair=[generate(rng,label) for _ in range(2)]
                d,_=decide(pair)
                hidden.append({"seed":seed,"case":"HIDDEN_CLOCK_BIAS_AND_POSSIBLE_CUE_LEAKAGE","latent_truth":"INSTRUMENTAL","observational_alias":label,"decision":d,"wrong_exotic":d in ("SUPERLUMINAL","RETROCAUSAL"),"same_observation_sha256":digest(pair)})
    matrix={k:{j:sum(x["truth"]==k and x["decision"]==j for x in rows) for j in (*LABELS,HOLD)} for k in LABELS}
    total=len(rows);correct=sum(x["truth"]==x["decision"] for x in rows)
    exotic_false=sum(x["truth"] in ("CAUSAL","INSTRUMENTAL","RANDOM") and x["decision"] in ("SUPERLUMINAL","RETROCAUSAL") for x in rows)
    gates={"identifiable_accuracy":correct/total>=p["gates"]["identifiable_correct_fraction_min"],"no_clean_false_exotic":exotic_false==0,"equivalence_and_known_dependency_hold":all(x["pass"] for x in counter)}
    out={"schema":"janus.uap_tachyon.temporal_discrimination.result.v1","status":"SYNTHETIC_DIAGNOSTIC_PASS__PHYSICAL_HOLD" if all(gates.values()) else "SYNTHETIC_DIAGNOSTIC_FAIL__HOLD","protocol_sha256":hashlib.sha256(P.read_bytes()).hexdigest(),"n":total,"correct":correct,"accuracy":correct/total,"clean_false_exotic":exotic_false,"confusion":matrix,"gates":gates,"counterexamples":counter,"hidden_confound":hidden,"hidden_wrong_exotic":sum(x["wrong_exotic"] for x in hidden),"rows":rows,"parent_gate":"UNCONFIRMED_HOLD","physical_admission":False,"production":False,"live_cortex_write":False,"limitations":["model-conditional synthetic identifiability only","session provenance flags stipulated, not cryptographically established","RANDOM means null-compatible, not proven random","hidden aliases are observationally equivalent by construction","no independent physical measurements or calibrated astronomical FAR","negative delay is not sufficient evidence of retrocausality"]}
    O.write_text(json.dumps(out,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:v for k,v in out.items() if k not in ("rows","counterexamples","hidden_confound")},sort_keys=True),flush=True)
    if not all(gates.values()):raise SystemExit(1)
if __name__=="__main__":run()
