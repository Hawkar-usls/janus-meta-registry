"""New adversarial simulator. Distinct implementation, same author; not external blind."""
import copy
import numpy as np

def generate(p):
    observations=[];truth=[]
    for seed in p["new_generator"]["seeds"]:
        rng=np.random.default_rng(seed)
        for family in p["new_generator"]["families"]:
            for i in range(p["new_generator"]["per_family_per_seed"]):
                x=np.sort(rng.uniform(4,22,7));x[0]=4.;x[-1]=22.
                s={"SUPERLUMINAL":.55,"RETROCAUSAL":-.6,"PAIRED_FULL_ALIAS":.55,"NEAR_LIGHT_BOUNDARY":1.005}.get(family,1.4)
                b=rng.uniform(-.04,.04);a=rng.uniform(-.3,.3)
                if family in ("INSTRUMENTAL","COMMON_CLOCK_INDEPENDENT_CHECK","COMMON_CLOCK_ALL_CHECKS"):b=-.85
                if family=="PAIRED_FULL_ALIAS":b=0.
                y=(s+b)*x+a+rng.uniform(-.06,.06,len(x))
                n=p["association"]["n"];cue=rng.choice([-1,1],n);ctrl={k:rng.choice([-1,1],n) for k in ("pre","post","sham")}
                if family!="NULL":
                    k="pre" if s<0 else "post";ctrl[k]=cue*np.where(rng.random(n)<.95,1,-1)
                if family=="NULL":y=rng.uniform(-25,25,len(x))
                methods=("DIRECT_CLOCK","DIRECT_CLOCK","RECIPROCAL_EXCHANGE","RECIPROCAL_EXCHANGE","PORTABLE_TRANSFER")
                refs=[];graph={}
                for j,method in enumerate(methods):
                    root="shared-standard" if family=="SHARED_ROOT" else f"standard-{j}"
                    node=f"sensor-{j}";graph[node]=[root];graph[root]=[]
                    if family=="MISSING_CHECKS" and j>=2:continue
                    drift=b*x+a
                    wrong=family in ("ONE_FAULT","TWO_FAULTS","THREE_FAULTS") and j<{"ONE_FAULT":1,"TWO_FAULTS":2,"THREE_FAULTS":3}.get(family,0)
                    if wrong:drift=drift-.85*x
                    if family=="COMMON_CLOCK_INDEPENDENT_CHECK" and j<2:drift=drift+.85*x
                    if family=="COMMON_CLOCK_ALL_CHECKS":drift=drift+.85*x
                    if method=="RECIPROCAL_EXCHANGE":
                        # Measured forward/backward transfer difference cancels
                        # common path duration; bounded residual asymmetry.
                        path=rng.uniform(3,12,len(x));asym=rng.uniform(-.025,.025,len(x))
                        fwd=path+drift+asym+rng.uniform(-.02,.02,len(x))
                        rev=path-drift-asym+rng.uniform(-.02,.02,len(x))
                        payload={"forward":fwd.tolist(),"reverse":rev.tolist()}
                    elif method=="PORTABLE_TRANSFER":
                        portable=rng.uniform(-2,2,len(x));payload={"local":(portable+drift+rng.uniform(-.025,.025,len(x))).tolist(),"portable":(portable+rng.uniform(-.025,.025,len(x))).tolist()}
                    else:payload={"offset":(drift+rng.uniform(-.04,.04,len(x))).tolist()}
                    refs.append({"node":node,"method":method,"measurement":payload})
                obs={"geometry_ms":x.tolist(),"arrival_ms":y.tolist(),"cue":cue.tolist(),"controls":{k:v.tolist() for k,v in ctrl.items()},"references":refs,"root_graph":graph}
                latent="NULL" if family=="NULL" else "RETROCAUSAL" if s<0 else "SUPERLUMINAL" if s<1 else "ORDINARY"
                pair=f"{seed}:{i}" if family=="PAIRED_FULL_ALIAS" else None
                observations.append(obs);truth.append({"family":family,"latent":latent,"pair":pair})
                if pair:
                    # Exact observational twin, ordinary physical slope plus an
                    # unobserved common distortion of all five calibration methods.
                    observations.append(copy.deepcopy(obs));truth.append({"family":family,"latent":"ORDINARY","pair":pair})
    order=np.random.default_rng(190799).permutation(len(observations))
    data=[(f"case-{j:05}",observations[i]) for j,i in enumerate(order)]
    return data,{f"case-{j:05}":truth[i] for j,i in enumerate(order)}
