import ast,collections,csv,datetime as dt,hashlib,io,itertools,json,math,pathlib,re,subprocess,tempfile,time,urllib.parse,urllib.request,importlib.util,sys
import cv2,numpy as np,sympy as sp
R=pathlib.Path.cwd();U=R/"registry/uap"
P=U/"JANUS-UAP-TACHYON-R1.8H-ADVERSARIAL-PHYSICAL-EXAM-CONTRACT-2026-11-28-v1.0.json";O=U/"JANUS-UAP-TACHYON-R1.8H-ADVERSARIAL-PHYSICAL-EXAM-RESULT-2026-11-28-v1.0.json"
p=json.loads(P.read_text());lim={"max_file_bytes":100663296,"timeout_s":35,"transfer_deadline_s":150}
def sha(b):return hashlib.sha256(b).hexdigest()
def dig(x):return sha(json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode())
def now():return dt.datetime.now(dt.timezone.utc).isoformat()
def read(path):return json.loads((R/path).read_text())
def quant(v):return {"min":float(np.min(v)),"median":float(np.median(v)),"max":float(np.max(v))} if len(v) else {}
for path,h in p["pins"].items():assert subprocess.check_output(["git","hash-object",path],text=True).strip()==h,(path,h)
a=read("registry/uap/JANUS-UAP-TACHYON-R1.8A-PRIMARY-EVIDENCE-ACQUISITION-RESULT-2026-11-28-v1.0.json");b=read("registry/uap/JANUS-UAP-TACHYON-R1.8B-INSTRUMENTAL-EVIDENCE-RECONSTRUCTION-RESULT-2026-11-28-v1.0.json");f=read("registry/uap/JANUS-UAP-TACHYON-R1.8F-GEOMETRIC-EVIDENCE-SYNTHESIS-RESULT-2026-11-28-v1.0.json")
by={x["id"]:x for x in b["targets"]};meta={x["id"]:x["metadata"] for x in a["targets"]}
def helpers(path,names):
    ns=ast.parse((R/path).read_text());exec(compile(ast.Module(body=[n for n in ns.body if isinstance(n,ast.FunctionDef) and n.name in names],type_ignores=[]),"<pinned helpers>","exec"),globals())
helpers("research/uap_poss1/janus_uap_tachyon_r18a_primary_evidence.py",{"safeurl","download","get","magic"})
helpers("research/uap_poss1/janus_uap_tachyon_r18c_anomalous_track_forensics.py",{"checked_asset","decode","aperture","score"})
g={"np":np,"p":read("registry/uap/JANUS-UAP-TACHYON-R1.4-TEMPORAL-ARROW-CONTRACT-2026-11-28-v1.0.json"),"banks":{}}
ns=ast.parse((R/"research/uap_poss1/janus_uap_tachyon_r14_temporal_arrow.py").read_text());exec(compile(ast.Module(body=[n for n in ns.body if isinstance(n,ast.FunctionDef) and n.name in {"makebank","fits","score"}],type_ignores=[]),"<pinned R14>","exec"),g);cv2.setNumThreads(1)
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,R/path);m=importlib.util.module_from_spec(spec);sys.modules[name]=m;spec.loader.exec_module(m);return m
ret=load("native_topa_retina","research/uap_poss1/pinned_topa_retina_video.py")
eye=load("native_eye","EYE/r4_1/eye_r4_1_minimum_witness_set_solver.py")
prior=read("registry/uap/JANUS-UAP-TACHYON-R1.8G-PHYSICAL-DISCRIMINATION-RESULT-2026-11-28-v1.0.json")
points=prior["track56"]["points"];assert len(points)==329 and dig(points)==p["track_sha256"]==prior["track56"]["manifest_sha256"]
def finite(v):
    try:x=float(v);return x if math.isfinite(x) else None
    except (ValueError,TypeError):return None
def spec(t,y,lo=.1,degree=1):
    t=np.asarray(t,float);y=np.asarray(y,float);n=len(y)
    if n<32 or n!=len(t) or not np.isfinite(t).all() or not np.isfinite(y).all():return {"status":"HOLD_MISSING_OR_SHORT"}
    dd=np.diff(t);d=float(np.median(dd))
    if d<=0 or np.any(dd<=0) or np.max(abs(dd-d))>.01*d:return {"status":"HOLD_CADENCE"}
    x=np.linspace(-1,1,n);z=y-np.polyval(np.polyfit(x,y,degree),x);res=float(np.std(z))
    if res<1e-10:return {"status":"HOLD_CONSTANT_OR_TREND"}
    fr=np.fft.rfftfreq(n,d);pw=abs(np.fft.rfft(z*np.hanning(n)))**2;ix=np.flatnonzero((fr>=lo)&(fr<=min(15,.5/d)))
    if not len(ix) or pw[ix].sum()<=0:return {"status":"HOLD_BAND"}
    i=ix[np.argmax(pw[ix])];cy=float(fr[i]*(t[-1]-t[0]))
    return {"status":"DESCRIPTIVE","peak_hz":float(fr[i]),"resolution_hz":1/(n*d),"cycles":cy,"at_least_3_cycles":cy>=3,"first_eligible_bin":bool(i==ix[0]),"power_fraction":float(pw[i]/pw[ix].sum()),"n":n,"detrend_degree":degree,"lower_hz":lo}
tt=np.arange(329)/29.97;pos=spec(tt,np.sin(2*np.pi*.4*tt));neg=spec(tt,2*tt+5)
controls={"sine_0_4Hz":{"result":pos,"pass":abs(pos.get("peak_hz",0)-.4)<=pos.get("resolution_hz",0)},"linear_trend":{"result":neg,"pass":neg["status"]=="HOLD_CONSTANT_OR_TREND"}}
def pinned(key,path):
    old=next(x for x in a["zenodo"] if x["key"]==key);q=get(old["receipt"]["requested_url"],path,lim["max_file_bytes"]);q["integrity"]=q.get("sha256")==old["receipt"].get("sha256") and q.get("bytes")==old["expected_bytes"] and "md5:"+str(q.get("md5"))==old["expected_md5"];return q
def runs(points):
    out=[];chunk=[]
    for v in sorted(points,key=lambda x:x["frame"]):
        if chunk and v["frame"]!=chunk[-1]["frame"]+1:out.append(chunk);chunk=[]
        chunk.append(v)
    if chunk:out.append(chunk)
    return out
def take(im,x,y,pol=1):return aperture(im,x,y,3,pol)
def block(frames,pts,seq,pol):
    ts=[pts[v["frame"]] for v in seq];center=np.median([[v["x"],v["y"]] for v in seq],axis=0);mv=[take(frames[v["frame"]],v["x"],v["y"],pol) for v in seq];fx=[take(frames[v["frame"]],*center,pol) for v in seq]
    return {"first":seq[0]["frame"],"last":seq[-1]["frame"],"duration_s":ts[-1]-ts[0],"moving":score(mv),"fixed_screen":score(fx),"moving_spectrum":spec(ts,mv),"fixed_spectrum":spec(ts,fx),"profile_sha256":dig([mv,fx])}
def track_exam(frames,pts,seq,pol,step):
    rows=[]
    for run in runs(seq):
        # Nonoverlapping native spans; decimation starts at fixed run boundary.
        need=128*step+1
        for j in range(0,len(run)-need+1,129*step):
            z=run[j:j+need:step];ts=np.array([pts[v["frame"]] for v in z]);dd=np.diff(ts);d=np.median(dd)
            if len(z)==129 and d>0 and np.max(abs(dd-d))<=.01*d:rows.append(block(frames,pts,z,pol))
    return rows
def tally(rows):
    return {lane:dict(collections.Counter(r[lane]["decision"] for r in rows)) for lane in ("moving","fixed_screen")}
videos=[];low=[];table_receipts=[];paper=[]
with tempfile.TemporaryDirectory() as td:
    d=pathlib.Path(td);tabs={}
    for key in ["pr135_tracks.csv","README.md","reproduce_analysis.py"]+[f"flyer{i}_paper_track.csv" for i in range(1,6)]:
        dest=d/"table";q=pinned(key,dest);table_receipts.append({"key":key,**q})
        if q["integrity"]:tabs[key]=dest.read_text(encoding="utf-8-sig")
        dest.unlink(missing_ok=True)
    targets=[{"id":"PR135","analysis":by["DOW-UAP-PR135"]["analysis"],"key":None}]+[{"id":f"Galileo_{i+1}","analysis":v["analysis"],"key":v["key"]} for i,v in enumerate(b["galileo"])]
    for u in targets:
        name=u["id"];z=u["analysis"];w,h=z["analysis_size"];n=z["frames"];asset=d/"asset.mp4";q=checked_asset("DOW-UAP-PR135",asset) if u["key"] is None else pinned(u["key"],asset);rec={"id":name,"receipt":q,"status":"HOLD","tracks":[],"grid_controls":[]}
        try:
            assert q["integrity"] and magic(asset,"video");raw=d/"raw";log=d/"log";pts,hs=decode(asset,raw,log,w,h,n);assert hs==z["decoded_gray_sha256"] and dig(pts)==z["pts_sha256"];dd=np.diff(pts);cad=float(np.median(dd));assert cad>0 and np.all(dd>0) and np.max(abs(dd-cad))<=.01*cad
            rec.update(frame_replay=True,n_frames=n,dt_s=cad);frames=np.memmap(raw,dtype=np.uint8,mode="r",shape=(n,h,w));step=1 if name=="PR135" else 2;assert abs(step*cad-1/30)<.001
            for t in z["tracks"]:
                assert dig(t["samples"])==t["samples_sha256"]
                seq=[{"frame":v["frame"],"x":v["x_norm"]*w,"y":v["y_norm"]*h} for v in t["samples"]];pol=t["samples"][0]["polarity"]
                rec["tracks"].append({"track":t["track_id"],"sample_count":len(seq),"matched_duration":track_exam(frames,pts,seq,pol,step),"native_cadence":track_exam(frames,pts,seq,pol,1),"identity_authenticated":False})
            # Fixed screen grid; a nonmoving aperture is not certified empty sky.
            for xx,yy in itertools.product((.25,.5,.75),repeat=2):
                seq=[{"frame":i,"x":xx*w,"y":yy*h} for i in range(n)]
                v=track_exam(frames,pts,seq,1,step)
                rec["grid_controls"].append({"x_norm":xx,"y_norm":yy,"windows":v})
            if name=="PR135":
                pol=next(t for t in z["tracks"] if t["track_id"]==56)["samples"][0]["polarity"];t=[pts[v["frame"]] for v in points];center=np.median([[v["x"],v["y"]] for v in points],axis=0)
                for radius in (2,3,5):
                    for lane in ("moving","fixed_screen"):
                        y=[aperture(frames[v["frame"]],v["x"],v["y"],radius,pol) if lane=="moving" else aperture(frames[v["frame"]],*center,radius,pol) for v in points]
                        low.append({"radius":radius,"lane":lane,"profile_sha256":dig(y),"spectra":[spec(t,y,lo,k) for lo in (.1,.2,.5,1.) for k in (0,1,2)]})
                rec["track56_separate_postselected"]=track_exam(frames,pts,points,pol,1)
                # Published A-F coordinate hypotheses, preserve blanks, no matching by outcome.
                if "pr135_tracks.csv" in tabs:
                    groups=collections.defaultdict(dict)
                    for row in csv.DictReader(io.StringIO(tabs["pr135_tracks.csv"])):
                        i=finite(row.get("frame"));x=finite(row.get("x"));y=finite(row.get("y"));t=finite(row.get("t_s"));k=row.get("letter")
                        if i is None or not i.is_integer() or not 1<=i<=n or x is None or y is None or t is None or abs(t-pts[int(i)-1])>.5*cad:continue
                        j=int(i)-1
                        if j in groups[k]:raise ValueError("DUPLICATE_PUBLISHED_FRAME")
                        groups[k][j]={"frame":j,"x":x*w/1280,"y":y*h/720}
                    for k,v in sorted(groups.items()):
                        seq=list(v.values());paper.append({"clip":name,"label":k,"n":len(seq),"geometry":"PRIOR_NATIVE_COORDINATE_HYPOTHESIS","windows":track_exam(frames,pts,seq,1,step),"identity_authenticated":False})
            else:
                i=int(name.split("_")[-1]);key=f"flyer{i}_paper_track.csv";rows=list(csv.DictReader(io.StringIO(tabs.get(key,""))));hdr=list(rows[0]) if rows else []
                # Only coordinate columns actually present. Frame offsets are separate hypotheses.
                fc=next((k for k in ("frame","f","frame_idx","frame_index") if k in hdr),None);xc=next((k for k in ("x","cx","x_px","centroid_x") if k in hdr),None);yc=next((k for k in ("y","cy","y_px","centroid_y") if k in hdr),None)
                zz={"clip":name,"headers":hdr,"rows":len(rows),"status":"HOLD_SCHEMA_OR_PROVENANCE","hypotheses":[]}
                if fc and xc and yc:
                    st=int(re.search(r"_f(\d+)-",u["key"]).group(1));probe=ret.ffprobe(asset);sv=next(x for x in probe["streams"] if x["codec_type"]=="video");sw,sh=sv["width"],sv["height"]
                    for off in (0,1,st,st+1):
                        seq=[];seen=set();invalid=0
                        for row in rows:
                            ff=finite(row.get(fc));x=finite(row.get(xc));y=finite(row.get(yc))
                            if ff is None or not ff.is_integer() or x is None or y is None:continue
                            j=int(ff)-off
                            if not 0<=j<n or not 0<=x<sw or not 0<=y<sh or j in seen:invalid+=1;continue
                            seen.add(j);seq.append({"frame":j,"x":x*w/sw,"y":y*h/sh})
                        # No source coordinate convention confirmed: diagnostic only, retain all hypotheses.
                        zz["hypotheses"].append({"offset":off,"native_size":[sw,sh],"valid":len(seq),"invalid":invalid,"matched_duration":track_exam(frames,pts,seq,1,step),"native_cadence":track_exam(frames,pts,seq,1,1),"geometry_authenticated":False})
                    zz["status"]="DIAGNOSTIC_HYPOTHESES_ONLY"
                paper.append(zz)
            rec["status"]="COMMON_PHOTOMETRY_EXECUTED";del frames;raw.unlink();log.unlink()
        except Exception as e:rec["error"]=repr(e)[:350]
        videos.append(rec);asset.unlink(missing_ok=True);print("R18H_VIDEO",name,rec["status"],flush=True)
def cohort(vs):
    t=[t for v in vs for t in v["tracks"]];mv=[q for t1 in t for q in t1["matched_duration"]];native=[q for t1 in t for q in t1["native_cadence"]];grid=[q for v in vs for g in v["grid_controls"] for q in g["windows"]]
    return {"clips":len(vs),"tracks":len(t),"matched_duration_windows":len(mv),"matched_tally":tally(mv),"matched_tracks_with_reverse":sum(any(x["moving"]["decision"]=="R" for x in t1["matched_duration"]) for t1 in t),"matched_eligible_tracks":sum(bool(t1["matched_duration"]) for t1 in t),"native_windows":len(native),"native_tally":tally(native),"grid_windows":len(grid),"grid_tally":tally(grid)}
summary={"PR135":cohort(videos[:1]),"Galileo":cohort(videos[1:]),"per_clip":[{"id":v["id"],**cohort([v])} for v in videos]}
# Full inverse metric contractions, independent general symbolic implementation.
def inv(coords,G):
    N=len(coords);S=sp.simplify
    if G!=G.T or S(G.det())==0:raise ValueError("INVALID_METRIC")
    gi=G.inv().applyfunc(S)
    C={(i,j,k):S(sum(gi[i,l]*(sp.diff(G[l,j],coords[k])+sp.diff(G[l,k],coords[j])-sp.diff(G[j,k],coords[l])) for l in range(N))/2) for i,j,k in itertools.product(range(N),repeat=3)}
    mixed={}
    for i,j,k,l in itertools.product(range(N),repeat=4):
        if k==l:continue
        z=S(sp.diff(C[i,l,j],coords[k])-sp.diff(C[i,k,j],coords[l])+sum(C[i,k,m]*C[m,l,j]-C[i,l,m]*C[m,k,j] for m in range(N)))
        if z!=0:mixed[i,j,k,l]=z
    ric=sp.Matrix(N,N,lambda j,l:S(sum(mixed.get((i,j,i,l),0) for i in range(N))))
    scalar=S(sum(gi[j,l]*ric[j,l] for j,l in itertools.product(range(N),repeat=2)))
    lower={}
    for i,j,k,l in itertools.product(range(N),repeat=4):
        z=S(sum(G[i,m]*mixed.get((m,j,k,l),0) for m in range(N)))
        if z!=0:lower[i,j,k,l]=z
    sym=all(S(v+lower.get((j,i,k,l),0))==0 and S(v+lower.get((i,j,l,k),0))==0 and S(v-lower.get((k,l,i,j),0))==0 for (i,j,k,l),v in lower.items())
    K=0
    for a1,v in lower.items():
        for b1,u in lower.items():
            factors=[gi[i,j] for i,j in zip(a1,b1)]
            if all(z!=0 for z in factors):K+=v*u*sp.prod(factors)
    return scalar,S(K),sym,ric==ric.T
t,x,y,z,r,th,ph,H,M,bb=sp.symbols("t x y z r theta phi H M b",real=True);B=sp.Rational(1,3);A=1-2*M/r
cases=[("FLAT_SHEAR_2D",(t,x),sp.Matrix([[-1+B*B,B],[B,1]]),0,0),
("EXPANDING_SHIFT_2D",(t,x),sp.Matrix([[-1+B*B*sp.exp(2*H*t),B*sp.exp(2*H*t)],[B*sp.exp(2*H*t),sp.exp(2*H*t)]]),2*H**2,4*H**4),
("MINKOWSKI_SPATIAL_SHEAR_4D",(t,x,y,z),sp.Matrix([[-1,0,0,0],[0,1,B,0],[0,B,1+B*B,0],[0,0,0,1]]),0,0),
("SCHWARZSCHILD_TIME_SHEAR",(t,r,th,ph),sp.Matrix([[-A,-A*B,0,0],[-A*B,1/A-A*B*B,0,0],[0,0,r*r,0],[0,0,0,r*r*sp.sin(th)**2]]),0,48*M*M/r**6)]
geo=[]
for name,co,G,er,ek in cases:
    try:
        sr,sk,sy,rs=inv(co,G);geo.append({"id":name,"metric":str(G),"R":str(sr),"K":str(sk),"expected_R":str(er),"expected_K":str(ek),"riemann_symmetry":sy,"ricci_symmetry":rs,"pass":bool(sp.simplify(sr-er)==0 and sp.simplify(sk-ek)==0 and sy and rs)})
    except Exception as e:geo.append({"id":name,"pass":False,"error":repr(e)[:250]})
try:inv((t,x),sp.zeros(2));singular=False
except ValueError:singular=True
all_windows=[q for v in videos for t1 in v["tracks"] for name in ("matched_duration","native_cadence") for q in t1[name]]+[q for v in videos for g1 in v["grid_controls"] for q in g1["windows"]]
parity=[q[lane]["mirror"] for q in all_windows for lane in ("moving","fixed_screen") if "mirror" in q[lane]]
gates={"frozen_329":len(points)==329,"low_frequency_controls":all(x["pass"] for x in controls.values()),"low_frequency_profiles":len(low)==6,"six_video_replays":len(videos)==6 and all(x.get("frame_replay") for x in videos),"common_photometry":all(x["status"]=="COMMON_PHOTOMETRY_EXECUTED" for x in videos),"matched_Galileo_track_coverage":summary["Galileo"]["matched_eligible_tracks"]>0,"fixed_grid_controls":all(len(x["grid_controls"])==9 for x in videos),"mirror_parity":bool(parity) and all(parity),"general_geometry":len(geo)==4 and all(x["pass"] for x in geo) and singular,"native_RETINA_vision":False,"physical_admission":False}
out={"schema":"janus.uap_tachyon.adversarial_physical_exam.result.v1","status":"ADVERSARIAL_DIAGNOSTICS__OBJECT_IDENTITY_HOLD__PHYSICAL_CAUSALITY_HOLD","source_commit":p["source_commit"],"protocol_sha256":sha(P.read_bytes()),"gates":gates,"low_frequency":low,"synthetic_controls":controls,"videos":videos,"cohort_summary":summary,"published_coordinate_diagnostics":paper,"table_receipts":table_receipts,"mirror":{"passed":sum(parity),"tested":len(parity)},"geometry":{"cases":geo,"singular_rejected":singular,"domain":"analytical coordinate transforms only; not UAP metric","production_integration":False},"RETINA":{"status":"VISION_HOLD_NO_VERIFIED_AUTHORIZED_CREDENTIAL","new_native_vision_calls":0,"prior_native_local_bridge":prior["native_RETINA"]["status"]},"admitted_physical_measurements":0,"production_changed":False}
O.write_text(json.dumps(out,indent=2,ensure_ascii=False,allow_nan=False)+"\n")
print(json.dumps({"status":out["status"],"gates":gates,"low_frequency":low,"cohort_summary":summary,"videos":[{"id":v["id"],"status":v["status"],"error":v.get("error")} for v in videos],"published_coordinate_diagnostics":[{k:v for k,v in x.items() if k not in ("windows","hypotheses")}|{"windows":len(x.get("windows",[])),"hypotheses":[{k:v for k,v in h.items() if k not in ("matched_duration","native_cadence")}|{"matched":len(h["matched_duration"]),"native":len(h["native_cadence"])} for h in x.get("hypotheses",[])]} for x in paper],"mirror":out["mirror"],"geometry":out["geometry"],"RETINA":out["RETINA"]},sort_keys=True))
