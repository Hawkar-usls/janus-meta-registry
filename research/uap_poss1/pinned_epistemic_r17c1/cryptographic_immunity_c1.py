"""R1.7C.1: bounded signed certificates and finite proof witnesses in a toy formal theory."""
import base64,copy,hashlib,json,os,re,sqlite3,subprocess,tempfile
from pathlib import Path
H=Path(__file__).resolve().parent
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def enc(x):return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode()
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(p):
    b=p.read_bytes();return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
need(blob(H/"r1-7c1-fixtures.json")=="60e962d44280c2265550c5d9af3545f847746142","FIXTURES")
need(blob(H/"vault/r1-7b-checkpoint.json")=="c5b9d87d253b3432847c2a5f42318e552fcd8883","PARENT_PIN")
SPEC=json.loads((H/"r1-7c1-fixtures.json").read_text());NOW=SPEC["clock"];SCOPE=SPEC["scope"];CTX=SPEC["context"];RULES=SPEC["rules"];GROUNDS=SPEC["grounds"];ZERO="0"*64
def cmd(*args):
    return subprocess.run(["openssl",*map(str,args)],capture_output=True,timeout=10)
def checked(*args):
    r=cmd(*args);need(r.returncode==0,"OPENSSL");return r.stdout
def key(root,name):
    priv=root/(name+".pem");pub=root/(name+".pub")
    checked("genpkey","-algorithm","ED25519","-out",priv);checked("pkey","-in",priv,"-pubout","-out",pub)
    return priv,pub,sha(checked("pkey","-pubin","-in",pub,"-outform","DER"))
def sign(body,priv):
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/"msg";p.write_bytes(enc(body));sig=checked("pkeyutl","-sign","-inkey",priv,"-rawin","-in",p)
    return {"body":body,"digest":sha(enc(body)),"signature":base64.b64encode(sig).decode()}
def authentic(e,pub):
    if type(e) is not dict or set(e)!={"body","digest","signature"} or len(enc(e))>16384:return "REJECT_SCHEMA"
    raw=enc(e["body"])
    if e["digest"]!=sha(raw):return "REJECT_DIGEST"
    try:sig=base64.b64decode(e["signature"],validate=True)
    except (ValueError,TypeError):return "REJECT_SIGNATURE"
    if len(sig)!=64 or base64.b64encode(sig).decode()!=e["signature"]:return "REJECT_SIGNATURE"
    with tempfile.TemporaryDirectory() as d:
        p=Path(d);(p/"msg").write_bytes(raw);(p/"sig").write_bytes(sig)
        return "OK" if cmd("pkeyutl","-verify","-pubin","-inkey",pub,"-rawin","-in",p/"msg","-sigfile",p/"sig").returncode==0 else "REJECT_SIGNATURE"
def cid(e):return sha(enc(e))
def claim(n,pol=True,scope=SCOPE,context=CTX):
    return {"kind":"integer" if n in GROUNDS else "atom","name":n,"terms":GROUNDS.get(n,[]),"polarity":pol,"scope":scope,"context":context}
def sid(c):return sha(enc(c))
def norm(t):
    x=t.lstrip("+-").lstrip("0") or "0";return ("-" if t.startswith("-") and x!="0" else "")+x
def exact(c,independent=False):
    a,op,b=c["terms"]
    equal=int(a)==int(b) if independent else norm(a)==norm(b)
    return equal if op=="=" else not equal
def make(keys,n,nonce,signer="s1",rule=None,pol=True,rev=1,scope=SCOPE,context=CTX,pre=None,corrects=None):
    c=claim(n,pol,scope,context);rule_id=rule or "ground";premises=[sid(claim(x)) for x in RULES[rule]["premises"]] if rule else []
    b={"schema":"janus.epistemic.proof.cert.v1","statement":c,"rule":rule_id,"premises":premises if pre is None else pre,"evidence_sha256":sha(enc(RULES[rule] if rule else c)),"issuer":"SYNTHETIC_ISSUER","key_id":keys[signer][2],"registry_revision":rev,"issued_at":NOW,"expires_at":NOW+120,"nonce":format(nonce,"032x"),"corrects":corrects}
    return sign(b,keys[signer][0])
def registry(keys,rev,prev,active,signer="authority"):
    b={"schema":"janus.epistemic.registry.v1","revision":rev,"previous":prev,"effective":NOW+(rev-1)*10,"keys":{keys[k][2]:active[k] for k in ("s1","s2")},"authority":keys["authority"][2]}
    return sign(b,keys[signer][0])
def reg_ok(e,prev,pubs,authority):
    b=e["body"]
    return authentic(e,pubs[authority])=="OK" and set(b)=={"schema","revision","previous","effective","keys","authority"} and b["schema"]=="janus.epistemic.registry.v1" and b["authority"]==authority and type(b["revision"]) is int and b["revision"]==(1 if prev is None else prev["body"]["revision"]+1) and b["previous"]==(ZERO if prev is None else cid(prev)) and b["effective"]==(NOW if prev is None else prev["body"]["effective"]+10) and len(b["keys"])==2 and all(k in pubs and k!=authority and type(v) is bool for k,v in b["keys"].items()) and (prev is None or set(b["keys"])==set(prev["body"]["keys"]))
FIELDS={"schema","statement","rule","premises","evidence_sha256","issuer","key_id","registry_revision","issued_at","expires_at","nonce","corrects"}
def verify(e,regs,pubs,current=None):
    if type(e) is not dict or set(e)!={"body","digest","signature"} or type(e["body"]) is not dict or set(e["body"])!=FIELDS:return "REJECT_SCHEMA"
    b=e["body"];kid=b["key_id"]
    if b["schema"]!="janus.epistemic.proof.cert.v1" or b["issuer"]!="SYNTHETIC_ISSUER" or type(b["registry_revision"]) is not int or not re.fullmatch("[0-9a-f]{32}",b["nonce"]):return "REJECT_SCHEMA"
    reg=regs.get(b["registry_revision"])
    if reg is None:return "HOLD_REGISTRY"
    if kid not in reg["body"]["keys"] or kid not in pubs:return "HOLD_UNTRUSTED"
    sig=authentic(e,pubs[kid])
    if sig!="OK":return sig
    if not reg["body"]["keys"][kid] or (current is not None and not current["body"]["keys"].get(kid,False)):return "HOLD_REVOKED"
    now=NOW if current is None else current["body"]["effective"]
    if not reg["body"]["effective"]<=b["issued_at"]<=now<=b["expires_at"]:return "HOLD_TIME"
    c=b["statement"]
    if type(c) is not dict or type(c.get("polarity")) is not bool or c!=claim(c.get("name"),c["polarity"]) or c["name"] not in set(GROUNDS)|{"A","B","C","X","Y","Z"}:return "HOLD_BINDING"
    if b["corrects"] is not None and (type(b["corrects"]) is not str or not re.fullmatch("[0-9a-f]{64}",b["corrects"])):return "HOLD_BINDING"
    if b["rule"]=="ground":
        if c["kind"]!="integer" or b["premises"]!=[] or b["evidence_sha256"]!=sha(enc(c)):return "HOLD_RULE"
        return "ACCEPT_GROUND" if exact(c)==c["polarity"] else "HOLD_FALSE"
    rule=RULES.get(b["rule"])
    if rule is None or c!=claim(rule["conclusion"]) or b["premises"]!=[sid(claim(n)) for n in rule["premises"]] or b["evidence_sha256"]!=sha(enc(rule)) or b["corrects"] is not None:return "HOLD_RULE"
    return "ACCEPT_RULE"
def ingest(e,ledger,regs,pubs):
    status=verify(e,regs,pubs)
    if status not in ("ACCEPT_GROUND","ACCEPT_RULE"):return status
    b=e["body"];k=b["issuer"]+":"+b["nonce"];h=cid(e)
    if k in ledger:return "NOOP_REPLAY" if ledger[k]==h else "HOLD_REPLAY_CONFLICT"
    ledger[k]=h;return status
def derive(certs,regs,pubs,current):
    pool={cid(e):e for e in certs if verify(e,regs,pubs,current) in ("ACCEPT_GROUND","ACCEPT_RULE")}
    known={}
    for k,e in sorted(pool.items()):
        b=e["body"];s=sid(b["statement"])
        if b["rule"]=="ground" and s not in known:known[s]={"cert":k,"rank":0,"children":[]}
    # Breadth layers: a witness is selected only using previously grounded premises.
    for rank in range(1,len(pool)+1):
        old=dict(known);pending={}
        for k,e in sorted(pool.items()):
            b=e["body"];s=sid(b["statement"]);pre=b["premises"]
            if b["rule"]!="ground" and s not in old and s not in pending and all(x in old for x in pre):
                pending[s]={"cert":k,"rank":1+max(old[x]["rank"] for x in pre),"children":pre}
        if not pending:break
        known.update(pending)
    return known
def witness(known,n,pol=True):
    target=sid(claim(n,pol));out={}
    def visit(s):
        if s in out:return
        out[s]=known[s]
        for p in known[s]["children"]:visit(p)
    if target not in known:return None
    visit(target);return {"target":target,"nodes":out}
def check_witness(w,certs,regs,pubs,current,target):
    # Separate recursive validator, no use of derive() or its decisions.
    if w is None or w.get("target")!=target or set(w)!={"target","nodes"} or len(w["nodes"])>64:return False
    index={cid(e):e for e in certs};seen=set();visiting=set()
    def visit(s):
        if s in visiting:return False
        if s in seen:return True
        n=w["nodes"].get(s)
        if not n or set(n)!={"cert","rank","children"} or type(n["rank"]) is not int or not 0<=n["rank"]<=64:return False
        e=index.get(n["cert"])
        if not e:return False
        b=e["body"];c=b["statement"];reg=regs.get(b["registry_revision"]);kid=b["key_id"]
        if not reg or kid not in pubs or not reg["body"]["keys"].get(kid) or not current["body"]["keys"].get(kid) or authentic(e,pubs[kid])!="OK":return False
        if set(b)!=FIELDS or b["schema"]!="janus.epistemic.proof.cert.v1" or b["issuer"]!="SYNTHETIC_ISSUER" or not reg["body"]["effective"]<=b["issued_at"]<=current["body"]["effective"]<=b["expires_at"]:return False
        if c!=claim(c["name"],c["polarity"]) or sid(c)!=s or n["children"]!=b["premises"]:return False
        if b["rule"]=="ground":
            ok=c["name"] in GROUNDS and c["kind"]=="integer" and not n["children"] and n["rank"]==0 and b["evidence_sha256"]==sha(enc(c)) and exact(c,True)==c["polarity"]
            if ok:seen.add(s)
            return ok
        rule=RULES.get(b["rule"])
        if not rule or c!=claim(rule["conclusion"]) or b["premises"]!=[sid(claim(x)) for x in rule["premises"]] or b["evidence_sha256"]!=sha(enc(rule)) or not n["children"]:return False
        visiting.add(s)
        ok=all(p in w["nodes"] and w["nodes"][p]["rank"]<n["rank"] and visit(p) for p in n["children"])
        visiting.remove(s)
        if ok:ok=n["rank"]==1+max(w["nodes"][p]["rank"] for p in n["children"])
        if ok:seen.add(s)
        return ok
    return visit(target) and seen==set(w["nodes"])
def correction(old,new,regs,pubs):
    a=old["body"]["statement"];b=new["body"]["statement"]
    return verify(old,regs,pubs)=="HOLD_FALSE" and verify(new,regs,pubs)=="ACCEPT_GROUND" and new["body"]["corrects"]==cid(old) and {k:v for k,v in a.items() if k!="polarity"}=={k:v for k,v in b.items() if k!="polarity"} and a["polarity"] is not b["polarity"]
def mem(certs,reg,pubs,authority):
    db=sqlite3.connect(":memory:",isolation_level=None)
    db.execute("CREATE TABLE state(id INTEGER PRIMARY KEY, body TEXT)")
    db.execute("CREATE TABLE revisions(seq INTEGER PRIMARY KEY, body TEXT)")
    known=derive(certs,{1:reg},pubs,reg)
    s={"registries":[reg],"certificates":certs,"current":{k:{"status":"VERIFIED","witness":v} for k,v in known.items()},"sequence":1,"history":[]}
    db.execute("INSERT INTO state VALUES(1,?)",(enc(s).decode(),));return db
def snap(db):return json.loads(db.execute("SELECT body FROM state WHERE id=1").fetchone()[0])
def advance(db,e,pubs,authority,expected):
    db.execute("BEGIN IMMEDIATE")
    try:
        s=snap(db)
        if sha(enc(s))!=expected:db.rollback();return "HOLD_CAS"
        if not reg_ok(e,s["registries"][-1],pubs,authority):db.rollback();return "HOLD_REGISTRY"
        w=copy.deepcopy(s);w["registries"].append(e);regs={r["body"]["revision"]:r for r in w["registries"]}
        known=derive(w["certificates"],regs,pubs,e);cur={}
        for k in sorted(set(s["current"])|set(known)):
            old=s["current"].get(k)
            if k in known:cur[k]={"status":"VERIFIED","witness":known[k]}
            else:cur[k]={"status":"SUSPENDED","witness":None}
        w["current"]=cur;w["sequence"]+=1
        event={"sequence":w["sequence"],"prior_root":sha(enc(s)),"registry":cid(e),"changes":{k:{"before":s["current"].get(k),"after":v,"reason":"REVERIFIED" if s["current"].get(k,{}).get("status")=="SUSPENDED" and v["status"]=="VERIFIED" else "RELIANCE_RECOMPUTE"} for k,v in cur.items() if s["current"].get(k)!=v}}
        w["history"].append(event);db.execute("UPDATE state SET body=? WHERE id=1",(enc(w).decode(),));db.execute("INSERT INTO revisions VALUES(?,?)",(w["sequence"],enc(event).decode()));db.commit();return "COMMITTED"
    except BaseException:
        if db.in_transaction:db.rollback()
        raise
def main():
    need(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_RUN_ATTEMPT")=="1","SCOPE")
    need(SPEC["authorization"]["runs"]==1 and all(v is False for k,v in SPEC["authorization"].items() if k!="runs"),"AUTH")
    rows=[];evidence={}
    def report(i,ok,detail):
        r={"id":f"C{i:02}","pass":bool(ok),"detail":detail,"schema":"janus.epistemic.r1_7c1.case.v1"};rows.append(r);print(json.dumps(r,sort_keys=True),flush=True)
    with tempfile.TemporaryDirectory() as d:
        p=Path(d);keys={k:key(p,k) for k in ("s1","s2","unknown","authority")};pubs={v[2]:v[1] for v in keys.values()};authority=keys["authority"][2]
        r1=registry(keys,1,ZERO,{"s1":True,"s2":True});r2=registry(keys,2,cid(r1),{"s1":False,"s2":True});r3=registry(keys,3,cid(r2),{"s1":True,"s2":True})
        need(reg_ok(r1,None,pubs,authority) and reg_ok(r2,r1,pubs,authority) and reg_ok(r3,r2,pubs,authority),"REGISTRY_CHAIN")
        regs={1:r1,2:r2,3:r3}
        def V(e,cur=None):return verify(e,regs,pubs,cur)
        def E(n,i,**kw):return make(keys,n,i,**kw)
        g=E("G",1);h=E("H",2,signer="s2")
        def mutate(e,fn,rehash=False):
            m=copy.deepcopy(e);fn(m["body"])
            if rehash:m["digest"]=sha(enc(m["body"]))
            return m
        bad=copy.deepcopy(g);sig=bytearray(base64.b64decode(bad["signature"]));sig[0]^=1;bad["signature"]=base64.b64encode(sig).decode()
        report(1,V(g)=="ACCEPT_GROUND",V(g));report(2,V(bad)=="REJECT_SIGNATURE",V(bad))
        m=mutate(g,lambda b:b.update(nonce="f"*32));report(3,V(m)=="REJECT_DIGEST",V(m))
        m=mutate(g,lambda b:b.update(nonce="f"*32),True);report(4,V(m)=="REJECT_SIGNATURE",V(m))
        u=E("G",5,signer="unknown");report(5,V(u)=="HOLD_UNTRUSTED",V(u))
        report(6,V(g,r2)=="HOLD_REVOKED",V(g,r2))
        u=E("G",7,rev=99);report(7,V(u)=="HOLD_REGISTRY",V(u))
        ledger={};a=ingest(g,ledger,regs,pubs);b=ingest(g,ledger,regs,pubs);c=ingest(E("H",1,signer="s2"),ledger,regs,pubs)
        report(8,[a,b,c]==["ACCEPT_GROUND","NOOP_REPLAY","HOLD_REPLAY_CONFLICT"] and len(ledger)==1,[a,b,c])
        ga=E("A",9,rule="g_a",signer="s2");ab=E("B",10,rule="a_b",signer="s2");abc=E("C",11,rule="ab_c",signer="s2");ha=E("A",12,rule="h_a",signer="s2");ba=E("A",13,rule="b_a",signer="s2")
        xy=E("Y",14,rule="x_y");yx=E("X",15,rule="y_x");zz=E("Z",16,rule="z_z")
        def W(pool,n,cur=r1,pol=True):
            w=witness(derive(pool,regs,pubs,cur),n,pol)
            return w,check_witness(w,pool,regs,pubs,cur,sid(claim(n,pol)))
        pool=[g,ga,ab];w,ok=W(pool,"B");report(9,ok and len(w["nodes"])==3 and w["nodes"][w["target"]]["rank"]==2,{"rank":w["nodes"][w["target"]]["rank"],"nodes":len(w["nodes"])})
        pool2=pool+[abc];w,ok=W(pool2,"C");miss,_=W([g,ga,abc],"C");report(10,ok and miss is None,"AND both / missing B")
        alt=[h,ga,ha,ab];w,ok=W(alt,"B");report(11,ok and w["nodes"][sid(claim("A"))]["cert"]==cid(ha),"OR via H")
        w,_=W([ab],"B");report(12,w is None,"HOLD_MISSING")
        report(13,not derive([xy,yx],regs,pubs,r1),"UNRESOLVED");report(14,not derive([zz],regs,pubs,r1),"UNRESOLVED")
        seeded=pool+[ba];w,ok=W(seeded,"B");cyc=copy.deepcopy(w);cyc["nodes"][sid(claim("A"))]={"cert":cid(ba),"rank":3,"children":[sid(claim("B"))]}
        report(15,ok and not check_witness(cyc,seeded,regs,pubs,r1,w["target"]) and w["nodes"][sid(claim("A"))]["cert"]==cid(ga),{"finite_witness":w,"cyclic_rejected":True})
        evidence["finite_witness"]=w;evidence["seeded_certificates"]=seeded
        wrong=E("B",17,rule="g_a");false=E("F",18);badw=copy.deepcopy(w);badw["nodes"][w["target"]]["rank"]=0
        report(16,V(wrong)=="HOLD_RULE" and V(false)=="HOLD_FALSE" and not check_witness(badw,seeded,regs,pubs,r1,w["target"]),[V(wrong),V(false),"rank rejected"])
        report(17,V(g)=="ACCEPT_GROUND" and g["body"]["statement"]["scope"]==SCOPE and g["body"]["statement"]["context"]==CTX,"signed scope/context")
        m=mutate(g,lambda b:b["statement"].update(scope="OTHER"),True);u=E("G",19,scope="OTHER")
        report(18,V(m)=="REJECT_SIGNATURE" and V(u)=="HOLD_BINDING",[V(m),V(u)])
        m=mutate(g,lambda b:b["statement"].update(polarity=False),True);report(19,V(m)=="REJECT_SIGNATURE",V(m))
        u=E("G",20,context="OTHER");report(20,V(u)=="HOLD_BINDING",V(u))
        u=E("C",21,rule="ab_c",pre=[sid(claim("B")),sid(claim("A"))]);v=E("B",22,rule="g_a")
        report(21,V(u)==V(v)=="HOLD_RULE",[V(u),V(v)])
        old=copy.deepcopy(false);new=E("F",23,pol=False,corrects=cid(old));badlink=E("F",24,pol=False,corrects=ZERO)
        w,ok=W([old,new],"F",pol=False)
        report(22,correction(old,new,regs,pubs) and not correction(old,badlink,regs,pubs) and old==false and ok,{"original":cid(old),"correction":cid(new),"original_status":V(old),"new_status":V(new)})
        evidence["correction"]=[old,new]
        report(23,V(g)=="ACCEPT_GROUND" and V(g,r2)=="HOLD_REVOKED",[V(g),V(g,r2)])
        db=mem(pool,r1,pubs,authority);start=snap(db);a=advance(db,r2,pubs,authority,sha(enc(start)));s=snap(db)
        report(24,a=="COMMITTED" and all(s["current"][sid(claim(n))]["status"]=="SUSPENDED" for n in ("G","A","B")) and s["certificates"]==start["certificates"] and db.execute("SELECT count(*) FROM revisions").fetchone()[0]==1,"sole ground withdrawn")
        db2=mem(pool+[h,ha],r1,pubs,authority);a=advance(db2,r2,pubs,authority,sha(enc(snap(db2))));s2=snap(db2)
        w,ok=W(pool+[h,ha],"B",r2)
        report(25,a=="COMMITTED" and s2["current"][sid(claim("B"))]["status"]=="VERIFIED" and ok and w["nodes"][sid(claim("A"))]["cert"]==cid(ha),"alternative H remains")
        a=advance(db,r3,pubs,authority,sha(enc(s)));rest=snap(db);w,ok=W(pool,"B",r3)
        report(26,a=="COMMITTED" and ok and rest["current"][sid(claim("B"))]["status"]=="VERIFIED" and rest["history"][-1]["changes"][sid(claim("B"))]["reason"]=="REVERIFIED" and rest["history"][0]==s["history"][0],"authenticated restore")
        forged=registry(keys,4,cid(r3),{"s1":True,"s2":True},signer="unknown");wrongprev=registry(keys,4,ZERO,{"s1":True,"s2":True})
        results=[advance(db,x,pubs,authority,sha(enc(rest))) for x in (forged,wrongprev,r3)]
        report(27,results==["HOLD_REGISTRY"]*3 and snap(db)==rest and db.execute("SELECT count(*) FROM revisions").fetchone()[0]==2,results)
        report(28,exact(g["body"]["statement"],True) is True and s["current"][sid(claim("G"))]["status"]=="SUSPENDED" and V(g,r2)=="HOLD_REVOKED" and s["certificates"]==start["certificates"],"TRUE; reliance SUSPENDED; not REFUTED")
        evidence.update({"registries":[r1,r2,r3],"public_keys":{k:v.read_text() for k,v in pubs.items()},"authority_fingerprint":authority,"sole_support_history":rest,"alternative_support_history":s2})
        db.close();db2.close()
        raw=enc(evidence);need(b"PRIVATE KEY" not in raw and len(raw)<=262144,"EXPORT")
        out=Path(os.environ["RUNNER_TEMP"])/"r1-7c1-out";out.mkdir();(out/"proof-evidence.json").write_bytes(raw)
    passed=sum(r["pass"] for r in rows);need([r["id"] for r in rows]==[r["id"] for r in SPEC["cases"]],"ROSTER")
    result={"schema":"janus.epistemic.r1_7c1.result.v1","status":"ENGINEERING_PASS" if passed==28 else "ENGINEERING_FAIL","passed":passed,"total":28,"groups":{"crypto":sum(r["pass"] for r in rows[:8]),"finite_proof":sum(r["pass"] for r in rows[8:16]),"scope":sum(r["pass"] for r in rows[16:22]),"trust":sum(r["pass"] for r in rows[22:])},"rows":rows,"evidence_sha256":sha(raw),"run_id":int(os.environ["GITHUB_RUN_ID"]),"attempt":1,"head":os.environ["GITHUB_SHA"],"scope":"SYNTHETIC_FORMAL_V1","training":False,"G3":False,"production":False,"active_cortex_write":False,"external_anchor":False,"distributed_CAS":False}
    print(json.dumps(result,sort_keys=True),flush=True);need(passed==28,"EXAM_FAIL")
if __name__=="__main__":main()
