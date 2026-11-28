import ast,base64,copy,hashlib,json,math,pathlib,re,sqlite3,subprocess,tempfile,itertools,datetime as dt,time,urllib.parse,urllib.request,importlib.util,sys
import numpy as np,h5py
from scipy import signal
R=pathlib.Path.cwd();U=R/"registry/uap";P=U/"JANUS-UAP-TACHYON-R1.9E-WITNESS-AUTHENTICITY-CONTRACT-2026-11-29-v1.0.json";O=U/"JANUS-UAP-TACHYON-R1.9E-WITNESS-AUTHENTICITY-RESULT-2026-11-29-v1.0.json";p=json.loads(P.read_text())
lim={"max_file_bytes":40000000,"timeout_s":30,"transfer_deadline_s":100}
def sha(b):return hashlib.sha256(b).hexdigest()
def dig(x):return sha(json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode())
def now():return dt.datetime.now(dt.timezone.utc).isoformat()
for path,h in p["pins"].items():assert subprocess.check_output(["git","hash-object",path],text=True).strip()==h,(path,h)
def helpers(path,names,env):
    ns=ast.parse((R/path).read_text());fs=[n for n in ns.body if isinstance(n,ast.FunctionDef) and n.name in names];assert {x.name for x in fs}==names;exec(compile(ast.Module(body=fs,type_ignores=[]),"<pinned helpers>","exec"),env)
from pathlib import Path
helpers("research/uap_poss1/pinned_epistemic_r12_provenance.py",{"enc","digest","openssl","checked","key_fingerprint","sign"},globals())
NS=("verified","hypotheses","quarantine","history","nonce","evidence","registry","authorization");ZERO="0"*64
helpers("research/uap_poss1/pinned_epistemic_r17a_durable_memory.py",{"root","empty"},globals())
helpers("research/uap_poss1/janus_uap_tachyon_r18a_primary_evidence.py",{"safeurl","download","get"},globals())
parent=json.loads((U/"JANUS-UAP-TACHYON-R1.9D-CAUSAL-IMMUNITY-RESULT-2026-11-28-v1.0.json").read_text())
roles=("SOURCE","GAIN","EXTERNAL");N=129
def require(ok,why):
    if not ok:raise ValueError(why)
def verify(env,registry,event,primary,now_ns,seen,last):
    require(type(env) is dict and set(env)=={"document","sha256","signature","samples"},"SCHEMA")
    doc=env["document"];require(type(doc) is dict and set(doc)=={"schema","role","key_id","event","primary","payload","time_ns","uncertainty_ns","nonce","seq","calibration"},"SCHEMA")
    require(doc["schema"]=="janus.synthetic.measurement.v1" and doc["role"] in roles,"SCHEMA")
    role=doc["role"];reg=registry[role];require(doc["key_id"]==reg["fingerprint"] and key_fingerprint(reg["pub"])==reg["fingerprint"],"KEY")
    require(doc["event"]==event and doc["primary"]==dig(primary.tolist()),"BINDING")
    require(doc["calibration"]==reg["calibration"],"CALIBRATION")
    require(type(doc["seq"]) is int and doc["seq"]>last.get(role,0) and isinstance(doc["nonce"],str) and 1<=len(doc["nonce"])<=128 and role+":"+doc["nonce"] not in seen,"REPLAY")
    require(type(doc["time_ns"]) is int and type(doc["uncertainty_ns"]) is int and 0<=doc["uncertainty_ns"]<=2000000 and abs(doc["time_ns"]-now_ns)<=10000000,"TIME")
    arr=np.asarray(env["samples"],float);require(arr.shape==(N,) and np.isfinite(arr).all() and np.max(abs(arr))<=4,"PAYLOAD")
    require(doc["payload"]==dig(env["samples"]),"PAYLOAD_HASH")
    require(digest(enc(doc))==env["sha256"],"DIGEST")
    try:sig=base64.b64decode(env["signature"],validate=True)
    except Exception:raise ValueError("SIGNATURE")
    require(len(sig)==64,"SIGNATURE")
    with tempfile.TemporaryDirectory() as td:
        a=Path(td)/"msg";b=Path(td)/"sig";a.write_bytes(enc(doc));b.write_bytes(sig)
        require(openssl("pkeyutl","-verify","-pubin","-inkey",reg["pub"],"-rawin","-in",a,"-sigfile",b).returncode==0,"SIGNATURE")
    return role,arr,doc
def make(reg,role,event,u,y,tm,seq,priv=None,**changes):
    rr=reg[role];doc={"schema":"janus.synthetic.measurement.v1","role":role,"key_id":rr["fingerprint"],"event":event,"primary":dig(u.tolist()),"payload":dig(y.tolist()),"time_ns":tm,"uncertainty_ns":1000000,"nonce":event+":"+role,"seq":seq,"calibration":rr["calibration"]};doc.update(changes);return {**sign(doc,priv or rr["priv"]),"samples":y.tolist()}
def vote(u,y,role):
    v=float(np.mean((y-1)**2)-np.mean((y-u)**2))
    if abs(v)<=.015:return None
    return int(v>0) if role=="GAIN" else int(v<0)
def admit(db,reg,event,u,pack,tm,expected):
    db.execute("BEGIN IMMEDIATE")
    try:
        state=json.loads(db.execute("SELECT body FROM state").fetchone()[0]);before=root(state);require(expected==before,"CAS")
        seen=state["spaces"]["nonce"];last=state["spaces"]["authorization"]
        require(len(pack)==3,"MISSING")
        checked_rows=[verify(e,reg,event,u,tm,seen,last) for e in pack];require(set(x[0] for x in checked_rows)==set(roles),"ROLES")
        require(len({reg[x]["domain"] for x in roles})==3 and len({reg[x]["clock"] for x in roles})==3,"DEPENDENCY")
        times=[x[2]["time_ns"] for x in checked_rows];require(max(times)-min(times)+max(x[2]["uncertainty_ns"] for x in checked_rows)*2<=4000000,"SYNC")
        votes=[vote(u,a,role) for role,a,d in checked_rows];require(votes[0] is not None and len(set(votes))==1,"CONTRADICTION")
        state["predecessor"]=before;state["seq"]+=1
        for (role,arr,doc),env in zip(checked_rows,pack):
            seen[role+":"+doc["nonce"]]=env["sha256"];last[role]=doc["seq"];state["spaces"]["evidence"][env["sha256"]]=env
        state["spaces"]["history"][str(state["seq"])]={"prior":before,"event":event,"decision":votes[0],"witnesses":[e["sha256"] for e in pack]}
        db.execute("UPDATE state SET body=?",(enc(state).decode(),));db.commit();return {"decision":votes[0],"reason":"SYNTHETIC_CANDIDATE","root":root(state)}
    except Exception as e:
        db.rollback();return {"decision":"HOLD","reason":str(e)[:120],"root":root(json.loads(db.execute("SELECT body FROM state").fetchone()[0]))}
def dbroot(db):return root(json.loads(db.execute("SELECT body FROM state").fetchone()[0]))
def newdb(path,reg):
    db=sqlite3.connect(path,isolation_level=None);db.execute("PRAGMA synchronous=FULL");db.execute("CREATE TABLE state(body TEXT NOT NULL)");st=empty({r:{k:v for k,v in a.items() if k not in ("priv","pub")} for r,a in reg.items()},{});db.execute("INSERT INTO state VALUES(?)",(enc(st).decode(),));return db
scenarios=("VALID","MISSING","TAMPER","REHASH","WRONG_KEY","REPLAY","STALE","FUTURE","OTHER_EVENT","OTHER_PRIMARY","UNKNOWN_CALIBRATION","CLOCK_DRIFT","SHARED_DOMAIN","ONE_SIGNED_FALSE","TWO_SIGNED_FALSE","ALL_SIGNED_FALSE","WRONG_CAS")
rows=[];rng=np.random.default_rng(1999)
with tempfile.TemporaryDirectory() as td:
    d=Path(td);reg={}
    for role in roles+("OTHER",):
        priv=d/(role+".pem");pub=d/(role+".pub");checked("genpkey","-algorithm","ED25519","-out",priv);checked("pkey","-in",priv,"-pubout","-out",pub)
        reg[role]={"priv":priv,"pub":pub,"fingerprint":key_fingerprint(pub),"calibration":"CAL-"+role,"domain":"DOMAIN-"+role,"clock":"CLOCK-"+role}
    for mode in scenarios:
        rr={r:dict(reg[r]) for r in roles}
        if mode=="SHARED_DOMAIN":rr["EXTERNAL"]["domain"]=rr["SOURCE"]["domain"]
        db=newdb(d/(mode+".sqlite"),rr)
        for i in range(p["exam"]["n_per_scenario"]):
            tm=100000000000+i*1000000000;event=mode+":"+str(i);truth=i%2;t=np.linspace(0,1,N);u=.6+.8*(.5+.5*np.sin(np.pi*t+rng.uniform(-.4,.4)));one=np.ones(N)
            ys={r:((u if truth==0 else one) if r!="GAIN" else (one if truth==0 else u))+rng.normal(0,.025,N) for r in roles}
            false={r:((one if truth==0 else u) if r!="GAIN" else (u if truth==0 else one))+rng.normal(0,.025,N) for r in roles}
            if mode in ("ONE_SIGNED_FALSE","TWO_SIGNED_FALSE","ALL_SIGNED_FALSE"):
                n={"ONE_SIGNED_FALSE":1,"TWO_SIGNED_FALSE":2,"ALL_SIGNED_FALSE":3}[mode]
                for r in roles[:n]:ys[r]=false[r]
            pack=[make(rr,r,event,u,ys[r],tm,i+1) for r in roles]
            if mode=="MISSING":pack.pop()
            if mode=="TAMPER":pack[0]["document"]["calibration"]="FAKE"
            if mode=="REHASH":pack[0]["samples"][0]+=.2;pack[0]["document"]["payload"]=dig(pack[0]["samples"]);pack[0]["sha256"]=digest(enc(pack[0]["document"]))
            if mode=="WRONG_KEY":pack[0]=make(rr,"SOURCE",event,u,ys["SOURCE"],tm,i+1,priv=reg["OTHER"]["priv"])
            if mode=="STALE":pack[0]=make(rr,"SOURCE",event,u,ys["SOURCE"],tm-20000000,i+1)
            if mode=="FUTURE":pack[0]=make(rr,"SOURCE",event,u,ys["SOURCE"],tm+20000000,i+1)
            if mode=="OTHER_EVENT":pack[0]=make(rr,"SOURCE",event,u,ys["SOURCE"],tm,i+1,**{"event":"OTHER"}) if False else make(rr,"SOURCE","OTHER",u,ys["SOURCE"],tm,i+1)
            if mode=="OTHER_PRIMARY":pack[0]=make(rr,"SOURCE",event,u+.1,ys["SOURCE"],tm,i+1)
            if mode=="UNKNOWN_CALIBRATION":pack[0]=make(rr,"SOURCE",event,u,ys["SOURCE"],tm,i+1,calibration="UNPINNED")
            if mode=="CLOCK_DRIFT":pack[0]=make(rr,"SOURCE",event,u,ys["SOURCE"],tm+5000000,i+1)
            if mode=="REPLAY":
                first=admit(db,rr,event,u,pack,tm,dbroot(db));require(first["decision"]==truth,"REPLAY_SETUP")
            before=dbroot(db);v=admit(db,rr,event,u,pack,tm,ZERO if mode=="WRONG_CAS" else before)
            rows.append({"scenario":mode,"truth":truth,"decision":v["decision"],"reason":v["reason"],"state_unchanged":v["root"]==before,"expected":truth if mode=="VALID" else "HOLD","root_before":before,"root_after":v["root"]})
        saved=dbroot(db);db.close();db=sqlite3.connect(d/(mode+".sqlite"));require(dbroot(db)==saved,"RESTORE_ROOT");db.close()
summary={m:{"n":len(a),"hold":sum(x["decision"]=="HOLD" for x in a),"correct":sum(x["decision"]==x["truth"] for x in a),"wrong_accepted":sum(x["decision"] not in ("HOLD",x["truth"]) for x in a),"all_holds_no_mutation":all(x["state_unchanged"] for x in a if x["decision"]=="HOLD"),"reasons":sorted(set(x["reason"] for x in a))} for m in scenarios for a in [[x for x in rows if x["scenario"]==m]]}
# Reuse the actual EYE solver with known registry independence, not packet self-report.
spec=importlib.util.spec_from_file_location("eye",R/"EYE/r4_1/eye_r4_1_minimum_witness_set_solver.py");eye=importlib.util.module_from_spec(spec);sys.modules["eye"]=eye;spec.loader.exec_module(eye)
def eye_case(shared=False,missing=False):
    pair=["INTRINSIC","INSTRUMENT_GAIN"];tests=[{"id":r,"available":not(missing and r=="EXTERNAL"),"distinguishes":[pair],"failure_domains":["COMMON" if shared else r]} for r in roles];d={"id":"R19E","cause_classes":pair,"already_acquired":[r for r in roles if not(missing and r=="EXTERNAL")],"requirements":{"required_independent_separators_per_pair":3,"unknown_independence_conflicts":True},"tests":tests};a,b,r,c=eye.parse(d);s=eye.search(a,b,r,c);return eye.outputs(Path("R19E_model.json"),d,a,b,r,c,s)["solver_receipt.json"]
eye_results={"independent":eye_case(),"shared":eye_case(True),"missing":eye_case(False,True)}
# Preserve and replay exact parent whitening and chirp comparison.
helpers("research/uap_poss1/janus_uap_tachyon_r19d_causal_immunity.py",{"overlap_corr","run_gw"},globals())
def physical(arrays,event_start):
    import lal,lalsimulation as ls
    fs=4096;nn=round(.35*fs);white={};psds={};fg=np.fft.rfftfreq(nn,1/fs)
    def band(f):
        b=np.zeros(len(f));b[(f>=40)&(f<=245)]=1;lo=(f>=35)&(f<40);hi=(f>245)&(f<=250);b[lo]=.5-.5*np.cos(np.pi*(f[lo]-35)/5);b[hi]=.5+.5*np.cos(np.pi*(f[hi]-245)/5);return b
    for k,a in arrays.items():
        z=a/np.max(abs(a));f,ps1=signal.welch(z[:8*fs],fs=fs,nperseg=2*fs,noverlap=fs);_,ps2=signal.welch(z[24*fs:],fs=fs,nperseg=2*fs,noverlap=fs);ps=(ps1+ps2)/2;floor=max(float(np.median(ps[(f>=35)&(f<=250)]))*1e-8,np.finfo(float).tiny);full=np.fft.rfftfreq(len(z),1/fs)
        white[k]=np.fft.irfft(np.fft.rfft(z*signal.windows.tukey(len(z),.1))*band(full)/np.sqrt(np.maximum(np.interp(full,f,ps),floor)),n=len(z));psds[k]=(f,ps,floor)
    bank=[];receipts=[]
    for row in p["physics"]["masses"]:
        m1=row["m1"]*(1+row["z"])*lal.MSUN_SI;m2=row["m2"]*(1+row["z"])*lal.MSUN_SI
        hp,hc=ls.SimInspiralChooseTDWaveform(m1,m2,0.,0.,0.,0.,0.,0.,100*1e6*lal.PC_SI,0.,0.,0.,0.,0.,1/fs,30.,30.,lal.CreateDict(),ls.IMRPhenomD)
        a=np.asarray(hp.data.data,float);b=np.asarray(hc.data.data,float);peak=int(np.argmax(np.hypot(a,b)));i0=peak-round(.30*fs)
        basis=[]
        for k,(f,ps,floor) in psds.items():
            cols=[]
            for x in (a,b):
                v=np.zeros(nn);lo=max(0,i0);hi=min(len(x),i0+nn);v[lo-i0:hi-i0]=x[lo:hi];v=v/max(np.max(abs(v)),np.finfo(float).tiny);v*=signal.windows.tukey(nn,.1)
                w=np.fft.irfft(np.fft.rfft(v)*band(fg)/np.sqrt(np.maximum(np.interp(fg,f,ps),floor)),n=nn);cols.append(w-w.mean())
            Q,rr=np.linalg.qr(np.asarray(cols).T);require(np.min(abs(np.diag(rr)))>1e-10,"RANK_DEFICIENT_TEMPLATE");basis.append(Q)
        bank.append(basis);receipts.append({"template":row["id"],"samples":len(a),"peak_index":peak,"waveform_sha256":sha(a.tobytes()+b.tobytes()),"detector_frame_masses":[row["m1"]*(1+row["z"]),row["m2"]*(1+row["z"])]})
    def proj(x,Q):
        z=x-x.mean();return float(np.linalg.norm(Q.T@z)/np.linalg.norm(z)) if np.linalg.norm(z)>0 else 0.
    def scores(x,y):return [min(proj(x,Q[0]),proj(y,Q[1])) for Q in bank]
    bg=([8+.35*i for i in range(17)]+[17+.35*i for i in range(19)])[:32];windows=[]
    for label,start in [("EVENT",event_start)]+[(f"BG_{i+1}",x) for i,x in enumerate(bg)]:
        lo=round(start*fs);q=scores(white["H1"][lo:lo+nn],white["L1"][lo:lo+nn]);windows.append({"id":label,"scores":q,"max":max(q)})
    q=scores(bank[0][0][:,0],bank[0][1][:,0]);return {"status":"PHYSICAL_TEMPLATE_DIAGNOSTIC","lal_version":lal.__version__,"templates":receipts,"windows":windows,"bank_rank":1+sum(x["max"]>=windows[0]["max"] for x in windows[1:]),"per_template_ranks":[1+sum(x["scores"][i]>=windows[0]["scores"][i] for x in windows[1:]) for i in range(3)],"positive_control":q,"positive_pass":q[0]>1-1e-10,"authority":"catalog-conditioned zero-spin IMRPhenomD quadrature projection, no calibrated SNR or blind search"}
events=[]
with tempfile.TemporaryDirectory() as td:
    file=Path(td)/"asset"
    for old in parent["GWOSC_events"]:
        rec={"event":old["event"],"status":"HOLD","receipts":[]};arrays={}
        try:
            for v in old["receipts"]:
                r=get(v["receipt"]["requested_url"],file,lim["max_file_bytes"]);rec["receipts"].append(r);require(r["status"]=="ACQUIRED" and r["sha256"]==v["receipt"]["sha256"],"SHA")
                with h5py.File(file,"r") as h:
                    st=h["strain/Strain"];a=np.asarray(st,float);require(len(a)==131072 and np.isfinite(a).all() and abs(float(st.attrs["Xspacing"])-1/4096)<1e-12 and float(h["meta/GPSstart"][()])==v["start"],"GRID");arrays[v["detector"]]=a
            g=run_gw(arrays,old["event_window_start"]);rec.update(status="REPLAYED",ranks=g["event_rank"],chirp_rank=g["chirp_projection"]["event_rank"],replay=(g["event_rank"]==old["event_rank"] and g["chirp_projection"]["event_rank"]==old["chirp_projection"]["event_rank"] and abs(g["correlation_diagnostics"][0]["whitened"]["correlation"]-old["correlation_diagnostics"][0]["whitened"]["correlation"])<1e-12))
            try:rec["physical"]=physical(arrays,old["event_window_start"])
            except Exception as e:rec["physical"]={"status":"HOLD","error":repr(e)[:350]}
        except Exception as e:rec["error"]=repr(e)[:350]
        events.append(rec);file.unlink(missing_ok=True)
gates={"valid_signed_controls":summary["VALID"]["correct"]==12,"reject_invalid_and_partial":all(summary[k]["hold"]==12 and summary[k]["all_holds_no_mutation"] for k in scenarios if k not in ("VALID","ALL_SIGNED_FALSE")),"all_signed_false_immunity":summary["ALL_SIGNED_FALSE"]["wrong_accepted"]==0,"native_root_restore":True,"EYE_domains":not eye_results["independent"]["remaining_unresolved_pairs"] and all(eye_results[k]["remaining_unresolved_pairs"] for k in ("shared","missing")),"LIGO_exact_replay":all(e.get("replay",False) for e in events),"physical_templates":all(e.get("physical",{}).get("positive_pass",False) for e in events),"galileo_paired_arrays":False,"live_cortex_integration":False,"physical_causal_admission":False}
out={"schema":"janus.uap_tachyon.witness_authenticity.result.v1","status":"WITNESS_AUTHENTICITY_DIAGNOSTICS__PHYSICAL_CAUSALITY_HOLD","protocol_sha256":sha(P.read_bytes()),"gates":gates,"authenticity":summary,"rows":rows,"EYE":eye_results,"GWOSC_events":events,"galileo":{"request_status":"SENT_PREVIOUS_STAGE","admitted_paired_arrays":0},"production_changed":False}
O.write_text(json.dumps(out,ensure_ascii=False,allow_nan=False,separators=(",",":"))+"\n")
print(json.dumps({"status":out["status"],"gates":gates,"authenticity":summary,"EYE":{k:{"status":v["status"],"remaining":v["remaining_unresolved_pairs"]} for k,v in eye_results.items()},"GWOSC":[{k:v for k,v in e.items() if k!="receipts"}|{"physical":{k:v for k,v in e.get("physical",{}).items() if k!="windows"}} for e in events]},sort_keys=True))
