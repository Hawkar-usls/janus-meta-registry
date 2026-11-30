"""MEDUSA R1: synthetic landmark identifiability, not real-video recognition."""
import hashlib,json,pathlib,gzip,math
import numpy as np
R=pathlib.Path(__file__).resolve().parents[2]
O=R/"registry/uap/medusa";P=O/"MEDUSA-R1-MORPHOLOGICAL-IDENTIFIABILITY-CONTRACT-2026-12-01.json"
p=json.loads(P.read_text());cfg=p["exam"]
def enc(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def sha(b):return hashlib.sha256(b).hexdigest()
def serial(x):
    return [[[float(v) if np.isfinite(v) else None for v in pt] for pt in frame] for frame in x]
def generate(rng,family):
    n=cfg["frames"];core=np.array([[-.45,-.3],[.45,-.3],[.4,.3],[-.4,.3]])
    append=np.column_stack((np.linspace(-.6,.6,6),np.linspace(.95,1.3,6)))
    ref=np.vstack((core,append));z=rng.uniform(-.7,.7,10);z[:4]=0
    frames=[]
    for t in range(n):
        phase=2*np.pi*t/(n-1);v=ref.copy()
        if family=="DEFORMING_APPENDAGES":
            v[4:,0]+=.20*np.sin(phase+np.arange(6)*.75);v[4:,1]+=.13*np.cos(2*phase+np.arange(6)*.8)
        if family=="NON_SIMILARITY_CORE":
            v[:,0]+=.55*np.sin(phase)*v[:,1]
        if family=="PROJECTION_ALIAS_PAIR":
            angle=.65*np.sin(phase)
            v[:,0]=ref[:,0]*np.cos(angle)+z*np.sin(angle)
        theta=rng.uniform(-.6,.6);scale=rng.uniform(.7,1.4)
        M=np.array([[np.cos(theta),-np.sin(theta)],[np.sin(theta),np.cos(theta)]])
        v=scale*v@M+rng.uniform(-1,1,2)+rng.normal(0,cfg["noise_sigma"],v.shape)
        if family=="MISSING_CORE":v[:2]=np.nan
        if family=="MISSING_APPENDAGES":v[4:7]=np.nan
        frames.append(v)
    return serial(np.array(frames))
def classify(observations):
    x=np.array(observations,dtype=float);ref=x[0];res=[];coreerr=[];reason={}
    def miss(k):reason[k]=reason.get(k,0)+1
    for v in x:
        c=np.isfinite(ref[:4]).all(1)&np.isfinite(v[:4]).all(1)
        a=np.isfinite(ref[4:]).all(1)&np.isfinite(v[4:]).all(1)
        if c.sum()<cfg["min_core"]:miss("CORE_SUPPORT");continue
        if a.sum()<cfg["min_appendages"]:miss("APPENDAGE_SUPPORT");continue
        u=v[:4][c];w=ref[:4][c];um=u.mean(0);wm=w.mean(0);uc=u-um;wc=w-wm
        if np.linalg.matrix_rank(uc)<2:miss("CORE_RANK");continue
        U,S,Vt=np.linalg.svd(uc.T@wc);D=np.eye(2);D[-1,-1]=np.sign(np.linalg.det(U@Vt))
        rot=U@D@Vt;scale=np.sum(S*np.diag(D))/np.sum(uc**2)
        norm=np.sqrt(np.mean(np.sum(wc**2,axis=1)))
        if scale<=0 or norm<=0:miss("DEGENERATE");continue
        mapped=(v-um)@rot*scale+wm
        ce=float(np.sqrt(np.mean(np.sum((mapped[:4][c]-w)**2,axis=1)))/norm)
        coreerr.append(ce)
        if ce>cfg["core_fit_rms_max"]:miss("CAMERA_MODEL_MISMATCH");continue
        res.append(float(np.sqrt(np.mean(np.sum((mapped[4:][a]-ref[4:][a])**2,axis=1)))/norm))
    metric=float(np.quantile(res,.75)) if res else None
    label="UNOBSERVABLE" if len(res)<cfg["min_valid_frames"] else ("PROJECTED_SHAPE_CHANGE" if metric>cfg["threshold"] else "SIMILARITY_COMPATIBLE")
    return {"label":label,"valid_frames":len(res),"q75_normalized_appendage_residual":metric,"max_core_residual":max(coreerr) if coreerr else None,"refusals":reason,"physical_cause":"NOT_IDENTIFIED","physical_admission":False}
records=[];obs=[];pairs=[]
for seed in cfg["seeds"]:
    rng=np.random.default_rng(seed)
    for family in cfg["families"]:
        for i in range(cfg["per_family_per_seed"]):
            data=generate(rng,family);h=sha(enc(data));rid=f"{seed}:{family}:{i}"
            result=classify(data);obs.append({"id":rid,"observations":data,"sha256":h})
            records.append({"id":rid,"family":family,"observations_sha256":h,"result":result})
            if family=="PROJECTION_ALIAS_PAIR":
                # Exactly the same apparent landmarks can be assigned either
                # a rigid 3-D projected cause or a deforming 2-D latent cause.
                twin=json.loads(enc(data));alt=classify(twin);tid=rid+":twin"
                obs.append({"id":tid,"observations":twin,"sha256":sha(enc(twin))})
                records.append({"id":tid,"family":"PROJECTION_ALIAS_TWIN","observations_sha256":sha(enc(twin)),"result":alt})
                pairs.append({"ids":[rid,tid],"latent_hypotheses":["RIGID_3D_VIEW_CHANGE","DEFORMING_2D_MODEL"],"equal_observations":h==sha(enc(twin)),"equal_decisions":result==alt,"physical_admission":False})
expected={"RIGID_SIMILARITY":"SIMILARITY_COMPATIBLE","DEFORMING_APPENDAGES":"PROJECTED_SHAPE_CHANGE","MISSING_CORE":"UNOBSERVABLE","MISSING_APPENDAGES":"UNOBSERVABLE","NON_SIMILARITY_CORE":"UNOBSERVABLE"}
summary={}
for fam,want in expected.items():
    rr=[r for r in records if r["family"]==fam];summary[fam]={"correct":sum(r["result"]["label"]==want for r in rr),"total":len(rr),"expected":want}
raw=b"".join(enc(r)+b"\n" for r in obs);archive=O/"r1-observations.jsonl.gz";archive.write_bytes(gzip.compress(raw,mtime=0))
replayed=[json.loads(l) for l in gzip.decompress(archive.read_bytes()).splitlines()]
hash_pass=all(sha(enc(r["observations"]))==r["sha256"] for r in replayed) and len(replayed)==len(records)
gates={**{k:v["correct"]==v["total"] for k,v in summary.items()},"alias_pairs":all(r["equal_observations"] and r["equal_decisions"] for r in pairs),"archive":hash_pass,"no_physical_admission":all(not r["result"]["physical_admission"] for r in records)}
out={"schema":"janus.medusa.r1.result.v1","status":"SYNTHETIC_MORPHOLOGY_PASS__REAL_VIDEO_HOLD" if all(gates.values()) else "SYNTHETIC_MORPHOLOGY_PARTIAL__REAL_VIDEO_HOLD","contract_sha256":sha(P.read_bytes()),"cases":len(records),"summary":summary,"alias_pairs":len(pairs),"gates":gates,"archive":{"raw_sha256":sha(raw),"gzip_sha256":sha(archive.read_bytes()),"rows":len(replayed)},"decisions":records,"pair_audit":pairs,"real_video_tested":False,"native_organ_integration":False,"physical_admission":False,"live_cortex_write":False}
(O/"r1-result.json").write_text(json.dumps(out,indent=2,allow_nan=False)+"\n")
print(json.dumps({k:v for k,v in out.items() if k not in ("decisions","pair_audit")},allow_nan=False),flush=True)
if not all(gates.values()):raise SystemExit(1)
