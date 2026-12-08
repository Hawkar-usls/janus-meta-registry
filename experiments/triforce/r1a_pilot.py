"""TRIFORCE R1-A: bounded synthetic learning pilot, not native JANUS.
No network, credentials, paid services, or production weights.
"""
import hashlib, json, math, os, random
from pathlib import Path

SPEC = Path("data/JANUS-TRIFORCE-STRUCTURAL-INVARIANCE-v1.0.json")
EXPECTED = "761eef333215ff103145f682d2195e8406f937ea5962cd0599757aabd03ddaf0"
assert hashlib.sha256(SPEC.read_bytes()).hexdigest() == EXPECTED
SEEDS = (1901, 1902, 1903, 1904, 1905)
NTRAIN, NTEST, EPOCHS = 480, 480, 16
# Target: sign of Father - Son + 0.5*Spirit. Slot order is independently shuffled.
# Verified recovery has redundant synthetic witness role IDs, not target labels.
def dataset(seed, n, test=False):
    r = random.Random(seed)
    data = []
    while len(data) < n:
        values = [r.uniform(-1,1) for _ in range(3)]
        score = values[0]-values[1]+0.5*values[2]
        if abs(score) < 0.08: continue
        order = r.sample(range(3),3)
        raw = [values[k] for k in order]
        bad = order[1:]+order[:1]
        data.append((raw, order, bad, int(score>0)))
    return data

def bind(raw, ids):
    out=[0.0]*3
    for v,k in zip(raw,ids): out[k]=v
    return out

def features(row, mode):
    raw, ids, bad, y = row
    if mode == "single": return raw
    if mode == "unstructured": return sorted(raw)
    if mode == "corrupt": return bind(raw,bad)
    if mode == "recovered":
        # The witness is simulated and intentionally independent of the corrupted channel.
        return bind(raw,ids)
    return bind(raw,ids)

def sigmoid(x):
    return 1/(1+math.exp(-max(-35,min(35,x))))

def train(rows, mode, seed):
    rng=random.Random(seed)
    w=[rng.uniform(-0.01,0.01) for _ in range(4)]
    before=w[:]
    order=list(range(len(rows)))
    for _ in range(EPOCHS):
        rng.shuffle(order)
        for k in order:
            row=rows[k]; x=features(row,mode)+[1.0]
            err=row[-1]-sigmoid(sum(a*b for a,b in zip(w,x)))
            for j in range(4): w[j]+=0.08*err*x[j]
    assert before != w
    return w

def predict(w,x):
    return int(sum(a*b for a,b in zip(w,x+[1.0]))>=0)

def sha(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def evaluate(seed):
    tr=dataset(seed,NTRAIN)
    te=dataset(seed+100000,NTEST,True)
    models={mode:train(tr,mode,seed+200000) for mode in ("single","unstructured","structured")}
    # Each main arm has exactly four parameters and the same number of SGD updates.
    results={}; correctness={}
    for mode in ("single","unstructured","structured","corrupt","recovered"):
        w=models.get(mode,models["structured"])
        flags=[int(predict(w,features(row,mode))==row[-1]) for row in te]
        correctness[mode]=flags
        results[mode]={"correct":sum(flags),"total":len(te),"accuracy":sum(flags)/len(te)}
    # Explicit blind/no-witness state: no pretending that ambiguous recovery is possible.
    no_witness_abstentions=len(te)
    return {"seed":seed,"train_sha256":sha(tr),"test_sha256":sha(te),
            "arms":results,"weights":models,"weights_sha256":sha(models),
            "no_witness_abstentions":no_witness_abstentions}, [
                a-b for a,b in zip(correctness["structured"],correctness["unstructured"])]

def main():
    results=[]; differences=[]
    for seed in SEEDS:
        result,diff=evaluate(seed)
        results.append(result); differences.extend(diff)
    rng=random.Random(991)
    boot=sorted(sum(rng.choices(differences,k=len(differences)))/len(differences) for _ in range(1000))
    delta=sum(differences)/len(differences)
    lower,upper=boot[25],boot[975]
    # Pilot gate only, predeclared before test. Never admits weights into HOME.
    pilot_pass=lower>0 and all(x["arms"]["structured"]["accuracy"]>=0.90 for x in results)
    receipt={"schema":"janus.triforce.r1a.synthetic_pilot.v1","spec_sha256":EXPECTED,
        "git_sha":os.environ.get("GITHUB_SHA"),"run_id":os.environ.get("GITHUB_RUN_ID"),
        "scope":"synthetic relation-binding logistic regression; not native JANUS",
        "training_updates_per_model":NTRAIN*EPOCHS,"parameters_per_model":4,
        "seeds":list(SEEDS),"results":results,"paired_delta":delta,
        "descriptive_paired_bootstrap_95":[lower,upper],
        "pilot_gate":"PASS" if pilot_pass else "HOLD",
        "limitations":["synthetic task; known role metadata gives intended structural information",
          "recovery assumes simulated intact independent witness; not a live BEACON test",
          "bootstrap pools paired examples across seeds, descriptive only",
          "dynamic third, native speech, cross-task retention, and live organ integration untested"],
        "native_weights":"NOT_TESTED","HOME":"HOLD","GS":"UNCHANGED",
        "external_api_calls":0}
    Path("triforce-r1a-receipt.json").write_text(json.dumps(receipt,indent=2),encoding="utf-8")
    print(json.dumps(receipt,indent=2))

if __name__=="__main__":
    main()
