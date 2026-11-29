"""Two hosted runners, one isolated Git ref; no production or remote wake."""
import base64,copy,hashlib,io,json,os,re,subprocess,sys,time,zipfile
from pathlib import Path
H=Path(__file__).resolve().parent
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def enc(x):return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode()
def sha(x):return hashlib.sha256(x).hexdigest()
def blob(p):
    b=p.read_bytes();return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
need(blob(H/"fixtures.json")=="effa39f6bd1643350e1202c82c82213127126fc8","FIXTURE_PIN")
F=json.loads((H/"fixtures.json").read_text()); REPO=F["repo"]; BRANCH=F["branch"]; REF="refs/heads/"+BRANCH
STATE="experiments/autonomy/epistemic-verification-r1-7/c2a/state.json"
ROLE=os.environ["ROLE"]; PEER={"A":"B","B":"A"}[ROLE]
RUN=int(os.environ["GITHUB_RUN_ID"]); HEAD=os.environ["GITHUB_SHA"]; TEMP=Path(os.environ["RUNNER_TEMP"])/"c2a"
IDENT={"run":RUN,"attempt":1,"role":ROLE,"runner":os.environ["RUNNER_NAME"]}
def root(s):return sha(b"JANUS:R1.7C.2A:STATE\0"+enc(s))
def git(*args,env=None,check=True):
    p=subprocess.run(["git",*args],capture_output=True,timeout=35,env=env)
    if check:need(p.returncode==0,"GIT_"+args[0])
    return p
def gout(*args):return git(*args).stdout.decode().strip()
def readstate(commit):
    raw=git("show",commit+":"+STATE).stdout;need(len(raw)<=16384,"STATE_SIZE")
    s=json.loads(raw);need(s==F["genesis"] or (set(s)==set(F["genesis"]) and s["schema"]==F["genesis"]["schema"] and s["experiment"]==F["experiment"] and s["learning_authority"] is False and type(s["sequence"]) is int and s["sequence"]==len(s["ledger"])<=1),"STATE_SCHEMA")
    if s["ledger"]:
        e=s["ledger"][0];need(set(e)=={"id","payload","payload_sha256","writer"} and e["payload_sha256"]==sha(enc(e["payload"])) and e["id"] in ("event-A","event-B") and e["payload"]==F["payloads"][e["id"][-1]] and e["writer"]["role"]==e["id"][-1] and e["writer"]["run"]==RUN and s["parent_root"]==root(F["genesis"]) and s["knowledge"]=={e["payload"]["key"]:e["payload"]["value"]},"STATE_LEDGER")
    return s
def observe():
    git("fetch","--quiet","--no-tags","origin",REF)
    h=gout("rev-parse","FETCH_HEAD");s=readstate(h)
    return {"head":h,"root":root(s),"state":s}
def transition(s,expected,event):
    if root(s)!=expected:return "HOLD_CAS",s
    for e in s["ledger"]:
        if e["id"]==event["id"]:return ("NOOP_REPLAY" if e["payload_sha256"]==event["payload_sha256"] and e["payload"]==event["payload"] else "HOLD_CONFLICT"),s
    w=copy.deepcopy(s);w["sequence"]+=1;w["parent_root"]=root(s);w["ledger"].append(event);w["knowledge"][event["payload"]["key"]]=event["payload"]["value"]
    return "COMMITTED",w
def event(role,payload=None):
    p=F["payloads"][role] if payload is None else payload
    return {"id":"event-"+role,"payload":p,"payload_sha256":sha(enc(p)),"writer":IDENT}
def save(name,obj):
    TEMP.mkdir(exist_ok=True);(TEMP/(name+".json")).write_bytes(enc(obj))
def load(name):return json.loads((TEMP/(name+".json")).read_text())
def local_commit(s,label):
    git("checkout","--quiet","--detach",HEAD)
    Path(STATE).write_bytes(enc(s)+b"\n")
    git("add","--",STATE);git("-c","user.name=github-actions[bot]","-c","user.email=41898282+github-actions[bot]@users.noreply.github.com","commit","--quiet","-m",label)
    c=gout("rev-parse","HEAD");need(gout("rev-parse",c+"^")==HEAD,"LOCAL_PARENT");return c
def peer_artifact(kind):
    # Current run endpoint binds artifact to the actual workflow; exact name, digest and ZIP member checked.
    token=os.environ["GH_TOKEN"];api="https://api.github.com/repos/"+REPO+"/actions"
    def curl(url,out):
        p=subprocess.run(["curl","--fail","--silent","--show-error","--location","--max-time","12","--max-filesize","262144","-H","Authorization: Bearer "+token,url,"-o",str(out)],capture_output=True,timeout=15)
        return p.returncode==0
    name="c2a-"+kind+"-"+PEER;deadline=time.monotonic()+65;listing=TEMP/"listing.json";zp=TEMP/"peer.zip"
    while time.monotonic()<deadline:
        if curl(api+"/runs/"+str(RUN)+"/artifacts?per_page=100",listing):
            items=[x for x in json.loads(listing.read_text())["artifacts"] if x["name"]==name and not x["expired"]]
            need(len(items)<=1,"DUPLICATE_ARTIFACT")
            if items:
                a=items[0];need(type(a["id"]) is int and a["size_in_bytes"]<=262144,"ART_BOUND")
                if curl(api+"/artifacts/"+str(a["id"])+"/zip",zp):
                    b=zp.read_bytes();need(a.get("digest")=="sha256:"+sha(b),"ART_DIGEST")
                    with zipfile.ZipFile(io.BytesIO(b)) as z:
                        need(z.namelist()==[kind+".json"] and z.getinfo(kind+".json").file_size<=16384,"ART_SCHEMA");raw=z.read(kind+".json")
                    r=json.loads(raw);need(enc(r)==raw and r["identity"]["role"]==PEER and r["identity"]["run"]==RUN and r["identity"]["attempt"]==1 and r["identity"]["runner"]!=IDENT["runner"] or False,"PEER_ID")
                    return r
        time.sleep(2)
    raise RuntimeError("HOLD_BARRIER_"+kind)
def prepare():
    need(os.environ["GITHUB_ACTIONS"]=="true" and os.environ["GITHUB_RUN_ATTEMPT"]=="1" and os.environ["GITHUB_REPOSITORY"]==REPO and os.environ["GITHUB_REF"]==REF,"RUN_SCOPE")
    need(gout("remote","get-url","origin")=="https://github.com/"+REPO,"REMOTE")
    s=observe();need(s["head"]==HEAD and s["state"]==F["genesis"],"GENESIS")
    crash=None
    if ROLE=="A":
        q=subprocess.run([sys.executable,"-I",str(H/"exam.py"),"precrash"],capture_output=True,timeout=25)
        crash=load("precrash");need(q.returncode==71 and crash["local_commit"]!=HEAD and observe()==s,"C32")
    status,w=transition(s["state"],s["root"],event(ROLE));need(status=="COMMITTED","PREPARE")
    c=local_commit(w,"R1.7C.2A candidate "+ROLE)
    save("ready",{"identity":IDENT,"parent":s,"candidate":c,"candidate_root":root(w),"event":w["ledger"][0],"precrash":crash})
def precrash():
    s=readstate(HEAD);w=copy.deepcopy(s);w["knowledge"]["never-published"]="synthetic"
    c=local_commit(w,"R1.7C.2A unpublishable local crash control")
    save("precrash",{"exit_expected":71,"local_commit":c,"push_attempted":False});os._exit(71)
def go():
    a=load("ready");b=peer_artifact("ready");need(a["parent"]==b["parent"] and a["candidate"]!=b["candidate"] and a["event"]["id"]!=b["event"]["id"],"RACE_READY")
    crash=a["precrash"] if ROLE=="A" else b["precrash"]
    need(crash and crash["exit_expected"]==71 and crash["push_attempted"] is False and crash["local_commit"] not in (HEAD,a["candidate"],b["candidate"]),"CRASH_READY")
    s=observe();need(s==a["parent"],"C32_REMOTE")
    save("peer-ready",b);save("go",{"identity":IDENT,"head":s["head"],"root":s["root"],"peer_candidate":b["candidate"],"precrash_observed":crash})
def push_child():
    a=load("ready");c=a["candidate"];need(gout("rev-parse",c+"^")==HEAD and root(readstate(c))==a["candidate_root"],"CANDIDATE")
    token=os.environ["GH_TOKEN"];need(bool(token),"NO_CREDENTIAL")
    env=os.environ.copy();env.update(GIT_CONFIG_COUNT="2",GIT_CONFIG_KEY_0="http.https://github.com/.extraheader",GIT_CONFIG_VALUE_0="AUTHORIZATION: basic "+base64.b64encode(("x-access-token:"+token).encode()).decode(),GIT_CONFIG_KEY_1="core.hooksPath",GIT_CONFIG_VALUE_1="/dev/null",GIT_TERMINAL_PROMPT="0")
    p=git("push","--porcelain","origin",c+":"+REF,env=env,check=False)
    # Never log raw transport output or credential. Preserve only exact safe classification.
    data=(p.stdout+p.stderr).decode(errors="replace").lower()
    if p.returncode==0: outcome="PUSH_ACCEPTED"
    elif "[rejected]" in data and ("non-fast-forward" in data or "fetch first" in data):outcome="NON_FAST_FORWARD"
    else:outcome="UNKNOWN"
    save("transport",{"outcome":outcome,"returncode":p.returncode,"candidate":c})
    if outcome=="PUSH_ACCEPTED":os._exit(73)
    if outcome=="NON_FAST_FORWARD":os._exit(74)
    os._exit(75)
def push():
    a=load("ready");b=load("peer-ready");g=peer_artifact("go")
    need(g["head"]==HEAD and g["root"]==a["parent"]["root"] and g["peer_candidate"]==a["candidate"] and g["precrash_observed"]==load("go")["precrash_observed"],"GO_BARRIER")
    q=subprocess.run([sys.executable,"-I",str(H/"exam.py"),"push_child"],capture_output=True,timeout=45)
    t=load("transport");need((q.returncode,t["outcome"]) in ((73,"PUSH_ACCEPTED"),(74,"NON_FAST_FORWARD")),"HOLD_PUSH_UNKNOWN")
    save("receipt",{"identity":IDENT,"candidate":a["candidate"],"transport":t,"child_exit":q.returncode,"parent":a["parent"]["head"]})
def audit():
    a=load("ready");b=load("peer-ready");r=load("receipt");pr=peer_artifact("receipt")
    need(pr["candidate"]==b["candidate"] and r["candidate"]==a["candidate"] and pr["parent"]==r["parent"]==HEAD,"RECEIPT_BINDING")
    rs=[r,pr];wins=[x for x in rs if x["transport"]["outcome"]=="PUSH_ACCEPTED" and x["child_exit"]==73];loss=[x for x in rs if x["transport"]["outcome"]=="NON_FAST_FORWARD" and x["child_exit"]==74]
    need(len(wins)==len(loss)==1,"C29_OUTCOME")
    win=wins[0];lose=loss[0];s=observe();w=a if win["identity"]["role"]==ROLE else b
    need(s["head"]==win["candidate"]==w["candidate"] and s["root"]==w["candidate_root"] and gout("rev-parse",s["head"]+"^")==HEAD and s["state"]["ledger"]==[w["event"]] and s["state"]["sequence"]==1,"REMOTE_RECONCILE")
    stale,unchanged=transition(s["state"],a["parent"]["root"],event(ROLE))
    c30=stale=="HOLD_CAS" and unchanged==s["state"] and observe()==s
    replay=None
    if lose["identity"]["role"]==ROLE:
        e=copy.deepcopy(w["event"]);e["writer"]=IDENT
        v1,u1=transition(s["state"],s["root"],e)
        e["payload"]={"key":"conflicting","value":"synthetic"};e["payload_sha256"]=sha(enc(e["payload"]))
        v2,u2=transition(s["state"],s["root"],e)
        replay={"exact":v1,"conflict":v2,"unchanged":u1==u2==s["state"] and observe()==s}
        need(replay=={"exact":"NOOP_REPLAY","conflict":"HOLD_CONFLICT","unchanged":True},"C34")
    final=observe();need(final==s,"FINAL_REF_CHANGED")
    result={"schema":"janus.epistemic.r1_7c2a.runner.v1","identity":IDENT,"peer_identity":b["identity"],"common":a["parent"],"candidates":[{"role":x["identity"]["role"],"sha":x["candidate"],"root":x["candidate_root"],"event":x["event"]} for x in (a,b)],"receipts":rs,"winner":win["identity"]["role"],"final":s,"checks":{"C29":True,"C30":c30,"C31":True,"C32":load("go")["head"]==HEAD,"C33":True,"C34":None if replay is None else True},"replay":replay,"precrash":load("go")["precrash_observed"],"training":False,"G3":False,"production":False,"active_cortex_write":False,"remote_dispatch":False,"independent_anchor":False}
    print(json.dumps(result,sort_keys=True),flush=True);need(c30,"C30")
if __name__=="__main__":
    TEMP.mkdir(exist_ok=True)
    {"prepare":prepare,"precrash":precrash,"go":go,"push":push,"push_child":push_child,"audit":audit}[sys.argv[1]]()
