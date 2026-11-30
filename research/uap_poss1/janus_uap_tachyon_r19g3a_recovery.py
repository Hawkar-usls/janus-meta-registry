"""Processed radio and track-conditioned optical replay. No physical admission."""
import csv,hashlib,io,json,pathlib,pickle,re,sys,urllib.parse,subprocess
import numpy as np
import warnings
import requests,cv2
from scipy.signal import correlate,lombscargle
R=pathlib.Path(__file__).resolve().parents[2];U=R/"registry/uap";O=U/"r19g3a-recovery";O.mkdir(exist_ok=True)
P=U/"JANUS-UAP-TACHYON-R1.9G.3-REAL-SPECTRAL-DISCRIMINATION-CONTRACT-2026-12-01-v1.0.json"
p=json.loads(P.read_text());A=U/"r19g1-primary-evidence/latest.json"
def require(ok,msg):
    if not ok:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def pin(f,h):require(subprocess.check_output(["git","hash-object",str(f)],text=True).strip()==h,"PIN")
pin(A,p["parent"]["acquisition_blob"]);prior=json.loads(A.read_text())
raw=pathlib.Path("/tmp/r19g3");raw.mkdir(exist_ok=True);budget=p["limits"]["total_bytes"]
def acquire(rid,f):
    global budget
    name=f["name"];require(pathlib.Path(name).name==name,"NAME")
    size=f["declared_size"];require(size<=p["limits"]["max_file"] and size<=budget,"BUDGET")
    url=f"https://zenodo.org/records/{rid}/files/"+urllib.parse.quote(name,safe="")
    b=bytearray()
    with requests.get(url,stream=True,timeout=(15,60),allow_redirects=False) as resp:
        require(resp.status_code==200,"HTTP:"+str(resp.status_code))
        for chunk in resp.iter_content(65536):
            budget-=len(chunk);require(len(b)+len(chunk)<=size and budget>=0,"SIZE");b.extend(chunk)
    require(len(b)==size and sha(b)==f["sha256"],"HISTORICAL_SHA256")
    dest=raw/name;dest.write_bytes(b);return dest
class Restricted(pickle.Unpickler):
    def find_class(self,module,name):
        allowed={("numpy","ndarray"):np.ndarray,("numpy","dtype"):np.dtype}
        for mod in ("numpy.core.multiarray","numpy._core.multiarray"):
            allowed[mod,"_reconstruct"]=np._core.multiarray._reconstruct
            allowed[mod,"scalar"]=np._core.multiarray.scalar
        allowed[("numpy.ma.core","MaskedArray")]=np.ma.MaskedArray
        allowed[("numpy.ma.core","_mareconstruct")]=np.ma.core._mareconstruct
        if (module,name) not in allowed:raise pickle.UnpicklingError("Blocked global "+module+"."+name)
        return allowed[module,name]
    def persistent_load(self,pid):raise pickle.UnpicklingError("Persistent ID blocked")
def load_npy(path):
    with path.open("rb") as f:
        version=np.lib.format.read_magic(f)
        require(version in ((1,0),(2,0)),"NPY_VERSION")
        shape,order,dtype=(np.lib.format.read_array_header_1_0 if version==(1,0) else np.lib.format.read_array_header_2_0)(f)
        if dtype.hasobject:
            z=Restricted(f,encoding="bytes").load()
            require(type(z) is np.ndarray and z.shape==shape and z.dtype.hasobject,"OBJECT_SCHEMA")
            return z
    return np.load(path,allow_pickle=False)
def numeric(z):
    a=np.ma.asarray(z,dtype=float).filled(np.nan) if np.ma.isMaskedArray(z) else np.asarray(z);require(a.dtype.kind in "buif" and a.size<=2000000,"NUMERIC_SCHEMA");return a.astype(float)
def prof(z,dt):
    v=numeric(z).ravel();good=np.isfinite(v);require(good.sum()>=20 and dt>0,"PROFILE_SUPPORT")
    edge=max(5,len(v)//8);b=np.r_[v[:edge],v[-edge:]];b=b[np.isfinite(b)]
    require(len(b)>=10,"EDGE_SUPPORT")
    med=np.median(b);sig=1.4826*np.median(abs(b-med))
    if sig<=0:sig=np.std(b)
    require(np.isfinite(sig) and sig>0,"BASELINE")
    v=(v-med)/sig;i=int(np.nanargmax(v));l=h=i
    while l>0 and np.isfinite(v[l-1]) and v[l-1]>=v[i]/2:l-=1
    while h<len(v)-1 and np.isfinite(v[h+1]) and v[h+1]>=v[i]/2:h+=1
    q=np.maximum(v,0)**2;total=float(np.nansum(q))
    a=float((np.nansum(q[:i])-np.nansum(q[i+1:]))/max(total,1e-20))
    # Correlation only where both samples exist. FFT zeros here represent
    # computational mask weights, never imputed observations.
    centered=np.where(good,v-np.nanmean(v),0.);w=good.astype(float)
    ac=correlate(centered,centered,method="fft")[len(v)-1:];overlap=correlate(w,w,method="fft")[len(v)-1:]
    ac=np.divide(ac,overlap,out=np.full_like(ac,np.nan),where=overlap>=max(10,.5*good.sum()))
    ix=np.flatnonzero(ac<=ac[0]/2)
    return {"samples":len(v),"finite_samples":int(good.sum()),"missing_samples":int((~good).sum()),"dt_s":dt,"peak_index":i,"peak_robust_snr":float(v[i]),"contiguous_fwhm_s":(h-l+1)*dt,"acf_half_lag_s":int(ix[0])*dt if len(ix) else None,"energy_asymmetry":a,"reverse_asymmetry":-a,"edge_baseline_only":True,"width_censored":bool(l==0 or h==len(v)-1 or not np.isfinite(v[l-1]) or not np.isfinite(v[h+1]))}
def mean_supported(a):
    n=np.isfinite(a).sum(axis=0);s=np.nansum(a,axis=0)
    return np.divide(s,n,out=np.full(s.shape,np.nan),where=n>0)
def dispersion(a,f,dt):
    require(a.ndim==2 and len(f)==a.shape[0] and np.all(np.isfinite(f)) and np.all(f>0),"FREQUENCY_AXIS")
    n=a.shape[1];edge=max(3,n//8)
    edges=np.concatenate([a[:,:edge],a[:,-edge:]],axis=1)
    use=(np.isfinite(a).sum(axis=1)>=.5*n)&(np.isfinite(edges).sum(axis=1)>=5)
    require(use.sum()>=8,"CHANNELS")
    a=a[use];f=f[use];edges=edges[use];base=np.nanmedian(edges,axis=1);a=a-base[:,None]
    t=np.arange(n)*dt;grid=p["radio"]["dm_grid_pc_cm3"];res=[];pairs={}
    # For each sign-pair require identical finite coverage after time reflection.
    for dm in grid:
        shifts=.004148808*dm*((f/1000)**-2-(max(f)/1000)**-2)
        def aligned(v,ss):
            return np.array([np.interp(t+s,t,row,left=np.nan,right=np.nan) for s,row in zip(ss,v)])
        x=aligned(a,shifts);y=aligned(a[:,::-1],-shifts)[:,::-1]
        common=np.isfinite(x)&np.isfinite(y);cols=common.sum(axis=0)>=max(8,int(.8*len(f)))
        xx=np.where(common,x,np.nan);yy=np.where(common,y,np.nan)
        q=mean_supported(xx);r=mean_supported(yy);q[~cols]=np.nan;r[~cols]=np.nan
        err=float(np.max(abs(q[cols]-r[cols]))) if cols.any() else None
        try:
            m=prof(q,dt);mr=prof(r[::-1],dt);score=m["peak_robust_snr"];rev=mr["peak_robust_snr"]
        except ValueError:score=rev=None
        res.extend([{"direction":"forward","delta_dm":dm,"score":score},{"direction":"reverse","delta_dm":-dm,"score":rev}])
        pairs[str(dm)]={"common_bins":int(cols.sum()),"max_abs_error":err,"score_error":abs(score-rev) if score is not None else None,"pass":bool(err is not None and np.allclose(q[cols],r[cols],rtol=1e-8,atol=1e-9) and score is not None and np.isclose(score,rev,rtol=1e-8,atol=1e-9))}
    return {"channels":len(f),"excluded_channels":int(len(use)-sum(use)),"grid":res,"paired_symmetry":pairs,"symmetry_pass":all(v["pass"] for v in pairs.values()),"best":{d:max((r for r in res if r["direction"]==d and r["score"] is not None),key=lambda r:r["score"],default=None) for d in ("forward","reverse")},"interpretation":"Matched-support algebraic reversal diagnostic; not causal reversal"}
def radio(path):
    name=path.name;dt=31.25e-9 if "31.25ns" in name else 1e-6 if "_1us_" in name else 64e-6 if "_64us_" in name else 8e-6
    if path.suffix==".npy":
        z=load_npy(path)
        if "burst_profile" in name:
            require(len(z)==3,"PROFILE_SCHEMA")
            return {"kind":"profile","metrics":prof(z[0],dt),"topocentric_mjd":float(numeric(z[1])),"frequency_range_mhz":numeric(z[2]).tolist()}
        require(len(z)==8,"EVN_SCHEMA");a=numeric(z[0]);mask=np.asarray(z[1],bool);mask=np.broadcast_to(mask,a.shape);a[mask]=np.nan;ex=numeric(z[2]);dt=float(numeric(z[3]));require(a.ndim==2 and ex.size==4,"EXTENT")
        f=np.linspace(ex[2],ex[3],a.shape[0],endpoint=False)+(ex[3]-ex[2])/(2*a.shape[0])
        return {"kind":"dynamic_spectrum","shape":list(a.shape),"metrics":prof(z[4],dt),"residual_dispersion":dispersion(a,f,dt),"axis_method":"published extent interpreted as edges"}
    with np.load(path,allow_pickle=False) as z:
        if "burst_profile" in name:return {"kind":"profile","metrics":prof(z["evn_burst_b4_8us_burst_profile_snr"],dt),"keys":list(z.files)}
        a=numeric(z["dynspec"]);edges=numeric(z["freq"]).ravel();times=numeric(z["time_ms"]).ravel();dt=float(numeric(z["tsamp"]));require(a.ndim==2,"DYNAMIC")
        original_shape=list(a.shape)
        # Author plot_eff_burst uses time-first arrays. Check both axis lengths
        # against the explicitly published time and channel-edge coordinates.
        candidates=[]
        for transposed,v in [(False,a),(True,a.T)]:
            if len(times) in (v.shape[1],v.shape[1]+1) and len(edges) in (v.shape[0],v.shape[0]+1):candidates.append((transposed,v))
        require(len(candidates)==1,"AMBIGUOUS_OR_INVALID_AXES:"+str((original_shape,len(times),len(edges))))
        transposed,a=candidates[0]
        f=(edges[:-1]+edges[1:])/2 if len(edges)==a.shape[0]+1 else edges
        require(np.isfinite(times).all() and len(times)>1 and np.all(np.diff(times)>0),"TIME_AXIS")
        require(np.isclose(np.median(np.diff(times))/1000,dt,rtol=.02,atol=1e-9),"TIME_STEP")
        require(np.all(np.diff(f)>0) or np.all(np.diff(f)<0),"FREQUENCY_ORDER")
        return {"kind":"dynamic_spectrum","shape":list(a.shape),"metrics":prof(mean_supported(a),dt),"residual_dispersion":dispersion(a,f,dt),"keys":list(z.files),"original_shape":original_shape,"transposed":transposed,"time_axis_length":len(times),"frequency_axis_length":len(edges)}
def optical(video,tracks,lights):
    rr=list(csv.DictReader(tracks.open()));lt=list(csv.DictReader(lights.open()));cap=cv2.VideoCapture(str(video));fps=cap.get(cv2.CAP_PROP_FPS);require(fps>0,"FPS");by={}
    missing=[]
    for r in rr:
        try:
            frame_id=int(r["frame"]);vals=[float(r[k]) for k in ("x","y","t_s")];require(np.isfinite(vals).all(),"POSITION")
            by.setdefault(frame_id,[]).append(r)
        except (ValueError,TypeError,KeyError):missing.append({"letter":r.get("letter"),"frame":r.get("frame"),"reason":"MISSING_OR_INVALID_POSITION"})
    require(bool(by),"NO_VALID_TRACKS")
    curves={};coverage=0;frame=0
    while frame<=max(by):
        ok,img=cap.read()
        if not ok:break
        if frame in by:
            gray=cv2.cvtColor(img,cv2.COLOR_BGR2GRAY).astype(float)
            for r in by[frame]:
                x=float(r["x"]);y=float(r["y"]);ix=int(round(x));iy=int(round(y))
                if ix<10 or iy<10 or ix>=gray.shape[1]-10 or iy>=gray.shape[0]-10:continue
                yy,xx=np.mgrid[iy-10:iy+11,ix-10:ix+11];dist=(xx-x)**2+(yy-y)**2;patch=gray[yy,xx];bg=np.median(patch[(dist>=36)&(dist<=81)])
                for rad in (2,3,4):
                    flux=float(np.sum(patch[dist<=rad**2]-bg));curves.setdefault((r["letter"],rad),[]).append((float(r["t_s"]),flux))
                coverage+=1
        frame+=1
    cap.release()
    def peak(v):
        a=np.array(v);a=a[np.isfinite(a).all(axis=1)];require(len(a)>=20,"TRACK_LENGTH")
        t,y=a.T;f=np.linspace(1,15,1401);y=y-y.mean();require(np.std(y)>0,"CONSTANT")
        power=lombscargle(t-t.min(),y,2*np.pi*f,normalize=True);return {"samples":len(y),"peak_hz":float(f[np.argmax(power)]),"descriptive_power":float(max(power))}
    out=[]
    for (letter,rad),v in sorted(curves.items()):
        try:out.append({"object":letter,"radius":rad,**peak(v)})
        except Exception as e:out.append({"object":letter,"radius":rad,"hold":str(e)})
    pub=[]
    for letter in sorted({r["letter"] for r in lt}):
        try:pub.append({"object":letter,**peak([(float(r["t_s"]),float(r["flux"])) for r in lt if r["letter"]==letter and r.get("t_s","").strip() and r.get("flux","").strip()])})
        except Exception as e:pub.append({"object":letter,"hold":str(e)})
    return {"fps":fps,"track_rows":len(rr),"missing_position_rows":missing,"replayed_rows":coverage,"aperture_results":out,"published_curve_reanalysis":pub,"scope":"Provided tracks, frame numbering not independently validated; not blind detection, no physical velocity"}
res=[];paths={}
for target in prior["acquisition"]:
    for record in target["records"]:
        rid=record["record"]
        for f in record["files"]:
            if f["status"]!="ACQUIRED_CHECKSUM_MATCH" or not (rid==13359005 or rid==24406462 and f["name"] in ("DOD_111985782.mp4","pr135_tracks.csv","pr135_lightcurves.csv")):continue
            row={"record":rid,"file":f["name"],"expected_sha256":f["sha256"]}
            try:
                path=acquire(rid,f);paths[f["name"]]=path;row["hash_match"]=True
                if rid==13359005:
                    # Structural decode receipt remains available if derived metrics fail.
                    if path.suffix==".npy":
                        v=load_npy(path);row["decode"]={"shape":list(v.shape),"dtype":str(v.dtype),"object_slots":[{"type":type(x).__name__,"shape":list(np.shape(x))} for x in v] if v.dtype.hasobject and v.ndim==1 else []}
                    else:
                        with np.load(path,allow_pickle=False) as zz:row["decode"]={"keys":{k:{"shape":list(zz[k].shape),"dtype":str(zz[k].dtype)} for k in zz.files}}
                    row["analysis"]=radio(path)
                row["status"]="EXECUTED"
            except Exception as ex:row.update(status="HOLD",error=type(ex).__name__+":"+str(ex))
            res.append(row)
try:opt=optical(*[paths[k] for k in ("DOD_111985782.mp4","pr135_tracks.csv","pr135_lightcurves.csv")])
except Exception as ex:opt={"status":"HOLD","error":str(ex)}
# Published table audit, retain original inputs and discrepancy rather than fitting a correction.
timing={"source":"https://arxiv.org/abs/1203.3433v3","event1_stop_minus_start":2578030-138406,"printed_difference":2439632,"replayed_tof":2578030-138406-524,"printed_tof":2439104,"printed_difference_minus_bunch":2439632-524,"status":"SOURCE_TABLE_INTERNAL_CONFLICT__NO_CORRECTION_AUTHORIZED","source_visual_verification":False}
out={"schema":"janus.uap.real_spectral_discrimination.result.v1","status":"REAL_DATA_DIAGNOSTIC__PHYSICAL_HOLD","radio_and_acquisition":res,"optical":opt,"timing":timing,"decoded_radio":sum(r["record"]==13359005 and r["status"]=="EXECUTED" for r in res),"hash_matches":sum(r.get("hash_match",False) for r in res),"independent_radio_pair":False,"physical_admission":False,"production":False,"live_cortex_write":False}
radio_rows=[r for r in res if r["record"]==13359005]
dynamic=[r for r in radio_rows if r.get("analysis",{}).get("kind")=="dynamic_spectrum"]
objects={r["object"] for r in opt.get("aperture_results",[]) if "peak_hz" in r}
gates={"hashes":out["hash_matches"]==15,"decoded":sum("decode" in r for r in radio_rows)==12,"metrics":out["decoded_radio"]==12,"dm_symmetry":len(dynamic)==9 and all(r["analysis"]["residual_dispersion"]["symmetry_pass"] for r in dynamic),"optical":objects==set("ABCDEF"),"icarus_hold":timing["status"]=="SOURCE_TABLE_INTERNAL_CONFLICT__NO_CORRECTION_AUTHORIZED"}
out.update(schema="janus.uap.spectral_recovery.result.v1",status="RECOVERY_PASS__PHYSICAL_HOLD" if all(gates.values()) else "RECOVERY_PARTIAL__PHYSICAL_HOLD",gates=gates,structurally_decoded=sum("decode" in r for r in radio_rows),optical_objects=sorted(objects))
(O/"result.json").write_text(json.dumps(out,indent=2,allow_nan=False)+"\n")
print(json.dumps({k:v for k,v in out.items() if k!="radio_and_acquisition"},allow_nan=False),flush=True)
print(json.dumps([{"file":r["file"],"status":r["status"],"error":r.get("error"),"decode":r.get("decode")} for r in res]),flush=True)
if not all(gates.values()):raise SystemExit(1)
