"""Published event table replay, not raw detector reconstruction."""
import hashlib,json,math,pathlib,statistics,sys
from scipy.stats import t
R=pathlib.Path(__file__).resolve().parents[2];U=R/"registry/uap";A=U/"r19g2-real-timing"
P=U/"JANUS-UAP-TACHYON-R1.9G.2-REAL-TIMING-WITNESS-CONTRACT-2026-12-01-v1.0.json"
p=json.loads(P.read_text());f=A/"icarus-1203.3433v3-table1.json";data=json.loads(f.read_text());q=p["source"]
def sha(b):return hashlib.sha256(b).hexdigest()
rows=[]
for rr in data["rows"]:
    r=dict(zip(data["columns"],rr))
    start=r["TCERN"]+r["d1C"]+r["d2C"]-99216+10078+27-580+r["d6C"]
    stop=r["TLNGS"]+r["d1L"]+r["d2L"]-r["d3L"]+r["d4L"]-r["d5L"]-r["d6L"]-r["d7L"]+42037
    delay=(r["bunch"]-1)*524
    tof=r["TSTOP"]-r["TSTART"]-delay;delta=q["expected_light_tof_ns"]-tof
    rows.append({"event":r["event"],"table_tof_ns":r["TOF"],"replayed_tof_ns":tof,"delta_ns":delta,"table_delta_ns":r["delta"],"bunch_delay_match":delay==r["bunch_delay"],"start_term_residual_ns":start-r["TSTART"],"stop_term_residual_ns":stop-r["TSTOP"]})
v=[r["delta_ns"] for r in rows];n=len(v);mean=statistics.mean(v);sd=statistics.stdev(v);se=sd/math.sqrt(n);half=float(t.ppf(.975,n-1))*se
expected=q["expected_light_tof_ns"];intervals=[]
for bound in (0,9,18,36):
    lo=mean-half-bound;hi=mean+half+bound
    intervals.append({"assumed_common_bias_bound_ns":bound,"delta_interval_ns":[lo,hi],"contains_luminal":lo<=0<=hi,"fractional_v_minus_c_interval":[lo/(expected-lo),hi/(expected-hi)],"interpretation":"Sensitivity interval; common-bias bounds are assumed, not certified. Light TOF is fixed to published reference; baseline uncertainty not independently combined."})
gates={"seven_rows":n==7,"all_bunch_delays":all(r["bunch_delay_match"] for r in rows),"all_published_tof":all(r["replayed_tof_ns"]==r["table_tof_ns"] for r in rows),"all_published_delta":all(r["delta_ns"]==r["table_delta_ns"] for r in rows),"ordinary_luminal_not_excluded":all(r["contains_luminal"] for r in intervals)}
out={"schema":"janus.uap.real_timing_witness.result.v1","status":"PUBLISHED_EVENT_TABLE_REPLAY_PASS__PHYSICAL_HOLD" if all(gates.values()) else "TABLE_REPLAY_CONFLICT__PHYSICAL_HOLD","source":q,"contract_sha256":sha(P.read_bytes()),"transcription_sha256":sha(f.read_bytes()),"events":rows,"mean_ns":mean,"sample_sd_ns":sd,"sample_se_ns":se,"published_mean_ns":q["published_mean_ns"],"mean_sign_discrepancy":mean*q["published_mean_ns"]<0,"published_stat_ns":q["published_stat_ns"],"fixed_terms_exact_count":sum(r["start_term_residual_ns"]==r["stop_term_residual_ns"]==0 for r in rows),"sensitivity":intervals,"gates":gates,"physical_admission":False,"raw_detector_data_available":False,"independent_calibration_replay":False,"production":False,"live_cortex_write":False}
(A/"result.json").write_text(json.dumps(out,indent=2,allow_nan=False)+"\n")
print(json.dumps(out,sort_keys=True),flush=True)
if not all(gates.values()):sys.exit(1)
