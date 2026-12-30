#!/usr/bin/env python3
"""Choose exact-CDX archived resources nearest to each page's capture time."""
from __future__ import annotations
import argparse,csv,json,re
from datetime import datetime,timezone
from pathlib import Path
from urllib.parse import urlsplit

HOSTS={"taniecerotycznygdansk.pl","www.taniecerotycznygdansk.pl"}

def parse_stamp(value):
    if not re.fullmatch(r"\d{14}",str(value)): return None
    try: return datetime.strptime(value,"%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
    except ValueError: return None

def select(cdx_path:Path,coverage_path:Path,pages_report:Path,max_delta_days:int=90):
    if max_delta_days<0 or max_delta_days>365: raise ValueError("max_delta_days must be 0..365")
    cdx=json.loads(cdx_path.read_text(encoding="utf-8"))
    if not isinstance(cdx,dict) or cdx.get("ok") is not True or not isinstance(cdx.get("records"),list):
        raise ValueError("CDX source is not a successful full-index report")
    coverage=json.loads(coverage_path.read_text(encoding="utf-8"))
    missing=coverage.get("missingReferences")
    if not isinstance(missing,list): raise ValueError("Coverage report has no missingReferences list")
    with pages_report.open(encoding="utf-8",newline="") as stream:
        page_rows=list(csv.DictReader(stream,delimiter="\t"))
    page_times={row["original"]:parse_stamp(row["timestamp"]) for row in page_rows}
    grouped={}
    unresolved=[]
    for ref in missing:
        url=ref.get("resource");page=ref.get("page")
        if not isinstance(url,str) or not isinstance(page,str): continue
        grouped.setdefault(url,set()).add(page)
    output=[]
    max_delta=max_delta_days*86400
    for url,pages in sorted(grouped.items()):
        try:
            parsed=urlsplit(url)
            port=parsed.port
        except (TypeError,ValueError):
            unresolved.append({"url":url,"reason":"invalid-url"});continue
        if parsed.scheme not in {"http","https"} or parsed.hostname not in HOSTS or parsed.username or parsed.password or port:
            unresolved.append({"url":url,"reason":"out-of-scope-url"});continue
        page_dates=[page_times[p] for p in pages if page_times.get(p)]
        if not page_dates:
            unresolved.append({"url":url,"reason":"missing-referring-page-time"});continue
        candidates=[]
        for row in cdx["records"]:
            if row.get("original")!=url or row.get("statuscode") not in {"200","404"}:
                continue
            if row.get("mimetype")=="warc/revisit": continue
            ts=row.get("timestamp","");stamp=parse_stamp(ts);digest=row.get("digest","")
            if not stamp or not re.fullmatch(r"[A-Z2-7]{32}",str(digest)): continue
            delta=min(abs((stamp-p).total_seconds()) for p in page_dates)
            if delta<=max_delta:
                candidates.append((delta,0 if row["statuscode"]=="200" else 1,ts,row))
        if not candidates:
            unresolved.append({"url":url,"reason":"no-cdx-capture-within-window","referringPages":sorted(pages)});continue
        _,_,_,best=min(candidates,key=lambda x:(x[0],x[1],x[2]))
        output.append({
            "label":f"resource-{len(output):03d}",
            "timestamp":best["timestamp"],
            "original":url,
            "expected_digest":best["digest"],
            "http_status":best["statuscode"],
            "mimetype":best.get("mimetype","application/octet-stream"),
            "nearestDeltaSeconds":int(min(abs((parse_stamp(best["timestamp"])-p).total_seconds()) for p in page_dates)),
            "referringPages":sorted(pages),
        })
    return {
        "schemaVersion":1,
        "maxDeltaDays":max_delta_days,
        "missingUrlCount":len(grouped),
        "selectedResourceCount":len(output),
        "unresolvedCount":len(unresolved),
        "resources":output,
        "unresolved":unresolved,
    }

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--cdx",required=True,type=Path)
    parser.add_argument("--coverage",required=True,type=Path)
    parser.add_argument("--pages-report",required=True,type=Path)
    parser.add_argument("--max-delta-days",type=int,default=90)
    parser.add_argument("--output",required=True,type=Path)
    parser.add_argument("--summary",required=True,type=Path)
    args=parser.parse_args()
    if args.max_delta_days<0 or args.max_delta_days>365: raise SystemExit("--max-delta-days must be 0..365")
    result=select(args.cdx,args.coverage,args.pages_report,args.max_delta_days)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    fields=["label","timestamp","original","expected_digest","http_status","mimetype","nearestDeltaSeconds","referringPages"]
    with args.output.open("w",encoding="utf-8",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=fields,delimiter="\t")
        writer.writeheader()
        for row in result["resources"]:
            writer.writerow({**row,"referringPages":";".join(row["referringPages"])})
    args.summary.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(f"Resources selected: {result['selectedResourceCount']}; unresolved: {result['unresolvedCount']}; max date delta: {args.max_delta_days} days")

if __name__=="__main__":main()
