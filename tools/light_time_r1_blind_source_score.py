"""LIGHT-TIME R1: immutable physical source projection and post-inference scorer.
No model import, training, synthetic measurements, or source labels in projection.
"""
import csv, hashlib, json, math, statistics as st, sys, urllib.request, os
from pathlib import Path
N=48
MAX_CASES=6
PERIOD_OPTIONS=(4,6,8,10,12,16,24)
MANIFEST_SHA="afdd929f78b4097c8f2746251f1c1aa9d41670ce6740031353999ee0dc344cb4"
PARENT="2056952afbb3d160eab8cf9eec5e5c84ceefbe57adeb1640d98e59ff7f7f6084"

def need(ok, code):
    if not ok: raise RuntimeError(code)
def sha(b): return hashlib.sha256(b).hexdigest()
def canonical(obj): return (json.dumps(obj,ensure_ascii=False,separators=(",",":"),sort_keys=True,allow_nan=False)+"\n").encode()
def column_hash(v): return sha((json.dumps(v,ensure_ascii=False,separators=(",",":"))+"\n").encode())
def write(path,obj): Path(path).write_bytes(canonical(obj))
def read(path): return json.loads(Path(path).read_bytes())
def percentile(x,q):
    z=sorted(x); return z[round(q*(len(z)-1))]
def rises(y,low,high):
    armed=False; out=[]
    for i,v in enumerate(y):
        if v<=low: armed=True
        elif armed and v>=high: out.append(i); armed=False
    return out
def mad(x):
    m=st.median(x); return st.median(abs(v-m) for v in x)
def cal(t,y):
    lo,hi=percentile(y,.05),percentile(y,.95)
    if not hi>lo: return None,"NO_DYNAMIC_RANGE"
    edges=rises(y,lo+.3*(hi-lo),lo+.7*(hi-lo))
    ds=[b-a for a,b in zip(edges,edges[1:])]
    if len(ds)<5: return None,"INSUFFICIENT_CALIBRATION_CYCLES"
    p=st.median(ds)
    if p<4 or mad(ds)/p>.20: return None,"UNSTABLE_CALIBRATION_PERIOD"
    step=st.median([b-a for a,b in zip(t,t[1:])])
    period=st.median([t[b]-t[a] for a,b in zip(edges,edges[1:])])
    return dict(low=lo,high=hi,period_s=period,period_steps=p,step_s=step,
                stride=max(1,round(p/8)),calibration_interval_count=len(ds),relative_mad=mad(ds)/p),None
def fetch(s,r):
    url="https://raw.githubusercontent.com/"+s["repo"]+"/"+s["commit"]+"/"+s["path"]
    need(url==s["url"] and s["repo"] in ("daquintero/piel","yeutterg/beautiful-flicker"),"URL")
    need(0<s["bytes"]<=500000,"BYTE_LIMIT")
    req=urllib.request.Request(url,headers={"User-Agent":"JANUS-LIGHT-TIME-R1-blind"})
    with urllib.request.urlopen(req,timeout=25) as f:
        need(f.status==200 and f.geturl()==url,"HTTP")
        b=f.read(s["bytes"]+1)
    need(len(b)==s["bytes"] and sha(b)==s["sha256"]==r["sha256"],"RAW_SHA")
    need(hashlib.sha1(("blob "+str(len(b))+chr(0)).encode()+b).hexdigest()==s["git_blob"]==r["git_blob"],"GIT_BLOB")
    rr=list(csv.reader(b.decode("utf-8-sig").splitlines()))
    need(len(rr)==s["raw_rows"] and all(len(x)==s["columns"] for x in rr),"SHAPE")
    ts=[x[s["time_col"]] for x in rr[s["skip_rows"]:]]
    ys=[x[s["amplitude_col"]] for x in rr[s["skip_rows"]:]]
    for name,v in r["partitions"].items():
        lo,hi=s[name]
        need(column_hash(ts[lo:hi])==v["time_column_sha256"] and column_hash(ys[lo:hi])==v["amplitude_column_sha256"],"SEALED_COLUMN")
    t=list(map(float,ts));y=list(map(float,ys))
    need(all(math.isfinite(x) for x in t+y) and all(b>a for a,b in zip(t,t[1:])),"NUMERIC")
    return t,y
def build(manifest,receipt):
    need(sha(Path(manifest).read_bytes())==MANIFEST_SHA,"MANIFEST_PIN")
    m=read(manifest);r=read(receipt)["verified_receipt"]
    need(r["run_id"]=="52517742919" and r["manifest_sha256"]==MANIFEST_SHA,"PRIOR_RECEIPT")
    rs={s["source_id"]:s for s in r["sources"]};cases=[];private=[];audit=[]
    for s in m["sources"]:
        if not s["holdout"]: continue
        t,y=fetch(s,rs[s["source_id"]])
        ca,cb=s["calibration"];calib,reason=cal(t[ca:cb],y[ca:cb])
        if reason:
            audit.append(dict(source=s["source_id"],status=reason));continue
        stride=calib["stride"];a,b=s["holdout"];width=N*stride
        blocks=(b-a)//width;count=min(MAX_CASES,blocks)
        if count<1:
            audit.append(dict(source=s["source_id"],status="INSUFFICIENT_NONOVERLAP_WINDOWS"));continue
        selected=[0] if count==1 else [round(i*(blocks-1)/(count-1)) for i in range(count)]
        need(len(set(selected))==len(selected),"DUPLICATE_WINDOWS")
        for block in selected:
            start=a+block*width;ix=[start+i*stride for i in range(N)]
            need(ix[-1]<b,"HOLDOUT_RANGE")
            q="".join(str(min(9,max(0,round(9*(y[i]-calib["low"])/(calib["high"]-calib["low"]))))) for i in ix)
            cid=f"c{len(cases):03d}"
            cases.append(dict(id=cid,signal=q))
            private.append(dict(id=cid,source=s["source_id"],start=start,end=ix[-1],calib=calib,t=t,y=y))
        audit.append(dict(source=s["source_id"],status="PROJECTED",windows=count,calibration_interval_count=calib["calibration_interval_count"]))
    return dict(schema="janus.light_time_r1.amp_only.v1",cases=cases),private,audit

def ac_lag(x):
    pairs=[]
    for lag in range(3,min(24,len(x)//2)+1):
        a=x[:-lag];b=x[lag:];ma=st.mean(a);mb=st.mean(b)
        aa=sum((v-ma)**2 for v in a);bb=sum((v-mb)**2 for v in b)
        if aa*bb: pairs.append((lag,sum((u-ma)*(v-mb) for u,v in zip(a,b))/math.sqrt(aa*bb)))
    if not pairs:return None
    best=max(v for _,v in pairs)
    if best<.5:return None
    for i,(lag,v) in enumerate(pairs):
        if v>=max(.5,best-.08) and (i==0 or v>=pairs[i-1][1]) and (i==len(pairs)-1 or v>=pairs[i+1][1]):return lag
    return max(pairs,key=lambda p:p[1])[0]
def period_from_edges(edges,t):
    ds=[t[b]-t[a] for a,b in zip(edges,edges[1:])]
    return (st.median(ds),mad(ds)/st.median(ds)) if len(ds)>=3 else (None,None)
def score_case(p,c,n):
    t,y=p["t"],p["y"];a,b=p["start"],p["end"];k=p["calib"]
    low,high=k["low"],k["high"];span=high-low
    # Two fixed threshold pairs on the full-resolution real held-out waveform.
    raw=y[a:b+1];rt=t[a:b+1]
    e1=rises(raw,low+.3*span,low+.7*span);e2=rises(raw,low+.25*span,low+.75*span)
    ref,spread=period_from_edges(e1,rt);ref2,spread2=period_from_edges(e2,rt)
    duration=rt[-1]-rt[0]
    agreement=ref is not None and ref2 is not None and abs(ref-ref2)/ref<=.10 and spread<=.20 and spread2<=.20 and abs(len(e1)-len(e2))<=1
    cycle_ref=max(0,len(e1)-1) if agreement else None
    x=list(map(int,c["signal"]))
    e=rises(x,3,7);ds=[j-i for i,j in zip(e,e[1:])]
    lag=ac_lag(x);step=k["step_s"]*k["stride"]
    edge_p=st.median(ds)*step if ds else None
    ac_p=lag*step if lag is not None else None
    forced_p=PERIOD_OPTIONS[n["period"]["forced_index"]]*step
    native_p=PERIOD_OPTIONS[n["period"]["index"]]*step if n["period"]["index"] is not None else None
    forced_c=n["cycles"]["forced"];native_c=n["cycles"]["value"]
    def rel(v):return abs(v-ref)/ref if v is not None and agreement else None
    periods={"native_stable":native_p,"native_forced":forced_p,"edge":edge_p,"autocorrelation":ac_p,"calibration_constant":k["period_s"]}
    intervals={"native_stable":None if native_c is None else native_c*k["period_s"],
               "native_forced":None if forced_c is None else forced_c*k["period_s"],
               "edge_cycles":max(0,len(e)-1)*k["period_s"],
               "autocorrelation_cycles":(N-1)/lag*k["period_s"] if lag is not None else None,
               "sample_counter":(N-1)*step}
    return dict(id=c["id"],source=p["source"],reference_status="TWO_THRESHOLD_PROXY_AGREES" if agreement else "PERIOD_REFERENCE_HOLD",reference_period_s=ref if agreement else None,reference_cycles=cycle_ref,reference_elapsed_s=duration,
                period_predictions_s=periods,period_relative_errors={m:rel(v) for m,v in periods.items()},
                interval_predictions_s=intervals,interval_absolute_errors_s={m:abs(v-duration) if v is not None else None for m,v in intervals.items()},
                interval_relative_errors={m:abs(v-duration)/duration if v is not None else None for m,v in intervals.items()},
                cycle_absolute_errors={"native_stable":abs(native_c-cycle_ref) if native_c is not None and cycle_ref is not None else None,
                                       "native_forced":abs(forced_c-cycle_ref) if forced_c is not None and cycle_ref is not None else None,
                                       "edge":abs(max(0,len(e)-1)-cycle_ref) if cycle_ref is not None else None},
                calibration={"period_s":k["period_s"],"relative_mad":k["relative_mad"],"stride":k["stride"]})

def mean_metrics(rows,field):
    keys=sorted({k for x in rows for k in x[field]});out={}
    for key in keys:
        vs=[x[field][key] for x in rows if x[field][key] is not None]
        out[key]=dict(n=len(vs),mean=st.mean(vs) if vs else None,median=st.median(vs) if vs else None)
    return out
def verify_prediction(n):
    need(set(n)=={"id","period","cycles"},"PREDICTION_FIELDS")
    p=n["period"];c=n["cycles"]
    need(set(p)=={"index","forced_index","margin","votes","mean_nll","scores","prompt_sha256"},"PERIOD_FIELDS")
    need(set(c)=={"value","forced","margin","nll","prompt_sha256"},"COUNT_FIELDS")
    need(len(p["scores"])==3 and all(len(x)==len(PERIOD_OPTIONS) and all(math.isfinite(v) for v in x) for x in p["scores"]),"PERIOD_SCORES")
    means=[st.mean(x[i] for x in p["scores"]) for i in range(len(PERIOD_OPTIONS))]
    rank=sorted(range(len(means)),key=lambda i:(means[i],i));votes=[min(range(len(means)),key=lambda i:(x[i],i)) for x in p["scores"]]
    margin=means[rank[1]]-means[rank[0]]
    need(p["forced_index"]==rank[0] and p["votes"]==votes and p["mean_nll"]==means and p["margin"]==margin and p["index"]==(rank[0] if votes.count(rank[0])>=2 and margin>=.01 else None),"PERIOD_DECISION")
    vals=c["nll"];need(len(vals)==11 and all(math.isfinite(v) for v in vals),"COUNT_SCORES")
    q=sorted(range(11),key=lambda i:(vals[i],i));cm=vals[q[1]]-vals[q[0]]
    force=q[0] if q[0]<10 else None
    need(c["forced"]==force and c["margin"]==cm and c["value"]==(force if cm>=.01 else None),"COUNT_DECISION")

def main():
    mode,manifest,receipt,projection,*other=sys.argv[1:]
    proj,private,audit=build(manifest,receipt)
    if mode=="prepare":
        write(projection,proj)
        print("AMPLITUDE_ONLY_PROJECTION",len(proj["cases"]),sha(Path(projection).read_bytes()))
        return
    need(mode=="evaluate" and len(other)==2,"MODE")
    predpath,out=other
    need(canonical(proj)==Path(projection).read_bytes(),"INDEPENDENT_PROJECTION_REPLAY")
    pred=read(predpath)
    need(pred["projection_sha256"]==sha(Path(projection).read_bytes()) and pred["checkpoint_sha256"]==PARENT and pred["tensor_before"]==pred["tensor_after"] and pred["gradient_updates"]==0 and pred["network_interfaces"]==["lo"],"NATIVE_WITNESS")
    need(pred["forward_calls"]==len(proj["cases"])*(3*len(PERIOD_OPTIONS)+11),"FORWARD_ACCOUNTING")
    need([r["id"] for r in pred["rows"]]==[r["id"] for r in proj["cases"]],"PREDICTION_ORDER")
    for c,n in zip(proj["cases"],pred["rows"]):
        verify_prediction(n)
        labels="ABCDEFG"
        expected=[]
        for rot in (0,2,4):
            order=[(j+rot)%len(PERIOD_OPTIONS) for j in range(len(PERIOD_OPTIONS))]
            prompt="Light levels:"+c["signal"]+"\nPeriod steps? "+" ".join(f"{labels[j]}={PERIOD_OPTIONS[i]}" for j,i in enumerate(order))+" Answer:"
            expected.append(sha(prompt.encode()))
        need(n["period"]["prompt_sha256"]==expected and n["cycles"]["prompt_sha256"]==sha(("Light levels:"+c["signal"]+"\nComplete cycles? 0-9 or X unknown. Answer:").encode()),"PROMPT_BINDING")
    rows=[score_case(p,c,n) for p,c,n in zip(private,proj["cases"],pred["rows"])]
    accepted=[r for r in rows if r["reference_period_s"] is not None]
    per=mean_metrics(rows,"period_relative_errors");interval=mean_metrics(rows,"interval_absolute_errors_s");cycle=mean_metrics(rows,"cycle_absolute_errors")
    paired=[x for x in accepted if all(x["period_relative_errors"][k] is not None for k in ("native_stable","edge","autocorrelation","calibration_constant"))]
    pcmp=mean_metrics(paired,"period_relative_errors")
    enough=len(paired)>=8 and len({x["source"] for x in paired})>=2 and len(paired)>=.8*max(1,len(accepted))
    better=bool(enough and pcmp["native_stable"]["mean"]<=.10 and pcmp["native_stable"]["mean"]<.95*min(pcmp[m]["mean"] for m in ("edge","autocorrelation","calibration_constant")))
    result=dict(schema="janus.light_time_r1.blind_diagnostic.v1",status="MODE_A_DIAGNOSTIC_TARGET_MET_REVIEW_HOLD" if better else ("MODE_A_DIAGNOSTIC_TARGET_NOT_MET_HOLD" if enough else "MODE_A_INSUFFICIENT_PAIRED_SUPPORT_HOLD"),
                run_id=os.environ.get("GITHUB_RUN_ID"),manifest_sha256=MANIFEST_SHA,projection_sha256=pred["projection_sha256"],prediction_sha256=sha(Path(predpath).read_bytes()),checkpoint_sha256=PARENT,native_witness=pred,source_audit=audit,windows=len(rows),reference_supported=len(accepted),paired_period_windows=len(paired),paired_period_sources=len({x["source"] for x in paired}),
                period_relative_error=per,paired_period_relative_error=pcmp,interval_absolute_error_s=interval,interval_relative_error=mean_metrics(rows,"interval_relative_errors"),cycle_absolute_error=cycle,
                by_source={s:dict(period_relative_error=mean_metrics([r for r in rows if r["source"]==s],"period_relative_errors"),interval_absolute_error_s=mean_metrics([r for r in rows if r["source"]==s],"interval_absolute_errors_s")) for s in sorted({r["source"] for r in rows})},rows=rows,
                limits=["No independently instrument-certified edge labels: two-threshold reference is a proxy.","Fixed timestamped sampling cannot prove standalone optical clock or superiority to calibrated sample counter.","Window representation is subsampled and 10-level quantized, not a full raw waveform.","Native predicts steps/cycles; host applies calibration, not native absolute seconds.","NLL margin is not calibrated physical uncertainty; no uncertainty coverage PASS.","Public source prior training exclusion and independent human review remain unverified."],
                mode_b="NOT_TESTABLE_NO_DOCUMENTED_PHYSICAL_GAPS_OR_RATE_CHANGES",independent_scoring_job=True,independent_scientific_review="HOLD",
                ocean="BLOCKED",training=False,gradient_updates=0,survive="UNCHANGED_NOT_RUN",maat="UNCHANGED_NOT_RUN",promotion="BLOCKED")
    write(out,result);print("LIGHT_TIME_R1",result["status"],len(rows),len(accepted),len(paired))
if __name__=="__main__":main()
