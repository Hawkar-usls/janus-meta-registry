"""Aggregate-only repeated participant-disjoint evaluation on pinned MCC data."""
import sys, json, hashlib, math
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"r3_0"))
from reconstruct import verify, load, normalize

MODELS=("persistence","mean_change","grid_transport")
def build(days, eligible):
    cohort={}
    for d in days.values():
        p,c,_=d["meta"]
        if p in cohort and cohort[p]!=c: raise ValueError("cohort conflict")
        cohort[p]=c
    # Each person's visits have equal weight within person.
    data={p:np.array([[[a[t,g] for g in range(128)] for t in range(0,80,2)] for a in visits],dtype=float) for p,visits in eligible.items()}
    return data,cohort

def propagate(initial,diff,loss):
    x=initial.reshape(-1,16,8).copy()
    pred=[]
    for _ in range(39):
        # Reflecting boundaries, nonnegative convex mixing then uniform loss.
        padded=np.pad(x,((0,0),(1,1),(1,1)),mode="edge")
        neighbors=(padded[:,:-2,1:-1]+padded[:,2:,1:-1]+padded[:,1:-1,:-2]+padded[:,1:-1,2:])/4
        x=(1-loss)*((1-diff)*x+diff*neighbors)
        pred.append(x.reshape(-1,128))
    return np.stack(pred,axis=1)

def fit(data,train):
    means=np.stack([data[p].mean(axis=0) for p in train])
    base=means[:,0,:]
    target=means[:,1:,:]
    profile=(target-base[:,None,:]).mean(axis=0)
    candidates=[]
    for d in (0,.05,.15,.3,.5):
        for l in (0,.005,.01,.02,.04):
            pred=propagate(base,d,l)
            error=float(np.abs(pred-target).mean())
            candidates.append((error,d,l))
    _,d,l=min(candidates)
    return profile,d,l

def score(data,train,test):
    assert train and test and not set(train)&set(test)
    profile,d,l=fit(data,train)
    out={}
    for p in test:
        a=data[p];target=a[:,1:,:];base=a[:,0,:]
        pred={"persistence":np.broadcast_to(base[:,None,:],target.shape),"mean_change":base[:,None,:]+profile,"grid_transport":propagate(base,d,l)}
        out[p]={m:[float(np.abs(q-target).mean()),float(np.abs((q-target).sum(axis=2)).mean())] for m,q in pred.items()}
    return out,{"diff":d,"loss":l}

def summary(rows):
    return {m:{"grid_mae_pp":float(np.mean([r[m][0] for r in rows])),"whole_mae_pp":float(np.mean([r[m][1] for r in rows]))} for m in MODELS}

def main(path):
    identity=verify(path)
    assert identity["sha256"]=="9310bfab258eae1440a7a6caed3e981a76433bb13062402f0f0440d71fb1e879"
    days,counts=load(path);eligible=normalize(days,counts);data,cohort=build(days,eligible)
    people=sorted(data)
    assert len(people)==52
    repeats=[];person_results={p:[] for p in people}
    for seed in ("A","B","C"):
        order=sorted(people,key=lambda p:hashlib.sha256(("PULMO-R3.0B-"+seed+"|"+p).encode()).hexdigest())
        folds=[];oof={}
        for i in range(5):
            test=order[i::5];train=[p for p in order if p not in test]
            scores,params=score(data,train,test)
            assert not set(oof)&set(scores);oof.update(scores)
            folds.append({"train":len(train),"test":len(test),"metrics":summary(list(scores.values())),"params":params})
        assert set(oof)==set(people)
        for p,r in oof.items():person_results[p].append(r)
        repeats.append({"seed":seed,"folds":folds,"oof":summary(list(oof.values()))})
    # Across-repeat means per participant; bootstrap participants, not rows.
    individual=[{m:np.mean([r[m] for r in person_results[p]],axis=0).tolist() for m in MODELS} for p in people]
    rng=np.random.default_rng(20261201);draw=rng.integers(0,len(people),(2000,len(people)))
    comparisons={}
    for m in MODELS[1:]:
        delta=np.array([np.array(r["persistence"])-np.array(r[m]) for r in individual])
        boot=delta[draw].mean(axis=1)
        comparisons[m]={"mean_paired_improvement_pp":delta.mean(axis=0).tolist(),"participant_bootstrap_percentile_95_descriptive":np.quantile(boot,[.025,.975],axis=0).tolist()}
    cohorts=[]
    for c in sorted(set(cohort[p] for p in people)):
        test=[p for p in people if cohort[p]==c];train=[p for p in people if cohort[p]!=c]
        # Avoid publication of very small group-level metrics.
        if len(test)<5 or len(train)<5:
            cohorts.append({"cohort":c,"status":"SUPPRESSED_SMALL_GROUP"});continue
        scores,params=score(data,train,test)
        cohorts.append({"cohort":c,"train":len(train),"test":len(test),"metrics":summary(list(scores.values())),"params":params})
    return {"source":identity,"participants":len(people),"visits":sum(len(v) for v in data.values()),"repeats":repeats,"participant_average":summary(individual),"paired_comparisons":comparisons,"leave_cohort_out":cohorts,"scope":"Retrospective same corpus; repeated folds overlap, bootstrap conditional on fitted predictions, not independent validation or measurement error. Grid transport is a constrained phenomenological smoothing/loss model, not anatomical transport. No causal or medical inference.","learning_write":False,"clinical_authority":False}
if __name__=="__main__":
    try: print(json.dumps(main(Path(sys.argv[1])),indent=2,allow_nan=False))
    except Exception as e:
        print(json.dumps({"status":"HOLD","error_type":type(e).__name__}))
        sys.exit(1)
