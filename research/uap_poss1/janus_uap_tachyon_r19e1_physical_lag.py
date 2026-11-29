"""Catalog-conditioned GWOSC physical template lag diagnostic, never a causal discovery."""
import ast,datetime as dt,hashlib,json,pathlib,subprocess,tempfile,time,urllib.parse,urllib.request
import h5py,lal,lalsimulation as ls,numpy as np
from scipy import signal
R=pathlib.Path(__file__).resolve().parents[2];U=R/"registry/uap"
P=U/"JANUS-UAP-TACHYON-R1.9E.1-EPISTEMIC-TRUST-CONTRACT-2026-11-29-v1.0.json"
O=U/"JANUS-UAP-TACHYON-R1.9E.1B-PHYSICAL-LAG-RESULT-2026-11-29-v1.0.json"
def sha(b):return hashlib.sha256(b).hexdigest()
def require(ok,msg):
    if not ok:raise ValueError(msg)
def pin(path,h):require(subprocess.check_output(["git","hash-object",str(path)],text=True).strip()==h,"PIN")
def now():return dt.datetime.now(dt.timezone.utc).isoformat()
lim={"max_file_bytes":40000000,"timeout_s":30,"transfer_deadline_s":100}
source=R/"research/uap_poss1/janus_uap_tachyon_r18a_primary_evidence.py"
parent=U/"JANUS-UAP-TACHYON-R1.9D-CAUSAL-IMMUNITY-RESULT-2026-11-28-v1.0.json"
pc=U/"JANUS-UAP-TACHYON-R1.9E-WITNESS-AUTHENTICITY-CONTRACT-2026-11-29-v1.0.json"
pin(source,"7d9a4ae0f410bdb0d92e68d140c0fd91804d7f3e");pin(parent,"9d8bf0043d00b9026ccf4fe0fd69c8804ca6e463");pin(pc,"d47cbca74159314fdbfc019ad7418e4648b700e0")
nodes=[n for n in ast.parse(source.read_text()).body if isinstance(n,ast.FunctionDef) and n.name in {"safeurl","download","get"}]
require(len(nodes)==3,"HELPERS");exec(compile(ast.Module(body=nodes,type_ignores=[]),str(source),"exec"),globals())
fs=4096;nn=round(.35*fs);a=round(.025*fs);d=int(.010*fs)
offsets=np.arange(-a,a+1);delays=np.arange(-d,d+1);pairs=np.abs(offsets[:,None]-offsets[None,:])<=d
def band(f):
    b=np.zeros(len(f));b[(f>=40)&(f<=245)]=1
    lo=(f>=35)&(f<40);hi=(f>245)&(f<=250)
    b[lo]=.5-.5*np.cos(np.pi*(f[lo]-35)/5);b[hi]=.5+.5*np.cos(np.pi*(f[hi]-245)/5)
    return b
def prepare(arrays):
    white={};psds={}
    for k,z in arrays.items():
        z=z/np.max(abs(z));f,p1=signal.welch(z[:8*fs],fs=fs,nperseg=2*fs,noverlap=fs);_,p2=signal.welch(z[24*fs:],fs=fs,nperseg=2*fs,noverlap=fs)
        ps=(p1+p2)/2;floor=max(float(np.median(ps[(f>=35)&(f<=250)]))*1e-8,np.finfo(float).tiny);fg=np.fft.rfftfreq(len(z),1/fs)
        white[k]=np.fft.irfft(np.fft.rfft(z*signal.windows.tukey(len(z),.1))*band(fg)/np.sqrt(np.maximum(np.interp(fg,f,ps),floor)),n=len(z))
        psds[k]=(f,ps,floor)
    bank=[];metadata=[]
    for row in json.loads(pc.read_text())["physics"]["masses"]:
        m1=row["m1"]*(1+row["z"])*lal.MSUN_SI;m2=row["m2"]*(1+row["z"])*lal.MSUN_SI
        hp,hc=ls.SimInspiralChooseTDWaveform(m1,m2,0.,0.,0.,0.,0.,0.,100*1e6*lal.PC_SI,0.,0.,0.,0.,0.,1/fs,30.,30.,lal.CreateDict(),ls.IMRPhenomD)
        raw=[np.asarray(v.data.data,float) for v in (hp,hc)];peak=int(np.argmax(np.hypot(*raw)));i0=peak-round(.30*fs);basis={}
        for k,(f,ps,floor) in psds.items():
            cols=[];fg=np.fft.rfftfreq(nn,1/fs)
            for x in raw:
                v=np.zeros(nn);lo=max(0,i0);hi=min(len(x),i0+nn);v[lo-i0:hi-i0]=x[lo:hi];v/=max(np.max(abs(v)),np.finfo(float).tiny);v*=signal.windows.tukey(nn,.1)
                w=np.fft.irfft(np.fft.rfft(v)*band(fg)/np.sqrt(np.maximum(np.interp(fg,f,ps),floor)),n=nn);cols.append(w-w.mean())
            q,r=np.linalg.qr(np.asarray(cols).T);require(np.min(abs(np.diag(r)))>1e-10,"TEMPLATE_RANK");basis[k]=q
        bank.append(basis);metadata.append({"template":row["id"],"waveform_sha256":sha(raw[0].tobytes()+raw[1].tobytes())})
    return white,bank,metadata
def projection_series(x,q):
    require(len(x)==nn+2*a,"WINDOW")
    return np.sqrt(sum(signal.correlate(x,q[:,j],mode="valid",method="direct")**2 for j in range(2)))
def search(w,bank,starts,scales):
    best=None
    for i,b in enumerate(bank):
        v={}
        for k in ("H1","L1"):
            start=starts[k];x=w[k][start-a:start+nn+a]
            v[k]=projection_series(x,b[k])/scales[i][k]
        score=np.where(pairs,np.minimum(v["H1"][:,None],v["L1"][None,:]),-np.inf)
        ix,iy=np.unravel_index(np.argmax(score),score.shape)
        result={"score":float(score[ix,iy]),"template":i,"H1_offset_samples":int(offsets[ix]),"L1_offset_samples":int(offsets[iy]),"relative_lag_ms":float((offsets[iy]-offsets[ix])*1000/fs),"H1_score":float(v["H1"][ix]),"L1_score":float(v["L1"][iy])}
        if best is None or result["score"]>best["score"]:best=result
    return best
def physical(arrays,event_start):
    w,bank,meta=prepare(arrays)
    # Estimate noise-filter scale solely from disjoint PSD-training intervals.
    scales=[]
    for b in bank:
        s={}
        for k in ("H1","L1"):
            samples=[]
            for start in list(range(fs,7*fs,nn+2*a))+list(range(25*fs,31*fs,nn+2*a)):
                v=projection_series(w[k][start-a:start+nn+a],b[k]);samples.extend(v.tolist())
            s[k]=float(np.sqrt(np.mean(np.square(samples))/2));require(s[k]>0 and np.isfinite(s[k]),"SCALE")
        scales.append(s)
    # Nonoverlapping 0.4s windows, separated from the catalog event.
    bg=[round(t*fs) for t in np.r_[np.arange(8.1,14.8,.42),np.arange(17.1,23.8,.42)]]
    ev=round(event_start*fs);require(all(abs(x-ev)>nn+2*a for x in bg),"EVENT_OVERLAP")
    event=search(w,bank,{"H1":ev,"L1":ev},scales)
    backgrounds=[search(w,bank,{"H1":x,"L1":x},scales) for x in bg]
    shift=[search(w,bank,{"H1":x,"L1":bg[(i+7)%len(bg)]},scales) for i,x in enumerate(bg)]
    controls=[]
    for i,b in enumerate(bank):
        for lag in (-24,0,24):
            x=bg[(i*3+(lag+24)//24)%len(bg)]
            expected={"H1":-12,"L1":-12+lag}
            injected={k:np.zeros_like(w[k]) for k in w}
            for k in injected:
                j=x+expected[k];injected[k][j:j+nn]=b[k][:,0]*30*scales[i][k]
            # Noiseless localization control; no claims about sensitivity.
            q=search(injected,[b],{"H1":x,"L1":x},[scales[i]])
            err=max(abs(q[k+"_offset_samples"]-expected[k]) for k in expected)
            controls.append({"template":i,"lag_samples":lag,"error_samples":int(err),"pass":bool(err<=1),"score":q["score"]})
    n=len(backgrounds);rank=1+sum(v["score"]>=event["score"] for v in backgrounds)
    return {"event":event,"background":backgrounds,"time_shift_diagnostic":shift,"rank":rank,"background_n":n,"empirical_tail_fraction":rank/(n+1),"minimum_resolvable_tail":1/(n+1),"templates":meta,"filter_scales":scales,"injection_controls":controls,"injections_pass":all(x["pass"] for x in controls),"authority":"catalog-conditioned phase-quadrature noise-scaled projection; empirical local rank only; no calibrated network SNR or FAR; time-shifts share data"}
def main():
    out={"schema":"janus.uap_tachyon.physical_lag.result.v1","status":"PHYSICAL_LAG_DIAGNOSTIC__CAUSALITY_HOLD","protocol_sha256":sha(P.read_bytes()),"sampling_hz":fs,"offset_samples":a,"relative_lag_samples":d,"events":[],"production":False,"causal_admission":False}
    with tempfile.TemporaryDirectory() as td:
        file=pathlib.Path(td)/"asset"
        for old in json.loads(parent.read_text())["GWOSC_events"]:
            row={"event":old["event"],"status":"HOLD","receipts":[]};arrays={}
            try:
                for v in old["receipts"]:
                    receipt=get(v["receipt"]["requested_url"],file,lim["max_file_bytes"]);row["receipts"].append(receipt)
                    require(receipt["status"]=="ACQUIRED" and receipt["sha256"]==v["receipt"]["sha256"],"SHA")
                    with h5py.File(file,"r") as h:
                        st=h["strain/Strain"];arr=np.asarray(st,float)
                        require(len(arr)==131072 and np.isfinite(arr).all() and abs(float(st.attrs["Xspacing"])-1/fs)<1e-12 and float(h["meta/GPSstart"][()])==v["start"],"GRID");arrays[v["detector"]]=arr
                require(set(arrays)=={"H1","L1"},"DETECTORS");row.update(physical(arrays,old["event_window_start"]));row["status"]="DIAGNOSTIC_COMPLETE" if row["injections_pass"] else "HOLD_INJECTION"
            except Exception as e:row["error"]=repr(e)[:400]
            out["events"].append(row);file.unlink(missing_ok=True)
    out["diagnostic_complete"]=len(out["events"])==3 and all(x["status"]=="DIAGNOSTIC_COMPLETE" for x in out["events"])
    O.write_text(json.dumps(out,indent=2,allow_nan=False)+"\n");print(json.dumps(out,sort_keys=True),flush=True)
    require(out["diagnostic_complete"],"PHYSICS_DIAGNOSTIC_HOLD")
if __name__=="__main__":main()
