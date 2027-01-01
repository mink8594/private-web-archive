#!/usr/bin/env python3
"""Probe alternate Wayback replay endpoints for rejected exact CDX captures.

Diagnostic only: a response is never accepted as an archive payload here.
"""
from __future__ import annotations
import argparse, base64, csv, hashlib, json, urllib.error, urllib.request
from pathlib import Path

HOSTS = ("https://web.archive.org", "http://web.archive.org", "https://wayback.archive.org", "http://wayback.archive.org")
MODIFIERS = ("id_", "", "if_")

def probe(row, timeout=15):
    expected = row.get("expected_digest", "")
    original = row.get("capture_original") or row.get("original", "")
    stamp = row.get("timestamp", "")
    attempts = []
    for host in HOSTS:
        for modifier in MODIFIERS:
            url = f"{host}/web/{stamp}{modifier}/{original}"
            request = urllib.request.Request(url, headers={
                "User-Agent": "KopiaStronyResearch/1.0 (read-only diagnostic)",
                "Accept-Encoding": "identity",
            })
            try:
                with urllib.request.urlopen(request, timeout=timeout) as response:
                    body = response.read()
                    headers = response.headers
                    status = response.status
                    final_url = response.geturl()
            except urllib.error.HTTPError as exc:
                body, headers, status, final_url = exc.read(), exc.headers, exc.code, exc.geturl()
            except Exception as exc:
                attempts.append({"url": url, "error": f"{type(exc).__name__}: {exc}"})
                continue
            digest = base64.b32encode(hashlib.sha1(body).digest()).decode("ascii").rstrip("=") if body else ""
            attempts.append({
                "url": url, "finalUrl": final_url, "transportStatus": status,
                "bytes": len(body), "digest": digest,
                "digestMatchesCdx": bool(expected and digest == expected),
                "mementoDatetime": headers.get("Memento-Datetime", ""),
                "archiveOriginStatus": headers.get("X-Archive-Orig-Status", ""),
                "contentType": headers.get("X-Archive-Orig-Content-Type") or headers.get("Content-Type", ""),
            })
    return {"label": row.get("label"), "timestamp": stamp, "original": row.get("original"),
            "captureOriginal": original, "expectedDigest": expected, "attempts": attempts}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--timeout", type=int, default=15)
    args = parser.parse_args()
    with args.report.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream, delimiter="\t"))
    rejected = [row for row in rows if row.get("result") != "ok"]
    results = [probe(row, args.timeout) for row in rejected]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({"schemaVersion": 1, "diagnosticOnly": True,
        "probedCaptureCount": len(results), "captures": results}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    matches = [(item["label"], attempt["url"]) for item in results
               for attempt in item["attempts"] if attempt.get("digestMatchesCdx")]
    print(json.dumps({"probedCaptureCount": len(results), "exactDigestMatches": matches}, ensure_ascii=False))

if __name__ == "__main__":
    main()
