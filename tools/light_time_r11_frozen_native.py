"""Exact promoted checkpoint, only amplitude digits; isolated inference."""
import hashlib,json,math,os,socket,statistics as st,sys
from pathlib import Path
OPTIONS=(4,6,8,10,12,16,24)
LABELS="ABCDEFG"
PARENT="2056952afbb3d160eab8cf9eec5e5c84ceefbe57adeb1640d98e59ff7f7f6084"
def sha(b):return hashlib.sha256(b).hexdigest()
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def period_prompt(signal,order):
    return "Light levels:"+signal+"\nPeriod steps? "+" ".join(f"{LABELS[j]}={OPTIONS[i]}" for j,i in enumerate(order))+" Answer:"
def cycle_prompt(signal):
    return "Light levels:"+signal+"\nComplete cycles? 0-9 or X unknown. Answer:"
def main():
    import torch
    from janus_model.checkpoint_admission import preflight,PROMOTED
    from janus_model.train_registry import load_checkpoint
    from janus_model.model import ByteTokenizer
    from janus_model.decision import continuation_avg_nll
    inp,out=map(Path,sys.argv[1:])
    # Separate fresh runner job receives only the amplitude projection and code/weights.
    interfaces=sorted(name for _,name in socket.if_nameindex())
    need(interfaces==["lo"],"NETWORK_NAMESPACE_NOT_ISOLATED")
    need(not any("TOKEN" in k or "SECRET" in k for k in os.environ),"CREDENTIAL_ENV")
    obj=json.loads(inp.read_bytes())
    need(set(obj)=={"schema","cases"} and obj["schema"]=="janus.light_time_r1.amp_only.v1" and len(obj["cases"])<=18,"PROJECTION_SCHEMA")
    for c in obj["cases"]:
        need(set(c)=={"id","signal"} and len(c["signal"])==48 and set(c["signal"])<=set("0123456789"),"AMPLITUDE_ONLY")
    need([c["id"] for c in obj["cases"]]==[f"c{i:03d}" for i in range(len(obj["cases"]))],"CASE_IDS")
    torch.set_num_threads(1)
    ck=preflight(PROMOTED,expected_sha256=PARENT)
    model,_=load_checkpoint(PROMOTED,expected_sha256=PARENT)
    model.eval();model.requires_grad_(False)
    need(model.config.context_length==128,"CONTEXT_CHANGED")
    def identity():
        h=hashlib.sha256()
        for k,v in sorted(model.state_dict().items()):
            h.update(k.encode()+b"\0");h.update(v.detach().contiguous().numpy().tobytes())
        need(not model.training and all(p.grad is None and not p.requires_grad for p in model.parameters()),"TRAINING_SIDE_EFFECT")
        return h.hexdigest()
    before=identity();counter=[0]
    def hook(*unused):counter[0]+=1
    handle=model.register_forward_hook(hook)
    def scores(prompt,labels):
        need(len(ByteTokenizer.encode(prompt,bos=True))+1<=model.config.context_length,"PROMPT_OVERFLOW")
        need(all(len(ByteTokenizer.encode(x))==1 for x in labels),"LABEL_ENCODING")
        with torch.inference_mode():
            vs=[continuation_avg_nll(model,prompt,x) for x in labels]
        need(all(math.isfinite(x) for x in vs),"NONFINITE_NLL")
        return vs
    rows=[]
    for c in obj["cases"]:
        signal=c["signal"];ss=[];hs=[]
        for rot in (0,2,4):
            order=[(j+rot)%len(OPTIONS) for j in range(len(OPTIONS))]
            prompt=period_prompt(signal,order)
            v=scores(prompt,LABELS);row=[0.]*len(OPTIONS)
            for j,i in enumerate(order):row[i]=v[j]
            ss.append(row);hs.append(sha(prompt.encode()))
        means=[st.mean(x[i] for x in ss) for i in range(len(OPTIONS))]
        rank=sorted(range(len(OPTIONS)),key=lambda i:(means[i],i))
        votes=[min(range(len(OPTIONS)),key=lambda i:(row[i],i)) for row in ss]
        margin=means[rank[1]]-means[rank[0]]
        period=dict(index=rank[0] if votes.count(rank[0])>=2 and margin>=.01 else None,forced_index=rank[0],margin=margin,votes=votes,mean_nll=means,scores=ss,prompt_sha256=hs)
        pr=cycle_prompt(signal);v=scores(pr,"0123456789X")
        order=sorted(range(11),key=lambda i:(v[i],i));margin=v[order[1]]-v[order[0]]
        force=order[0] if order[0]<10 else None
        cycles=dict(value=force if margin>=.01 else None,forced=force,margin=margin,nll=v,prompt_sha256=sha(pr.encode()))
        # LightGPT historical next-state principle, evaluated on actual observed intensity.
        # Never generate simulated state sequences and never reveal the next true reading.
        fp="Light levels:"+signal+"\nNext level 0-9? Answer:"
        fs=scores(fp,"0123456789")
        fo=sorted(range(10),key=lambda i:(fs[i],i))
        rows.append(dict(id=c["id"],period=period,cycles=cycles,forecast=dict(value=fo[0],nll=fs,prompt_sha256=sha(fp.encode()))))
    handle.remove()
    after=identity()
    need(before==after and ck==preflight(PROMOTED,expected_sha256=PARENT),"MODEL_MUTATED")
    need(counter[0]==len(rows)*42,"FORWARD_COUNT")
    pred=dict(schema="janus.light_time_r11.frozen_native.v1",projection_sha256=sha(inp.read_bytes()),checkpoint_sha256=ck,tensor_before=before,tensor_after=after,forward_calls=counter[0],gradient_updates=0,network_interfaces=interfaces,rows=rows)
    out.write_text(json.dumps(pred,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n")
    print("FROZEN_NATIVE_AMPLITUDE_ONLY",len(rows),counter[0])
if __name__=="__main__":main()
