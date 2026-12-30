#!/usr/bin/env python3
"""Check that same-origin assets referenced by captured HTML exist in the staged payload set."""
from __future__ import annotations
import argparse, csv, gzip, json, re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit

HOSTS={"taniecerotycznygdansk.pl","www.taniecerotycznygdansk.pl"}
RESOURCE_TAGS={"img","script","iframe","frame","source","embed","video","audio"}
RESOURCE_LINK_RELS={"stylesheet","icon","shortcut icon","preload"}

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
            self.refs.update(re.findall(r"url\(\s*['\"]?([^)'\"]+)",data,re.I))
        if self.in_script:
            self.refs.update(re.findall(r"""['"]([^'"]+\.(?:gif|jpe?g|png|webp|svg|css|js)(?:[?#][^'"]*)?)['"]""",data,re.I))
    def handle_starttag(self,tag,attrs):
        values=dict(attrs)
        tag=tag.lower()
        if tag=="script": self.in_script=True
        if tag=="style": self.in_style=True
        if tag in RESOURCE_TAGS and values.get("src"):
            self.refs.add(values["src"])
        if values.get("srcset"):
            self.refs.update(x.strip().split()[0] for x in values["srcset"].split(",") if x.strip())
        if tag=="video" and values.get("poster"):
            self.refs.add(values["poster"])
        if tag in {"object","embed"} and values.get("data"):
            self.refs.add(values["data"])
        if tag=="link" and values.get("href"):
            rel=set((values.get("rel") or "").lower().split())
            if rel & RESOURCE_LINK_RELS:
                self.refs.add(values["href"])
        if values.get("background"):
            self.refs.add(values["background"])
        style=values.get("style") or ""
        self.refs.update(re.findall(r"url\(\s*['\"]?([^)'\"\s]+)",style,re.I))
        for name,value in attrs:
            if name.lower().startswith("on") and value:
                self.refs.update(re.findall(r"""['"]([^'"]+\.(?:gif|jpe?g|png|webp|svg|css|js)(?:[?#][^'"]*)?)['"]""",value,re.I))

def read_html(row,payload_dir):
    body=(payload_dir/f"{row['label']}.body").read_bytes()
    headers=(payload_dir/f"{row['label']}.headers").read_text(encoding="latin-1",errors="replace").lower()
    if "content-encoding: gzip" in headers or body.startswith(b"\x1f\x8b"):
        body=gzip.decompress(body)
    charset="cp1250"
    content_type=row.get("content_type","")
    match=re.search(r"charset\s*=\s*['\"]?([a-z0-9._-]+)",content_type,re.I)
    if match: charset=match.group(1)
    try: return body.decode(charset,"replace")
    except LookupError: return body.decode("utf-8","replace")

def audit(report_path:Path,payload_dir:Path):
    with report_path.open(encoding="utf-8",newline="") as stream:
        rows=list(csv.DictReader(stream,delimiter="\t"))
    captured={r.get("original","").split("#",1)[0] for r in rows if r.get("original")}
    pages=[r for r in rows if r.get("http_status")=="200" and (r.get("mimetype")=="text/html" or r.get("content_type","").lower().startswith("text/html"))]
    missing=[]
    external=[]
    same_origin_total=0
    for row in pages:
        parser=ResourceParser()
        parser.feed(read_html(row,payload_dir))
        for ref in sorted(parser.refs):
            absolute=urljoin(row["original"],ref)
            parsed=urlsplit(absolute)
            if parsed.scheme not in {"http","https"} or not parsed.hostname:
                continue
            clean=absolute.split("#",1)[0]
            if parsed.hostname.lower() in HOSTS:
                same_origin_total+=1
                if clean not in captured:
                    missing.append({"page":row["original"],"resource":clean})
            else:
                external.append({"page":row["original"],"resource":clean})
    unique_missing={(x["page"],x["resource"]) for x in missing}
    missing_rows=[{"page":p,"resource":u} for p,u in sorted(unique_missing)]
    unique_external={(x["page"],x["resource"]) for x in external}
    external_rows=[{"page":p,"resource":u} for p,u in sorted(unique_external)]
    return {
        "schemaVersion":1,
        "htmlPageCount":len(pages),
        "capturedUrlCount":len(captured),
        "sameOriginResourceReferenceCount":same_origin_total,
        "missingReferenceCount":len(missing_rows),
        "missingReferences":missing_rows,
        "externalReferenceCount":len(external_rows),
        "externalReferences":external_rows,
        "complete":not missing_rows,
    }

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--report",required=True,type=Path)
    parser.add_argument("--payload-dir",required=True,type=Path)
    parser.add_argument("--output",required=True,type=Path)
    args=parser.parse_args()
    result=audit(args.report,args.payload_dir)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(f"HTML pages: {result['htmlPageCount']}; internal resource refs: {result['sameOriginResourceReferenceCount']}; missing: {result['missingReferenceCount']}")
    if not result["complete"]:
        for item in result["missingReferences"]:
            print("MISSING",item["page"],"->",item["resource"])
        raise SystemExit(1)

if __name__=="__main__":
    main()
