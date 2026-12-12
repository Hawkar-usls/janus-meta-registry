"""R7.2 pull durable Demiurge population evidence into the registry.
Only reads bounded first-party Git files. Produces advisory tasks, not commands.
"""
import hashlib,json,math,os,re,subprocess
from pathlib import Path
AGENTS=("SCOUT_HRAIN_02","SCOUT_GENESIS_17")
ROOT="janus_model/state/population-r7"
DEST=Path("agent-observatory/population-feedback-r72")
SOURCE="Hawkar-usls/Janus-Demiurge"
G3_TENSORS={"SCOUT_HRAIN_02":"0dda5736fbdc6433192b9d5d1ecabf52311439ea011297e6b38329d7c909330c","SCOUT_GENESIS_17":"2ecbdd785d7bbd8f95ba9e6e5becdd613390d1f13e3681772a66d460b102c8e3"}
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
    pending=[]; previous=None
    working={a:None for a in AGENTS}; offsets={a:0 for a in AGENTS}
    for result in chain:
        need(result["previous"]==({"sha256":previous["sha256"],"path":previous["path"]} if previous else None),"R72_CHAIN_LINK")
        need(result["path"]==f'cycles/{result["cycle"]}-{result["run"]}/result.json',"R72_RUN_PATH")
        folder=result["path"].rsplit("/",1)[0]
        plan=check(json.loads(read(ROOT+"/"+folder+"/plan.json")))
        need(plan["sha256"]==result["plan_sha256"] and plan["cycle"]==result["cycle"] and plan["run"]==result["run"] and plan["steps_per_agent"]==12 and result["gradient_updates"]==24,"R72_PLAN")
        need(plan["previous"]==(previous["sha256"] if previous else None),"R72_PLAN_PREDECESSOR")
        need(set(result["agents"])==set(plan["agents"])==set(AGENTS),"R72_AGENTS")
        if previous:
            tasks=check(plan["registry_instruction_receipt"])
            need(tasks["schema"]=="janus.genesis.population_task_receipt.r71.v1" and tasks["authority_delta"]==0 and tasks["production_promotion"] is False and set(tasks["tasks"])==set(AGENTS),"R72_TASK_SCOPE")
        rows={}
        for a in AGENTS:
            v=result["agents"][a];p=plan["agents"][a];peer=next(k for k in AGENTS if k!=a)
            need(v["agent"]==a and v["gradient_updates"]==12 and v["parent_tensor"]==p["parent_tensor"] and v["learning_rate"]==p["learning_rate"],"R72_BIND")
            expected_parent=working[a]["tensor_sha256"] if working[a] else G3_TENSORS[a]
            need(v["parent_tensor"]==expected_parent and v["optimizer_inherited_steps"]==offsets[a],"R72_NEURAL_LINEAGE")
            entry=v["candidate"];need(entry["agent"]==a and entry["tensor_sha256"]!=expected_parent and entry["archive"]==folder+"/"+a+".continuity.json.gz","R72_ARCHIVE_PATH")
            if previous:
                task=tasks["tasks"][a]
                need(v["registry_task_id"]==p["registry_task_id"]==task["task_id"] and v["registry_operation"]==p["registry_operation"]==task["operation"] and v["learning_rate"]<=task["lr_ceiling"] and v["requests"]<=task["peer_query_budget"],"R72_TASK_BIND")
            raw=read(ROOT+"/"+entry["archive"],16000000)
            need(sha(raw)==entry["archive_sha256"],"R72_ARCHIVE_HASH")
            need(all(math.isfinite(v[k][t]) and v[k][t]>0 for k in ("before","after") for t in (a,peer,"anchor")),"R72_LOSS")
            delta={t:(v["before"][t]-v["after"][t])/v["before"][t] for t in (a,peer,"anchor")}
            need(abs(delta[a]-v["reward"])<1e-12 and v["local_gate"] is bool(v["maat"]["promote"] and v["peer_nonregression"]),"R72_METRIC")
            need(v["peer_nonregression"] is bool(v["after"][peer]<=v["before"][peer]*1.0005),"R72_PEER_GATE")
            need(type(v["requests"]) is int and type(v["accepted"]) is int and 0<=v["accepted"]<=v["requests"]<=3,"R72_PEER_COUNTS")
            details=v["details"];need(len(details)==12 and [z["step"] for z in details]==list(range(1,13)) and sum(z["peer_coefficient"]>0 for z in details)==v["accepted"],"R72_TRACE_COUNTS")
            need(v["working"]==(entry if v["local_gate"] else working[a]),"R72_WORKING_POINTER")
            if v["local_gate"]:working[a]=entry;offsets[a]+=12
            rows[a]={"before":v["before"],"after":v["after"],"relative_gain":delta,"local_gate":v["local_gate"],"gradient_updates":12,"parent_tensor":v["parent_tensor"],"candidate_tensor":entry["tensor_sha256"],"archive_sha256":entry["archive_sha256"],"optimizer_inherited_steps":v["optimizer_inherited_steps"],"requests":v["requests"],"accepted":v["accepted"],"learning_rate":v["learning_rate"],"task_id":v.get("registry_task_id"),"scope":"historical local exam only"}
        record=seal({"schema":"janus.registry.population_feedback.r72.v1","source_repo":SOURCE,"source_result_path":ROOT+"/"+result["path"],"source_result_sha256":result["sha256"],"source_plan_sha256":plan["sha256"],"run":result["run"],"cycle":result["cycle"],"agents":rows,"gradient_updates":24,"independent_ego":False,"production_promotion":False,"authority":False,"gs_delta":0})
        path=DEST/(result["sha256"]+".json")
        if path.exists():need(json.loads(path.read_bytes())==record,"R72_EXISTING_CONFLICT")
        pending.append((path,record,result["sha256"]));previous=result
    for path,record,source_hash in pending:
        if not path.exists():path.write_bytes(canon(record)+b"\n")
        print("R72_FEEDBACK",record["sha256"],source_hash,flush=True)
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
