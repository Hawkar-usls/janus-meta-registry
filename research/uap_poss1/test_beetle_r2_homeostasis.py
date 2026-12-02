import json
import unittest
from beetle_r2_homeostasis import Scout, aliases, retry_seconds, LIMITS

D = [{"id": "lane"+str(i), "title": str(i), "keywords": ["fast radio burst","VLBI"], "aq":"x","zq":"x"} for i in range(4)]
class Response:
    def __init__(self, status, payload=b"", headers=None):
        self.status_code, self.payload, self.headers = status, payload, headers or {}
    def __enter__(self): return self
    def __exit__(self,*args): pass
    def iter_content(self, n):
        for i in range(0,len(self.payload),n): yield self.payload[i:i+n]
class Session:
    def __init__(self, arxiv=403, zenodo=200, crossref=200):
        self.calls=[]; self.arxiv=arxiv; self.zenodo=zenodo; self.crossref=crossref
    def get(self,u,**kwargs):
        self.calls.append(u)
        if "arxiv" in u:
            return Response(self.arxiv,b'<feed xmlns="http://www.w3.org/2005/Atom"/>')
        if "zenodo" in u:
            return Response(self.zenodo,b'{"hits":{"hits":[]}}')
        return Response(self.crossref,b'{"message":{"items":[{"DOI":"10.1234/test","title":["fast radio burst"]}]}}')
class Tests(unittest.TestCase):
    def scout(self, session, health=None, known=()):
        self.t=1000
        return Scout(session,health if health is not None else {},known,lambda d,i: True,lambda: self.t,lambda n: setattr(self,"t",self.t+n))
    def test_403_fallback_and_dedupe(self):
        s=Session(); x=self.scout(s); r=x.run(D)
        self.assertEqual(sum("arxiv" in u for u in s.calls),1)
        self.assertEqual(sum("crossref" in u for u in s.calls),4)
        self.assertEqual(x.used["items"],1)
        self.assertEqual(x.used["duplicates"],3)
        self.assertEqual(r["1"]["outcomes"][0]["status"],"COOLDOWN")
    def test_persistence(self):
        s=Session(); x=self.scout(s); x.run(D)
        s2=Session(); y=self.scout(s2,x.health); y.run(D)
        self.assertFalse(any("arxiv" in u for u in s2.calls))
    def test_recovery(self):
        s=Session(200); x=self.scout(s,{"arxiv":{"failures":2,"next_allowed_at":999}})
        x.run(D)
        self.assertEqual(x.health["arxiv"]["failures"],0)
        self.assertFalse(any("crossref" in u for u in s.calls))
    def test_all_fail_is_not_empty_success(self):
        x=self.scout(Session(403,429,503)); r=x.run(D)
        self.assertEqual(x.used["requests"],3)
        self.assertTrue(all(d["coverage"]=="PARTIAL_OR_UNKNOWN" for d in r.values()))
    def test_retry_after_and_exact_alias(self):
        self.assertEqual(retry_seconds("7200",0),7200)
        self.assertTrue(aliases({"url":"https://arxiv.org/abs/1234.5678v2"}) & aliases({"url":"https://doi.org/10.48550/arxiv.1234.5678"}))
        self.assertTrue(aliases({"url":"https://zenodo.org/records/123"}) & aliases({"url":"https://doi.org/10.5281/zenodo.123"}))
    def test_global_request_cap(self):
        x=self.scout(Session(200)); x.run(D*10)
        self.assertEqual(x.used["requests"],LIMITS["requests"])
    def test_oversize(self):
        s=Session()
        s.get=lambda *a,**k: Response(200,b"x"*(LIMITS["response"]+1))
        x=self.scout(s); self.assertEqual(x.attempt("arxiv",D[0])["status"],"BUDGET_HOLD")
        self.assertEqual(x.used["items"],0)
    def test_storage_failure_propagates(self):
        x=self.scout(Session())
        def bad(*a): raise OSError("disk full")
        x.add=bad
        with self.assertRaises(OSError): x.run(D)
if __name__=="__main__": unittest.main()
