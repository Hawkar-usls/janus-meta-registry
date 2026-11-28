"""Bounded synthetic durable memory; no live model/Cortex interfaces."""
import copy, hashlib, json, os, sqlite3, subprocess, sys, tempfile, runpy, zipfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
def need(x,m):
    if not x: raise RuntimeError(m)
def blob(p):
    b=p.read_bytes();return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def enc(x):return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode()
def sha(x):return hashlib.sha256(x).hexdigest()
need(blob(HERE/"r1-7a-fixtures.json")=="eae6bc798ee6c032da085e8c677959d29063adee","FIXTURE_PIN")
SPEC=json.loads((HERE/"r1-7a-fixtures.json").read_text())
PINS={**SPEC["dependencies"],"epistemic-verification-r1-1/evidence_verifier.py":"f8caae663d38b34c3454118600af7fd3309af905"}
for name,h in PINS.items():need(blob(HERE.parent/name)==h,"DEPENDENCY:"+name)
T=runpy.run_path(str(HERE.parent/"epistemic-verification-r1-3/trust_memory.py"))
NOW=SPEC["clock"]
NS=("verified","hypotheses","quarantine","history","nonce","evidence","registry","authorization")
ZERO="0"*64
def root(s):
    return sha(b"JANUS:R1.7A:ROOT\0"+enc({"schema":s["schema"],"seq":s["seq"],"reserve_rev":s["reserve_rev"],"predecessor":s["predecessor"],"components":{n:sha(enc(s["spaces"][n])) for n in NS}}))
def empty(reg,auth):
    s={"schema":"janus.epistemic.crystal.state.v1","seq":0,"reserve_rev":0,"predecessor":ZERO,"spaces":{n:{} for n in NS}}
    s["spaces"]["registry"]=reg;s["spaces"]["authorization"]=auth;return s
def connect(path):
    db=sqlite3.connect(path,timeout=10,isolation_level=None)
    db.execute("PRAGMA synchronous=FULL")
    return db
def init(path,s,reverse=False):
    db=connect(path);db.executescript("CREATE TABLE meta(k TEXT PRIMARY KEY,v TEXT NOT NULL);CREATE TABLE records(ns TEXT,k TEXT,v TEXT,PRIMARY KEY(ns,k));")
    for k in ("schema","seq","reserve_rev","predecessor"):db.execute("INSERT INTO meta VALUES(?,?)",(k,enc(s[k]).decode()))
    items=[(n,k,enc(v).decode()) for n in NS for k,v in s["spaces"][n].items()]
    db.executemany("INSERT INTO records VALUES(?,?,?)",list(reversed(items)) if reverse else items)
    return db
def snap(db):
    s={k:json.loads(v) for k,v in db.execute("SELECT k,v FROM meta")};s["spaces"]={n:{} for n in NS}
    for n,k,v in db.execute("SELECT ns,k,v FROM records"):s["spaces"][n][k]=json.loads(v)
    return s
def put(db,n,k,v):
    db.execute("INSERT INTO records VALUES(?,?,?) ON CONFLICT(ns,k) DO UPDATE SET v=excluded.v",(n,k,enc(v).decode()))
def compare(claim):
    # Separate implementation: normalized signed decimal digit strings, no int conversion.
    a,op,b=claim.split()
    if a in ("P","NP") and b in ("P","NP"):return "UNRESOLVED"
    def norm(t):
        neg=t.startswith("-");d=t.lstrip("+-").lstrip("0") or "0"
        return ("-" if neg and d!="0" else "")+d
    equal=norm(a)==norm(b)
    return "TRUE" if equal==(op=="=") else "FALSE"
def verify_env(env,reg,pub,now):
    claim=env["document"]["claim"];kid=env["document"]["key_id"]
    return T["verify_doc"](env,claim,reg,sha(enc(reg)),{kid:pub},now)
def classify(env,reg,pub,fault=False):
    status,r=verify_env(env,reg,pub,NOW)
    if status!="VERIFIED_FOR_STAGING":return status,None
    v=T["verify"](r["claim"]);other=compare(r["claim"])
    if fault:other="FALSE" if other=="TRUE" else "TRUE"
    if other!=v["truth_status"]:return "HOLD_VERIFIER_DISAGREEMENT",None
    p=v["proposition"];a,b=sorted((p["left"],p["right"]))
    prop={"left":a,"operator":p["operator"],"right":b,"domain":"integer" if type(a) is int else "symbolic"}
    cid=sha(enc({"proposition":prop,"scope":"SYNTHETIC_ONLY","context":T["CONTEXT"]}))
    eid=sha(enc(env))
    state="UNRESOLVED" if other=="UNRESOLVED" else ("VERIFIED" if r["asserted_truth"]==(other=="TRUE") else "REFUTED")
    crystal={"schema":"janus.epistemic.crystal.v1","crystal_id":cid,"canonical_proposition":prop,"scope":"SYNTHETIC_ONLY","context":T["CONTEXT"],"verified_polarity_or_null":(other=="TRUE") if state=="VERIFIED" else None,"status":state,"revision":1,"proof_method":"EXACT_INTEGER_COMPARISON" if other!="UNRESOLVED" else None,"proof_payload":v["verified_evidence"],"signed_evidence_ids":[eid],"registry_revision":1,"verification_clock_type":"SYNTHETIC","verified_at":NOW,"verifier_code_pins":PINS,"prior_revision_hash":ZERO,"decision_reason":state,"learning_authority":False}
    return state,(crystal,eid)
def admit(db,env,pub,expected,crash=0,destination="SHADOW",auth=None,fault=False):
    if destination!="SHADOW":return "HOLD_AUTHORITY"
    db.execute("BEGIN IMMEDIATE")
    try:
        before=snap(db);br=root(before)
        if br!=expected:db.rollback();return "HOLD_CAS"
        reg=before["spaces"]["registry"]["rev1"]
        if auth is not None:
            entry=before["spaces"]["authorization"].get(auth)
            if not entry or entry["used"] or entry["request"]!=sha(enc(env)):db.rollback();return "HOLD_AUTHORITY"
        status,result=classify(env,reg,pub,fault)
        if result is None:db.rollback();return status
        c,eid=result;nk=env["document"]["issuer"]+":"+env["document"]["nonce"]
        if nk in before["spaces"]["nonce"]:db.rollback();return "NOOP_REPLAY"
        ns={"VERIFIED":"verified","UNRESOLVED":"hypotheses","REFUTED":"quarantine"}[status]
        # Each admitted record is an immutable evidence-linked crystal; no revision in A.
        ck=c["crystal_id"] if ns=="verified" else eid
        if ck in before["spaces"][ns]:db.rollback();return "NOOP_DUPLICATE"
        ops=[[ns,ck,c],["evidence",eid,{"envelope":env,"registry_revision":1,"verified_at":NOW}],["nonce",nk,eid]]
        if auth is not None:ops.append(["authorization",auth,{**entry,"used":True}])
        for n,k,v in ops:put(db,n,k,v)
        if crash==71:os._exit(71)
        seq=before["seq"]+1;rev=before["reserve_rev"]+int(ns=="verified")
        prev=before["spaces"]["history"].get(str(seq-1))
        event={"seq":seq,"previous_root":br,"previous_event":sha(enc(prev)) if prev else ZERO,"ops":ops,"reserve_revision":rev}
        put(db,"history",str(seq),event)
        for k,v in (("seq",seq),("reserve_rev",rev)):db.execute("UPDATE meta SET v=? WHERE k=?",(str(v),k))
        new=root(snap(db));need(new!=br,"ROOT_NO_CHANGE")
        if crash==72:os._exit(72)
        db.commit()
        if crash==73:os._exit(73)
        return status
    except BaseException:
        if db.in_transaction:db.rollback()
        raise
def replay(genesis,s,pub):
    work=copy.deepcopy(genesis)
    need(s["seq"]<=64 and len(s["spaces"]["history"])==s["seq"],"HISTORY_BOUND")
    for i in range(1,s["seq"]+1):
        e=s["spaces"]["history"][str(i)];prev=work["spaces"]["history"].get(str(i-1))
        need(e["seq"]==i and e["previous_root"]==root(work) and e["previous_event"]==(sha(enc(prev)) if prev else ZERO),"HISTORY_LINK")
        need(len(e["ops"]) in (3,4),"DELTA")
        n,k,c=e["ops"][0];en,ek,ev=e["ops"][1];nn,nk,nv=e["ops"][2]
        status,result=classify(ev["envelope"],work["spaces"]["registry"]["rev1"],pub)
        need(result is not None and result==(c,ek) and en=="evidence" and nn=="nonce" and nv==ek and nk==ev["envelope"]["document"]["issuer"]+":"+ev["envelope"]["document"]["nonce"] and n=={"VERIFIED":"verified","UNRESOLVED":"hypotheses","REFUTED":"quarantine"}[status] and k==(c["crystal_id"] if n=="verified" else ek),"EVIDENCE_REPLAY")
        need(ev["registry_revision"]==1 and ev["verified_at"]==NOW and all(key not in work["spaces"][space] for space,key,_ in e["ops"][:3]),"REPLAY_DUPLICATE")
        if len(e["ops"])==4:
            an,ak,av=e["ops"][3];old=work["spaces"]["authorization"].get(ak)
            need(an=="authorization" and old is not None and old["used"] is False and old["request"]==sha(enc(ev["envelope"])) and av=={**old,"used":True},"AUTH_REPLAY")
        for space,key,value in e["ops"]:work["spaces"][space][key]=value
        work["spaces"]["history"][str(i)]=e;work["seq"]=i
        work["reserve_rev"]+=int(n=="verified")
        need(e["reserve_revision"]==work["reserve_rev"],"REVISION")
    need(work==s,"REPLAY_STATE")
def report(rows,id,ok,detail):
    rows.append({"id":id,"pass":bool(ok),"detail":detail})
    print(json.dumps(rows[-1],sort_keys=True),flush=True)
def source():return {"run_id":int(os.environ["GITHUB_RUN_ID"]),"attempt":int(os.environ["GITHUB_RUN_ATTEMPT"]),"head":os.environ["GITHUB_SHA"]}
def producer():
    rows=[]
    out=Path(os.environ["RUNNER_TEMP"])/"r1-7a-out";out.mkdir()
    with tempfile.TemporaryDirectory() as d:
        p=Path(d);priv=p/"key.pem";pub=p/"key.pub";dbpath=p/"memory.sqlite"
        T["checked"]("genpkey","-algorithm","ED25519","-out",priv);T["checked"]("pkey","-in",priv,"-pubout","-out",pub)
        kid=T["key_fingerprint"](pub)
        def doc(claim,nonce):
            return T["sign"]({"schema":T["SCHEMA"],"issuer":T["ISSUER"],"key_id":kid,"context":T["CONTEXT"],"audience":T["AUDIENCE"],"claim":claim,"asserted_truth":True,"nonce":format(nonce,"032x"),"issued_at":NOW-30,"expires_at":NOW+90},priv)
        reg1={"schema":"janus.synthetic.trust.v1","keys":[{"issuer":T["ISSUER"],"key_id":kid,"not_before":NOW-200,"not_after":NOW+600,"revoked_at":None}]}
        reg2=copy.deepcopy(reg1);reg2["keys"][0]["revoked_at"]=NOW+10
        authenv=doc("29 = 29",21)
        genesis=empty({"rev1":reg1,"rev2":reg2,"public_pem":pub.read_text()},{"test-once":{"request":sha(enc(authenv)),"used":False}})
        db=init(dbpath,genesis)
        def apply(env,**kw):return admit(db,env,pub,root(snap(db)),**kw)
        a=doc("17 = 17",1);b=doc("P = NP",2);c=doc("17 = 18",3)
        r=apply(a);s=snap(db);report(rows,"D01",r=="VERIFIED" and len(s["spaces"]["verified"])==1 and next(iter(s["spaces"]["evidence"].values()))["envelope"]==a,r)
        older=copy.deepcopy(s)
        r=apply(b);report(rows,"D02",r=="UNRESOLVED" and len(snap(db)["spaces"]["hypotheses"])==1 and snap(db)["reserve_rev"]==1,r)
        r=apply(c);report(rows,"D03",r=="REFUTED" and len(snap(db)["spaces"]["quarantine"])==1 and snap(db)["reserve_rev"]==1,r)
        s=snap(db);h=root(s);changes={}
        for n in NS:
            m=copy.deepcopy(s);m["spaces"][n]["test-mutation"]={"changed":True};changes[n]=root(m)!=h
        report(rows,"D04",all(changes.values()),changes)
        d2=init(p/"reverse.sqlite",s,True);report(rows,"D05",root(snap(d2))==h,"reverse insertion");d2.close()
        db.close();db=connect(dbpath);report(rows,"D06",snap(db)==s,"reopen")
        def launch(env,expected,crash=0):
            fp=p/(env["document"]["nonce"]+".json");fp.write_bytes(enc(env))
            return subprocess.Popen([sys.executable,"-I",str(Path(__file__).resolve()),"child",str(dbpath),str(pub),str(fp),expected,str(crash)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        for id,code,num in (("D07",71,7),("D08",72,8),("D09",73,9)):
            e=doc(f"{num} = {num}",num);before=snap(db);child=launch(e,root(before),code);stdout,stderr=child.communicate(timeout=20);after=snap(db)
            if code==73:
                outcome=apply(e);ok=child.returncode==code and after["seq"]==before["seq"]+1 and len(after["spaces"]["history"])==len(before["spaces"]["history"])+1 and outcome=="NOOP_REPLAY" and snap(db)==after
            else:ok=child.returncode==code and after==before
            report(rows,id,ok,{"exit":child.returncode,"before":root(before),"after":root(after),"stderr":stderr[-200:]})
        before=snap(db);oldroot=root(before);r=apply(doc("NP = P",10));mid=snap(db)
        stale=admit(db,doc("10 = 10",11),pub,oldroot)
        report(rows,"D10",r=="UNRESOLVED" and mid["reserve_rev"]==before["reserve_rev"] and root(mid)!=oldroot and stale=="HOLD_CAS" and snap(db)==mid,stale)
        before=snap(db);children=[launch(doc(f"{i} = {i}",i),root(before)) for i in (12,13)]
        results=[]
        for child in children:
            stdout,stderr=child.communicate(timeout=20);results.append(stdout.strip() if child.returncode==0 else "ERROR:"+stderr[-200:])
        after=snap(db);report(rows,"D11",sorted(results)==["HOLD_CAS","VERIFIED"] and after["seq"]==before["seq"]+1 and len(after["spaces"]["history"])==len(before["spaces"]["history"])+1,results)
        s=snap(db);h=root(s)
        def tamper(n,delete=False):
            m=copy.deepcopy(s);k=next(iter(m["spaces"][n]))
            if delete:del m["spaces"][n][k]
            else:m["spaces"][n][k]={"tampered":True}
            return root(m)!=h
        report(rows,"D12",tamper("verified") and tamper("evidence"),"verified+evidence")
        for id,n in (("D13","hypotheses"),("D14","quarantine"),("D15","nonce")):report(rows,id,tamper(n),n)
        report(rows,"D16",tamper("history") and tamper("history",True),"edit+delete")
        first=apply(authenv,auth="test-once");before=snap(db);second=apply(authenv,auth="test-once")
        report(rows,"D21",first=="VERIFIED" and second=="HOLD_AUTHORITY" and snap(db)==before and before["spaces"]["authorization"]["test-once"]["used"] is True,[first,second])
        before=snap(db);results=[apply(doc("31 = 31",22),destination=x) for x in ("ACTIVE_CORTEX","TRAINING")]
        report(rows,"D22",results==["HOLD_AUTHORITY"]*2 and snap(db)==before,results)
        old=verify_env(a,reg1,pub,NOW)[0];current=verify_env(a,reg2,pub,NOW+20)[0]
        report(rows,"D23",old=="VERIFIED_FOR_STAGING" and current=="KEY_REVOKED" and snap(db)==before,[old,current])
        r=apply(doc("30 = 30",24),fault=True);report(rows,"D24",r=="HOLD_VERIFIER_DISAGREEMENT" and snap(db)==before,r)
        final=snap(db);db.close();replay(genesis,final,pub);replay(genesis,older,pub)
        cp={"schema":"janus.epistemic.r1_7a.checkpoint.v1","source":source(),"genesis":genesis,"older":older,"state":final,"root":root(final),"older_root":root(older),"production":False,"training":False,"active_cortex_write":False}
        raw=enc(cp);need(len(raw)<=262144 and b"PRIVATE KEY" not in raw,"EXPORT_BOUND")
        (out/"checkpoint.json").write_bytes(raw)
        result={"schema":"janus.epistemic.r1_7a.run_a.v1","source":source(),"passed":sum(r["pass"] for r in rows),"total":20,"rows":rows,"checkpoint_sha256":sha(raw),"root":root(final),"sequence":final["seq"],"reserve_revision":final["reserve_rev"],"older_root":root(older),"predecessor":final["predecessor"],"production":False,"training":False,"active_cortex_write":False}
        print(json.dumps(result,sort_keys=True),flush=True)
        need(len(rows)==20 and all(r["pass"] for r in rows),"A_HOLD")
def child():
    path,pub,env,expected,crash=sys.argv[2:];db=connect(path)
    print(admit(db,json.loads(Path(env).read_text()),Path(pub),expected,int(crash)),flush=True);db.close()
def restore():
    rows=[];rootdir=Path(os.environ["RUNNER_TEMP"])/"r1-7a-restore"
    anchor=json.loads((rootdir/"anchor.json").read_text());meta=json.loads((rootdir/"artifact.json").read_text());run=json.loads((rootdir/"run.json").read_text())
    need(source()["run_id"]!=anchor["source"]["run_id"] and run["id"]==anchor["source"]["run_id"] and run["run_attempt"]==anchor["source"]["attempt"] and run["head_sha"]==anchor["source"]["head"] and run["conclusion"]=="success","RUN_PIN")
    need(meta["id"]==anchor["artifact_id"] and meta["workflow_run"]["id"]==run["id"] and meta["workflow_run"]["head_sha"]==run["head_sha"] and meta["digest"]=="sha256:"+anchor["zip_sha256"] and not meta["expired"],"ARTIFACT_PIN")
    zp=rootdir/"checkpoint.zip";need(zp.stat().st_size<=262144 and sha(zp.read_bytes())==anchor["zip_sha256"],"ZIP_PIN")
    with zipfile.ZipFile(zp) as z:
        need(z.namelist()==["checkpoint.json"] and z.getinfo("checkpoint.json").file_size<=262144,"ZIP_SCHEMA");raw=z.read("checkpoint.json")
    cp=json.loads(raw);need(enc(cp)==raw and sha(raw)==anchor["checkpoint_sha256"] and cp["source"]==anchor["source"],"CHECKPOINT_PIN")
    need(cp["production"] is False and cp["training"] is False and cp["active_cortex_write"] is False,"SCOPE")
    s=cp["state"];g=cp["genesis"];older=cp["older"]
    def check(candidate,pin):
        if candidate is None or pin is None:return "HOLD"
        if candidate["seq"]<pin["sequence"]:return "HOLD_ROLLBACK"
        if candidate["seq"]!=pin["sequence"] or root(candidate)!=pin["root"] or candidate["predecessor"]!=pin["predecessor"]:return "HOLD_CONFLICT"
        return "OK"
    need(check(s,anchor)=="OK" and root(s)==cp["root"] and root(older)==cp["older_root"]==anchor["older_root"],"ROOT_PIN")
    with tempfile.TemporaryDirectory() as d:
        p=Path(d);pub=p/"public.pem";pub.write_text(g["spaces"]["registry"]["public_pem"])
        replay(g,s,pub);replay(g,older,pub)
        db=init(p/"restored.sqlite",s,True);restored=snap(db);db.close()
        report(rows,"D17",restored==s and root(restored)==anchor["root"],{"records":{n:len(s["spaces"][n]) for n in NS},"root":root(s)})
        report(rows,"D18",check(older,anchor)=="HOLD_ROLLBACK",{"older":older["seq"],"final":s["seq"]})
        bad=copy.deepcopy(s);bad["spaces"]["nonce"]["tamper"]="fake";wrong=copy.deepcopy(s);wrong["predecessor"]="f"*64
        report(rows,"D19",check(bad,anchor)==check(wrong,anchor)=="HOLD_CONFLICT","same sequence and wrong predecessor")
        report(rows,"D20",check(None,anchor)==check(s,None)=="HOLD","missing pin/checkpoint")
    print(json.dumps({"schema":"janus.epistemic.r1_7a.run_b.v1","source":source(),"parent":anchor["source"],"passed":sum(r["pass"] for r in rows),"total":4,"rows":rows,"root":root(s),"production":False,"training":False,"active_cortex_write":False},sort_keys=True),flush=True)
    need(all(r["pass"] for r in rows),"B_HOLD")
if __name__=="__main__":
    mode=sys.argv[1]
    if mode=="child":child()
    else:
        need(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_RUN_ATTEMPT")=="1","RUN_SCOPE")
        {"A":producer,"B":restore}[mode]()
