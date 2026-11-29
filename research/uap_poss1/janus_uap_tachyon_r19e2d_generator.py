"""Separate deterministic synthetic generator; no independent external author."""
import copy,hashlib,json
import numpy as np
from janus_uap_tachyon_r19e2c_generator import generate as prior_generate
def digest(z):return hashlib.sha256(json.dumps(z,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
def references(z,mode,seed):
    rng=np.random.default_rng(seed);x=np.asarray(z["geometry_ms"])
    b=(-.8 if mode in ("INSTRUMENTAL","FALSE_CERTIFICATE") else 0.)*x
    if mode in ("FULL_ATTESTED_ALIAS_PAIR","SHARED_ROOT_PAIR"):b=np.zeros_like(x)
    channels=[];graph={}
    for j in range(4):
        root="root-common" if mode=="SHARED_ROOT_PAIR" else f"root-{j}"
        graph[f"instrument-{j}"]=[root];graph[root]=[]
        u=rng.uniform(-.3,.3,len(x))
        measured=b+u+rng.uniform(-.025,.025,len(x))
        anchor=u+rng.uniform(-.025,.025,len(x))
        if mode=="FALSE_CERTIFICATE" and j==0:measured=measured-b
        if mode=="TWO_FAULTS" and j<2:measured=measured-.8*x
        if mode=="ROOT_MISSING" and j>=2:anchor=None
        channels.append({"instrument":f"instrument-{j}","reading":measured.tolist(),"anchor":None if anchor is None else anchor.tolist()})
    return {"signal":z,"references":channels,"graph":graph}
def build(parent,c):
    data,truth=prior_generate(parent);out=[];labels={}
    for i,z in data:
        t=truth[i];mode=t["family"]
        # Exact old pairs get identical fully populated, shared-root observations.
        refmode="SHARED_ROOT_PAIR" if t["pair"] else "ROOT_MISSING" if mode=="MISSING_CALIBRATION" else mode
        new=references(z,refmode,int(digest(z)[:16],16))
        out.append((i,new));labels[i]={**t,"split":"regression","old_sha256":digest(z)}
    for seed in c["heldout_seeds"]:
        for k,mode in enumerate(c["families"]):
            base={"SHARED_ROOT_PAIR":"SUPERLUMINAL","FULL_ATTESTED_ALIAS_PAIR":"SUPERLUMINAL","ROOT_MISSING":"SUPERLUMINAL","TWO_FAULTS":"CAUSAL"}.get(mode,mode)
            spec={**parent,"seeds":[seed+100*k],"families":[base],"n_per_seed_per_family":c["per_family_per_seed"]}
            zz,tt=prior_generate(spec)
            for j,(_,z) in enumerate(zz):
                new=references(z,mode,seed*10000+k*100+j)
                pair=mode.endswith("_PAIR");pid=f"{seed}:{k}:{j}" if pair else None
                i=f"new-{seed}-{k}-{j}-a"
                out.append((i,new));labels[i]={"split":"heldout","family":mode,"latent":"SUPERLUMINAL" if pair else tt[f"case-{j:05}"]["latent"],"pair":pid}
                if pair:
                    i=f"new-{seed}-{k}-{j}-b";out.append((i,copy.deepcopy(new)));labels[i]={"split":"heldout","family":mode,"latent":"INSTRUMENTAL","pair":pid}
    order=np.random.default_rng(190699).permutation(len(out))
    return [out[i] for i in order],labels
