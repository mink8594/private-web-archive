#!/usr/bin/env python3
"""Choose exact-CDX archived resources nearest to each referring page capture."""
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
    page_times={}
    for row in page_rows:
        stamp=parse_stamp(row.get("timestamp",""))
        if stamp:
            page_times.setdefault(row.get("original",""),[]).append(stamp)
    grouped={}
    unresolved=[]
    for ref in missing:
        url=ref.get("resource");page=ref.get("page")
        if not isinstance(url,str) or not isinstance(page,str): continue
        stamp=parse_stamp(ref.get("referringTimestamp",""))
        if stamp is None:
            candidates=page_times.get(page,[])
            stamp=candidates[0] if len(candidates)==1 else None
        grouped.setdefault(url,{}).setdefault(page,set()).add(stamp)
    max_delta=max_delta_days*86400
    chosen={}
    for url,referring_page_times in sorted(grouped.items()):
        referring_pages=set(referring_page_times)
        try:
            parsed=urlsplit(url)
            port=parsed.port
            hostname=parsed.hostname
        except (TypeError,ValueError):
            unresolved.append({"url":url,"reason":"invalid-url"});continue
        if parsed.scheme not in {"http","https"} or hostname not in HOSTS or parsed.username or parsed.password or port:
            unresolved.append({"url":url,"reason":"out-of-scope-url"});continue
        candidates=[]
        for row in cdx["records"]:
            if row.get("original")!=url or row.get("statuscode") not in {"200","404"}:
                continue
            if row.get("mimetype")=="warc/revisit": continue
            stamp=parse_stamp(row.get("timestamp",""));digest=row.get("digest","")
            if not stamp or not re.fullmatch(r"[A-Z2-7]{32}",str(digest)): continue
            candidates.append((stamp,row))
        if not candidates:
            unresolved.append({"url":url,"reason":"no-cdx-captures","referringPages":sorted(referring_pages)});continue
        for page in sorted(referring_pages):
          page_stamps=referring_page_times[page]
          valid_page_stamps={stamp for stamp in page_stamps if stamp is not None}
          if not valid_page_stamps:
            unresolved.append({"url":url,"reason":"missing-referring-page-time","page":page});continue
          for page_time in sorted(valid_page_stamps):
            eligible=[]
            for stamp,row in candidates:
                delta=abs((stamp-page_time).total_seconds())
                if delta<=max_delta:
                    eligible.append((delta,0 if row["statuscode"]=="200" else 1,stamp,row))
            if not eligible:
                unresolved.append({"url":url,"reason":"no-cdx-capture-within-window","referringPage":page,"referringTimestamp":page_time.strftime("%Y%m%d%H%M%S")});continue
            delta,_,stamp,best=min(eligible,key=lambda x:(x[0],x[1],x[2]))
            key=(url,best["timestamp"],best["digest"],best["statuscode"])
            if key not in chosen:
                chosen[key]={
                    "timestamp":best["timestamp"],"original":url,
                    "expected_digest":best["digest"],"http_status":best["statuscode"],
                    "mimetype":best.get("mimetype","application/octet-stream"),
                    "nearestDeltaSeconds":int(delta),"referringPages":set(),
                    "referringTimestamps":set(),
                }
            chosen[key]["referringPages"].add(page)
            chosen[key]["referringTimestamps"].add(page_time.strftime("%Y%m%d%H%M%S"))
            chosen[key]["nearestDeltaSeconds"]=min(chosen[key]["nearestDeltaSeconds"],int(delta))
    output=[]
    for index,row in enumerate(sorted(chosen.values(),key=lambda x:(x["original"],x["timestamp"],x["expected_digest"]))):
        output.append({
            **row,
            "label":f"resource-{index:03d}",
            "referringPages":sorted(row["referringPages"]),
            "referringTimestamps":sorted(row["referringTimestamps"]),
        })
    return {
        "schemaVersion":2,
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
    fields=["label","timestamp","original","expected_digest","http_status","mimetype","nearestDeltaSeconds","referringPages","referringTimestamps"]
    with args.output.open("w",encoding="utf-8",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=fields,delimiter="\t")
        writer.writeheader()
        for row in result["resources"]:
            writer.writerow({**row,"referringPages":";".join(row["referringPages"]),"referringTimestamps":";".join(row["referringTimestamps"])})
    args.summary.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(f"Resources selected: {result['selectedResourceCount']}; unresolved page/resource pairs: {result['unresolvedCount']}; max date delta: {args.max_delta_days} days")

if __name__=="__main__":main()
