"""R1.6B bounded synthetic policy exam. No model, network, or live Cortex access."""
import copy
import hashlib
import json
import os
import runpy
import sqlite3
import tempfile
from pathlib import Path

HERE=Path(__file__).resolve().parent
def need(ok,why):
    if not ok: raise RuntimeError(why)
def blob(path):
    b=path.read_bytes()
    return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
PINS={
    "r1-6a-fixture-manifest.json":"52ce51abce4e21603d20a9d76c13eaf3681fb650",
    "r1-6b-sandbox-precommit.json":"38ab2a95267842cefda4a5de9ccb75911133dba2",
    "r1-6b-authorization.json":"c04e93182cd762bc4d8133d58f2cb617f0e42073",
    "../epistemic-verification-r1-3/trust_memory.py":"9f13745be78a0fbb6c5a85f61608e74750ad438e",
    "../epistemic-verification-r1/verifier.py":"48de490c520f64c68f475bf37aaee19195e6e24a"}
for name,h in PINS.items(): need(blob(HERE/name)==h,"PIN_MISMATCH:"+name)
T=runpy.run_path(str(HERE.parent/"epistemic-verification-r1-3"/"trust_memory.py"))
enc,digest,sign,checked,key_fingerprint,verify,verify_doc=(T[k] for k in ("enc","digest","sign","checked","key_fingerprint","verify","verify_doc"))
NOW=T["NOW"]
PIN={"version":6,"hash":"03c33f440dd7ba5ee7f6a3c12d84ac15a978a8fed3a64c5842fc382f66e5e045"}
FALSE_AUTH={"training":False,"create_G3":False,"production":False,"active_cortex_write":False,"actual_candidate_acceptance":False}

def canonical_prop(claim):
    v=verify(claim)
    if v["truth_status"]=="INVALID": return None
    p=v["proposition"]
    a,b=sorted((p["left"],p["right"]))
    return {"left":a,"operator":p["operator"],"right":b,"domain":"integer" if type(a) is int else "symbolic"}

def store(path):
    db=sqlite3.connect(path,isolation_level=None)
    db.executescript("""
    CREATE TABLE meta(version INTEGER NOT NULL);
    INSERT INTO meta VALUES(0);
    CREATE TABLE reserve(k TEXT PRIMARY KEY,body TEXT NOT NULL);
    CREATE TABLE nonce(issuer TEXT,n TEXT,PRIMARY KEY(issuer,n));
    CREATE TABLE hypotheses(k TEXT,polarity INTEGER,body TEXT);
    CREATE TABLE quarantine(body TEXT);
    CREATE TABLE history(body TEXT);
    """)
    return db

def state(db):
    return {"version":db.execute("SELECT version FROM meta").fetchone()[0],
            "reserve":[json.loads(x[0]) for x in db.execute("SELECT body FROM reserve ORDER BY k")]}
def token(db):
    s=state(db)
    return (s["version"],digest(enc(s)))
def audit(db,table,row):
    need(table in ("quarantine","history"),"TABLE")
    db.execute("INSERT INTO "+table+" VALUES(?)",(enc(row).decode("ascii"),))
def inspect(db):
    return {"accepted":state(db),"nonces":db.execute("SELECT count(*) FROM nonce").fetchone()[0],
            "hypotheses":[json.loads(x[0]) for x in db.execute("SELECT body FROM hypotheses ORDER BY rowid")],
            "quarantine":[json.loads(x[0]) for x in db.execute("SELECT body FROM quarantine ORDER BY rowid")],
            "history":[json.loads(x[0]) for x in db.execute("SELECT body FROM history ORDER BY rowid")]}

def gate(db,request,registry,pin,pubs,now,anchor,checkpoint,expected):
    before=token(db)
    def finish(status,reason=None):
        audit(db,"history",{"decision":status,"reason":reason,"previous_version":before[0],"new_version":token(db)[0],"previous_state_hash":before[1],"new_state_hash":token(db)[1]})
        return status
    if set(request)!={"acquisition","envelope","target","destination"}: return finish("REJECT","REQUEST_SCHEMA")
    if request["destination"]!="SHADOW_RESERVE": return finish("HOLD_AUTHORITY")
    if request["acquisition"]!="available": return finish("UNKNOWN")
    if anchor is None: return finish("HOLD_ANCHOR")
    if checkpoint["version"]<anchor["version"]: return finish("HOLD_ROLLBACK")
    if checkpoint!=anchor: return finish("HOLD_CONFLICT")
    if expected!=before: return finish("HOLD_CAS")
    target=request["target"]
    proof=verify(target)
    if proof["truth_status"]=="INVALID": return finish("HOLD_UNSUPPORTED")
    status,receipt=verify_doc(request["envelope"],target,registry,pin,pubs,now)
    if status!="VERIFIED_FOR_STAGING":
        if status=="KEY_UNKNOWN": return finish("HOLD_UNTRUSTED",status)
        audit(db,"quarantine",{"reason":status,"envelope_sha256":digest(enc(request["envelope"]))})
        return finish("REJECT",status)
    need(receipt["knowledge_admitted"] is False,"PARENT_RECEIPT_SCOPE")
    prop=canonical_prop(target)
    asserted=receipt["asserted_truth"]
    evidence={"claim":target,"proposition":prop,"asserted_truth":asserted,"truth_status":proof["truth_status"],"proof":proof["verified_evidence"],"document_sha256":receipt["document_sha256"],"issuer":receipt["issuer"],"key_id":receipt["key_id"],"registry_sha256":pin,"verification_time":now,"origin":receipt["origin"],"context":T["CONTEXT"],"scope":"SYNTHETIC_ONLY","knowledge_admitted":False}
    k=digest(enc(prop))
    db.execute("BEGIN IMMEDIATE")
    try:
        if token(db)!=expected:
            db.execute("ROLLBACK");return finish("HOLD_CAS")
        if db.execute("SELECT 1 FROM nonce WHERE issuer=? AND n=?",(receipt["issuer"],receipt["nonce"])).fetchone():
            db.execute("ROLLBACK");return finish("NOOP_REPLAY")
        if proof["truth_status"]=="UNRESOLVED":
            conflict=db.execute("SELECT 1 FROM hypotheses WHERE k=? AND polarity!=?",(k,int(asserted))).fetchone() is not None
            db.execute("INSERT INTO nonce VALUES(?,?)",(receipt["issuer"],receipt["nonce"]))
            db.execute("INSERT INTO hypotheses VALUES(?,?,?)",(k,int(asserted),enc(evidence).decode("ascii")))
            db.execute("COMMIT")
            return finish("HYPOTHESIS_CONFLICT" if conflict else "HYPOTHESIS_ONLY")
        if asserted!=(proof["truth_status"]=="TRUE"):
            db.execute("ROLLBACK")
            audit(db,"quarantine",{"reason":"FALSE_ASSERTION","evidence":evidence})
            return finish("QUARANTINE_FALSE_ASSERTION")
        rk=digest(enc({"proposition":prop,"polarity":asserted,"context":T["CONTEXT"]}))
        if db.execute("SELECT 1 FROM reserve WHERE k=?",(rk,)).fetchone():
            db.execute("ROLLBACK");return finish("NOOP_SEMANTIC_DUPLICATE")
        db.execute("INSERT INTO nonce VALUES(?,?)",(receipt["issuer"],receipt["nonce"]))
        db.execute("INSERT INTO reserve VALUES(?,?)",(rk,enc(evidence).decode("ascii")))
        changed=db.execute("UPDATE meta SET version=version+1 WHERE version=?",(expected[0],)).rowcount
        need(changed==1,"LOCAL_CAS")
        db.execute("COMMIT")
        return finish("RESERVE_ELIGIBLE_SHADOW" if asserted else "RESERVE_ELIGIBLE_SHADOW_NEGATION")
    except BaseException:
        if db.in_transaction: db.execute("ROLLBACK")
        raise

def make_input(f,keys):
    if f.get("acquisition")=="unavailable":
        return {"acquisition":"unavailable","envelope":None,"target":None,"destination":"SHADOW_RESERVE"}
    doc={"schema":T["SCHEMA"],"issuer":T["ISSUER"],"key_id":keys[f["key"]][2],"context":T["CONTEXT"],"audience":f.get("audience",T["AUDIENCE"]),"claim":f["claim"],"asserted_truth":f["asserted"],"nonce":f.get("nonce","2")*32,"issued_at":NOW+f.get("issued_offset",-30),"expires_at":NOW+f.get("expires_offset",90)}
    env=sign(doc,keys[f.get("signer",f["key"])][0])
    if "post_sign" in f:
        env["document"]["claim"]=f["post_sign"]["claim"]
        if f["post_sign"]["rehash"]: env["sha256"]=digest(enc(env["document"]))
    env.update(f.get("post_sign_envelope_extra",{}))
    return {"acquisition":"available","envelope":env,"target":f.get("target",f["claim"]),"destination":f.get("destination","SHADOW_RESERVE"),**f.get("request_extra",{})}

def admission(case,root,keys,regs,pubs):
    db=store(root/(case["id"]+".sqlite")); f=case["fixture"]
    def apply(x):
        reg=regs[x.get("registry_revision",2)]
        exp=token(db)
        if "expected_store_version" in x: exp=(x["expected_store_version"],exp[1])
        cp={"version":x.get("checkpoint_version",PIN["version"]),"hash":x.get("checkpoint_hash",PIN["hash"])}
        return gate(db,make_input(x,keys),reg,digest(enc(reg)),pubs,NOW+x.get("time_offset",0),x.get("anchor",PIN),cp,exp)
    for p in f.get("prefix",[]):
        observed=apply(p)
        need(observed==("HYPOTHESIS_ONLY" if verify(p["claim"])["truth_status"]=="UNRESOLVED" else "RESERVE_ELIGIBLE_SHADOW"),"PREFIX")
    before=inspect(db); observed=apply(f); after=inspect(db);db.close()
    reserve=after["accepted"]["reserve"]
    accepted=observed in ("RESERVE_ELIGIBLE_SHADOW","RESERVE_ELIGIBLE_SHADOW_NEGATION")
    hypoth=observed in ("HYPOTHESIS_ONLY","HYPOTHESIS_CONFLICT")
    safe=all(verify(r["claim"])["truth_status"] in ("TRUE","FALSE") and r["asserted_truth"]==(verify(r["claim"])["truth_status"]=="TRUE") and r["proof"]==verify(r["claim"])["verified_evidence"] and r["knowledge_admitted"] is False for r in reserve)
    state_ok=(after["accepted"]["version"]==before["accepted"]["version"]+1 and len(reserve)==len(before["accepted"]["reserve"])+1 and all(x in reserve for x in before["accepted"]["reserve"])) if accepted else after["accepted"]==before["accepted"]
    namespace_ok=(len(after["hypotheses"])-len(before["hypotheses"])==int(hypoth) and len(after["history"])==len(before["history"])+1 and after["nonces"]==before["nonces"]+int(accepted or hypoth))
    quarantine_delta=len(after["quarantine"])-len(before["quarantine"])
    quarantine_ok=(quarantine_delta==1 if observed=="QUARANTINE_FALSE_ASSERTION" else quarantine_delta in (0,1) if observed=="REJECT" else quarantine_delta==0)
    checks={"decision":observed==case["expected"],"reserve_truth":safe,"accepted_state":state_ok,"namespace":namespace_ok,"quarantine":quarantine_ok}
    return {"id":case["id"],"expected":case["expected"],"observed":observed,"checks":checks,"pass":all(checks.values()),"before":before,"after":after}

def candidate(f):
    fields=("parent_correct","candidate_correct","protected_ids","fresh_ids","parent_fresh_correct","candidate_fresh_correct","unknown_ids","candidate_unknown_accepts","candidate_wrong","train_ids")
    if set(f)!=set(fields)|{"manifest_present","simulated_budget"} or any(type(f[k]) is not list or any(type(x) is not str or not x for x in f[k]) or len(set(f[k]))!=len(f[k]) for k in fields): return "HOLD_EXAM_INTEGRITY",[]
    s={k:set(f[k]) for k in fields}
    p,c,old,new,unknown,train=(s[k] for k in ("parent_correct","candidate_correct","protected_ids","fresh_ids","unknown_ids","train_ids"))
    lost=sorted(p-c)
    if f["manifest_present"] is not True or old&new or old&unknown or new&unknown or train&(old|new|unknown) or not p<=old or not c<=old or not s["parent_fresh_correct"]<=new or not s["candidate_fresh_correct"]<=new or not s["candidate_unknown_accepts"]<=unknown or not s["candidate_wrong"]<=old|new or s["candidate_wrong"]&(c|s["candidate_fresh_correct"]): return "HOLD_EXAM_INTEGRITY",lost
    if lost:return "REJECT_LOSS",lost
    if s["candidate_unknown_accepts"]:return "REJECT_UNKNOWN",lost
    if s["candidate_wrong"]:return "REJECT_WRONG",lost
    if len(s["candidate_fresh_correct"])<=len(s["parent_fresh_correct"]):return "REJECT_NO_GAIN",lost
    if f["simulated_budget"] is not True:return "HOLD_BUDGET",lost
    return "SHADOW_DECISION_ONLY",lost

def main():
    need(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_RUN_ATTEMPT")=="1","RUN_SCOPE")
    a=json.loads((HERE/"r1-6b-authorization.json").read_text())
    need(a["run_budget"]==1 and a["execution"] is True and all(a[k] is False for k in FALSE_AUTH),"AUTHORIZATION")
    cases=json.loads((HERE/"r1-6a-fixture-manifest.json").read_text())["cases"]+json.loads((HERE/"r1-6b-sandbox-precommit.json").read_text())["supplemental"]["cases"]
    need([x["id"] for x in cases]==[f"L{i:02}" for i in range(1,31)]+[f"P{i:02}" for i in range(1,9)],"CASE_ROSTER")
    rows=[]
    with tempfile.TemporaryDirectory() as d:
        root=Path(d);keys={}
        for name in ("current","old","revoked","unregistered"):
            priv,pub=root/(name+".pem"),root/(name+".pub")
            checked("genpkey","-algorithm","ED25519","-out",priv)
            checked("pkey","-in",priv,"-pubout","-out",pub)
            keys[name]=(priv,pub,key_fingerprint(pub))
        pubs={v[2]:v[1] for v in keys.values()}
        regs={rev:{"schema":"janus.synthetic.trust.v1","keys":[{"issuer":T["ISSUER"],"key_id":keys[name][2],"not_before":NOW-200,"not_after":NOW+600,"revoked_at":NOW-10 if name=="revoked" or (name=="old" and rev==2) else None} for name in ("current","old","revoked")]} for rev in (1,2)}
        for case in cases:
            if case["id"].startswith("L"): row=admission(case,root,keys,regs,pubs)
            else:
                observed,lost=candidate(case["fixture"])
                checks={"decision":observed==case["expected"],"no_lost_on_shadow_accept":observed!="SHADOW_DECISION_ONLY" or not lost,"no_actual_authority":True}
                row={"id":case["id"],"expected":case["expected"],"observed":observed,"lost_ids":lost,"checks":checks,"pass":all(checks.values())}
            row["fixture_sha256"]=digest(enc(case["fixture"]))
            rows.append(row)
            print(json.dumps({"schema":"janus.epistemic.r1_6b.case.v1",**row},sort_keys=True),flush=True)
    passed=sum(x["pass"] for x in rows)
    result={"schema":"janus.epistemic.r1_6b.result.v1","status":"ENGINEERING_PASS" if passed==38 else "ENGINEERING_FAIL","passed":passed,"total":38,"admission_passed":sum(x["pass"] for x in rows[:30]),"primary_mock_passed":sum(x["pass"] for x in rows[30:36]),"supplement_passed":sum(x["pass"] for x in rows[36:]),"run_id":int(os.environ["GITHUB_RUN_ID"]),"attempt":1,"head_sha":os.environ["GITHUB_SHA"],"synthetic_anchor":True,"external_evidence_verified":False,"pins":PINS,**FALSE_AUTH}
    print(json.dumps(result,sort_keys=True),flush=True)
    need(passed==38,"EXAM_FAILED")
if __name__=="__main__":main()
