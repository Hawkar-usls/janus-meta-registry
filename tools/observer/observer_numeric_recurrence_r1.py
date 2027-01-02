#!/usr/bin/env python3
"""One-shot OBSERVER BARRIER retrospective numeric recurrence audit.
Real committed JSON only; exact matched-control enumeration, not generated evidence.
"""
import argparse, collections, hashlib, json, os, re, subprocess, sys
from pathlib import Path
T=(101,263,300,396)
FULL=101396
TOKEN=re.compile(r"(?<![\w.+-])(?:101396|[1-9][0-9]{2})(?![\w]|\.\d)")
GROUP=re.compile(r"(?<![\w.+-])101[ ,_\u00a0\u202f]396(?![\w]|\.\d)")
MECHANICAL=re.compile(r"(^|_)(index|idx|seed|step|ordinal|sequence|seq|counter|id|timestamp|time|second|seconds|hz)(_|$)",re.I)
PIN="1cd5d9816994f82ebab5a72a22fbe555e49d942a"
NAMED=(
"data/experiments/JANUS-VIDEO-PWOK0GKDv9c-RU-CAPTIONS-HASH-INDEX-2026-11-11.json",
"data/JANUS-NEURAL-LINK/events/comment-6898894432-67157eb93f500772.json",
"data/JANUS-NEURAL-LINK/events/issue-47-9b2d6a1bbecb802f.json",
"registry/physics/JANUS_SINGULARITY_GPT_R4B8_LAUNCH_2026-11-27.json",
"EYE/generated/native_model_reflections/reflection-jnr-89580c3ab73af4229df7679d.json",
"data/JANUS-LINEAR-A-SIGLA-NATIVE-BLIND-ROLE-DISCOVERY-RESULT-2026-08-14-v0.1.json",
"experiments/chrono_dna/r5/summary.json",
"data/JANUS-BOOK-OF-DEAD-101-SECRET-TRANSFIGURATION-FORMULA-2026-08-17-v1.0.json",
"data/JANUS-LINEAR-A-R3C-1-BRIAKOS-REPRODUCTION-RESULT-2026-08-14-v0.1.1.json",
"data/SWARM_INTELLIGENCE_R2_0.json",
"data/JANUS-R84-H38N1-SEMANTIC-RECOVERY-PROTOCOL-2026-11-26-v1.json",
)
def digest(data):return hashlib.sha256(data).hexdigest()
def encode(obj):return (json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(",",":"))+"\n").encode()
def ptr(p):return "/"+"/".join(str(x).replace("~","~0").replace("/","~1") for x in p)
def examine(obj,engine):
    values=set(); strict=set(); words=set(); full=False; grouped=False
    witnesses=collections.defaultdict(list); counts=collections.Counter()
    stack=[([],obj)]
    def mark(n,p,kind):
        if n in (*T,FULL):
            key=f"{kind}:{n}";counts[key]+=1
            if len(witnesses[key])<8:witnesses[key].append(ptr(p))
    while stack:
        p,v=stack.pop()
        if isinstance(v,dict):
            stack.extend((p+[k],x) for k,x in reversed(list(v.items())))
        elif isinstance(v,list):
            stack.extend((p+[str(i)],x) for i,x in reversed(list(enumerate(v))))
        elif not engine.path_is_format(p):
            if type(v) is int and (100<=v<=999 or v==FULL):
                if v==FULL:full=True
                else:
                    values.add(v)
                    if not any(MECHANICAL.search(k) for k in p if not k.isdigit()):strict.add(v)
                mark(v,p,"integer")
            elif isinstance(v,str) and not engine.HASH_RE.fullmatch(v.strip()) and not engine.URL_RE.match(v.strip()):
                for m in TOKEN.finditer(v):
                    n=int(m.group())
                    if n==FULL:mark(n,p,"text")
                    else:words.add(n);mark(n,p,"text")
                if GROUP.search(v):
                    grouped=True
                    if len(witnesses["grouped:101396"])<8:witnesses["grouped:101396"].append(ptr(p))
    return dict(integer=sorted(values),strict=sorted(strict),text=sorted(words),
        full_integer=full,full_text=bool(counts["text:101396"]),grouped_text=grouped,
        witness=dict(witnesses),counts=dict(counts))
def null_report(rows,field):
    bits=[0]*1000
    for i,r in enumerate(rows):
        for n in r[field]:bits[n]|=1<<i
    observed=(bits[101]&bits[263]&bits[300]&bits[396]).bit_count()
    hist=collections.Counter()
    fixed_hist=collections.Counter()
    for a in range(100,200):
        z=bits[300]&bits[a]
        for b in range(200,300):
            y=z&bits[b]
            if not y:
                hist[0]+=99
                if a==101:fixed_hist[0]+=99
                continue
            for c in range(301,400):
                score=(y&bits[c]).bit_count()
                hist[score]+=1
                if a==101:fixed_hist[score]+=1
    def stats(h,total):
        assert sum(h.values())==total
        ge=sum(v for k,v in h.items() if k>=observed)
        return {"combinations":total,"at_least_observed":ge,"tail_fraction":ge/total,
            "mean_all4_files":sum(k*v for k,v in h.items())/total,
            "max_all4_files":max(h),"histogram":dict(sorted(h.items()))}
    matched=[r for r in rows if set(T)<=set(r[field])]
    return {"eligible_unique_json":len(rows),"individual_file_counts":{str(n):bits[n].bit_count() for n in T},
        "all_four_file_count":observed,"all_four_lineage_stem_count":len({r["lineage"] for r in matched}),
        "examples": [r["path"] for r in matched[:6]],
        "matched_reference":stats(hist,990000),
        "sensitivity_fixed_101_and_300":stats(fixed_hist,9900)}
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--corpus",required=True);ap.add_argument("--output",required=True)
    a=ap.parse_args();root=Path(a.corpus).resolve();out=Path(a.output).resolve();out.mkdir(parents=True,exist_ok=True)
    head=subprocess.check_output(["git","-C",str(root),"rev-parse","HEAD"],text=True).strip()
    assert head==PIN
    sys.path.insert(0,str(root))
    from tools.connection import janus_connection_full_registry_discovery_v0_2 as engine
    engine_sha=digest(Path(engine.__file__).read_bytes())
    paths=sorted(x.decode("utf-8") for x in subprocess.check_output(["git","-C",str(root),"ls-files","-z"]).split(b"\0") if x.lower().endswith(b".json"))
    seen={}; records=[]; invalid=[]; duplicate=[]; named={}; missing=[]
    for path in paths:
        p=root/path
        if p.is_symlink() or not p.is_file():
            missing.append(path);continue
        raw=p.read_bytes();sha=digest(raw)
        if sha in seen:
            duplicate.append({"path":path,"sha256":sha,"same_as":seen[sha]})
            if path in NAMED:named[path]={"duplicate_of":seen[sha],"sha256":sha}
            continue
        seen[sha]=path
        try:obj,ok,error=engine.load(raw)
        except Exception as e:obj,ok,error=None,False,type(e).__name__
        if not ok:
            invalid.append({"path":path,"sha256":sha,"error":error});continue
        ex=examine(obj,engine)
        row={"path":path,"sha256":sha,"role":engine.role(path,obj,True),"lineage":engine.lineage(path,obj),**ex}
        row["union"]=sorted(set(row["integer"])|set(row["text"]))
        records.append(row)
        if path in NAMED:
            named[path]={k:v for k,v in row.items() if k not in ("integer","strict","text","union")}
            named[path]["present"]={key:[n for n in T if n in row[key]] for key in ("integer","strict","text","union")}
            if "CAPTIONS-HASH" in path:
                named[path]["local_conditional_reference"]={"controls":990000,"matched":sum(100<=n<=199 for n in row["integer"])*sum(200<=n<=299 for n in row["integer"])*sum(301<=n<=399 for n in row["integer"])}
    if missing:
        raise RuntimeError(f"INCOMPLETE_CORPUS: {len(missing)} {missing[:10]}")
    assert len(paths)==len(records)+len(invalid)+len(duplicate)
    all_rows=records
    domain_rows=[r for r in records if r["role"]=="PRIMARY_OR_DOMAIN_RECORD"]
    # Narrow control: fixed round 300, other targets drawn once from matching century bands.
    reports={
        "all_structured_integer":null_report(all_rows,"integer"),
        "all_structured_or_text":null_report(all_rows,"union"),
        "domain_only_nonmechanical_integer":null_report(domain_rows,"strict"),
    }
    full_counts={f:sum(r[f] for r in records) for f in ("full_integer","full_text","grouped_text")}
    full_paths={f:[r["path"] for r in records if r[f]][:15] for f in full_counts}
    ledger={"schema":"janus.observer.numeric_recurrence.ledger.r1","snapshot":PIN,
        "records":records,"invalid_unique_json":invalid,"byte_duplicate_aliases":duplicate}
    data=encode(ledger);(out/"ledger.json").write_bytes(data)
    summary={"schema":"janus.observer.numeric_recurrence.retrospective.r1","date_kyiv":"2027-01-01",
        "snapshot":PIN,"source":"image(20270101-195257).webp","observed":{"page":263,"total_pages":263,"word_count":FULL,"refresh_hz":300,"split_word_count":[101,396]},
        "inherited":{"observer_barrier":"data/JANUS-RIDERS-OF-JUSTICE-95-IS-NOT-100-CAUSAL-HUMILITY-OBSERVER-BARRIER-SIGNAL-v1.0.json","observer_r4":"data/autonomy_loop/native_observer/JANUS_OBSERVER_R4_CYCLE-52823942790.json","connection_engine_sha256":engine_sha},
        "method":{"unit":"byte-unique parsed tracked JSON; metadata-format fields excluded; positive exact integers only or isolated three/six-digit text tokens; no hash substrings; exact 101396 and grouped spellings separate","control":"300 fixed; a=100..199, b=200..299, c=301..399; exhaustive 990000 tuples, same retrospective corpus and matching rule","sensitivity":"fix 101 and 300; 9900 tuples; primary/domain role, mechanical field exclusion and string-inclusive channels as separate sensitivity checks","postselection":"targets and selected source examples previously observed; reference fractions are descriptive conditional ranks, not preregistered p-values or probability of meaning","lineages":"byte duplicates removed; lineage stem is inherited heuristic, not independent sources"},
        "accounting":{"tracked_json_paths":len(paths),"unique_parsed":len(records),"unique_invalid_excluded":len(invalid),"byte_duplicate_paths":len(duplicate),"missing":len(missing),"domain_role_unique_files":len(domain_rows)},
        "reports":reports,"whole_number_counts":full_counts,"whole_number_examples":full_paths,
        "previously_named_sources":named,"named_not_found":[p for p in NAMED if p not in named],"ledger_sha256":digest(data),
        "actions":{"run_id":os.environ.get("GITHUB_RUN_ID"),"run_attempt":os.environ.get("GITHUB_RUN_ATTEMPT"),"workflow_sha":os.environ.get("GITHUB_SHA")},
        "status":"RETROSPECTIVE_OBSERVATION_COMPLETE_CAUSAL_AND_STATISTICAL_CONFIRMATION_HOLD",
        "authority":{"training_authorized":False,"ocean_admission":False,"promotion_allowed":False,"survive_changed":False,"maat_changed":False,"schedule_changed":False,"simulation_count":0,"causal_claim":False,"independent_prospective_replication":False}}
    payload=encode(summary);(out/"summary.json").write_bytes(payload)
    print("OBSERVER_SUMMARY_SHA256="+digest(payload))
    print("OBSERVER_SUMMARY="+payload.decode().strip())
if __name__=="__main__":main()
