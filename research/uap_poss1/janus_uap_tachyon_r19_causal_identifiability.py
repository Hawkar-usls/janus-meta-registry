import ast,collections,csv,datetime as dt,hashlib,io,itertools,json,math,pathlib,re,subprocess,tempfile,time,urllib.parse,urllib.request,importlib.util,sys
import numpy as np,sympy as sp,h5py
from scipy import signal
from sklearn.ensemble import RandomForestClassifier
from sklearn.neighbors import NearestCentroid
from sklearn.metrics import confusion_matrix
from astropy.io import fits
R=pathlib.Path.cwd();U=R/"registry/uap"
P=U/"JANUS-UAP-TACHYON-R1.9-CAUSAL-IDENTIFIABILITY-CONTRACT-2026-11-28-v1.0.json";O=U/"JANUS-UAP-TACHYON-R1.9-CAUSAL-IDENTIFIABILITY-RESULT-2026-11-28-v1.0.json";p=json.loads(P.read_text())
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
X,y,_=data(range(3),200,1909);C,cy,_=data(range(3),60,1910);T,ty,tf=data(range(3,5),150,1911)
m=RandomForestClassifier(n_estimators=128,max_depth=12,min_samples_leaf=3,random_state=1909,n_jobs=1,class_weight="balanced").fit(X,y);base=NearestCentroid().fit(X,y)
cp=m.predict_proba(C);wrong=cp.max(1)[cp.argmax(1)!=cy];threshold=max(.7,float(np.quantile(wrong,.95)) if len(wrong) else .7)
pr=m.predict_proba(T);pred=pr.argmax(1);accept=(pr.max(1)>=threshold)&(pred!=3)
# Mixed is a separate label; accepted physical morphology excludes MIXED.
metrics={"train":len(y),"calibration":len(cy),"heldout":len(ty),"heldout_families":[3,4],"threshold":threshold,"macro_accuracy":float(np.mean([np.mean(pred[ty==k]==k) for k in range(4)])),"accuracy":float(np.mean(pred==ty)),"confusion":confusion_matrix(ty,pred,labels=range(4)).tolist(),"accepted":int(accept.sum()),"accepted_accuracy":float(np.mean(pred[accept]==ty[accept])) if accept.any() else 0.,"coverage":float(accept.mean()),"mixed_false_accept":int(np.sum(accept&(ty==3))),"mixed_total":int(np.sum(ty==3)),"nearest_centroid_accuracy":float(np.mean(base.predict(T)==ty)),"majority_accuracy":.25,"class_accuracy":{labels[k]:float(np.mean(pred[ty==k]==k)) for k in range(4)},"family_accuracy":{str(k):float(np.mean(pred[tf==k]==ty[tf==k])) for k in (3,4)}}
# Serialize exact fitted tree structure for audit/reuse, not production deployment.
forest={"feature_count":X.shape[1],"classes":labels,"threshold":threshold,"trees":[{"children_left":e.tree_.children_left.tolist(),"children_right":e.tree_.children_right.tolist(),"feature":e.tree_.feature.tolist(),"threshold":e.tree_.threshold.tolist(),"value":e.tree_.value.tolist()} for e in m.estimators_]}
def classify(y):
    q=m.predict_proba([feat(y)])[0];i=int(np.argmax(q));return {"class":labels[i],"confidence":float(q[i]),"decision":labels[i] if q[i]>=threshold and i!=3 else "ABSTAIN"}
real=[];kepler=[];gw={};discovery=[]
with tempfile.TemporaryDirectory() as td:
    d=pathlib.Path(td);file=d/"asset"
    for k in p["sources"]["kepler"]["ids"]:
        url=p["sources"]["kepler"]["root"]+k[:4]+"/"+k+"/";q=get(url,file,2000000);row={"id":k,"directory_receipt":q,"files":[]}
        if q["status"]=="ACQUIRED":
            names=sorted(set(re.findall(r"kplr"+k+r"-\d+_llc\.fits",file.read_text(errors="replace"))))[:2]
            for name in names:
                r=get(url+name,file,lim["max_file_bytes"]);v={"file":name,"receipt":r,"status":"HOLD"}
                try:
                    assert r["status"]=="ACQUIRED"
                    with fits.open(file,memmap=False) as h:
                        assert int(h[0].header["KEPLERID"])==int(k);tab=h[1].data
                        ts=np.asarray(tab["TIME"],float);sap=np.asarray(tab["SAP_FLUX"],float);pdc=np.asarray(tab["PDCSAP_FLUX"],float);qual=np.asarray(tab["SAP_QUALITY"]);good=np.isfinite(ts)&np.isfinite(sap)&np.isfinite(pdc);win=[]
                        for st in range(0,len(ts)-N+1,N):
                            sl=slice(st,st+N)
                            if not good[sl].all():continue
                            dd=np.diff(ts[sl]);cad=np.median(dd)
                            if cad<=0 or np.max(abs(dd-cad))>.03*cad:continue
                            win.append({"start":st,"quality_nonzero":int(np.count_nonzero(qual[sl])),"SAP":classify(sap[sl]),"PDC":classify(pdc[sl])})
                        v.update(status="REAL_PHOTOMETRY_DIAGNOSTIC",rows=len(ts),valid_rows=int(good.sum()),quality_nonzero=int(np.count_nonzero(qual)),windows=win)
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
                det="H1" if name.startswith("H-") else "L1";arrays[det]=a;v.update(status="GPS_GRID_VERIFIED",gps_start=gps,duration=duration,sample_rate=1/dx,quality_keys=list(h["quality"].keys()) if "quality" in h else [],strain_sha256=sha(a.tobytes()))
        except Exception as e:v["error"]=repr(e)[:240]
        receipts.append(v);file.unlink(missing_ok=True)
    gw={"receipts":receipts,"paired_gps_grid":len(arrays)==2,"role":"ordinary astrophysical control, not UAP, GPS metadata not independent clock calibration"}
    if len(arrays)==2:
        sos=signal.butter(4,[35,250],fs=4096,btype="bandpass",output="sos");ar={k:signal.sosfiltfilt(sos,a) for k,a in arrays.items()};windows=[]
        for name,start in [("EVENT",15.20),("OFF_1",5.),("OFF_2",10.),("OFF_3",20.),("OFF_4",25.)]:
            lo=round(start*4096);hi=lo+round(.35*4096);xx=ar["H1"][lo:hi];yy=ar["L1"][lo:hi];xx=xx-xx.mean();yy=yy-yy.mean();corr=signal.correlate(xx,yy,mode="full")/max(np.linalg.norm(xx)*np.linalg.norm(yy),1e-30);lags=signal.correlation_lags(len(xx),len(yy));ok=np.where(abs(lags)<=40)[0];i=ok[np.argmax(abs(corr[ok]))];windows.append({"id":name,"lag_ms":float(lags[i]/4096*1000),"correlation":float(corr[i])})
        gw["correlation_diagnostics"]=windows
    for kind,url in [("CROSSREF",p["sources"]["galileo"]["metadata_api"]),("ZENODO",p["sources"]["galileo"]["zenodo_api"])]:
        q=get(url,file,4000000);v={"provider":kind,"receipt":q,"records":[]}
        try:
            assert q["status"]=="ACQUIRED";j=json.loads(file.read_text());items=j["message"]["items"] if kind=="CROSSREF" else j["hits"]["hits"]
            for x in items:
                if kind=="CROSSREF":v["records"].append({"title":(x.get("title") or [""])[0],"doi":x.get("DOI"),"url":x.get("URL")})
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
# Construct distinct forward causes reproducing identical measured profile.
y0=np.array(prior["track56"]["lanes"]["3"]["moving"]["profile"],float);obs=(y0-y0.min()+1)/(y0.max()-y0.min()+2)
histories={"INTRINSIC":{"emission":obs.tolist(),"transmission":np.ones(len(obs)).tolist(),"gain":np.ones(len(obs)).tolist()},"TRANSMISSION":{"emission":np.ones(len(obs)).tolist(),"transmission":obs.tolist(),"gain":np.ones(len(obs)).tolist()},"INSTRUMENT_GAIN":{"emission":np.ones(len(obs)).tolist(),"transmission":np.ones(len(obs)).tolist(),"gain":obs.tolist()}}
for k,v in histories.items():
    recon=np.array(v["emission"])*v["transmission"]*v["gain"];v["forward_error"]=float(np.max(abs(recon-obs)));v["source_model"]="normalized toy intensity product, not calibrated physical fit"
axes=json.loads((R/"data/JANUS-DEEP-ANALYSIS-5D-SPIRAL-ORIGIN-PRIME-ORACLE-PROTOCOL-2026-08-21-v2.1.json").read_text())["five_dimensions"]
state={"observed_sha":dig(obs.tolist()),"histories":sorted(histories),"steps":[]};chain=[]
for axis,value in zip(reversed(list(axes)),[dig(prior["track56"]["receipt"]),dig(sorted(histories)),dig({"model":"intensity_product"}),dig({k:v["forward_error"] for k,v in histories.items()}),dig(obs[::-1].tolist())]):
    old=dig(state);state={**state,"steps":state["steps"]+[value]};chain.append({"axis":axis,"direction":axes[axis][1],"prev":old,"next":dig(state)})
causal={"histories":histories,"reverse_5D":chain,"roundtrip":dig(obs[::-1][::-1].tolist())==dig(obs.tolist()),"all_same_observable":all(v["forward_error"]<1e-12 for v in histories.values()),"identity_inferred":False}
spec=importlib.util.spec_from_file_location("eye",R/"EYE/r4_1/eye_r4_1_minimum_witness_set_solver.py");eye=importlib.util.module_from_spec(spec);sys.modules["eye"]=eye;spec.loader.exec_module(eye)
classes=list(histories);pairs=list(itertools.combinations(classes,2))
model={"id":"R19_NONIDENTIFIABILITY","cause_classes":classes,"already_acquired":["PROFILE"],"requirements":{"required_independent_separators_per_pair":1,"unknown_independence_conflicts":True},"tests":[{"id":"PROFILE","available":True,"distinguishes":[],"failure_domains":["same_camera"]},{"id":"INDEPENDENT_GAIN_CALIBRATION","available":False,"distinguishes":[list(p) for p in pairs if "INSTRUMENT_GAIN" in p],"failure_domains":["gain_calibration"]},{"id":"INDEPENDENT_TRANSMISSION_MEASUREMENT","available":False,"distinguishes":[list(p) for p in pairs if "TRANSMISSION" in p],"failure_domains":["transmission_calibration"]}]}
def solve(m):
    a,b,r,c=eye.parse(m);s=eye.search(a,b,r,c);return eye.outputs(pathlib.Path("R19_model.json"),m,a,b,r,c,s)["solver_receipt.json"]
current=solve(model);future=json.loads(json.dumps(model))
for q in future["tests"]:q["available"]=True
causal["eye"]={"current":current,"counterfactual":solve(future),"native_calls":2,"model":model,"authority":"conditional declared rival model only"}
# Independent new known-answer cases, exact prior calculator implementation.
env={"sp":sp,"itertools":itertools};helpers("research/uap_poss1/janus_uap_tachyon_r18h_adversarial_physical_exam.py",{"inv"},env)
t0,x,y,z,H,theta,phi=sp.symbols("t x y z H theta phi",real=True);a=sp.Rational(2,5);cases=[("RINDLER",(t0,x),sp.diag(-x*x,1),0,0),("UNIT_SPHERE",(theta,phi),sp.diag(1,sp.sin(theta)**2),2,4),("SHEARED_SPHERE",(theta,phi),sp.Matrix([[1+a*a*sp.sin(theta)**2,a*sp.sin(theta)**2],[a*sp.sin(theta)**2,sp.sin(theta)**2]]),2,4),("DE_SITTER_FLAT_4D",(t0,x,y,z),sp.diag(-1,*([sp.exp(2*H*t0)]*3)),12*H**2,24*H**4)]
geo=[]
for name,coords,G,er,ek in cases:
    try:
        sr,sk,sy,rs=env["inv"](coords,G);geo.append({"id":name,"R":str(sr),"K":str(sk),"expected_R":str(er),"expected_K":str(ek),"pass":bool(sp.simplify(sr-er)==0 and sp.simplify(sk-ek)==0 and sy and rs)})
    except Exception as e:geo.append({"id":name,"pass":False,"error":repr(e)[:200]})
invalid=[]
for G in (sp.zeros(2),sp.Matrix([[1,1],[0,1]])):
    try:env["inv"]((t0,x),G);invalid.append(False)
    except ValueError:invalid.append(True)
gates={"heldout_macro":metrics["macro_accuracy"]>=.75,"heldout_accepted_accuracy":metrics["accepted_accuracy"]>=.85,"heldout_coverage":metrics["coverage"]>=.50,"real_kepler_control":sum(v["status"]=="REAL_PHOTOMETRY_DIAGNOSTIC" for q in kepler for v in q["files"])>=2,"real_GWOSC_pair":gw["paired_gps_grid"],"galileo_catalog_discovery":any(q["records"] for q in discovery),"constructive_nonidentifiability":causal["all_same_observable"] and causal["roundtrip"],"native_EYE":bool(current["remaining_unresolved_pairs"]),"new_geometry_cases":all(x["pass"] for x in geo) and all(invalid),"native_RETINA_training":False,"paired_UAP_admission":False}
out={"schema":"janus.uap_tachyon.causal_identifiability.result.v1","status":"CAUSAL_IDENTIFIABILITY_DIAGNOSTICS__PHYSICAL_CAUSALITY_HOLD","source_commit":p["source_commit"],"protocol_sha256":sha(P.read_bytes()),"gates":gates,"experimental_retina_temporal_learner":{"metrics":metrics,"model_sha256":dig(forest),"forest":forest,"native_vision_calls":0,"production_training":False,"real_track56_predictions":real},"kepler":kepler,"GWOSC":gw,"galileo_discovery":discovery,"causal":causal,"geometry":{"cases":geo,"invalid_rejected":invalid,"integration_authorized":False},"admitted_paired_UAP":0,"production_changed":False}
O.write_text(json.dumps(out,ensure_ascii=False,allow_nan=False,separators=(",",":"))+"\n")
print(json.dumps({"status":out["status"],"gates":gates,"metrics":metrics,"kepler":[{"id":q["id"],"directory_status":q["directory_receipt"]["status"],"files":[{"file":v["file"],"status":v["status"],"rows":v.get("rows"),"windows":len(v.get("windows",[])),"error":v.get("error")} for v in q["files"]]} for q in kepler],"GWOSC":gw,"galileo_discovery":discovery,"track56":real,"causal":{"errors":{k:v["forward_error"] for k,v in histories.items()},"eye":causal["eye"],"roundtrip":causal["roundtrip"]},"geometry":out["geometry"]},sort_keys=True))
