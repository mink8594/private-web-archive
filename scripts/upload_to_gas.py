#!/usr/bin/env python3
"""Upload a WACZ file to the private Google Apps Script Drive receiver."""
import base64
import json
import os
import pathlib
import sys
import urllib.request
import urllib.error

def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: upload_to_gas.py path/to/archive.wacz", file=sys.stderr)
        return 2
    archive = pathlib.Path(sys.argv[1])
    if not archive.is_file() or archive.stat().st_size == 0:
        print("WACZ file is missing or empty", file=sys.stderr)
        return 3
    endpoint = os.environ.get("ARCHIVE_UPLOAD_URL", "").strip()
    token = os.environ.get("ARCHIVE_UPLOAD_TOKEN", "")
    if not endpoint.startswith("https://script.google.com/") or not token:
        print("Missing or invalid ARCHIVE_UPLOAD_URL / ARCHIVE_UPLOAD_TOKEN", file=sys.stderr)
        return 4
    payload = {
        "token": token,
        "filename": archive.name,
        "base64": base64.b64encode(archive.read_bytes()).decode("ascii"),
    }
    data = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    request = urllib.request.Request(endpoint, data=data,
        headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        print(f"Upload failed: HTTP {exc.code}: {exc.read().decode('utf-8', 'replace')[:1000]}", file=sys.stderr)
        return 5
    except Exception as exc:
        print(f"Upload failed: {exc}", file=sys.stderr)
        return 6
    if not result.get("ok"):
        print(f"Upload rejected: {result}", file=sys.stderr)
        return 7
    print(json.dumps({k: v for k, v in result.items() if k != "token"}, ensure_ascii=False))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
