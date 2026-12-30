#!/usr/bin/env python3
"""Build a browser-facing catalogue from each standalone WACZ, daily audit and integrity report.

The refresh workflow also runs this against all historical archives, not just the latest crawl.\nThe catalogue never invents missing capture times or per-snapshot page lists.
"""
import json
import re
import zipfile
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

ROOT=Path(__file__).resolve().parents[1]
ARCHIVES=ROOT/"archives"
INDEX=ARCHIVES/"index.json"
AUDITS=ARCHIVES/"audits"

def parse_time(value):
    if not isinstance(value,str) or not value.strip():
        return None
    raw=value.strip().replace("Z","+00:00")
    try:
        dt=datetime.fromisoformat(raw)
        if dt.tzinfo is None:
            dt=dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z")
    except ValueError:
        return None

def page_rows(zf):
    names=set(zf.namelist())
    for name in ("pages/pages.jsonl","pages/extraPages.jsonl"):
        if name not in names:
            continue
        try:
            content=zf.read(name).decode("utf-8-sig")
        except Exception:
            continue
        for line in content.splitlines():
            try:
                row=json.loads(line)
            except Exception:
                continue
            if isinstance(row,dict):
                yield row

def main():
    if not INDEX.is_file():
        raise SystemExit("archives/index.json missing")
    items=json.loads(INDEX.read_text(encoding="utf-8"))
    audits={}
    for path in AUDITS.glob("page-audit-*.json"):
        try:
            audits[path.stem.removeprefix("page-audit-")]=json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            pass
    quality_path=ARCHIVES/"quality-report.json"
    quality={}
    if quality_path.is_file():
        try: quality={x.get("name"):x for x in json.loads(quality_path.read_text(encoding="utf-8")).get("snapshots",[])}
        except Exception: quality={}
    snapshots=[]
    for item in items:
        name=item.get("name","")
        if not re.fullmatch(r"taniecerotycznygdansk-[0-9]{4}-[0-9]{2}-[0-9]{2}(?:-[a-zA-Z0-9-]+)?[.]wacz",name):
            continue
        path=ARCHIVES/name
        urls=set()
        page_text_hashes={}
        times=[]
        metadata=False
        if path.is_file():
            try:
                with zipfile.ZipFile(path) as zf:
                    rows=list(page_rows(zf))
                for row in rows:
                    url=row.get("url") or row.get("originalUrl") or row.get("original_url")
                    if not isinstance(url,str):
                        continue
                    parsed=urlparse(url)
                    if parsed.scheme not in ("http","https") or parsed.hostname!="taniecerotycznygdansk.pl":
                        continue
                    clean_url=url.split("#",1)[0]
                    urls.add(clean_url)
                    page_text=row.get("text")
                    if isinstance(page_text,str) and page_text.strip():
                        page_text_hashes[clean_url]=hashlib.sha256(page_text.encode("utf-8")).hexdigest()
                    stamp=parse_time(row.get("ts") or row.get("timestamp") or row.get("date"))
                    if stamp:
                        times.append(stamp)
                metadata=bool(urls)
            except (OSError,zipfile.BadZipFile):
                pass
        audit=audits.get(item.get("date",""),{})
        quality_item=quality.get(name,{})
        manifest_path=ARCHIVES/"replay-manifests"/(name+".json")
        replay_source="./archives/"+manifest_path.relative_to(ARCHIVES).as_posix() if manifest_path.is_file() else "./archives/"+name
        replay_dependencies=[]
        if manifest_path.is_file():
            try:
                replay_dependencies=[x.get("name") for x in json.loads(manifest_path.read_text(encoding="utf-8")).get("resources",[]) if x.get("name")!=name]
            except Exception:
                replay_source="./archives/"+name
        own_resource_hashes=quality_item.get("resourceHashes",{})
        effective_resource_hashes={}
        for dependency_name in replay_dependencies:
            dependency_quality=quality.get(dependency_name,{})
            effective_resource_hashes.update(dependency_quality.get("resourceHashes",{}))
        # The primary WACZ wins on URL collisions, matching replay package order.
        effective_resource_hashes.update(own_resource_hashes)
        if not metadata and isinstance(audit.get("captured_urls"),list):
            urls.update(audit["captured_urls"])
        snapshots.append({
            "name":name,
            "date":item.get("date"),
            "size":int(item.get("size") or (path.stat().st_size if path.exists() else 0)),
            "capturedAt":min(times) if times else item.get("capturedAt"),
            "captureEndedAt":max(times) if times else None,
            "pageCount":len(urls) if metadata else None,
            "pages":sorted(urls),
            "pageTextHashes":page_text_hashes,
            "resourceHashes":effective_resource_hashes,
            "ownResourceHashes":own_resource_hashes,
            "replaySource":replay_source,
            "replayDependencies":replay_dependencies,
            "metadataAvailable":metadata,
            "qualityStatus":quality_item.get("status"),
            "qualityErrors":quality_item.get("errors",[]),
            "qualityWarnings":quality_item.get("warnings",[]),
            "qualityChecks":{k:quality_item.get(k) for k in ("zipValid","crcValid","packageValid","crawlId","crawlIds","declaredDependencies","pagesFile","extraPagesFile","warcFiles","warcGzipValid","httpResponses","httpErrorResponses","httpStatusCounts","failedResourceUrls","warcRecordTypes","revisitRecords","revisitReferences","responseRecordKeys","revisitResolution","indexFiles","indexValid") if k in quality_item},
            "pageHistoryScope":"snapshot" if metadata else "day",
            "auditComplete":audit.get("complete") if audit.get("audit_available") else None,
            "auditScope":"day" if audit else None,
            "auditCapturedCount":audit.get("captured_count"),
            "auditDiscoveredCount":audit.get("discovered_count"),
            "auditMissingCount":audit.get("retryable_missing_count"),
            "auditSkippedCount":audit.get("skipped_count")
        })
    snapshots.sort(key=lambda x:(x.get("date") or "",x.get("capturedAt") or "",x["name"]),reverse=True)
    output={
        "schemaVersion":1,
        "generatedAt":datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z"),
        "snapshotCount":len(snapshots),
        "snapshots":snapshots
    }
    target=ARCHIVES/"catalog.json"
    target.write_text(json.dumps(output,ensure_ascii=False,separators=(",",":"))+chr(10),encoding="utf-8")
    print(f"Catalogue: {len(snapshots)} snapshots; timestamps={sum(bool(x['capturedAt']) for x in snapshots)}; page metadata={sum(x['metadataAvailable'] for x in snapshots)}")
if __name__=="__main__":
    main()
