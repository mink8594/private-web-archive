#!/usr/bin/env python3
"""Read-only integrity audit for every indexed standalone WACZ archive."""
import argparse, gzip, json, re, zipfile, hashlib
from pathlib import Path
from datetime import datetime, timezone

ROOT=Path(__file__).resolve().parents[1]
ARCHIVES=ROOT/"archives"
INDEX=ARCHIVES/"index.json"
OUTPUT=ARCHIVES/"quality-report.json"

def parse_warc_responses(payload):
    """Extract HTTP response status and content type from decompressed WARC records."""
    found=[]
    pos=0
    while True:
        start=payload.find(b"WARC/",pos)
        if start<0: break
        end=payload.find(b"\r\n\r\n",start)
        if end<0: break
        header=payload[start:end].decode("latin-1","replace")
        fields={}
        for line in header.splitlines()[1:]:
            if ":" in line:
                key,value=line.split(":",1);fields[key.strip().lower()]=value.strip()
        try: length=int(fields.get("content-length","0"))
        except ValueError: break
        body_start=end+4;body_end=body_start+length
        if body_end>len(payload): break
        record_type=fields.get("warc-type","").lower()
        if record_type=="response":
            body=payload[body_start:body_end]
            match=re.search(rb"HTTP/\d(?:\.\d)?\s+(\d{3})",body)
            if match:
                ctype_match=re.search(rb"(?im)^Content-Type:\s*([^\r\n]+)",body)
                http_end=body.find(b"\r\n\r\n")
                payload_body=body[http_end+4:] if http_end>=0 else body
                found.append({"recordType":"response","url":fields.get("warc-target-uri",""),"warcDate":fields.get("warc-date",""),"status":int(match.group(1)),
                              "contentType":ctype_match.group(1).decode("latin-1").strip().lower() if ctype_match else "",
                              "sha256":hashlib.sha256(payload_body).hexdigest()})
        elif record_type=="revisit":
            found.append({"recordType":"revisit","url":fields.get("warc-target-uri",""),"warcDate":fields.get("warc-date",""),
                          "refersTo":fields.get("warc-refers-to",""),
                          "refersToTarget":fields.get("warc-refers-to-target-uri",""),
                          "refersToDate":fields.get("warc-refers-to-date","")})
        elif record_type:
            found.append({"recordType":record_type})
        pos=body_end
    return found

def valid_cdxj(raw):
    """Require at least one syntactically valid CDXJ entry."""
    entries=0
    for line in raw.decode("utf-8-sig","replace").splitlines():
        if not line.strip(): continue
        parts=line.split(" ",2)
        if len(parts)!=3: return False
        try: payload=json.loads(parts[2])
        except Exception: return False
        if not isinstance(payload,dict): return False
        entries+=1
    return entries>0

def valid_crawl_id(value):
    return (
        isinstance(value,str) and bool(value.strip()) and
        not any(char.isspace() or ord(char)<32 for char in value) and
        "/" not in value and chr(92) not in value and ".." not in value
    )

def apply_index_crawl_id(snapshot,index_item):
    crawl_id=index_item.get("crawlId") if isinstance(index_item,dict) else None
    if crawl_id is None:
        return snapshot
    if not valid_crawl_id(crawl_id):
        snapshot["errors"].append("invalid-index-crawl-id")
    elif snapshot.get("crawlIds") and crawl_id not in snapshot["crawlIds"]:
        snapshot["errors"].append("index-crawl-id-not-present-in-wacz-crawlIds")
    elif snapshot.get("crawlId") and snapshot["crawlId"]!=crawl_id:
        snapshot["errors"].append("index-crawl-id-mismatch")
    else:
        snapshot["indexedCrawlId"]=crawl_id
        snapshot["crawlId"]=crawl_id
        source=snapshot.get("crawlIdSource")
        snapshot["crawlIdSource"]=(source+"+archive-index") if source else "archive-index"
    if snapshot.get("errors"): snapshot["status"]="failed"
    return snapshot

def inspect(path):
    result={"name":path.name,"exists":path.is_file(),"zipValid":False,"crcValid":False,
            "packageValid":False,"packageId":None,"crawlId":None,"indexedCrawlId":None,"crawlIdSource":None,"crawlIds":[],"declaredDependencies":[],"pagesFile":False,"pageRecords":0,"uniquePages":0,
            "warcFiles":0,"warcGzipValid":False,"warcRecordTypes":{},"revisitRecords":0,"revisitReferences":[],"responseRecordKeys":[],"httpResponses":0,"httpErrorResponses":0,"httpStatusCounts":{},"failedResourceUrls":[],"resourceHashes":{},"indexFiles":[],"indexValid":False,"errors":[],"warnings":[]}
    if not path.is_file():
        result["errors"].append("missing-file"); result["status"]="failed"; return result
    try:
        with zipfile.ZipFile(path) as zf:
            names=set(zf.namelist()); result["zipValid"]=True
            bad=zf.testzip(); result["crcValid"]=bad is None
            if bad: result["errors"].append("zip-crc:"+bad)
            if "datapackage.json" not in names:
                result["errors"].append("missing-datapackage")
            else:
                try:
                    package_bytes=zf.read("datapackage.json")
                    package=json.loads(package_bytes)
                    result["packageId"]=package.get("id")
                    result["crawlId"]=package.get("crawlId")
                    if result["crawlId"]:
                        if not valid_crawl_id(result["crawlId"]):
                            result["errors"].append("invalid-datapackage-crawlId")
                            result["crawlId"]=None
                        else:
                            result["crawlIdSource"]="datapackage"
                    relation=package.get("relation") or {}
                    requires=relation.get("requires",[]) if isinstance(relation,dict) else []
                    result["declaredDependencies"]=requires if isinstance(requires,list) else []
                    result["packageValid"]=isinstance(package,dict)
                    if not result["packageValid"]: result["errors"].append("invalid-datapackage")
                except Exception: result["errors"].append("invalid-datapackage")
            crawl_id_file=next((n for n in sorted(names) if n.endswith("crawlIds/crawlIds.txt")),None)
            if crawl_id_file:
                try:
                    file_ids=[x.strip() for x in zf.read(crawl_id_file).decode("utf-8-sig").splitlines() if x.strip()]
                    if any(not valid_crawl_id(value) for value in file_ids):
                        result["warnings"].append("invalid-crawlIds-file")
                    else:
                        if result["crawlId"] and result["crawlId"] not in file_ids:
                            result["errors"].append("datapackage-crawlId-not-present-in-crawlIds-file")
                        result["crawlIds"]=file_ids
                        if len(file_ids)==1 and not result["crawlId"]:
                            result["crawlId"]=file_ids[0]
                            result["crawlIdSource"]="crawlIds-file"
                        elif result["crawlId"] and file_ids:
                            result["crawlIdSource"]="datapackage+crawlIds-file"
                        elif len(file_ids)>1:
                            result["warnings"].append("ambiguous-crawlIds")
                except Exception: result["warnings"].append("invalid-crawlIds-file")
            page_names=[n for n in ("pages/pages.jsonl","pages/extraPages.jsonl") if n in names]
            result["pagesFile"]="pages/pages.jsonl" in names
            result["extraPagesFile"]="pages/extraPages.jsonl" in names
            if not result["pagesFile"]: result["errors"].append("missing-pages-jsonl")
            else:
                urls=set()
                try:
                    for page_name in page_names:
                        for raw in zf.read(page_name).decode("utf-8-sig").splitlines():
                            if not raw.strip(): continue
                            row=json.loads(raw); result["pageRecords"]+=1
                            if isinstance(row,dict):
                                u=row.get("url") or row.get("originalUrl") or row.get("original_url")
                                if isinstance(u,str) and u.startswith(("http://","https://")): urls.add(u.split("#",1)[0])
                    result["uniquePages"]=len(urls)
                    if not urls: result["errors"].append("empty-pages-jsonl")
                except Exception as exc: result["errors"].append("invalid-pages-jsonl:"+type(exc).__name__)
            warcs=sorted(n for n in names if re.search(r"(^|/)archive/.*\.warc\.gz$",n))
            result["warcFiles"]=len(warcs)
            if not warcs: result["errors"].append("missing-warc-gzip")
            gzip_ok=True
            responses=[]
            for name in warcs:
                try:
                    records=gzip.decompress(zf.read(name))
                    responses.extend(parse_warc_responses(records))
                except Exception:
                    gzip_ok=False; result["errors"].append("invalid-warc-gzip:"+name)
            result["warcGzipValid"]=gzip_ok and bool(warcs)
            result["httpResponses"]=sum(1 for row in responses if "status" in row)
            for row in responses:
                record_type=row.get("recordType","response")
                result["warcRecordTypes"][record_type]=result["warcRecordTypes"].get(record_type,0)+1
                if record_type=="revisit":
                    result["revisitRecords"]+=1
                    result["revisitReferences"].append({key:row.get(key,"") for key in ("url","refersTo","refersToTarget","refersToDate")})
                if "status" not in row: continue
                code=str(row["status"]);result["httpStatusCounts"][code]=result["httpStatusCounts"].get(code,0)+1
                if row["url"] and row.get("warcDate"):
                    result["responseRecordKeys"].append({"url":row["url"],"date":row["warcDate"]})
                if 200 <= row["status"] < 300 and row["url"] and row.get("sha256"):
                    result["resourceHashes"][row["url"]]=row["sha256"]
                if row["status"]>=400:
                    result["httpErrorResponses"]+=1
                    if row["url"]: result["failedResourceUrls"].append(row["url"])
            if result["httpErrorResponses"]:
                result["warnings"].append("http-error-responses:"+str(result["httpErrorResponses"]))
            if result["uniquePages"] and result["httpResponses"] + result["revisitRecords"] < result["uniquePages"]:
                result["warnings"].append("fewer-http-responses-than-page-records")
            index_names=sorted(n for n in names if n.startswith("indexes/") and n.rsplit("/",1)[-1].lower().endswith((".cdx",".cdxj",".cdx.gz",".cdxj.gz",".idx")))
            result["indexFiles"]=index_names
            index_valid=False
            for index_name in index_names:
                try:
                    raw=zf.read(index_name)
                    if index_name.lower().endswith(".gz"): raw=gzip.decompress(raw)
                    if valid_cdxj(raw):
                        index_valid=True
                        break
                except Exception:
                    continue
            result["indexValid"]=index_valid
            if not index_names: result["warnings"].append("missing-wacz-index")
            elif not index_valid: result["warnings"].append("invalid-or-empty-wacz-index")
    except (OSError,zipfile.BadZipFile) as exc:
        result["errors"].append("invalid-zip:"+type(exc).__name__)
    result["status"]=("healthy-with-warnings" if result["warnings"] else "healthy") if not result["errors"] else "failed"
    return result

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--archives",type=Path,default=ARCHIVES)
    ap.add_argument("--index",type=Path,default=None)
    ap.add_argument("--output",type=Path,default=None)
    args=ap.parse_args()
    index=args.index or args.archives/"index.json"
    output=args.output or args.archives/"quality-report.json"
    if not index.is_file(): raise SystemExit("archives/index.json missing")
    rows=json.loads(index.read_text(encoding="utf-8"))
    if not isinstance(rows,list): raise SystemExit("archives/index.json must be a JSON array")
    results=[]
    for item in rows:
        if not isinstance(item,dict) or not re.fullmatch(r"taniecerotycznygdansk-[0-9]{4}-[0-9]{2}-[0-9]{2}(?:-[A-Za-z0-9-]+)?\.wacz",item.get("name","")):
            raise SystemExit(f"Invalid archive index entry: {item!r}")
        snapshot=inspect(args.archives/item["name"])
        apply_index_crawl_id(snapshot,item)
        results.append(snapshot)
    response_lookup={}
    for snapshot in results:
        for record in snapshot.get("responseRecordKeys",[]):
            key=(record.get("url",""),record.get("date","")[:19])
            response_lookup.setdefault(key,[]).append(snapshot["name"])
    for snapshot in results:
        internal=external=unresolved=0
        external_sources=set()
        unresolved_targets=[]
        for revisit in snapshot.get("revisitReferences",[]):
            key=(revisit.get("refersToTarget") or revisit.get("url",""),revisit.get("refersToDate","")[:19])
            sources=response_lookup.get(key,[])
            if snapshot["name"] in sources:
                internal+=1
            elif sources:
                external+=1
                external_sources.update(name for name in sources if name!=snapshot["name"])
            else:
                unresolved+=1
                unresolved_targets.append({"url":key[0],"date":key[1]})
        snapshot["revisitResolution"]={"internalCount":internal,"externalCount":external,
            "unresolvedCount":unresolved,"externalSources":sorted(external_sources),
            "unresolvedTargets":unresolved_targets}
        if external:
            snapshot["warnings"].append("external-revisit-dependencies:"+str(external))
        if unresolved:
            snapshot["warnings"].append("unresolved-revisit-dependencies:"+str(unresolved))
        if snapshot.get("errors"): snapshot["status"]="failed"
        elif snapshot["warnings"]: snapshot["status"]="healthy-with-warnings"
        else: snapshot["status"]="healthy"

    report={
        "schemaVersion":1,
        "generatedAt":datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z"),
        "snapshotCount":len(results),
        "healthyCount":sum(x.get("status")=="healthy" for x in results),
        "warningCount":sum(x.get("status")=="healthy-with-warnings" for x in results),
        "failedCount":sum(x.get("status")=="failed" for x in results),
        "snapshots":results
    }
    output.parent.mkdir(parents=True,exist_ok=True);output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(f"WACZ quality: healthy={report['healthyCount']}, warnings={report['warningCount']}, failures={report['failedCount']} (total={report['snapshotCount']})")
    if report["failedCount"]: raise SystemExit(2)
if __name__=="__main__": main()
