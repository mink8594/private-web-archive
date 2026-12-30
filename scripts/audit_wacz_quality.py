#!/usr/bin/env python3
"""Read-only integrity audit for every indexed standalone WACZ archive."""
import argparse, gzip, json, re, zipfile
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
        head_end=payload.find(b"\\r\\n\\r\\n",start)
        if head_end<0: break
        header=payload[start:head_end].decode("latin-1","replace")
        fields={}
        for line in header.split("\\r\\n")[1:]:
            if ":" in line:
                k,v=line.split(":",1);fields[k.strip().lower()]=v.strip()
        try: length=int(fields.get("content-length","0"))
        except ValueError: break
        body_start=head_end+4;body_end=body_start+length
        if body_end>len(payload): break
        if fields.get("warc-type","").lower()=="response":
            body=payload[body_start:body_end]
            http_end=body.find(b"\\r\\n\\r\\n")
            http_head=body[:http_end if http_end>=0 else len(body)].decode("latin-1","replace")
            first=http_head.split("\\r\\n",1)[0]
            match=re.match(r"HTTP/\\d(?:\\.\\d)?\\s+(\\d{3})",first)
            if match:
                status=int(match.group(1))
                ctype=""
                for line in http_head.split("\\r\\n")[1:]:
                    if line.lower().startswith("content-type:"):
                        ctype=line.split(":",1)[1].strip().lower();break
                found.append({"url":fields.get("warc-target-uri",""),"status":status,"contentType":ctype})
        pos=body_end
    return found

def inspect(path):
    result={"name":path.name,"exists":path.is_file(),"zipValid":False,"crcValid":False,
            "packageValid":False,"pagesFile":False,"pageRecords":0,"uniquePages":0,
            "warcFiles":0,"warcGzipValid":False,"httpResponses":0,"httpErrorResponses":0,"httpStatusCounts":{},"failedResourceUrls":[],"cdxjFiles":0,"errors":[],"warnings":[]}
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
                    package=json.loads(zf.read("datapackage.json"))
                    result["packageValid"]=isinstance(package,dict)
                    if not result["packageValid"]: result["errors"].append("invalid-datapackage")
                except Exception: result["errors"].append("invalid-datapackage")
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
            result["httpResponses"]=len(responses)
            for row in responses:
                code=str(row["status"]);result["httpStatusCounts"][code]=result["httpStatusCounts"].get(code,0)+1
                if row["status"]>=400:
                    result["httpErrorResponses"]+=1
                    if row["url"]: result["failedResourceUrls"].append(row["url"])
            if result["httpErrorResponses"]:
                result["warnings"].append("http-error-responses:"+str(result["httpErrorResponses"]))
            result["cdxjFiles"]=sum(1 for n in names if n.endswith(".cdxj"))
            if not result["cdxjFiles"]: result["warnings"].append("missing-cdxj")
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
    results=[inspect(args.archives/x["name"]) for x in rows if isinstance(x,dict) and re.fullmatch(r"taniecerotycznygdansk-[0-9]{4}-[0-9]{2}-[0-9]{2}(?:-[A-Za-z0-9-]+)?\.wacz",x.get("name",""))]
    report={
        "schemaVersion":1,
        "generatedAt":datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z"),
        "snapshotCount":len(results),
        "healthyCount":sum(x.get("status","").startswith("healthy") for x in results),
        "warningCount":sum(x.get("status")=="healthy-with-warnings" for x in results),
        "failedCount":sum(x.get("status")=="failed" for x in results),
        "snapshots":results
    }
    output.parent.mkdir(parents=True,exist_ok=True);output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(f"WACZ quality: {report['healthyCount']}/{report['snapshotCount']} healthy; failures={report['failedCount']}")
    if report["failedCount"]: raise SystemExit(2)
if __name__=="__main__": main()
