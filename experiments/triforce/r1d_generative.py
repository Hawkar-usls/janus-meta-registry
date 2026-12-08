"""R1-D: learned polarity extraction + generated relation triples, bounded bilingual text.
No live organs, no external API. Parent R1-C weights frozen; new text weights trained.
"""
import hashlib,json,math,os,random,re,copy
from pathlib import Path
P=Path("data/JANUS-TRIFORCE-R1C-SEMANTIC-RECEIPT-2026-12-08.json")
raw=P.read_bytes()
assert hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()=="973d1fbf2cc3bd321cb27cea56deac26a7aa5941"
parent=json.loads(raw)
SEEDS=(831,832,833)
DOMAIN=[(a,b,0) for a in range(-4,5) for b in range(-4,5) if a!=b and a and b]
def sha(x): return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(",",":")).encode()).hexdigest()
def target(v):
    a,b,c=v
    return 0 if abs(a-c)<abs(b-c) else 1 if abs(a-c)>abs(b-c) else 2
def words(s): return re.findall(r"[^\W\d_]+|\d+",s.lower(),re.UNICODE)
def statement(names,i,j,d,lang,r,test):
    # Random orientation; gold triple is defined relative to first mention.
    if r.random()<.5: i,j,d=j,i,-d
    a,b=names[i],names[j]; k=abs(d)
    if lang=="en":
        cue=r.choice(("above","higher") if d>0 else ("below","lower"))
        s=r.choice([f"{a} is {k} levels {cue} than {b}",f"{a} sits {k} steps {cue} {b}"] if not test else [f"{a} stands {k} units {cue} relative to {b}",f"measured: {a} {cue} {b} by {k}"])
    else:
        cue=r.choice(("выше","над") if d>0 else ("ниже","под"))
        s=r.choice([f"{a} на {k} уровня {cue} {b}",f"{a} находится {cue} {b} на {k} шага"] if not test else [f"измерение: {a} {cue} {b} на {k}",f"{a} расположен на {k} единиц {cue} {b}"])
    return {"text":s,"gold":[i,j,d]}
def tokenize(s,names):
    t=words(s); lookup={n.lower():i for i,n in enumerate(names)}
    ids=[lookup[w] for w in t if w in lookup]; nums=[int(w) for w in t if w.isdigit()]
    if len(ids)!=2 or ids[0]==ids[1] or len(nums)!=1: return None
    return ids,nums[0], [w for w in t if w not in lookup and not w.isdigit()]
def sigmoid(x): return 1/(1+math.exp(-max(-35,min(35,x))))
class Extractor:
    def __init__(self,vocab,seed):
        self.vocab=vocab; self.index={w:i for i,w in enumerate(vocab)}; r=random.Random(seed)
        self.a=[[r.uniform(-.3,.3) for _ in range(len(vocab)+1)] for _ in range(8)]
        self.b=[r.uniform(-.3,.3) for _ in range(9)]; self.steps=0
    def forward(self,t):
        ix=sorted({self.index[w] for w in t if w in self.index})+[len(self.vocab)]
        z=[math.tanh(sum(w[i] for i in ix)) for w in self.a]
        return ix,z,sigmoid(sum(a*b for a,b in zip(self.b,z+[1.])))
    def step(self,t,y):
        ix,z,p=self.forward(t); err=y-p; old=self.b[:]
        for j in range(8):
            d=.06*err*old[j]*(1-z[j]*z[j])
            for i in ix:self.a[j][i]+=d
            self.b[j]+=.06*err*z[j]
        self.b[-1]+=.06*err; self.steps+=1
    def state(self):return {"vocab":self.vocab,"a":self.a,"b":self.b,"steps":self.steps}
    def triple(self,s,names):
        t=tokenize(s,names)
        if t is None:return None
        ids,k,ws=t; p=self.forward(ws)[2]
        if max(p,1-p)<.80:return None
        return [ids[0],ids[1],k if p>=.5 else -k]
def norm(e):
    if e is None:return None
    i,j,d=e
    return (i,j,d) if i<j else (j,i,-d)
def make(seed,n,test=False):
    r=random.Random(seed); rows=[]
    pool=("Iris","Jade","Kite","Lynx","Moss","Nova","Opal","Pine","Quartz") if test else ("Ada","Ben","Cleo","Dara","Eli","Faye","Gus","Hana","Ivan")
    for k in range(n):
        v=r.choice([x for x in DOMAIN if target(x)!=2]); names=r.sample(pool,3); p=r.sample(range(3),3)
        i,j=p[:2]; a,b=p[1:]; gap=v[a]-v[b]; lang=("en","ru")[(k//4)%2]
        def say(i,j,d):return statement(names,i,j,d,lang,r,test)
        hard=[say(i,j,v[i]-v[j])]; witness=[]
        kind=("complete","missing","repair","conflict")[k%4]
        if kind=="complete":hard.append(say(a,b,gap))
        if kind=="repair":
            for _ in range(2):
                d=gap+(r.choice((-1,1)) if r.random()<.18 else 0)
                witness.append(say(a,b,d or gap))
        if kind=="conflict":hard.append(say(i,j,-(v[i]-v[j])))
        rows.append({"names":names,"hard":hard,"witness":witness,"kind":kind,"lang":lang,"truth":v,"y":target(v)})
    return rows
def graph(row,net,oracle=False):
    def read(s):return norm(s["gold"] if oracle else net.triple(s["text"],row["names"]))
    h=[read(s) for s in row["hard"]]; w=[read(s) for s in row["witness"]]
    if None in h:return [],"unknown_extraction"
    def filt(vs,edges):return [v for v in vs if all(v[i]-v[j]==d for i,j,d in edges)]
    c=filt(DOMAIN,h)
    if not c:return [],"conflict"
    if len(w)==2 and w[0] is not None and w[0]==w[1]:
        narrowed=filt(c,[w[0]])
        if narrowed:c=narrowed
    return c,"candidate"
def consensus(c):
    z={target(v) for v in c}
    return next(iter(z)) if len(z)==1 and 2 not in z else None
def parent_prob(state,v,t=0):
    x=[q/4 for q in v]+[1.]
    z=[math.tanh(sum(a*b for a,b in zip(w,x))) for w in state["a"]]
    return sigmoid(sum(a*b for a,b in zip(state["b"][t],z+[1.])))
def infer(c,states):
    if consensus(c) is None:return None,0
    p=[sum(parent_prob(n,v) for v in c)/len(c) for n in states[:2]]
    if len(states)>2 and (abs(p[0]-p[1])>=.10 or abs(sum(p)/2-.5)<.15):p.append(sum(parent_prob(states[2],v) for v in c)/len(c))
    return int(sum(p)/len(p)<.5),len(p)
def entropy(vs):
    n=len(vs)
    return -sum((k/n)*math.log2(k/n) for y in range(3) if (k:=sum(target(v)==y for v in vs)))
def choose(c):
    if not c:return None
    best=None
    for i,j in ((0,1),(0,2),(1,2)):
        groups={}
        for v in c:groups.setdefault(v[i]-v[j],[]).append(v)
        gain=entropy(c)-sum(len(g)/len(c)*entropy(g) for g in groups.values())
        if best is None or gain>best[0]:best=(gain,i,j,groups)
    return best if best and best[0]>1e-9 else None
def evaluate(rows,net,states,mode):
    out={"total":0,"correct":0,"answered":0,"conflict_answered":0,"ambiguous_answered":0,"extraction_total":0,"extraction_correct":0,"extraction_covered":0,"calls":0,"query_count":0,"forecast_correct":0,"query_recovered":0,"by_lang":{},"by_kind":{}}
    for r in rows:
        for s in r["hard"]+r["witness"]:
            pred=norm(net.triple(s["text"],r["names"]))
            out["extraction_total"]+=1;out["extraction_covered"]+=int(pred is not None);out["extraction_correct"]+=int(pred==norm(s["gold"]))
        c,reason=graph(r,net,mode=="oracle")
        goldc,_=graph(r,net,True)
        if mode=="query" and c and consensus(c) is None:
            q=choose(c)
            if q:
                _,i,j,groups=q
                # Forecast before simulated answer; not a trained TACHYON.
                guess=max(groups,key=lambda k:len(groups[k]))
                observed=r["truth"][i]-r["truth"][j]
                out["query_count"]+=1;out["forecast_correct"]+=int(guess==observed)
                c=groups.get(observed,[])
                out["query_recovered"]+=int(consensus(c)==r["y"])
        pred,calls=(consensus(c),0) if mode in ("oracle","symbolic") else infer(c,states)
        out["calls"]+=calls
        for b in (out,out["by_lang"].setdefault(r["lang"],{"total":0,"correct":0,"answered":0}),out["by_kind"].setdefault(r["kind"],{"total":0,"correct":0,"answered":0})):
            b["total"]+=1;b["correct"]+=int(pred==r["y"]);b["answered"]+=int(pred is not None)
        out["conflict_answered"]+=int(r["kind"]=="conflict" and pred is not None)
        out["ambiguous_answered"]+=int(mode!="query" and consensus(goldc) is None and pred is not None)
    return out
def run(seed):
    tr=make(seed+81000,800);te=make(seed+91000,480,True)
    samples=[]
    for r in tr:
        for s in r["hard"]+r["witness"]:
            t=tokenize(s["text"],r["names"]); samples.append((t[2],int(s["gold"][2]>0)))
    vocab=sorted({w for ws,y in samples for w in ws}); net=Extractor(vocab,seed)
    initial=sha(net.state());rng=random.Random(seed+42)
    for _ in range(10):
        rng.shuffle(samples)
        for ws,y in samples:net.step(ws,y)
    states=copy.deepcopy(next(r["weights"] for r in parent["results"] if r["seed"]==seed)); ph=sha(states)
    arms={m:evaluate(te,net,states,m) for m in ("oracle","symbolic","neural","query")}
    assert sha(states)==ph
    return {"seed":seed,"train_sha":sha(tr),"test_sha":sha(te),"initial_extractor_hash":initial,"final_extractor_hash":sha(net.state()),"parent_weights_hash":ph,"parent_unchanged":True,"extractor":net.state(),"arms":arms}
def main():
    runs=[run(s) for s in SEEDS];agg={}
    for m in runs[0]["arms"]:
        a={k:sum(r["arms"][m][k] for r in runs) for k in runs[0]["arms"][m] if k not in ("by_lang","by_kind")}
        for key in ("by_lang","by_kind"):
            a[key]={kind:{k:sum(r["arms"][m][key][kind][k] for r in runs) for k in ("total","correct","answered")} for kind in runs[0]["arms"][m][key]}
        agg[m]=a
    a=agg["neural"];o=agg["oracle"];s=agg["symbolic"]
    gate=a["extraction_correct"]/a["extraction_total"]>=.95 and a["correct"]>=.95*o["correct"] and not a["conflict_answered"] and not a["ambiguous_answered"] and a["correct"]>=.98*s["correct"]
    d={"schema":"janus.triforce.r1d.learned_text.v1","git_sha":os.getenv("GITHUB_SHA"),"run_id":os.getenv("GITHUB_RUN_ID"),"parent_blob":"973d1fbf2cc3bd321cb27cea56deac26a7aa5941","aggregate":agg,"pilot_gate":"PASS" if gate else "HOLD","native_weights":"NOT_TESTED","HOME":"HOLD","GS":"UNCHANGED","external_api_calls":0,"limitations":["controlled bilingual templates and finite numeric world; names supplied; tokenizer finds digits and mentions; polarity learned, not general language generation","held-out templates/names, known polarity vocabulary; no unknown synonym generalization","finite symbolic candidate search and uniqueness gate remain","query uses simulated answer from generator, not live BEACON; forecast is untrained candidate-frequency heuristic","R1-C weights frozen, not fine-tuned; no live organs, no independent EGO","oracle control uses gold statement triples, not gold final answer"],"results":runs}
    Path("triforce-r1d-receipt.json").write_text(json.dumps(d,indent=2),encoding="utf-8")
    print(json.dumps(d,indent=2))
if __name__=="__main__":main()
