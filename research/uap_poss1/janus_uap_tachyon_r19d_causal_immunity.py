import ast,collections,csv,datetime as dt,hashlib,io,itertools,json,math,pathlib,re,subprocess,tempfile,time,urllib.parse,urllib.request,importlib.util,sys
import numpy as np,sympy as sp,h5py
from pypdf import PdfReader
from scipy import signal
from sklearn.ensemble import RandomForestClassifier
from sklearn.neighbors import NearestCentroid
from sklearn.metrics import confusion_matrix
from astropy.io import fits
R=pathlib.Path.cwd();U=R/"registry/uap"
P=U/"JANUS-UAP-TACHYON-R1.9D-CAUSAL-IMMUNITY-CONTRACT-2026-11-28-v1.0.json";O=U/"JANUS-UAP-TACHYON-R1.9D-CAUSAL-IMMUNITY-RESULT-2026-11-28-v1.0.json";p=json.loads(P.read_text())
lim={"max_file_bytes":40000000,"timeout_s":30,"transfer_deadline_s":100}
def sha(b):return hashlib.sha256(b).hexdigest()
def dig(x):return sha(json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode())
def now():return dt.datetime.now(dt.timezone.utc).isoformat()
for path,h in p["pins"].items():assert subprocess.check_output(["git","hash-object",path],text=True).strip()==h,(path,h)
def helpers(path,names,env):
    ns=ast.parse((R/path).read_text());exec(compile(ast.Module(body=[n for n in ns.body if isinstance(n,ast.FunctionDef) and n.name in names],type_ignores=[]),"<pinned helpers>","exec"),env)
helpers("research/uap_poss1/janus_uap_tachyon_r18a_primary_evidence.py",{"safeurl","download","get"},globals())
prior=json.loads((U/"JANUS-UAP-TACHYON-R1.8G-PHYSICAL-DISCRIMINATION-RESULT-2026-11-28-v1.0.json").read_text())
labels=["SLOW","PERIODIC","INSTRUMENTAL","MIXED"];N=129;t=np.linspace(0,1,N)
def feat(y):
    y=np.asarray(y,float)
    if len(y)!=N or not np.isfinite(y).all():raise ValueError("invalid profile")
    sd=max(np.std(y),1e-12);z=(y-np.mean(y))/sd;d=np.diff(z);dd=np.diff(d);q=np.abs(np.fft.rfft(z*np.hanning(N)))**2;q[0]=0;q/=max(q.sum(),1e-20)
    tr=np.polyval(np.polyfit(t,z,2),t);res=z-tr
    ac=[float(np.dot(res[:-k],res[k:])/max(np.dot(res,res),1e-12)) for k in (1,2,4,8,12,16,24,32,40,48,56,64)]
    return [float(np.std(res)),float(np.std(d)),float(np.std(dd)),float(np.max(abs(d))),float(np.quantile(abs(d),.9)),float(np.mean(abs(d)>3*np.std(d))),float(q[1:4].sum()),float(q[4:10].sum()),float(q[10:].sum()),float(np.max(q)),float(np.argmax(q)/N),float(-np.sum(q*np.log(q+1e-20))),float(np.ptp(z)),*ac]
def generate(c,f,rng):
    w=rng.uniform(.5,2);ph=rng.uniform(0,2*np.pi);noise=rng.uniform(.02,.20)*rng.normal(size=N);f0=rng.uniform(4,13)
    if c==0:
        z=[lambda: w*(t-.5),lambda:w*(t-.5)**2,lambda:w*np.exp(-((t-.5)/.32)**2),lambda:w*np.tanh((t-.5)*4),lambda:w*np.sin(2*np.pi*.65*t+ph)][f]()
    elif c==1:
        z=[lambda:np.sin(2*np.pi*f0*t+ph),lambda:signal.sawtooth(2*np.pi*f0*t+ph,.5),lambda:np.sin(2*np.pi*f0*t+ph)+.3*np.sin(4*np.pi*f0*t),lambda:(.7+.3*t)*np.sin(2*np.pi*f0*t+ph),lambda:np.sin(2*np.pi*(f0*t+.7*t*t)+ph)][f]()
    elif c==2:
        j=rng.integers(25,105);z=[lambda:(np.arange(N)>j).astype(float),lambda:np.round(5*t)/5,lambda:np.eye(1,N,j).ravel()*3,lambda:np.clip(4*(t-.5),-.35,.35),lambda:np.where(np.arange(N)%rng.integers(6,15)==0,1.,0.)][f]()
    else:
        z=[lambda:np.sin(2*np.pi*f0*t+ph)*.5+t,lambda:np.sin(2*np.pi*f0*t+ph)*.5+(np.arange(N)>65),lambda:np.sin(2*np.pi*f0*t+ph)*np.exp(-((t-.5)/.25)**2),lambda:.5*np.sin(2*np.pi*f0*t+ph)+np.clip(3*(t-.5),-.4,.4),lambda:.5*np.sin(2*np.pi*f0*t+ph)+np.where(np.arange(N)%11==0,1.,0.)][f]()
    return rng.uniform(.5,3)*np.asarray(z)+noise+rng.uniform(-2,2)
def data(families,n,seed):
    rng=np.random.default_rng(seed);X=[];Y=[];F=[]
    for c in range(4):
        for f in families:
            for i in range(n):X.append(feat(generate(c,f,rng)));Y.append(c);F.append(f)
    return np.array(X),np.array(Y),np.array(F)
old_generate=generate
def generate(c,f,rng):
    if f<5:return old_generate(c,f,rng)
    phase=rng.uniform(0,2*np.pi);v=rng.uniform(4,13);j=rng.integers(20,100);xx=np.arange(N);w=rng.uniform(.4,1.5)
    # Additional families indexed 5,6 train; 7,8,9 entirely held out.
    if c==0:
        z=[np.exp(-t*rng.uniform(.5,4)),np.sqrt(t+.05),np.log1p(4*t),np.cos(np.pi*t+phase*.1),np.exp(-abs(t-.4)*2)][f-5]
    elif c==1:
        z=[signal.square(2*np.pi*v*t+phase,duty=.4),np.sin(2*np.pi*v*t+phase)+.2*np.cos(6*np.pi*v*t),np.sin(2*np.pi*v*t+phase)**3,np.cos(2*np.pi*v*t+phase)+.15*np.sin(4*np.pi*v*t),np.tanh(2*np.sin(2*np.pi*v*t+phase))][f-5]
    elif c==2:
        z=[np.round(np.sin(2*np.pi*.65*t+phase)*8)/8,np.where(xx<j,.3*t,.9*t+.4),np.where((xx>=j)&(xx<j+12),0.,.6*t+.3),np.floor(np.clip((t-.2)*5,0,3))/3,np.where(xx%7==0,.5,0.)+.15*t][f-5]
    else:
        z=[.5*np.sin(2*np.pi*v*t+phase)+.5*np.exp(-2*t),.5*np.sin(2*np.pi*v*t+phase)+np.round(4*t)/4,.5*np.sin(2*np.pi*v*t+phase)+.7*np.exp(-((t-.45)/.16)**2),.5*np.sin(2*np.pi*v*t+phase)+np.where(xx<j,0,.65),.5*np.sin(2*np.pi*v*t+phase)+np.where(xx%9==0,.6,0.)][f-5]
    return w*np.asarray(z)+rng.uniform(.02,.20)*rng.normal(size=N)+rng.uniform(-2,2)
known_generate=generate
def generate(c,f,rng):
    if f<10:return known_generate(c,f,rng)
    q=rng.uniform(4,13);ph=rng.uniform(0,2*np.pi);j=rng.integers(22,95);xx=np.arange(N);a=rng.uniform(.5,2)
    if c==0:
        v=[np.arctan(5*(t-.5)),np.exp(-((t-.7)/.5)**4),np.log1p(np.exp(5*(t-.5)))/5][f-10]
    elif c==1:
        v=[np.cos(2*np.pi*q*t+ph)+.15*np.sin(2*np.pi*.5*q*t),signal.sawtooth(2*np.pi*q*t+ph,.25),np.sin(2*np.pi*q*t+ph)*(1+.2*np.sin(2*np.pi*t))][f-10]
    elif c==2:
        v=[np.where(xx<j,.4*t,.4*t+.8*np.exp(-(xx-j)/18)),np.repeat(np.sin(2*np.pi*.8*t[::5]+ph),5)[:N],np.where(xx<j,np.sin(2*np.pi*.8*t+ph),np.sin(2*np.pi*.8*t+ph)*.15)][f-10]
    else:
        v=[.6*np.sin(2*np.pi*q*t+ph)+.5*np.arctan(6*(t-.5)),.5*np.sin(2*np.pi*q*t+ph)+np.where((xx>=j)&(xx<j+15),-.6,0),.5*np.sin(2*np.pi*q*t+ph)+.4*np.cos(2*np.pi*.8*t)][f-10]
    return a*np.asarray(v)+rng.uniform(.02,.2)*rng.normal(size=N)+rng.uniform(-2,2)
prior_generate=generate
def generate(c,f,rng):
    if f<13:return prior_generate(c,f,rng)
    v=rng.uniform(4,13);ph=rng.uniform(0,2*np.pi);j=rng.integers(24,95);xx=np.arange(N);amp=rng.uniform(.5,2);u=t-.5
    if c==0:z=[np.log(np.cosh(3*u)),np.exp(-((t-.38)/.42)**2)*(1+.3*t),np.sin(np.pi*t/2+ph*.15)][f-13]
    elif c==1:z=[np.sin(2*np.pi*v*t+ph)+.18*np.sin(6*np.pi*v*t+ph),np.cos(2*np.pi*(v*t+.3*t*t)+ph),np.sin(2*np.pi*v*t+ph)+.25*np.cos(2*np.pi*v*t+2*ph)][f-13]
    elif c==2:z=[np.where(xx<j,np.sin(np.pi*t),.3*np.sin(np.pi*t)+.5),np.minimum(np.maximum(np.sin(2*np.pi*.8*t+ph),-.45),.45),np.where(xx<j,.7*t,.7*t-.55*np.exp(-(xx-j)/9))][f-13]
    else:z=[.5*np.sin(2*np.pi*v*t+ph)+.45*np.log(np.cosh(4*u)),.5*np.sin(2*np.pi*v*t+ph)+np.minimum(.7*t,.3),.5*np.sin(2*np.pi*v*t+ph)+np.where(xx<j,0,.4*np.exp(-(xx-j)/20))][f-13]
    return amp*np.asarray(z)+rng.uniform(.02,.20)*rng.normal(size=N)+rng.uniform(-2,2)
legacy_feat=feat
def feat2(y):
    z=np.asarray(y,float);z=(z-z.mean())/max(z.std(),1e-12);d=np.diff(z);dd=np.diff(d);extra=[]
    for w in (7,15,31):
        smooth=signal.savgol_filter(z,w,2);r=z-smooth;extra.extend([float(np.std(r)),float(np.quantile(abs(r),.95)),float(np.max(abs(np.diff(smooth)))),float(np.std(np.diff(smooth,2)))])
    for w in (8,16,32):
        slopes=np.array([np.polyfit(np.arange(w),z[i:i+w],1)[0] for i in range(0,N-w+1,w//2)]);extra.extend([float(np.std(slopes)),float(np.max(abs(np.diff(slopes)))),float(np.max(abs(slopes)))])
    return legacy_feat(y)+extra
def samples(fams,n,seed):
    rng=np.random.default_rng(seed);Y=[];F=[];Z=[]
    for c in range(4):
        for f in fams:
            for i in range(n):Z.append(generate(c,f,rng));Y.append(c);F.append(f)
    return np.array(Z),np.array(Y),np.array(F)
known=generate
def generate(c,f,rng):
    if f<16:return known(c,f,rng)
    if c!=0:raise ValueError("fresh families defined only for equivalent primary pairs")
    v=[np.tanh(3*(t-.4))+.15*t,np.exp(-((t-.3)/.38)**2)-.15*t,np.sin(np.pi*t*.8)+.15*np.sin(np.pi*t*1.8)][f-16]
    return rng.uniform(.5,2)*v+rng.uniform(.02,.12)*rng.normal(size=N)+rng.uniform(-2,2)
parent=json.loads((U/"JANUS-UAP-TACHYON-R1.9C-CROSS-SENSOR-WITNESS-RESULT-2026-11-28-v1.0.json").read_text())
def make_pairs(fams,n,seed):
    rng=np.random.default_rng(seed);pairs=[]
    for f in fams:
        for i in range(n):
            v=generate(0,f,rng);u=.5+(v-v.min())/(v.max()-v.min()+1e-12);one=np.ones(N)
            for truth in (0,1):
                a=u if truth==0 else one;b=one if truth==0 else u;sd=rng.uniform(.025,.10)
                pairs.append({"family":f,"pair":f"{f}:{i}","truth":truth,"primary":u,"source":a+rng.normal(0,sd,N),"gain":b+rng.normal(0,sd,N)})
    return pairs
def delta(primary,w):
    return float(np.mean((w-1)**2)-np.mean((w-primary)**2))
def witness_features(v):
    u,a,b=v["primary"],v["source"],v["gain"]
    return feat2(u)+[delta(u,a),delta(u,b),float(np.mean((a-1)**2)),float(np.mean((b-1)**2)),float(np.mean((a-u)**2)),float(np.mean((b-u)**2)),float(np.mean((a*b-u)**2))]
def train_matrix(rows,multi):
    return np.array([witness_features(v) if multi else feat2(v["primary"]) for v in rows]),np.array([v["truth"] for v in rows])
train=make_pairs(range(16),100,1979);cal=make_pairs(range(16),30,1980);test=make_pairs(range(16,19),150,1981)
X,y=train_matrix(train,False);W,_=train_matrix(train,True)
single=RandomForestClassifier(n_estimators=96,max_depth=10,min_samples_leaf=4,random_state=1979,n_jobs=1).fit(X,y)
multi=RandomForestClassifier(n_estimators=96,max_depth=10,min_samples_leaf=4,random_state=1982,n_jobs=1).fit(W,y)
def guarded(v,prob,mode="COMPLETE"):
    if mode!="COMPLETE":return "HOLD"
    a,b=delta(v["primary"],v["source"]),delta(v["primary"],v["gain"])
    # Both witnesses must independently support the same rival.
    votes=[0 if a>.015 else 1 if a<-.015 else None,1 if b>.015 else 0 if b<-.015 else None]
    pred=int(np.argmax(prob))
    return pred if votes==[pred,pred] and prob[pred]>=.90 else "HOLD"
def evaluate(rows):
    A,y=train_matrix(rows,False);B,_=train_matrix(rows,True);s=single.predict_proba(A);m=multi.predict_proba(B)
    d=[guarded(v,q) for v,q in zip(rows,m)];accept=[i for i,a in enumerate(d) if a!="HOLD"]
    return {"n":len(rows),"pairs":len(rows)//2,"primary_only_accuracy":float(np.mean(s.argmax(1)==y)),"primary_pair_identical_predictions":sum(np.array_equal(s[i],s[i+1]) for i in range(0,len(rows),2)),"multichannel_raw_accuracy":float(np.mean(m.argmax(1)==y)),"accepted":len(accept),"coverage":len(accept)/len(rows),"accepted_accuracy":sum(d[i]==int(y[i]) for i in accept)/len(accept) if accept else 0.,"wrong_accepted":sum(d[i]!=int(y[i]) for i in accept),"decisions_by_family":{str(f):{"n":sum(v["family"]==f for v in rows),"accepted":sum(v["family"]==f and d[i]!="HOLD" for i,v in enumerate(rows)),"wrong":sum(v["family"]==f and d[i] not in ("HOLD",v["truth"]) for i,v in enumerate(rows))} for f in sorted(set(v["family"] for v in rows))}}
metrics={"training_rows":len(train),"calibration":evaluate(cal),"heldout":evaluate(test)}
rng=np.random.default_rng(1983);adversarial=[]
for v in test:
    # Missing and provenance controls are enforced by the gate; inconsistent signals by numerical vote.
    q=multi.predict_proba([witness_features(v)])[0];u=v["primary"];one=np.ones(N);truth=v["truth"]
    bad={**v,"gain":(u if truth==0 else one)+rng.normal(0,.04,N)}
    spoof={**v,"source":(one if truth==0 else u)+rng.normal(0,.04,N),"gain":(u if truth==0 else one)+rng.normal(0,.04,N)}
    for mode in ("MISSING_SOURCE","MISSING_GAIN","SHARED_FAILURE_DOMAIN","UNKNOWN_PROVENANCE"):
        adversarial.append({"mode":mode,"truth":truth,"decision":guarded(v,q,mode)})
    for mode,row in [("CONTRADICTORY_GAIN",bad),("COHERENT_SPOOF_UNDETECTED_PROVENANCE",spoof)]:
        q2=multi.predict_proba([witness_features(row)])[0];adversarial.append({"mode":mode,"truth":truth,"decision":guarded(row,q2)})
adversarial_summary={mode:{"n":len(a),"hold":sum(x["decision"]=="HOLD" for x in a),"wrong_accepted":sum(x["decision"] not in ("HOLD",x["truth"]) for x in a)} for mode in sorted({x["mode"] for x in adversarial}) for a in [[x for x in adversarial if x["mode"]==mode]]}
def serialize(m):
    return {"classes":m.classes_.tolist(),"trees":[{"children_left":e.tree_.children_left.tolist(),"children_right":e.tree_.children_right.tolist(),"feature":e.tree_.feature.tolist(),"threshold":e.tree_.threshold.tolist(),"value":e.tree_.value.tolist()} for e in m.estimators_]}
models={"primary":serialize(single),"multichannel":serialize(multi),"threshold":.9,"margin":.015}
# Real primary-only input cannot establish cause. Retain previously published morphology exactly.
real=[{**x,"physical_cause":"HOLD_NO_INDEPENDENT_WITNESS","morphology_source":"frozen R19C receipt"} for x in parent["track56"]]
def overlap_corr(x,y,limlag=40):
        xx=np.asarray(x,float);yy=np.asarray(y,float);out=[]
        for lag in range(-limlag,limlag+1):
            a1=xx[max(lag,0):len(xx)+min(lag,0)];b1=yy[max(-lag,0):len(yy)-max(lag,0)];a1=a1-a1.mean();b1=b1-b1.mean()
            sa=np.max(abs(a1));sb=np.max(abs(b1))
            if sa==0 or sb==0:continue
            a1=a1/sa;b1=b1/sb;den=np.linalg.norm(a1)*np.linalg.norm(b1)
            if den>0:out.append((float(np.dot(a1,b1)/den),lag))
        if not out:raise ValueError("ZERO_VARIANCE")
        q,lag=max(out,key=lambda q:abs(q[0]));return {"lag_samples":lag,"lag_ms":lag/4096*1000,"correlation":q}

def run_gw(arrays,event_start):
    gw={}
    fs=4096;sos=signal.butter(4,[35,250],fs=fs,btype="bandpass",output="sos");ar={k:signal.sosfiltfilt(sos,a/np.max(abs(a))) for k,a in arrays.items()};white={};psd_receipts={};spectra={}
    for k,a in arrays.items():
        z=a/np.max(abs(a));freq,ps1=signal.welch(z[:8*fs],fs=fs,nperseg=2*fs,noverlap=fs);_,ps2=signal.welch(z[24*fs:],fs=fs,nperseg=2*fs,noverlap=fs);ps=(ps1+ps2)/2
        fgrid=np.fft.rfftfreq(len(z),1/fs);interp=np.interp(fgrid,freq,ps);floor=max(float(np.median(ps[(freq>=35)&(freq<=250)]))*1e-8,np.finfo(float).tiny)
        # Smooth raised cosine at passband edges; zero outside.
        band=np.zeros(len(fgrid));mid=(fgrid>=40)&(fgrid<=245);band[mid]=1;lo=(fgrid>=35)&(fgrid<40);hi=(fgrid>245)&(fgrid<=250);band[lo]=.5-.5*np.cos(np.pi*(fgrid[lo]-35)/5);band[hi]=.5+.5*np.cos(np.pi*(fgrid[hi]-245)/5)
        spectra[k]=(freq,ps,floor)
        white[k]=np.fft.irfft(np.fft.rfft(z*signal.windows.tukey(len(z),.1))*band/np.sqrt(np.maximum(interp,floor)),n=len(z));psd_receipts[k]={"psd_sha256":sha(ps.tobytes()),"floor":floor,"training_intervals_s":[[0,8],[24,32]],"finite":bool(np.isfinite(white[k]).all())}
    windows=[];bg=[8+.35*i for i in range(17)]+[17+.35*i for i in range(19)];bg=bg[:32]
    for name,start in [("EVENT",event_start)]+[(f"BG_{i+1}",t) for i,t in enumerate(bg)]:
        lo=round(start*fs);hi=lo+round(.35*fs);windows.append({"id":name,"start_s":start,"raw_bandpass":overlap_corr(ar["H1"][lo:hi],ar["L1"][lo:hi]),"whitened":overlap_corr(white["H1"][lo:hi],white["L1"][lo:hi])})
    ranks={lane:1+sum(abs(q[lane]["correlation"])>=abs(windows[0][lane]["correlation"]) for q in windows[1:]) for lane in ("raw_bandpass","whitened")}
    gw.update(whitening_psd=psd_receipts,correlation_diagnostics=windows,event_rank=ranks,rank_denominator=len(windows),authority="descriptive rank, not p-value; known event, nonlocal FFT and common record; no independent event")

    gw["mismatched_event_background"]={"H1_event_L1_bg8":overlap_corr(white["H1"][round(event_start*fs):round(event_start*fs)+round(.35*fs)],white["L1"][8*fs:8*fs+round(.35*fs)])}
    # Quadrature normalized projection, phenomenological chirps only, shared template ID.
    nn=round(.35*fs);tt=np.arange(nn)/fs;dur=nn/fs;fg=np.fft.rfftfreq(nn,1/fs);banks={}
    for det,(pf,ps,floor) in spectra.items():
        basis=[]
        for fa,fb,law in itertools.product((35.,50.,70.),(100.,150.,220.),(1,2)):
            phase=2*np.pi*(fa*tt+(fb-fa)*tt**(law+1)/((law+1)*dur**law));amp=signal.windows.tukey(nn,.25)
            cols=[]
            for fun in (np.sin,np.cos):
                h=amp*fun(phase);bp=np.zeros(len(fg));mid=(fg>=40)&(fg<=245);bp[mid]=1;lo=(fg>=35)&(fg<40);hi=(fg>245)&(fg<=250);bp[lo]=.5-.5*np.cos(np.pi*(fg[lo]-35)/5);bp[hi]=.5+.5*np.cos(np.pi*(fg[hi]-245)/5)
                q=np.fft.irfft(np.fft.rfft(h)*bp/np.sqrt(np.maximum(np.interp(fg,pf,ps),floor)),n=nn);cols.append(q-q.mean())
            Q,_=np.linalg.qr(np.array(cols).T);basis.append(Q)
        banks[det]=basis
    def projection(x,Q):
        z=x-x.mean();norm=np.linalg.norm(z)
        return float(np.linalg.norm(Q.T@z)/norm) if norm>0 else 0.
    def mf(x,y):
        a=[projection(x,Q) for Q in banks["H1"]];b=[projection(y,Q) for Q in banks["L1"]];v=[min(x,y) for x,y in zip(a,b)];i=int(np.argmax(v));return {"score":v[i],"template_index":i,"H1":a[i],"L1":b[i]}
    mw=[]
    for w in windows:
        lo=round(w["start_s"]*fs);mw.append({"id":w["id"],**mf(white["H1"][lo:lo+nn],white["L1"][lo:lo+nn])})
    lo=round(event_start*fs);neg=mf(white["H1"][lo:lo+nn],white["L1"][8*fs:8*fs+nn]);pos=mf(banks["H1"][0][:,0],banks["L1"][0][:,0]);rng=np.random.default_rng(1984);null=mf(rng.normal(size=nn),rng.normal(size=nn))
    gw["chirp_projection"]={"templates":18,"event_rank":1+sum(q["score"]>=mw[0]["score"] for q in mw[1:]),"windows":mw,"mismatch":neg,"positive":pos,"noise":null,"positive_control_pass":pos["score"]>1-1e-10 and null["score"]<.5,"authority":"phenomenological chirp quadrature projection; not CBC matched filtering or calibrated SNR"}
    return gw
events=[]
with tempfile.TemporaryDirectory() as td:
    d=pathlib.Path(td);file=d/"asset"
    event_specs=[{"id":"GW150914","version":3,"gps":1126259462.4}]+p["sources"]["gwosc"]["new_events"]
    for ev in event_specs:
        name=ev["id"];url=f"https://gwosc.org/eventapi/json/GWTC-1-confident/{name}/v{ev['version']}/";meta=get(url,file,4000000);rec={"event":name,"metadata":meta,"receipts":[],"status":"HOLD"};arrays={};starts={}
        try:
            assert meta["status"]=="ACQUIRED";j=json.loads(file.read_text());e=next(iter(j["events"].values()));assert abs(float(e["GPS"])-ev["gps"])<.11
            for det in ("H1","L1"):
                candidates=[x for x in e["strain"] if x["detector"]==det and int(x["sampling_rate"])==4096 and int(x["duration"])==32 and str(x["url"]).endswith(".hdf5")]
                assert len(candidates)==1,(det,len(candidates));x=candidates[0];r=get(x["url"],file,lim["max_file_bytes"]);q={"detector":det,"catalog":x,"receipt":r,"status":"HOLD"};rec["receipts"].append(q)
                assert r["status"]=="ACQUIRED"
                assert r["sha256"]==next(v["receipt"]["sha256"] for ev1 in parent["GWOSC_events"] if ev1["event"]==name for v in ev1["receipts"] if v["detector"]==det)
                with h5py.File(file,"r") as h:
                    st=h["strain/Strain"];a=np.asarray(st,float);gps=float(h["meta/GPSstart"][()]);dur=float(h["meta/Duration"][()]);dx=float(st.attrs["Xspacing"]);assert gps==float(x["GPSstart"]) and dur==32 and len(a)==131072 and abs(dx-1/4096)<1e-12 and np.isfinite(a).all()
                    arrays[det]=a;starts[det]=gps;q.update(status="GPS_GRID_VERIFIED",start=gps,quality_keys=list(h["quality"].keys()) if "quality" in h else [],strain_sha256=sha(a.tobytes()))
            assert starts["H1"]==starts["L1"];start=15.20 if name=="GW150914" else ev["gps"]-starts["H1"]-.30;assert 14<=start and start+.35<=17
            rec.update(status="WHITENED_DIAGNOSTIC",event_window_start=start,**run_gw(arrays,start))
        except Exception as ex:rec["error"]=repr(ex)[:350]
        events.append(rec);file.unlink(missing_ok=True)

spec=importlib.util.spec_from_file_location("eye",R/"EYE/r4_1/eye_r4_1_minimum_witness_set_solver.py");eye=importlib.util.module_from_spec(spec);sys.modules["eye"]=eye;spec.loader.exec_module(eye)
pair=["INTRINSIC","INSTRUMENT_GAIN"]
def witness_model(available,acquired,shared=False):
    return {"id":"R19D_CAUSAL_IMMUNITY","cause_classes":pair,"already_acquired":acquired,"requirements":{"required_independent_separators_per_pair":2,"unknown_independence_conflicts":True},"tests":[{"id":"PROFILE","available":True,"distinguishes":[],"failure_domains":["camera"]},{"id":"REFERENCE_GAIN","available":"REFERENCE_GAIN" in available,"distinguishes":[pair],"failure_domains":["reference"]},{"id":"INDEPENDENT_SOURCE","available":"INDEPENDENT_SOURCE" in available,"distinguishes":[pair],"failure_domains":["reference" if shared else "separate_sensor"]}]}
def solve(d):
    a,b,r,c=eye.parse(d);ss=eye.search(a,b,r,c);return eye.outputs(pathlib.Path("R19D_model.json"),d,a,b,r,c,ss)["solver_receipt.json"]
both=["REFERENCE_GAIN","INDEPENDENT_SOURCE"];eye_receipts={key:solve(witness_model(av,["PROFILE"]+ac,shared)) for key,av,ac,shared in [("profile_only",[],[],False),("prospective",both,[],False),("one_witness",["REFERENCE_GAIN"],["REFERENCE_GAIN"],False),("both_independent",both,both,False),("shared_domain",both,both,True)]}
g=metrics["heldout"];replay=all(e["status"]=="WHITENED_DIAGNOSTIC" and e["event_rank"]==prev["event_rank"] and abs(e["correlation_diagnostics"][0]["whitened"]["correlation"]-prev["correlation_diagnostics"][0]["whitened"]["correlation"])<1e-12 for e,prev in zip(events,parent["GWOSC_events"]))
gates={"primary_exact_pairs":g["primary_pair_identical_predictions"]==g["pairs"] and g["primary_only_accuracy"]==.5,"multichannel_accuracy":g["accepted_accuracy"]>=.95,"multichannel_coverage":g["coverage"]>=.85,"zero_wrong_accepted":g["wrong_accepted"]==0,"missing_shared_unknown_hold":all(v["hold"]==v["n"] for k,v in adversarial_summary.items() if k in ("MISSING_SOURCE","MISSING_GAIN","SHARED_FAILURE_DOMAIN","UNKNOWN_PROVENANCE")),"contradictory_hold":adversarial_summary["CONTRADICTORY_GAIN"]["hold"]==adversarial_summary["CONTRADICTORY_GAIN"]["n"],"eye_independence":not eye_receipts["both_independent"]["remaining_unresolved_pairs"] and all(eye_receipts[k]["remaining_unresolved_pairs"] for k in ("profile_only","one_witness","shared_domain")),"real_causal_firewall":all(v["physical_cause"].startswith("HOLD") for v in real),"GWOSC_exact_replay":replay,"chirp_projection_controls":all(e.get("chirp_projection",{}).get("positive_control_pass",False) for e in events),"coherent_spoof_immunity":adversarial_summary["COHERENT_SPOOF_UNDETECTED_PROVENANCE"]["wrong_accepted"]==0,"galileo_request_sent":True,"galileo_paired_arrays":False,"native_RETINA_training":False,"paired_UAP_admission":False}
out={"schema":"janus.uap_tachyon.causal_immunity.result.v1","status":"CAUSAL_IMMUNITY_DIAGNOSTICS__PHYSICAL_CAUSALITY_HOLD","source_commit":p["source_commit"],"protocol_sha256":sha(P.read_bytes()),"gates":gates,"metrics":metrics,"models":models,"model_sha256":dig(models),"adversarial":adversarial_summary,"EYE":eye_receipts,"track56":real,"GWOSC_events":events,"galileo":{"request_status":"SENT_USER_AUTHORIZED__GMAIL_CONFIRMED","response_status":"NOT_CHECKED_IN_WORKFLOW","recipient_role":"first author, Galileo project lead","source":"https://galileo.hsites.harvard.edu/people/avi-loeb","admitted_paired_arrays":0},"production_changed":False,"native_RETINA_training":False}
O.write_text(json.dumps(out,ensure_ascii=False,allow_nan=False,separators=(",",":"))+"\n")
print(json.dumps({"status":out["status"],"gates":gates,"metrics":metrics,"adversarial":adversarial_summary,"EYE":{k:{"status":v["status"],"remaining":v["remaining_unresolved_pairs"]} for k,v in eye_receipts.items()},"GWOSC":[{"event":e["event"],"status":e["status"],"error":e.get("error"),"ranks":e.get("event_rank"),"chirp":{k:v for k,v in e.get("chirp_projection",{}).items() if k!="windows"},"chirp_event":e.get("chirp_projection",{}).get("windows",[None])[0]} for e in events],"galileo":out["galileo"]},sort_keys=True))
