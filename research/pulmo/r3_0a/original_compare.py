"""Compare pinned original pixel2grid against an independent overlap implementation."""
import ast
import hashlib
import io
import json
import urllib.request
from pathlib import Path
import numpy as np

BASE = "https://raw.githubusercontent.com/monshap/psanalysis/079e0e17f4c17d046f1d376ca3312a029ba46f0d/"
PREFIX = "tests/SampleImages/Subject1/"
manifest = json.loads(Path(__file__).with_name("CROSS-VALIDATION.json").read_text())

def fetch(path, expected):
    with urllib.request.urlopen(BASE+path,timeout=30) as f:
        raw=f.read(100001)
    if len(raw)>100000 or hashlib.sha1(("blob %d\0"%len(raw)).encode()+raw).hexdigest()!=expected:
        raise ValueError("source identity mismatch")
    return raw

def main():
    src = fetch("psanalysis/analyze_grids.py",manifest["author_algorithm_blob"])
    # Execute only the reviewed, hash-pinned author's pixel2grid function, not the repository.
    node = next(n for n in ast.parse(src).body if isinstance(n,ast.FunctionDef) and n.name=="pixel2grid")
    env={"np":np}
    exec(compile(ast.Module(body=[node],type_ignores=[]),"author_pixel2grid","exec"),env)
    original = env["pixel2grid"]
    data={x["path"].removeprefix(PREFIX):np.loadtxt(io.BytesIO(fetch(x["path"],x["blob"]))) for x in manifest["files"]}
    mask=data["WLMask.txt"]!=0
    h,w=mask.shape
    # overlap matrix: separate algorithm, no author boundary weighting code
    def weights(n,k):
        a=np.arange(n)
        return np.array([np.maximum(0,np.minimum(a+1,(i+1)*n/k)-np.maximum(a,i*n/k)) for i in range(k)])
    W_y,W_x=weights(h,16),weights(w,8)
    comparisons=[]
    for t in (0,1,39):
        for view in ("anterior","posterior"):
            if view=="anterior":
                a,m,b=data[f"AntScans/Tc_{1+t}.txt"],data[f"AntScans/Tc_{81+t}.txt"],data["AntBgScans/Bg_1.txt"]
            else:
                a,m,b=data[f"TcScans/Tc_{41+t}.txt"],data[f"TcScans/Tc_{121+t}.txt"],data["BgScans/Bg_2.txt"]
            assert a.shape==m.shape==b.shape==mask.shape
            z=mask*(a/2-m*2.01/2-b/4)
            actual=original(z,16,8)[0]
            independent=W_y@z@W_x.T
            error=float(np.max(np.abs(actual-independent)))
            assert np.allclose(actual,independent,rtol=0,atol=1e-9)
            comparisons.append({"minute":2*t,"view":view,"cells":128,"max_abs_difference":error})
    print(json.dumps({"status":"PASS","comparisons":comparisons,"cells":768,"scope":"Original pixel2grid only, not full PlanarStudy or geometric-mean pipeline.","medical_authority":False,"learning_write":False},indent=2))
if __name__=="__main__":
    main()
