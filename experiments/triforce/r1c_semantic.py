"""TRIFORCE R1-C: bounded textual relation reconstruction.
Synthetic controlled grammar, not general language or native JANUS.
Only observed statements enter inference; latent labels are used in supervised training/evaluation.
"""
import copy, hashlib, itertools, json, math, os, random, re
from pathlib import Path
P=Path("data/JANUS-TRIFORCE-R1B-NEURAL-RECEIPT-2026-12-08.json")
raw=P.read_bytes()
assert hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()=="743b85fa46d5084b43a59819512ae6a3f26a9aa6"
parent=json.loads(raw)
SEEDS=(831,832,833)
TRAIN,TEST,EPOCHS=720,480,8
DOMAIN=[(a,b,0) for a in range(-4,5) for b in range(-4,5) if a!=b and a and b]
def sha(x): return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(",",":")).encode()).hexdigest()
def label(v):
    a,b,c=v
    return 0 if abs(a-c)<abs(b-c) else 1 if abs(a-c)>abs(b-c) else 2
def sentence(names,i,j,d,style):
    if style==0: return f"{names[i]} is {abs(d)} steps {'above' if d>0 else 'below'} {names[j]}"
    return f"{names[j]} lies {abs(d)} levels {'lower' if d>0 else 'higher'} than {names[i]}"
def parse(s,names):
    m=re.fullmatch(r"(\w+) is (\d+) steps (above|below) (\w+)",s)
    if m: return names.index(m[1]),names.index(m[4]),int(m[2])*(1 if m[3]=="above" else -1)
    m=re.fullmatch(r"(\w+) lies (\d+) levels (lower|higher) than (\w+)",s)
    if m: return names.index(m[4]),names.index(m[1]),int(m[2])*(1 if m[3]=="lower" else -1)
    raise ValueError("unknown grammar")
def make(seed,n,test=False):
    r=random.Random(seed); rows=[]
    pool=("Iris","Jade","Kite","Lynx","Moss","Nova","Opal","Pine","Quartz") if test else ("Ada","Ben","Cleo","Dara","Eli","Faye","Gus","Hana","Ivan")
    for k in range(n):
        v=r.choice([x for x in DOMAIN if label(x)!=2])
        names=r.sample(pool,3); perm=r.sample(range(3),3); edges=[(perm[0],perm[1]),(perm[1],perm[2])]
        def say(i,j,d): return sentence(names,i,j,d,1 if test else 0)
        i,j=edges[0]; a,b=edges[1]; gap=v[a]-v[b]
        hard=[say(i,j,v[i]-v[j])]; witness=[]
        kind=("complete","missing","repair","conflict")[k%4]
        if kind=="complete": hard.append(say(a,b,gap))
        elif kind=="repair":
            for _ in range(2):
                error=r.choice([-1,1]) if r.random()<.18 else 0
                d=gap+error
                if d==0: d=gap
                witness.append(say(a,b,d))
        elif kind=="conflict": hard.append(say(i,j,-(v[i]-v[j])))
        rows.append({"names":names,"hard":hard,"witness":witness,"kind":kind,"y":label(v)})
    return rows
def candidates(row,policy):
    names=row["names"]; hard=[parse(x,names) for x in row["hard"]]
    base=[v for v in DOMAIN if all(v[i]-v[j]==d for i,j,d in hard)]
    if not base: return [],"conflict"
    if policy=="hard": return base,"hard"
    w=[parse(x,names) for x in row["witness"]]
    if len(w)==2 and w[0]==w[1]:
        i,j,d=w[0]; narrowed=[v for v in base if v[i]-v[j]==d]
        if narrowed: return narrowed,"corroborated_simulated"
    return base,"hard"
def gate(c):
    ys={label(v) for v in c}
    return next(iter(ys)) if len(ys)==1 and 2 not in ys else None
def sigmoid(x): return 1/(1+math.exp(-max(-35,min(35,x))))
class Net:
    def __init__(self,state): self.s=copy.deepcopy(state)
    def f(self,v,t=0):
        x=[q/4 for q in v]+[1.]
        z=[math.tanh(sum(a*b for a,b in zip(w,x))) for w in self.s["a"]]
        p=sigmoid(sum(a*b for a,b in zip(self.s["b"][t],z+[1.])))
        return x,z,p
    def pred(self,v): return self.f(v)[2]
    def step(self,v,y,t=0):
        x,z,p=self.f(v,t); target=1-y if t==0 else y
        d=target-p; w=self.s["b"][t][:]; lr=.025
        for j in range(len(z)):
            dh=d*w[j]*(1-z[j]*z[j])
            for k in range(4): self.s["a"][j][k]+=lr*dh*x[k]
            self.s["b"][t][j]+=lr*d*z[j]
        self.s["b"][t][-1]+=lr*d; self.s["steps"]+=1
def predict(nets,c,dynamic=True):
    p=[sum(n.pred(v) for v in c)/len(c) for n in nets[:2]]
    if len(nets)>2 and (not dynamic or abs(p[0]-p[1])>=.10 or abs(sum(p)/2-.5)<.15):
        p.append(sum(nets[2].pred(v) for v in c)/len(c))
    return int(sum(p)/len(p)<.5),len(p)
def evaluate(nets,rows,mode):
    out={"total":0,"correct":0,"answered":0,"false_on_hard_ambiguity_without_witness":0,"answered_conflict":0,"calls":0,"by_kind":{}}
    for r in rows:
        c,reason=candidates(r,"hard" if mode=="hard_symbolic" else "witness")
        g=gate(c)
        pred=None; calls=0
        if g is not None:
            if mode in ("hard_symbolic","witness_symbolic"): pred=g
            else: pred,calls=predict(nets,c,mode!="neural_all")
        elif mode=="unsafe_neural" and c:
            pred,calls=predict(nets,c)
        bucket=out["by_kind"].setdefault(r["kind"],{"total":0,"correct":0,"answered":0})
        for b in (out,bucket):
            b["total"]+=1; b["answered"]+=int(pred is not None); b["correct"]+=int(pred==r["y"])
        out["calls"]+=calls
        if not r["witness"] and gate(candidates(r,"hard")[0]) is None and pred is not None: out["false_on_hard_ambiguity_without_witness"]+=1
        if r["kind"]=="conflict" and pred is not None: out["answered_conflict"]+=1
    out["accuracy_all"]=out["correct"]/out["total"]; out["accuracy_answered"]=out["correct"]/out["answered"] if out["answered"] else None
    return out
def old_data(seed,n=600):
    r=random.Random(seed); rows=[]
    while len(rows)<n:
        v=[r.uniform(-1.35,1.35) for _ in range(3)]
        rows.append(([x*4 for x in v],int(abs(v[2]-v[0])<abs(v[2]-v[1])),int(v[0]-v[1]+.5*v[2]>0)))
    return rows
def retention(nets,rows):
    return [sum(int(sum(n.f(v,t)[2] for n in nets[:2])/2>=.5)==r[t+1] for r in rows for v in [r[0]])/len(rows) for t in (0,1)]
def run(seed):
    receipt=next(r for r in parent["results"] if r["seed"]==seed)
    frozen=[Net(s) for s in receipt["weights"]["structured"]]
    learned=copy.deepcopy(frozen); control=copy.deepcopy(frozen)
    # Training is on consistent inferred candidates only, never on hidden positions.
    tr=make(seed+31000,TRAIN); te=make(seed+41000,TEST,True)
    replay=old_data(seed+51000,TRAIN); rt=old_data(seed+61000)
    rng=random.Random(seed+71000)
    eligible=[]
    for row in tr:
        c,reason=candidates(row,"witness")
        g=gate(c)
        if g is not None and g==row["y"]: eligible.append((c,row["y"]))
    for n,nn in zip(learned,control):
        for epoch in range(EPOCHS):
            for j in range(len(eligible)):
                c,y=rng.choice(eligible); v=rng.choice(c)
                nn.step(v,y)
                if j%4==0:
                    v,old0,old1=rng.choice(replay)
                    # Preserve both parent tasks using the same total update count.
                    if j%8==0: n.step(v,1-old0,0)
                    else: n.step(v,old1,1)
                else: n.step(v,y)
    arms={"hard_symbolic":evaluate([],te,"hard_symbolic"),"witness_symbolic":evaluate([],te,"witness_symbolic"),"frozen_neural":evaluate(frozen,te,"neural_dynamic"),"adapted_neural":evaluate(learned,te,"neural_dynamic"),"adapted_all":evaluate(learned,te,"neural_all"),"no_gate":evaluate(learned,te,"unsafe_neural")}
    return {"seed":seed,"train_hash":sha(tr),"test_hash":sha(te),"eligible_training":len(eligible),"arms":arms,"retention_before":retention(frozen,rt),"retention_after":retention(learned,rt),"retention_no_replay":retention(control,rt),"parent_hashes":[sha(n.s) for n in frozen],"candidate_hashes":[sha(n.s) for n in learned],"weights":[n.s for n in learned]}
def main():
    runs=[run(s) for s in SEEDS]; agg={}
    for mode in runs[0]["arms"]:
        a={k:sum(r["arms"][mode][k] for r in runs) for k in ("total","correct","answered","false_on_hard_ambiguity_without_witness","answered_conflict","calls")}
        a["accuracy_all"]=a["correct"]/a["total"]; a["accuracy_answered"]=a["correct"]/a["answered"] if a["answered"] else None
        a["by_kind"]={kind:{k:sum(r["arms"][mode]["by_kind"][kind][k] for r in runs) for k in ("total","correct","answered")} for kind in ("complete","missing","repair","conflict")}
        agg[mode]=a
    a=agg["adapted_neural"]; baseline=agg["witness_symbolic"]
    ret=min(min(b-a for a,b in zip(r["retention_before"],r["retention_after"])) for r in runs)
    # Gate requires non-regression against exact symbolic competitor, not just improvement against missing information.
    passed=a["correct"]>=baseline["correct"] and a["answered_conflict"]==0 and a["false_on_hard_ambiguity_without_witness"]==0 and ret>=-.05
    d={"schema":"janus.triforce.r1c.controlled_text.v1","git_sha":os.getenv("GITHUB_SHA"),"run_id":os.getenv("GITHUB_RUN_ID"),"parent_blob":"743b85fa46d5084b43a59819512ae6a3f26a9aa6","scope":"controlled English templates, bounded signed-gap inference and inherited MLP fine-tuning","aggregate":agg,"worst_retention_delta":ret,"gate":"PASS" if passed else "HOLD","HOME":"HOLD","GS":"UNCHANGED","native_weights":"NOT_TESTED","external_api_calls":0,"limitations":["symbolic parser and enumerated finite hypothesis domain; not open language","witnesses are independently corrupted draws from the same synthetic truth, not live BEACON","neural gate uses symbolic uniqueness; neural model does not independently discover graph structure","replay uses newly generated numerical proxy tasks, not native history","third inherited and conditionally routed; no new third birth","no live TACHYON or EGO or other organ integration"],"results":runs}
    Path("triforce-r1c-receipt.json").write_text(json.dumps(d,indent=2),encoding="utf-8")
    print(json.dumps(d,indent=2))
if __name__=="__main__": main()
