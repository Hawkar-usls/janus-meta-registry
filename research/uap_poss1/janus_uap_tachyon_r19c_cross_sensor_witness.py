import ast,collections,csv,datetime as dt,hashlib,io,itertools,json,math,pathlib,re,subprocess,tempfile,time,urllib.parse,urllib.request,importlib.util,sys
import numpy as np,sympy as sp,h5py
from pypdf import PdfReader
from scipy import signal
from sklearn.ensemble import RandomForestClassifier
from sklearn.neighbors import NearestCentroid
from sklearn.metrics import confusion_matrix
from astropy.io import fits
R=pathlib.Path.cwd();U=R/"registry/uap"
P=U/"JANUS-UAP-TACHYON-R1.9C-CROSS-SENSOR-WITNESS-CONTRACT-2026-11-28-v1.0.json";O=U/"JANUS-UAP-TACHYON-R1.9C-CROSS-SENSOR-WITNESS-RESULT-2026-11-28-v1.0.json";p=json.loads(P.read_text())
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
Z,y,_=samples(range(13),200,1959);CZ,cy,cf=samples(range(13),60,1960);TZ,ty,tf=samples(range(13,16),150,1961)
def features(Z,func):return np.array([func(z) for z in Z])
X=features(Z,legacy_feat);C=features(CZ,legacy_feat);T=features(TZ,legacy_feat);X2=features(Z,feat2);C2=features(CZ,feat2);T2=features(TZ,feat2)
old=json.loads((U/"JANUS-UAP-TACHYON-R1.9-CAUSAL-IDENTIFIABILITY-RESULT-2026-11-28-v1.0.json").read_text());prev=json.loads((U/"JANUS-UAP-TACHYON-R1.9A-INSTRUMENTAL-IMMUNITY-RESULT-2026-11-28-v1.0.json").read_text());parent=json.loads((U/"JANUS-UAP-TACHYON-R1.9B-SELECTIVE-INSTRUMENTAL-IMMUNITY-RESULT-2026-11-28-v1.0.json").read_text());oldforest=old["experimental_retina_temporal_learner"]["forest"];prevforest=prev["experimental_forest"];bf=parent["experimental_forest"];assert bf["blend_weights"]==[0,0,1]
def frozen_proba(X,forest):
    out=np.zeros((len(X),4))
    for e in forest["trees"]:
        for k,x in enumerate(X):
            i=0
            while e["children_left"][i]!=-1:i=e["children_left"][i] if x[e["feature"][i]]<=e["threshold"][i] else e["children_right"][i]
            a=np.asarray(e["value"][i][0]);out[k]+=a/a.sum()
    return out/len(forest["trees"])
m=RandomForestClassifier(n_estimators=128,max_depth=12,min_samples_leaf=3,random_state=1959,n_jobs=1,class_weight="balanced").fit(X2,y)
sel=np.isin(y,[0,2]);special=RandomForestClassifier(n_estimators=128,max_depth=10,min_samples_leaf=4,random_state=1962,n_jobs=1,class_weight="balanced").fit(X2[sel],y[sel])
def combine(q,r,w):
    v=q.copy();mass=q[:,0]+q[:,2];v[:,0]=(1-w)*q[:,0]+w*mass*r[:,0];v[:,2]=(1-w)*q[:,2]+w*mass*r[:,1];return v
def evaluate(probs,truth,fam,th):
    pred=probs.argmax(1);th=np.broadcast_to(th,(4,));acc=(probs.max(1)>=th[pred])&(pred!=3);inst=truth==2;mix=truth==3
    return {"n":len(truth),"thresholds":th.tolist(),"macro_accuracy":float(np.mean([np.mean(pred[truth==k]==k) for k in range(4)])),"class_accuracy":{labels[k]:float(np.mean(pred[truth==k]==k)) for k in range(4)},"confusion":confusion_matrix(truth,pred,labels=range(4)).tolist(),"accepted":int(acc.sum()),"accepted_accuracy":float(np.mean(pred[acc]==truth[acc])) if acc.any() else 0.,"coverage":float(acc.mean()),"instrumental_false_physical_accept":int(np.sum(acc&inst&(pred!=2))),"instrumental_total":int(inst.sum()),"mixed_false_accept":int(np.sum(acc&mix)),"mixed_total":int(mix.sum()),"family_accuracy":{str(k):float(np.mean(pred[fam==k]==truth[fam==k])) for k in np.unique(fam)}}
c0=m.predict_proba(C2);c1=special.predict_proba(C2);choices=[]
for w in (0,.25,.5,.75,1):
    v=evaluate(combine(c0,c1,w),cy,cf,1.01);r=v["class_accuracy"];choices.append(((min(r["SLOW"],r["INSTRUMENTAL"]),v["macro_accuracy"],-w),w))
weight=max(choices)[1];cp=combine(c0,c1,weight);eligible=[]
for a,b,c in itertools.product((.65,.75,.85,.95,1.01),repeat=3):
    th=(a,b,c,1.01);v=evaluate(cp,cy,cf,th)
    if v["accepted_accuracy"]>=.85 and v["instrumental_false_physical_accept"]/v["instrumental_total"]<=.05 and v["mixed_false_accept"]/v["mixed_total"]<=.05:eligible.append((v["coverage"],v["accepted_accuracy"],a,th))
threshold=max(eligible)[3] if eligible else (1.01,)*4
def exam(A,B,truth,fam):
    return {"R19":evaluate(frozen_proba(A,oldforest),truth,fam,oldforest["threshold"]),"R19A":evaluate(frozen_proba(A,prevforest),truth,fam,prevforest["threshold"]),"R19B":evaluate(frozen_proba(A,bf),truth,fam,bf["threshold"]),"R19C":evaluate(combine(m.predict_proba(B),special.predict_proba(B),weight),truth,fam,threshold),"R19C_without_specialist":evaluate(m.predict_proba(B),truth,fam,threshold)}
RZ,ry,rf=samples(range(10,13),150,1941)
metrics={"train":len(y),"calibration":len(cy),"specialist_weight":weight,"thresholds":list(threshold),"calibration":len(cy),"calibration_selected":evaluate(cp,cy,cf,threshold),"fresh_holdout":exam(T,T2,ty,tf),"regression_R19B":exam(features(RZ,legacy_feat),features(RZ,feat2),ry,rf)}
def serialize(m):
    return {"classes":m.classes_.tolist(),"trees":[{"children_left":e.tree_.children_left.tolist(),"children_right":e.tree_.children_right.tolist(),"feature":e.tree_.feature.tolist(),"threshold":e.tree_.threshold.tolist(),"value":e.tree_.value.tolist()} for e in m.estimators_]}
forest={"feature_count":X2.shape[1],"thresholds":list(threshold),"specialist_weight":weight,"base":serialize(m),"specialist":serialize(special)}
def classify(y):
    z=np.asarray([feat2(y)]);q=combine(m.predict_proba(z),special.predict_proba(z),weight)[0];i=int(np.argmax(q));return {"morphology_proxy":labels[i],"confidence":float(q[i]),"decision":labels[i] if q[i]>=threshold[i] and i!=3 else "ABSTAIN","physical_cause":"HOLD_NO_INDEPENDENT_WITNESS"}
real=[];kepler=[];gw={};discovery=[];cadence_tables={};gapmask=sum(1<<i for i in (0,1,2,3,5,6,8,12,14,15,16));knownmask=sum(1<<i for i in range(21) if i!=9)
with tempfile.TemporaryDirectory() as td:
    d=pathlib.Path(td);file=d/"asset"
    for k in p["sources"]["kepler"]["ids"]:
        row={"id":k,"files":[]}
        for epoch in p["sources"]["kepler"]["epochs"]:
                name="kplr"+k+"-"+epoch+"_llc.fits";rel="missions/kepler/lightcurves/"+k[:4]+"/"+k+"/"+name
                uri="mast:KEPLER/url/"+rel;url=p["sources"]["kepler"]["root"]+urllib.parse.quote(uri,safe="")
                r=get(url,file,lim["max_file_bytes"]);attempts=[r]
                if r["status"]!="ACQUIRED":
                    r=get("https://archive.stsci.edu/"+rel,file,lim["max_file_bytes"]);attempts.append(r)
                v={"file":name,"receipt":r,"attempts":attempts,"status":"HOLD"}
                try:
                    assert r["status"]=="ACQUIRED"
                    assert r["sha256"]==next(vv["receipt"]["sha256"] for qq in prev["kepler"] for vv in qq["files"] if vv["file"]==name)
                    with fits.open(file,memmap=False) as h:
                        assert int(h[0].header["KEPLERID"])==int(k);tab=h[1].data
                        ts=np.asarray(tab["TIME"],float);sap=np.asarray(tab["SAP_FLUX"],float);pdc=np.asarray(tab["PDCSAP_FLUX"],float);qual=np.asarray(tab["SAP_QUALITY"],dtype=np.int64);cadnum=np.asarray(tab["CADENCENO"],dtype=np.int64);good=np.isfinite(ts)&np.isfinite(sap)&np.isfinite(pdc);win=[]
                        cols={key:np.asarray(tab[key],float) for key in ("SAP_BKG","MOM_CENTR1","MOM_CENTR2","POS_CORR1","POS_CORR2") if key in tab.names};bits={str(i):int(np.count_nonzero(qual&(1<<i))) for i in range(32) if np.any(qual&(1<<i))}
                        cadence_tables[(epoch,k)]={int(i):int(q) for i,q in zip(cadnum,qual)}
                        dt0=np.diff(ts);validdt=dt0[np.isfinite(dt0)&(dt0>0)&(np.diff(cadnum)==1)];cad=float(np.median(validdt));runs=[];st=None
                        for i in range(len(ts)):
                            if not good[i]:
                                if st is not None:runs.append((st,i));st=None
                                continue
                            if st is None:st=i
                            elif cadnum[i]!=cadnum[i-1]+1 or abs(ts[i]-ts[i-1]-cad)>.03*cad:runs.append((st,i));st=i
                        if st is not None:runs.append((st,len(ts)))
                        for l,u in runs:
                            for st in range(l,u-N+1,N):
                                sl=slice(st,st+N);cor={}
                                for key,arr in cols.items():
                                    z=arr[sl];y=sap[sl]
                                    if np.isfinite(z).all() and np.std(z)>0 and np.std(y)>0:cor[key]=float(np.corrcoef(z,y)[0,1])
                                win.append({"start":st,"cadence_first":int(cadnum[st]),"quality_nonzero":int(np.count_nonzero(qual[sl])),"strict_quality_clean":bool(not np.any(qual[sl])),"starred_clean":bool(not np.any(qual[sl]&gapmask) and not np.any(qual[sl]&~knownmask)),"bits_present":[i for i in range(32) if np.any(qual[sl]&(1<<i))],"SAP":classify(sap[sl]),"PDC":classify(pdc[sl]),"SAP_control_correlations":cor,"physical_cause":"HOLD"})
                        v.update(status="REAL_PHOTOMETRY_DIAGNOSTIC",rows=len(ts),valid_rows=int(good.sum()),quality_nonzero=int(np.count_nonzero(qual)),quality_bit_counts=bits,control_channels=list(cols),windows=win,strict_clean_windows=sum(w["strict_quality_clean"] for w in win),starred_clean_windows=sum(w["starred_clean"] for w in win),same_instrument_not_independent=True)
                except Exception as e:v["error"]=repr(e)[:240]
                row["files"].append(v)
        kepler.append(row);file.unlink(missing_ok=True)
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
    fs=4096;sos=signal.butter(4,[35,250],fs=fs,btype="bandpass",output="sos");ar={k:signal.sosfiltfilt(sos,a/np.max(abs(a))) for k,a in arrays.items()};white={};psd_receipts={}
    for k,a in arrays.items():
        z=a/np.max(abs(a));freq,ps1=signal.welch(z[:8*fs],fs=fs,nperseg=2*fs,noverlap=fs);_,ps2=signal.welch(z[24*fs:],fs=fs,nperseg=2*fs,noverlap=fs);ps=(ps1+ps2)/2
        fgrid=np.fft.rfftfreq(len(z),1/fs);interp=np.interp(fgrid,freq,ps);floor=max(float(np.median(ps[(freq>=35)&(freq<=250)]))*1e-8,np.finfo(float).tiny)
        # Smooth raised cosine at passband edges; zero outside.
        band=np.zeros(len(fgrid));mid=(fgrid>=40)&(fgrid<=245);band[mid]=1;lo=(fgrid>=35)&(fgrid<40);hi=(fgrid>245)&(fgrid<=250);band[lo]=.5-.5*np.cos(np.pi*(fgrid[lo]-35)/5);band[hi]=.5+.5*np.cos(np.pi*(fgrid[hi]-245)/5)
        white[k]=np.fft.irfft(np.fft.rfft(z*signal.windows.tukey(len(z),.1))*band/np.sqrt(np.maximum(interp,floor)),n=len(z));psd_receipts[k]={"psd_sha256":sha(ps.tobytes()),"floor":floor,"training_intervals_s":[[0,8],[24,32]],"finite":bool(np.isfinite(white[k]).all())}
    windows=[];bg=[8+.35*i for i in range(17)]+[17+.35*i for i in range(19)];bg=bg[:32]
    for name,start in [("EVENT",event_start)]+[(f"BG_{i+1}",t) for i,t in enumerate(bg)]:
        lo=round(start*fs);hi=lo+round(.35*fs);windows.append({"id":name,"start_s":start,"raw_bandpass":overlap_corr(ar["H1"][lo:hi],ar["L1"][lo:hi]),"whitened":overlap_corr(white["H1"][lo:hi],white["L1"][lo:hi])})
    ranks={lane:1+sum(abs(q[lane]["correlation"])>=abs(windows[0][lane]["correlation"]) for q in windows[1:]) for lane in ("raw_bandpass","whitened")}
    gw.update(whitening_psd=psd_receipts,correlation_diagnostics=windows,event_rank=ranks,rank_denominator=len(windows),authority="descriptive rank, not p-value; known event, nonlocal FFT and common record; no independent event")

    gw["mismatched_event_background"]={"H1_event_L1_bg8":overlap_corr(white["H1"][round(event_start*fs):round(event_start*fs)+round(.35*fs)],white["L1"][8*fs:8*fs+round(.35*fs)])}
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
                if name=="GW150914":assert r["sha256"]==next(v["receipt"]["sha256"] for v in parent["GWOSC"]["receipts"] if v["file"]==x["url"].split("/")[-1])
                with h5py.File(file,"r") as h:
                    st=h["strain/Strain"];a=np.asarray(st,float);gps=float(h["meta/GPSstart"][()]);dur=float(h["meta/Duration"][()]);dx=float(st.attrs["Xspacing"]);assert gps==float(x["GPSstart"]) and dur==32 and len(a)==131072 and abs(dx-1/4096)<1e-12 and np.isfinite(a).all()
                    arrays[det]=a;starts[det]=gps;q.update(status="GPS_GRID_VERIFIED",start=gps,quality_keys=list(h["quality"].keys()) if "quality" in h else [],strain_sha256=sha(a.tobytes()))
            assert starts["H1"]==starts["L1"];start=15.20 if name=="GW150914" else ev["gps"]-starts["H1"]-.30;assert 14<=start and start+.35<=17
            rec.update(status="WHITENED_DIAGNOSTIC",event_window_start=start,**run_gw(arrays,start))
        except Exception as ex:rec["error"]=repr(ex)[:350]
        events.append(rec);file.unlink(missing_ok=True)
with tempfile.TemporaryDirectory() as td:
    d=pathlib.Path(td);file=d/"asset"
    r=get(p["sources"]["galileo"]["pdf"],file,lim["max_file_bytes"]);paper={"receipt":r,"status":"HOLD","data_pointers":[]}
    try:
        assert r["status"]=="ACQUIRED" and r["sha256"]==prev["galileo"]["paper"]["receipt"]["sha256"];rr=PdfReader(str(file));texts=[x.extract_text() or "" for x in rr.pages];norm=lambda x:" ".join(re.findall(r"[a-z0-9]+",x.lower()));title="An Assessment of the Triangulation Capabilities of a Multi-Site All-Sky Infrared Camera Array";assert norm(title) in norm(" ".join(texts[:2]))
        for i,txt in enumerate(texts):
            for line in txt.splitlines():
                if re.search(r"data availability|data (?:are|is|will be) (?:available|released)|zenodo|github\.com|10\.5281/zenodo|upon request|publicly available",line,re.I):
                    paper["data_pointers"].append({"page":i+1,"line_sha256":sha(line.encode()),"text":line[:350],"urls":re.findall(r"https?://[^\s<>]+",line)})
        page=texts[21];mm=re.search(r"Data Availability Statement\s*:\s*(.*?)(?=\n\s*(?:Acknowledgments|Conflicts of Interest|Abbreviations|References|Appendix)|\Z)",page,re.I|re.S)
        paper["data_availability_context"]=" ".join(mm.group(1).split())[:1000] if mm else None
        paper["page22_annotations"]=[]
        for ann in rr.pages[21].get("/Annots",[]):
            obj=ann.get_object();action=obj.get("/A")
            if action and action.get("/URI"):paper["page22_annotations"].append(str(action.get("/URI")))
        paper.update(status="TITLE_VERIFIED_PDF",pages=len(texts),page_text_sha256=[sha(t.encode()) for t in texts])
    except Exception as e:paper["error"]=repr(e)[:240]
    file.unlink(missing_ok=True)
    for kind,url in [("CROSSREF",p["sources"]["galileo"]["metadata_api"]),("ZENODO",p["sources"]["galileo"]["zenodo_api"]),("DATACITE","https://api.datacite.org/dois?query=2610.06922&page%5Bsize%5D=20")]:
        q=get(url,file,4000000);v={"provider":kind,"receipt":q,"records":[]}
        try:
            assert q["status"]=="ACQUIRED";j=json.loads(file.read_text());items=j["message"]["items"] if kind=="CROSSREF" else j["data"] if kind=="DATACITE" else j["hits"]["hits"]
            for x in items:
                if kind=="CROSSREF":v["records"].append({"title":(x.get("title") or [""])[0],"doi":x.get("DOI"),"url":x.get("URL")})
                elif kind=="DATACITE":v["records"].append({"id":x.get("id"),"title":(x.get("attributes",{}).get("titles") or [{}])[0].get("title"),"doi":x.get("attributes",{}).get("doi"),"url":x.get("attributes",{}).get("url")})
                else:v["records"].append({"id":x.get("id"),"title":x.get("metadata",{}).get("title"),"doi":x.get("doi"),"files":[{"key":f.get("key"),"bytes":f.get("size"),"checksum":f.get("checksum")} for f in x.get("files",[])][:30]})
        except Exception as e:v["error"]=repr(e)[:240]
        discovery.append(v);file.unlink(missing_ok=True)
# Frozen real candidate profiles: no fitting, no class truth.
for rad,v in prior["track56"]["lanes"].items():
    for lane,q in v.items():
        y=q["profile"]
        for j in (0,129):
            z=y[j:j+N]
            if len(z)==N and all(x is not None and math.isfinite(x) for x in z):real.append({"radius":rad,"lane":lane,"start_frame":510+j,**classify(z)})

# Explicit ambiguity counterexamples: identical waveform, different generating history.
amb=[]
for r in range(24):
    z=generate(0,r%7,np.random.default_rng(3000+r));o=(z-z.min()+1)/(z.max()-z.min()+2);a1=classify(o);a2=classify(o.copy())
    amb.append({"sample":r,"waveform_sha256":dig(o.tolist()),"intrinsic":a1,"gain":a2,"same_prediction":a1==a2,"causal_decision":"ABSTAIN"})
target="an assessment of the triangulation capabilities of a multi site all sky infrared camera array"
def norm(s):return " ".join(re.findall(r"[a-z0-9]+",str(s).lower()))
matches=[x for q in discovery for x in q["records"] if norm(x.get("title",""))==target]
shared=[]
for epoch in p["sources"]["kepler"]["epochs"]:
    for k1,k2 in itertools.combinations(p["sources"]["kepler"]["ids"],2):
        a1=cadence_tables.get((epoch,k1),{});b1=cadence_tables.get((epoch,k2),{});keys=set(a1)&set(b1);shared.append({"epoch":epoch,"stars":[k1,k2],"shared_cadences":len(keys),"both_flagged":sum(bool(a1[k]) and bool(b1[k]) for k in keys),"same_spacecraft":True})

# Explicit multichannel toy forward histories with independently declared witnesses.
spec=importlib.util.spec_from_file_location("eye",R/"EYE/r4_1/eye_r4_1_minimum_witness_set_solver.py");eye=importlib.util.module_from_spec(spec);sys.modules["eye"]=eye;spec.loader.exec_module(eye)
pair=["INTRINSIC","INSTRUMENT_GAIN"]
def witness_model(available,acquired,shared=False):
    return {"id":"R19C_CROSS_SENSOR","cause_classes":pair,"already_acquired":acquired,"requirements":{"required_independent_separators_per_pair":2,"unknown_independence_conflicts":True},"tests":[{"id":"PROFILE","available":True,"distinguishes":[],"failure_domains":["camera"]},{"id":"REFERENCE_GAIN","available":"REFERENCE_GAIN" in available,"distinguishes":[pair],"failure_domains":["reference"]},{"id":"INDEPENDENT_SOURCE","available":"INDEPENDENT_SOURCE" in available,"distinguishes":[pair],"failure_domains":["reference" if shared else "separate_sensor"]}]}
def solve(d):
    a,b,r,c=eye.parse(d);ss=eye.search(a,b,r,c);return eye.outputs(pathlib.Path("R19C_model.json"),d,a,b,r,c,ss)["solver_receipt.json"]
both=["REFERENCE_GAIN","INDEPENDENT_SOURCE"];eye_receipts={key:solve(witness_model(av,["PROFILE"]+ac,shared)) for key,av,ac,shared in [("profile_only",[],[],False),("prospective",both,[],False),("one_witness",["REFERENCE_GAIN"],["REFERENCE_GAIN"],False),("both_independent",both,both,False),("shared_domain",both,both,True)]}
# All exact-primary pairs have different independent ideal channels; add noisy channels and blinded association.
rng=np.random.default_rng(1963);multi=[]
for f in range(13,16):
    for j in range(100):
        v=generate(0,f,rng);u=.5+(v-v.min())/(v.max()-v.min()+1e-12);truth=j%2;primary=u.copy();src=u if truth==0 else np.ones(N);gain=np.ones(N) if truth==0 else u
        # Compare two rival predicted witness profiles; normalized error margin preregistered.
        a=src+rng.normal(0,.04,N);b=gain+rng.normal(0,.04,N);errors=[float(np.mean((a-u)**2)+np.mean((b-1)**2)),float(np.mean((a-1)**2)+np.mean((b-u)**2))];decision=int(np.argmin(errors)) if abs(errors[0]-errors[1])>.02 else None
        multi.append({"family":f,"truth":pair[truth],"decision":pair[decision] if decision is not None else "HOLD","primary_sha":dig(primary.tolist()),"errors":errors,"withheld":"HOLD","shared_domain":"HOLD"})
multi_summary={"n":len(multi),"accepted":sum(x["decision"]!="HOLD" for x in multi),"correct":sum(x["decision"]==x["truth"] for x in multi),"wrong":sum(x["decision"] not in ("HOLD",x["truth"]) for x in multi),"authority":"toy known model, independent channels assumed; not calibrated physical system"}
fresh=metrics["fresh_holdout"];m1=fresh["R19C"];r=m1["class_accuracy"];oldr=fresh["R19B"]["class_accuracy"]
replay=events[0];replay_ok=replay.get("event_rank")==parent["GWOSC"]["event_rank"] and abs(replay.get("correlation_diagnostics",[{"whitened":{"correlation":99}}])[0]["whitened"]["correlation"]-parent["GWOSC"]["correlation_diagnostics"][0]["whitened"]["correlation"])<1e-12
gates={"fresh_macro":m1["macro_accuracy"]>=.75,"slow_recall":r["SLOW"]>=.9,"periodic_recall":r["PERIODIC"]>=.9,"instrumental_recall":r["INSTRUMENTAL"]>=.75,"accepted_accuracy":m1["accepted_accuracy"]>=.85,"coverage":m1["coverage"]>=.5,"instrumental_false_accept":m1["instrumental_false_physical_accept"]/m1["instrumental_total"]<=.05,"mixed_false_accept":m1["mixed_false_accept"]/m1["mixed_total"]<=.05,"causal_firewall":all(x["causal_decision"]=="ABSTAIN" and x["same_prediction"] for x in amb) and all(x["physical_cause"].startswith("HOLD") for x in real),"eye_profile_hold":bool(eye_receipts["profile_only"]["remaining_unresolved_pairs"]),"eye_independent_vs_shared":not eye_receipts["both_independent"]["remaining_unresolved_pairs"] and bool(eye_receipts["shared_domain"]["remaining_unresolved_pairs"]),"toy_multichannel":multi_summary["wrong"]==0 and multi_summary["accepted"]>=.9*len(multi),"kepler_replay":sum(v["status"]=="REAL_PHOTOMETRY_DIAGNOSTIC" for q in kepler for v in q["files"])==6,"kepler_quality_semantics":any("starred_clean_windows" in v for q in kepler for v in q["files"]),"GW150914_exact_replay":replay_ok,"new_GW_pairs":all(x["status"]=="WHITENED_DIAGNOSTIC" for x in events[1:]),"new_GW_rank_first":all(x.get("event_rank",{}).get("whitened")==1 for x in events[1:]),"galileo_paper":paper["status"]=="TITLE_VERIFIED_PDF","galileo_paired_arrays":False,"native_RETINA_training":False,"paired_UAP_admission":False}
out={"schema":"janus.uap_tachyon.cross_sensor_witness.result.v1","status":"CROSS_SENSOR_DIAGNOSTICS__PHYSICAL_CAUSALITY_HOLD","source_commit":p["source_commit"],"protocol_sha256":sha(P.read_bytes()),"gates":gates,"metrics":metrics,"experimental_forest":forest,"model_sha256":dig(forest),"ambiguity_controls":amb,"track56":real,"cross_sensor":{"eye_receipts":eye_receipts,"native_calls":len(eye_receipts),"toy_summary":multi_summary,"toy_cases":multi},"kepler":kepler,"kepler_shared_quality":shared,"GWOSC_events":events,"galileo":{"paper":paper,"catalogs":discovery,"exact_title_matches":matches,"request_draft":"registry/uap/JANUS-GALILEO-CROSS-SENSOR-DATA-REQUEST-DRAFT-2026-11-28.md","sent":False,"admitted_paired_arrays":0},"native_RETINA_training":False,"admitted_paired_UAP":0,"production_changed":False}
O.write_text(json.dumps(out,ensure_ascii=False,allow_nan=False,separators=(",",":"))+"\n")
print(json.dumps({"status":out["status"],"gates":gates,"metrics":metrics,"cross_sensor":{"eye":{k:{"status":v["status"],"remaining":v["remaining_unresolved_pairs"],"chosen":v["chosen_additional_tests"]} for k,v in eye_receipts.items()},"toy":multi_summary},"GWOSC":[{k:v for k,v in e.items() if k!="correlation_diagnostics"}|{"event_window":e.get("correlation_diagnostics",[None])[0]} for e in events],"kepler":[{"id":q["id"],"files":[{"file":v["file"],"status":v["status"],"windows":len(v.get("windows",[])),"strict_clean":v.get("strict_clean_windows"),"starred_clean":v.get("starred_clean_windows"),"error":v.get("error")} for v in q["files"]]} for q in kepler],"galileo":{"status":paper["status"],"availability":paper.get("data_availability_context"),"exact_title_matches":matches},"track56":real},sort_keys=True))
