"""Separate synthetic generator; evaluator receives no family names or latent truth.
Public deterministic holdout, not externally blinded."""
import copy
import numpy as np

def generate(p):
    observations=[];truth=[]
    for seed in p["seeds"]:
        rng=np.random.default_rng(seed)
        for family in p["families"]:
            for i in range(p["n_per_seed_per_family"]):
                light=np.asarray(p["geometry_ms"],float)
                x=light+rng.uniform(-.05,.05,len(light))
                slope={"SUPERLUMINAL":.55,"RETROCAUSAL":-.6,"COMMON_ALIAS_PAIR":.55,"RETRO_ALIAS_PAIR":-.6,"FALSE_CERTIFICATE":.55}.get(family,1.35)
                bias=-.8 if family=="INSTRUMENTAL" else 0.
                # Common-alias observation is generated once; alternative hidden accounts
                # use precisely the same observation, not merely similar distributions.
                observed=(slope+bias)*light+rng.uniform(-.12,.12,len(light))
                challenge=bias*light+rng.uniform(-.08,.08,len(light))
                calibration=None if family in ("COMMON_ALIAS_PAIR","RETRO_ALIAS_PAIR","MISSING_CALIBRATION") else challenge.tolist()
                if family=="FALSE_CERTIFICATE":
                    # Ordinary slope 1.35 plus hidden -0.8 slope, challenge fails to reveal it.
                    slope=1.35;bias=-.8
                n=p["n_trials"];cue=rng.choice([-1,1],n)
                controls={k:rng.choice([-1,1],n) for k in ("pre","post","sham")}
                if family not in ("NULL","WEAK"):
                    k="pre" if family in ("RETROCAUSAL","RETRO_ALIAS_PAIR","VISIBLE_LEAK") else "post"
                    controls[k]=cue*np.where(rng.random(n)<.95,1,-1)
                if family=="VISIBLE_LEAK":controls["sham"]=cue*np.where(rng.random(n)<.95,1,-1)
                if family=="NULL":observed=rng.uniform(-30,30,len(light))
                # Waveform shape is independent of the causal story.
                t=np.linspace(-1,1,129);r,d=(.07,.3) if rng.random()<.5 else (.3,.07)
                envelope=np.exp(np.where(t<0,t/r,-t/d))+rng.normal(0,.035,len(t))
                strength=.02 if family=="WEAK" else 1.
                z={"geometry_ms":x.tolist(),"arrival_ms":observed.tolist(),"calibration_challenge_ms":calibration,"cue":cue.tolist(),"controls":{k:v.tolist() for k,v in controls.items()},"waveform":(envelope*strength).tolist()}
                k0=f"{seed}:{i}:{family}";pair=family in ("COMMON_ALIAS_PAIR","RETRO_ALIAS_PAIR")
                latent={"FALSE_CERTIFICATE":"INSTRUMENTAL","COMMON_ALIAS_PAIR":"SUPERLUMINAL","RETRO_ALIAS_PAIR":"RETROCAUSAL","VISIBLE_LEAK":"INSTRUMENTAL","MISSING_CALIBRATION":"CAUSAL","WEAK":"CAUSAL"}.get(family,family)
                observations.append(z);truth.append({"family":family,"latent":latent,"pair":k0 if pair else None})
                if pair:
                    observations.append(copy.deepcopy(z));truth.append({"family":family,"latent":"INSTRUMENTAL","pair":k0})
    # Separate input order from latent labels. IDs do not encode the scenario.
    shuffle=np.random.default_rng(190599).permutation(len(observations))
    return [(f"case-{j:05}",observations[i]) for j,i in enumerate(shuffle)],{f"case-{j:05}":truth[i] for j,i in enumerate(shuffle)}
