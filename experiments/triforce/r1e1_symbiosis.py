"""R1-E.1: learn a residual around trend; validation-only routing; no native admission."""
import copy, hashlib, json, math, os, random
from pathlib import Path
import r1e_predictive as e
P=Path("data/JANUS-TRIFORCE-R1E-PREDICTIVE-RECEIPT-2026-12-08.json")
raw=P.read_bytes()
assert hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()=="2ac5e597b1dc5d8ee6b9a4765911db696cfb69d0"
parent=json.loads(raw)
SEEDS=e.SEEDS; G=e.GAPS; K=len(G)
def sha(x):return e.sha(x)
def restore(seed,dim):
    p=next(r for r in parent["results"] if r["seed"]==seed)
    nets=[]
    for j,s in enumerate(p["weights"]):
        n=e.Net(seed*10+j,dim);n.a=copy.deepcopy(s["a"]);n.b=copy.deepcopy(s["b"]);n.steps=s["steps"];nets.append(n)
    return nets
def residual_input(q,base):
    z=dict(q);z["prior"]=base
    return z
def neural(nets,q,base):
    z=residual_input(q,base)
    return e.average([n.forward(z)[2] for n in nets])
def mix(a,b,w):return [(1-w)*x+w*y for x,y in zip(a,b)]
def calibrated(q,t):
    p=e.trend(q)
    return e.normalize([x**t for x in p])
def world_model(q,row):
    # Strong comparator supplied the true generator family and coefficient.
    # Never used to train, route, or tune the residual model.
    if not row["history"]:return q["prior"]
    a,b=row["history"]; center=[2*y-x for x,y in zip(a,b)]
    weights=[sum(math.exp(-.8*sum(abs(x-y) for x,y in zip(v,center))) for v in q["groups"].get(g,[])) for g in G]
    return e.normalize(weights)
def prepare(rows,extractor):
    return [(row,e.prepare(row,extractor)) for row in rows]
def labels(rows,hidden):
    out=[]
    for row,q in rows:
        if not q:continue
        i,j=q["pair"];v=hidden[row["id"]];y=G.index(v[i]-v[j])
        if q["prior"][y]>0:out.append((row,q,y))
    return out
def loss(p,y):return -math.log(max(p[y],1e-12))
def risk(p,y):return int(e.argmax(p)!=y)
def fit(nets,tr,seed):
    # For signal cases, target cross-entropy residual relative to trend.
    # For null cases, hard bypass: uniform-world candidate prior is not corrected.
    signal=[(q,y) for _,q,y in tr if q["regime"]=="signal"]
    for j,n in enumerate(nets):
        rng=random.Random(seed*10+j)
        for _ in range(10):
            ix=list(range(len(signal)));rng.shuffle(ix)
            for k in ix:
                q,y=signal[k];n.step(residual_input(q,e.trend(q)),y)
def select(val,warm,cold):
    # All choices fixed on validation data before test predictions.
    signal=[(q,y) for _,q,y in val if q["regime"]=="signal"]
    options=[("trend",1.,0.)]+[("temperature",t,0.) for t in (.75,1.25,1.5,2.)]+[(m,1.,w) for m in ("warm","cold") for w in (.1,.25,.5,.75,1.)]
    def dist(q,opt):
        m,t,w=opt;p=calibrated(q,t)
        if m in ("warm","cold"):return mix(p,neural(warm if m=="warm" else cold,q,p),w)
        return p
    scored=[(sum(loss(dist(q,o),y) for q,y in signal)/len(signal),o) for o in options]
    return min(scored,key=lambda x:x[0])[1],scored
def distributions(q,row,original,warm,cold,opt):
    base=e.trend(q)
    p0=e.predict(original,q)[0]
    if q["regime"]=="null":return {"frequency":q["prior"],"trend":base,"parent":p0,"warm_residual":base,"cold_residual":base,"selected":base,"known_generator":world_model(q,row)},0
    pw=neural(warm,q,base);pc=neural(cold,q,base)
    m,t,w=opt;selected=calibrated(q,t)
    if m in ("warm","cold"):selected=mix(selected,pw if m=="warm" else pc,w)
    return {"frequency":q["prior"],"trend":base,"parent":p0,"warm_residual":pw,"cold_residual":pc,"selected":selected,"known_generator":world_model(q,row)},3 if m in ("warm","cold") else 0
def features(p,base,q):
    return [1.,1-max(p),.5*sum(abs(x-y) for x,y in zip(p,base)),int(q["regime"]=="null"),-sum(x*math.log(max(x,1e-12)) for x in p)/math.log(K)]
def fit_self(val,original,warm,cold,opt,seed):
    p=next(r for r in parent["results"] if r["seed"]==seed);w=copy.deepcopy(p["self_weights"])
    initial=sha(w);rows=[]
    for row,q,y in val:
        ds,_=distributions(q,row,original,warm,cold,opt);p=ds["selected"]
        rows.append((features(p,ds["trend"],q),risk(p,y)))
    for _ in range(10):
        for x,y in rows:
            z=e.r.sigmoid(sum(a*b for a,b in zip(w,x)))
            for i in range(len(w)):w[i]+=.04*(y-z)*x[i]
    return w,initial,sum(y for _,y in rows)/len(rows)
def run(seed):
    extractor=e.restore(seed);eh=sha(extractor.state())
    tr,ht=e.make(seed+210000,1600);va,hv=e.make(seed+220000,480);te,he=e.make(seed+230000,720,True)
    train=labels(prepare(tr,extractor),ht);val=labels(prepare(va,extractor),hv)
    dim=len(train[0][1]["x"]);original=restore(seed,dim)
    ph=[sha(n.state()) for n in original];warm=copy.deepcopy(original)
    cold=[e.Net(seed*100+j,dim) for j in range(3)]
    # Reset residual output towards trend, retain parent hidden representation.
    for n in warm:n.b=[[.05*x for x in w] for w in n.b]
    wi=[sha(n.state()) for n in warm];ci=[sha(n.state()) for n in cold]
    fit(warm,train,seed);fit(cold,train,seed)
    opt,scores=select(val,warm,cold)
    sw,si,baseline_error=fit_self(val,original,warm,cold,opt,seed)
    pre=[];chain="GENESIS"
    for row,q in prepare(te,extractor):
        if not q:continue
        ds,calls=distributions(q,row,original,warm,cold,opt)
        x=features(ds["selected"],ds["trend"],q)
        rec={"id":row["id"],"regime":q["regime"],"pair":q["pair"],"distributions":ds,"selected_calls":calls,"self_error":e.r.sigmoid(sum(a*b for a,b in zip(sw,x))),"previous":chain}
        chain=sha(rec);pre.append({"record":rec,"sha256":chain})
    path=Path(f"r1e1-precommit-{seed}.json");path.write_text(json.dumps(pre,indent=2),encoding="utf-8")
    frozen=json.loads(path.read_text());last="GENESIS"
    for item in frozen:
        assert item["record"]["previous"]==last and sha(item["record"])==item["sha256"];last=item["sha256"]
    assert last==chain
    modes=list(frozen[0]["record"]["distributions"])
    agg={r:{m:e.stats() for m in modes} for r in ("signal","null")}
    ss={"n":0,"brier_sum":0.,"baseline_brier_sum":0.};settled=[];invalid=0;paired=[]
    for item in frozen:
        q=item["record"];v=he[q["id"]];i,j=q["pair"];y=G.index(v[i]-v[j]);ds=q["distributions"]
        invalid+=int(ds["frequency"][y]==0)
        for m,p in ds.items():e.add(agg[q["regime"]][m],p,y,q["selected_calls"] if m=="selected" else 0)
        err=risk(ds["selected"],y);ss["n"]+=1;ss["brier_sum"]+=(q["self_error"]-err)**2;ss["baseline_brier_sum"]+=(baseline_error-err)**2
        if q["regime"]=="signal":paired.append({"accuracy_delta":risk(ds["trend"],y)-err,"logloss_delta":loss(ds["trend"],y)-loss(ds["selected"],y)})
        settled.append({"forecast_sha256":item["sha256"],"observed_gap":G[y],"selected_correct":not err})
    Path(f"r1e1-settlement-{seed}.json").write_text(json.dumps(settled,indent=2),encoding="utf-8")
    return {"seed":seed,"train_count":len(train),"validation_count":len(val),"test_total":len(te),"forecast_count":len(frozen),"selected_policy":opt,"validation_scores":scores,"aggregate":agg,"self_error":ss,"invalid_support":invalid,"parent_unchanged":ph==[sha(n.state()) for n in original] and eh==sha(extractor.state()),"parent_hashes":ph,"warm_initial_hashes":wi,"cold_initial_hashes":ci,"warm_final_hashes":[sha(n.state()) for n in warm],"cold_final_hashes":[sha(n.state()) for n in cold],"warm_weights":[n.state() for n in warm],"cold_weights":[n.state() for n in cold],"self_initial_hash":si,"self_weights":sw,"precommit_sha256":sha(frozen),"chain_tip":chain,"settlement_sha256":sha(settled),"paired_signal":paired}
def main():
    runs=[run(s) for s in SEEDS];agg={}
    for reg in ("signal","null"):
        agg[reg]={}
        for mode in runs[0]["aggregate"][reg]:
            a={k:sum(r["aggregate"][reg][mode][k] for r in runs) for k in e.stats()}
            a.update(accuracy=a["correct"]/a["n"],logloss=a["logloss_sum"]/a["n"],brier=a["brier_sum"]/a["n"])
            agg[reg][mode]=a
    ss={k:sum(r["self_error"][k] for r in runs) for k in runs[0]["self_error"]}
    ss.update(brier=ss["brier_sum"]/ss["n"],baseline_brier=ss["baseline_brier_sum"]/ss["n"])
    a=agg["signal"];n=agg["null"];d=a["selected"]["accuracy"]-a["trend"]["accuracy"];ll=a["trend"]["logloss"]-a["selected"]["logloss"]
    # Descriptive paired bootstrap, pooled over seeds (not independent external evidence).
    pairs=[x for r in runs for x in r["paired_signal"]];rng=random.Random(7421)
    boot=sorted(sum(x["logloss_delta"] for x in rng.choices(pairs,k=len(pairs)))/len(pairs) for _ in range(1000))
    interval=[boot[25],boot[975]]
    gate=d>=0 and interval[0]>0 and n["selected"]["logloss"]<=n["trend"]["logloss"]+1e-12 and ss["brier"]<=ss["baseline_brier"] and all(r["invalid_support"]==0 and r["parent_unchanged"] for r in runs)
    # Separate result for neural contribution: selected validation policy must actually use it.
    neural_seeds=sum(r["selected_policy"][0] in ("warm","cold") for r in runs)
    dct={"schema":"janus.triforce.r1e1.predictive_symbiosis.v1","git_sha":os.getenv("GITHUB_SHA"),"run_id":os.getenv("GITHUB_RUN_ID"),"parent_blob":"2ac5e597b1dc5d8ee6b9a4765911db696cfb69d0","aggregate":agg,"self_error":ss,"signal_accuracy_delta":d,"signal_logloss_gain":ll,"descriptive_paired_logloss_gain_95":interval,"neural_selected_seeds":neural_seeds,"pilot_gate":"PASS" if gate else "HOLD","neural_gate":"PASS" if gate and neural_seeds==len(runs) else "HOLD","HOME":"HOLD","GS":"UNCHANGED","native_weights":"NOT_TESTED","external_api_calls":0,"limitations":["synthetic temporal generator, no live organs or external witness","known-generator comparator uses supplied true model family; not used in training or selection","warm network output scaled before adaptation; original R1-E remains unchanged","validation-selected mixture; no test-label tuning","three networks always evaluated in neural arm, selected policy may bypass; counts exclude comparison arms","null control explicitly bypasses correction; not learned uncertainty detection","internal hash chains do not prove independent external timing","new datasets differ from R1-E; compare parent and trend on same current data","self-error calibration uses same validation set as selection; independent test scores reported"],"results":runs}
    # Keep detailed per-episode paired samples in artifact, compact archival receipt in log.
    for r in runs:r.pop("paired_signal")
    Path("triforce-r1e1-receipt.json").write_text(json.dumps(dct,indent=2),encoding="utf-8")
    print(json.dumps(dct,indent=2))
if __name__=="__main__":main()
