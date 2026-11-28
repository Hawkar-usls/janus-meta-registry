"""Synthetic revision exam. Graph certificates are mock tokens, never scientific facts."""
import base64,copy,io,json,os,runpy,sqlite3,subprocess,sys,tempfile,zipfile
from pathlib import Path
H=Path(__file__).resolve().parent
A=runpy.run_path(str(H/"durable_memory.py"))
enc,sha,blob,need,source=(A[k] for k in ("enc","sha","blob","need","source"))
T=A["T"]; NOW=A["NOW"]
for name,pin in {"durable_memory.py":"9f92c6506e4c528f02293e3a43a6ef4f626b8d04","r1-7b-fixtures.json":"a7c4b1adceb129bb46d10cb9e51748815281e492","vault/r1-7a-checkpoint.json":"0837d378bb48f592402176a89cab3ff1334b067b"}.items():need(blob(H/name)==pin,"PIN:"+name)
SCOPE="MOCK_SUPPORT_ONLY"
def parent(p):
    v=json.loads((H/"vault/r1-7a-checkpoint.json").read_text());z=base64.b64decode(v["zip_base64"],validate=True)
    need(len(z)==4178 and sha(z)=="a8957e5fdc30e63fb36e1b95b7421a4f0599829f3b0e58cc2dcfd7e6ca1d9649","PARENT_ZIP")
    with zipfile.ZipFile(io.BytesIO(z)) as f:
        need(f.namelist()==["checkpoint.json"] and f.getinfo("checkpoint.json").file_size<=262144,"ZIP");raw=f.read("checkpoint.json")
    need(sha(raw)=="60e29395e20cf3d7994b8acca58d263760a934ae6d2dcb35ccc1816ba2c98cba","PARENT_BYTES")
    c=json.loads(raw);need(enc(c)==raw and A["root"](c["state"])==v["root"]=="69174013a00f2e6f3c6de02140d24b9055656107d8d811748ddf0ee57f4699ab","PARENT_ROOT")
    pub=p/"parent.pub";pub.write_text(c["genesis"]["spaces"]["registry"]["public_pem"])
    A["replay"](c["genesis"],c["state"],pub);A["replay"](c["genesis"],c["older"],pub)
    return c,pub
def root(s):return sha(b"JANUS:R1.7B:ROOT\0"+enc(s))
def cert(kind,target,inputs,src=None):
    b={"scope":SCOPE,"kind":kind,"target":target,"inputs":sorted(inputs),"source":src}
    return {**b,"certificate":sha(enc(b))}
def valid(c):
    return c==cert(c["kind"],c["target"],c["inputs"],c["source"]) and c["scope"]==SCOPE
def derive(s):
    g=s["graph"];known={};proofs={}
    for _ in range(len(g["nodes"])+1):
        changed=False
        for k,c in sorted(g["proofs"].items()):
            need(valid(c) and c["target"] in g["nodes"] and set(c["inputs"])<=set(g["nodes"]),"GRAPH_BINDING")
            ok=(c["kind"]=="ground" and not c["inputs"] and g["sources"].get(c["source"]) is True) or (c["kind"]=="edge" and c["source"] is None and bool(c["inputs"]) and all(x in known for x in c["inputs"]))
            if ok and c["target"] not in known:
                known[c["target"]]=k;changed=True
        if not changed:break
    for k,c in sorted(g["proofs"].items()):
        if c["target"] in known and ((c["kind"]=="ground" and g["sources"].get(c["source"]) is True) or (c["kind"]=="edge" and all(x in known for x in c["inputs"]))):proofs.setdefault(c["target"],[]).append(k)
    return known,proofs
def revise(s,k,status,support,reason):
    old=s["current"].get(k)
    if old and old["status"]==status and old["support"]==support:return
    r={"id":k,"scope":SCOPE,"status":status,"support":support,"revision":1 if old is None else old["revision"]+1,"prior":sha(enc(old)) if old else "0"*64,"reason":"REVERIFIED" if old and old["status"]=="SUSPENDED" and status=="VERIFIED" else reason,"learning_authority":False}
    s["revisions"][k+":"+str(r["revision"])]=r;s["current"][k]=r
def migrate(c,registry,pem):
    return {"schema":"janus.epistemic.r1_7b.state.v1","parent_root":c["root"],"seq":c["state"]["seq"],"parent":c["state"],"graph":{"nodes":[],"sources":{},"proofs":{}},"current":{},"revisions":{},"registry_history":{"synthetic":registry,"public_pem":pem},"reports":{},"nonces":{},"history":[],"authority":{"training":False,"G3":False,"production":False,"active_cortex_write":False}}
def signed_check(s,e,pub):
    return A["verify_env"](e,s["registry_history"]["synthetic"],pub,NOW)
def transition(s,op,pub):
    if op.get("destination","SHADOW")!="SHADOW" or op.get("authorized",True) is not True:return "HOLD_AUTHORITY",s
    eid=op["event"];old=next((e for e in s["history"] if e["op"]["event"]==eid),None)
    if old:return ("NOOP" if old["op"]==op else "HOLD_CONFLICT"),s
    w=copy.deepcopy(s);g=w["graph"];kind=op["kind"]
    if kind=="graph":
        for n in op.get("nodes",[]):
            if n not in g["nodes"]:g["nodes"].append(n)
        g["nodes"].sort()
        for src,val in op.get("sources",{}).items():
            if type(val) is not bool:return "HOLD_BINDING",s
            g["sources"][src]=val
        for k,c in op.get("proofs",{}).items():
            if not valid(c) or c["target"] not in g["nodes"] or not set(c["inputs"])<=set(g["nodes"]):return "HOLD_BINDING",s
            if k in g["proofs"] and g["proofs"][k]!=c:return "HOLD_CONFLICT",s
            g["proofs"][k]=c
        known,proofs=derive(w)
        for n in g["nodes"]:
            old=w["current"].get(n);st="VERIFIED" if n in known else "SUSPENDED" if old and old["status"] in ("VERIFIED","SUSPENDED") else "UNRESOLVED"
            revise(w,n,st,proofs.get(n,[]),"GROUND_RECOMPUTE")
    elif kind=="report":
        env=op["envelope"];status,r=signed_check(w,env,pub)
        if status!="VERIFIED_FOR_STAGING":return "HOLD_PROVENANCE",s
        d=env["document"];claim=d["claim"];p=T["verify"](claim)
        if op["claim"]!=claim or op["scope"] not in ("SYNTHETIC_ONLY","SYNTHETIC_CORRECTION_V2"):return "HOLD_BINDING",s
        if op.get("proof")!=p["verified_evidence"]:return "HOLD_PROOF",s
        if A["compare"](claim)!=p["truth_status"]:return "HOLD_PROOF",s
        key=d["issuer"]+":"+d["nonce"];eh=sha(enc(env))
        if key in w["nonces"]:return ("NOOP" if w["nonces"][key]==eh else "HOLD_CONFLICT"),s
        st="UNRESOLVED" if p["truth_status"]=="UNRESOLVED" else "VERIFIED" if d["asserted_truth"]==(p["truth_status"]=="TRUE") else "REFUTED"
        rid=sha(enc({"claim":claim,"scope":op["scope"],"asserted":d["asserted_truth"]}))
        w["reports"][eh]={"envelope":env,"status":st,"proof":p["verified_evidence"],"scope":op["scope"],"id":rid,"learning_authority":False}
        w["nonces"][key]=eh
        revise(w,rid,st,[eh],"EXACT_REPORT")
    else:return "HOLD_BINDING",s
    w["seq"]+=1
    w["history"].append({"seq":w["seq"],"prior_root":root(s),"prior_event":sha(enc(s["history"][-1])) if s["history"] else "0"*64,"op":op})
    return "COMMITTED",w
def connect(p):
    d=sqlite3.connect(p,isolation_level=None,timeout=10);d.execute("PRAGMA synchronous=FULL");return d
def init(p,s):
    d=connect(p);d.executescript("CREATE TABLE state(id INTEGER PRIMARY KEY,body TEXT);CREATE TABLE history(seq INTEGER PRIMARY KEY,body TEXT);")
    d.execute("INSERT INTO state VALUES(1,?)",(enc({k:v for k,v in s.items() if k!="history"}).decode(),))
    d.executemany("INSERT INTO history VALUES(?,?)",[(e["seq"],enc(e).decode()) for e in s["history"]]);return d
def snap(d):
    s=json.loads(d.execute("SELECT body FROM state WHERE id=1").fetchone()[0]);s["history"]=[json.loads(x[0]) for x in d.execute("SELECT body FROM history ORDER BY seq")];return s
def commit(d,op,pub,expected,crash=0):
    d.execute("BEGIN IMMEDIATE")
    try:
        s=snap(d)
        if root(s)!=expected:d.rollback();return "HOLD_CAS"
        status,w=transition(s,op,pub)
        if status!="COMMITTED":d.rollback();return status
        d.execute("UPDATE state SET body=? WHERE id=1",(enc({k:v for k,v in w.items() if k!="history"}).decode(),))
        if crash==71:os._exit(71)
        e=w["history"][-1];d.execute("INSERT INTO history VALUES(?,?)",(e["seq"],enc(e).decode()))
        if crash==72:os._exit(72)
        d.commit()
        if crash==73:os._exit(73)
        return status
    except BaseException:
        if d.in_transaction:d.rollback()
        raise
def replay(g,s,pub):
    w=copy.deepcopy(g);need(len(s["history"])<=100,"BOUND")
    for e in s["history"]:
        status,w=transition(w,e["op"],pub);need(status=="COMMITTED" and w["history"][-1]==e,"EVENT_REPLAY")
    need(w==s,"REPLAY_STATE")
def producer():
    rows=[]
    def R(i,ok,detail):A["report"](rows,f"R{i:02}",ok,detail)
    with tempfile.TemporaryDirectory() as td:
        p=Path(td);cp,oldpub=parent(p);priv=p/"new.pem";pub=p/"new.pub"
        T["checked"]("genpkey","-algorithm","ED25519","-out",priv);T["checked"]("pkey","-in",priv,"-pubout","-out",pub)
        kid=T["key_fingerprint"](pub);reg={"schema":"janus.synthetic.trust.v1","keys":[{"issuer":T["ISSUER"],"key_id":kid,"not_before":NOW-200,"not_after":NOW+600,"revoked_at":None}]}
        g=migrate(cp,reg,pub.read_text());dbpath=p/"rev.sqlite";d=init(dbpath,g)
        def state():return snap(d)
        def apply(op):return commit(d,op,pub,root(state()))
        def graph(event,nodes=(),sources=None,proofs=None,**extra):return {"event":event,"kind":"graph","nodes":list(nodes),"sources":sources or {},"proofs":proofs or {},**extra}
        def ground(n,src):return cert("ground",n,[],src)
        def edge(n,*pre):return cert("edge",n,pre)
        def st(n):return state()["current"][n]["status"]
        def reportop(i,claim,pol=True,scope="SYNTHETIC_ONLY",**extra):
            doc={"schema":T["SCHEMA"],"issuer":T["ISSUER"],"key_id":kid,"context":T["CONTEXT"],"audience":T["AUDIENCE"],"claim":claim,"asserted_truth":pol,"nonce":format(i,"032x"),"issued_at":NOW-30,"expires_at":NOW+90}
            return {"event":"signed-"+str(i),"kind":"report","envelope":T["sign"](doc,priv),"claim":claim,"scope":scope,"proof":T["verify"](claim)["verified_evidence"],**extra}
        def lastreport(op):return state()["reports"][sha(enc(op["envelope"]))]["status"]
        apply(graph("init",["A"]));before=state();op=graph("ground",sources={"s1":True},proofs={"a1":ground("A","s1")})
        R(1,st("A")=="UNRESOLVED" and apply(op)=="COMMITTED" and st("A")=="VERIFIED","UNRESOLVED->VERIFIED")
        R(2,apply(graph("off",sources={"s1":False}))=="COMMITTED" and st("A")=="SUSPENDED","withdrawal")
        R(3,apply(graph("on",sources={"s1":True}))=="COMMITTED" and st("A")=="VERIFIED" and state()["current"]["A"]["reason"]=="REVERIFIED","restoration")
        q=reportop(4,"17 = 18");R(4,apply(q)=="COMMITTED" and lastreport(q)=="REFUTED","signed false")
        q2=reportop(5,"17 = 18",False,"SYNTHETIC_CORRECTION_V2");R(5,apply(q2)=="COMMITTED" and lastreport(q2)=="VERIFIED" and lastreport(q)=="REFUTED","scope linked by proposition; old retained")
        before=state();R(6,apply(q2)=="NOOP" and state()==before,"replay")
        parentstate=cp["state"];env=next(iter(parentstate["spaces"]["evidence"].values()))["envelope"];regs=parentstate["spaces"]["registry"]
        hist=A["verify_env"](env,regs["rev1"],oldpub,NOW)[0];revoked=A["verify_env"](env,regs["rev2"],oldpub,NOW+20)[0]
        R(7,hist=="VERIFIED_FOR_STAGING" and revoked=="KEY_REVOKED" and state()["parent"]==parentstate,[hist,revoked])
        apply(graph("off2",sources={"s1":False}))
        truths=all(A["compare"](next(iter([v["envelope"]["document"]["claim"] for k,v in parentstate["spaces"]["evidence"].items() if k in c["signed_evidence_ids"]])))=="TRUE" for c in parentstate["spaces"]["verified"].values())
        R(8,truths and st("A")=="SUSPENDED" and state()["parent"]["spaces"]["verified"]==parentstate["spaces"]["verified"],"independent arithmetic")
        apply(graph("alt",sources={"s1":True,"s2":True},proofs={"a2":ground("A","s2")}));prev=state()["current"]["A"];apply(graph("revoke1",sources={"s1":False}));now=state()["current"]["A"]
        R(9,now["status"]=="VERIFIED" and now["revision"]==prev["revision"]+1 and now["support"]==["a2"],now)
        before=state();R(10,apply(graph("unauth",sources={"s1":True},authorized=False))=="HOLD_AUTHORITY" and state()==before,"no mutation")
        q3=reportop(11,"P = NP");q4=reportop(111,"P = NP",False);apply(q3);apply(q4)
        R(11,lastreport(q3)==lastreport(q4)=="UNRESOLVED","both unresolved")
        R(12,all(c["status"]=="REFUTED" and c["proof_payload"]["result"] is False for c in parentstate["spaces"]["quarantine"].values()),"original refutation")
        before=state();bad=reportop(13,"30 = 30",proof={"result":False});R(13,apply(bad)=="HOLD_PROOF" and state()==before,"signed but invalid proof")
        bad=reportop(14,"30 = 30");bad["claim"]="31 = 31";bad2=reportop(114,"30 = 30",scope="OTHER")
        R(14,apply(bad)==apply(bad2)=="HOLD_BINDING" and state()==before,"claim+scope")
        apply(graph("chain",["B","C"],proofs={"b":edge("B","A"),"c":edge("C","B")}));good=all(st(n)=="VERIFIED" for n in "ABC");apply(graph("chain-off",sources={"s2":False}))
        R(15,good and all(st(n)=="SUSPENDED" for n in "ABC"),"chain withdrawal")
        apply(graph("diamond",["D","E"],{"s1":True,"sd":True},{"c2":edge("C","A"),"d":ground("D","sd"),"e1":edge("E","B","C"),"e2":edge("E","D")}));good=all(st(n)=="VERIFIED" for n in "ABCDE");apply(graph("diamond-off",sources={"s1":False}))
        R(16,good and all(st(n)=="SUSPENDED" for n in "ABC") and all(st(n)=="VERIFIED" for n in "DE"),"AND/OR")
        apply(graph("cycle",["X","Y","Z"],proofs={"x":edge("X","Y"),"y":edge("Y","X"),"z":edge("Z","Z")}))
        R(17,all(st(n)=="UNRESOLVED" for n in "XYZ"),"unseeded cycle/self loop")
        apply(graph("seed",sources={"sx":True},proofs={"seedx":ground("X","sx")}));good=st("X")==st("Y")=="VERIFIED";apply(graph("seed-off",sources={"sx":False}))
        R(18,good and st("X")==st("Y")=="SUSPENDED" and st("D")=="VERIFIED","seed withdrawal")
        s=state();R(19,s["parent"]==parentstate and s["revisions"]["A:1"]==before["revisions"]["A:1"] and s["revisions"]["A:1"]["status"]=="UNRESOLVED","prior revision and parent")
        def mutated(fn):
            m=copy.deepcopy(s);fn(m);return root(m)!=root(s)
        R(20,mutated(lambda m:m["revisions"]["A:1"].update(status="REFUTED")) and mutated(lambda m:next(iter(m["parent"]["spaces"]["evidence"].values())).update(verified_at=0)),"revision+evidence")
        R(21,mutated(lambda m:m["revisions"].pop("A:1")) and mutated(lambda m:m["graph"]["proofs"]["b"].update(inputs=["D"])),"delete+rewire")
        m=copy.deepcopy(s);m["history"][0]["op"]["event"]="rewritten"
        for i in range(1,len(m["history"])):m["history"][i]["prior_event"]=sha(enc(m["history"][i-1]))
        R(22,root(m)!=root(s),"rewritten chain vs pinned root")
        def launch(op,expected,crash=0):
            f=p/(op["event"]+".json");f.write_bytes(enc(op))
            return subprocess.Popen([sys.executable,"-I",str(Path(__file__).resolve()),"child",str(dbpath),str(pub),str(f),expected,str(crash)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        before=state();ops=[graph("race1",["J"]),graph("race2",["K"])];children=[launch(x,root(before)) for x in ops];rr=[]
        for ch in children:
            out,err=ch.communicate(timeout=20);rr.append(out.strip() if ch.returncode==0 else err[-200:])
        R(23,sorted(rr)==["COMMITTED","HOLD_CAS"] and state()["seq"]==before["seq"]+1,rr)
        for i,code in [(24,71),(25,72),(26,73)]:
            before=state();op=graph("crash"+str(i),["N"+str(i)]);ch=launch(op,root(before),code);out,err=ch.communicate(timeout=20);after=state()
            ok=ch.returncode==code and (after==before if code!=73 else after["seq"]==before["seq"]+1 and apply(op)=="NOOP" and state()==after)
            R(i,ok,{"exit":ch.returncode,"before":root(before),"after":root(after),"stderr":err[-200:]})
        before=state();R(31,lastreport(q)=="REFUTED" and lastreport(q3)=="UNRESOLVED" and apply(q2)=="NOOP" and apply(graph("live",destination="ACTIVE_CORTEX"))=="HOLD_AUTHORITY" and state()==before,"regression")
        protected=set(parentstate["spaces"]["verified"]);candidate=set(protected);candidate.remove(sorted(candidate)[0]);lost=protected-candidate
        R(32,len(lost)==1 and state()["parent"]==parentstate and all(v is False for v in state()["authority"].values()),{"decision":"REJECT_LOSS" if lost else "SHADOW_ONLY","lost":sorted(lost)})
        final=state();d.close();replay(g,final,pub)
        raw=enc({"schema":"janus.epistemic.r1_7b.checkpoint.v1","source":source(),"genesis":g,"state":final,"root":root(final)})
        need(len(raw)<=1048576 and b"PRIVATE KEY" not in raw,"EXPORT")
        out=Path(os.environ["RUNNER_TEMP"])/"r1-7b-out";out.mkdir();(out/"checkpoint.json").write_bytes(raw)
        result={"schema":"janus.epistemic.r1_7b.run_a.v1","source":source(),"passed":sum(r["pass"] for r in rows),"total":28,"rows":rows,"root":root(final),"parent_root":cp["root"],"sequence":final["seq"],"revision_count":len(final["revisions"]),"history_count":len(final["history"]),"checkpoint_sha256":sha(raw),"authority":final["authority"]}
        print(json.dumps(result,sort_keys=True),flush=True);need(len(rows)==28 and all(r["pass"] for r in rows),"A_FAIL")
def check(s,pin):
    if s is None or pin is None:return "HOLD_UNKNOWN"
    if s["seq"]<pin["sequence"]:return "HOLD_ROLLBACK"
    if s["seq"]!=pin["sequence"] or s.get("parent_root")!=pin["parent_root"] or root(s)!=pin["root"]:return "HOLD_CONFLICT"
    return "OK"
def restore():
    rows=[];p=Path(os.environ["RUNNER_TEMP"])/"r1-7b-restore";pin=json.loads((p/"anchor.json").read_text());run=json.loads((p/"run.json").read_text());art=json.loads((p/"artifact.json").read_text())
    need(source()["run_id"]!=pin["source"]["run_id"] and run["id"]==pin["source"]["run_id"] and run["head_sha"]==pin["source"]["head"] and run["run_attempt"]==1 and run["conclusion"]=="success","RUN")
    need(art["id"]==pin["artifact_id"] and art["workflow_run"]["id"]==run["id"] and art["workflow_run"]["head_sha"]==run["head_sha"] and art["digest"]=="sha256:"+pin["zip_sha256"] and not art["expired"],"ART")
    z=(p/"checkpoint.zip").read_bytes();need(len(z)<=1048576 and sha(z)==pin["zip_sha256"],"ZIP")
    with zipfile.ZipFile(io.BytesIO(z)) as f:
        need(f.namelist()==["checkpoint.json"] and f.getinfo("checkpoint.json").file_size<=1048576,"ZIP_SCHEMA");raw=f.read("checkpoint.json")
    c=json.loads(raw);need(enc(c)==raw and sha(raw)==pin["checkpoint_sha256"] and c["source"]==pin["source"],"CP")
    with tempfile.TemporaryDirectory() as td:
        t=Path(td);old,_=parent(t);g,s=c["genesis"],c["state"];pub=t/"new.pub";pub.write_text(g["registry_history"]["public_pem"])
        need(g==migrate(old,g["registry_history"]["synthetic"],pub.read_text()) and s["parent"]==old["state"],"MIGRATION")
        d=init(t/"restore.sqlite",s);actual=snap(d);d.close()
        A["report"](rows,"R27",actual==s and check(s,pin)=="OK" and c["root"]==pin["root"],{"parent_root":old["root"],"root":root(s)})
        replay(g,s,pub);A["report"](rows,"R28",all(v is False for v in s["authority"].values()),{"events":len(s["history"]),"revisions":len(s["revisions"]),"reports":len(s["reports"])})
        A["report"](rows,"R29",check(old["state"],pin)=="HOLD_ROLLBACK","older authentic")
        m=copy.deepcopy(s);m["current"]["A"]["status"]="REFUTED";w=copy.deepcopy(s);w["parent_root"]="f"*64
        A["report"](rows,"R30",check(m,pin)==check(w,pin)=="HOLD_CONFLICT" and check(None,pin)==check(s,None)=="HOLD_UNKNOWN","conflict and missing")
    print(json.dumps({"schema":"janus.epistemic.r1_7b.run_b.v1","source":source(),"parent":pin["source"],"passed":sum(r["pass"] for r in rows),"total":4,"rows":rows,"root":root(s),"authority":s["authority"]},sort_keys=True),flush=True);need(all(r["pass"] for r in rows),"B_FAIL")
if __name__=="__main__":
    mode=sys.argv[1]
    if mode=="child":
        path,pub,f,expected,crash=sys.argv[2:];d=connect(path);print(commit(d,json.loads(Path(f).read_text()),Path(pub),expected,int(crash)),flush=True);d.close()
    else:
        need(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_RUN_ATTEMPT")=="1","RUN_SCOPE");{"A":producer,"B":restore}[mode]()
