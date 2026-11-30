"""Public archive acquisition receipt; never extract or republish source data."""
import hashlib,json,sys,urllib.request,zipfile,io
from collections import Counter
URL="https://pmc.ncbi.nlm.nih.gov/articles/instance/11897160/bin/41467_2025_57667_MOESM8_ESM.zip"
try:
    req=urllib.request.Request(URL,headers={"User-Agent":"PULMO-research-archive-check/1.0"})
    with urllib.request.urlopen(req,timeout=60) as f:
        raw=f.read(25000001)
    if len(raw)>25000000 or not zipfile.is_zipfile(io.BytesIO(raw)):
        raise ValueError("not bounded ZIP")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        entries=[x for x in z.infolist() if not x.is_dir()]
        if not entries or sum(x.file_size for x in entries)>200000000:
            raise ValueError("archive bounds")
        if z.testzip() is not None:
            raise ValueError("CRC")
        extensions=Counter(x.filename.rsplit(".",1)[-1].lower() if "." in x.filename else "none" for x in entries)
    print(json.dumps({"status":"ZIP_ACQUIRED_CRC_PASS","bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest(),"entries":len(entries),"extensions":dict(extensions),"scope":"Source Data archive, not raw microscopy corpus. No fit, files not republished.","learning_write":False},indent=2))
except Exception as e:
    print(json.dumps({"status":"HOLD","error_type":type(e).__name__,"scope":"Archive bytes not validated; no data admission"}))
    sys.exit(1)
