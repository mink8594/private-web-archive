#!/usr/bin/env python3
"""Select exact-day successful HTML captures from a full Wayback CDX export."""
from __future__ import annotations
import argparse,csv,json,re
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

HOSTS={"taniecerotycznygdansk.pl","www.taniecerotycznygdansk.pl"}
NON_DOCUMENT_SUFFIXES={".jpg",".jpeg",".png",".gif",".webp",".svg",".ico",".css",".js",".xml",".json",".pdf",".woff",".woff2",".ttf",".eot",".mp4",".mp3",".zip",".swf"}

def select(cdx_path:Path,day:str):
    if not re.fullmatch(r"\d{8}",day): raise ValueError("day must be YYYYMMDD")
    datetime.strptime(day,"%Y%m%d")
    data=json.loads(cdx_path.read_text(encoding="utf-8"))
    if not isinstance(data,dict) or data.get("ok") is not True or not isinstance(data.get("records"),list):
        raise ValueError("CDX source is not a successful full-index report")
    chosen={}
    for row in data["records"]:
        ts=row.get("timestamp","");url=row.get("original","")
        if not ts.startswith(day) or row.get("statuscode")!="200" or row.get("mimetype")!="text/html":
            continue
        if Path(urlsplit(url).path.lower()).suffix in NON_DOCUMENT_SUFFIXES:
            continue
        try:
            parsed=urlsplit(url)
            port=parsed.port
            datetime.strptime(ts,"%Y%m%d%H%M%S")
        except (TypeError,ValueError):
            continue
        if parsed.scheme not in {"http","https"} or parsed.hostname not in HOSTS or parsed.username or parsed.password or port:
            continue
        if not re.fullmatch(r"\d{14}",ts) or not re.fullmatch(r"[A-Z2-7]{32}",row.get("digest","")):
            continue
        key=(url,ts)
        chosen[key]={
            "timestamp":ts,"original":url,"expected_digest":row["digest"],
            "http_status":"200","mimetype":"text/html",
        }
    rows=sorted(chosen.values(),key=lambda x:(x["timestamp"],x["original"]))
    for index,row in enumerate(rows): row["label"]=f"page-{index:02d}"
    return rows

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--cdx",required=True,type=Path)
    parser.add_argument("--day",required=True)
    parser.add_argument("--output",required=True,type=Path)
    parser.add_argument("--summary",required=True,type=Path)
    args=parser.parse_args()
    rows=select(args.cdx,args.day)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    fields=["label","timestamp","original","expected_digest","http_status","mimetype"]
    with args.output.open("w",encoding="utf-8",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=fields,delimiter="\t")
        writer.writeheader();writer.writerows(rows)
    summary={"schemaVersion":1,"day":args.day,"pageCount":len(rows),"firstTimestamp":rows[0]["timestamp"] if rows else None,"lastTimestamp":rows[-1]["timestamp"] if rows else None,"pages":rows}
    args.summary.write_text(json.dumps(summary,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(f"Selected {len(rows)} exact-day HTML captures for {args.day}")
    if not rows: raise SystemExit("No successful HTML captures found for requested day")

if __name__=="__main__":main()
