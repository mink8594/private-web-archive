#!/usr/bin/env python3
"""Audit the recursive same-origin HTML/CSS/JS resource graph in staged captures."""
from __future__ import annotations
import argparse,csv,gzip,json,re
from collections import defaultdict
from html.parser import HTMLParser
from pathlib import Path
from datetime import datetime,timezone
from urllib.parse import urljoin,urlsplit

HOSTS={"taniecerotycznygdansk.pl","www.taniecerotycznygdansk.pl"}
NON_DOCUMENT_SUFFIXES={".jpg",".jpeg",".png",".gif",".webp",".svg",".ico",".css",".js",".xml",".json",".pdf",".woff",".woff2",".ttf",".eot",".mp4",".mp3",".zip",".swf"}
RESOURCE_TAGS={"img","script","iframe","frame","source","embed","video","audio","track","image"}
RESOURCE_LINK_RELS={"stylesheet","icon","shortcut icon","apple-touch-icon","mask-icon","manifest","preload"}
ASSET_LITERAL_RE=re.compile(r"""['"]([^'"]+\.(?:gif|jpe?g|png|webp|svg|ico|css|js|woff2?|ttf)(?:[?#][^'"]*)?)['"]""",re.I)
CSS_URL_RE=re.compile(r"""url\(\s*(['"]?)(.*?)\1\s*\)""",re.I)
CSS_IMPORT_RE=re.compile(r"""@import\s+(?:url\(\s*)?(['"])(.*?)\1\s*\)?""",re.I)

def parse_srcset(value):
    refs=set();index=0
    while index<len(value):
        while index<len(value) and (value[index].isspace() or value[index]==","): index+=1
        if index>=len(value): break
        start=index
        is_data=value[index:index+5].lower()=="data:"
        if is_data:
            while index<len(value) and not value[index].isspace(): index+=1
        else:
            while index<len(value) and not value[index].isspace() and value[index]!=",": index+=1
        candidate=value[start:index].strip()
        if candidate: refs.add(candidate)
        while index<len(value) and value[index]!=",": index+=1
        if index<len(value): index+=1
    return refs

class ResourceParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.refs=set();self.in_script=False;self.in_style=False
    def handle_endtag(self,tag):
        if tag.lower()=="script": self.in_script=False
        if tag.lower()=="style": self.in_style=False
    def handle_data(self,data):
        if self.in_style:
            self.refs.update(x for x in CSS_URL_RE.findall(data) for x in [x[1]] if x[1])
            self.refs.update(x[1] for x in CSS_IMPORT_RE.findall(data) if x[1])
        if self.in_script:
            self.refs.update(ASSET_LITERAL_RE.findall(data))
    def handle_starttag(self,tag,attrs):
        values=dict(attrs);tag=tag.lower()
        if tag=="script": self.in_script=True
        if tag=="style": self.in_style=True
        if tag in RESOURCE_TAGS and values.get("src"): self.refs.add(values["src"])
        if values.get("srcset"):
            self.refs.update(parse_srcset(values["srcset"]))
        if tag=="video" and values.get("poster"): self.refs.add(values["poster"])
        if tag in {"object","embed"} and values.get("data"): self.refs.add(values["data"])
        if tag in {"image","use","feimage"}:
            self.refs.update(value for name,value in attrs if name.lower() in {"href","xlink:href"} and value)
        if tag=="input" and values.get("type","").lower()=="image" and values.get("src"): self.refs.add(values["src"])
        if tag=="meta" and values.get("content"):
            meta_name=(values.get("property") or values.get("name") or "").lower()
            if meta_name in {"og:image","og:image:url","twitter:image","twitter:image:src"}: self.refs.add(values["content"])
        if tag=="link" and values.get("href"):
            rel=set((values.get("rel") or "").lower().split())
            if rel & RESOURCE_LINK_RELS: self.refs.add(values["href"])
        if values.get("background"): self.refs.add(values["background"])
        self.refs.update(x[1] for x in CSS_URL_RE.findall(values.get("style") or "") if x[1])
        for name,value in attrs:
            if name.lower().startswith("on") and value:
                self.refs.update(ASSET_LITERAL_RE.findall(value))

def decode_payload(row,payload_dir):
    body=(payload_dir/f"{row['label']}.body").read_bytes()
    headers=(payload_dir/f"{row['label']}.headers").read_text(encoding="latin-1",errors="replace").lower()
    if "content-encoding: gzip" in headers or body.startswith(b"\x1f\x8b"): body=gzip.decompress(body)
    content_type=row.get("content_type","")
    match=re.search(r"charset\s*=\s*['\"]?([a-z0-9._-]+)",content_type,re.I)
    charset=match.group(1) if match else "cp1250"
    try: return body.decode(charset,"replace")
    except LookupError: return body.decode("utf-8","replace")

def document_kind(row):
    mimetype=(row.get("mimetype") or "").lower()
    content_type=(row.get("content_type") or "").lower()
    if row.get("http_status")!="200": return None
    try:
        suffix=Path(urlsplit(row.get("original","")).path.lower()).suffix
    except (TypeError,ValueError):
        return None
    if mimetype=="text/html" or content_type.startswith("text/html"):
        return "html" if suffix not in NON_DOCUMENT_SUFFIXES else None
    if mimetype=="image/svg+xml" or content_type.startswith("image/svg+xml"): return "svg"
    if mimetype=="text/css" or content_type.startswith("text/css") or suffix==".css": return "css"
    if mimetype in {"application/javascript","text/javascript","application/x-javascript"} or content_type.startswith(("application/javascript","text/javascript","application/x-javascript")) or suffix==".js": return "javascript"
    return None

def extract_references(kind,text):
    if kind in {"html","svg"}:
        parser=ResourceParser();parser.feed(text);return parser.refs
    if kind=="css":
        refs={x[1] for x in CSS_URL_RE.findall(text) if x[1]}
        refs.update(x[1] for x in CSS_IMPORT_RE.findall(text) if x[1])
        return refs
    return set(ASSET_LITERAL_RE.findall(text))

def parse_capture_time(value):
    if not re.fullmatch(r"\d{14}",str(value or "")): return None
    try: return datetime.strptime(value,"%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
    except ValueError: return None

def audit(report_path:Path,payload_dir:Path,max_delta_days:int=90):
    if max_delta_days<0 or max_delta_days>3650: raise ValueError("max_delta_days must be 0..3650")
    with report_path.open(encoding="utf-8",newline="") as stream:
        rows=list(csv.DictReader(stream,delimiter="\t"))
    captures=defaultdict(list)
    for row in rows:
        original=row.get("original","").split("#",1)[0]
        stamp=parse_capture_time(row.get("timestamp",""))
        if original and stamp:
            captures[original].append((stamp,str(row.get("http_status",""))))
    documents=[(row,document_kind(row)) for row in rows]
    documents=[(row,kind) for row,kind in documents if kind]
    missing=[];known_not_found=[];other_errors=[];external=[];invalid=[]
    same_origin_total=0
    for row,kind in documents:
        text=decode_payload(row,payload_dir)
        for ref in sorted(extract_references(kind,text)):
            try:
                absolute=urljoin(row["original"],ref);parsed=urlsplit(absolute)
                if parsed.scheme not in {"http","https"} or not parsed.hostname: continue
                clean=absolute.split("#",1)[0]
            except (TypeError,ValueError):
                invalid.append({"page":row["original"],"resource":str(ref),"sourceType":kind});continue
            if parsed.hostname.lower() in HOSTS:
                same_origin_total+=1
                referring_time=parse_capture_time(row.get("timestamp",""))
                nearby=[]
                if referring_time:
                    nearby=[
                        (abs((stamp-referring_time).total_seconds()),0 if status=="200" else 1,stamp,status)
                        for stamp,status in captures.get(clean,[])
                        if abs((stamp-referring_time).total_seconds())<=max_delta_days*86400
                    ]
                if nearby:
                    delta,_,capture_time,status=min(nearby,key=lambda item:(item[0],item[1],item[2]))
                    if status=="200": continue
                    if status=="404":
                        known_not_found.append({"page":row["original"],"resource":clean,"sourceType":kind,"referringTimestamp":row.get("timestamp",""),"nearestCaptureTimestamp":capture_time.strftime("%Y%m%d%H%M%S"),"deltaSeconds":int(delta)})
                    else:
                        other_errors.append({"page":row["original"],"resource":clean,"statuses":[status],"sourceType":kind})
                else:
                    missing.append({"page":row["original"],"resource":clean,"sourceType":kind,"referringTimestamp":row.get("timestamp",""),"reason":"no-successful-capture-within-time-window"})
            else:
                external.append({"page":row["original"],"resource":clean,"sourceType":kind})
    def unique(items):
        keyed={}
        for item in items:
            key=(item["page"],item["resource"],item.get("sourceType",""),item.get("referringTimestamp",""))
            keyed[key]=item
        return [keyed[k] for k in sorted(keyed)]
    missing_rows=unique(missing);not_found_rows=unique(known_not_found)
    error_rows=unique(other_errors);external_rows=unique(external);invalid_rows=unique(invalid)
    return {
        "schemaVersion":3,
        "htmlPageCount":sum(1 for _,kind in documents if kind=="html"),
        "cssDocumentCount":sum(1 for _,kind in documents if kind=="css"),
        "javascriptDocumentCount":sum(1 for _,kind in documents if kind=="javascript"),
        "resourceDocumentCount":len(documents),
        "capturedUrlCount":len(captures),
        "successfulCaptureUrlCount":sum(1 for x in captures.values() if any(status=="200" for _,status in x)),
        "origin404UrlCount":sum(1 for x in captures.values() if any(status=="404" for _,status in x) and not any(status=="200" for _,status in x)),
        "maxDeltaDays":max_delta_days,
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
    parser.add_argument("--max-delta-days",type=int,default=90)
    args=parser.parse_args()
    result=audit(args.report,args.payload_dir,args.max_delta_days)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(f"Documents: {result['htmlPageCount']} HTML, {result['cssDocumentCount']} CSS, {result['javascriptDocumentCount']} JS; same-origin refs: {result['sameOriginResourceReferenceCount']}; missing: {result['missingReferenceCount']}; known origin 404: {result['knownNotFoundReferenceCount']}; external: {result['externalReferenceCount']}")
    if not result["complete"]:
        for item in result["missingReferences"]: print("MISSING",item["page"],"->",item["resource"])
        for item in result["otherErrorReferences"]: print("ORIGIN ERROR",item["page"],"->",item["resource"],item["statuses"])
        for item in result["invalidReferences"]: print("INVALID",item["page"],"->",item["resource"])
        raise SystemExit(1)

if __name__=="__main__": main()
