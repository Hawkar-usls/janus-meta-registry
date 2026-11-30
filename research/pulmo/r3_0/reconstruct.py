"""R3.0 pinned public data acquisition and retrospective aggregate-only evaluation."""
import csv
import hashlib
import json
import math
import statistics
import sys
from collections import defaultdict, Counter
from pathlib import Path

EXPECTED_SIZE = 17858755
EXPECTED_BLOB = "9d2d2120d0da3c23b013470eea5917c0e5f70fc8"
EXPECTED_COLUMNS = {"STUDY_ID","LABEL","PID","COHORT","TRT","ROW","COLUMN","GRID_ID","TIME","VALUE"}
TIMES = set(range(0,80,2))
GRIDS = set(range(128))
SALT = "PULMO-R3.0-fixed-retrospective-v1"

def verify(path):
    raw = path.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    blob = hashlib.sha1(("blob %d\0" % len(raw)).encode()+raw).hexdigest()
    if len(raw)!=EXPECTED_SIZE or blob!=EXPECTED_BLOB:
        raise ValueError("source identity mismatch")
    return {"bytes":len(raw),"sha256":sha,"git_blob_sha1":blob}

def load(path):
    days = {}
    counts=Counter()
    with path.open(encoding="utf-8-sig",newline="") as f:
        reader=csv.DictReader(f)
        columns=reader.fieldnames or []
        if not EXPECTED_COLUMNS.issubset(columns) or len(set(columns))!=len(columns):
            raise ValueError("schema mismatch")
        for row in reader:
            counts["rows"]+=1
            sid,pid=row["STUDY_ID"],row["PID"]
            if not sid or not pid: raise ValueError("missing study key")
            meta=(pid,row["COHORT"],row["TRT"])
            d=days.setdefault(sid,{"meta":meta,"values":{},"bad":False})
            if d["meta"]!=meta: raise ValueError("visit metadata conflict")
            try:
                rr,cc,gg,tt=[float(row[k]) for k in ("ROW","COLUMN","GRID_ID","TIME")]
                if not all(math.isfinite(x) and x.is_integer() for x in (rr,cc,gg,tt)): raise ValueError()
                rr,cc,gg,tt=map(int,(rr,cc,gg,tt))
                v=float(row["VALUE"])
                if not (1<=rr<=16 and 1<=cc<=8 and gg==(rr-1)*8+cc-1 and tt in TIMES and math.isfinite(v)): raise ValueError()
            except (ValueError,TypeError,OverflowError):
                counts["invalid_rows"]+=1;d["bad"]=True;continue
            key=(tt,gg)
            if key in d["values"]:
                counts["duplicate_rows"]+=1;d["bad"]=True;continue
            d["values"][key]=v
            if v<0: counts["negative_values"]+=1
    return days,counts

def normalize(days,counts):
    eligible=defaultdict(list)
    for d in days.values():
        a=d["values"]
        if d["bad"] or len(a)!=len(TIMES)*len(GRIDS):
            counts["excluded_incomplete_or_invalid_visits"]+=1;continue
        base=math.fsum(a[0,g] for g in GRIDS)
        if base<=0 or not math.isfinite(base):
            counts["excluded_nonpositive_baseline"]+=1;continue
        # Whole right-lung initial activity normalization. Preserve signed values.
        eligible[d["meta"][0]].append({k:100*v/base for k,v in a.items()})
    return eligible

def evaluate(eligible):
    people=sorted(eligible,key=lambda p:hashlib.sha256((SALT+"|"+p).encode()).hexdigest())
    if len(people)<10: raise ValueError("too few eligible participants")
    n_test=max(2,len(people)//5)
    test,train=people[:n_test],people[n_test:]
    assert not set(test)&set(train)
    keys=[(t,g) for t in sorted(TIMES-{0}) for g in sorted(GRIDS)]
    # One participant has one weight irrespective of repeated visits.
    profile={k:statistics.mean(statistics.mean(a[k]-a[0,k[1]] for a in eligible[p]) for p in train) for k in keys}
    p_errors=[];m_errors=[];p_whole=[];m_whole=[];curvature=[]
    for p in test:
        pe=[];me=[];pw=[];mw=[];cu=[]
        for a in eligible[p]:
            pe.append(statistics.mean(abs(a[t,g]-a[0,g]) for t,g in keys))
            me.append(statistics.mean(abs(a[t,g]-(a[0,g]+profile[t,g])) for t,g in keys))
            pw.append(statistics.mean(abs(math.fsum(a[t,g]-a[0,g] for g in GRIDS)) for t in sorted(TIMES-{0})))
            mw.append(statistics.mean(abs(math.fsum(a[t,g]-a[0,g]-profile[t,g] for g in GRIDS)) for t in sorted(TIMES-{0})))
            cu.append(statistics.mean(abs(a[t+2,g]-2*a[t,g]+a[t-2,g]) for t in range(2,78,2) for g in GRIDS))
        p_errors.append(statistics.mean(pe));m_errors.append(statistics.mean(me))
        p_whole.append(statistics.mean(pw));m_whole.append(statistics.mean(mw));curvature.append(statistics.mean(cu))
    return {"train_participants":len(train),"test_participants":len(test),"train_visits":sum(len(eligible[p]) for p in train),"test_visits":sum(len(eligible[p]) for p in test),"persistence_grid_mae_pp":statistics.mean(p_errors),"train_profile_grid_mae_pp":statistics.mean(m_errors),"persistence_whole_mae_pp":statistics.mean(p_whole),"train_profile_whole_mae_pp":statistics.mean(m_whole),"test_mean_abs_second_difference_pp":statistics.mean(curvature),"scope":"Retrospective participant-disjoint holdout; not blinded independent validation. Second differences mix biology and noise, not noise estimates."}

def main(path):
    identity=verify(path)
    days,counts=load(path)
    counts["observed_study_days"]=len(days)
    counts["observed_participants"]=len({d["meta"][0] for d in days.values()})
    eligible=normalize(days,counts)
    counts["eligible_visits"]=sum(map(len,eligible.values()))
    counts["eligible_participants"]=len(eligible)
    return {"source":identity,"quality":dict(counts),"evaluation":evaluate(eligible),"medical_authority":False,"learning_write":False,"clinical_status":"HOLD"}

if __name__=="__main__":
    try:
        print(json.dumps(main(Path(sys.argv[1])),indent=2,allow_nan=False))
    except Exception as e:
        # Never print individual rows or IDs in public CI.
        print(json.dumps({"status":"HOLD","error_type":type(e).__name__,"detail":"acquisition/schema/analysis failure; no individual data disclosed"}))
        sys.exit(1)
