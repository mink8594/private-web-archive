#!/usr/bin/env python3
"""Browser smoke test for an isolated WACZ using the project's ReplayWeb.page UI."""
from __future__ import annotations
import argparse, csv, json, re, shutil, socket, subprocess, sys, tempfile, time, zipfile, urllib.request
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit
from playwright.sync_api import sync_playwright

def read_pages(wacz: Path):
    with zipfile.ZipFile(wacz) as archive:
        rows=[json.loads(line) for line in archive.read("pages/pages.jsonl").decode("utf-8").splitlines() if line.strip()]
    return list(dict.fromkeys(row["url"] for row in rows if isinstance(row,dict) and isinstance(row.get("url"),str)))

def run(wacz: Path, replay_html: Path, replay_assets: Path, output: Path, target_url: str|None=None, expected_text: str|None=None, allow_missing_resources: bool=False, expected_error_urls: set[str]|None=None):
    expected_error_urls=expected_error_urls or set()
    pages=read_pages(wacz)
    if not pages:
        raise SystemExit("WACZ has no indexed HTML pages")
    target=target_url or pages[0]
    if target not in pages:
        raise SystemExit(f"Target URL is not present in WACZ page index: {target}")
    with tempfile.TemporaryDirectory(prefix="wayback-replay-smoke-") as temp:
        root=Path(temp)
        shutil.copy2(replay_html,root/"replay.html")
        if not (replay_assets/"ui.js").is_file() or not (replay_assets/"sw.js").is_file():
            raise SystemExit("ReplayWeb.page runtime assets are incomplete: expected ui.js and sw.js")
        shutil.copytree(replay_assets,root/"replay",dirs_exist_ok=True)
        for required in ("ui.js","sw.js"):
            target_asset=root/"replay"/required
            if not target_asset.is_file() or target_asset.stat().st_size==0:
                raise SystemExit(f"ReplayWeb.page runtime asset was not staged: {target_asset}")
        html=(root/"replay.html").read_text(encoding="utf-8")
        html=html.replace(
            "https://cdn.jsdelivr.net/npm/replaywebpage@2.6.0/ui.js",
            "./replay/ui.js",
        )
        if "https://cdn.jsdelivr.net/npm/replaywebpage@2.6.0/ui.js" in html:
            raise SystemExit("ReplayWeb.page CDN reference was not replaced by the local pinned runtime")
        (root/"replay.html").write_text(html,encoding="utf-8")
        archives=root/"archives";archives.mkdir()
        shutil.copy2(wacz,archives/"proof.wacz")
        size=(archives/"proof.wacz").stat().st_size
        index=[{"date":"2023-08-30","name":"proof.wacz","size":size,"url":"./archives/proof.wacz"}]
        catalog={
            "schemaVersion":1,"generatedAt":"2026-12-30T00:00:00Z","snapshotCount":1,
            "snapshots":[{
                "name":"proof.wacz","date":"2023-08-30","size":size,
                "capturedAt":"2023-08-30T20:13:03Z","captureEndedAt":"2023-08-30T20:14:23Z",
                "pageCount":len(pages),"pages":pages,"metadataAvailable":True,
                "replaySource":"./archives/proof.wacz","qualityStatus":"proof-only",
                "qualityErrors":[],"qualityWarnings":["Isolated historical staging package."],
            }],
        }
        (archives/"index.json").write_text(json.dumps(index),encoding="utf-8")
        (archives/"catalog.json").write_text(json.dumps(catalog),encoding="utf-8")
        staged_ui=root/"replay"/"ui.js"
        staged_sw=root/"replay"/"sw.js"
        if not staged_ui.is_file() or not staged_sw.is_file():
            raise SystemExit("ReplayWeb.page assets were not copied into the local replay base directory")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
        server=subprocess.Popen(
            [sys.executable,"-m","http.server",str(port),"--bind","127.0.0.1","--directory",str(root)],
            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
        )
        page_errors=[];resource_failures=[];external_resource_failures=[];api_warnings=[];local_http_failures=[];proxy_responses=[];rendered_text="";frame_snapshots=[];frame_title=None;viewer_url=None;status=""
        try:
            time.sleep(1)
            for asset in ("ui.js","sw.js"):
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/replay/{asset}",timeout=10) as response:
                    if response.status!=200 or response.read(1)==b"":
                        raise SystemExit(f"Local ReplayWeb.page asset failed HTTP smoke test: {asset}")
            with sync_playwright() as playwright:
                browser=playwright.chromium.launch(headless=True)
                page=browser.new_page()
                page.on("pageerror",lambda exc:page_errors.append(str(exc)))
                page.on("console",lambda msg:page_errors.append(msg.text) if msg.type=="error" else None)
                def on_response(response):
                    parsed=urlsplit(response.url)
                    if parsed.hostname in {"taniecerotycznygdansk.pl","www.taniecerotycznygdansk.pl"} and response.status>=400:
                        resource_failures.append({"url":response.url,"status":response.status})
                    if parsed.hostname=="127.0.0.1" and response.status>=400:
                        match=re.search(r"/\d{14}[a-z]{2}_/(https?://.+)$",parsed.path)
                        if match:
                            archived=urlsplit(unquote(match.group(1)))
                            failure={"url":match.group(1),"status":response.status}
                            if archived.hostname in {"taniecerotycznygdansk.pl","www.taniecerotycznygdansk.pl"}:
                                resource_failures.append(failure)
                            else:
                                external_resource_failures.append(failure)
                        elif parsed.path.startswith("/replay/w/api/c/") and response.status==404:
                            api_warnings.append({"url":response.url,"status":response.status,"reason":"optional-collection-metadata-not-present"})
                        else:
                            local_http_failures.append({"url":response.url,"status":response.status})
                page.on("response",on_response)
                page.on("response",lambda response: proxy_responses.append({"url":response.url,"status":response.status}) if "/replay/w/" in response.url else None)
                url=f"http://127.0.0.1:{port}/replay.html?file=proof.wacz&url={quote(target,safe='')}"
                page.goto(url,wait_until="domcontentloaded",timeout=60000)
                page.wait_for_selector("replay-web-page",timeout=30000)
                viewer_url=page.locator("replay-web-page").get_attribute("url")
                deadline=time.time()+90
                while time.time()<deadline:
                    for frame in page.frames:
                        if frame==page.main_frame: continue
                        try:
                            title=frame.title()
                            body=frame.locator("body").inner_text(timeout=1000)
                            text=body.strip()
                            ready=len(text.strip())>=20 and "ReplayWeb.page did not find" not in text
                            if ready:
                                frame_title=title;rendered_text=text;break
                        except Exception:
                            continue
                    if rendered_text: break
                    page.wait_for_timeout(1000)
                status=page.locator("#viewerStatusText").inner_text()
                for frame in page.frames:
                    if frame==page.main_frame: continue
                    try:
                        frame_snapshots.append({"url":frame.url,"name":frame.name,"title":frame.title(),"bodyLength":len(frame.locator("body").inner_text(timeout=1000))})
                    except Exception as exc:
                        frame_snapshots.append({"url":frame.url,"name":frame.name,"error":str(exc)[:300]})
                page.screenshot(path=str(output.with_suffix(".png")),full_page=True)
                browser.close()
        finally:
            server.terminate()
            try:server.wait(timeout=5)
            except subprocess.TimeoutExpired:server.kill()
        expected_resource_failures=[x for x in resource_failures if x["url"] in expected_error_urls]
        unexpected_resource_failures=[x for x in resource_failures if x["url"] not in expected_error_urls]
        result={
            "loaded":bool(rendered_text),
            "targetUrl":target,
            "indexedPageCount":len(pages),
            "viewerUrl":viewer_url,
            "frameTitle":frame_title,
            "frameTextLength":len(rendered_text),
            "expectedText":expected_text,
            "expectedTextFound":bool(expected_text and expected_text.casefold() in rendered_text.casefold()),
            "viewerStatus":status,
            "frameSnapshots":frame_snapshots[:20],
            "replayProxyResponses":proxy_responses[-50:],
            "pageErrors":page_errors[:30],
            "localHttpFailures":local_http_failures[:30],
            "replayApiWarnings":api_warnings[:30],
            "archivedResourceFailures":unexpected_resource_failures[:30],
            "expectedOriginErrors":expected_resource_failures[:30],
            "externalResourceFailures":external_resource_failures[:30],
        }
        result["passed"]=(
            result["loaded"]
            and bool(frame_title)
            and viewer_url==target
            and "nie występuje" not in status.casefold()
            and (not expected_text or expected_text.casefold() in rendered_text.casefold())
            and not local_http_failures
            and (allow_missing_resources or not unexpected_resource_failures)
        )
        output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        print(json.dumps(result,ensure_ascii=False))
        return result

def run_all(wacz:Path,replay_html:Path,replay_assets:Path,output:Path,preferred_target:str|None=None,expected_text:str|None=None,allow_missing_resources:bool=False,expected_error_urls:set[str]|None=None):
    pages=read_pages(wacz)
    targets=([preferred_target] if preferred_target in pages else [])+[url for url in pages if url!=preferred_target]
    results=[]
    for index,target in enumerate(targets):
        suffix=urlsplit(target).path.strip("/").replace("/","-") or "root"
        page_output=output.with_name(f"{output.stem}-{suffix}.json")
        expected=expected_text if target==preferred_target else ("WCHODZĘ" if urlsplit(target).path in {"","/"} else None)
        results.append(run(wacz,replay_html,replay_assets,page_output,target,expected,allow_missing_resources,expected_error_urls))
    observed_expected_errors={x["url"] for result in results for x in result.get("expectedOriginErrors",[])}
    unobserved_expected_errors=sorted(expected_error_urls-observed_expected_errors)
    aggregate={
        "pageCount":len(results),
        "allLoaded":all(x["loaded"] for x in results),
        "allPassed":all(x.get("passed") for x in results),
        "expectedOriginErrorsObserved":sorted(observed_expected_errors),
        "expectedOriginErrorsNotObserved":unobserved_expected_errors,
        "results":results,
    }
    aggregate["allPassed"]=aggregate["allPassed"] and not unobserved_expected_errors
    output.write_text(json.dumps(aggregate,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(aggregate,ensure_ascii=False))
    if len(results)!=len(pages) or not aggregate["allPassed"]:
        raise SystemExit("Not every indexed HTML page passed ReplayWeb.page smoke testing; inspect per-page diagnostics and screenshots")
    return aggregate

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--wacz",required=True,type=Path)
    parser.add_argument("--replay-html",required=True,type=Path)
    parser.add_argument("--replay-assets",required=True,type=Path)
    parser.add_argument("--output",required=True,type=Path)
    parser.add_argument("--target-url")
    parser.add_argument("--expected-text")
    parser.add_argument("--allow-missing-resources",action="store_true")
    parser.add_argument("--single-page",action="store_true")
    parser.add_argument("--report",type=Path)
    args=parser.parse_args()
    expected_errors=set()
    if args.report:
        with args.report.open(encoding="utf-8",newline="") as stream:
            for row in csv.DictReader(stream,delimiter="\t"):
                try:
                    if int(row.get("http_status","0"))>=400:
                        expected_errors.add(row["original"])
                except (TypeError,ValueError,KeyError):
                    raise SystemExit("Invalid report row while loading expected origin HTTP errors")
    if args.single_page:
        result=run(args.wacz,args.replay_html,args.replay_assets,args.output,args.target_url,args.expected_text,args.allow_missing_resources,expected_errors)
        if not result["passed"]: raise SystemExit("Single-page replay smoke failed; inspect diagnostics")
    else:
        run_all(args.wacz,args.replay_html,args.replay_assets,args.output,args.target_url,args.expected_text,args.allow_missing_resources,expected_errors)

if __name__=="__main__":
    main()
