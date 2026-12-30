#!/usr/bin/env python3
"""Browser smoke test for an isolated WACZ proof using the project's ReplayWeb.page UI."""
from __future__ import annotations
import argparse, json, shutil, socket, subprocess, sys, tempfile, time
from pathlib import Path
from playwright.sync_api import sync_playwright

PAGES = [
    "https://taniecerotycznygdansk.pl/",
    "https://taniecerotycznygdansk.pl/grafik.htm",
]

def run(wacz: Path, replay_html: Path, replay_assets: Path, output: Path):
    with tempfile.TemporaryDirectory(prefix="wayback-replay-smoke-") as temp:
        root = Path(temp)
        shutil.copy2(replay_html, root / "replay.html")
        shutil.copytree(replay_assets, root / "replay", dirs_exist_ok=True)
        archives = root / "archives"
        archives.mkdir()
        shutil.copy2(wacz, archives / "proof.wacz")
        size = (archives / "proof.wacz").stat().st_size
        index = [{
            "date": "2024-03-04",
            "name": "proof.wacz",
            "size": size,
            "url": "./archives/proof.wacz",
        }]
        catalog = {
            "schemaVersion": 1,
            "generatedAt": "2026-12-30T00:00:00Z",
            "snapshotCount": 1,
            "snapshots": [{
                "name": "proof.wacz",
                "date": "2024-03-04",
                "size": size,
                "capturedAt": "2024-03-04T11:43:39Z",
                "captureEndedAt": "2024-03-04T12:53:27Z",
                "pageCount": 2,
                "pages": PAGES,
                "metadataAvailable": True,
                "replaySource": "./archives/proof.wacz",
                "qualityStatus": "proof-only",
                "qualityErrors": [],
                "qualityWarnings": ["Two-page packaging proof; not a complete site snapshot."],
            }],
        }
        (archives / "index.json").write_text(json.dumps(index), encoding="utf-8")
        (archives / "catalog.json").write_text(json.dumps(catalog), encoding="utf-8")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        server = subprocess.Popen(
            [sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1", "--directory", str(root)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        errors, network_failures = [], []
        try:
            time.sleep(1)
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True)
                page = browser.new_page()
                page.on("pageerror", lambda exc: errors.append(str(exc)))
                page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
                page.on("requestfailed", lambda req: network_failures.append({
                    "url": req.url, "failure": req.failure,
                }) if "proof.wacz" in req.url or "/replay/" in req.url else None)
                url = f"http://127.0.0.1:{port}/replay.html?file=proof.wacz#url=https%3A%2F%2Ftaniecerotycznygdansk.pl%2Fgrafik.htm"
                page.goto(url, wait_until="domcontentloaded", timeout=60000)
                page.wait_for_selector("replay-web-page", timeout=30000)
                frame_title = None
                frame_text = ""
                deadline = time.time() + 90
                while time.time() < deadline:
                    for frame in page.frames:
                        if frame == page.main_frame:
                            continue
                        try:
                            title = frame.title()
                            body = frame.locator("body").inner_text(timeout=1000)
                            if title.strip().lower() == "grafik" and body.strip():
                                frame_title, frame_text = title, body
                                break
                        except Exception:
                            continue
                    if frame_title:
                        break
                    page.wait_for_timeout(1000)
                status = page.locator("#viewerStatusText").inner_text()
                browser.close()
        finally:
            server.terminate()
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
        result = {
            "loaded": bool(frame_title),
            "frameTitle": frame_title,
            "frameTextLength": len(frame_text),
            "viewerStatus": status,
            "pageErrors": errors[:20],
            "replayRequestFailures": network_failures[:20],
        }
        output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(result, ensure_ascii=False))
        if not result["loaded"]:
            raise SystemExit("ReplayWeb.page did not render the expected archived /grafik.htm document")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--wacz", required=True, type=Path)
    parser.add_argument("--replay-html", required=True, type=Path)
    parser.add_argument("--replay-assets", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    run(args.wacz, args.replay_html, args.replay_assets, args.output)

if __name__ == "__main__":
    main()
