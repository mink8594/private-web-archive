#!/usr/bin/env python3
"""Audit captured HTML resource references against exact staged response URLs."""
from __future__ import annotations
import argparse,csv,gzip,json,re
from collections import defaultdict
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin,urlsplit

HOSTS={"taniecerotycznygdansk.pl","www.taniecerotycznygdansk.pl"}
NON_DOCUMENT_SUFFIXES={".jpg",".jpeg",".png",".gif",".webp",".svg",".ico",".css",".js",".xml",".json",".pdf",".woff",".woff2",".ttf",".eot",".mp4",".mp3",".zip",".swf"}
RESOURCE_TAGS={"img","script","iframe","frame","source","embed","video","audio"}
RESOURCE_LINK_RELS={"stylesheet","icon","shortcut icon","preload"}
ASSET_LITERAL_RE=re.compile(r"""['"]([^'"]+\.(?:gif|jpe?g|png|webp|svg|css|js)(?:[?#][^'"]*)?)['"]""",re.I)

class ResourceParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.refs=set()
        self.in_script=False
        self.in_style=False
    def handle_endtag(self,tag):
        if tag.lower()=="script": self.in_script=False
        if tag.lower()=="style": self.in_style=False
    def handle_data(self,data):
        if self.in_style:
            self.refs.update(re.findall(r"url\(\s*['\"]?([^)'\" ]+)",data,re.I))
        if self.in_script:
            self.refs.update(ASSET_LITERAL_RE.findall(data))
    def handle_starttag(self,tag,attrs):
        values=dict(attrs);tag=tag.lower()
        if tag=="script": self.in_script=True
        if tag=="style": self.in_style=True
        if tag in RESOURCE_TAGS and values.get("src"): self.refs.add(values["src"])
        if values.get("srcset"):
            self.refs.update(x.strip().split()[0] for x in values["srcset"].split(",") if x.strip())
        if tag=="video" and values.get("poster"): self.refs.add(values["poster"])
        if tag in {"object","embed"} and values.get("data"): self.refs.add(values["data"])
        if tag=="link" and values.get("href"):
            rel=set((values.get("rel") or "").lower().split())
            if rel & RESOURCE_LINK_RELS: self.refs.add(values["href"])
        if values.get("background"): self.refs.add(values["background"])
        self.refs.update(re.findall(r"url\(\s*['\"]?([^)'\"\s]+)",values.get("style") or "",re.I))
        for name,value in attrs:
            if name.lower().startswith("on") and value:
                self.refs.update(ASSET_LITERAL_RE.findall(value))

def read_html(row,payload_dir):
    body=(payload_dir/f"{row['label']}.body").read_bytes()
    headers=(payload_dir/f"{row['label']}.headers").read_text(encoding="latin-1",errors="replace").lower()
    if "content-encoding: gzip" in headers or body.startswith(b"\x1f\x8b"): body=gzip.decompress(body)
    charset="cp1250"
    match=re.search(r"charset\s*=\s*['\"]?([a-z0-9._-]+)",row.get("content_type",""),re.I)
    if match: charset=match.group(1)
    try: return body.decode(charset,"replace")
    except LookupError: return body.decode("utf-8","replace")

def is_html_page(row):
    if row.get("http_status")!="200" or not (row.get("mimetype")=="text/html" or row.get("content_type","").lower().startswith("text/html")):
        return False
    try:
        suffix=Path(urlsplit(row.get("original","")).path.lower()).suffix
    except (TypeError,ValueError):
        return False
    return suffix not in NON_DOCUMENT_SUFFIXES

def audit(report_path:Path,payload_dir:Path):
    with report_path.open(encoding="utf-8",newline="") as stream:
        rows=list(csv.DictReader(stream,delimiter="\t"))
    statuses=defaultdict(set)
    for row in rows:
        original=row.get("original","").split("#",1)[0]
        if original: statuses[original].add(str(row.get("http_status","")))
    pages=[r for r in rows if is_html_page(r)]
    missing=[];known_not_found=[];other_errors=[];external=[];invalid=[]
    same_origin_total=0
    for row in pages:
        parser=ResourceParser();parser.feed(read_html(row,payload_dir))
        for ref in sorted(parser.refs):
            try:
                absolute=urljoin(row["original"],ref);parsed=urlsplit(absolute)
            except (TypeError,ValueError) as exc:
                invalid.append({"page":row.get("original",""),"resource":str(ref),"error":type(exc).__name__})
                continue
            try:
                hostname=parsed.hostname
            except ValueError as exc:
                invalid.append({"page":row.get("original",""),"resource":str(ref),"error":type(exc).__name__})
                continue
            if parsed.scheme not in {"http","https"} or not hostname: continue
            clean=absolute.split("#",1)[0]
            if hostname.lower() in HOSTS:
                same_origin_total+=1
                observed=statuses.get(clean,set())
                if "200" in observed: continue
                if "404" in observed:
                    known_not_found.append({"page":row["original"],"resource":clean})
                elif observed:
                    other_errors.append({"page":row["original"],"resource":clean,"statuses":sorted(observed)})
                else:
                    missing.append({"page":row["original"],"resource":clean})
            else:
                external.append({"page":row["original"],"resource":clean})
    def unique(rows,extra=()):
        keyed={}
        for item in rows:
            key=(item["page"],item["resource"])
            keyed[key]={**item}
        return [keyed[k] for k in sorted(keyed)]
    missing_rows=unique(missing)
    not_found_rows=unique(known_not_found)
    error_rows=unique(other_errors)
    external_rows=unique(external)
    invalid_rows=unique(invalid)
    return {
        "schemaVersion":2,
        "htmlPageCount":len(pages),
        "capturedUrlCount":len(statuses),
        "successfulCaptureUrlCount":sum(1 for x in statuses.values() if "200" in x),
        "origin404UrlCount":sum(1 for x in statuses.values() if "404" in x and "200" not in x),
        "sameOriginResourceReferenceCount":same_origin_total,
        "missingReferenceCount":len(missing_rows),
        "missingReferences":missing_rows,
        "knownNotFoundReferenceCount":len(not_found_rows),
        "knownNotFoundReferences":not_found_rows,
        "otherErrorReferenceCount":len(error_rows),
        "otherErrorReferences":error_rows,
        "externalReferenceCount":len(external_rows),
        "externalReferences":external_rows,
        "invalidReferenceCount":len(invalid_rows),
        "invalidReferences":invalid_rows,
        "complete":not missing_rows and not error_rows and not invalid_rows,
    }

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--report",required=True,type=Path)
    parser.add_argument("--payload-dir",required=True,type=Path)
    parser.add_argument("--output",required=True,type=Path)
    args=parser.parse_args()
    result=audit(args.report,args.payload_dir)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(f"HTML pages: {result['htmlPageCount']}; same-origin refs: {result['sameOriginResourceReferenceCount']}; missing: {result['missingReferenceCount']}; known origin 404: {result['knownNotFoundReferenceCount']}; invalid: {result['invalidReferenceCount']}; external: {result['externalReferenceCount']}")
    if not result["complete"]:
        for item in result["missingReferences"]: print("MISSING",item["page"],"->",item["resource"])
        for item in result["otherErrorReferences"]: print("ORIGIN ERROR",item["page"],"->",item["resource"],item["statuses"])
        for item in result["invalidReferences"]: print("INVALID REFERENCE",item["page"],"->",item["resource"],item["error"])
        raise SystemExit(1)

if __name__=="__main__": main()
