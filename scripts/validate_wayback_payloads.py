#!/usr/bin/env python3
"""Strictly verify Wayback raw payloads against CDX identity and Memento time."""
from __future__ import annotations
import argparse, base64, csv, hashlib, json, re
from datetime import datetime, timezone
from pathlib import Path
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit

ALLOWED_HOSTS={"taniecerotycznygdansk.pl","www.taniecerotycznygdansk.pl"}
DIGEST_RE=re.compile(r"^[A-Z2-7]{32}$")
LABEL_RE=re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,100}$")
TIMESTAMP_RE=re.compile(r"^\d{14}$")
def is_extension_case_alias(target_path:str,capture_path:str)->bool:
    if target_path==capture_path:
        return True
    target_match=re.search(r"(\\.[A-Za-z0-9]+)$",target_path)
    capture_match=re.search(r"(\\.[A-Za-z0-9]+)$",capture_path)
    if not target_match or not capture_match:
        return False
    return (
        target_path[:-len(target_match.group(1))]==capture_path[:-len(capture_match.group(1))]
        and target_match.group(1).lower()==capture_match.group(1).lower()
    )


def validate(report_path: Path, payload_dir: Path):
    with report_path.open(encoding="utf-8", newline="") as stream:
        rows=list(csv.DictReader(stream,delimiter="\t"))
    results=[]
    seen_labels=set()
    for row in rows:
        errors=[]
        label=row.get("label","")
        safe_label=bool(LABEL_RE.fullmatch(label)) and ".." not in label
        if not safe_label:
            errors.append("invalid-payload-label")
        if safe_label and label in seen_labels:
            errors.append("duplicate-payload-label")
        if safe_label:
            seen_labels.add(label)
        original=row.get("original","")
        capture_original=row.get("capture_original") or original
        try:
            parsed=urlsplit(original)
            capture_parsed=urlsplit(capture_original)
            if parsed.scheme not in {"http","https"} or parsed.hostname not in ALLOWED_HOSTS or parsed.username or parsed.password or parsed.port:
                errors.append("out-of-scope-original-url")
            if capture_parsed.scheme not in {"http","https"} or capture_parsed.hostname not in ALLOWED_HOSTS or capture_parsed.username or capture_parsed.password or capture_parsed.port:
                errors.append("out-of-scope-capture-original-url")
            target_host=(parsed.hostname or "").removeprefix("www.")
            capture_host=(capture_parsed.hostname or "").removeprefix("www.")
            if (target_host!=capture_host or not is_extension_case_alias(parsed.path,capture_parsed.path)
                or parsed.query!=capture_parsed.query or parsed.fragment!=capture_parsed.fragment):
                errors.append("capture-original-not-domain-or-extension-alias")
        except (TypeError,ValueError):
            errors.append("invalid-original-url")
        timestamp=row.get("timestamp","")
        if not TIMESTAMP_RE.fullmatch(timestamp):
            errors.append("invalid-cdx-timestamp")
        else:
            try: datetime.strptime(timestamp,"%Y%m%d%H%M%S")
            except ValueError: errors.append("invalid-cdx-timestamp")
        expected_digest=row.get("expected_digest","")
        if not DIGEST_RE.fullmatch(expected_digest):
            errors.append("invalid-cdx-digest")
        status=str(row.get("http_status",""))
        if status not in {"200","404"}:
            errors.append("unsupported-origin-http-status")
        if not row.get("content_type","").strip():
            errors.append("missing-content-type")
        body=b""
        headers=""
        if safe_label:
            body_path=payload_dir/f"{label}.body"
            headers_path=payload_dir/f"{label}.headers"
            if not body_path.is_file() or body_path.stat().st_size==0:
                errors.append("missing-or-empty-payload")
            else:
                body=body_path.read_bytes()
            if headers_path.is_file():
                headers=headers_path.read_text(encoding="latin-1",errors="replace")
                lower=headers.lower()
                if "x-archive-redirect-reason:" in lower:
                    errors.append("wayback-fallback-redirect")
                origin_status=re.search(r"(?im)^x-archive-orig-status:\s*(\d{3})",headers)
                transport_status=re.search(r"(?im)^HTTP/\d(?:\.\d)?\s+(\d{3})\b",headers)
                transport_code=transport_status.group(1) if transport_status else ""
                if transport_code not in {"200","404"}:
                    errors.append("invalid-wayback-transport-status")
                if origin_status and origin_status.group(1)!=status:
                    errors.append("origin-status-mismatch")
                if transport_code=="404" and status!="404":
                    errors.append("transport-origin-status-mismatch")
                if transport_code=="200" and status=="404" and not origin_status:
                    errors.append("missing-origin-status")
                if status=="200" and transport_code!="200":
                    errors.append("transport-origin-status-mismatch")
                if status=="404" and transport_code=="404" and origin_status and origin_status.group(1)!="404":
                    errors.append("transport-origin-status-mismatch")
                memento_header=re.search(r"(?im)^memento-datetime:\s*(.*?)\s*$",headers)
                if not memento_header:
                    errors.append("missing-memento-header")
                else:
                    try:
                        header_dt=parsedate_to_datetime(memento_header.group(1))
                        if header_dt.tzinfo is None: header_dt=header_dt.replace(tzinfo=timezone.utc)
                        if header_dt.astimezone(timezone.utc).strftime("%Y%m%d%H%M%S")!=timestamp:
                            errors.append("header-memento-timestamp-mismatch")
                    except (TypeError,ValueError,OverflowError):
                        errors.append("invalid-header-memento-datetime")
                origin_type=re.search(r"(?im)^x-archive-orig-content-type:\s*(.*?)\s*$",headers)
                if origin_type and row.get("content_type","").split(";",1)[0].strip().lower()!=origin_type.group(1).split(";",1)[0].strip().lower():
                    errors.append("origin-content-type-mismatch")
            else:
                errors.append("missing-response-headers")
        if body:
            digest=base64.b32encode(hashlib.sha1(body).digest()).decode("ascii").rstrip("=")
            if digest!=expected_digest:
                errors.append("cdx-digest-mismatch")
            sha256=hashlib.sha256(body).hexdigest()
            if row.get("sha256") and sha256!=row.get("sha256"):
                errors.append("sha256-mismatch")
            if row.get("bytes") and str(len(body))!=str(row.get("bytes")):
                errors.append("payload-length-mismatch")
        try:
            actual=parsedate_to_datetime(row.get("memento_datetime",""))
            if actual.tzinfo is None: actual=actual.replace(tzinfo=timezone.utc)
            actual_stamp=actual.astimezone(timezone.utc).strftime("%Y%m%d%H%M%S")
            if actual_stamp!=timestamp: errors.append("memento-timestamp-mismatch")
        except (TypeError,ValueError,OverflowError):
            errors.append("invalid-memento-datetime")
        results.append({
            "label":label,"timestamp":timestamp,"original":original,
            "expectedDigest":expected_digest,"actualBytes":len(body),
            "errors":sorted(set(errors)),"verified":not errors,
        })
    return {
        "schemaVersion":1,
        "verifiedCount":sum(1 for x in results if x["verified"]),
        "rejectedCount":sum(1 for x in results if not x["verified"]),
        "payloadCount":len(results),
        "payloads":results,
    }

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--report",required=True,type=Path)
    parser.add_argument("--payload-dir",required=True,type=Path)
    parser.add_argument("--output",required=True,type=Path)
    args=parser.parse_args()
    result=validate(args.report,args.payload_dir)
    args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(f"Verified: {result['verifiedCount']}/{result['payloadCount']}; rejected: {result['rejectedCount']}")
    if result["rejectedCount"]:
        for item in result["payloads"]:
            if item["errors"]: print(f"{item['label']}: {', '.join(item['errors'])}")
        raise SystemExit(1)

if __name__=="__main__":
    main()
