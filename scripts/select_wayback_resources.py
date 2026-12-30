#!/usr/bin/env python3
"""Choose nearest verifiable Wayback resources, including scheme aliases and revisits."""
from __future__ import annotations
import argparse,csv,json,re
from datetime import datetime,timezone
from pathlib import Path
from urllib.parse import urlsplit,urlunsplit

HOSTS={"taniecerotycznygdansk.pl","www.taniecerotycznygdansk.pl"}
ALLOWED_STATUSES={"200","404"}

def parse_stamp(value):
    if not re.fullmatch(r"\d{14}",str(value)): return None
    try: return datetime.strptime(value,"%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
    except ValueError: return None

def url_variants(url):
    parsed=urlsplit(url)
    other_scheme="http" if parsed.scheme=="https" else "https"
    host=parsed.hostname or ""
    other_host=host[4:] if host.startswith("www.") else "www."+host
    path_variants=[(parsed.path,0)]
    suffix=re.search(r"(\.[A-Za-z0-9]+)$",parsed.path)
    if suffix:
        ext=suffix.group(1)
        alternate=ext.upper() if ext==ext.lower() else ext.lower()
        if alternate!=ext:
            path_variants.append((parsed.path[:-len(ext)]+alternate,4))
    variants=[]
    for host_value,host_penalty in ((host,0),(other_host,2)):
        for scheme_value,scheme_penalty in ((parsed.scheme,0),(other_scheme,1)):
            for path_value,path_penalty in path_variants:
                candidate=urlunsplit((scheme_value,host_value,path_value,parsed.query,parsed.fragment))
                if candidate not in {item[0] for item in variants}:
                    variants.append((candidate,host_penalty+scheme_penalty+path_penalty))
    return variants

def select(cdx_path:Path,coverage_path:Path,pages_report:Path,max_delta_days:int=90):
    if max_delta_days<0 or max_delta_days>3650:
        raise ValueError("max_delta_days must be 0..3650")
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
        if stamp: page_times.setdefault(row.get("original",""),[]).append(stamp)

    records_by_url={}
    payload_by_digest={}
    payload_by_url_digest={}
    for row in cdx["records"]:
        original=row.get("original","")
        records_by_url.setdefault(original,[]).append(row)
        digest=row.get("digest","")
        if (parse_stamp(row.get("timestamp","")) and row.get("statuscode") in ALLOWED_STATUSES
            and row.get("mimetype")!="warc/revisit"
            and re.fullmatch(r"[A-Z2-7]{32}",str(digest))):
            payload_by_digest.setdefault(digest,[]).append(row)
            payload_by_url_digest.setdefault((original,digest),[]).append(row)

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
        revisit_without_payload=False
        for capture_original,scheme_penalty in url_variants(url):
            for source_row in records_by_url.get(capture_original,[]):
                status=source_row.get("statuscode","")
                digest=source_row.get("digest","")
                stamp=parse_stamp(source_row.get("timestamp",""))
                if not stamp or not re.fullmatch(r"[A-Z2-7]{32}",str(digest)):
                    continue
                is_revisit=source_row.get("mimetype")=="warc/revisit"
                if is_revisit:
                    payload_sources=(payload_by_url_digest.get((capture_original,digest))
                                     or payload_by_digest.get(digest,[]))
                    if not payload_sources:
                        revisit_without_payload=True
                        continue
                    # The revisit carries the payload digest; use metadata from a
                    # verified full response with the same digest for its status/type.
                    payload_source=min(
                        payload_sources,
                        key=lambda row: abs((parse_stamp(row["timestamp"])-stamp).total_seconds())
                    )
                    status=payload_source.get("statuscode","")
                    mimetype=payload_source.get("mimetype","application/octet-stream")
                else:
                    mimetype=source_row.get("mimetype","application/octet-stream")
                if status not in ALLOWED_STATUSES:
                    continue
                candidates.append({
                    "timestamp":source_row["timestamp"],
                    "captureOriginal":capture_original,
                    "expected_digest":digest,
                    "http_status":status,
                    "mimetype":mimetype,
                    "schemePenalty":scheme_penalty,
                    "revisit":is_revisit,
                })

        if not candidates:
            reason="unresolved-revisit-payload" if revisit_without_payload else "no-cdx-captures"
            unresolved.append({"url":url,"reason":reason,"referringPages":sorted(referring_pages)});continue

        for page in sorted(referring_pages):
            page_stamps=referring_page_times[page]
            valid_page_stamps={stamp for stamp in page_stamps if stamp is not None}
            if not valid_page_stamps:
                unresolved.append({"url":url,"reason":"missing-referring-page-time","page":page});continue
            for page_time in sorted(valid_page_stamps):
                eligible=[]
                for candidate in candidates:
                    stamp=parse_stamp(candidate["timestamp"])
                    delta=abs((stamp-page_time).total_seconds())
                    if delta<=max_delta:
                        status_priority=0 if candidate["http_status"]=="200" else 1
                        eligible.append((
                            delta,candidate["schemePenalty"],status_priority,
                            1 if candidate["revisit"] else 0,stamp,candidate
                        ))
                if not eligible:
                    unresolved.append({
                        "url":url,"reason":"no-cdx-capture-within-window",
                        "referringPage":page,
                        "referringTimestamp":page_time.strftime("%Y%m%d%H%M%S"),
                    });continue
                delta,_,_,_,stamp,best=min(eligible,key=lambda item:item[:5])
                key=(url,best["timestamp"],best["expected_digest"],best["http_status"])
                if key not in chosen:
                    target_parts=urlsplit(url)
                    capture_parts=urlsplit(best["captureOriginal"])
                    if best["revisit"]:
                        capture_method="revisit"
                    else:
                        alias_kinds=[]
                        if target_parts.scheme!=capture_parts.scheme:
                            alias_kinds.append("scheme")
                        if target_parts.hostname!=capture_parts.hostname:
                            alias_kinds.append("host")
                        if target_parts.path!=capture_parts.path:
                            alias_kinds.append("extension-case")
                        capture_method="+".join(alias_kinds)+"-alias" if alias_kinds else "exact"
                    chosen[key]={
                        "timestamp":best["timestamp"],
                        "original":url,
                        "capture_original":best["captureOriginal"],
                        "expected_digest":best["expected_digest"],
                        "http_status":best["http_status"],
                        "mimetype":best["mimetype"],
                        "captureMethod":capture_method,
                        "nearestDeltaSeconds":int(delta),
                        "referringPages":set(),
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
        "schemaVersion":3,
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
    if args.max_delta_days<0 or args.max_delta_days>3650:
        raise SystemExit("--max-delta-days must be 0..3650")
    result=select(args.cdx,args.coverage,args.pages_report,args.max_delta_days)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    fields=["label","timestamp","original","capture_original","expected_digest","http_status","mimetype","captureMethod","nearestDeltaSeconds","referringPages","referringTimestamps"]
    with args.output.open("w",encoding="utf-8",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=fields,delimiter="\t")
        writer.writeheader()
        for row in result["resources"]:
            writer.writerow({**row,"referringPages":";".join(row["referringPages"]),"referringTimestamps":";".join(row["referringTimestamps"])})
    args.summary.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(f"Resources selected: {result['selectedResourceCount']}; unresolved page/resource pairs: {result['unresolvedCount']}; max date delta: {args.max_delta_days} days")

if __name__=="__main__":main()
