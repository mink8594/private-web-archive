#!/usr/bin/env python3
"""Strictly verify Wayback raw payloads against CDX identity and Memento time."""
from __future__ import annotations
import argparse, base64, csv, hashlib, json, re
from datetime import datetime, timezone
from pathlib import Path
from email.utils import parsedate_to_datetime

def validate(report_path: Path, payload_dir: Path):
    with report_path.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream, delimiter="\t"))
    results = []
    for row in rows:
        errors = []
        label = row.get("label", "")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,100}", label) or ".." in label:
            errors.append("invalid-payload-label")
        body_path = payload_dir / f"{label}.body"
        headers_path = payload_dir / f"{label}.headers"
        status = str(row.get("http_status", ""))
        if status not in {"200", "404"}:
            errors.append("unsupported-origin-http-status")
        if not row.get("content_type", "").strip():
            errors.append("missing-content-type")
        if not body_path.is_file() or body_path.stat().st_size == 0:
            errors.append("missing-or-empty-payload")
            body = b""
        else:
            body = body_path.read_bytes()
        if body:
            digest = base64.b32encode(hashlib.sha1(body).digest()).decode("ascii").rstrip("=")
            if digest != row.get("expected_digest"):
                errors.append("cdx-digest-mismatch")
            sha256 = hashlib.sha256(body).hexdigest()
            if row.get("sha256") and sha256 != row.get("sha256"):
                errors.append("sha256-mismatch")
            if row.get("bytes") and str(len(body)) != str(row.get("bytes")):
                errors.append("payload-length-mismatch")
        try:
            actual = parsedate_to_datetime(row.get("memento_datetime", ""))
            if actual.tzinfo is None:
                actual = actual.replace(tzinfo=timezone.utc)
            actual_stamp = actual.astimezone(timezone.utc).strftime("%Y%m%d%H%M%S")
            if actual_stamp != row.get("timestamp"):
                errors.append("memento-timestamp-mismatch")
        except (TypeError, ValueError, OverflowError):
            errors.append("invalid-memento-datetime")
        if headers_path.is_file():
            headers = headers_path.read_text(encoding="latin-1", errors="replace").lower()
            if "x-archive-redirect-reason:" in headers:
                errors.append("wayback-fallback-redirect")
            import re
            origin_status = re.search(r"(?im)^x-archive-orig-status:\s*(\d{3})", headers)
            transport_status = re.search(r"(?im)^HTTP/\d(?:\.\d)?\s+(\d{3})\b", headers)
            if origin_status and origin_status.group(1) != status:
                errors.append("origin-status-mismatch")
            elif status != "200" and not origin_status and (not transport_status or transport_status.group(1) != status):
                errors.append("missing-origin-status")
        else:
            errors.append("missing-response-headers")
        results.append({
            "label": label,
            "timestamp": row.get("timestamp"),
            "original": row.get("original"),
            "expectedDigest": row.get("expected_digest"),
            "actualBytes": len(body),
            "errors": sorted(set(errors)),
            "verified": not errors,
        })
    return {
        "schemaVersion": 1,
        "verifiedCount": sum(1 for x in results if x["verified"]),
        "rejectedCount": sum(1 for x in results if not x["verified"]),
        "payloadCount": len(results),
        "payloads": results,
    }

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--payload-dir", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    result = validate(args.report, args.payload_dir)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Verified: {result['verifiedCount']}/{result['payloadCount']}; rejected: {result['rejectedCount']}")
    if result["rejectedCount"]:
        for item in result["payloads"]:
            if item["errors"]:
                print(f"{item['label']}: {', '.join(item['errors'])}")
        raise SystemExit(1)

if __name__ == "__main__":
    main()
