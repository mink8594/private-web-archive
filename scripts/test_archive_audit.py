#!/usr/bin/env python3
"""Regression tests for the Browsertrix collection audit."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).with_name("audit_archive.py")

def run_case(with_pages=True, with_skipped=False):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        pages = root / "pages"
        reports = root / "reports"
        pages.mkdir()
        reports.mkdir()
        if with_pages:
            rows = [
                {"url": "https://taniecerotycznygdansk.pl/stronaglowna.htm", "ts": "2026-12-30T08:00:00Z"},
                {"url": "https://taniecerotycznygdansk.pl/grafik.htm", "ts": "2026-12-30T08:00:01Z"},
            ]
            (pages / "pages.jsonl").write_text(
                "\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8"
            )
        else:
            (pages / "pages.jsonl").write_text("", encoding="utf-8")
        if with_skipped:
            (reports / "skippedPages.jsonl").write_text("", encoding="utf-8")
        output, retry = root / "audit.json", root / "retry.txt"
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), str(root), "--output", str(output), "--retry-list", str(retry)],
            capture_output=True, text=True,
        )
        report = json.loads(output.read_text(encoding="utf-8")) if output.exists() else None
        return proc, report

def main():
    proc, report = run_case(with_pages=True, with_skipped=False)
    assert proc.returncode == 0, proc.stderr
    assert report is not None, "Audit report was not created"
    assert report["captured_count"] == 2, report
    assert report["complete"] is True, report
    assert report["retryable_missing_count"] == 0, report

    proc, report = run_case(with_pages=False)
    assert proc.returncode != 0, "Empty Browsertrix page data must fail closed"
    assert report is None, "An empty audit report must not be published"

    print("PASS: missing optional skippedPages.jsonl does not invalidate a complete capture")
    print("PASS: empty pages.jsonl fails closed instead of publishing a false audit")

if __name__ == "__main__":
    main()
