"""Pull Gemini drafts from central KEY. Immutable archive, never an accepted film review."""
import base64,json,os,re
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from tools.cinema_r13_archive_relay import call,decode,sha
REPO="Hawkar-usls/janus-meta-registry";ORIGIN="Hawkar-usls/Janus-Demiurge"
def tree(repo,h):
    if repo not in (REPO,ORIGIN) or not re.fullmatch("[a-f0-9]{40}",h):raise ValueError("tree scope")
    with urlopen(Request("https://api.github.com/repos/"+repo+"/git/trees/"+h,headers={"Accept":"application/vnd.github+json","User-Agent":"JANUS-CINEMA-RELAY","Authorization":"Bearer "+os.environ["REGISTRY_WRITE_TOKEN"]}),timeout=25) as response:
        raw=response.read(16000001)
    if len(raw)>16000000:raise ValueError("tree response bound")
    d=json.loads(raw)
    if d.get("truncated"):raise ValueError("tree incomplete")
    return d["tree"]
def sub(repo,h,name):
    a=[x for x in tree(repo,h) if x["path"]==name and x["type"]=="tree"]
    if len(a)!=1:raise ValueError("tree identity")
    return a[0]["sha"]
def check(r,run,ids):
    d=dict(r);h=d.pop("receipt_sha256",None)
    if h!=sha(d) or d.get("schema")!="janus.key.cinema.gemini.v1" or d.get("run_id")!=run or d.get("film_id") not in ids or d.get("epoch")!=1 or d.get("paid_budget")!=0:raise ValueError("receipt")
    if d.get("status")!="DRAFT_READY_FOR_SEMANTIC_REVIEW":return None
    if d.get("provider_calls")!=1 or d.get("free_gate",{}).get("billing_enabled") is not False or d.get("full_film_viewed") is not False:raise ValueError("authority")
    doc=d["document"];i=d["film_id"]
    if doc["id"]!="CINEMA_GEMINI_"+str(i)+"_E1" or doc["film"]["catalog_id"]!=i or doc["review"]["epoch"]!=1 or doc["review"]["full_film_viewed"] is not False or doc["review"]["origin"]!="EXTERNAL_GEMINI_DRAFT__SEMANTIC_REVIEW_REQUIRED" or doc["sources"][0]["url"]!="https://www.janusfilms.com/films/"+str(i):raise ValueError("draft identity")
    return doc
def main():
    if os.environ.get("GITHUB_REPOSITORY")!=REPO or os.environ.get("GITHUB_REF")!="refs/heads/main":raise ValueError("scope")
    token=os.environ["REGISTRY_WRITE_TOKEN"];h=call(ORIGIN+"/git/ref/heads/janus/key-observation-history")["object"]["sha"]
    t=call(ORIGIN+"/git/commits/"+h)["tree"]["sha"];t=sub(ORIGIN,sub(ORIGIN,t,"key-history"),"metabolism")
    cat=decode(call(REPO+"/contents/data/JANUS_FILMS_LIBRARY.json?ref=8efcc95efb4dad390cc20d1095d3192620ee999a"),"data/JANUS_FILMS_LIBRARY.json")
    ids={x["id"] for x in cat["films"]};assert len(ids)==1202
    candidates=[x for x in tree(ORIGIN,t) if x["type"]=="blob" and (x["path"]=="cinema-gemini-47792836157.json" or re.fullmatch(r"cinema-gemini-film-[0-9]+\.json",x["path"]))]
    if len(candidates)>len(ids):raise ValueError("catalog receipt bound")
    rh=call(REPO+"/git/ref/heads/main")["object"]["sha"];rt=call(REPO+"/git/commits/"+rh)["tree"]["sha"];existing={x["path"] for x in tree(REPO,sub(REPO,rt,"data")) if x["type"]=="blob"}
    archived=0;held=0
    for x in sorted(candidates,key=lambda x:x["path"]):
        ident=1011 if x["path"]=="cinema-gemini-47792836157.json" else int(x["path"].split("-")[-1][:-5])
        if ident not in ids:raise ValueError("catalog identity")
        if "CINEMA_GEMINI_"+str(ident)+"_E1.json" in existing:continue
        path="key-history/metabolism/"+x["path"]
        f=call(ORIGIN+"/contents/"+path+"?ref="+h)
        if f["sha"]!=x["sha"]:raise ValueError("source pin")
        r=decode(f,path);run=r["run_id"]
        if not isinstance(run,str) or not run.isdecimal() or r["film_id"]!=ident:raise ValueError("receipt identity")
        doc=check(r,run,ids)
        if doc is None:held+=1;continue
        target="data/"+doc["id"]+".json";doc=dict(doc);doc["archivist_receipt"]={"repository":ORIGIN,"commit":h,"path":path,"blob":f["sha"],"receipt_sha256":r["receipt_sha256"],"run_id":run,"relay":"AUTOMATIC_PULL"};doc["status"]="EXTERNAL_DRAFT_ARCHIVED__SEMANTIC_HOLD"
        try:
            old=decode(call(REPO+"/contents/"+target,token=token),target)
            if old.get("archivist_receipt",{}).get("receipt_sha256")!=r["receipt_sha256"]:raise ValueError("immutable conflict")
            continue
        except HTTPError as e:
            if e.code!=404:raise
        raw=(json.dumps(doc,ensure_ascii=False,indent=2)+"\n").encode()
        c=call(REPO+"/contents/"+target,"PUT",{"branch":"main","message":"Archive external Gemini cultural draft "+doc["id"],"content":base64.b64encode(raw).decode()},token);archived+=1
        print("ARCHIVED",target,c["commit"]["sha"])
        if archived>=4:break
    print("GEMINI_RELAY",json.dumps({"receipts":len(candidates),"held":held,"archived":archived}))
if __name__=="__main__":main()
