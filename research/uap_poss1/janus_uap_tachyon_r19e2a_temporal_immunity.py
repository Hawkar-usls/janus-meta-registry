"""R1.9E.2A: synthetic signed independent reference and signed-lag diagnostic.
No physical intervention, physical causality or production admission.
"""
import hashlib,json,math,pathlib,tempfile
import numpy as np
import janus_uap_tachyon_r19e1_trust_bridge as bridge
c1=bridge.c1
R=pathlib.Path(__file__).resolve().parents[2];U=R/"registry/uap"
P=U/"JANUS-UAP-TACHYON-R1.9E.2A-TEMPORAL-IMMUNITY-CONTRACT-2026-11-29-v1.0.json"
O=U/"JANUS-UAP-TACHYON-R1.9E.2A-TEMPORAL-IMMUNITY-RESULT-2026-11-29-v1.0.json"
p=json.loads(P.read_text());n=p["trials_per_session"];lags=np.array(p["lag_bins_ms"])
HOLD="UNRESOLVED";labels=("CAUSAL","INSTRUMENTAL","RANDOM","SUPERLUMINAL","RETROCAUSAL");roles=bridge.roles
def dig(x):return hashlib.sha256(c1.enc(x)).hexdigest()
def check(ok,msg):
    if not ok:raise ValueError(msg)
def make(rng,mode):
    x=np.linspace(4,20,n)+rng.uniform(-.02,.02,n)
    geometry=x+rng.uniform(-.05,.05,n);clock=np.full(n,rng.uniform(-.15,.15))
    slope={"SUPERLUMINAL":.55,"RETROCAUSAL":-.6,"WRONG_LAG_SIGN":-.6}.get(mode,1.35)
    if mode=="INSTRUMENTAL":clock+=-25
    if mode in ("STALE_DRIFT_REFERENCE","TRACKED_DRIFT"):clock+=np.linspace(-3,3,n)
    ref1=clock+rng.uniform(-.08,.08,n);ref2=clock+rng.uniform(-.08,.08,n)
    delay=slope*x+clock+rng.uniform(-.12,.12,n)
    if mode=="RANDOM":delay=rng.uniform(-30,30,n)+clock
    if mode=="FALSE_CLOCK_REFERENCE":ref1+=-5
    if mode=="STALE_DRIFT_REFERENCE":ref1=np.full(n,clock[0])+rng.uniform(-.08,.08,n)
    # Generate causal propagation with unobserved distance-dependent bias; both
    # attested references miss it. Negative cue channel may be a leaked cue.
    if mode in ("HIDDEN_COMMON_CLOCK_BIAS","HIDDEN_CUE_LEAKAGE"):
        alias=.55 if mode=="HIDDEN_COMMON_CLOCK_BIAS" else -.6
        delay=1.35*x+clock+(alias-1.35)*x+rng.uniform(-.12,.12,n)
    cue=rng.choice([-1,1],n);response=rng.choice([-1,1],(n,len(lags)))
    if mode!="RANDOM":
        direction=-1 if mode in ("RETROCAUSAL","HIDDEN_CUE_LEAKAGE") else 1
        j=int(rng.choice(np.flatnonzero(lags*direction>0)));response[:,j]=cue*np.where(rng.random(n)<.94,1,-1)
    return {"SOURCE":{"geometry_ms":geometry.tolist(),"delay_ms":delay.tolist(),"cue":cue.tolist(),"response":response.tolist()},"GAIN":{"offset_ms":ref1.tolist()},"EXTERNAL":{"offset_ms":ref2.tolist()}}
def pack(data,session,reg,manifest,keys,other,mode):
    out={}
    for r in roles:
        body={"schema":"janus.synthetic.temporal.measurement.v1","session":session,"role":r,"key":keys[r][2],"registry":c1.cid(reg),"provenance":c1.cid(manifest),"payload":dig(data[r])}
        priv=other[0] if mode=="WRONG_SIGNATURE" and r=="GAIN" else keys[r][0]
        out[r]={"payload":data[r],"certificate":c1.sign(body,priv)}
    return out
def verify(pack,session,chain,manifest,keys,pubs,authority):
    prev=None
    for reg in chain:
        check(bridge.registry_ok(reg,prev,pubs,authority),"REGISTRY_CHAIN");prev=reg
    reg=chain[-1];bridge.provenance(manifest,reg,pubs,authority)
    check(set(pack)==set(roles),"MISSING_ROLE")
    out={}
    for r in roles:
        kid=keys[r][2];e=pack[r]["certificate"];data=pack[r]["payload"]
        check(reg["body"]["keys"].get(kid) is True,"REVOKED_REFERENCE")
        check(c1.authentic(e,pubs[kid])=="OK","SIGNATURE")
        check(e["body"]=={"schema":"janus.synthetic.temporal.measurement.v1","session":session,"role":r,"key":kid,"registry":c1.cid(reg),"provenance":c1.cid(manifest),"payload":dig(data)},"BINDING")
        out[r]=data
    return out
def classify(data):
    src=data["SOURCE"];x=np.asarray(src["geometry_ms"],float);t=np.asarray(src["delay_ms"],float)
    b1=np.asarray(data["GAIN"]["offset_ms"],float);b2=np.asarray(data["EXTERNAL"]["offset_ms"],float)
    u=np.asarray(src["cue"]);v=np.asarray(src["response"])
    check(all(z.shape==(n,) and np.isfinite(z).all() for z in (x,t,b1,b2,u)) and v.shape==(n,len(lags)) and np.isin(u,[-1,1]).all() and np.isin(v,[-1,1]).all(),"ARRAY")
    disagreement=float(np.max(abs(b1-b2)));check(disagreement<=p["clock_reference_max_disagreement_ms"],"CLOCK_DISAGREEMENT")
    b=(b1+b2)/2
    r=np.mean(u[:,None]*v,axis=0)
    bounds=np.minimum(1,2*len(lags)*np.exp(-n*r*r/2))
    j=np.flatnonzero(bounds<.005)
    diag={"clock_disagreement_ms":disagreement,"signed_correlations":r.tolist(),"union_bounds":bounds.tolist()}
    if len(j)==0:return "RANDOM",diag
    if len(j)!=1:return HOLD,{**diag,"reason":"MULTIPLE_SIGNIFICANT_LAGS"}
    j=int(j[0]);lag=int(lags[j]);diag["signed_lag_ms"]=lag
    i0=int(np.argmin(x));i1=int(np.argmax(x));dx=float(x[i1]-x[i0]);dy=float((t-b)[i1]-(t-b)[i0])
    check(dx>.1,"GEOMETRY_LEVER_ARM")
    er=2*(p["timestamp_jitter_bound_ms"]+p["clock_error_bound_ms"]);ge=2*p["geometry_error_ms"]
    corners=[(dy+e)/(dx+g) for e in (-er,er) for g in (-ge,ge)];lo,hi=min(corners),max(corners)
    diag["slope_interval"]=[lo,hi];amp=max(abs(float(np.median(b))),float(np.ptp(b)))
    if lo>1 and lag>0:return ("INSTRUMENTAL" if amp>2 else "CAUSAL" if amp<.5 else HOLD),diag
    if lo>0 and hi<1 and lag>0 and amp<.5:return "SUPERLUMINAL",diag
    if hi<0 and lag<0 and amp<.5:return "RETROCAUSAL",diag
    return HOLD,{**diag,"reason":"TIMING_AND_LAG_NOT_CONSISTENT"}
def session_exam(data,session,chain,manifest,keys,pubs,authority,other,mode):
    packet=pack(data,session,chain[-1],manifest,keys,other,mode)
    try:return classify(verify(packet,session,chain,manifest,keys,pubs,authority))
    except (ValueError,RuntimeError,KeyError,TypeError) as e:return HOLD,{"reason":str(e)}
def main():
    rows=[]
    with tempfile.TemporaryDirectory() as td:
        d=pathlib.Path(td);keys={r:c1.key(d,r) for r in roles};auth=c1.key(d,"authority");other=c1.key(d,"other")
        pubs={v[2]:v[1] for v in [*keys.values(),auth,other]};yes=dict.fromkeys(roles,True)
        r1=bridge.signed_registry(keys,auth,None,yes);r2=bridge.signed_registry(keys,auth,r1,{**yes,"EXTERNAL":False})
        m1=bridge.manifest(r1,keys,auth);mshared=bridge.manifest(r1,keys,auth,"shared");mrev=bridge.manifest(r2,keys,auth)
        for seed in p["seeds"]:
            rng=np.random.default_rng(seed)
            for mode in p["scenarios"]:
                for i in range(p["cases_per_scenario_per_seed"]):
                    chain=[r1,r2] if mode=="REVOKED_REFERENCE" else [r1]
                    manifest=mrev if mode=="REVOKED_REFERENCE" else mshared if mode=="SHARED_LINEAGE" else m1
                    observations=[make(rng,mode) for _ in range(p["sessions"])]
                    v=[session_exam(o,f"{seed}:{mode}:{i}:{s}",chain,manifest,keys,pubs,auth[2],other,mode) for s,o in enumerate(observations)]
                    dec=v[0][0] if v[0][0]==v[1][0] else HOLD
                    rows.append({"seed":seed,"case":mode,"decision":dec,"observation_sha256":dig(observations),"diagnostics":[z[1] for z in v]})
    stats={}
    for mode in p["scenarios"]:
        a=[r for r in rows if r["case"]==mode];stats[mode]={k:sum(z["decision"]==k for z in a) for k in (*labels,HOLD)}
    clean=[r for r in rows if r["case"] in labels];good=sum(r["case"]==r["decision"] for r in clean)
    visible=("FALSE_CLOCK_REFERENCE","STALE_DRIFT_REFERENCE","SHARED_LINEAGE","REVOKED_REFERENCE","WRONG_SIGNATURE","WRONG_LAG_SIGN")
    false_exotic=sum(r["case"] in ("CAUSAL","INSTRUMENTAL","RANDOM") and r["decision"] in ("SUPERLUMINAL","RETROCAUSAL") for r in clean)
    hidden=[r for r in rows if r["case"].startswith("HIDDEN_")]
    gates={"clean_accuracy":good/len(clean)>=p["gates"]["clean_accuracy_min"],"visible_faults_hold":all(r["decision"]==HOLD for r in rows if r["case"] in visible),"clean_false_exotic":false_exotic==0,"tracked_drift_correct":all(r["decision"]=="INSTRUMENTAL" for r in rows if r["case"]=="TRACKED_DRIFT")}
    out={"schema":"janus.uap.temporal_immunity.result.v1","status":"SYNTHETIC_DIAGNOSTIC_PASS__PHYSICAL_HOLD" if all(gates.values()) else "SYNTHETIC_DIAGNOSTIC_FAIL__HOLD","contract_sha256":hashlib.sha256(P.read_bytes()).hexdigest(),"total":len(rows),"clean_correct":good,"clean_total":len(clean),"visible_total":sum(r["case"] in visible for r in rows),"visible_hold":sum(r["case"] in visible and r["decision"]==HOLD for r in rows),"hidden_total":len(hidden),"hidden_wrong_exotic":sum(r["decision"] in ("SUPERLUMINAL","RETROCAUSAL") for r in hidden),"stats":stats,"gates":gates,"rows":rows,"scope":"synthetic signed references; not real independent clocks or actual future intervention","physical_admission":False,"live_cortex_write":False,"production":False}
    O.write_text(json.dumps(out,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:v for k,v in out.items() if k!="rows"},sort_keys=True),flush=True)
    if not all(gates.values()):raise SystemExit(1)
if __name__=="__main__":main()
