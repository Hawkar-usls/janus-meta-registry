"""One bounded CINEMA cultural draft relay: immutable creation, no foreign write token."""
import base64,hashlib,json,os,re
from urllib.request import Request,build_opener,HTTPRedirectHandler
from urllib.error import HTTPError
REPO="Hawkar-usls/janus-meta-registry"
PATH="data/CINEMA_SEVEN_SAMURAI_E1.json"
ORIGIN="Hawkar-usls/Janus-Demiurge"
SOURCE="key-history/metabolism/cinema-r13-1015-e1.json"
API="https://api.github.com/repos/"
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*a,**kw):return None
def canon(d):return json.dumps(d,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode()
def sha(d):return hashlib.sha256(canon(d)).hexdigest()
def call(path,method="GET",body=None,token=None):
    headers={"User-Agent":"JANUS-REGISTRY-CINEMA","Accept":"application/vnd.github+json"}
    if token:headers["Authorization"]="Bearer "+token
    if body is not None:headers["Content-Type"]="application/json"
    with build_opener(NoRedirect()).open(Request(API+path,headers=headers,method=method,data=canon(body) if body is not None else None),timeout=25) as r:raw=r.read(500001)
    if len(raw)>500000:raise ValueError("response bound")
    return json.loads(raw)
def decode(d,path):
    raw=base64.b64decode(d["content"])
    if d["path"]!=path or hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()!=d["sha"]:raise ValueError("blob identity")
    return json.loads(raw)
def checked(d):
    r=dict(d);h=r.pop("receipt_sha256",None)
    if h!=sha(r) or r.get("schema")!="janus.cinema.archivist.receipt.v1" or r.get("status")!="DRAFT_READY" or r.get("paid_budget")!=0 or r.get("provider_calls")!=0:raise ValueError("receipt identity")
    doc=r["document"]
    if doc["id"]!="CINEMA_SEVEN_SAMURAI_E1" or doc["film"]["catalog_id"]!=1015 or doc["review"]["epoch"]!=1 or doc["review"]["full_film_viewed"] is not False or doc["sources"][0]["url"]!="https://www.janusfilms.com/films/1015":raise ValueError("document identity")
    return doc,h
def main():
    if os.environ.get("GITHUB_REPOSITORY")!=REPO or os.environ.get("GITHUB_REF")!="refs/heads/main":raise ValueError("scope")
    token=os.environ["REGISTRY_WRITE_TOKEN"]
    try:old=call(REPO+"/contents/"+PATH,token=token)
    except HTTPError as e:
        if e.code!=404:raise
        old=None
    if old:
        d=decode(old,PATH)
        if d.get("id")!="CINEMA_SEVEN_SAMURAI_E1" or not d.get("archivist_receipt"):raise ValueError("immutable archive conflict")
        print("ALREADY_ARCHIVED");return
    commit="9856862ce85ef49d13aacb5b4bec3bab9fed6d28"
    expected="9f4b49fb6c7334aeb47e91f97d030718b9a23808"
    url="https://raw.githubusercontent.com/"+ORIGIN+"/"+commit+"/"+SOURCE
    with build_opener(NoRedirect()).open(Request(url,headers={"User-Agent":"JANUS-REGISTRY-CINEMA"}),timeout=25) as f:raw=f.read(500001)
    if len(raw)>500000 or hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()!=expected:raise ValueError("source blob")
    src={"sha":expected}
    r=json.loads(raw)
    if r.get("status")!="DRAFT_READY":print("HOLD_DRAFT_NOT_READY");return
    doc,h=checked(r)
    doc["archivist_receipt"]={"repository":ORIGIN,"commit":commit,"path":SOURCE,"blob":src["sha"],"receipt_sha256":h,"run_id":r["run_id"],"relay":"AUTOMATIC_PULL"}
    raw=(json.dumps(doc,indent=2,ensure_ascii=False)+"\n").encode()
    result=call(REPO+"/contents/"+PATH,"PUT",{"branch":"main","message":"Archive CINEMA Seven Samurai E1 automatic source-study draft","content":base64.b64encode(raw).decode()},token)
    print("ARCHIVED",result["commit"]["sha"],result["content"]["sha"])
if __name__=="__main__":main()
