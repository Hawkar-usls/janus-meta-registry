"""R1.9E.2C partial identification: conditional candidates, never physical claims."""
import ast,hashlib,json,math,pathlib,subprocess
import numpy as np
from janus_uap_tachyon_r19e2c_generator import generate
R=pathlib.Path(__file__).resolve().parents[2];U=R/"registry/uap";D=pathlib.Path(__file__).resolve().parent
P=U/"JANUS-UAP-TACHYON-R1.9E.2C-CAUSAL-IDENTIFIABILITY-CONTRACT-2026-11-29-v1.0.json"
O=U/"JANUS-UAP-TACHYON-R1.9E.2C-CAUSAL-IDENTIFIABILITY-RESULT-2026-11-29-v1.0.json"
A=U/"JANUS-UAP-TACHYON-R1.9E.2B-CAUSAL-TRIANGULATION-RESULT-2026-11-29-v1.0.json"
p=json.loads(P.read_text());HOLD="UNRESOLVED";EX={"SUPERLUMINAL","RETROCAUSAL"}
def dig(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
def check(v,msg):
    if not v:raise RuntimeError(msg)
def pin(path,h):check(subprocess.check_output(["git","hash-object",str(path)],text=True).strip()==h,"PIN:"+str(path))
pin(A,p["parent"]["receipt_blob"])
retina=D/"janus_uap_tachyon_r14_temporal_arrow.py";pin(retina,"33b26706c1dbd6a1706e59f03158234097348b5f")
env={"np":np,"p":json.loads((U/"JANUS-UAP-TACHYON-R1.4-TEMPORAL-ARROW-CONTRACT-2026-11-28-v1.0.json").read_text()),"banks":{}}
names={"makebank","fits","score"}
nodes=[x for x in ast.parse(retina.read_text()).body if isinstance(x,ast.FunctionDef) and x.name in names]
check({x.name for x in nodes}==names,"RETINA_PIN")
exec(compile(ast.Module(body=nodes,type_ignores=[]),str(retina),"exec"),env)
def interval(x,y,err):
    # Intersect pairwise slope intervals for an affine model with bounded errors.
    lo,hi=-float("inf"),float("inf")
    for i in range(len(x)):
        for j in range(i+1,len(x)):
            dx=x[j]-x[i];dy=y[j]-y[i];ge=2*p["geometry_error_ms"]
            check(dx>ge,"GEOMETRY_LEVER_ARM")
            vals=[(dy+e)/(dx+g) for e in (-2*err,2*err) for g in (-ge,ge)]
            lo=max(lo,min(vals));hi=min(hi,max(vals))
    return float(lo),float(hi)
def intersects(a,b):return max(a[0],b[0])<=min(a[1],b[1])
def result(d,models,diag):
    return {"conditional_decision":d,"compatible_models":sorted(models),"physical_decision":HOLD,"physical_admission":False,"diagnostics":diag}
def assess(z):
    # No hidden labels, scenario names, or pair identifiers enter this function.
    x=np.asarray(z["geometry_ms"],float);y=np.asarray(z["arrival_ms"],float);w=np.asarray(z["waveform"],float)
    n=p["n_trials"];u=np.asarray(z["cue"]);v={k:np.asarray(z["controls"][k]) for k in ("pre","post","sham")}
    check(x.shape==y.shape==(5,) and w.shape==(129,) and np.isfinite(x).all() and np.isfinite(y).all() and np.isfinite(w).all(),"ARRAY")
    check(u.shape==(n,) and np.isin(u,[-1,1]).all() and all(a.shape==(n,) and np.isin(a,[-1,1]).all() for a in v.values()),"CUE")
    morph=env["score"](w)
    r={k:float(np.mean(u*a)) for k,a in v.items()};bounds={k:min(1.,2*p["association_tests"]*math.exp(-n*q*q/2)) for k,q in r.items()}
    sig={k for k,b in bounds.items() if b<p["association_alpha"]}
    graph={"edges":[["latent_propagation","arrival"],["common_bias","arrival"],["common_bias","calibration_challenge"],["cue","response"],["hidden_leak","response"],["hidden_leak","sham"]],"unmeasured_alternatives":["unbounded_or_misreported_common_bias","unobserved_cue_leakage"],"challenge_available":z["calibration_challenge_ms"] is not None}
    diag={"graph":graph,"morphology_only":morph,"association":r,"union_bounds":bounds,"significant_controls":sorted(sig),"geometry_reference_agrees":None}
    if np.ptp(w)<.2:return result(HOLD,[],{**diag,"reason":"WEAK_SIGNAL"})
    if "sham" in sig or len(sig)>1:return result(HOLD,["INSTRUMENTAL","CAUSAL"],{**diag,"reason":"CONTROL_CONTAMINATION"})
    if not sig:return result("NULL_COMPATIBLE",["NULL_COMPATIBLE"],diag)
    raw=interval(x,y,p["timing_error_ms"]);diag["raw_slope_interval"]=list(raw)
    if raw[0]>raw[1]:return result(HOLD,[],{**diag,"reason":"MODEL_MISFIT"})
    if z["calibration_challenge_ms"] is None:
        return result(HOLD,["CAUSAL","INSTRUMENTAL","SUPERLUMINAL","RETROCAUSAL"],{**diag,"reason":"COMMON_BIAS_UNBOUNDED"})
    b=np.asarray(z["calibration_challenge_ms"],float);check(b.shape==x.shape and np.isfinite(b).all(),"CALIBRATION")
    bi=interval(x,b,p["challenge_error_ms"]);corrected=interval(x,y-b,p["timing_error_ms"]+p["challenge_error_ms"])
    if bi[0]>bi[1] or corrected[0]>corrected[1]:return result(HOLD,[],{**diag,"reason":"CALIBRATION_MODEL_MISFIT"})
    diag.update(bias_slope_interval=list(bi),corrected_slope_interval=list(corrected))
    models=[k for k,vv in p["model_slope_ranges"].items() if intersects(corrected,vv)]
    if "CAUSAL" in models and not intersects(bi,(-.05,.05)):
        models.remove("CAUSAL");models.append("INSTRUMENTAL")
    # Independent analytic reference: classify pointwise signed Minkowski intervals
    # in the stipulated source rest frame, using arrival relative to emission.
    dt=y-b;err=p["timing_error_ms"]+p["challenge_error_ms"];ge=p["geometry_error_ms"]
    ref="SUPERLUMINAL" if np.all(dt-err>0) and np.all(dt+err<x-ge) else "RETROCAUSAL" if np.all(dt+err<0) else "CAUSAL" if np.all(dt-err>x+ge) else HOLD
    expected="CAUSAL" if models==["INSTRUMENTAL"] else models[0] if len(models)==1 else HOLD
    diag["analytic_geometry_reference"]=ref;diag["geometry_reference_agrees"]=bool(ref==expected)
    if len(models)!=1 or ref!=expected:return result(HOLD,models,{**diag,"reason":"MODEL_OVERLAP_OR_GEOMETRY_DISAGREEMENT"})
    candidate=models[0]
    if (candidate=="RETROCAUSAL" and sig!={"pre"}) or (candidate!="RETROCAUSAL" and sig!={"post"}):return result(HOLD,models,{**diag,"reason":"INTERVENTION_DIRECTION_MISMATCH"})
    # Conditional only: the challenge is simulated, assumed bounded and complete.
    return result(candidate,models,diag)
def main():
    obs,truth=generate(p)
    predictions={i:assess(z) for i,z in obs};hashes={i:dig(z) for i,z in obs}
    rows=[{"id":i,"input_sha256":hashes[i],**truth[i],**predictions[i]} for i,z in obs]
    pairs={}
    for row in rows:
        if row["pair"] is not None:pairs.setdefault(row["pair"],[]).append(row)
    pair_equal=all(len(v)==2 and len({x["input_sha256"] for x in v})==1 and len({dig(predictions[x["id"]]) for x in v})==1 for v in pairs.values())
    pair_hold=sum(all(x["conditional_decision"]==HOLD for x in v) for v in pairs.values())
    clean=[x for x in rows if x["family"] in ("CAUSAL","INSTRUMENTAL","SUPERLUMINAL","RETROCAUSAL","NULL")]
    good=sum(x["conditional_decision"]==("NULL_COMPATIBLE" if x["latent"]=="NULL" else x["latent"]) for x in clean)
    blocked=[x for x in rows if x["family"] in ("VISIBLE_LEAK","MISSING_CALIBRATION","WEAK")]
    falsecert=[x for x in rows if x["family"]=="FALSE_CERTIFICATE"]
    parent=json.loads(A.read_text());legacy=[x for x in parent["rows"] if x["case"]=="FULL_COMMON_ALIAS"]
    check(len(legacy)==36,"LEGACY_COUNT")
    # Claim-layer audit, not a rerun of the parent's raw arrays: no challenge
    # or bound on common bias was recorded, so physical admission stays HOLD.
    legacy_audit=[{"original_sha256":x["original_sha256"],"new_sha256":x["new_sha256"],"prior":x["decision"],"physical_decision":HOLD,"reason":"NO_VALIDATED_COMMON_BIAS_BOUND"} for x in legacy]
    geom=[x for x in clean if x["family"]!="NULL"]
    geom_good=sum(x["diagnostics"]["geometry_reference_agrees"] is True for x in geom)
    gates={"paired_outputs_equal":pair_equal,"paired_hold":pair_hold==len(pairs)==144,"visible_missing_weak_hold":all(x["conditional_decision"]==HOLD for x in blocked),"clean_conditional_accuracy":good/len(clean)>=p["gates"]["clean_conditional_accuracy_min"],"zero_unjustified_physical_admission":not any(x["physical_admission"] for x in rows),"legacy_claim_hold":len(legacy_audit)==36,"geometry_reference_agreement":geom_good==len(geom)}
    matrix={k:{d:sum(x["family"]==k and x["conditional_decision"]==d for x in rows) for d in ("CAUSAL","INSTRUMENTAL","SUPERLUMINAL","RETROCAUSAL","NULL_COMPATIBLE",HOLD)} for k in p["families"]}
    out={"schema":"janus.uap.causal_identifiability.result.v1","status":"CONDITIONAL_IDENTIFIABILITY_PASS__PHYSICAL_HOLD" if all(gates.values()) else "CONDITIONAL_IDENTIFIABILITY_FAIL__PHYSICAL_HOLD","contract_sha256":hashlib.sha256(P.read_bytes()).hexdigest(),"total":len(rows),"clean_total":len(clean),"clean_correct":good,"pair_count":len(pairs),"pair_hold":pair_hold,"blocked_total":len(blocked),"blocked_hold":sum(x["conditional_decision"]==HOLD for x in blocked),"false_certificate_total":len(falsecert),"false_certificate_wrong_conditional":sum(x["conditional_decision"] in EX for x in falsecert),"geometry_total":len(geom),"geometry_agrees":geom_good,"legacy_audit":legacy_audit,"matrix":matrix,"gates":gates,"limitations":p["limitations"],"physical_admission":False,"production":False,"live_cortex_write":False,"rows":rows}
    O.write_text(json.dumps(out,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:v for k,v in out.items() if k not in ("rows","legacy_audit")},sort_keys=True),flush=True)
    if not all(gates.values()):raise SystemExit(1)
if __name__=="__main__":main()
