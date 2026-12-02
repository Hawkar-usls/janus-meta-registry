"""Verify historical JS JSON receipts against fresh outputs and new R2.3 test results."""
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for version in ("r2_1", "r2_2", "r2_3"):
    d = ROOT/version
    actual = json.loads(subprocess.check_output(["node",str(d/"exam.mjs")],text=True))
    stored = json.loads((d/("EXAM-RESULT-R"+version[1:].replace("_",".")+".json")).read_text())
    keys = ("cases","adversarial") if version=="r2_1" else ("tests",)
    for key in keys:
        assert actual[key] == stored[key], (version,key)
        assert all(row["pass"] for row in actual[key]), (version,key)
    print(version, sum(len(actual[k]) for k in keys), "PASS")
subprocess.check_call(["python3",str(ROOT/"r2_2"/"independent_interval_oracle.py")])
subprocess.check_call(["python3",str(ROOT/"r2_3"/"independent_oracle.py")])
