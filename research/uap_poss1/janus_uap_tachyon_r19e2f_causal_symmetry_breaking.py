"""Synthetic symmetry breaking; conditional identifiability is not physical evidence."""
import gzip,hashlib,itertools,json,math,pathlib,subprocess
import numpy as np
from scipy.optimize import linprog
import janus_uap_tachyon_r19e2e_reference_independence as E
from janus_uap_tachyon_r19e2f_operator_generator import generate
R=pathlib.Path(__file__).resolve().parents[2];U=R/"registry/uap";D=pathlib.Path(__file__).resolve().parent
P=U/"JANUS-UAP-TACHYON-R1.9E.2F-CAUSAL-SYMMETRY-BREAKING-CONTRACT-2026-11-29-v1.0.json"
O=U/"JANUS-UAP-TACHYON-R1.9E.2F-CAUSAL-SYMMETRY-BREAKING-RESULT-2026-11-29-v1.0.json"
A=U/"r19e2f-symmetry-archive"
p=json.loads(P.read_text());H="UNRESOLVED";EX={"SUPERLUMINAL","NEGATIVE_TIME"}
def canon(z):return json.dumps(z,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def sha(z):return hashlib.sha256(z).hexdigest()
def dig(z):return sha(canon(z))
def require(v,msg):
    if not v:raise RuntimeError(msg)
def pin(path,h):require(subprocess.check_output(["git","hash-object",str(path)],text=True).strip()==h,"PIN:"+str(path))
pin(D/"janus_uap_tachyon_r19e2e_reference_independence.py",p["parent"]["reference_source_blob"])
pin(U/"JANUS-UAP-TACHYON-R1.9E.2E-REFERENCE-INDEPENDENCE-RESULT-2026-11-29-v1.0.json",p["parent"]["receipt_blob"])
def rank_info(M):
    _,v,V=np.linalg.svd(M,full_matrices=True);r=int(np.sum(v>p["rank_tolerance"]*max(1.,v[0])))
    null=V[r:,:];target=float(np.linalg.norm(null[:,0]))
    return {"rank":r,"dimension":M.shape[1],"target_null_projection":target,"target_identifiable":bool(target<1e-8),"singular_values":v.tolist()}
def blocks(z):
    x=np.asarray(z["geometry_ms"],float);y=np.asarray(z["base"],float)
    require(x.shape==y.shape==(5,) and np.isfinite(x).all() and np.isfinite(y).all() and np.all(np.diff(x)>0),"GEOMETRY")
    def mat(*columns):
        a=np.zeros((len(x),8))
        for index,v in columns:a[:,index]=v
        return a
    def band(M,y,e):
        y=np.asarray(y,float);require(y.shape==x.shape and np.isfinite(y).all(),"ARRAY")
        return M,y,np.full(len(x),e)
    e=p["errors_ms"];base=band(mat((0,x),(1,x),(2,1)),y,e["base"]);groups=[];morph=[];methods=set()
    for lane in z["lanes"]:
        kind=lane["method"];require(kind not in methods,"DUPLICATE_METHOD");methods.add(kind)
        roots=E.rootset(z["root_graph"],lane["node"]);m=lane["measurement"]
        if kind=="REVERSAL":
            B=band(mat((0,-x),(1,x),(2,1),(3,x)),m["arrival"],e["reversal"]);j=3
        elif kind=="PATH":
            B=band(mat((0,x),(4,x),(5,1)),m["arrival"],e["path"]);j=4
        elif kind=="WAVEFORM":
            em=np.asarray(m["emission"],float);ar=np.asarray(m["arrival_waveform"],float);require(em.shape==ar.shape==(5,161) and m["sample_ms"]==.5 and np.isfinite(em).all() and np.isfinite(ar).all(),"WAVEFORM")
            delays=[];quality=[];usable=True
            for a,b in zip(em,ar):
                a=a-a.mean();b=b-b.mean()
                den=np.linalg.norm(a)*np.linalg.norm(b)
                if den<1e-10:usable=False;break
                q=np.correlate(b,a,"full")/den;i=int(np.argmax(q));delays.append((i-160)*.5);quality.append(float(q[i]))
            # Actual frozen RETINA R1.4 morphology function, independent of delay decision.
            morph=E.D.prior.env["score"](ar[2,16:145])
            if not usable or min(quality)<.8 or np.ptp(em)<200 or np.ptp(ar)<200:
                continue
            B=band(mat((0,x),(6,x),(7,1)),delays,e["waveform"]);j=6
        else:raise RuntimeError("METHOD")
        payload=[B]
        if lane["control"] is not None:payload.append(band(mat((j,x)),lane["control"],e["control"]))
        hit=[i for i,g in enumerate(groups) if roots&g[0]]
        for i in reversed(hit):
            r,w=groups.pop(i);roots|=r;payload+=w
        groups.append((roots,payload))
    return base,groups,morph
def solve(bands,scale):
    M=np.vstack([b[0] for b in bands]);y=np.concatenate([b[1] for b in bands]);eps=scale*np.concatenate([b[2] for b in bands])
    A=np.vstack((M,-M));B=np.concatenate((y+eps,-y+eps));c=np.zeros(8);c[0]=1.
    bounds=[tuple(p["model"]["s_bounds"])]+[(None,None)]*7
    lo=linprog(c,A_ub=A,b_ub=B,bounds=bounds,method="highs")
    if lo.status==2:return None
    require(lo.success,"LP_MIN:"+lo.message)
    hi=linprog(-c,A_ub=A,b_ub=B,bounds=bounds,method="highs");require(hi.success,"LP_MAX:"+hi.message)
    return [float(lo.x[0]),float(hi.x[0])]
def compatible(iv):
    l,h=iv;m=p["decision_margin"];out=set()
    if h>=1-m:out.add("ORDINARY")
    if l<=1+m and h>=-m:out.add("SUPERLUMINAL")
    if l<=m:out.add("NEGATIVE_TIME")
    return out
def assess(z):
    base,groups,morph=blocks(z);n=len(groups);u=np.asarray(z["cue"]);N=p["association"]["n"]
    require(u.shape==(N,) and np.isin(u,[-1,1]).all(),"CUE")
    stats={}
    for k in ("pre","post","sham"):
        v=np.asarray(z["controls"][k]);require(v.shape==(N,) and np.isin(v,[-1,1]).all(),"CONTROL")
        r=float(np.mean(u*v));stats[k]=min(1.,2*p["association"]["tests"]*math.exp(-N*r*r/2))
    sig={k for k,v in stats.items() if v<p["association"]["alpha"]}
    sets={};levels=[];base_rank=rank_info(base[0]);full_rank=rank_info(np.vstack([base[0]]+[v[0] for g in groups for v in g[1]]))
    for f in (0,1,3):
        count=max(0,n-f)
        for scale in p["scales"]:
            models=set();receipts=[]
            for keep in itertools.combinations(range(n),count):
                bands=[base]+[v for i in keep for v in groups[i][1]]
                iv=solve(bands,scale)
                if iv is None:continue
                rank=rank_info(np.vstack([v[0] for v in bands]));models|=compatible(iv)
                receipts.append({"roots":[sorted(groups[i][0]) for i in keep],"slope_interval":iv,"rank":rank})
            sets[f,scale]=models;levels.append({"fault_budget":f,"scale":scale,"models":sorted(models),"feasible":receipts})
    nested=all(sets[f,a]<=sets[f,b] for f in (0,1,3) for a,b in zip(p["scales"],p["scales"][1:])) and all(sets[a,s]<=sets[b,s] for s in p["scales"] for a,b in ((0,1),(1,3)))
    l=next(v for v in levels if v["fault_budget"]==1 and v["scale"]==4)
    model=sets[1,4];bounded=next(iter(model)) if len(model)==1 and sets[1,1] and l["feasible"] and all(q["rank"]["target_identifiable"] for q in l["feasible"]) else H
    if (bounded=="NEGATIVE_TIME" and sig!={"pre"}) or (bounded in ("ORDINARY","SUPERLUMINAL") and sig!={"post"}):bounded=H
    if not sig:bounded="NULL_COMPATIBLE"
    robust=next(iter(sets[3,4])) if len(sets[3,4])==1 and bounded in sets[3,4] and sig else H
    if bounded=="NULL_COMPATIBLE":robust="NULL_COMPATIBLE"
    # Analytic geometry only: sign of interval on the stipulated frame.
    # A negative time coordinate is not itself proof of retrocausal influence.
    geometry=[]
    for q in l["feasible"]:
        a,b=q["slope_interval"];absmin=0. if a<=0<=b else min(abs(a),abs(b));absmax=max(abs(a),abs(b))
        geometry.append({"interval_type":"SPACELIKE" if absmax<1 else "TIMELIKE" if absmin>1 else "BOUNDARY_OR_MIXED","coordinate_time_sign":"NEGATIVE" if b<0 else "POSITIVE" if a>0 else "MIXED"})
    return {"bounded_decision":bounded,"unrestricted_decision":robust,"physical_admission":False,"root_count":n,"base_rank":base_rank,"full_rank":full_rank,"raw_nesting":nested,"association_bounds":stats,"levels":levels,"retina_morphology":morph,"analytic_geometry":geometry}
def archive(data,truth):
    A.mkdir(parents=True,exist_ok=True);rows=[{"id":i,"sha256":dig(z),"observation":z} for i,z in data]
    labels=[{"id":i,**truth[i]} for i,z in data]
    manifest={}
    for name,rr in (("observations",rows),("truth",labels)):
        raw=b"".join(canon(r)+b"\n" for r in rr);gz=gzip.compress(raw,mtime=0);f=A/(name+".jsonl.gz");f.write_bytes(gz)
        b=f.read_bytes();restored=gzip.decompress(b)
        require(sha(b)==sha(gz) and sha(restored)==sha(raw),"ARCHIVE_HASH")
        r2=[json.loads(l) for l in restored.splitlines()];require(len(r2)==len(rr),"ARCHIVE_COUNT")
        if name=="observations":require(all(dig(r["observation"])==r["sha256"] for r in r2),"INDIVIDUAL_HASH")
        require(r2==rr,"ARCHIVE_CONTENT")
        manifest[name]={"count":len(rr),"sha256_raw":sha(raw),"sha256_gzip":sha(gz),"bytes":len(gz)}
    (A/"manifest.json").write_text(json.dumps(manifest,indent=2)+"\n")
    return manifest
def main():
    hist=E.historical();data,truth=generate(p)
    manifest=archive(data,truth)
    signed=E.signed_batch([(i,{**{k:v for k,v in z.items() if k!="lanes"},"references":z["lanes"]}) for i,z in data])
    rows=[]
    for i,z in data:rows.append({"id":i,"sha256":dig(z),**truth[i],**assess(z)})
    pairs={}
    for r in rows:
        if r["pair"]:pairs.setdefault(r["pair"],[]).append(r)
    # Intentionally no memoization: each identical input is independently evaluated.
    pair_equal=all(len(v)==2 and len({r["sha256"] for r in v})==1 and len({dig({k:r[k] for k in ("bounded_decision","unrestricted_decision","levels","full_rank")}) for r in v})==1 for v in pairs.values())
    clean=[r for r in rows if r["family"] in ("CAUSAL","INSTRUMENTAL","SUPERLUMINAL","NEGATIVE_TIME","NULL")]
    correct=sum(r["bounded_decision"]==("NULL_COMPATIBLE" if r["latent"]=="NULL" else r["latent"]) for r in clean)
    fault=[r for r in rows if r["family"]=="ONE_FAULT"];hold=[r for r in rows if r["family"] in ("BASE_ONLY","UNCALIBRATED_PAIR","SHARED_ROOT","MISSING_LANES","SHAM_LEAK","WEAK_WAVEFORM","NEAR_LIGHT")]
    rank_pos=[r for r in clean if r["latent"]!="NULL"];rank_neg=[r for r in rows if r["family"] in ("BASE_ONLY","UNCALIBRATED_PAIR")]
    rank_ok=all(not r["base_rank"]["target_identifiable"] for r in rows) and all(r["full_rank"]["target_identifiable"] for r in rank_pos) and all(not r["full_rank"]["target_identifiable"] for r in rank_neg)
    robust_wrong=sum(r["latent"]=="ORDINARY" and r["unrestricted_decision"] in EX for r in rows)
    gates={"historical_replay":hist["exact_C"]==hist["exact_D_inputs"]==hist["D_decisions_match"]==936,"signed_batch":signed["verified"] and signed["tampered_rejected"],"archive_exact":manifest["observations"]["count"]==manifest["truth"]["count"]==len(rows)==1296,"clean_accuracy":correct>=.95*len(clean),"one_fault":sum(r["bounded_decision"]=="ORDINARY" for r in fault)>=.95*len(fault),"negative_controls_hold":all(r["bounded_decision"]==H for r in hold),"pair_independent_equality":pair_equal and len(pairs)==144,"unrestricted_pairs_hold":all(r["unrestricted_decision"]==H for v in pairs.values() for r in v),"raw_nesting":all(r["raw_nesting"] for r in rows),"rank_controls":rank_ok,"zero_unrestricted_false_exotic":robust_wrong==0}
    families={}
    for k in p["families"]:
        rr=[r for r in rows if r["family"]==k]
        families[k]={"n":len(rr),"bounded":{d:sum(r["bounded_decision"]==d for r in rr) for d in ("ORDINARY","SUPERLUMINAL","NEGATIVE_TIME","NULL_COMPATIBLE",H)},"unrestricted":{d:sum(r["unrestricted_decision"]==d for r in rr) for d in ("ORDINARY","SUPERLUMINAL","NEGATIVE_TIME","NULL_COMPATIBLE",H)},"bounded_false_exotic":sum(r["latent"]=="ORDINARY" and r["bounded_decision"] in EX for r in rr)}
    out={"schema":"janus.uap.causal_symmetry_breaking.result.v1","status":"SYNTHETIC_OPERATOR_DIAGNOSTIC_PASS__SCIENTIFIC_HOLD" if all(gates.values()) else "SYNTHETIC_OPERATOR_DIAGNOSTIC_FAIL__SCIENTIFIC_HOLD","contract_sha256":sha(P.read_bytes()),"historical":{k:hist[k] for k in ("exact_C","exact_D_inputs","D_decisions_match")},"total":len(rows),"clean_correct":correct,"clean_total":len(clean),"negative_hold":sum(r["bounded_decision"]==H for r in hold),"negative_total":len(hold),"pair_count":len(pairs),"families":families,"engineering_gates":gates,"archive":manifest,"signed_batch":signed,"scientific_gates":p["scientific_gates"],"physical_admission":False,"production":False,"live_cortex_write":False,"rows":rows}
    O.write_text(json.dumps(out,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:v for k,v in out.items() if k!="rows"},sort_keys=True),flush=True)
    if not all(gates.values()):raise SystemExit(1)
if __name__=="__main__":main()
