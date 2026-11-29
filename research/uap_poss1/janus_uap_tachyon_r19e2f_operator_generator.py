"""Synthetic operator simulator, no real measurement or external blindness."""
import copy
import numpy as np
def generate(p):
    obs=[];truth=[]
    for seed in p["seeds"]:
        rng=np.random.default_rng(seed)
        for family in p["families"]:
            for i in range(p["per_family_per_seed"]):
                x=np.asarray(p["geometry_ms"],float)
                s={"SUPERLUMINAL":.55,"NEGATIVE_TIME":-.6,"UNCALIBRATED_PAIR":.55,"FULL_ATTESTED_PAIR":.55,"NEAR_LIGHT":1.005}.get(family,1.4)
                b=-.85 if family in ("INSTRUMENTAL","COMMON_FALSE_CONTROLS") else rng.uniform(-.04,.04)
                a=rng.uniform(-.2,.2);y=(s+b)*x+a+rng.uniform(-.05,.05,len(x))
                n=p["association"]["n"];u=rng.choice([-1,1],n);controls={k:rng.choice([-1,1],n) for k in ("pre","post","sham")}
                if family!="NULL":
                    k="pre" if s<0 else "post";controls[k]=u*np.where(rng.random(n)<.95,1,-1)
                if family=="SHAM_LEAK":controls["sham"]=u*np.where(rng.random(n)<.95,1,-1)
                if family=="NULL":y=rng.uniform(-30,30,len(x))
                graph={};lanes=[]
                methods=("REVERSAL","PATH","WAVEFORM")
                for j,m in enumerate(methods):
                    if family=="BASE_ONLY" or (family=="MISSING_LANES" and j>0) or (family=="WEAK_WAVEFORM" and j<2):continue
                    node=f"sensor-{j}";root="common" if family=="SHARED_ROOT" else f"root-{j}";graph[node]=[root];graph[root]=[]
                    bias=rng.uniform(-.04,.04);offset=rng.uniform(-.15,.15)
                    fake=(family=="ONE_FAULT" and j==0) or (family=="TWO_FAULTS" and j<2) or family=="COMMON_FALSE_CONTROLS"
                    sj=.55 if fake else s;bj=s+b-sj
                    cal=None if family=="UNCALIBRATED_PAIR" else (bias*x+rng.uniform(-.025,.025,len(x))).tolist()
                    if m=="REVERSAL":
                        payload={"arrival":((-sj+bj+bias)*x+a+rng.uniform(-.05,.05,len(x))).tolist()}
                    elif m=="PATH":
                        payload={"arrival":((sj+bias)*x+offset+rng.uniform(-.05,.05,len(x))).tolist()}
                    else:
                        # Integer-coded waveform; delay is measured from raw samples,
                        # not provided as a derived feature. Sample spacing 0.5 ms.
                        template=np.maximum(0,1000-200*np.abs(np.arange(161)-80))
                        emission=[];arrival=[]
                        for t in (sj+bias)*x+offset:
                            shift=int(np.rint(t/.5));delayed=np.zeros_like(template)
                            if shift>=0:delayed[shift:]=template[:len(template)-shift]
                            else:delayed[:shift]=template[-shift:]
                            strength=0 if family=="WEAK_WAVEFORM" else 1
                            emission.append((strength*template+rng.integers(-8,9,161)).tolist())
                            arrival.append((strength*delayed+rng.integers(-8,9,161)).tolist())
                        payload={"emission":emission,"arrival_waveform":arrival,"sample_ms":.5}
                    lanes.append({"node":node,"method":m,"measurement":payload,"control":cal})
                z={"geometry_ms":x.tolist(),"base":y.tolist(),"cue":u.tolist(),"controls":{k:v.tolist() for k,v in controls.items()},"lanes":lanes,"root_graph":graph}
                latent="NULL" if family=="NULL" else "NEGATIVE_TIME" if s<0 else "SUPERLUMINAL" if s<1 else "ORDINARY"
                pair=f"{seed}:{family}:{i}" if family.endswith("_PAIR") else None
                obs.append(z);truth.append({"family":family,"latent":latent,"pair":pair})
                if pair:
                    obs.append(copy.deepcopy(z));truth.append({"family":family,"latent":"ORDINARY","pair":pair})
    order=np.random.default_rng(190899).permutation(len(obs))
    return [(f"case-{j:05}",obs[i]) for j,i in enumerate(order)],{f"case-{j:05}":truth[i] for j,i in enumerate(order)}
