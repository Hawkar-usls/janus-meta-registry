"""MEDUSA R2B: exact-byte replay and unverified contour proposals, stills only."""
import collections,hashlib,json,pathlib,sys
import cv2,numpy as np,requests,fitz
R=pathlib.Path(__file__).resolve().parents[2];O=R/"registry/uap/medusa";P=O/"MEDUSA-R2B-REAL-CONTOUR-RECOVERY-CONTRACT-2026-12-01.json"
p=json.loads(P.read_text());cfg=p["method"];inp=pathlib.Path(sys.argv[1]);outdir=pathlib.Path("/tmp/medusa-review");outdir.mkdir(exist_ok=True)
def sha(b):return hashlib.sha256(b).hexdigest()
def require(c,m):
    if not c:raise ValueError(m)
def finite(x):return float(x) if np.isfinite(x) else None
def overlap(a,b):
    a0,a1=a["bbox"],b["bbox"];x0=max(a0[0],a1[0]);y0=max(a0[1],a1[1]);x1=min(a0[0]+a0[2],a1[0]+a1[2]);y1=min(a0[1]+a0[3],a1[1]+a1[3])
    if x1<=x0 or y1<=y0:return 0.
    z=a["mask"][y0-a0[1]:y1-a0[1],x0-a0[0]:x1-a0[0]]&b["mask"][y0-a1[1]:y1-a1[1],x0-a1[0]:x1-a1[0]]
    inter=int(z.sum());return inter/max(1,a["area"]+b["area"]-inter)
def components(v,threshold):
    m=(v>=threshold).astype(np.uint8);n,l,stats,_=cv2.connectedComponentsWithStats(m)
    h,w=m.shape;res=[]
    for i in range(1,n):
        x,y,bw,bh,area=map(int,stats[i])
        if area<cfg["minimum_area_px"] or area>h*w*cfg["maximum_fraction"] or min(bw,bh)<3 or x<2 or y<2 or x+bw>w-2 or y+bh>h-2:continue
        if max(bw,bh)/min(bw,bh)>12:continue
        mask=l[y:y+bh,x:x+bw]==i
        if area/(bw*bh)<.09:continue
        strength=float(np.mean(v[y:y+bh,x:x+bw][mask]))
        res.append({"bbox":[x,y,bw,bh],"mask":mask,"area":area,"contrast":strength,"score":strength*np.sqrt(area)})
    return sorted(res,key=lambda c:c["score"],reverse=True)[:cfg["max_proposals_per_scale_polarity"]]
def describe(c,h,w,scale,pol,stability):
    x,y,bw,bh=c["bbox"];m=c["mask"].astype(np.uint8);cnts,_=cv2.findContours(m,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE);cnt=max(cnts,key=cv2.contourArea);area=float(cv2.contourArea(cnt));per=float(cv2.arcLength(cnt,True));hull=float(cv2.contourArea(cv2.convexHull(cnt)))
    if area<=0 or per<=0:return None
    cnt=cv2.approxPolyDP(cnt,.7,True)[:,0,:];poly=[[round((int(v[0])+x)/w,6),round((int(v[1])+y)/h,6)] for v in cnt]
    ys,xs=np.where(m>0);mid=np.median(xs);upper=m[:max(1,bh//2)];lower=m[max(1,bh//2):]
    def width(q):
        a=np.flatnonzero(q.any(axis=0))
        return int(a[-1]-a[0]+1) if len(a) else None
    return {"bbox_xywh_px":[x,y,bw,bh],"bbox_xywh_normalized":[x/w,y/h,bw/w,bh/h],"polygon_normalized":poly,"area_pixels":c["area"],"perimeter_px":per,"aspect_width_height":bw/bh,"circularity":4*np.pi*area/per**2,"solidity":area/max(hull,1e-9),"left_right_mass_asymmetry":float(abs(np.mean(xs<mid)-np.mean(xs>mid))),"upper_width_px":width(upper),"lower_width_px":width(lower),"contrast_dn":c["contrast"],"scale_px":scale,"polarity":pol,"threshold_iou":stability,"score":float(c["score"]),"target_roi_verified":False,"appendage_count":None}
def proposals(im):
    h,w=im.shape;ratio=min(1.,cfg["max_side"]/max(h,w));v=cv2.resize(im,(max(1,round(w*ratio)),max(1,round(h*ratio))),interpolation=cv2.INTER_AREA) if ratio<1 else im.copy()
    h,w=v.shape;a=v.astype(np.float32);results=[]
    for s in cfg["scales_px"]:
        residual=a-cv2.GaussianBlur(a,(0,0),s)
        med=float(np.median(residual));noise=max(1.,1.4826*float(np.median(abs(residual-med))))
        for pol,sgn in [("bright",1),("dark",-1)]:
            r=sgn*(residual-med);thresholds=[max(cfg["min_pixel_contrast"],k*noise) for k in cfg["thresholds_mad"]]
            if len(set(thresholds))<2:thresholds=[cfg["min_pixel_contrast"],cfg["min_pixel_contrast"]+2,cfg["min_pixel_contrast"]+4]
            low,mid,high=[components(r,t) for t in thresholds]
            for c in mid:
                iou=[max((overlap(c,b) for b in group),default=0.) for group in (low,high)]
                if min(iou)<cfg["min_iou"]:continue
                q=describe(c,h,w,s,pol,iou)
                if q is not None:q["threshold_dn"]=thresholds;results.append(q)
    # Suppress almost identical spatial proposals across scales, without
    # inferring target identity. Preserve scale/threshold in retained proposals.
    chosen=[]
    def box_iou(a,b):
        x,y,w,h=a;X,Y,W,H=b;i=max(0,min(x+w,X+W)-max(x,X))*max(0,min(y+h,Y+H)-max(y,Y));return i/max(1,w*h+W*H-i)
    for r in sorted(results,key=lambda c:c["score"],reverse=True):
        if any(r["polarity"]==q["polarity"] and box_iou(r["bbox_xywh_px"],q["bbox_xywh_px"])>.8 for q in chosen):continue
        chosen.append(r)
        if len(chosen)>=cfg["max_proposals_per_image"]:break
    return chosen,v
def overlay(im,rr,path):
    color=cv2.cvtColor(im,cv2.COLOR_GRAY2BGR);h,w=im.shape
    for i,c in enumerate(rr):
        pts=np.array([[round(x*w),round(y*h)] for x,y in c["polygon_normalized"]],np.int32)
        cv2.polylines(color,[pts],True,(40,200,255),1,cv2.LINE_AA);x,y,_,_=c["bbox_xywh_px"];cv2.putText(color,str(i+1),(x,max(12,y-3)),cv2.FONT_HERSHEY_SIMPLEX,.35,(0,220,255),1,cv2.LINE_AA)
    cv2.imwrite(str(path),color)
# Verify exact original byte corpus from the published artifact.
a=json.loads((O/"r2a-corpus-result.json").read_text());pro=json.loads((O/"MEDUSA-R2A-PROVENANCE-SCREEN-2026-12-01-v1.0.json").read_text())
expected={r["sha256"] for r in a["stills"] if r["status"].startswith("STILL_DECODED")}
actual={};bad=[]
for f in inp.rglob("*.image"):
    b=f.read_bytes();h=sha(b)
    if f.stem!=h:bad.append(f.name);continue
    actual[h]=f
require(not bad and set(actual)==expected and len(expected)==p["parent"]["expected_unique_sha256"],"EXACT_CORPUS_HASH_MISMATCH")
# Provenance constraints are inherited, not learned from pixel appearance.
by=collections.defaultdict(list)
for r in pro["visual_records"]:
    if r["sha256"]:by[r["sha256"]].append(r)
rows=[]
for h,f in sorted(actual.items()):
    b=f.read_bytes();im=cv2.imdecode(np.frombuffer(b,np.uint8),cv2.IMREAD_GRAYSCALE);require(im is not None,"DECODE")
    rr,v=proposals(im);records=by[h]
    classes=sorted({r["provenance_class"] for r in records}) or ["MANUAL_STILL_UNVERIFIED"]
    excluded=any(x in ("WITNESS_RECONSTRUCTION","SPACE_IMAGERY_METADATA_LABEL_ONLY") for x in classes)
    row={"sha256":h,"image_shape":list(im.shape),"analysis_shape":list(v.shape),"provenance":classes,"archive_record_indices":[r["index"] for r in records],"physical_pool_excluded":excluded,"status":"CONTOUR_PROPOSALS__TARGET_UNVERIFIED" if rr else "NO_STABLE_PROPOSAL","proposals":rr,"physical_admission":False}
    rows.append(row);overlay(v,rr,outdir/(h+".png"))
# Minimal implementation checks, not real-world classifier validation.
controls=[]
for name,bg,fg,kind in [("blank",100,100,"blank"),("bright_disk",40,210,"disk"),("dark_disk",210,40,"disk"),("elongated",40,210,"rect")]:
    im=np.full((180,180),bg,np.uint8);truth=np.zeros_like(im)
    if kind=="disk":cv2.circle(truth,(90,90),22,1,-1)
    if kind=="rect":cv2.rectangle(truth,(60,78),(120,102),1,-1)
    im[truth>0]=fg;rr,v=proposals(im);ious=[]
    for q in rr:
        m=np.zeros_like(truth);pts=np.array([[round(x*180),round(y*180)] for x,y in q["polygon_normalized"]],np.int32);cv2.fillPoly(m,[pts],1);ious.append(float(np.logical_and(m,truth).sum()/max(1,np.logical_or(m,truth).sum())))
    controls.append({"id":name,"proposals":len(rr),"best_iou":max(ious,default=0.),"pass":not rr if kind=="blank" else max(ious,default=0.)>=.55})
# Two manually located report crops, same event; no full footage.
report={"status":"HOLD","url":p["report"]["url"],"crops":[]}
try:
    q=p["report"];b=bytearray()
    with requests.get(q["url"],stream=True,timeout=(10,30),allow_redirects=False) as resp:
        require(resp.status_code==200,"REPORT_HTTP:"+str(resp.status_code))
        for chunk in resp.iter_content(65536):
            require(len(b)+len(chunk)<=q["max_bytes"],"REPORT_SIZE");b.extend(chunk)
    require(bytes(b).startswith(b"%PDF-"),"NOT_PDF")
    report.update(sha256=sha(b),bytes=len(b))
    doc=fitz.open(stream=bytes(b),filetype="pdf");require(len(doc)==q["expected_pages"],"REPORT_PAGES")
    page=doc[q["page_index"]];require("Figure 1" in page.get_text(),"REPORT_LAYOUT")
    pix=page.get_pixmap(matrix=fitz.Matrix(2,2),colorspace=fitz.csGRAY);im=np.frombuffer(pix.samples,np.uint8).reshape(pix.height,pix.width);H,W=im.shape
    for c in q["crops"]:
        x0,y0,x1,y1=c["roi"];x0,x1=round(x0*W),round(x1*W);y0,y1=round(y0*H),round(y1*H);roi=im[y0:y1,x0:x1].copy();rr,v=proposals(roi)
        sx,sy=c["seed"];sx=(sx*W-x0)/(x1-x0);sy=(sy*H-y0)/(y1-y0)
        candidates=[]
        for z in rr:
            if c["polarity"]!="both" and z["polarity"]!=c["polarity"]:continue
            x,y,w,h=z["bbox_xywh_normalized"]
            if x<=sx<=x+w and y<=sy<=y+h:candidates.append(z)
        report["crops"].append({"id":c["id"],"roi_page_normalized":c["roi"],"shape":list(roi.shape),"crop_sha256":sha(roi.tobytes()),"proposals":candidates,"status":"SEEDED_PROPOSAL_REVIEW_REQUIRED" if candidates else "NO_STABLE_SEEDED_PROPOSAL","appendage_count":None,"physical_admission":False})
        cv2.imwrite(str(outdir/(c["id"]+"_crop.png")),roi);overlay(v,candidates,outdir/(c["id"]+"_overlay.png"))
    report["status"]="REPORT_STILLS_DECODED__CONTOUR_REVIEW_REQUIRED"
except Exception as ex:report["error"]=str(ex)
gates={"exact_corpus":len(actual)==197,"url_coverage":sum(r["status"].startswith("STILL_DECODED") for r in a["stills"])==198,"provenance_rows":len(pro["visual_records"])==198 and all(r["sha256"] is None or r["sha256"] in actual for r in pro["visual_records"]),"blank_control":controls[0]["pass"],"bright_dark_controls":all(r["pass"] for r in controls[1:3]),"no_physical_admission":all(not r["physical_admission"] for r in rows)}
out={"schema":"janus.medusa.r2b.result.v1","status":"REAL_CONTOUR_PROPOSALS__ROI_REVIEW_HOLD","contract_sha256":sha(P.read_bytes()),"unique_exact_images":len(actual),"decoded_url_receipts":198,"images_with_proposals":sum(bool(r["proposals"]) for r in rows),"proposal_count":sum(len(r["proposals"]) for r in rows),"excluded_provenance_images":sum(r["physical_pool_excluded"] for r in rows),"verified_object_roi_count":0,"controls":controls,"gates":gates,"report":report,"images":rows,"video_downloads":0,"physical_admission":False,"live_cortex_write":False}
(O/"r2b-contour-result.json").write_text(json.dumps(out,indent=2,ensure_ascii=False,allow_nan=False)+"\n")
print(json.dumps({k:v for k,v in out.items() if k!="images"},ensure_ascii=False,allow_nan=False),flush=True)
if not all(gates.values()):raise SystemExit(1)
