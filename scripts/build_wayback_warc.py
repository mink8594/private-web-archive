#!/usr/bin/env python3
"""Build a gzip WARC and pages index from strictly verified Wayback raw responses."""
from __future__ import annotations
import argparse, csv, json, re, uuid
from datetime import datetime, timezone
from pathlib import Path
from io import BytesIO
from urllib.parse import urlsplit
from warcio.statusandheaders import StatusAndHeaders
from warcio.warcwriter import WARCWriter

try:
    from .validate_wayback_payloads import validate
except ImportError:
    try:
        from scripts.validate_wayback_payloads import validate
    except ImportError:
        from validate_wayback_payloads import validate

NAMESPACE = uuid.UUID("e7e6aef1-7f6d-5e8a-8e4a-9bfc4e4b7f4e")
NON_DOCUMENT_SUFFIXES={".jpg",".jpeg",".png",".gif",".webp",".svg",".ico",".css",".js",".xml",".json",".pdf",".woff",".woff2",".ttf",".eot",".mp4",".mp3",".zip",".swf"}

def is_html_document(url:str,mimetype:str,content_type:str,status:int)->bool:
    if status!=200 or not (mimetype=="text/html" or content_type.lower().startswith("text/html")):
        return False
    return Path(urlsplit(url).path.lower()).suffix not in NON_DOCUMENT_SUFFIXES

def parse_header_dump(path: Path):
    raw = path.read_text(encoding="latin-1", errors="replace")
    blocks = re.split(r"(?m)(?=^HTTP/\d(?:\.\d)?\s)", raw)
    blocks = [x for x in blocks if x.strip()]
    if not blocks:
        raise ValueError(f"No HTTP response headers in {path}")
    lines = blocks[-1].splitlines()
    if not lines or not re.match(r"^HTTP/\d(?:\.\d)?\s+(?:200|404)\b", lines[0]):
        raise ValueError(f"Final Wayback HTTP response is not 200 in {path}")
    headers = {}
    for line in lines[1:]:
        if ":" in line:
            key, value = line.split(":", 1)
            headers[key.strip().lower()] = value.strip()
    if "x-archive-redirect-reason" in headers:
        raise ValueError(f"Wayback substituted a different capture in {path}")
    return headers

def build(report_path: Path, payload_dir: Path, output: Path):
    result = validate(report_path, payload_dir)
    if result["rejectedCount"]:
        raise ValueError("Refusing to build WARC from unverified payloads")
    with report_path.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream, delimiter="\t"))
    output.parent.mkdir(parents=True, exist_ok=True)
    summary, pages = [], []
    with output.open("wb") as stream:
        writer = WARCWriter(stream, gzip=True)
        for row in rows:
            label = row["label"]
            body = (payload_dir / f"{label}.body").read_bytes()
            headers = parse_header_dump(payload_dir / f"{label}.headers")
            ts = row["timestamp"]
            capture_dt = datetime.strptime(ts, "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
            warc_date = capture_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
            original = row["original"]
            original_type = headers.get("x-archive-orig-content-type") or row.get("content_type") or "application/octet-stream"
            http_headers = [("Content-Type", original_type)]
            original_encoding = headers.get("x-archive-orig-content-encoding")
            if not original_encoding and body.startswith(b"\x1f\x8b") and headers.get("content-encoding", "").lower() == "gzip":
                original_encoding = "gzip"
            if original_encoding:
                http_headers.append(("Content-Encoding", original_encoding))
            http_headers.append(("Content-Length", str(len(body))))
            for source, target in (
                ("x-archive-orig-date", "Date"),
                ("x-archive-orig-last-modified", "Last-Modified"),
                ("x-archive-orig-etag", "ETag"),
            ):
                if headers.get(source):
                    http_headers.append((target, headers[source]))
            record_id = uuid.uuid5(NAMESPACE, ts + "\n" + original + "\n" + row["expected_digest"])
            origin_status = int(row.get("http_status") or 200)
            origin_status_header = headers.get("x-archive-orig-status", "")
            reason_match = re.match(r"^\d{3}\s+(.+)$", origin_status_header)
            reason = reason_match.group(1).strip() if reason_match else ({200: "OK", 404: "Not Found"}.get(origin_status, "Unknown"))
            record = writer.create_warc_record(
                original,
                "response",
                payload=BytesIO(body),
                http_headers=StatusAndHeaders(f"{origin_status} {reason}", http_headers, protocol="HTTP/1.1"),
                warc_headers_dict={
                    "WARC-Date": warc_date,
                    "WARC-Record-ID": f"<urn:uuid:{record_id}>",
                },
            )
            writer.write_record(record)
            summary.append({
                "url": original,
                "timestamp": ts,
                "payloadBytes": len(body),
                "mimetype": row.get("mimetype"),
                "cdxDigest": row["expected_digest"],
                "httpStatus": origin_status,
            })
            if is_html_document(original,row.get("mimetype",""),original_type,origin_status):
                pages.append({"url": original, "ts": warc_date})
    return {"recordCount": len(summary), "warcBytes": output.stat().st_size, "records": summary, "pages": pages}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--payload-dir", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--summary", required=True, type=Path)
    parser.add_argument("--pages-output", required=True, type=Path)
    args = parser.parse_args()
    result = build(args.report, args.payload_dir, args.output)
    args.summary.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    args.pages_output.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in result["pages"]),
        encoding="utf-8",
    )
    print(f"WARC response records: {result['recordCount']}; gzip bytes: {result['warcBytes']}; pages: {len(result['pages'])}")

if __name__ == "__main__":
    main()
