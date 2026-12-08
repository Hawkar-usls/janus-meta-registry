"""TRIFORCE R1-B: synthetic neural relation learning, isolated from native JANUS.
All labels are generated offline. Test roles are not passed to recovery.
"""
import copy, hashlib, json, math, os, random
from pathlib import Path
SEEDS=(831,832,833)
H=12
N=900
TEST=600
EPOCHS=16
DISAGREE=0.10
def digest(o):
    return hashlib.sha256(json.dumps(o,sort_keys=True,separators=(",",":")).encode()).hexdigest()
def data(seed,n,shift=False):
    rng=random.Random(seed); rows=[]
    for _ in range(n):
        v=[rng.uniform(-1.35 if shift else -1,1.35 if shift else 1) for _ in range(3)]
        # Relational label: is Spirit closer to Father than to Son?
        y=int(abs(v[2]-v[0]) < abs(v[2]-v[1]))
        old=int(v[0]-v[1]+0.5*v[2]>0)
        p=rng.sample(range(3),3); raw=[v[i] for i in p]
        # Corrupted primary and two separately simulated noisy witnesses.
        bad=p[1:]+p[:1]
        def witness():
            q=p[:]
            if rng.random()<.12:
                a,b=rng.sample(range(3),2); q[a],q[b]=q[b],q[a]
            return q
        rows.append((raw,p,bad,witness(),witness(),y,old))
    return rows
def bind(raw,p):
    x=[0.0]*3
    for v,k in zip(raw,p): x[k]=v
    return x
def recover(bad,a,b):
    # Two independent-channel agreement; no true roles or target labels.
    # The primary is included only as a fallback if it agrees with a witness.
    for p,q in ((a,b),(bad,a),(bad,b)):
        if p==q and sorted(p)==[0,1,2]: return p
    return None
def feat(row,mode):
    raw,p,bad,a,b,*_=row
    if mode=="raw": return raw
    if mode=="sorted": return sorted(raw)
    if mode=="corrupt": return bind(raw,bad)
    if mode=="recover":
        q=recover(bad,a,b)
        return None if q is None else bind(raw,q)
    return bind(raw,p)
def sig(x): return 1/(1+math.exp(-max(-35,min(35,x))))
class Net:
    def __init__(self,seed):
        r=random.Random(seed)
        self.a=[[r.uniform(-.6,.6) for _ in range(4)] for _ in range(H)]
        self.b=[[r.uniform(-.4,.4) for _ in range(H+1)] for _ in range(2)]
        self.steps=0
    def forward(self,x,t):
        x=x+[1.]
        z=[math.tanh(sum(a*b for a,b in zip(w,x))) for w in self.a]
        p=sig(sum(a*b for a,b in zip(self.b[t],z+[1.])))
        return x,z,p
    def predict(self,x,t=0): return self.forward(x,t)[2]
    def step(self,x,y,t):
        x,z,p=self.forward(x,t); d=y-p; w=self.b[t][:]; rate=.08
        for j in range(H):
            dh=d*w[j]*(1-z[j]*z[j])
            for k in range(4): self.a[j][k]+=rate*dh*x[k]
            self.b[t][j]+=rate*d*z[j]
        self.b[t][-1]+=rate*d; self.steps+=1
    def state(self): return {"a":self.a,"b":self.b,"steps":self.steps}
def fit(net,rows,mode,seed,epochs,old=False,replay=False,focus=None):
    rng=random.Random(seed); ix=list(range(len(rows)))
    for _ in range(epochs):
        rng.shuffle(ix)
        for j,i in enumerate(ix):
            row=rows[i]; x=feat(row,mode)
            if old: net.step(x,row[-1],1)
            else:
                # Equal total SGD updates for all arms. Every fifth update is retention replay.
                if replay and j%5==0: net.step(x,row[-1],1)
                else:
                    if focus and j%3==0: row=rows[rng.choice(focus)]; x=feat(row,mode)
                    net.step(x,row[-2],0)
def eval_arm(nets,rows,mode,policy="all",task=0):
    correct=covered=used=0
    for row in rows:
        x=feat(row,mode)
        if x is None: continue
        ps=[n.predict(x,task) for n in nets[:2]]
        if policy=="single": ps=ps[:1]
        if len(nets)>2 and (policy=="all" or (policy=="dynamic" and (abs(ps[0]-ps[1])>=DISAGREE or abs(sum(ps)/2-.5)<.15))):
            ps.append(nets[2].predict(x,task))
        used+=len(ps); covered+=1
        correct+=int((sum(ps)/len(ps)>=.5)==bool(row[-2 if task==0 else -1]))
    return {"correct":correct,"total":len(rows),"covered":covered,"accuracy_all":correct/len(rows),"accuracy_covered":correct/covered if covered else None,"mean_head_calls":used/len(rows)}
def run(seed):
    tr=data(seed,N); te=data(seed+100000,TEST,True); val=data(seed+200000,300)
    out={}; states={}; details={}
    for mode in ("raw","sorted","structured"):
        nets=[Net(seed*10+j) for j in range(2)]
        initial=[digest(n.state()) for n in nets]
        for j,n in enumerate(nets): fit(n,tr,mode,seed+j,4,old=True)
        retention_before=eval_arm(nets,te,mode,"two",1)
        if mode=="structured": no_replay=copy.deepcopy(nets[0]); fit(no_replay,tr,mode,seed,EPOCHS,replay=False)
        for j,n in enumerate(nets): fit(n,tr,mode,seed+j,EPOCHS,replay=True)
        focus=[i for i,r in enumerate(tr) if abs(nets[0].predict(feat(r,mode))-nets[1].predict(feat(r,mode)))>=DISAGREE]
        trigger_rate=sum(abs(nets[0].predict(feat(r,mode))-nets[1].predict(feat(r,mode)))>=DISAGREE for r in val)/len(val)
        # A third net is actually instantiated and trained only if validation disagreement exists.
        born=trigger_rate>=.02
        if born:
            third=Net(seed*10+2)
            fit(third,tr,mode,seed+2,4,old=True)
            fit(third,tr,mode,seed+2,EPOCHS,replay=True,focus=focus)
            nets.append(third)
        out[mode+"_two"]=eval_arm(nets,te,mode,"two")
        out[mode+"_all"]=eval_arm(nets,te,mode,"all")
        out[mode+"_dynamic"]=eval_arm(nets,te,mode,"dynamic")
        details[mode]={"third_born":born,"validation_disagreement_rate":trigger_rate,"focus_train_count":len(focus),"retention_before":retention_before,"retention_after":eval_arm(nets,te,mode,"two",1),"initial_hashes":initial,"final_hashes":[digest(n.state()) for n in nets],"updates":[n.steps for n in nets]}
        states[mode]=[n.state() for n in nets]
        if mode=="structured":
            out["corrupt"]=eval_arm(nets,te,"corrupt","two")
            out["recovered"]=eval_arm(nets,te,"recover","two")
            out["single"]=eval_arm(nets,te,mode,"single")
            details[mode]["retention_no_replay_single"]=eval_arm([no_replay,no_replay],te,mode,"single",1)
            details[mode]["retention_replay_single"]=eval_arm(nets,te,mode,"single",1)
    return {"seed":seed,"train_sha256":digest(tr),"test_sha256":digest(te),"validation_sha256":digest(val),"arms":out,"details":details,"weights":states}
def main():
    results=[run(s) for s in SEEDS]
    names=results[0]["arms"]
    agg={k:{a:sum(r["arms"][k][a] for r in results) for a in ("correct","total","covered")} for k in names}
    for k,a in agg.items(): a["accuracy_all"]=a["correct"]/a["total"]
    delta=agg["structured_two"]["accuracy_all"]-agg["sorted_two"]["accuracy_all"]
    retention=[r["details"]["structured"]["retention_after"]["accuracy_all"]-r["details"]["structured"]["retention_before"]["accuracy_all"] for r in results]
    passed=delta>=.10 and all(x>=-.05 for x in retention) and agg["structured_two"]["accuracy_all"]>=.80
    receipt={"schema":"janus.triforce.r1b.synthetic_neural.v1","git_sha":os.getenv("GITHUB_SHA"),"run_id":os.getenv("GITHUB_RUN_ID"),"r1a_receipt_blob":"8e2abbb105bcd725a4e292f78eb957b55747b659","scope":"synthetic MLP with actual SGD-trained weights; not native JANUS","parameters_per_head":H*4+2*(H+1),"disagreement_threshold":DISAGREE,"seeds":SEEDS,"aggregate":agg,"delta_two_vs_sorted":delta,"retention_deltas":retention,"pilot_gate":"PASS" if passed else "HOLD","HOME":"HOLD","GS":"UNCHANGED","native_weights":"NOT_TESTED","external_api_calls":0,"limitations":["synthetic witness channels share generator; no live BEACON","structured role IDs available in clean arm; no oracle IDs used by recovered arm","two-head arms matched for parameters and updates; third and single arms cost differs","dynamic third born from validation threshold, trained on training disagreement; dynamic inference is routing, not new training","no live TACHYON, EGO, KEY, ROWAN or other organ integration","retention is synthetic proxy, not actual R1-A or native retention"],"results":results}
    Path("triforce-r1b-receipt.json").write_text(json.dumps(receipt,indent=2),encoding="utf-8")
    # Full JSON in logs for durable copy into registry; artifact also stores it.
    print(json.dumps(receipt,indent=2))
if __name__=="__main__": main()
