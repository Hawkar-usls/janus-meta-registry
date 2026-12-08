"""R1-E predictive semantic intelligence: controlled temporal relations, learned
categorical forecasters, self-error calibration, and prior-to-reveal receipts.
No live organs or native JANUS weights; no external services.
"""
import hashlib,json,math,os,random,copy
from pathlib import Path
import r1d_generative as r
P=Path("data/JANUS-TRIFORCE-R1D-GENERATIVE-RECEIPT-2026-12-08.json")
raw=P.read_bytes()
assert hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()=="48aa9d018288cb43307d5eaefdf6cfe8bdc5cdee"
parent=json.loads(raw)
SEEDS=(831,832,833)
GAPS=list(range(-8,9)); K=len(GAPS); H=10
def sha(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(",",":")).encode()).hexdigest()
def sample_world(rng,center=None):
    if center is None:return rng.choice(r.DOMAIN)
    w=[math.exp(-.8*sum(abs(a-b) for a,b in zip(v,center))) for v in r.DOMAIN]
    return rng.choices(r.DOMAIN,weights=w,k=1)[0]
def make(seed,n,test=False):
    rng=random.Random(seed); public=[]; hidden=[]
    names_pool=("Iris","Jade","Kite","Lynx","Moss","Nova","Opal","Pine","Quartz") if test else ("Ada","Ben","Cleo","Dara","Eli","Faye","Gus","Hana","Ivan")
    for k in range(n):
        regime="signal" if k%2==0 else "null"
        v0=sample_world(rng);v1=sample_world(rng,v0)
        extrap=[2*b-a for a,b in zip(v0,v1)]
        v2=sample_world(rng,extrap) if regime=="signal" else sample_world(rng)
        names=rng.sample(names_pool,3);i,j=rng.sample(range(3),2)
        lang="en" if (k//2)%2==0 else "ru"
        s=r.statement(names,i,j,v2[i]-v2[j],lang,rng,test)
        public.append({"id":k,"names":names,"hard":[{"text":s["text"]}],"witness":[],"history":[v0,v1] if regime=="signal" else [],"regime":regime,"lang":lang})
        hidden.append(v2)
    return public,hidden
def restore(seed):
    s=next(x["extractor"] for x in parent["results"] if x["seed"]==seed)
    net=r.Extractor(s["vocab"],seed)
    net.a=copy.deepcopy(s["a"]);net.b=copy.deepcopy(s["b"]);net.steps=s["steps"]
    assert sha(net.state())==sha(s)
    return net
def prepare(row,extractor):
    c,reason=r.graph(row,extractor,False)
    q=r.choose(c)
    if not q:return None
    _,i,j,groups=q
    prior=[len(groups.get(g,[]))/len(c) for g in GAPS]
    past=row["history"]
    prev=past[-1][i]-past[-1][j] if past else 0
    delta=prev-(past[-2][i]-past[-2][j]) if past else 0
    # Only observed history, candidate counts, and proposed question enter model.
    x=prior+[prev/8,delta/8,int(bool(past))]+[int(g==prev) for g in GAPS]+[int(g==max(-8,min(8,prev+delta))) for g in GAPS]+[int((i,j)==p) for p in ((0,1),(0,2),(1,2))]
    return {"id":row["id"],"regime":row["regime"],"lang":row["lang"],"pair":[i,j],"prior":prior,"x":x,"prev":prev,"delta":delta,"groups":groups}
def normalize(a):
    s=sum(a)
    return [v/s for v in a]
def trend(q):
    if q["regime"]=="null":return q["prior"]
    return normalize([p*math.exp(-.65*abs(g-q["prev"]-q["delta"])) for p,g in zip(q["prior"],GAPS)])
def persistence(q):
    if q["regime"]=="null":return q["prior"]
    return normalize([p*math.exp(-.65*abs(g-q["prev"])) for p,g in zip(q["prior"],GAPS)])
def argmax(p):return max(range(len(p)),key=lambda i:p[i])
class Net:
    def __init__(self,seed,dim):
        rng=random.Random(seed)
        self.a=[[rng.uniform(-.12,.12) for _ in range(dim+1)] for _ in range(H)]
        self.b=[[rng.uniform(-.12,.12) for _ in range(H+1)] for _ in range(K)]
        self.steps=0
    def forward(self,q):
        x=q["x"]+[1.]
        z=[math.tanh(sum(a*b for a,b in zip(w,x))) for w in self.a]
        # Learn residual distribution relative to a candidate-count prior.
        logits=[sum(a*b for a,b in zip(w,z+[1.]))+math.log(max(p,1e-12)) if p>0 else -1e9 for w,p in zip(self.b,q["prior"])]
        mx=max(logits);p=normalize([math.exp(v-mx) for v in logits])
        return x,z,p
    def step(self,q,y):
        x,z,p=self.forward(q)
        e=[int(i==y)-p[i] for i in range(K)]
        old=[w[:] for w in self.b];lr=.025
        for j in range(H):
            d=sum(e[i]*old[i][j] for i in range(K))*(1-z[j]*z[j])
            for k,v in enumerate(x):self.a[j][k]+=lr*d*v
        for i in range(K):
            for j,v in enumerate(z+[1.]):self.b[i][j]+=lr*e[i]*v
        self.steps+=1
    def state(self):return {"a":self.a,"b":self.b,"steps":self.steps}
def average(ps):return [sum(p[i] for p in ps)/len(ps) for i in range(K)]
def predict(nets,q):
    ps=[m.forward(q)[2] for m in nets[:2]]
    dis=.5*sum(abs(a-b) for a,b in zip(*ps))
    p2=average(ps)
    # Dynamic third activated by disagreement or low confidence.
    use=dis>=.10 or max(p2)<.55
    pd=average(ps+[nets[2].forward(q)[2]]) if use else p2
    return pd,dis,2+int(use)
def labeled(rows,hidden,extractor):
    out=[]
    for row,v in zip(rows,hidden):
        q=prepare(row,extractor)
        if q:
            i,j=q["pair"];y=GAPS.index(v[i]-v[j])
            if q["prior"][y]>0:out.append((q,y))
    return out
def error_features(p,dis,q):
    return [1.,1-max(p),dis,int(q["regime"]=="null"),-sum(v*math.log(max(v,1e-12)) for v in p)/math.log(K)]
def self_fit(rows,nets):
    w=[0.]*5
    for _ in range(10):
        for q,y in rows:
            p,d,_=predict(nets,q);x=error_features(p,d,q)
            err=int(argmax(p)!=y);pred=r.sigmoid(sum(a*b for a,b in zip(w,x)))
            for i in range(5):w[i]+=.05*(err-pred)*x[i]
    return w
def stats():
    return {"n":0,"correct":0,"logloss_sum":0.,"brier_sum":0.,"calls":0}
def add(s,p,y,calls=0):
    s["n"]+=1;s["correct"]+=int(argmax(p)==y);s["logloss_sum"]-=math.log(max(p[y],1e-12));s["brier_sum"]+=sum((v-int(i==y))**2 for i,v in enumerate(p));s["calls"]+=calls
def run(seed):
    extractor=restore(seed); ph=sha(extractor.state())
    train,ht=make(seed+110000,1000);va,hv=make(seed+120000,240);te,he=make(seed+130000,480,True)
    tr=labeled(train,ht,extractor);val=labeled(va,hv,extractor)
    nets=[Net(seed*10+j,len(tr[0][0]["x"])) for j in range(3)]; initial=[sha(n.state()) for n in nets]
    for j,n in enumerate(nets):
        rng=random.Random(seed+j)
        for _ in range(8):
            ix=list(range(len(tr)));rng.shuffle(ix)
            for k in ix:n.step(*tr[k])
    sw=self_fit(val,nets)
    val_error=sum(argmax(predict(nets,q)[0])!=y for q,y in val)/len(val)
    # Forecast every public episode before opening its simulated response.
    pre=[];chain="GENESIS"
    for row in te:
        q=prepare(row,extractor)
        if not q:continue
        p,dis,calls=predict(nets,q)
        # Refuse confidence-based guesses as verified facts even when one is likely.
        rec={"id":q["id"],"regime":q["regime"],"lang":q["lang"],"pair":q["pair"],"priors":{"frequency":q["prior"],"persistence":persistence(q),"trend":trend(q),"learned":p},"self_error":r.sigmoid(sum(a*b for a,b in zip(sw,error_features(p,dis,q)))),"calls":calls,"previous":chain}
        chain=sha(rec);pre.append({"record":rec,"sha256":chain})
    # Local persisted precommit, internal timestamp only. No answer fields included.
    path=Path(f"forecast-precommit-{seed}.json");path.write_text(json.dumps(pre,indent=2),encoding="utf-8")
    disk=json.loads(path.read_text());last="GENESIS"
    for item in disk:
        assert item["record"]["previous"]==last and sha(item["record"])==item["sha256"];last=item["sha256"]
    assert last==chain
    agg={reg:{m:stats() for m in ("frequency","persistence","trend","learned")} for reg in ("signal","null")}
    self_s={"n":0,"brier_sum":0.,"baseline_brier_sum":0.}
    recovered=0;invalid=0;settled=[]
    for item in disk:
        q=item["record"];v=he[q["id"]];i,j=q["pair"];y=GAPS.index(v[i]-v[j])
        if q["priors"]["frequency"][y]==0:invalid+=1
        for m,p in q["priors"].items():add(agg[q["regime"]][m],p,y,q["calls"] if m=="learned" else 0)
        err=int(argmax(q["priors"]["learned"])!=y);self_s["n"]+=1
        self_s["brier_sum"]+=(q["self_error"]-err)**2;self_s["baseline_brier_sum"]+=(val_error-err)**2
        prepared=prepare(te[q["id"]],extractor)
        c=prepared["groups"].get(GAPS[y],[])
        if r.consensus(c)==r.target(v) and r.target(v)!=2:recovered+=1
        settled.append({"forecast_sha256":item["sha256"],"observed_gap":GAPS[y],"correct":not err})
    Path(f"forecast-settlement-{seed}.json").write_text(json.dumps(settled,indent=2),encoding="utf-8")
    return {"seed":seed,"test_total":len(te),"forecast_count":len(disk),"train_count":len(tr),"val_count":len(val),"precommit_sha256":sha(disk),"chain_tip":chain,"settlement_sha256":sha(settled),"invalid_support":invalid,"simulated_recovered":recovered,"aggregate":agg,"self_error":self_s,"parent_extractor_unchanged":sha(extractor.state())==ph,"initial_weights":initial,"final_weights":[sha(n.state()) for n in nets],"weights":[n.state() for n in nets],"self_weights":sw,"public_test_sha256":sha(te),"hidden_test_sha256":sha(he)}
def main():
    runs=[run(s) for s in SEEDS]
    agg={}
    for reg in ("signal","null"):
        agg[reg]={}
        for mode in ("frequency","persistence","trend","learned"):
            s={k:sum(x["aggregate"][reg][mode][k] for x in runs) for k in stats()}
            s["accuracy"]=s["correct"]/s["n"];s["logloss"]=s["logloss_sum"]/s["n"];s["brier"]=s["brier_sum"]/s["n"];agg[reg][mode]=s
    self_s={k:sum(x["self_error"][k] for x in runs) for k in runs[0]["self_error"]}
    self_s["brier"]=self_s["brier_sum"]/self_s["n"];self_s["baseline_brier"]=self_s["baseline_brier_sum"]/self_s["n"]
    a=agg["signal"];best=max(a[m]["accuracy"] for m in ("frequency","persistence","trend"))
    gate=a["learned"]["accuracy"]>best and a["learned"]["logloss"]<min(a[m]["logloss"] for m in ("frequency","persistence","trend")) and self_s["brier"]<=self_s["baseline_brier"] and all(x["invalid_support"]==0 for x in runs)
    d={"schema":"janus.triforce.r1e.predictive_semantic.v1","git_sha":os.getenv("GITHUB_SHA"),"run_id":os.getenv("GITHUB_RUN_ID"),"parent_blob":"48aa9d018288cb43307d5eaefdf6cfe8bdc5cdee","source_interfaces":{"micro_self_tachyon":"https://github.com/Hawkar-usls/Janus-Demiurge/pull/988","akinator":"https://github.com/Hawkar-usls/Janus-Demiurge/pull/999","living_pulse":"https://github.com/Hawkar-usls/Janus-Demiurge/pull/991"},"aggregate":agg,"self_error":self_s,"gate":"PASS" if gate else "HOLD","HOME":"HOLD","GS":"UNCHANGED","native_weights":"NOT_TESTED","external_api_calls":0,"limitations":["synthetic temporal generator; not directly comparable to R1-D 78/461","predictor learns bounded numeric relation after inherited text extraction; not open semantic generation","null regime has no past observations; no claims of foreseeing unpredictable events","three independent trained initializations; third routed conditionally, not newly born on demand","self-error head predicts top-1 error, not its future weight changes","simulated answer revealed after internally persisted forecasts, not independently timestamped BEACON","real organs inspected by PR but not invoked; BEATMAKER live integration pending"],"results":runs}
    Path("triforce-r1e-receipt.json").write_text(json.dumps(d,indent=2),encoding="utf-8")
    print(json.dumps(d,indent=2))
if __name__=="__main__":main()
