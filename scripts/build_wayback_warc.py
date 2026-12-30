#!/usr/bin/env python3
"""Build a standalone gzip WARC from strictly verified Wayback raw responses."""
from __future__ import annotations
import argparse, base64, csv, gzip, hashlib, json, re, uuid
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
try:
    from .validate_wayback_payloads import validate
except ImportError:
    try:
        from scripts.validate_wayback_payloads import validate
    except ImportError:
        from validate_wayback_payloads import validate

NAMESPACE = uuid.UUID("e7e6aef1-7f6d-5e8a-8e4a-9bfc4e4b7f4e")

def b32_sha1(data: bytes) -> str:
    return base64.b32encode(hashlib.sha1(data).digest()).decode("ascii").rstrip("=")

def parse_header_dump(path: Path):
    raw = path.read_text(encoding="latin-1", errors="replace")
    blocks = re.split(r"(?m)(?=^HTTP/\d(?:\.\d)?\s)", raw)
    blocks = [x for x in blocks if x.strip()]
    if not blocks:
        raise ValueError(f"No HTTP response headers in {path}")
    final = blocks[-1]
    lines = final.splitlines()
    if not lines or not re.match(r"^HTTP/\d(?:\.\d)?\s+200\b", lines[0]):
        raise ValueError(f"Final Wayback HTTP response is not 200 in {path}")
    headers = {}
    for line in lines[1:]:
        if ":" not in line:
            continue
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
    records = []
    summary = []
    for row in rows:
        label = row["label"]
        body = (payload_dir / f"{label}.body").read_bytes()
        headers = parse_header_dump(payload_dir / f"{label}.headers")
        ts = row["timestamp"]
        capture_dt = datetime.strptime(ts, "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
        warc_date = capture_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
        original = row["original"]
        original_type = headers.get("x-archive-orig-content-type", "text/html")
        if not original_type.lower().startswith("text/html"):
            raise ValueError(f"Unexpected original MIME type for {original}: {original_type}")
        http_headers = [
            ("Content-Type", original_type),
            ("Content-Length", str(len(body))),
        ]
        for source, target in (
            ("x-archive-orig-date", "Date"),
            ("x-archive-orig-last-modified", "Last-Modified"),
            ("x-archive-orig-etag", "ETag"),
        ):
            if headers.get(source):
                http_headers.append((target, headers[source]))
        http_block = (
            "HTTP/1.1 200 OK\r\n" +
            "".join(f"{key}: {value}\r\n" for key, value in http_headers) +
            "\r\n"
        ).encode("latin-1") + body
        record_id = uuid.uuid5(NAMESPACE, ts + "\n" + original + "\n" + row["expected_digest"])
        warc_headers = [
            ("WARC/1.1", None),
            ("WARC-Type", "response"),
            ("WARC-Record-ID", f"<urn:uuid:{record_id}>"),
            ("WARC-Date", warc_date),
            ("WARC-Target-URI", original),
            ("WARC-Payload-Digest", "sha1:" + b32_sha1(body)),
            ("WARC-Block-Digest", "sha1:" + b32_sha1(http_block)),
            ("WARC-Identified-Payload-Type", "text/html"),
            ("Content-Type", "application/http; msgtype=response"),
            ("Content-Length", str(len(http_block))),
        ]
        header_bytes = (warc_headers[0][0] + "\r\n" +
                        "".join(f"{k}: {v}\r\n" for k, v in warc_headers[1:]) +
                        "\r\n").encode("utf-8")
        records.append(header_bytes + http_block + b"\r\n\r\n")
        summary.append({"url": original, "timestamp": ts, "payloadBytes": len(body), "sha1Base32": b32_sha1(body)})
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(gzip.compress(b"".join(records), mtime=0))
    return {"recordCount": len(records), "warcBytes": output.stat().st_size, "records": summary}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--payload-dir", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--summary", required=True, type=Path)
    args = parser.parse_args()
    result = build(args.report, args.payload_dir, args.output)
    args.summary.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"WARC response records: {result['recordCount']}; gzip bytes: {result['warcBytes']}")

if __name__ == "__main__":
    main()
