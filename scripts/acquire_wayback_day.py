#!/usr/bin/env python3
"""Acquire and verify one historical Wayback day without crawling the source site."""
from __future__ import annotations
import argparse,base64,csv,hashlib,json,time,urllib.error,urllib.request
from concurrent.futures import ThreadPoolExecutor,as_completed
from datetime import datetime,timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

import sys
SCRIPT_DIR=Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0,str(SCRIPT_DIR))
from select_wayback_day import select as select_pages
from select_wayback_resources import select as select_resources
from validate_wayback_payloads import validate
from audit_wayback_resource_coverage import audit

FIELDS=["label","timestamp","original","capture_original","expected_digest","http_status","content_type","bytes","sha256","memento_datetime","result","mimetype","transportStatus","originStatus","retrievalError","recoveryAttempts"]
USER_AGENT="KopiaStronyResearch/1.0 (read-only exact Wayback capture acquisition)"

def capture_url(timestamp:str,original:str)->str:
    return "https://web.archive.org/web/"+timestamp+"id_/"+original

def header_dump(status:int,reason:str,headers)->str:
    lines=[f"HTTP/1.1 {status} {reason or ''}".rstrip()]
    lines.extend(f"{name}: {value}" for name,value in headers.items())
    return "\r\n".join(lines)+"\r\n\r\n"

def response_metadata(response):
    headers=response.headers
    memento=headers.get("Memento-Datetime","")
    origin_status=headers.get("X-Archive-Orig-Status","")
    transport_status=getattr(response,"status",getattr(response,"code",0))
    origin_code=origin_status.split()[0] if origin_status else ("200" if transport_status==200 else str(transport_status))
    content_type=headers.get("X-Archive-Orig-Content-Type") or headers.get("Content-Type","")
    return memento,origin_code,content_type

def capture_urls(timestamp:str,original:str)->list[str]:
    """Return bounded exact-capture endpoint variants; CDX validation remains authoritative."""
    suffix="/web/"+timestamp
    return [
        "https://web.archive.org"+suffix+"id_/"+original,
        "http://web.archive.org"+suffix+"id_/"+original,
        "https://web.archive.org"+suffix+"if_/"+original,
        "http://web.archive.org"+suffix+"if_/"+original,
    ]

def acquire_one(row,root:Path,delay:float,timeout:int,retries:int):
    label=row["label"]
    urls=capture_urls(row["timestamp"],row.get("capture_original") or row["original"])
    if delay: time.sleep(delay)
    body=b"";headers="";memento="";origin_code="";content_type="";transport=0
    last_error="No Wayback endpoint returned a response"
    for url_index,url in enumerate(urls):
        endpoint_error=None
        endpoint_retries=retries if url_index==0 else 0
        for attempt in range(endpoint_retries+1):
            request=urllib.request.Request(url,headers={"User-Agent":USER_AGENT,"Accept-Encoding":"identity"})
            try:
                with urllib.request.urlopen(request,timeout=timeout) as response:
                    body=response.read()
                    headers=header_dump(response.status,response.reason,response.headers)
                    memento,origin_code,content_type=response_metadata(response)
                    transport=response.status
                    endpoint_error=None
                    last_error=None
                    break
            except urllib.error.HTTPError as exc:
                candidate_body=exc.read()
                candidate_headers=header_dump(exc.code,exc.reason,exc.headers)
                candidate_memento,candidate_origin,candidate_type=response_metadata(exc)
                candidate_transport=exc.code
                # Preserve a legitimate CDX 404 only if its archived response is exact.
                if (exc.code==404 and str(row.get("http_status"))=="404"
                        and candidate_origin=="404" and candidate_body):
                    body,headers,memento,origin_code,content_type,transport=(
                        candidate_body,candidate_headers,candidate_memento,
                        candidate_origin,candidate_type,candidate_transport)
                    endpoint_error=None;last_error=None
                    break
                endpoint_error=f"HTTP {exc.code}"
                last_error=endpoint_error
                if exc.code in {429,503} and attempt<retries:
                    time.sleep(min(30,5*(attempt+1)));continue
                break
            except (urllib.error.URLError,TimeoutError,OSError) as exc:
                endpoint_error=str(exc)
                last_error=endpoint_error
                if attempt<retries:
                    time.sleep(min(30,5*(attempt+1)));continue
                break
        # A successful HTTP response is validated below against CDX. Do not
        # switch endpoints after receiving one: mismatches are evidence, not
        # transient transport failures. Alternate endpoints are for access errors.
        if transport and (body or headers) and endpoint_error is None:
            break
        # Do not multiply rate-limit traffic across aliases.
        if endpoint_error and endpoint_error.startswith("HTTP ") and endpoint_error not in {"HTTP 404"}:
            break
        # A transport failure or Wayback front-door 404 may be an endpoint-specific
        # failure; try the next bounded scheme/modifier variant.
        if url_index==len(urls)-1:
            break
    body_path=root/f"{label}.body";headers_path=root/f"{label}.headers"
    body_path.write_bytes(body);headers_path.write_text(headers,encoding="latin-1")
    digest=base64.b32encode(hashlib.sha1(body).digest()).decode("ascii").rstrip("=") if body else ""
    result="ok"
    transport_ok=(transport==200 or (transport==404 and row["http_status"]=="404"))
    if not transport_ok or not body or not memento or not content_type or origin_code!=row["http_status"]:
        result="rejected"
    if digest!=row["expected_digest"]: result="rejected"
    try:
        actual=parsedate_to_datetime(memento)
        if actual.tzinfo is None: actual=actual.replace(tzinfo=timezone.utc)
        if actual.astimezone(timezone.utc).strftime("%Y%m%d%H%M%S")!=row["timestamp"]: result="rejected"
    except (TypeError,ValueError,OverflowError):
        result="rejected"
    return {
        "label":label,"timestamp":row["timestamp"],"original":row["original"],
        "capture_original":row.get("capture_original") or row["original"],
        "expected_digest":row["expected_digest"],"http_status":row["http_status"],
        "content_type":content_type,"bytes":str(len(body)),
        "sha256":hashlib.sha256(body).hexdigest() if body else "",
        "memento_datetime":memento,"result":result,"mimetype":row.get("mimetype",""),
        "transportStatus":transport,"originStatus":origin_code,"retrievalError":last_error,
    }

def acquire_with_recovery(row,root:Path,delay:float,timeout:int,retries:int,recovery_attempts:int=4):
    """Retry transient transport failures without retrying deterministic CDX mismatches."""
    result=acquire_one(row,root,delay,timeout,retries)
    recovered=0
    while recovered<recovery_attempts and result.get("result")=="rejected":
        # HTTP 4xx responses (except rate limiting) and CDX digest/status
        # mismatches are deterministic; retry only transport/rate-limit failures.
        error=str(result.get("retrievalError") or "")
        transient=(
            result.get("transportStatus") in {0,429,503}
            or error.startswith(("timed out","Temporary failure","Connection reset",
                                 "Connection refused","Remote end closed","<urlopen error"))
        )
        if not transient:
            break
        time.sleep(min(60,10*(2**recovered)))
        result=acquire_one(row,root,0,timeout,max(0,retries-1))
        recovered+=1
    result["recoveryAttempts"]=recovered
    return result

def write_report(path:Path,rows):
    with path.open("w",encoding="utf-8",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=FIELDS,delimiter="\t")
        writer.writeheader()
        for row in rows: writer.writerow({key:row.get(key,"") for key in FIELDS})

def run(cdx_path:Path,day:str,output_dir:Path,max_delta_days:int=90,delay:float=1.5,timeout:int=90,retries:int=2,max_resources:int=100):
    if max_resources<0: raise ValueError("max_resources must be non-negative")
    output_dir.mkdir(parents=True,exist_ok=True)
    cdx=json.loads(cdx_path.read_text(encoding="utf-8"))
    pages=select_pages(cdx_path,day)
    page_rows=[]
    for row in pages:
        page_rows.append(acquire_with_recovery(row,output_dir,delay,timeout,retries))
    report=output_dir/"report.tsv"
    write_report(report,page_rows)
    page_validation=validate(report,output_dir)
    page_coverage=audit(report,output_dir,max_delta_days)
    (output_dir/"page-resource-coverage.json").write_text(json.dumps(page_coverage,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    (output_dir/"page-validation.json").write_text(json.dumps(page_validation,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")

    all_resource_rows=[]
    acquired_keys=set()
    selection_rounds=[]
    final_validation=page_validation
    final_coverage=page_coverage
    current_coverage_path=output_dir/"page-resource-coverage.json"
    max_rounds=8

    for round_index in range(max_rounds):
        selection=select_resources(cdx_path,current_coverage_path,report,max_delta_days)
        batch=[]
        for item in selection["resources"]:
            identity=(item["timestamp"],item["original"],item["expected_digest"],item["http_status"])
            if identity in acquired_keys:
                continue
            if len(all_resource_rows)+len(batch)>=max_resources:
                selection["unresolved"].append({"url":item["original"],"reason":"resource-cap-exceeded","referringPages":item.get("referringPages",[])})
                continue
            row=dict(item)
            row["label"]=f"resource-{len(all_resource_rows)+len(batch):03d}"
            batch.append(row)
            acquired_keys.add(identity)

        round_unresolved=list(selection.get("unresolved",[]))
        selection_rounds.append({
            "round":round_index+1,
            "candidateCount":len(selection.get("resources",[])),
            "newResourceCount":len(batch),
            "unresolvedCount":len(round_unresolved),
        })
        if not batch:
            break

        # Fetch a small, staggered batch concurrently and persist each completed
        # response immediately. One worker made large historical days exceed the
        # GitHub Actions step timeout even when most captures were healthy.
        # Keep concurrency deliberately low and stagger request starts to avoid
        # burst traffic against Wayback while still overlapping slow responses.
        workers=3
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures={
                pool.submit(
                    acquire_with_recovery,row,output_dir,
                    delay*(1+(index%workers)),timeout,retries
                ):row for index,row in enumerate(batch)
            }
            for future in as_completed(futures):
                acquired_row=future.result()
                all_resource_rows.append(acquired_row)
                write_report(report,page_rows+all_resource_rows)
        all_resource_rows.sort(key=lambda row:row["label"])
        write_report(report,page_rows+all_resource_rows)
        final_validation=validate(report,output_dir)
        final_coverage=audit(report,output_dir,max_delta_days)
        current_coverage_path=output_dir/"resource-coverage-current.json"
        current_coverage_path.write_text(json.dumps(final_coverage,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        # A rejected payload must not prevent acquisition of newly discovered
        # dependencies in later rounds. Its failure remains visible in the
        # strict validation report and makes the candidate non-buildable.

    all_rows=page_rows+all_resource_rows
    write_report(report,all_rows)
    final_validation=validate(report,output_dir)
    final_coverage=audit(report,output_dir,max_delta_days)
    (output_dir/"strict-validation.json").write_text(json.dumps(final_validation,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    (output_dir/"resource-coverage.json").write_text(json.dumps(final_coverage,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")

    # Re-evaluate unresolved references against the final coverage report.
    # Do not carry stale issues forward from earlier rounds: a CSS/JS dependency
    # may become resolvable after its referring resource has been acquired.
    final_selection=select_resources(
        cdx_path,output_dir/"resource-coverage.json",report,max_delta_days
    )
    unresolved=list(final_selection.get("unresolved",[]))
    selected_final=final_selection.get("resources",[])
    for item in selected_final:
        identity=(item["timestamp"],item["original"],item["expected_digest"],item["http_status"])
        if identity not in acquired_keys:
            reason="resource-cap-exceeded" if len(all_resource_rows)>=max_resources else "acquisition-round-limit"
            unresolved.append({
                "url":item["original"],"reason":reason,
                "referringPages":item.get("referringPages",[]),
            })
    for payload in final_validation.get("payloads",[]):
        if not payload.get("verified",False):
            unresolved.append({
                "url":payload.get("original",""),
                "reason":"acquisition-failed",
                "timestamp":payload.get("timestamp"),
                "errors":payload.get("errors",[]),
            })
    # Stable de-duplication keeps the summary deterministic.
    unresolved_by_key={}
    for item in unresolved:
        unresolved_by_key[json.dumps(item,sort_keys=True,ensure_ascii=False)]=item
    unresolved=list(unresolved_by_key.values())
    selection_summary={
        "schemaVersion":3,
        "maxDeltaDays":max_delta_days,
        "roundCount":len(selection_rounds),
        "rounds":selection_rounds,
        "selectedResourceCount":len(all_resource_rows),
        "unresolvedCount":len(unresolved),
        "resources":all_resource_rows,
        "unresolved":unresolved,
    }
    buildable=(
        len(pages)>0
        and page_validation["verifiedCount"]==len(pages)
        and final_validation["rejectedCount"]==0
        and final_validation["verifiedCount"]==len(all_rows)
    )
    complete=(
        buildable
        and not unresolved
        and final_coverage["complete"]
    )
    summary={
        "schemaVersion":2,"day":day,"complete":complete,"buildable":buildable,
        "pageCount":len(pages),"selectedResourceCount":len(all_resource_rows),
        "resourceAcquisitionRounds":sum(1 for item in selection_rounds if item["newResourceCount"]>0),
        "unresolvedResourceCount":len(unresolved),
        "verifiedPayloadCount":final_validation["verifiedCount"],
        "rejectedPayloadCount":final_validation["rejectedCount"],
        "sameOriginResourceReferenceCount":final_coverage["sameOriginResourceReferenceCount"],
        "missingReferenceCount":final_coverage["missingReferenceCount"],
        "knownNotFoundReferenceCount":final_coverage["knownNotFoundReferenceCount"],
        "externalReferenceCount":final_coverage["externalReferenceCount"],
        "pageTimeRange":{"first":pages[0]["timestamp"],"last":pages[-1]["timestamp"]} if pages else {"first":None,"last":None},
        "resourceSelection":selection_summary,
        "recoveryAttemptCount":sum(int(x.get("recoveryAttempts",0)) for x in all_rows),
        "retrievalErrors":[{"label":x["label"],"error":x["retrievalError"]} for x in all_rows if x.get("retrievalError")],
    }
    (output_dir/"acquisition-summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in summary.items() if k not in {"resourceSelection","retrievalErrors"}},ensure_ascii=False))
    return summary

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--cdx",required=True,type=Path)
    parser.add_argument("--day",required=True)
    parser.add_argument("--output-dir",required=True,type=Path)
    parser.add_argument("--max-delta-days",type=int,default=90)
    parser.add_argument("--delay",type=float,default=1.5)
    parser.add_argument("--timeout",type=int,default=90)
    parser.add_argument("--retries",type=int,default=2)
    parser.add_argument("--max-resources",type=int,default=100)
    parser.add_argument("--github-output",type=Path)
    args=parser.parse_args()
    if args.delay<0 or args.timeout<1 or args.retries<0: raise SystemExit("Invalid acquisition pacing or retry parameters")
    result=run(args.cdx,args.day,args.output_dir,args.max_delta_days,args.delay,args.timeout,args.retries,args.max_resources)
    if args.github_output:
        with args.github_output.open("a",encoding="utf-8") as stream:
            stream.write("complete="+str(result["complete"]).lower()+"\n")
            stream.write("buildable="+str(result["buildable"]).lower()+"\n")
    if not result["complete"]:
        print("Candidate remains partial; raw verified payloads and coverage diagnostics were retained for review.")

if __name__=="__main__":main()
