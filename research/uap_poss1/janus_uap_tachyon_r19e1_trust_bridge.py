"""R1.9E.1A: signed three-role registry bridge and provenance diagnostics.
Synthetic only. No live Cortex, distributed CAS or causal admission.
"""
import ast,base64,copy,hashlib,importlib.util,itertools,json,pathlib,sqlite3,subprocess,sys,tempfile
import numpy as np
from pathlib import Path
R=Path(__file__).resolve().parent
U=R.parents[1]/"registry/uap"
P=U/"JANUS-UAP-TACHYON-R1.9E.1-EPISTEMIC-TRUST-CONTRACT-2026-11-29-v1.0.json"
O=U/"JANUS-UAP-TACHYON-R1.9E.1A-TRUST-BRIDGE-RESULT-2026-11-29-v1.0.json"
contract=json.loads(P.read_text())
def pin(path,h):
    if subprocess.check_output(["git","hash-object",str(path)],text=True).strip()!=h:raise RuntimeError("PIN")
for f,h in contract["native"]["pins"].items():pin(R/"pinned_epistemic_r17c1"/f,h)
pin(R/"pinned_epistemic_r12_provenance.py","9c5ef648475fe084df639eb8bb172365b51b34d2")
pin(R/"pinned_epistemic_r17a_durable_memory.py","9f92c6506e4c528f02293e3a43a6ef4f626b8d04")
spec=importlib.util.spec_from_file_location("native_c1",R/"pinned_epistemic_r17c1/cryptographic_immunity_c1.py")
c1=importlib.util.module_from_spec(spec);spec.loader.exec_module(c1)
def extract(path,names):
    tree=ast.parse(path.read_text());fs=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names]
    if {n.name for n in fs}!=names:raise RuntimeError("FUNCTION_PIN")
    exec(compile(ast.Module(body=fs,type_ignores=[]),str(path),"exec"),globals())
extract(R/"pinned_epistemic_r12_provenance.py",{"enc","digest","openssl","checked","key_fingerprint","sign"})
pin(R/"janus_uap_tachyon_r19e_witness_authenticity.py","97336c7fe2e64fc4665d1933eab0b9b56f9705b9")
extract(R/"janus_uap_tachyon_r19e_witness_authenticity.py",{"sha","dig","require","verify","make","vote"})
roles=("SOURCE","GAIN","EXTERNAL");N=129
ZERO="0"*64
NS=("verified","hypotheses","quarantine","history","nonce","evidence","registry","authorization")
extract(R/"pinned_epistemic_r17a_durable_memory.py",{"root","empty"})
def signed_registry(keys,authority,previous,active):
    rev=1 if previous is None else previous["body"]["revision"]+1
    body={"schema":"janus.epistemic.registry.v1","revision":rev,"previous":ZERO if previous is None else c1.cid(previous),"effective":c1.NOW+(rev-1)*10,"keys":{keys[r][2]:active[r] for r in roles},"authority":authority[2]}
    return c1.sign(body,authority[0])
def registry_ok(e,previous,pubs,authority):
    try:
        b=e["body"];old=None if previous is None else previous["body"]
        return c1.authentic(e,pubs[authority])=="OK" and set(b)=={"schema","revision","previous","effective","keys","authority"} and b["schema"]=="janus.epistemic.registry.v1" and b["authority"]==authority and type(b["revision"]) is int and b["revision"]==(1 if old is None else old["revision"]+1) and b["previous"]==(ZERO if old is None else c1.cid(previous)) and type(b["effective"]) is int and b["effective"]==(c1.NOW if old is None else old["effective"]+10) and len(b["keys"])==3 and all(k in pubs and k!=authority and type(v) is bool for k,v in b["keys"].items()) and (old is None or set(b["keys"])==set(old["keys"]))
    except (KeyError,TypeError,ValueError):return False
def manifest(reg,keys,authority,mode="independent"):
    nodes={};bindings={}
    for r in roles:
        bindings[keys[r][2]]=r+":instrument"
        nodes[r+":instrument"]={"parents":[r+":origin"],"resources":[r+":hardware",r+":clock",r+":calibration"]}
        nodes[r+":origin"]={"parents":[],"resources":[r+":origin"]}
    if mode=="shared":nodes["EXTERNAL:instrument"]["parents"]=["SOURCE:origin"]
    if mode=="unknown":nodes["EXTERNAL:instrument"]["parents"]=["UNKNOWN"]
    if mode=="cycle":nodes["EXTERNAL:origin"]["parents"]=["EXTERNAL:instrument"]
    if mode=="shared_calibration":nodes["EXTERNAL:instrument"]["resources"][-1]="SOURCE:calibration"
    return c1.sign({"schema":"janus.synthetic.provenance.graph.v1","registry":c1.cid(reg),"complete":True,"bindings":bindings,"nodes":nodes},authority[0])
def provenance(m,reg,pubs,authority):
    require(c1.authentic(m,pubs[authority])=="OK","PROVENANCE_SIGNATURE")
    b=m["body"];require(set(b)=={"schema","registry","complete","bindings","nodes"} and b["schema"]=="janus.synthetic.provenance.graph.v1" and b["registry"]==c1.cid(reg) and b["complete"] is True and set(b["bindings"])==set(reg["body"]["keys"]),"PROVENANCE_BINDING")
    nodes=b["nodes"];require(type(nodes) is dict and len(nodes)<=64,"PROVENANCE_SCHEMA")
    def visit(n,stack):
        require(n in nodes and n not in stack,"PROVENANCE_UNKNOWN_OR_CYCLE")
        d=nodes[n];require(set(d)=={"parents","resources"} and type(d["parents"]) is list and type(d["resources"]) is list and all(isinstance(x,str) and x for x in d["parents"]+d["resources"]) and d["resources"],"PROVENANCE_SCHEMA")
        result={"node:"+n}|{"resource:"+x for x in d["resources"]}
        for parent in d["parents"]:result|=visit(parent,stack|{n})
        return result
    paths={k:visit(n,set()) for k,n in b["bindings"].items()}
    require(all(not (a&b) for a,b in itertools.combinations(paths.values(),2)),"DEPENDENCY")
    return {k:sorted(v) for k,v in paths.items()}
def wrap(packet,reg,m,priv):
    return c1.sign({"schema":"janus.synthetic.registry_bound_measurement.v1","packet":dig(packet),"registry":c1.cid(reg),"provenance":c1.cid(m)},priv)
def newdb(path,reg,m):
    db=sqlite3.connect(path,isolation_level=None);db.execute("PRAGMA synchronous=FULL");db.execute("CREATE TABLE state(body TEXT NOT NULL)")
    st=empty({"chain":[reg],"manifest":m},{});db.execute("INSERT INTO state VALUES(?)",(enc(st).decode(),));return db
def snap(db):return json.loads(db.execute("SELECT body FROM state").fetchone()[0])
def transaction(db,expected,change):
    db.execute("BEGIN IMMEDIATE");s=snap(db);before=root(s)
    try:
        require(before==expected,"CAS");out=change(s);s["predecessor"]=before;s["seq"]+=1
        db.execute("UPDATE state SET body=?",(enc(s).decode(),));db.commit();return {"status":"COMMITTED","detail":out,"root":root(s)}
    except Exception as e:
        db.rollback();return {"status":"HOLD","detail":str(e),"root":root(snap(db))}
def admit(db,expected,rr,pubs,authority,event,u,pack,tm):
    def change(s):
        sp=s["spaces"];reg=sp["registry"]["chain"][-1];m=sp["registry"]["manifest"]
        previous=None
        for revision in sp["registry"]["chain"]:
            require(registry_ok(revision,previous,pubs,authority),"REGISTRY_CHAIN");previous=revision
        provenance(m,reg,pubs,authority);require(len(pack)==3,"MISSING")
        checked_rows=[]
        for packet,w in pack:
            role=packet["document"]["role"];kid=rr[role]["fingerprint"]
            require(reg["body"]["keys"].get(kid) is True,"REVOKED")
            require(c1.authentic(w,pubs[kid])=="OK" and w["body"]=={"schema":"janus.synthetic.registry_bound_measurement.v1","packet":dig(packet),"registry":c1.cid(reg),"provenance":c1.cid(m)},"REGISTRY_BINDING")
            checked_rows.append(verify(packet,rr,event,u,tm,sp["nonce"],sp["authorization"]))
        require(set(x[0] for x in checked_rows)==set(roles),"ROLES")
        times=[x[2]["time_ns"] for x in checked_rows];require(max(times)-min(times)+2*max(x[2]["uncertainty_ns"] for x in checked_rows)<=4000000,"SYNC")
        votes=[vote(u,a,role) for role,a,d in checked_rows];require(votes[0] is not None and len(set(votes))==1,"CONTRADICTION")
        ids=[]
        for (role,a,d),(packet,w) in zip(checked_rows,pack):
            eid=c1.cid(w);ids.append(eid);sp["nonce"][role+":"+d["nonce"]]=eid;sp["authorization"][role]=d["seq"];sp["evidence"][eid]={"packet":packet,"binding":w}
        sp["hypotheses"][event]={"status":"VERIFIED_SYNTHETIC","decision":votes[0],"evidence":ids,"keys":sorted(reg["body"]["keys"]),"dependencies":[]}
        sp["history"][str(s["seq"]+1)]={"event":event,"registry":c1.cid(reg),"evidence":ids,"decision":votes[0]}
        return votes[0]
    return transaction(db,expected,change)
def derive_child(db,expected,parent,child):
    def change(s):
        hs=s["spaces"]["hypotheses"];require(child not in hs and hs[parent]["status"]=="VERIFIED_SYNTHETIC","PARENT")
        hs[child]={"status":"VERIFIED_SYNTHETIC","decision":hs[parent]["decision"],"evidence":[],"keys":[],"dependencies":[parent]}
        return child
    return transaction(db,expected,change)
def revise(db,expected,e,m,pubs,authority):
    def change(s):
        sp=s["spaces"];old=sp["registry"]["chain"][-1];require(registry_ok(e,old,pubs,authority),"REGISTRY_CHAIN")
        provenance(m,e,pubs,authority);sp["registry"]["chain"].append(e);sp["registry"]["manifest"]=m
        hs=sp["hypotheses"];changed=[]
        for k,v in hs.items():
            if v["status"]=="VERIFIED_SYNTHETIC" and (any(not e["body"]["keys"].get(x,False) for x in v["keys"]) or (not v["dependencies"] and old["body"]["keys"]!=e["body"]["keys"])):
                v["status"]="SUSPENDED";changed.append(k)
        for _ in range(len(hs)):
            for k,v in hs.items():
                if v["status"]=="VERIFIED_SYNTHETIC" and any(hs[x]["status"]!="VERIFIED_SYNTHETIC" for x in v["dependencies"]):
                    v["status"]="SUSPENDED";changed.append(k)
        sp["history"][str(s["seq"]+1)]={"registry":c1.cid(e),"suspended":sorted(changed),"prior_root":root_before}
        return sorted(changed)
    root_before=expected
    return transaction(db,expected,change)
def main():
    rows=[]
    def record(name,ok,detail):rows.append({"case":name,"pass":bool(ok),"detail":detail})
    with tempfile.TemporaryDirectory() as td:
        d=Path(td);keys={r:c1.key(d,r) for r in roles};authority=c1.key(d,"authority");other=c1.key(d,"other")
        pubs={v[2]:v[1] for v in [*keys.values(),authority,other]};rr={r:{"priv":k[0],"pub":k[1],"fingerprint":k[2],"calibration":"CAL-"+r} for r,k in keys.items()}
        yes=dict.fromkeys(roles,True);no={**yes,"SOURCE":False};r1=signed_registry(keys,authority,None,yes);r2=signed_registry(keys,authority,r1,no);r3=signed_registry(keys,authority,r2,yes)
        record("signed_chain",registry_ok(r1,None,pubs,authority[2]) and registry_ok(r2,r1,pubs,authority[2]) and registry_ok(r3,r2,pubs,authority[2]),"three stable keys")
        bad=c1.sign(r2["body"],other[0]);record("forged_registry",not registry_ok(bad,r1,pubs,authority[2]),"wrong authority")
        bad=c1.sign({**r2["body"],"previous":ZERO},authority[0]);record("wrong_predecessor",not registry_ok(bad,r1,pubs,authority[2]),"signed wrong predecessor")
        record("rollback",not registry_ok(r1,r2,pubs,authority[2]),"old registry")
        m1=manifest(r1,keys,authority);m2=manifest(r2,keys,authority);m3=manifest(r3,keys,authority)
        rng=np.random.default_rng(19051);seq=0
        def pack(reg,m,event,truth,false_count=0):
            nonlocal seq
            seq+=1;tm=100000000000+seq*1000000000;t=np.linspace(0,1,N);u=.6+.8*(.5+.5*np.sin(np.pi*t));one=np.ones(N);out=[]
            for i,r in enumerate(roles):
                tr=truth^(i<false_count);y=((u if tr==0 else one) if r!="GAIN" else (one if tr==0 else u))+rng.normal(0,.025,N)
                packet=make(rr,r,event,u,y,tm,seq,nonce=event+":"+r+":"+str(seq));out.append((packet,wrap(packet,reg,m,keys[r][0])))
            return u,out,tm
        for mode in ("shared","unknown","cycle","shared_calibration","forged"):
            m=manifest(r1,keys,authority,mode if mode!="forged" else "independent")
            if mode=="forged":m=c1.sign(m["body"],other[0])
            db=newdb(d/(mode+".db"),r1,m);u,pk,tm=pack(r1,m,mode,0);b=root(snap(db));v=admit(db,b,rr,pubs,authority[2],mode,u,pk,tm)
            record(mode,v["status"]=="HOLD" and v["root"]==b,v);db.close()
        stats={}
        for mode,fc in (("independent",0),("one_signed_false",1),("two_signed_false",2),("hidden_common_cause",3)):
            db=newdb(d/(mode+".db"),r1,m1);cases=[]
            for i in range(12):
                event=mode+str(i);truth=i%2;u,pk,tm=pack(r1,m1,event,truth,fc);b=root(snap(db));v=admit(db,b,rr,pubs,authority[2],event,u,pk,tm);cases.append((truth,v))
            stats[mode]={"correct":sum(v["status"]=="COMMITTED" and v["detail"]==truth for truth,v in cases),"wrong":sum(v["status"]=="COMMITTED" and v["detail"]!=truth for truth,v in cases),"hold":sum(v["status"]=="HOLD" for truth,v in cases)}
            expected={"independent":(12,0,0),"one_signed_false":(0,0,12),"two_signed_false":(0,0,12),"hidden_common_cause":(0,12,0)}[mode]
            record(mode,tuple(stats[mode].values())==expected,stats[mode]);db.close()
        db=newdb(d/"revision.db",r1,m1);u,pk,tm=pack(r1,m1,"event",0);v=admit(db,root(snap(db)),rr,pubs,authority[2],"event",u,pk,tm);record("initial",v["status"]=="COMMITTED",v)
        for par,child in (("event","derived1"),("derived1","derived2")):require(derive_child(db,root(snap(db)),par,child)["status"]=="COMMITTED","DERIVE")
        b=root(snap(db));v=revise(db,ZERO,r2,m2,pubs,authority[2]);record("stale_cas",v["status"]=="HOLD" and v["root"]==b,v)
        old_evidence=copy.deepcopy(snap(db)["spaces"]["evidence"]);v=revise(db,b,r2,m2,pubs,authority[2]);record("transitive_revoke",v["status"]=="COMMITTED" and v["detail"]==["derived1","derived2","event"] and snap(db)["spaces"]["evidence"]==old_evidence,v)
        u,pk,tm=pack(r2,m2,"revoked",1);b=root(snap(db));v=admit(db,b,rr,pubs,authority[2],"revoked",u,pk,tm);record("revoked_measurement",v["status"]=="HOLD" and v["root"]==b,v)
        v=revise(db,b,r3,m3,pubs,authority[2]);record("restore_not_auto",v["status"]=="COMMITTED" and all(x["status"]=="SUSPENDED" for x in snap(db)["spaces"]["hypotheses"].values()),v)
        u,pk,tm=pack(r1,m1,"old_binding",0);b=root(snap(db));v=admit(db,b,rr,pubs,authority[2],"old_binding",u,pk,tm);record("old_binding",v["status"]=="HOLD" and v["root"]==b,v)
        u,pk,tm=pack(r3,m3,"fresh",0);v=admit(db,root(snap(db)),rr,pubs,authority[2],"fresh",u,pk,tm);record("fresh_after_restore",v["status"]=="COMMITTED",v)
        b=root(snap(db));db.close();db=sqlite3.connect(d/"revision.db");record("restart_root",root(snap(db))==b,b);db.close()
    ok=all(x["pass"] for x in rows)
    out={"schema":"janus.uap_tachyon.epistemic_trust.bridge.result.v1","status":"BRIDGE_DIAGNOSTIC_PASS__FULL_STAGE_HOLD" if ok else "BRIDGE_DIAGNOSTIC_FAIL__HOLD","contract_sha256":sha(P.read_bytes()),"passed":sum(x["pass"] for x in rows),"total":len(rows),"rows":rows,"hidden_common_cause_immunity":False,"physics_lag_exam":False,"alternate_proof_in_measurement_graph":False,"reverify_historical_measurement":False,"production":False,"live_cortex_write":False}
    O.write_text(json.dumps(out,indent=2,allow_nan=False)+"\n");print(json.dumps(out,sort_keys=True));require(ok,"BRIDGE_EXAM")
if __name__=="__main__":main()
