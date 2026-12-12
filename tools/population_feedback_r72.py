"""R7.2 pull durable Demiurge population evidence into the registry.
Only reads bounded first-party Git files. Produces advisory tasks, not commands.
"""
import hashlib,json,math,os,re,subprocess
from pathlib import Path
AGENTS=("SCOUT_HRAIN_02","SCOUT_GENESIS_17")
ROOT="janus_model/state/population-r7"
DEST=Path("agent-observatory/population-feedback-r72")
SOURCE="Hawkar-usls/Janus-Demiurge"
def need(ok,msg):
    if not ok:raise ValueError(msg)
def canon(x):return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode()
def sha(raw):return hashlib.sha256(raw).hexdigest()
def seal(x):return {**x,"sha256":sha(canon(x))}
def check(x):
    need(x["sha256"]==sha(canon({k:v for k,v in x.items() if k!="sha256"})) and x["authority"] is False,"R72_SEAL");return x
def git(*args):return subprocess.check_output(["git","-C","runtime/demiurge-source",*args],timeout=120)
def read(path,maximum=500000):
    need(re.fullmatch(r"[A-Za-z0-9_./-]+",path) and ".." not in path.split("/"),"R72_PATH")
    size=int(git("cat-file","-s","HEAD:"+path))
    need(0<size<=maximum,"R72_SIZE")
    raw=git("show","HEAD:"+path);need(len(raw)==size,"R72_BYTES");return raw
def main():
    need(os.environ["GITHUB_REPOSITORY"]=="Hawkar-usls/janus-meta-registry" and os.environ["GITHUB_REF"]=="refs/heads/main","R72_SCOPE")
    commit=git("rev-parse","HEAD").decode().strip()
    need(re.fullmatch("[a-f0-9]{40}",commit),"R72_HEAD")
    if subprocess.run(["git","-C","runtime/demiurge-source","cat-file","-e","HEAD:"+ROOT+"/head.json"],capture_output=True).returncode:
        print("R72_HOLD_NO_DURABLE_G1");return
    latest=check(json.loads(read(ROOT+"/head.json")));chain=[];current=latest
    while current:
        need(len(chain)<3 and current["schema"]=="janus.population.r7.result.v1" and current["production_promotion"] is False and current["resident_admission"] is False and current["gs_delta"]==0,"R72_SCOPE_RESULT")
        need(re.fullmatch(r"cycles/[1-3]-[0-9]+/result\.json",current["path"]),"R72_RESULT_PATH")
        need(check(json.loads(read(ROOT+"/"+current["path"])))==current,"R72_DURABLE_RESULT")
        chain.append(current)
        prev=current["previous"]
        if prev:
            need(re.fullmatch(r"cycles/[1-3]-[0-9]+/result\.json",prev["path"]),"R72_PREDECESSOR_PATH")
            current=check(json.loads(read(ROOT+"/"+prev["path"])))
            need(current["sha256"]==prev["sha256"],"R72_PREDECESSOR")
        else:current=None
    chain.reverse();need([r["cycle"] for r in chain]==list(range(1,len(chain)+1)),"R72_CYCLE")
    DEST.mkdir(parents=True,exist_ok=True)
    for result in chain:
        folder=result["path"].rsplit("/",1)[0]
        plan=check(json.loads(read(ROOT+"/"+folder+"/plan.json")))
        need(plan["sha256"]==result["plan_sha256"] and plan["cycle"]==result["cycle"] and plan["run"]==result["run"] and plan["steps_per_agent"]==12 and result["gradient_updates"]==24,"R72_PLAN")
        need(set(result["agents"])==set(plan["agents"])==set(AGENTS),"R72_AGENTS")
        rows={}
        for a in AGENTS:
            v=result["agents"][a];p=plan["agents"][a];peer=next(k for k in AGENTS if k!=a)
            need(v["agent"]==a and v["gradient_updates"]==12 and v["parent_tensor"]==p["parent_tensor"] and v["learning_rate"]==p["learning_rate"],"R72_BIND")
            entry=v["candidate"];need(entry["archive"]==folder+"/"+a+".continuity.json.gz","R72_ARCHIVE_PATH")
            raw=read(ROOT+"/"+entry["archive"],16000000)
            need(sha(raw)==entry["archive_sha256"],"R72_ARCHIVE_HASH")
            need(all(math.isfinite(v[k][t]) and v[k][t]>0 for k in ("before","after") for t in (a,peer,"anchor")),"R72_LOSS")
            delta={t:(v["before"][t]-v["after"][t])/v["before"][t] for t in (a,peer,"anchor")}
            need(abs(delta[a]-v["reward"])<1e-12 and v["local_gate"] is bool(v["maat"]["promote"] and v["peer_nonregression"]),"R72_METRIC")
            rows[a]={"before":v["before"],"after":v["after"],"relative_gain":delta,"local_gate":v["local_gate"],"gradient_updates":12,"parent_tensor":v["parent_tensor"],"candidate_tensor":entry["tensor_sha256"],"archive_sha256":entry["archive_sha256"],"optimizer_inherited_steps":v["optimizer_inherited_steps"],"requests":v["requests"],"accepted":v["accepted"],"learning_rate":v["learning_rate"],"task_id":v.get("registry_task_id"),"scope":"historical local exam only"}
        record=seal({"schema":"janus.registry.population_feedback.r72.v1","source_repo":SOURCE,"source_result_path":ROOT+"/"+result["path"],"source_result_sha256":result["sha256"],"source_plan_sha256":plan["sha256"],"run":result["run"],"cycle":result["cycle"],"agents":rows,"gradient_updates":24,"independent_ego":False,"production_promotion":False,"authority":False,"gs_delta":0})
        path=DEST/(result["sha256"]+".json")
        if path.exists():need(json.loads(path.read_bytes())==record,"R72_EXISTING_CONFLICT")
        else:path.write_bytes(canon(record)+b"\n")
        print("R72_FEEDBACK",record["sha256"],result["sha256"],flush=True)
    # Rule-produced advisory only; no automatic activation or unsupported claim.
    advice={}
    for a in AGENTS:
        v=latest["agents"][a]
        advice[a]={"operation":"OWN_REPLAY" if not v["local_gate"] or v["accepted"]==0 else "ALIGNED_PEER","lr_ceiling":max(.0000075,v["learning_rate"]/2) if not v["local_gate"] else min(.00003,v["learning_rate"]),"reason":"LOCAL_NEGATIVE_EXPERIENCE" if not v["local_gate"] else "NO_ACCEPTED_PEER_ASSISTANCE" if v["accepted"]==0 else "ASSISTANCE_ACCEPTED_NOT_CAUSALLY_PROVEN","required_comparison":"MATCHED_OWN_ONLY_CONTROL","authority":False}
    candidate=seal({"schema":"janus.registry.population_task_proposal.r72.v1","source_result_sha256":latest["sha256"],"source_commit":commit,"status":"REVIEW_REQUIRED_NOT_ACTIVE","agents":advice,"authority":False,"production_promotion":False,"gs_delta":0})
    # Stable proposal identity independent of unrelated source HEAD movement.
    proposal=DEST/("proposal-"+latest["sha256"]+".json")
    if not proposal.exists():proposal.write_bytes(canon(candidate)+b"\n")
    else:need(check(json.loads(proposal.read_bytes()))["source_result_sha256"]==latest["sha256"],"R72_PROPOSAL_CONFLICT")
    print("R72_IMPORT_COMPLETE",len(chain),latest["sha256"],flush=True)
if __name__=="__main__":main()
