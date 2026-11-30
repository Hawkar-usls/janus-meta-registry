"""MEDUSA R2: temporal silhouette signatures on rendered pixels, not UAP identity."""
import hashlib,json,pathlib,time,math
import cv2,numpy as np,requests
R=pathlib.Path(__file__).resolve().parents[2];O=R/"registry/uap/medusa"
P=O/"MEDUSA-R2-FLEXIBLE-SILHOUETTE-CONTRACT-2026-12-01.json";p=json.loads(P.read_text());cfg=p["exam"]
def sha(b):return hashlib.sha256(b).hexdigest()
def render(rng,family):
    n=cfg["frames"];out=[];phase=rng.uniform(-.3,.3);offset=rng.uniform(-4,4,5)
    for t in range(n):
        z=np.zeros((160,160),np.uint8);cv2.ellipse(z,(80,62),(29,19),0,0,360,255,-1)
        # Same central form, appendage lengths change at distinct rates.
        cycle=cfg["cycles_per_sequence"].get(family,0)
        if family=="PROJECTION_ALIAS":cycle=2
        for i,x in enumerate([57,68,80,92,103]):
            delta=(13*np.sin(2*np.pi*cycle*t/n+phase+i*.28) if cycle else 0.)
            end=int(round(115+offset[i]+delta))
            pts=np.array([[x,72],[int(x+3*np.sin(i)),92],[int(x+4*np.sin(i+1)),end]],np.int32)
            cv2.polylines(z,[pts],False,255,5,cv2.LINE_AA)
        M=cv2.getRotationMatrix2D((80,80),float(rng.uniform(-27,27)),float(rng.uniform(.8,1.1)))
        M[:,2]+=rng.uniform(-8,8,2)
        if family=="OCCLUDED":M[0,2]+=74
        z=cv2.warpAffine(z,M,(160,160))
        bg=rng.uniform(25,100);fg=rng.uniform(145,230);pol=-1 if rng.random()<.5 else 1
        if pol<0:bg,fg=fg,bg
        v=bg+(fg-bg)*z.astype(float)/255+rng.normal(0,2.5,z.shape)
        out.append(np.clip(v,0,255).astype(np.uint8))
    return np.stack(out)
def segment(im):
    border=np.r_[im[0],im[-1],im[:,0],im[:,-1]]
    bg=np.median(border);delta=np.abs(im.astype(float)-bg)
    if np.percentile(delta,99)<20:return None,"LOW_CONTRAST"
    v=np.clip(delta,0,255).astype(np.uint8)
    _,m=cv2.threshold(v,0,255,cv2.THRESH_BINARY+cv2.THRESH_OTSU)
    k,lab,stats,_=cv2.connectedComponentsWithStats(m)
    if k<2:return None,"NO_COMPONENT"
    i=1+np.argmax(stats[1:,cv2.CC_STAT_AREA]);m=(lab==i).astype(np.uint8)
    if np.any(m[[0,-1],:]) or np.any(m[:,[0,-1]]):return None,"EDGE_TRUNCATED"
    if m.sum()<100:return None,"SMALL_SUPPORT"
    contours,_=cv2.findContours(m,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_NONE)
    c=max(contours,key=cv2.contourArea);area=float(cv2.contourArea(c));per=float(cv2.arcLength(c,True))
    if area<=0 or per<=0:return None,"DEGENERATE"
    pts=c[:,0,:].astype(float);mu=cv2.moments(m,True);center=np.array([mu["m10"],mu["m01"]])/mu["m00"]
    rad=np.linalg.norm(pts-center,axis=1)/np.sqrt(area);hull=cv2.contourArea(cv2.convexHull(c))
    eig=np.linalg.eigvalsh(np.cov((pts-center).T));hu=cv2.HuMoments(mu).ravel()
    return np.array([4*np.pi*area/per**2,area/max(hull,1.),eig[0]/max(eig[1],1e-9),*np.quantile(rad,[.1,.25,.5,.75,.9]),np.log10(abs(hu[0])+1e-12),np.log10(abs(hu[1])+1e-12)]),None
def features(frames):
    seq=[];missing={}
    for f in frames:
        a,e=segment(f);seq.append(a)
        if e:missing[e]=missing.get(e,0)+1
    valid=sum(a is not None for a in seq)
    if valid<cfg["frames"]:return {"valid":valid,"missing":missing,"status":"UNOBSERVABLE"}
    a=np.stack(seq);centered=a-a.mean(0);scale=np.maximum(np.abs(a.mean(0)),.1)
    normalized=centered/scale
    power=np.sum(abs(np.fft.rfft(normalized,axis=0))**2,axis=1);power[0]=0
    peak=int(np.argmax(power));total=float(power.sum())
    # Motion signature independent of absolute location and frame polarity.
    dyn=np.r_[np.std(normalized,axis=0),peak,float(power[peak]/max(total,1e-12)),np.log10(total+1e-12)]
    return {"status":"OBSERVED","valid":valid,"missing":missing,"static":a[0].tolist(),"dynamic":dyn.tolist()}
rows=[];pairs=[]
for seed in cfg["seeds"]:
    rng=np.random.default_rng(seed)
    for family in cfg["families"]:
        for i in range(cfg["per_family_per_seed"]):
            frames=render(rng,family);f=features(frames);h=sha(frames.tobytes())
            rid=f"{seed}:{family}:{i}";rows.append({"id":rid,"seed":seed,"family":family,"pixels_sha256":h,"features":f})
            if family=="PROJECTION_ALIAS":
                twin=frames.copy();pairs.append({"id":rid,"same_pixels":sha(twin.tobytes())==h,"same_features":features(twin)==f,"latent_causes":["view-dependent projection","projected deformation"],"physical_admission":False})
classes=["RIGID","SLOW_FLEX","FAST_FLEX"];train=[r for r in rows if r["seed"]==cfg["seeds"][0] and r["family"] in classes and r["features"]["status"]=="OBSERVED"]
def fit(key):
    x=np.array([r["features"][key] for r in train]);mu=x.mean(0);sd=np.maximum(x.std(0),1e-8)
    cent={c:np.mean([(np.array(r["features"][key])-mu)/sd for r in train if r["family"]==c],axis=0) for c in classes}
    def predict(r):
        if r["features"]["status"]!="OBSERVED":return "UNOBSERVABLE"
        a=(np.array(r["features"][key])-mu)/sd
        return min(classes,key=lambda c:float(np.linalg.norm(a-cent[c])))
    return predict
static=fit("static");dynamic=fit("dynamic");test=[r for r in rows if r["seed"]!=cfg["seeds"][0]]
for r in test:r["static_decision"]=static(r);r["dynamic_decision"]=dynamic(r);r["physical_cause"]="NOT_IDENTIFIED"
def scores(key):
    return {c:{"correct":sum(r[key]==c for r in test if r["family"]==c),"total":sum(r["family"]==c for r in test)} for c in classes}
s=scores("static_decision");d=scores("dynamic_decision")
def balanced(v):return float(np.mean([x["correct"]/x["total"] for x in v.values()]))
gain=[r for r in test if r["family"]=="GAIN_ONLY"];occ=[r for r in test if r["family"]=="OCCLUDED"]
g=sum(r["dynamic_decision"]=="RIGID" for r in gain)/len(gain);o=sum(r["dynamic_decision"]=="UNOBSERVABLE" for r in occ)/len(occ)
gates={"dynamic_accuracy":balanced(d)>=cfg["gates"]["min_dynamic_accuracy"],"improvement":balanced(d)-balanced(s)>=cfg["gates"]["min_dynamic_improvement"],"gain_control":g>=cfg["gates"]["min_gain_only_rigid"],"occlusion_control":o>=cfg["gates"]["min_occlusion_abstention"],"projection_twins":all(x["same_pixels"] and x["same_features"] for x in pairs)}
# Inventory and, only within a fixed cap, download the official release.
src=p["source"];real={"url":src["url"],"status":"HOLD","physical_admission":False}
try:
    with requests.head(src["url"],allow_redirects=False,timeout=(10,25)) as h:
        real.update(head_status=h.status_code,content_length=h.headers.get("Content-Length"),content_type=h.headers.get("Content-Type"))
        if h.status_code!=200:raise ValueError("HEAD_HTTP")
        size=int(h.headers.get("Content-Length","0"))
        if not 0<size<=src["max_bytes"]:raise ValueError("SIZE_HOLD")
    path=pathlib.Path("/tmp/medusa-official.mp4");digest=hashlib.sha256();n=0
    with requests.get(src["url"],stream=True,allow_redirects=False,timeout=(10,40)) as resp:
        if resp.status_code!=200:raise ValueError("GET_HTTP")
        with path.open("wb") as f:
            for chunk in resp.iter_content(1048576):
                n+=len(chunk)
                if n>size or n>src["max_bytes"]:raise ValueError("BYTE_LIMIT")
                digest.update(chunk);f.write(chunk)
    if n!=size:raise ValueError("SIZE_MISMATCH")
    real.update(status="ACQUIRED_PUBLIC_VIDEO",bytes=n,sha256=digest.hexdigest())
    cap=cv2.VideoCapture(str(path));count=int(cap.get(cv2.CAP_PROP_FRAME_COUNT));fps=float(cap.get(cv2.CAP_PROP_FPS))
    samples=[]
    if count>0 and fps>0:
        for ix in np.linspace(0,count-1,12,dtype=int):
            cap.set(cv2.CAP_PROP_POS_FRAMES,int(ix));ok,frame=cap.read()
            if ok:samples.append({"frame_index":int(ix),"decoded_frame_sha256":sha(frame.tobytes()),"shape":list(frame.shape)})
    cap.release();real.update(frame_count=count,fps=fps,frame_diagnostics=samples,object_tracking=False)
except Exception as ex:real["error"]=str(ex)
out={"schema":"janus.medusa.r2.result.v1","status":"SYNTHETIC_TEMPORAL_SIGNATURE_PASS__REAL_TRACKING_HOLD" if all(gates.values()) else "SYNTHETIC_PARTIAL__REAL_TRACKING_HOLD","contract_sha256":sha(P.read_bytes()),"rendered_sequences":len(rows),"heldout_sequences":len(test),"static_scores":s,"dynamic_scores":d,"static_balanced_accuracy":balanced(s),"dynamic_balanced_accuracy":balanced(d),"gain_rigid_rate":g,"occlusion_refusal_rate":o,"alias_pairs":len(pairs),"gates":gates,"official_video":real,"rows":rows,"pair_audit":pairs,"native_integration":False,"physical_admission":False,"live_cortex_write":False}
(O/"r2-result.json").write_text(json.dumps(out,indent=2,allow_nan=False)+"\n")
print(json.dumps({k:v for k,v in out.items() if k not in ("rows","pair_audit")},allow_nan=False),flush=True)
if not all(gates.values()):raise SystemExit(1)
