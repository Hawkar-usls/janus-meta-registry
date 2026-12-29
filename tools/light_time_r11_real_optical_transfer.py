"""R1.1: real PhysioNet optical waveform transfer; no simulation or training.
Prepare never publishes time, source IDs, stride, labels or calibration to Native.
Separate scorer reacquires exact bytes; ECG-derived monitor HR is a proxy, not certified event labels.
"""
import bisect,csv,hashlib,io,json,math,os,statistics as st,sys,urllib.request
from pathlib import Path
import light_time_r1_blind_source_score as r1
from light_time_r1_blind_source_score import need,sha,canonical,write,read,rises,mad,percentile,ac_lag
BASE="https://physionet.org/files/bidmc/1.0.0/bidmc_csv/"
IDS=(1,2,3,4)
STARTS=(120,240,360)
DENSITIES=(6,8,10)
PARENT=r1.PARENT
N=48
def fetch(i,kind):
    name=f"bidmc_{i:02d}_{kind}.csv"
    url=BASE+name
    req=urllib.request.Request(url,headers={"User-Agent":"JANUS-LIGHT-TIME-R1.1-research"})
    with urllib.request.urlopen(req,timeout=40) as f:
        need(f.status==200 and f.geturl()==url,"ORIGIN_HTTP")
        b=f.read(8_000_001)
    need(0<len(b)<=8_000_000,"ORIGIN_SIZE")
    rows=list(csv.reader(io.StringIO(b.decode("utf-8-sig"))))
    headers=[x.strip().split("[")[0].strip().upper() for x in rows[0]]
    need(len(set(headers))==len(headers) and all(len(x)==len(headers) for x in rows[1:]),"CSV_SHAPE")
    def col(k):
        need(k in headers,"MISSING_"+k)
        j=headers.index(k)
        return [float(x[j]) if x[j].strip() else float("nan") for x in rows[1:]]
    t=col("TIME")
    dt=1/125 if kind=="Signals" else 1
    need(all(math.isfinite(v) for v in t) and len(t)>470/dt,"TIME_FINITE_OR_LENGTH")
    diffs=[b-a for a,b in zip(t,t[1:])]
    devi=max(abs(z-(t[0]+j*dt)) for j,z in enumerate(t))
    print("RAW_AXIS",name,"SHA256",sha(b),"rows",len(t),"min_delta",min(diffs),"max_delta",max(diffs),"max_grid_deviation_s",devi,"duplicates",sum(z==0 for z in diffs),flush=True)
    # PhysioNet documents 125 Hz; accept only bounded decimal rounding, never a reset,
    # missing span, reverse order or unknown scale. Keep CSV times as reference as published.
    bound=.051 if kind=="Signals" else .001
    need(abs(t[0])<=dt and min(diffs)>=0 and devi<=bound,"TIME_AXIS_NOT_BOUNDED_ROUNDING")
    v=col("PLETH" if kind=="Signals" else "HR")
    return t,v,dict(url=url,sha256=sha(b),bytes=len(b),rows=len(t),columns=headers,time_unit="s",sample_interval_s=dt,zero_delta_count=sum(z==0 for z in diffs),max_grid_deviation_s=devi,time_resolution_limit_s=bound,nonfinite_signal=sum(not math.isfinite(x) for x in v))
def quant(x,k):return min(9,max(0,round(9*(x-k["low"])/(k["high"]-k["low"]))))
def build():
    cases=[];private=[];audit=[];raw=[]
    for i in IDS:
        t,y,s=fetch(i,"Signals");ht,hr,h=fetch(i,"Numerics");raw.extend([s,h])
        end=bisect.bisect_left(t,60)
        if not all(math.isfinite(v) for v in y[:end]):
            audit.append(dict(record=i,status="NONFINITE_CALIBRATION"));continue
        k,reason=r1.cal(t[:end],y[:end])
        if reason:
            audit.append(dict(record=i,status=reason));continue
        # Calibrated observation-step mapping from the published instrument sampling rate;
        # elapsed reference uses the original (possibly rounded) CSV timestamp endpoints.
        k["step_s"]=s["sample_interval_s"]
        audit.append(dict(record=i,status="CALIBRATED",period_s=k["period_s"],calibration_cycles=k["calibration_interval_count"]))
        for j,start in enumerate(STARTS):
            stride=max(1,round(k["period_steps"]/DENSITIES[(i-1+j)%3]))
            a=bisect.bisect_left(t,start);ix=[a+q*stride for q in range(N+1)];b=ix[-2]
            need(ix[-1]<len(t),"HOLDOUT_RANGE")
            if not all(math.isfinite(v) for v in y[a:ix[-1]+1]):
                audit.append(dict(record=i,window=j,status="NONFINITE_HOLDOUT"));continue
            q="".join(str(quant(y[z],k)) for z in ix[:-1]);cid=f"c{len(cases):03d}"
            cases.append(dict(id=cid,signal=q))
            hvalues=[hr[z] for z in range(bisect.bisect_left(ht,t[a]),bisect.bisect_right(ht,t[b])) if math.isfinite(hr[z]) and 25<=hr[z]<=240]
            private.append(dict(id=cid,source=f"BIDMC-{i:02d}",start=a,end=b,t=t,y=y,calib={**k,"stride":stride},next_level=quant(y[ix[-1]],k),hr_values=hvalues))
    return dict(schema="janus.light_time_r1.amp_only.v1",cases=cases),private,dict(raw=raw,audit=audit)
def metrics(rows,field):
    return r1.mean_metrics(rows,field)
def main():
    mode,projection,raw_receipt,*remaining=sys.argv[1:]
    proj,private,raw=build()
    if mode=="prepare":
        write(projection,proj)
        write(raw_receipt,{**raw,"projection_sha256":sha(Path(projection).read_bytes()),"run_id":os.environ.get("GITHUB_RUN_ID")})
        print("R11_REAL_SOURCE",len(raw["raw"]),len(proj["cases"]))
        return
    need(mode=="evaluate" and len(remaining)==2,"MODE")
    pp,out=remaining
    need(canonical(proj)==Path(projection).read_bytes(),"PROJECTION_REPLAY")
    evidence=read(raw_receipt)
    need(evidence["raw"]==raw["raw"] and evidence["audit"]==raw["audit"] and evidence["projection_sha256"]==sha(Path(projection).read_bytes()),"RAW_COMMITMENT")
    pred=read(pp)
    need(pred["schema"]=="janus.light_time_r11.frozen_native.v1" and pred["projection_sha256"]==evidence["projection_sha256"] and pred["checkpoint_sha256"]==PARENT and pred["tensor_before"]==pred["tensor_after"] and pred["gradient_updates"]==0 and pred["network_interfaces"]==["lo"],"FROZEN_NATIVE")
    need([r["id"] for r in pred["rows"]]==[c["id"] for c in proj["cases"]] and pred["forward_calls"]==42*len(proj["cases"]),"FORWARD_ACCOUNTING")
    rows=[]
    for p,c,n in zip(private,proj["cases"],pred["rows"]):
        r1.verify_prediction({k:v for k,v in n.items() if k!="forecast"})
        expected=[]
        for rot in (0,2,4):
            order=[(j+rot)%len(r1.PERIOD_OPTIONS) for j in range(len(r1.PERIOD_OPTIONS))]
            prompt="Light levels:"+c["signal"]+"\nPeriod steps? "+" ".join(f"{'ABCDEFG'[j]}={r1.PERIOD_OPTIONS[i]}" for j,i in enumerate(order))+" Answer:"
            expected.append(sha(prompt.encode()))
        need(n["period"]["prompt_sha256"]==expected and n["cycles"]["prompt_sha256"]==sha(("Light levels:"+c["signal"]+"\nComplete cycles? 0-9 or X unknown. Answer:").encode()),"PROMPT_BINDING")
        f=n["forecast"];v=f["nll"]
        need(len(v)==10 and all(math.isfinite(w) for w in v) and f["value"]==min(range(10),key=lambda i:(v[i],i)) and f["prompt_sha256"]==sha(("Light levels:"+c["signal"]+"\nNext level 0-9? Answer:").encode()),"NEXT_STATE_BINDING")
        row=r1.score_case(p,c,n)
        hr=p["hr_values"];ecg=60/st.median(hr) if len(hr)>=3 else None
        ref=row["reference_period_s"]
        corroborated=ecg is not None and ref is not None and abs(ref-ecg)/ecg<=.15
        row["ecg_monitor_period_proxy_s"]=ecg
        row["two_modality_support"]=corroborated
        row["ecg_period_relative_errors"]={m:abs(z-ecg)/ecg if z is not None and ecg is not None else None for m,z in row["period_predictions_s"].items()}
        k=p["calib"];x=list(map(int,c["signal"]));lag=ac_lag(x);target=p["next_level"]
        row["next_intensity_errors"]={m:abs(z-target) if z is not None else None for m,z in {"native_autoregression":f["value"],"last":x[-1],"median":st.median(x[-16:]),"repeat_autocorrelation":x[-lag] if lag else None}.items()}
        row["natural_rate_change_proxy"]=ecg is not None and abs(ecg-k["period_s"])/k["period_s"]>=.10
        rows.append(row)
    supported=[r for r in rows if r["two_modality_support"]]
    paired=[r for r in supported if all(r["ecg_period_relative_errors"][m] is not None for m in ("native_stable","edge","autocorrelation","calibration_constant"))]
    paired_metrics=metrics(paired,"ecg_period_relative_errors")
    enough=len(paired)>=8 and len({r["source"] for r in paired})>=3 and len(paired)>=.8*max(1,len(supported))
    better=bool(enough and paired_metrics["native_stable"]["mean"]<=.10 and paired_metrics["native_stable"]["mean"]<.95*min(paired_metrics[m]["mean"] for m in ("edge","autocorrelation","calibration_constant")))
    changed=[r for r in supported if r["natural_rate_change_proxy"]]
    # Existing CHRONOS evidence seal. This is logical provenance, not a clock or gate.
    from temporal_address import seal,verified
    result=seal(dict(schema="janus.light_time_r11.real_optical_transfer.v1",status="DIAGNOSTIC_TARGET_MET_REVIEW_HOLD" if better else ("DIAGNOSTIC_TARGET_NOT_MET_HOLD" if enough else "INSUFFICIENT_PAIRED_SUPPORT_HOLD"),run_id=os.environ.get("GITHUB_RUN_ID"),head_sha=os.environ.get("GITHUB_SHA"),raw_commitment=evidence,checkpoint_sha256=PARENT,prediction_sha256=sha(Path(pp).read_bytes()),native_witness=pred,source="PhysioNet BIDMC v1.0.0; physiological optical pulse modulation, no light emitter clock",windows=len(rows),two_modality_windows=len(supported),paired_windows=len(paired),paired_sources=len({r["source"] for r in paired}),ecg_period_relative_errors=metrics(rows,"ecg_period_relative_errors"),paired_period_relative_errors=paired_metrics,interval_absolute_errors_s=metrics(rows,"interval_absolute_errors_s"),interval_relative_errors=metrics(rows,"interval_relative_errors"),next_intensity_errors=metrics(rows,"next_intensity_errors"),natural_rate_change_windows=len(changed),natural_rate_change_interval_errors=metrics(changed,"interval_absolute_errors_s"),rows=rows,limitations=["PPG physical optical measurement; ECG monitor HR independent sensing modality but not independently adjudicated per-beat timing.","Native receives quantized amplitude sequence only; uniform subsampling and calibration mapping remain a host operation; calibration prior and sample count are explicit comparators.","Next-state forecast is a LightGPT architectural principle via existing Native checkpoint, not execution of historical randomly initialized LightGPT.","Native absolute seconds not established; no certified missing-pulse labels, no independent clocks or physical real-time stream; Mode B HOLD.","CSV timestamps can be rounded, bounded by measured deviation from documented 125 Hz grid; elapsed reference uncertainty at most twice that bound. Sample-counter baseline uses the documented grid, not independent physical time.","Public-data training overlap unknown. No independent human scientific review."],mode_b="HOLD_NO_CERTIFIED_MISSING_EVENTS_OR_INDEPENDENT_CLOCK",chronos="existing temporal_address.seal/verified only",independent_scoring_job=True,independent_scientific_review="HOLD",ocean="BLOCKED",training=False,gradient_updates=0,survive="UNCHANGED_NOT_RUN",maat="UNCHANGED_NOT_RUN",promotion="BLOCKED"))
    need(verified(result),"CHRONOS_SEAL");write(out,result)
    print("R11",result["status"],len(rows),len(supported),len(paired))
if __name__=="__main__":main()
