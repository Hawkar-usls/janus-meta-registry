"""Bounded UAP-only metadata scout. No downloads, credentials or physical admission."""
import datetime as dt
import json
import re
import time
import urllib.parse as url
import xml.etree.ElementTree as ET

LIMITS = {"requests": 12, "bytes": 8_000_000, "items": 32, "response": 2_000_000}
ENDPOINTS = {
    "arxiv": "https://export.arxiv.org/api/query",
    "zenodo": "https://zenodo.org/api/records",
    "crossref": "https://api.crossref.org/works",
}
INTERVALS = {"arxiv": 3.0, "zenodo": 1.0, "crossref": 1.0}

class SourceFailure(Exception):
    def __init__(self, code, retry_after=0):
        super().__init__(str(code))
        self.code = code
        self.retry_after = retry_after

class BudgetHold(Exception):
    pass

def aliases(item):
    """Conservative exact-ID aliases only; never dedupe on a similar title."""
    s = str(item.get("url", ""))
    p = url.urlparse(s)
    host = (p.hostname or "").lower()
    path = p.path.rstrip("/")
    out = set()
    if host in {"arxiv.org", "www.arxiv.org", "export.arxiv.org"}:
        if path.startswith(("/abs/", "/pdf/")):
            out.add("arxiv:" + re.sub(r"v\d+$", "", path[5:].removesuffix(".pdf")).lower())
    if host in {"zenodo.org", "www.zenodo.org"}:
        m = re.fullmatch(r"/records?/(\d+)", path)
        if m:
            out.add("zenodo:" + m.group(1))
    doi = str(item.get("doi") or "").strip().lower()
    if host == "doi.org":
        doi = url.unquote(path.lstrip("/")).lower()
    if re.fullmatch(r"10\.\d{4,9}/\S+", doi):
        out.add("doi:" + doi)
        if doi.startswith("10.48550/arxiv."):
            out.add("arxiv:" + re.sub(r"v\d+$", "", doi[len("10.48550/arxiv."):]))
        if doi.startswith("10.5281/zenodo."):
            out.add("zenodo:" + doi[len("10.5281/zenodo."):])
    if not out and p.scheme == "https" and host:
        out.add("url:" + s)
    return out

def text(v):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", str(v or ""))).strip()

def parse(source, body):
    if source == "arxiv":
        root = ET.fromstring(body)
        ns = {"a": "http://www.w3.org/2005/Atom"}
        if root.tag != "{http://www.w3.org/2005/Atom}feed":
            raise ValueError("not Atom feed")
        for e in root.findall("a:entry", ns):
            link = e.findtext("a:id", default="", namespaces=ns).replace("http://", "https://", 1)
            if not aliases({"url": link}) or url.urlparse(link).hostname not in {"arxiv.org", "www.arxiv.org", "export.arxiv.org"}:
                continue
            yield {"source": source, "url": link, "title": text(e.findtext("a:title", namespaces=ns)), "summary": text(e.findtext("a:summary", namespaces=ns))[:4000], "tags": [], "published": e.findtext("a:published", namespaces=ns)}
    elif source == "zenodo":
        for rec in json.loads(body)["hits"]["hits"]:
            rid = str(rec.get("id", ""))
            if not rid.isdigit():
                continue
            m = rec.get("metadata", {})
            yield {"source": source, "url": "https://zenodo.org/records/" + rid, "title": text(m.get("title")), "summary": text(m.get("description"))[:4000], "tags": [str(x) for x in (m.get("keywords") or [])], "doi": rec.get("doi"), "record_id": rid, "published": m.get("publication_date")}
    elif source == "crossref":
        for rec in json.loads(body)["message"]["items"]:
            doi = str(rec.get("DOI", "")).lower()
            if not re.fullmatch(r"10\.\d{4,9}/\S+", doi):
                continue
            titles = rec.get("title") or []
            yield {"source": source, "url": "https://doi.org/" + url.quote(doi, safe="/"), "doi": doi, "title": text(titles[0] if titles else ""), "summary": text(rec.get("abstract"))[:4000], "tags": [str(x) for x in (rec.get("subject") or [])], "published": rec.get("published", {}).get("date-parts")}

def params(source, direction):
    if source == "arxiv":
        return {"search_query": direction["aq"], "start": 0, "max_results": 8, "sortBy": "submittedDate", "sortOrder": "descending"}
    if source == "zenodo":
        return {"q": direction["zq"], "size": 8, "sort": "mostrecent"}
    return {"query.bibliographic": " ".join(direction["keywords"][:2]), "rows": 8, "sort": "relevance"}

def retry_seconds(value, now):
    try:
        return max(0, int(value))
    except (ValueError, TypeError):
        try:
            from email.utils import parsedate_to_datetime
            return max(0, int(parsedate_to_datetime(value).timestamp() - now))
        except (ValueError, TypeError, OverflowError, AttributeError):
            return 0

class Scout:
    def __init__(self, session, health, known, add, clock=time.time, sleep=time.sleep):
        self.session, self.health, self.known, self.add = session, health, set(known), add
        self.clock, self.sleep = clock, sleep
        self.used = {"requests": 0, "bytes": 0, "items": 0, "duplicates": 0}
        self.last = {}

    def fetch(self, source, direction):
        if self.used["requests"] >= LIMITS["requests"] or self.used["bytes"] >= LIMITS["bytes"] or self.used["items"] >= LIMITS["items"]:
            raise BudgetHold()
        delay = INTERVALS[source] - (self.clock() - self.last.get(source, -1e12))
        if delay > 0:
            self.sleep(delay)
        self.last[source] = self.clock()
        self.used["requests"] += 1
        with self.session.get(ENDPOINTS[source], params=params(source, direction), timeout=(5, 20), stream=True, allow_redirects=False) as r:
            if r.status_code != 200:
                raise SourceFailure(r.status_code, retry_seconds(r.headers.get("Retry-After"), self.clock()))
            data = bytearray()
            for chunk in r.iter_content(16384):
                # Account for the received chunk before rejecting over-limit responses.
                self.used["bytes"] += len(chunk)
                if self.used["bytes"] > LIMITS["bytes"] or len(data) + len(chunk) > LIMITS["response"]:
                    raise BudgetHold()
                data.extend(chunk)
        return list(parse(source, bytes(data)))

    def attempt(self, source, direction):
        h = self.health.get(source, {})
        now = self.clock()
        if now < h.get("next_allowed_at", 0):
            return {"source": source, "status": "COOLDOWN", "next_allowed_at": h["next_allowed_at"], "last_error": h.get("last_error")}
        try:
            items = self.fetch(source, direction)
        except BudgetHold:
            return {"source": source, "status": "BUDGET_HOLD"}
        except Exception as exc:
            # No retry within the run after a rejection. No alternate host or bypass.
            count = min(8, int(h.get("failures", 0)) + 1)
            code = exc.code if isinstance(exc, SourceFailure) else type(exc).__name__
            base = 86400 if code in (401, 403) else 3600
            wait = max(min(7 * 86400, base * 2 ** (count - 1)), getattr(exc, "retry_after", 0))
            self.health[source] = {"failures": count, "last_error": str(code), "next_allowed_at": self.clock() + wait}
            return {"source": source, "status": "ERROR", "error": str(code), "next_allowed_at": self.health[source]["next_allowed_at"]}
        self.health[source] = {"failures": 0, "next_allowed_at": 0, "last_error": None}
        accepted = duplicates = 0
        for item in items:
            if self.used["items"] >= LIMITS["items"]:
                break
            ids = aliases(item)
            if not ids or not item["title"]:
                continue
            if ids & self.known:
                duplicates += 1
                self.used["duplicates"] += 1
                continue
            # Persistence errors must propagate; never misclassify as source errors.
            if self.add(direction, item):
                self.known.update(ids)
                accepted += 1
                self.used["items"] += 1
        return {"source": source, "status": "OK", "returned": len(items), "new_candidates": accepted, "duplicates": duplicates}

    def run(self, directions):
        summary = {}
        for d in directions:
            a = self.attempt("arxiv", d)
            z = self.attempt("zenodo", d)
            c = self.attempt("crossref", d) if a["status"] != "OK" or z["status"] != "OK" else {"source": "crossref", "status": "STANDBY"}
            outcomes = [a, z, c]
            summary[d["title"]] = {"outcomes": outcomes, "errors": [x for x in outcomes if x["status"] == "ERROR"], "new_candidates": sum(x.get("new_candidates", 0) for x in outcomes), "coverage": "PARTIAL_OR_UNKNOWN" if any(x["status"] not in ("OK", "STANDBY") for x in outcomes) else "PRIMARY_QUERIES_OK"}
        return summary
