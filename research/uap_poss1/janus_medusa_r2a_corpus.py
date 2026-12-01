"""Corpus-wide still inventory and image quality/deduplication; no video or automatic object identification."""
import hashlib,json,pathlib,urllib.parse,collections,concurrent.futures,threading
import requests,cv2,numpy as np
R=pathlib.Path(__file__).resolve().parents[2];O=R/"registry/uap/medusa";P=O/"MEDUSA-R2A-CORPUS-SCREEN-FORENSICS-CONTRACT-2026-12-01.json"
p=json.loads(P.read_text());lim=p["limits"];lock=threading.Lock();used=0
allowed={"uap-archive.org","www.uap-archive.org","media.uap-archive.org"}
def sha(b):return hashlib.sha256(b).hexdigest()
def get(url,cap,kind):
    global used
    u=urllib.parse.urlparse(url)
    if u.scheme!="https" or u.hostname not in allowed:raise ValueError("HOST_HOLD")
    with requests.get(url,stream=True,allow_redirects=False,timeout=(8,20),headers={"User-Agent":"JANUS public still-image provenance research/1.0"}) as r:
        if r.status_code!=200:raise ValueError("HTTP:"+str(r.status_code))
        ct=r.headers.get("Content-Type","").lower()
        if not ct.startswith(kind):raise ValueError("CONTENT_TYPE:"+ct)
        if int(r.headers.get("Content-Length","0"))>cap:raise ValueError("SIZE_HOLD")
        b=bytearray()
        for chunk in r.iter_content(65536):
            with lock:
                if used+len(chunk)>lim["max_total_bytes"]:raise ValueError("TOTAL_BUDGET")
                used+=len(chunk)
            if len(b)+len(chunk)>cap:raise ValueError("SIZE_HOLD")
            b.extend(chunk)
        return bytes(b)
def manifest(url,key):
    b=get(url,12000000,"application/json");j=json.loads(b);a=j[key]
    if len(a)!=j["count"]:raise ValueError("MANIFEST_COUNT")
    return a,{"url":url,"sha256":sha(b),"count":len(a)}
media,receipt=manifest(p["manifest_url"],"media")
try:cases,case_receipt=manifest(p["cases_url"],"cases")
except Exception as ex:cases=[];case_receipt={"status":"HOLD","error":str(ex)}
rows=[];targets={}
for i,m in enumerate(media):
    t=m.get("type");url=m.get("url");poster=m.get("poster");still=poster if t=="video" else url if t=="image" else None
    row={"index":i,"record":m.get("record"),"label":m.get("label"),"type":t,"source_url":url,"poster":poster}
    if still:
        still=urllib.parse.urljoin(p["manifest_url"],still);row["still_url"]=still;row["status"]="PENDING";targets.setdefault(still,None)
    else:row["status"]="NO_PUBLISHED_STILL"
    rows.append(row)
for m in p["manual_review"]:targets.setdefault(m["url"],None)
urls=list(targets)
def inspect(url):
    x={"url":url,"object_roi_verified":False,"physical_admission":False}
    try:
        b=get(url,lim["max_still_bytes"],"image/");x.update(bytes=len(b),sha256=sha(b))
        im=cv2.imdecode(np.frombuffer(b,np.uint8),cv2.IMREAD_GRAYSCALE)
        if im is None or im.size>lim["max_pixels"]:raise ValueError("IMAGE_DECODE_OR_SIZE")
        small=cv2.resize(im,(9,8),interpolation=cv2.INTER_AREA);bits=(small[:,1:]>small[:,:-1]).ravel()
        phash=f"{int(''.join('1' if v else '0' for v in bits),2):016x}"
        x.update(status="STILL_DECODED__ROI_REVIEW_REQUIRED",shape=list(im.shape),dhash64=phash,whole_frame_contrast_p95_p05=float(np.percentile(im,95)-np.percentile(im,5)),whole_frame_edge_energy=float(cv2.Laplacian(im,cv2.CV_64F).var()),ceiling="Whole-frame diagnostics only; no shape or dynamics attribution.")
        path=pathlib.Path("/tmp/medusa-stills");path.mkdir(exist_ok=True);(path/(x["sha256"]+".image")).write_bytes(b)
    except Exception as ex:x.update(status="HOLD",error=str(ex))
    return x
with concurrent.futures.ThreadPoolExecutor(max_workers=lim["workers"]) as pool:
    for u,x in zip(urls[:lim["max_stills"]],pool.map(inspect,urls[:lim["max_stills"]])):targets[u]=x
for u in urls:
    if targets[u] is None:targets[u]={"url":u,"status":"BATCH_LIMIT_HOLD"}
for row in rows:
    if "still_url" in row:row["status"]=targets[row["still_url"]]["status"];row["sha256"]=targets[row["still_url"]].get("sha256")
ok=[v for v in targets.values() if v["status"].startswith("STILL_DECODED")]
group=collections.defaultdict(list)
for v in ok:group[v["sha256"]].append(v["url"])
out={"schema":"janus.medusa.r2a.result.v1","status":"CORPUS_STILL_INVENTORY__PHYSICAL_HOLD","manifest":receipt,"case_manifest":case_receipt,"case_groups":len(cases),"media_types":dict(collections.Counter(r["type"] for r in rows)),"media_rows":rows,"stills":list(targets.values()),"unique_still_bytes":len(group),"decoded_still_urls":len(ok),"exact_duplicate_groups":[v for v in group.values() if len(v)>1],"manual_review":p["manual_review"],"historical_inventory_count":len(p["historical_inventory"]),"source_catalog_count":len(p["source_catalog"]),"historical_candidate_total":p["historical_candidate_total"],"jellyfish_candidate_count":len(p["jellyfish_candidates"]),"network_bytes":used,"video_downloads":0,"object_classification_completed":False,"physical_admission":False,"live_cortex_write":False}
(O/"r2a-corpus-result.json").write_text(json.dumps(out,indent=2,ensure_ascii=False,allow_nan=False)+"\n")
print(json.dumps({k:v for k,v in out.items() if k not in ("media_rows","stills","exact_duplicate_groups","manual_review")}),flush=True)
