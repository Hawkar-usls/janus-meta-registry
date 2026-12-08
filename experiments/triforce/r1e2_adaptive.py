"""R1-E.2 adaptive predictor routing; synthetic temporal world, no native admission."""
import copy, hashlib, json, math, os, random
from pathlib import Path
import r1e1_symbiosis as p
e=p.e
P=Path("data/JANUS-TRIFORCE-R1E1-SYMBIOSIS-RECEIPT-2026-12-08.json")
raw=P.read_bytes()
assert hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()=="8a0d64be359353ec535e546f6d7f13e081fd4ba8"
parent=json.loads(raw)
G=e.GAPS; K=len(G); MODES=("trend","persistence","inherited","world_trend","world_persistence","world_reversion")
def sha(x):return e.sha(x)
def make(seed,n,test=False,shift=False):
    rng=random.Random(seed);public=[];hidden=[]
    names_pool=("Iris","Jade","Kite","Lynx","Moss","Nova","Opal","Pine","Quartz") if test else ("Ada","Ben","Cleo","Dara","Eli","Faye","Gus","Hana","Ivan")
    for k in range(n):
        a=e.sample_world(rng);b=e.sample_world(rng,a)
        null=k%4==0
        speed=sum(abs(x-y) for x,y in zip(a,b))
        # Hidden regime depends probabilistically on observable speed, not a supplied mode ID.
        t=1/(1+math.exp(-(speed-3.5)))
        if shift:t=.25+.5*t
        u=rng.random()
        center=[2*y-x for x,y in zip(a,b)] if u<t*.85 else list(b) if u<t*.85+(1-t)*.8 else [0,0,0]
        v=e.sample_world(rng) if null else e.sample_world(rng,center)
        names=rng.sample(names_pool,3);i,j=rng.sample(range(3),2);lang="en" if k%2==0 else "ru"
        s=e.r.statement(names,i,j,v[i]-v[j],lang,rng,test)
        public.append({"id":k,"names":names,"hard":[{"text":s["text"]}],"witness":[],"history":[] if null else [a,b],"regime":"null" if null else "signal","lang":lang})
        hidden.append(v)
    return public,hidden
def restore(seed):
    s=next(x for x in parent["results"] if x["seed"]==seed)
    nets=[]
    for j,w in enumerate(s["warm_weights"]):
        n=e.Net(seed*10+j,len(w["a"][0])-1);n.a=copy.deepcopy(w["a"]);n.b=copy.deepcopy(w["b"]);n.steps=w["steps"];nets.append(n)
    return nets
def world(q,c):
    # Candidate-world likelihood family; coefficient fixed at 0.65, not true generator 0.8.
    return e.normalize([sum(math.exp(-.65*sum(abs(x-y) for x,y in zip(v,c))) for v in q["groups"].get(g,[])) for g in G])
def experts(row,q,nets):
    if not row["history"]:return [q["prior"] for _ in MODES]
    a,b=row["history"];trend=e.trend(q)
    return [trend,e.persistence(q),p.neural(nets,q,trend),world(q,[2*y-x for x,y in zip(a,b)]),world(q,b),world(q,[0,0,0])]
def features(row,q,ps):
    a,b=row["history"]
    speed=sum(abs(x-y) for x,y in zip(a,b))
    return [1.,speed/8,abs(q["prev"])/8,abs(q["delta"])/8,len(q["groups"])/K]+[max(x) for x in ps]+[sum(abs(x-y) for x,y in zip(ps[0],z))/2 for z in ps[1:]]
def softmax(x):
    m=max(x);return e.normalize([math.exp(v-m) for v in x])
def combine(ps,w):return [sum(a*b[i] for a,b in zip(w,ps)) for i in range(K)]
def gate(w,x):return softmax([sum(a*b for a,b in zip(v,x)) for v in w])
def train(rows,seed,adaptive=True):
    rng=random.Random(seed);d=len(rows[0][2]) if adaptive else 1
    w=[[rng.uniform(-.02,.02) for _ in range(d)] for _ in MODES]
    initial=sha(w)
    for _ in range(18):
        ix=list(range(len(rows)));rng.shuffle(ix)
        for i in ix:
            ps,y,x=rows[i];x=x if adaptive else [1.]
            a=gate(w,x);py=sum(v*z[y] for v,z in zip(a,ps))
            for j in range(len(w)):
                grad=a[j]*(ps[j][y]/max(py,1e-12)-1)
                for k,v in enumerate(x):w[j][k]+=.025*(grad*v-.001*w[j][k])
    return w,initial
def prepared(rows,hidden,ex,nets):
    out=[]
    for row in rows:
        if not row["history"]:continue
        q=e.prepare(row,ex)
        if not q:continue
        i,j=q["pair"];v=hidden[row["id"]];y=G.index(v[i]-v[j])
        ps=experts(row,q,nets)
        if q["prior"][y]>0:out.append((ps,y,features(row,q,ps)))
    return out
def avg_loss(rows,fn):return sum(p.loss(fn(ps,x),y) for ps,y,x in rows)/len(rows)
def risk_features(ps,d):
    return [1.,1-max(d),sum(abs(a-b) for a,b in zip(ps[0],d))/2,-sum(a*math.log(max(a,1e-12)) for a in d)/math.log(K)]
def train_risk(rows,fn):
    w=[0.]*4;data=[]
    for ps,y,x in rows:
        d=fn(ps,x);data.append((risk_features(ps,d),p.risk(d,y)))
    for _ in range(12):
        for x,y in data:
            z=e.r.sigmoid(sum(a*b for a,b in zip(w,x)))
            for i in range(len(w)):w[i]+=.04*(y-z)*x[i]
    return w,sum(y for _,y in data)/len(data)
def run(seed):
    ex=e.restore(seed);nets=restore(seed);ph=sha([n.state() for n in nets]);eh=sha(ex.state())
    tr,ht=make(seed+310000,2200);va,hv=make(seed+320000,600);ca,hc=make(seed+330000,600)
    trainrows=prepared(tr,ht,ex,nets);val=prepared(va,hv,ex,nets);cal=prepared(ca,hc,ex,nets)
    w,wi=train(trainrows,seed);fixed,fi=train(trainrows,seed,False)
    fns={m:(lambda ps,x,i=i:ps[i]) for i,m in enumerate(MODES)}
    fns["fixed_mix"]=lambda ps,x:combine(ps,gate(fixed,[1.]))
    fns["adaptive"]=lambda ps,x:combine(ps,gate(w,x))
    best=min([m for m in fns if m!="adaptive"],key=lambda m:avg_loss(val,fns[m]))
    # Choose deployment only on validation. Adaptive challenger evaluated even if rejected.
    selected=min((best,"adaptive"),key=lambda m:avg_loss(val,fns[m]))
    sw,base_err=train_risk(cal,fns[selected]);runs={}
    for split,offset,shift in (("iid",340000,False),("shift",350000,True)):
        te,he=make(seed+offset,800,True,shift);pre=[];chain="GENESIS"
        for row in te:
            q=e.prepare(row,ex)
            if not q:continue
            ps=experts(row,q,nets)
            if row["history"]:
                x=features(row,q,ps);ds={m:fn(ps,x) for m,fn in fns.items()}
                ds["selected"]=ds[selected];weights=gate(w,x)
            else:ds={m:q["prior"] for m in list(fns)+["selected"]};weights=None
            rf=risk_features(ps,ds["selected"])
            rec={"id":row["id"],"pair":q["pair"],"regime":q["regime"],"predictions":ds,"adaptive_weights":weights,"risk":e.r.sigmoid(sum(a*b for a,b in zip(sw,rf))),"previous":chain}
            chain=sha(rec);pre.append({"record":rec,"sha256":chain})
        path=Path(f"r1e2-precommit-{seed}-{split}.json");path.write_text(json.dumps(pre,indent=2))
        frozen=json.loads(path.read_text());last="GENESIS"
        for item in frozen:
            assert item["record"]["previous"]==last and sha(item["record"])==item["sha256"];last=item["sha256"]
        assert last==chain
        agg={reg:{m:e.stats() for m in list(fns)+["selected"]} for reg in ("signal","null")}
        self_s={"n":0,"brier_sum":0.,"baseline_brier_sum":0.};paired=[];settled=[];invalid=0
        for item in frozen:
            z=item["record"];i,j=z["pair"];v=he[z["id"]];y=G.index(v[i]-v[j]);ds=z["predictions"]
            invalid+=int(ds["trend"][y]==0)
            for m,d in ds.items():e.add(agg[z["regime"]][m],d,y)
            err=p.risk(ds["selected"],y);self_s["n"]+=1;self_s["brier_sum"]+=(z["risk"]-err)**2;self_s["baseline_brier_sum"]+=(base_err-err)**2
            if z["regime"]=="signal":paired.append(p.loss(ds[best],y)-p.loss(ds["adaptive"],y))
            settled.append({"forecast_sha256":item["sha256"],"actual":G[y],"selected_correct":not err})
        Path(f"r1e2-settlement-{seed}-{split}.json").write_text(json.dumps(settled,indent=2))
        runs[split]={"aggregate":agg,"self_error":self_s,"paired_logloss":paired,"forecast_count":len(frozen),"invalid_support":invalid,"chain_tip":chain,"precommit_sha256":sha(frozen),"settlement_sha256":sha(settled)}
    return {"seed":seed,"train_count":len(trainrows),"validation_count":len(val),"calibration_count":len(cal),"best_fixed":best,"selected":selected,"validation_losses":{m:avg_loss(val,fn) for m,fn in fns.items()},"router_initial_hash":wi,"router_final_hash":sha(w),"router_weights":w,"fixed_initial_hash":fi,"fixed_final_hash":sha(fixed),"fixed_weights":fixed,"self_weights":sw,"parent_unchanged":ph==sha([n.state() for n in nets]) and eh==sha(ex.state()),"splits":runs}
def main():
    runs=[run(s) for s in e.SEEDS];summary={}
    for split in ("iid","shift"):
        agg={}
        for reg in ("signal","null"):
            agg[reg]={}
            for m in runs[0]["splits"][split]["aggregate"][reg]:
                a={k:sum(r["splits"][split]["aggregate"][reg][m][k] for r in runs) for k in e.stats()}
                a.update(accuracy=a["correct"]/a["n"],logloss=a["logloss_sum"]/a["n"],brier=a["brier_sum"]/a["n"]);agg[reg][m]=a
            a={k:sum(r["splits"][split]["aggregate"][reg][r["best_fixed"]][k] for r in runs) for k in e.stats()}
            a.update(accuracy=a["correct"]/a["n"],logloss=a["logloss_sum"]/a["n"],brier=a["brier_sum"]/a["n"]);agg[reg]["validation_best_fixed"]=a
        pair=[x for r in runs for x in r["splits"][split]["paired_logloss"]];rng=random.Random(42)
        boot=sorted(sum(rng.choices(pair,k=len(pair)))/len(pair) for _ in range(1000))
        ss={k:sum(r["splits"][split]["self_error"][k] for r in runs) for k in ("n","brier_sum","baseline_brier_sum")}
        ss.update(brier=ss["brier_sum"]/ss["n"],baseline_brier=ss["baseline_brier_sum"]/ss["n"])
        summary[split]={"aggregate":agg,"self_error":ss,"paired_gain":sum(pair)/len(pair),"paired_gain_95":[boot[25],boot[975]]}
    def passed(s):
        a=s["aggregate"]["signal"];n=s["aggregate"]["null"]
        return s["paired_gain_95"][0]>0 and a["adaptive"]["accuracy"]>=a["validation_best_fixed"]["accuracy"] and n["selected"]["logloss"]<=n["trend"]["logloss"]+1e-12 and s["self_error"]["brier"]<=s["self_error"]["baseline_brier"]
    gate=all(passed(s) for s in summary.values()) and all(r["selected"]=="adaptive" and r["parent_unchanged"] and all(s["invalid_support"]==0 for s in r["splits"].values()) for r in runs)
    for r in runs:
        for s in r["splits"].values():s.pop("paired_logloss")
    d={"schema":"janus.triforce.r1e2.adaptive_predictive.v1","git_sha":os.getenv("GITHUB_SHA"),"run_id":os.getenv("GITHUB_RUN_ID"),"parent_blob":"8a0d64be359353ec535e546f6d7f13e081fd4ba8","summary":summary,"gate":"PASS" if gate else "HOLD","HOME":"HOLD","GS":"UNCHANGED","native_weights":"NOT_TESTED","external_api_calls":0,"limitations":["synthetic bilingual bounded numeric worlds; distribution shift is simulated","known expert families engineered, not independently discovered","inherited R1-E.1 neural experts frozen; new learned softmax router and risk weights","all experts evaluated before mixing; no actual compute savings or selective activation demonstrated","null bypass uses missing history, not learned unknowability","self-error predictor calibrated on separate data; no live TACHYON or EGO","internal precommit files not external timestamp; bootstrap descriptive pooled across seeds"],"results":runs}
    Path("triforce-r1e2-receipt.json").write_text(json.dumps(d,indent=2))
    print(json.dumps(d,indent=2))
if __name__=="__main__":main()
