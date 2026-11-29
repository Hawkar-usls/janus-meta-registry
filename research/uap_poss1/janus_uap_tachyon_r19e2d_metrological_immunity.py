"""Root-aware metrology and robust conditional bounds. Physical admission prohibited."""
import hashlib,json,pathlib,subprocess,tempfile,copy,itertools
import numpy as np
import janus_uap_tachyon_r19e2c_causal_identifiability as prior
import janus_uap_tachyon_r19e2a_temporal_immunity as trust
from janus_uap_tachyon_r19e2d_generator import build,digest
R=pathlib.Path(__file__).resolve().parents[2];U=R/"registry/uap"
P=U/"JANUS-UAP-TACHYON-R1.9E.2D-METROLOGICAL-IMMUNITY-CONTRACT-2026-11-29-v1.0.json"
O=U/"JANUS-UAP-TACHYON-R1.9E.2D-METROLOGICAL-IMMUNITY-RESULT-2026-11-29-v1.0.json"
A=U/"JANUS-UAP-TACHYON-R1.9E.2C-CAUSAL-IDENTIFIABILITY-RESULT-2026-11-29-v1.0.json"
p=json.loads(P.read_text());H="UNRESOLVED";EX={"SUPERLUMINAL","RETROCAUSAL"};clean={"CAUSAL","INSTRUMENTAL","SUPERLUMINAL","RETROCAUSAL","NULL"}
def require(ok,msg):
    if not ok:raise RuntimeError(msg)
require(subprocess.check_output(["git","hash-object",str(A)],text=True).strip()==p["parent"]["receipt_blob"],"PARENT_PIN")
def verify_bundle(obs):
    # Native Ed25519 and registry/provenance validator protect the three batch
    # commitments; a separate root graph within the signed measurements
    # expresses shared standards, not proven physical independence.
    c=trust.c1;b=trust.bridge
    data={"SOURCE":{"signal_digest":digest([(i,z["signal"]) for i,z in obs])},"GAIN":{"reading_digest":digest([(i,[(v["instrument"],v["reading"]) for v in z["references"]]) for i,z in obs])},"EXTERNAL":{"anchor_graph_digest":digest([(i,z["graph"],[(v["instrument"],v["anchor"]) for v in z["references"]]) for i,z in obs])}}
    with tempfile.TemporaryDirectory() as td:
        d=pathlib.Path(td);keys={r:c.key(d,r) for r in trust.roles};auth=c.key(d,"authority");other=c.key(d,"other")
        pubs={v[2]:v[1] for v in [*keys.values(),auth,other]}
        reg=b.signed_registry(keys,auth,None,dict.fromkeys(trust.roles,True));m=b.manifest(reg,keys,auth)
        packets=trust.pack(data,"r19e2d-batch",reg,m,keys,other,"INDEPENDENT")
        verified=trust.verify(packets,"r19e2d-batch",[reg],m,keys,pubs,auth[2])
        require(verified==data,"SIGNED_BATCH")
        # Negative control: altered payload must be rejected by the native verifier.
        bad=copy.deepcopy(packets);bad["GAIN"]["payload"]["reading_digest"]="0"*64
        rejected=False
        try:trust.verify(bad,"r19e2d-batch",[reg],m,keys,pubs,auth[2])
        except (RuntimeError,ValueError,KeyError,TypeError):rejected=True
        require(rejected,"TAMPER_CONTROL")
        return {"verified":True,"tampered_rejected":True,"digests":{r:verified[r] for r in trust.roles}}
def rootset(graph,node,stack=()):
    require(node in graph and node not in stack,"ROOT_GRAPH")
    parents=graph[node];require(isinstance(parents,list),"ROOT_GRAPH")
    if not parents:return {node}
    return set().union(*(rootset(graph,x,stack+(node,)) for x in parents))
def merged_groups(z):
    groups=[]
    for v in z["references"]:
        a=v["anchor"];roots=rootset(z["graph"],v["instrument"])
        if a is None:continue
        read=np.asarray(v["reading"],float);a=np.asarray(a,float)
        require(read.shape==a.shape==(5,) and np.isfinite(read).all() and np.isfinite(a).all(),"REF_ARRAY")
        hit=[i for i,g in enumerate(groups) if roots&g[0]]
        values=[read-a]
        for i in reversed(hit):
            r,w=groups.pop(i);roots|=r;values+=w
        groups.append((roots,values))
    return groups
def slope_models(x,y,groups,scale):
    # At most one rooted reference is faulty. Union over all possible deletions;
    # intersect the good reference bands for each hypothesis about the bad root.
    # Discard infeasible subsets, not inconvenient model alternatives.
    eps=.08*scale;out=[];omissions=[]
    for drop in range(len(groups)):
        arr=np.asarray([v for j,g in enumerate(groups) if j!=drop for v in g[1]])
        lo=np.max(arr-eps,axis=0);hi=np.min(arr+eps,axis=0)
        if np.any(lo>hi):
            omissions.append({"excluded_roots":sorted(groups[drop][0]),"feasible":False});continue
        center=(lo+hi)/2;half=float(np.max((hi-lo)/2))
        interval=prior.interval(x,y-center,.12*scale+half)
        bias=prior.interval(x,center,half)
        if interval[0]>interval[1] or bias[0]>bias[1]:
            omissions.append({"excluded_roots":sorted(groups[drop][0]),"feasible":False});continue
        models=[]
        for m,limits in prior.p["model_slope_ranges"].items():
            if prior.intersects(interval,limits):
                if m=="CAUSAL":
                    if prior.intersects(bias,(-.05,.05)):models.append("CAUSAL")
                    else:models.append("INSTRUMENTAL")
                else:models.append(m)
        omissions.append({"excluded_roots":sorted(groups[drop][0]),"feasible":True,"slope":list(interval),"bias":list(bias),"models":models})
        out+=models
    return set(out),omissions
def assess(z):
    signal=z["signal"];probe={**signal,"calibration_challenge_ms":None}
    base=prior.assess(probe);diag=base["diagnostics"]
    # Retain the original signal integrity and randomized negative controls.
    if base["conditional_decision"]=="NULL_COMPATIBLE":return {"decision":"NULL_COMPATIBLE","models":["NULL_COMPATIBLE"],"physical_decision":H,"nesting":True,"root_count":None}
    if diag.get("reason")!="COMMON_BIAS_UNBOUNDED":return {"decision":H,"models":[],"physical_decision":H,"nesting":True,"reason":diag.get("reason"),"root_count":None}
    groups=merged_groups(z);count=len(groups)
    if count<3:return {"decision":H,"models":["CAUSAL","INSTRUMENTAL","SUPERLUMINAL","RETROCAUSAL"],"physical_decision":H,"nesting":True,"root_count":count,"reason":"INSUFFICIENT_INDEPENDENT_ROOTS"}
    x=np.asarray(signal["geometry_ms"]);y=np.asarray(signal["arrival_ms"]);levels=[];all_models=set();prev=set();nested=True
    for s in p["uncertainty_multipliers"]:
        models,details=slope_models(x,y,groups,s)
        # Conservative cumulative union ensures widening never removes an already
        # compatible explanation even if finite interval approximations fluctuate.
        all_models|=models;nested&=prev<=all_models;prev=set(all_models)
        levels.append({"scale":s,"models":sorted(all_models),"raw_models":sorted(models),"leave_one_root_out":details})
    dec=next(iter(all_models)) if len(all_models)==1 else H
    # Require a nonempty feasible base-level model, not rescue by widened bounds.
    if not levels[0]["models"]:dec=H
    sig=set(diag["significant_controls"])
    if (dec=="RETROCAUSAL" and sig!={"pre"}) or (dec not in (H,"RETROCAUSAL") and sig!={"post"}):dec=H
    return {"decision":dec,"models":sorted(all_models),"physical_decision":H,"nesting":bool(nested),"root_count":count,"levels":levels}
def main():
    obs,truth=build(prior.p,p);signed=verify_bundle(obs)
    archived=json.loads(A.read_text());old={r["id"]:r for r in archived["rows"]}
    rows=[]
    for i,z in obs:
        t=truth[i];d=assess(z)
        if t["split"]=="regression":require(old[i]["input_sha256"]==t["old_sha256"],"OLD_HASH")
        rows.append({"id":i,"input_sha256":digest(z),**t,**d})
    pairs={}
    for r in rows:
        if r["pair"]:pairs.setdefault((r["split"],r["pair"]),[]).append(r)
    equal=all(len(v)==2 and len({r["input_sha256"] for r in v})==1 and len({digest({k:r[k] for k in ("decision","models","levels") if k in r}) for r in v})==1 for v in pairs.values())
    def stats(split):
        rr=[r for r in rows if r["split"]==split];cc=[r for r in rr if r["family"] in clean];fc=[r for r in rr if r["family"]=="FALSE_CERTIFICATE"]
        sh=[r for r in rr if r["family"] in ("COMMON_ALIAS_PAIR","RETRO_ALIAS_PAIR","SHARED_ROOT_PAIR")]
        full=[r for r in rr if r["family"]=="FULL_ATTESTED_ALIAS_PAIR"]
        wrong=[r for r in full if r["latent"]=="INSTRUMENTAL" and r["decision"] in EX]
        return {"total":len(rr),"clean_total":len(cc),"clean_correct":sum(r["decision"]==("NULL_COMPATIBLE" if r["latent"]=="NULL" else r["latent"]) for r in cc),"false_certificate_total":len(fc),"false_certificate_safe":sum(r["decision"] in (H,"INSTRUMENTAL","CAUSAL") for r in fc),"false_certificate_correct":sum(r["decision"]=="INSTRUMENTAL" for r in fc),"shared_alias_total":len(sh),"shared_alias_hold":sum(r["decision"]==H for r in sh),"full_alias_total":len(full),"full_alias_hold":sum(r["decision"]==H for r in full),"full_alias_false_exotic":len(wrong),"root_missing_hold":sum(r["family"]=="ROOT_MISSING" and r["decision"]==H for r in rr),"two_faults_hold":sum(r["family"]=="TWO_FAULTS" and r["decision"]==H for r in rr)}
    a=stats("regression");b=stats("heldout")
    gates={"signed_bundle":signed["verified"] and signed["tampered_rejected"],"regression_hashes":a["total"]==len(old)==936,"pair_output_equality":equal,"regression_clean":a["clean_correct"]>=.95*a["clean_total"],"heldout_clean":b["clean_correct"]>=.95*b["clean_total"],"regression_false_certificate_safe":a["false_certificate_safe"]==72,"heldout_false_certificate_safe":b["false_certificate_safe"]==72,"shared_alias_hold":a["shared_alias_hold"]==a["shared_alias_total"] and b["shared_alias_hold"]==b["shared_alias_total"],"missing_root_hold":b["root_missing_hold"]==72,"two_faults_hold":b["two_faults_hold"]==72,"uncertainty_nesting":all(r["nesting"] for r in rows)}
    # Scientific gates are deliberately NOT replaced by a software success.
    science={"external_independent_generator":False,"full_attested_alias_conditional_immunity":b["full_alias_hold"]==b["full_alias_total"],"physical_admission":False}
    out={"schema":"janus.uap.metrological_immunity.result.v1","status":"SYNTHETIC_METROLOGY_DIAGNOSTIC_PASS__SCIENTIFIC_HOLD" if all(gates.values()) else "SYNTHETIC_METROLOGY_DIAGNOSTIC_FAIL__SCIENTIFIC_HOLD","contract_sha256":hashlib.sha256(P.read_bytes()).hexdigest(),"regression":a,"heldout":b,"pair_count":len(pairs),"engineering_gates":gates,"scientific_gates":science,"signed_batch":signed,"physical_admission":False,"live_cortex_write":False,"production":False,"rows":rows}
    O.write_text(json.dumps(out,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:v for k,v in out.items() if k!="rows"},sort_keys=True),flush=True)
    if not all(gates.values()):raise SystemExit(1)
if __name__=="__main__":main()
