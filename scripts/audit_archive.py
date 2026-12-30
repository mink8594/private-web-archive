#!/usr/bin/env python3
"""Audit Browsertrix collection output and identify only retryable missing pages."""
import argparse
import json
import sys
from pathlib import Path
from urllib.parse import urlparse

HOSTS = {"taniecerotycznygdansk.pl", "www.taniecerotycznygdansk.pl"}
PERMANENT = {"duplicate", "robotsTxt", "outOfScope", "redirectToExcluded", "blockedByRobots"}
REQUIRED = {
    "https://taniecerotycznygdansk.pl/stronaglowna.htm",
    "https://taniecerotycznygdansk.pl/grafik.htm",
}

def jsonl(path):
    if not path.exists():
        return []
    rows = []
    for no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            value = json.loads(line)
            if isinstance(value, dict):
                rows.append(value)
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"Niepoprawny JSONL {path}:{no}: {exc}")
    return rows

def url_of(row):
    value = row.get("url") or row.get("originalUrl") or row.get("original_url")
    if not isinstance(value, str):
        return None
    try:
        parsed = urlparse(value)
        if parsed.scheme not in {"http", "https"} or parsed.hostname not in HOSTS:
            return None
        return value.split("#", 1)[0]
    except Exception:
        return None

def captured(row):
    # WACZ Page records require url + ts. Do not require filename or HTTP status.
    return bool(url_of(row) and (row.get("ts") or row.get("timestamp")))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("collection", type=Path)
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--retry-list", type=Path, required=True)
    args = ap.parse_args()

    pages = args.collection / "pages"
    reports = args.collection / "reports"
    page_file = pages / "pages.jsonl"
    skipped_file = reports / "skippedPages.jsonl"

    # pages.jsonl is mandatory. skippedPages.jsonl is optional when no pages were skipped.
    if not page_file.is_file():
        raise RuntimeError(f"Brak wymaganego pliku Browsertrix: {page_file}")

    page_rows = jsonl(page_file) + jsonl(pages / "extraPages.jsonl")
    skipped = jsonl(skipped_file)
    captured_rows = [row for row in page_rows if captured(row)]
    captured_urls = {url_of(row) for row in captured_rows if url_of(row)}
    if not captured_urls:
        raise RuntimeError(
            f"Audyt nie znalazł żadnej przechwyconej strony w {page_file}; odmowa publikacji pustego audytu"
        )

    skipped_scope = [row for row in skipped if url_of(row)]
    retryable, permanent = {}, []
    for row in skipped_scope:
        url = url_of(row)
        reason = str(row.get("reason") or row.get("skipReason") or "unknown")
        if url in captured_urls:
            continue
        if reason in PERMANENT:
            permanent.append({"url": url, "reason": reason})
        else:
            retryable[url] = {
                "url": url,
                "reason": reason,
                "seedUrl": row.get("seedUrl"),
                "depth": row.get("depth"),
            }

    missing_required = sorted(REQUIRED - captured_urls)
    for url in missing_required:
        if url not in retryable:
            retryable[url] = {
                "url": url,
                "reason": "required-seed-not-captured",
                "seedUrl": None,
                "depth": 0,
            }

    discovered = captured_urls | {url_of(row) for row in skipped_scope if url_of(row)}
    report = {
        "host": "taniecerotycznygdansk.pl",
        "discovered_count": len(discovered),
        "captured_count": len(captured_urls),
        "captured_urls": sorted(captured_urls),
        "discovered_urls": sorted(discovered),
        "skipped_count": len(skipped_scope),
        "permanent_skips": permanent,
        "permanent_skip_count": len(permanent),
        "duplicate_count": sum(1 for row in permanent if row["reason"] == "duplicate"),
        "retryable_missing_count": len(retryable),
        "unresolved": list(retryable.values()),
        "missing_required_seeds": missing_required,
        "complete": not retryable,
        "audit_available": True,
        "audit_method": "Browsertrix pages.jsonl + extraPages.jsonl + optional reports/skippedPages.jsonl",
    }

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    args.retry_list.parent.mkdir(parents=True, exist_ok=True)
    args.retry_list.write_text("\n".join(sorted(retryable)) + ("\n" if retryable else ""), encoding="utf-8")

    print(
        f"Audyt: odkryte={len(discovered)}, zapisane={len(captured_urls)}, "
        f"pominięte={len(skipped_scope)}, do ponowienia={len(retryable)}"
    )
    print("KOMPLETNE" if report["complete"] else "NIEKOMPLETNE — nierozwiązane braki są jawnie raportowane")
    return 0

if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"AUDIT ERROR: {exc}", file=sys.stderr)
        sys.exit(2)
