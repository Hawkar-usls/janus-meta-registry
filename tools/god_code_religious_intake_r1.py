#!/usr/bin/env python3
"""GOD_CODE R1: bounded real-source acquisition and tracked-tree lexical audit.
No execution of archived code, model prompts, training, scheduler, or publication.
The only outputs are review artifacts; all source bytes are treated as data.
"""
import argparse
import collections
import datetime as dt
import hashlib
import io
import json
import re
import subprocess
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

MANIFEST = Path("data/observations/religious_source_quarantine/JANUS-GOD-CODE-RELIGIOUS-KNOWLEDGE-R1.json")
HOSTS = {"www.gutenberg.org", "gutenberg.org", "ebible.org", "www.ebible.org"}
MAX_SOURCE_BYTES = 16 * 1024 * 1024
MAX_ZIP_EXPANDED = 40 * 1024 * 1024
TERMS = {
    "god_english": r"god(?:s)?|godhead|deit(?:y|ies)|divine|theolog(?:y|ical)",
    "god_slavic": r"бог(?:а|у|ом|е|и|ов|ам|ами|ах|ів|ові)?|бож(?:е|ий|ья|ье|ьей|ьего|ьим|ьих|ий|ого|ому|им|ество|ества|ественный|ественного|ественной|ественные|ественная)|господ(?:ь|а|у|ом|е)|божество",
    "abrahamic_names": r"yahweh|yhwh|jehovah|allah|аллах(?:а|у|ом|е)?|яхве|иегова|єгова|יהוה|الله|إله",
    "religious_context": r"religion|religious|prayer|pray|scripture|bible|qur['’]?an|koran|torah|tanakh|talmud|christ|jesus|trinity|logos|религи(?:я|и|ю|ей|озный|озная|озные)|молитв(?:а|ы|у|е|ой)|библи(?:я|и|ю|ей)|коран(?:а|у|ом)?|тора|танах|талмуд|христос|и[еи]сус|троица",
    "other_traditions": r"brahman|krishna|vishnu|shiva|buddha|dharma|dao|tao|kami|ahura[\s_-]+mazda|waheguru|ik[\s_-]+onkar|брахман|кришна|вишну|шива|будда|дхарма|дао|ками|заратуштра"
}
PATTERNS = {k: re.compile(r"(?<![^\W_])(?:" + v + r")(?![^\W_])", re.I) for k, v in TERMS.items()}

def digest(data):
    return hashlib.sha256(data).hexdigest()

def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    # ASCII escaping protects exact text/paths including uncommon Unicode separators.
    raw = (json.dumps(data, ensure_ascii=True, sort_keys=True, indent=2) + "\n").encode("utf-8")
    with path.open("xb") as f:
        f.write(raw)
    return digest(raw)

def run_git(*args):
    return subprocess.check_output(["git", *args])

def counts(text):
    return {k: n for k, p in PATTERNS.items() if (n := sum(1 for _ in p.finditer(text)))}

def decode_tracked(raw):
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return "text_utf16_bom", raw.decode("utf-16")
        except UnicodeError:
            return "unreadable_encoding", None
    if b"\0" in raw:
        return "binary_nul", None
    try:
        return "text_utf8", raw.decode("utf-8")
    except UnicodeError:
        return "non_utf8_or_binary", None

def audit(base, out):
    identity = run_git("rev-parse", base + "^{commit}").decode().strip()
    tree = run_git("ls-tree", "-r", "-z", "--full-tree", identity)
    entries = [x for x in tree.split(b"\0") if x]
    categories = collections.Counter()
    family_content = collections.Counter()
    family_paths = collections.Counter()
    findings, skipped = [], []
    cache = {}
    with subprocess.Popen(["git", "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        for entry in entries:
            meta, rawpath = entry.split(b"\t", 1)
            mode, kind, sha = meta.decode("ascii").split()
            path = rawpath.decode("utf-8", errors="surrogateescape")
            path_counts = counts(path)
            if mode == "120000":
                status, content_counts, size = "symlink_not_followed", {}, None
            elif kind != "blob":
                status, content_counts, size = "nonblob_not_followed", {}, None
            else:
                if sha not in cache:
                    proc.stdin.write((sha + "\n").encode("ascii"))
                    proc.stdin.flush()
                    hdr = proc.stdout.readline().decode("ascii").split()
                    if len(hdr) != 3 or hdr[0] != sha or hdr[1] != "blob":
                        raise RuntimeError("GIT_BLOB_LOOKUP_FAILURE")
                    size = int(hdr[2])
                    raw = proc.stdout.read(size)
                    if len(raw) != size or proc.stdout.read(1) != b"\n":
                        raise RuntimeError("GIT_BLOB_TRUNCATED")
                    status, text = decode_tracked(raw)
                    cache[sha] = (status, counts(text) if text is not None else {}, size)
                status, content_counts, size = cache[sha]
            categories[status] += 1
            family_content.update(content_counts)
            family_paths.update(path_counts)
            row = {"path":path, "git_object":sha, "bytes":size, "category":status}
            if content_counts or path_counts:
                findings.append({**row, "content_matches":content_counts, "filename_matches":path_counts})
            if not status.startswith("text_"):
                skipped.append(row)
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError("GIT_CAT_FILE_FAILURE")
    assert sum(categories.values()) == len(entries)
    record = {
        "schema":"janus.god_code.registry_lexical_audit.r1",
        "base_commit":identity,
        "git_tree_sha256":digest(tree),
        "scope":"all tracked entries in this exact Git commit (not all Git history, LFS payloads, archives or OCR; compressed, binary and unsupported encodings accounted but not searched)",
        "tracked_entries":len(entries),
        "category_counts":dict(categories),
        "all_entries_accounted":True,
        "unique_blob_cache_size":len(cache),
        "matched_paths":len(findings),
        "content_match_counts":dict(family_content),
        "filename_match_counts":dict(family_paths),
        "terms":TERMS,
        "matches":findings,
        "not_text_or_skipped":skipped,
        "interpretation":"Lexical candidate index only; false positives and missed synonyms remain. Symbolic names and code references are not proof of theological claims. No snippets or secret values emitted.",
        "training_permitted":False
    }
    h = write_json(out/"registry-audit.json", record)
    return {"sha256":h,"base_commit":identity,"tracked_entries":len(entries),
            "category_counts":dict(categories),"matched_paths":len(findings)}

def allowed_url(url):
    u = urllib.parse.urlsplit(url)
    return u.scheme == "https" and u.hostname in HOSTS and not u.username and not u.password and u.port in (None,443)

class RedirectGuard(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not allowed_url(newurl):
            raise ValueError("REDIRECT_OUTSIDE_APPROVED_HOSTS")
        return super().redirect_request(req, fp, code, msg, headers, newurl)

def acquire(url):
    if not allowed_url(url):
        raise ValueError("UNAPPROVED_SOURCE_URL")
    opener = urllib.request.build_opener(RedirectGuard())
    req = urllib.request.Request(url, headers={"User-Agent":"JANUS-GOD-CODE-Research/1 (https://github.com/Hawkar-usls/janus-meta-registry)", "Accept":"*/*"})
    with opener.open(req, timeout=35) as response:
        if not allowed_url(response.geturl()):
            raise ValueError("UNAPPROVED_FINAL_URL")
        raw = response.read(MAX_SOURCE_BYTES + 1)
        if not 0 < len(raw) <= MAX_SOURCE_BYTES:
            raise ValueError("SOURCE_SIZE_BOUND")
        return raw,response.geturl(),response.headers.get("Content-Type"),response.headers.get("ETag"),response.headers.get("Last-Modified")

def parse_source(source, raw):
    if source["format"] == "gutenberg_utf8":
        text = raw.decode("utf-8")
        if len(text) < 1000 or text.lstrip().lower().startswith(("<!doctype","<html")):
            raise ValueError("NOT_EXPECTED_EBOOK_TEXT")
        start = re.search(r"(?im)^\s*\*\*\*\s*START OF (?:THE|THIS) PROJECT GUTENBERG EBOOK", text)
        end = re.search(r"(?im)^\s*\*\*\*\s*END OF (?:THE|THIS) PROJECT GUTENBERG EBOOK", text)
        if not start or not end or end.start() <= start.end():
            raise ValueError("GUTENBERG_BOUNDARY_MARKERS_MISSING")
        if source["identity_token"].casefold() not in text[:min(25000,len(text))].casefold():
            raise ValueError("GUTENBERG_IDENTITY_TOKEN_MISSING")
        assert text.encode("utf-8") == raw
        return {"representation":"EXACT_UTF8_EBOOK_INCLUDING_EDITION_NOTICES_AND_LICENSE","text":text,
                "text_sha256":digest(text.encode("utf-8"))}
    if source["format"] == "ebible_chapters_zip":
        members = []
        total = 0
        seen = set()
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            for i in z.infolist():
                if i.is_dir():
                    continue
                if not i.filename.lower().endswith(".txt"):
                    continue
                if i.filename in seen or i.file_size > 2*1024*1024:
                    raise ValueError("ZIP_MEMBER_BOUND_OR_DUPLICATE")
                seen.add(i.filename)
                total += i.file_size
                if total > MAX_ZIP_EXPANDED:
                    raise ValueError("ZIP_EXPANSION_BOUND")
                b = z.read(i)
                if len(b) != i.file_size:
                    raise ValueError("ZIP_MEMBER_SIZE_MISMATCH")
                text = b.decode("utf-8")
                assert b == text.encode("utf-8")
                members.append({"source_file":i.filename,"sha256":digest(b),"text":text})
        if len(members) < 30 or total < 100000:
            raise ValueError("CHAPTER_PACKAGE_MINIMUM_COVERAGE")
        if source["language"] == "ru" and sum(len(re.findall(r"[А-Яа-яЁё]", m["text"])) for m in members) < 10000:
            raise ValueError("RUSSIAN_LANGUAGE_CHECK")
        return {"representation":"EXACT_UTF8_CHAPTER_MEMBERS_NOT_RETRANSLATED","chapter_files":len(members),
                "expanded_text_bytes":total,"members":members}
    raise ValueError("UNKNOWN_SOURCE_FORMAT")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    assert re.fullmatch(r"[0-9a-f]{40}", args.base)
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert manifest["training_permitted"] is False
    assert manifest["production_authority"] is False
    for p in manifest["extends"]:
        assert Path(p).is_file(), ("MISSING_INHERITED_SOURCE", p)
    sources = manifest["source_acquisition"]["sources"]
    assert 0 < len(sources) <= 20
    assert len({s["id"] for s in sources}) == len(sources)
    args.out.mkdir(parents=True,exist_ok=False)
    audit_info = audit(args.base,args.out)
    receipts = []
    for source in sources:
        ident = source["id"]
        assert re.fullmatch(r"[a-z0-9-]+", ident)
        assert source["admission"] == "QUARANTINE_ONLY"
        try:
            raw, final, media, etag, changed = acquire(source["download_url"])
            contents = parse_source(source,raw)
            record = {
                "schema":"janus.god_code.source_document.r1",
                "status":"ACQUIRED_BYTES__HUMAN_RIGHTS_AND_EDITION_REVIEW_PENDING",
                "source":source,
                "retrieved_utc":dt.datetime.now(dt.timezone.utc).isoformat(),
                "resolved_url":final,"content_type":media,"etag":etag,"last_modified":changed,
                "source_bytes":len(raw),"source_sha256":digest(raw),
                "training_permitted":False,"factual_claims_verified":False,
                "content":contents
            }
            rawfile = args.out/"raw"/(ident+(".zip" if source["format"]=="ebible_chapters_zip" else ".txt"))
            rawfile.parent.mkdir(exist_ok=True)
            with rawfile.open("xb") as f:
                f.write(raw)
            json_path = args.out/"source-documents"/(ident+".json")
            jhash = write_json(json_path,record)
            receipts.append({"id":ident,"status":"ACQUIRED","sha256":digest(raw),"json_sha256":jhash,
                            "source_bytes":len(raw),"json_path":str(json_path.relative_to(args.out))})
            print("ACQUIRED", ident, len(raw), digest(raw), flush=True)
        except Exception as exc:
            receipts.append({"id":ident,"status":"HOLD","error_type":type(exc).__name__,
                            "error_code":getattr(exc,"code",None),
                            "reason":str(exc)[:240]})
            print("HOLD",ident,type(exc).__name__,flush=True)
        time.sleep(0.7)
    good = sum(r["status"]=="ACQUIRED" for r in receipts)
    # Independently re-read and recompute every published byte/JSON hash, fail closed.
    for receipt in receipts:
        if receipt["status"] != "ACQUIRED":
            continue
        p = args.out/receipt["json_path"]
        j = p.read_bytes()
        assert digest(j) == receipt["json_sha256"]
        doc = json.loads(j)
        rawp = next((args.out/"raw").glob(receipt["id"]+".*"))
        raw = rawp.read_bytes()
        assert digest(raw) == doc["source_sha256"] == receipt["sha256"]
        assert parse_source(doc["source"],raw) == doc["content"]
        assert doc["training_permitted"] is False
    summary = {
        "schema":"janus.god_code.religious_intake_receipt.r1",
        "status":"REVIEW_HOLD" if good != len(sources) else "BYTE_ACQUISITION_COMPLETE__REVIEW_PENDING",
        "manifest_sha256":digest(MANIFEST.read_bytes()),
        "audit":audit_info,"sources_planned":len(sources),"sources_acquired":good,
        "sources_hold":len(sources)-good,"receipts":receipts,
        "references_not_acquired":len(manifest["source_acquisition"]["pending_references"]),
        "training_permitted":False,"native_address":"NOT_RUN","production_authority":False,"gs_delta":0
    }
    write_json(args.out/"receipt.json",summary)
    print("GOD_CODE_AUDIT",json.dumps(audit_info,ensure_ascii=True),flush=True)
    print("GOD_CODE_ACQUISITION",good,"/",len(sources),summary["status"],flush=True)

if __name__ == "__main__":
    main()
