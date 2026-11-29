"""Exact historical input recovery; no replacement digests or tolerance."""
import collections,gzip,hashlib,json,math,os,pathlib,platform,subprocess,sys
import numpy as np
import janus_uap_tachyon_r19e2c_generator as gen
R=pathlib.Path(__file__).resolve().parents[2];U=R/"registry/uap";D=pathlib.Path(__file__).resolve().parent
A=U/"JANUS-UAP-TACHYON-R1.9E.2C-CAUSAL-IDENTIFIABILITY-RESULT-2026-11-29-v1.0.json"
P=U/"JANUS-UAP-TACHYON-R1.9E.2C-CAUSAL-IDENTIFIABILITY-CONTRACT-2026-11-29-v1.0.json"
C=U/"JANUS-UAP-TACHYON-R1.9E.2D.1-REPRODUCIBILITY-RECOVERY-CONTRACT-2026-11-29-v1.0.json"
cfg=json.loads(C.read_text())
def canon(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def sha(x):return hashlib.sha256(x).hexdigest()
def dig(x):return sha(canon(x))
def req(v,msg):
    if not v:raise RuntimeError(msg)
def pin(path,h):req(subprocess.check_output(["git","hash-object",str(path)],text=True).strip()==h,"PIN:"+str(path))
pin(A,cfg["historical_receipt_blob"]);pin(D/"janus_uap_tachyon_r19e2c_generator.py",cfg["historical_generator_blob"])
old={r["id"]:r["input_sha256"] for r in json.loads(A.read_text())["rows"]};req(len(old)==936,"HISTORICAL_COUNT")
def fields(z):return {k:dig(v) for k,v in z.items()}
def sample(mode,target):
    original=np.exp
    if mode=="scalar_exp":np.exp=lambda x:np.array([math.exp(float(v)) for v in np.asarray(x).ravel()]).reshape(np.shape(x))
    try:obs,truth=gen.generate(json.loads(P.read_text()))
    finally:np.exp=original
    req(len(obs)==936 and set(i for i,z in obs)==set(old),"IDS")
    rows=[];matched=[]
    for i,z in obs:
        d=dig(z);ok=d==old[i]
        rows.append({"id":i,"sha256":d,"expected":old[i],"matched":ok,"fields":fields(z)})
        if ok:matched.append({"id":i,"sha256":d,"fields":fields(z),"observation":z})
    cpu=pathlib.Path("/proc/cpuinfo").read_text().split("\n\n")[0]
    meta={"mode":mode,"runner":os.environ.get("RUNNER_NAME"),"runner_job":os.environ.get("RECOVERY_SLOT"),"cpu":cpu,"python":sys.version,"numpy":np.__version__,"platform":platform.platform(),"disabled_features":os.environ.get("NPY_DISABLE_CPU_FEATURES",""),"runtime_features":np._core._multiarray_umath.__cpu_features__,"matched":len(matched),"mismatched":936-len(matched),"rows":rows}
    target.mkdir(parents=True,exist_ok=True);(target/(mode+".json")).write_bytes(canon(meta))
    (target/(mode+".matched.jsonl.gz")).write_bytes(gzip.compress(b"".join(canon(r)+b"\n" for r in matched),mtime=0))
    print(json.dumps({k:v for k,v in meta.items() if k not in ("rows","cpu","runtime_features")},sort_keys=True),flush=True)
def merge(folder,out):
    files=sorted(folder.rglob("*.matched.jsonl.gz"));meta=[];recovered={};sources=collections.defaultdict(list)
    for f in files:
        m=json.loads(f.with_name(f.name.replace(".matched.jsonl.gz",".json")).read_text())
        tag=f.parent.name+"/"+m["mode"];meta.append((tag,m))
        for line in gzip.decompress(f.read_bytes()).splitlines():
            r=json.loads(line);i=r["id"];req(i in old and r["sha256"]==old[i]==dig(r["observation"]) and r["fields"]==fields(r["observation"]),"RECOVERY_HASH")
            if i in recovered:req(canon(r)==canon(recovered[i]),"COLLISION_OR_METADATA")
            recovered[i]=r;sources[i].append(tag)
    req(len(meta)==12,"RUNNER_VARIANT_COUNT")
    variants={tag:{r["id"]:r for r in m["rows"]} for tag,m in meta}
    comparisons=[]
    for i in sorted(old):
        # Where historical bytes are recovered, compare each candidate field against
        # that exact recovered input. Otherwise compare variants to each other only.
        all_fields={k for v in variants.values() for k in v[i]["fields"]}
        varying=sorted(k for k in all_fields if len({v[i]["fields"].get(k) for v in variants.values()})>1)
        historical_diff=None if i not in recovered else {tag:sorted(k for k in all_fields if v[i]["fields"].get(k)!=recovered[i]["fields"].get(k)) for tag,v in variants.items()}
        comparisons.append({"id":i,"expected":old[i],"recovered":i in recovered,"sources":sources[i],"varying_fields_across_candidates":varying,"field_differences_against_verified_original":historical_diff,"variants":{tag:v[i] for tag,v in variants.items()}})
    out.mkdir(parents=True,exist_ok=True)
    data=b"".join(canon(recovered[i])+b"\n" for i in sorted(recovered));compressed=gzip.compress(data,mtime=0)
    archive=out/"historical-observations.jsonl.gz";archive.write_bytes(compressed)
    report={"schema":"janus.uap.recovery.v1","status":"EXACT_RECOVERY_PASS" if len(recovered)==936 else "PARTIAL_RECOVERY_HOLD","expected":936,"recovered":len(recovered),"missing_ids":sorted(set(old)-set(recovered)),"archive_sha256":sha(data),"gzip_sha256":sha(compressed),"field_variation_counts":dict(collections.Counter(k for r in comparisons for k in r["varying_fields_across_candidates"])),"runs":[{"tag":tag,**{k:v for k,v in m.items() if k!="rows"}} for tag,m in meta],"rows":comparisons,"physical_admission":False}
    (out/"recovery-report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:v for k,v in report.items() if k not in ("rows","runs")},sort_keys=True),flush=True)
def replay(folder,out):
    import janus_uap_tachyon_r19e2d_generator as dg
    import janus_uap_tachyon_r19e2d_metrological_immunity as dm
    report=json.loads((folder/"recovery-report.json").read_text());req(report["status"]=="EXACT_RECOVERY_PASS","RECOVERY_INCOMPLETE")
    gz=(folder/"historical-observations.jsonl.gz").read_bytes();raw=gzip.decompress(gz)
    req(sha(raw)==report["archive_sha256"] and sha(gz)==report["gzip_sha256"],"ARCHIVE_HASH")
    rows=[json.loads(l) for l in raw.splitlines()];actual={r["id"]:r["observation"] for r in rows}
    req(len(rows)==len(actual)==936 and set(actual)==set(old) and all(dig(z)==old[i] for i,z in actual.items()),"OLD_HASH")
    original=dg.prior_generate;parent=json.loads(P.read_text())
    # Labels and ordering from original generator; arrays exclusively from verified archive.
    def source(spec):
        obs,truth=original(spec)
        if spec==parent:return [(i,actual[i]) for i,z in obs],truth
        return obs,truth
    dg.prior_generate=source
    raw_audit=[];original_assess=dm.assess
    def assess(z):
        result=original_assess(z);levels=result.get("levels",[])
        raw_sets=[set(v["raw_models"]) for v in levels]
        raw_ok=all(a<=b for a,b in zip(raw_sets,raw_sets[1:]))
        safe_ok=all(set(a["models"])<=set(b["models"]) for a,b in zip(levels,levels[1:]))
        result["raw_nesting"]=raw_ok;result["safe_union"]=safe_ok;result["nesting_applicable"]=len(levels)>1
        raw_audit.append({"input_sha256":dig(z),"applicable":len(levels)>1,"raw_nesting":raw_ok,"safe_union":safe_ok})
        return result
    dm.assess=assess
    code=0
    try:dm.main()
    except SystemExit as e:code=int(e.code or 0)
    finally:
        out.mkdir(parents=True,exist_ok=True)
        audit={"rows":raw_audit,"evaluated":len(raw_audit),"applicable":sum(r["applicable"] for r in raw_audit),"raw_fail":sum(not r["raw_nesting"] for r in raw_audit),"safe_fail":sum(not r["safe_union"] for r in raw_audit),"original_exam_exit":code,"physical_admission":False}
        (out/"nesting-audit.json").write_text(json.dumps(audit,indent=2)+"\n")
        if dm.O.exists():(out/"original-exam-result.json").write_bytes(dm.O.read_bytes())
        print(json.dumps({k:v for k,v in audit.items() if k!="rows"},sort_keys=True),flush=True)
    req(len(raw_audit)==1800,"EXAM_COUNT")
    if code or audit["raw_fail"] or audit["safe_fail"]:raise SystemExit(1)
if __name__=="__main__":
    op=sys.argv[1]
    if op=="sample":sample(sys.argv[2],pathlib.Path(sys.argv[3]))
    elif op=="merge":merge(pathlib.Path(sys.argv[2]),pathlib.Path(sys.argv[3]))
    elif op=="replay":replay(pathlib.Path(sys.argv[2]),pathlib.Path(sys.argv[3]))
    else:raise ValueError(op)
