#!/usr/bin/env python3
"""Build a conservative, read-only staging manifest from a Wayback CDX export.

This tool does not manufacture WARC/WACZ files. It records what CDX proves,
compares URL coverage with the current catalogue, and marks acquisition blocked
unless actual WARC payloads have been supplied and independently validated.
"""
from __future__ import annotations
import argparse
import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

HOSTS = {"taniecerotycznygdansk.pl", "www.taniecerotycznygdansk.pl"}
DEFAULT_DAYS = [
    "20180215", "20191225", "20220123", "20240304",
    "20260124", "20260207",
]

def valid_record(row):
    if not isinstance(row, dict):
        return False
    ts, original = row.get("timestamp"), row.get("original")
    if not isinstance(ts, str) or not re.fullmatch(r"\d{14}", ts):
        return False
    try:
        datetime.strptime(ts, "%Y%m%d%H%M%S")
        parsed = urlsplit(original)
    except (TypeError, ValueError):
        return False
    return parsed.scheme in {"http", "https"} and parsed.hostname in HOSTS

def load_catalog(path):
    if not path or not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    snapshots = data.get("snapshots", []) if isinstance(data, dict) else []
    if not isinstance(snapshots, list):
        raise ValueError("Catalogue snapshots must be a list")
    result = {}
    for snap in snapshots:
        if not isinstance(snap, dict):
            continue
        name = snap.get("name")
        pages = snap.get("pages", [])
        if not isinstance(name, str) or not isinstance(pages, list):
            continue
        result[name] = set(x for x in pages if isinstance(x, str))
    return result

def build(source, days, catalog_path=None):
    data = json.loads(Path(source).read_text(encoding="utf-8"))
    if isinstance(data, list):
        if not data or not isinstance(data[0], list) or not all(isinstance(x, str) for x in data[0]):
            raise ValueError("Raw CDX JSON must begin with a field-name array")
        fields = data[0]
        rows = [dict(zip(fields, row)) for row in data[1:] if isinstance(row, list)]
        source_meta = {
            "name": "Internet Archive Wayback CDX",
            "retrievedAtUtc": None,
            "recordCount": len(rows),
            "htmlRecordCount": sum(1 for x in rows if x.get("mimetype") == "text/html"),
            "query": {"format": "raw-cdx-json"},
        }
    elif isinstance(data, dict):
        if data.get("ok") is not True:
            raise ValueError("CDX source report is not marked ok=true")
        rows = data.get("records")
        if not isinstance(rows, list):
            raise ValueError("CDX source report has no records array")
        source_meta = {
            "name": data.get("source"),
            "retrievedAtUtc": data.get("retrievedAtUtc"),
            "recordCount": data.get("recordCount"),
            "htmlRecordCount": data.get("htmlRecordCount"),
            "query": data.get("query"),
        }
    else:
        raise ValueError("CDX source must be a report object or raw JSON array")
    invalid = [i for i, row in enumerate(rows) if not valid_record(row)]
    if invalid:
        raise ValueError(f"CDX contains {len(invalid)} invalid/out-of-scope records")
    catalog = load_catalog(Path(catalog_path) if catalog_path else None)
    existing_urls = set().union(*catalog.values()) if catalog else set()
    candidates = []
    for day in days:
        if not isinstance(day, str) or not re.fullmatch(r"\d{8}", day):
            raise ValueError(f"Invalid candidate day: {day}")
        try:
            datetime.strptime(day, "%Y%m%d")
        except ValueError as exc:
            raise ValueError(f"Invalid candidate calendar date: {day}") from exc
        group = [r for r in rows if r["timestamp"].startswith(day)]
        if not group:
            continue
        html = [r for r in group if r.get("mimetype") == "text/html"]
        successful_html = [r for r in html if str(r.get("statuscode")) == "200"]
        urls = sorted({r["original"].split("#", 1)[0] for r in successful_html})
        stamps = sorted(r["timestamp"] for r in successful_html)
        overlap = sorted(set(urls) & existing_urls)
        candidates.append({
            "date": f"{day[:4]}-{day[4:6]}-{day[6:8]}",
            "dayKey": day,
            "recordCount": len(group),
            "htmlRecordCount": len(html),
            "successfulHtmlRecordCount": len(successful_html),
            "uniqueSuccessfulHtmlUrlCount": len(urls),
            "successfulHtmlUrls": urls,
            "firstHtmlCapture": stamps[0] if stamps else None,
            "lastHtmlCapture": stamps[-1] if stamps else None,
            "captureSpanSeconds": (
                int((datetime.strptime(stamps[-1], "%Y%m%d%H%M%S") -
                     datetime.strptime(stamps[0], "%Y%m%d%H%M%S")).total_seconds())
                if len(stamps) > 1 else 0 if stamps else None
            ),
            "mimetypes": dict(sorted(Counter(r.get("mimetype", "") for r in group).items())),
            "httpStatusCounts": dict(sorted(Counter(str(r.get("statuscode", "")) for r in group).items())),
            "distinctUrlDigestPairs": len({
                (r["original"], r.get("digest")) for r in successful_html
            }),
            "overlapWithCurrentArchiveUrls": len(overlap),
            "overlapUrls": overlap,
            "records": group,
            "atomicSnapshot": False,
            "acquisitionStatus": "blocked-payload-not-retrieved",
            "waczBuilt": False,
            "revisitResolution": "not-started-no-warc-payloads",
            "replayTest": "not-run",
        })
    return {
        "schemaVersion": 1,
        "generatedAtUtc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "source": source_meta,
        "methodology": {
            "grouping": "same UTC calendar day; captures may be hours apart and are not atomic crawls",
            "successDefinition": "CDX metadata only; HTTP 200 HTML URL candidates, not proof of replay completeness",
            "payloadRequirement": "actual WARC response payloads plus resolved revisit dependencies",
            "publication": "staging only; no main archive/index/catalog mutation",
        },
        "candidateCount": len(candidates),
        "candidates": candidates,
    }

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cdx", required=True, type=Path)
    parser.add_argument("--catalog", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--days", nargs="*", default=DEFAULT_DAYS)
    args = parser.parse_args()
    result = build(args.cdx, args.days, args.catalog)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Candidates: {result['candidateCount']}; CDX records: {result['source']['recordCount']}")
    print("WACZ built: 0 (payload retrieval and replay validation are separate mandatory gates)")

if __name__ == "__main__":
    main()
