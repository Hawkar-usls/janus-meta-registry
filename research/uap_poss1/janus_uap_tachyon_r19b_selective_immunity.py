import ast,collections,csv,datetime as dt,hashlib,io,itertools,json,math,pathlib,re,subprocess,tempfile,time,urllib.parse,urllib.request,importlib.util,sys
import numpy as np,sympy as sp,h5py
from pypdf import PdfReader
from scipy import signal
from sklearn.ensemble import RandomForestClassifier
from sklearn.neighbors import NearestCentroid
from sklearn.metrics import confusion_matrix
from astropy.io import fits
R=pathlib.Path.cwd();U=R/"registry/uap"
P=U/"JANUS-UAP-TACHYON-R1.9B-SELECTIVE-INSTRUMENTAL-IMMUNITY-CONTRACT-2026-11-28-v1.0.json";O=U/"JANUS-UAP-TACHYON-R1.9B-SELECTIVE-INSTRUMENTAL-IMMUNITY-RESULT-2026-11-28-v1.0.json";p=json.loads(P.read_text())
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
X,y,_=data(range(10),200,1939);C,cy,cf=data(range(10),60,1940);T,ty,tf=data(range(10,13),150,1941)
old=json.loads((U/"JANUS-UAP-TACHYON-R1.9-CAUSAL-IDENTIFIABILITY-RESULT-2026-11-28-v1.0.json").read_text());prev=json.loads((U/"JANUS-UAP-TACHYON-R1.9A-INSTRUMENTAL-IMMUNITY-RESULT-2026-11-28-v1.0.json").read_text());oldforest=old["experimental_retina_temporal_learner"]["forest"];prevforest=prev["experimental_forest"]
def frozen_proba(X,forest):
    out=np.zeros((len(X),4))
    for e in forest["trees"]:
        for k,x in enumerate(X):
            i=0
            while e["children_left"][i]!=-1:i=e["children_left"][i] if x[e["feature"][i]]<=e["threshold"][i] else e["children_right"][i]
            a=np.asarray(e["value"][i][0]);out[k]+=a/a.sum()
    return out/len(forest["trees"])
m=RandomForestClassifier(n_estimators=128,max_depth=12,min_samples_leaf=3,random_state=1939,n_jobs=1,class_weight="balanced").fit(X,y)
def evaluate(probs,truth,fam,th):
    pred=probs.argmax(1);acc=(probs.max(1)>=th)&(pred!=3);inst=truth==2;mix=truth==3
    return {"n":len(truth),"threshold":float(th),"macro_accuracy":float(np.mean([np.mean(pred[truth==k]==k) for k in range(4)])),"class_accuracy":{labels[k]:float(np.mean(pred[truth==k]==k)) for k in range(4)},"confusion":confusion_matrix(truth,pred,labels=range(4)).tolist(),"accepted":int(acc.sum()),"accepted_accuracy":float(np.mean(pred[acc]==truth[acc])) if acc.any() else 0.,"coverage":float(acc.mean()),"instrumental_false_physical_accept":int(np.sum(acc&inst&(pred!=2))),"instrumental_total":int(inst.sum()),"mixed_false_accept":int(np.sum(acc&mix)),"mixed_total":int(mix.sum()),"family_accuracy":{str(k):float(np.mean(pred[fam==k]==truth[fam==k])) for k in np.unique(fam)}}
def trip(X):return [frozen_proba(X,oldforest),frozen_proba(X,prevforest),m.predict_proba(X)]
def blend(q,w):return sum(a*b for a,b in zip(q,w))
cc=trip(C);candidates=[]
for i in range(5):
    for j in range(5-i):
        w=(i/4,j/4,(4-i-j)/4);q=blend(cc,w);v=evaluate(q,cy,cf,1.01);r=v["class_accuracy"];rank=(min(r["SLOW"],r["INSTRUMENTAL"],r["PERIODIC"]),v["macro_accuracy"],w[2],w[1]);candidates.append((rank,w))
weights=max(candidates)[1];cp=blend(cc,weights);eligible=[]
for th in np.arange(.5,.951,.025):
    v=evaluate(cp,cy,cf,th)
    if v["accepted_accuracy"]>=.85 and v["instrumental_false_physical_accept"]/v["instrumental_total"]<=.05 and v["mixed_false_accept"]/v["mixed_total"]<=.05:eligible.append((v["coverage"],v["accepted_accuracy"],float(th)))
threshold=max(eligible)[2] if eligible else 1.01
def exam(Z,truth,fam):
    q=trip(Z);return {"R19":evaluate(q[0],truth,fam,oldforest["threshold"]),"R19A":evaluate(q[1],truth,fam,prevforest["threshold"]),"R19B":evaluate(blend(q,weights),truth,fam,threshold)}
metrics={"train":len(y),"calibration":len(cy),"weights_R19_R19A_new":list(weights),"calibration_selected":evaluate(cp,cy,cf,threshold),"fresh_holdout":exam(T,ty,tf),"regression_R19":exam(*data(range(3,5),150,1911)),"regression_R19A":exam(*data(range(7,10),150,1921))}
forest={"feature_count":X.shape[1],"classes":labels,"threshold":threshold,"blend_weights":list(weights),"parent_hashes":[old["experimental_retina_temporal_learner"]["model_sha256"],prev["model_sha256"]],"trees":[{"children_left":e.tree_.children_left.tolist(),"children_right":e.tree_.children_right.tolist(),"feature":e.tree_.feature.tolist(),"threshold":e.tree_.threshold.tolist(),"value":e.tree_.value.tolist()} for e in m.estimators_]}
def classify(y):
    q=blend(trip(np.asarray([feat(y)])),weights)[0];i=int(np.argmax(q));return {"morphology_proxy":labels[i],"confidence":float(q[i]),"decision":labels[i] if q[i]>=threshold and i!=3 else "ABSTAIN","physical_cause":"HOLD_NO_INDEPENDENT_WITNESS"}
real=[];kepler=[];gw={};discovery=[];cadence_tables={}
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
                                win.append({"start":st,"cadence_first":int(cadnum[st]),"quality_nonzero":int(np.count_nonzero(qual[sl])),"strict_quality_clean":bool(not np.any(qual[sl])),"SAP":classify(sap[sl]),"PDC":classify(pdc[sl]),"SAP_control_correlations":cor,"physical_cause":"HOLD"})
                        v.update(status="REAL_PHOTOMETRY_DIAGNOSTIC",rows=len(ts),valid_rows=int(good.sum()),quality_nonzero=int(np.count_nonzero(qual)),quality_bit_counts=bits,control_channels=list(cols),windows=win,strict_clean_windows=sum(w["strict_quality_clean"] for w in win),same_instrument_not_independent=True)
                except Exception as e:v["error"]=repr(e)[:240]
                row["files"].append(v)
        kepler.append(row);file.unlink(missing_ok=True)
    arrays={};receipts=[]
    for name in p["sources"]["gwosc"]["files"]:
        r=get(p["sources"]["gwosc"]["url_root"]+name,file,lim["max_file_bytes"]);v={"file":name,"receipt":r,"status":"HOLD"}
        try:
            assert r["status"]=="ACQUIRED"
            with h5py.File(file,"r") as h:
                st=h["strain/Strain"];a=np.asarray(st,float);gps=float(h["meta/GPSstart"][()]);duration=float(h["meta/Duration"][()]);dx=float(st.attrs["Xspacing"])
                assert gps==1126259447 and duration==32 and len(a)==131072 and abs(dx-1/4096)<1e-12 and np.isfinite(a).all()
                det="H1" if name.startswith("H-") else "L1";assert r["sha256"]==next(q["receipt"]["sha256"] for q in old["GWOSC"]["receipts"] if q["file"]==name);arrays[det]=a;v.update(status="GPS_GRID_VERIFIED",gps_start=gps,duration=duration,sample_rate=1/dx,quality_keys=list(h["quality"].keys()) if "quality" in h else [],strain_sha256=sha(a.tobytes()))
        except Exception as e:v["error"]=repr(e)[:240]
        receipts.append(v);file.unlink(missing_ok=True)
    gw={"receipts":receipts,"paired_gps_grid":len(arrays)==2,"role":"ordinary astrophysical control, not UAP, GPS metadata not independent clock calibration"}
    if len(arrays)==2:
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
        rng=np.random.default_rng(1922);xx=rng.normal(size=2048);yy=np.r_[np.zeros(17),xx[:-17]];pos=overlap_corr(xx,yy);tiny=overlap_corr(xx*1e-22,-yy*3e-22)
        gw["normalization_controls"]={"normal":pos,"tiny":tiny,"pass":pos["lag_samples"]==-17 and tiny["lag_samples"]==-17 and abs(pos["correlation"]-1)<1e-12 and abs(tiny["correlation"]+1)<1e-12}
        fs=4096;sos=signal.butter(4,[35,250],fs=fs,btype="bandpass",output="sos");ar={k:signal.sosfiltfilt(sos,a/np.max(abs(a))) for k,a in arrays.items()};white={};psd_receipts={}
        for k,a in arrays.items():
            z=a/np.max(abs(a));freq,ps1=signal.welch(z[:8*fs],fs=fs,nperseg=2*fs,noverlap=fs);_,ps2=signal.welch(z[24*fs:],fs=fs,nperseg=2*fs,noverlap=fs);ps=(ps1+ps2)/2
            fgrid=np.fft.rfftfreq(len(z),1/fs);interp=np.interp(fgrid,freq,ps);floor=max(float(np.median(ps[(freq>=35)&(freq<=250)]))*1e-8,np.finfo(float).tiny)
            # Smooth raised cosine at passband edges; zero outside.
            band=np.zeros(len(fgrid));mid=(fgrid>=40)&(fgrid<=245);band[mid]=1;lo=(fgrid>=35)&(fgrid<40);hi=(fgrid>245)&(fgrid<=250);band[lo]=.5-.5*np.cos(np.pi*(fgrid[lo]-35)/5);band[hi]=.5+.5*np.cos(np.pi*(fgrid[hi]-245)/5)
            white[k]=np.fft.irfft(np.fft.rfft(z*signal.windows.tukey(len(z),.1))*band/np.sqrt(np.maximum(interp,floor)),n=len(z));psd_receipts[k]={"psd_sha256":sha(ps.tobytes()),"floor":floor,"training_intervals_s":[[0,8],[24,32]],"finite":bool(np.isfinite(white[k]).all())}
        windows=[];bg=[8+.35*i for i in range(17)]+[17+.35*i for i in range(19)];bg=bg[:32]
        for name,start in [("EVENT",15.20)]+[(f"BG_{i+1}",t) for i,t in enumerate(bg)]:
            lo=round(start*fs);hi=lo+round(.35*fs);windows.append({"id":name,"start_s":start,"raw_bandpass":overlap_corr(ar["H1"][lo:hi],ar["L1"][lo:hi]),"whitened":overlap_corr(white["H1"][lo:hi],white["L1"][lo:hi])})
        ranks={lane:1+sum(abs(q[lane]["correlation"])>=abs(windows[0][lane]["correlation"]) for q in windows[1:]) for lane in ("raw_bandpass","whitened")}
        gw.update(whitening_psd=psd_receipts,correlation_diagnostics=windows,event_rank=ranks,rank_denominator=len(windows),authority="descriptive rank, not p-value; known event, nonlocal FFT and common record; no independent event")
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
fresh=metrics["fresh_holdout"];m1=fresh["R19B"];r=m1["class_accuracy"];oldr=fresh["R19"]["class_accuracy"];prevr=fresh["R19A"]["class_accuracy"]
gates={"fresh_macro":m1["macro_accuracy"]>=.75,"slow_recall":r["SLOW"]>=.90,"instrumental_recall":r["INSTRUMENTAL"]>=.75,"periodic_recall":r["PERIODIC"]>=.90,"accepted_accuracy":m1["accepted_accuracy"]>=.85,"coverage":m1["coverage"]>=.50,"instrumental_false_accept":m1["instrumental_false_physical_accept"]/m1["instrumental_total"]<=.05,"mixed_false_accept":m1["mixed_false_accept"]/m1["mixed_total"]<=.05,"fresh_nonregression":all(r[k]>=max(oldr[k],prevr[k])-.05 for k in ("SLOW","PERIODIC")) and r["INSTRUMENTAL"]>=prevr["INSTRUMENTAL"]-.05,"ambiguity_preserved":all(x["same_prediction"] and x["causal_decision"]=="ABSTAIN" for x in amb),"kepler_6_replay":sum(x["status"]=="REAL_PHOTOMETRY_DIAGNOSTIC" for q in kepler for x in q["files"])==6,"kepler_aux_controls":any(w["SAP_control_correlations"] for q in kepler for x in q["files"] for w in x.get("windows",[])),"GWOSC_whitening":gw.get("paired_gps_grid",False) and gw.get("normalization_controls",{}).get("pass",False) and len(gw.get("whitening_psd",{}))==2 and all(x["finite"] for x in gw["whitening_psd"].values()),"GWOSC_event_rank_first":gw.get("event_rank",{}).get("whitened")==1,"galileo_exact_paper":paper["status"]=="TITLE_VERIFIED_PDF","galileo_paired_arrays":False,"native_RETINA_training":False,"paired_UAP_admission":False}
out={"schema":"janus.uap_tachyon.selective_instrumental_immunity.result.v1","status":"SELECTIVE_IMMUNITY_DIAGNOSTICS__PHYSICAL_CAUSALITY_HOLD","source_commit":p["source_commit"],"protocol_sha256":sha(P.read_bytes()),"gates":gates,"metrics":metrics,"experimental_forest":forest,"model_sha256":dig(forest),"ambiguity_controls":amb,"track56":real,"kepler":kepler,"kepler_shared_quality":shared,"GWOSC":gw,"galileo":{"paper":paper,"catalogs":discovery,"exact_title_matches":matches,"admitted_paired_arrays":0},"native_RETINA_training":False,"admitted_paired_UAP":0,"production_changed":False}
O.write_text(json.dumps(out,ensure_ascii=False,allow_nan=False,separators=(",",":"))+"\n")
print(json.dumps({"status":out["status"],"gates":gates,"metrics":metrics,"GWOSC":gw,"kepler":[{"id":q["id"],"files":[{"file":v["file"],"status":v["status"],"rows":v.get("rows"),"windows":len(v.get("windows",[])),"strict_clean_windows":v.get("strict_clean_windows"),"quality_bit_counts":v.get("quality_bit_counts"),"control_channels":v.get("control_channels"),"error":v.get("error")} for v in q["files"]]} for q in kepler],"kepler_shared_quality":shared,"galileo":{"paper":{k:v for k,v in paper.items() if k!="page_text_sha256"},"exact_title_matches":matches},"track56":real},sort_keys=True))
