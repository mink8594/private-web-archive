#!/usr/bin/env python3
"""Verify the final WACZ contains exactly the audited Browsertrix page set."""
from __future__ import annotations
import argparse
import json
import re
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

HOSTS={"taniecerotycznygdansk.pl","www.taniecerotycznygdansk.pl"}
PAGE_FILES=("pages/pages.jsonl","pages/extraPages.jsonl")

def normalized_site_url(value):
    if not isinstance(value,str):
        raise ValueError("page URL is not a string")
    try:
        parsed=urlsplit(value)
        hostname=parsed.hostname
        port=parsed.port
    except ValueError as exc:
        raise ValueError(f"invalid page URL: {value!r}") from exc
    if (parsed.scheme not in {"http","https"} or hostname not in HOSTS or
        parsed.username or parsed.password or port is not None or
        any(char.isspace() for char in value) or
        parsed.path.count("[")!=parsed.path.count("]") or
        re.search(r"%(?![0-9A-Fa-f]{2})",parsed.path)):
        raise ValueError(f"out-of-scope or invalid page URL: {value!r}")
    return value.split("#",1)[0]

def read_wacz_pages(archive):
    with zipfile.ZipFile(archive) as zf:
        bad=zf.testzip()
        if bad:
            raise ValueError(f"WACZ ZIP CRC failure: {bad}")
        if "datapackage.json" not in zf.namelist():
            raise ValueError("WACZ datapackage.json is missing")
        package=json.loads(zf.read("datapackage.json"))
        if not isinstance(package,dict):
            raise ValueError("WACZ datapackage.json is not an object")
        names=set(zf.namelist())
        if "pages/pages.jsonl" not in names:
            raise ValueError("WACZ pages/pages.jsonl is missing")
        urls=set()
        records=0
        for name in PAGE_FILES:
            if name not in names:
                continue
            for line_number,line in enumerate(zf.read(name).decode("utf-8-sig").splitlines(),1):
                if not line.strip():
                    continue
                try:
                    row=json.loads(line)
                except json.JSONDecodeError as exc:
                    raise ValueError(f"invalid JSON in {name}:{line_number}: {exc}") from exc
                if not isinstance(row,dict):
                    raise ValueError(f"non-object page record in {name}:{line_number}")
                value=row.get("url") or row.get("originalUrl") or row.get("original_url")
                if not value:
                    raise ValueError(f"page record has no URL in {name}:{line_number}")
                urls.add(normalized_site_url(value))
                records+=1
        if not urls:
            raise ValueError("WACZ page index is empty")
        return urls,records

def verify(wacz_path:Path,audit_path:Path):
    report=json.loads(audit_path.read_text(encoding="utf-8"))
    expected=report.get("captured_urls")
    if not isinstance(expected,list) or not expected:
        raise ValueError("page audit has no non-empty captured_urls list")
    expected={normalized_site_url(url) for url in expected}
    actual,record_count=read_wacz_pages(wacz_path)
    missing=sorted(expected-actual)
    extra=sorted(actual-expected)
    if missing or extra:
        raise ValueError(
            f"WACZ page index differs from audited collection; missing={missing[:20]}, extra={extra[:20]}"
        )
    required=set(report.get("missing_required_seeds",[]))
    if required:
        raise ValueError(f"required seed pages were not captured: {sorted(required)}")
    return {"pageCount":len(actual),"pageRecordCount":record_count,"matchedAudit":True}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("wacz",type=Path)
    parser.add_argument("--audit",required=True,type=Path)
    args=parser.parse_args()
    result=verify(args.wacz,args.audit)
    print(json.dumps(result,ensure_ascii=False))

if __name__=="__main__":
    main()
