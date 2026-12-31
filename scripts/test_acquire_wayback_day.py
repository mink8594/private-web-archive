#!/usr/bin/env python3
import base64,csv,hashlib,importlib.util,io,json,tempfile,unittest,urllib.error
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
SPEC=importlib.util.spec_from_file_location("acquire_wayback_day",ROOT/"scripts/acquire_wayback_day.py")
MOD=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(MOD)

class AcquireWaybackDayTests(unittest.TestCase):
    def test_recursively_acquires_css_then_its_nested_image_dependency(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            page_url="https://taniecerotycznygdansk.pl/index.htm"
            css_url="https://taniecerotycznygdansk.pl/css/site.css"
            image_url="https://taniecerotycznygdansk.pl/css/bg.gif"
            timestamp="20240304120000"
            bodies={
                page_url:b'<html><head><link rel="stylesheet" href="/css/site.css"></head></html>',
                css_url:b'body{background:url("bg.gif")}',
                image_url:b"GIF89a",
            }
            def digest(body):
                return base64.b32encode(hashlib.sha1(body).digest()).decode("ascii").rstrip("=")
            records=[
                {"timestamp":timestamp,"original":css_url,"statuscode":"200","mimetype":"text/css","digest":digest(bodies[css_url])},
                {"timestamp":timestamp,"original":image_url,"statuscode":"200","mimetype":"image/gif","digest":digest(bodies[image_url])},
            ]
            cdx=root/"cdx.json"
            cdx.write_text(json.dumps({"ok":True,"records":records}),encoding="utf-8")
            page={"label":"page-0","timestamp":timestamp,"original":page_url,
                  "expected_digest":digest(bodies[page_url]),"http_status":"200",
                  "mimetype":"text/html","content_type":"text/html"}
            def fake_acquire(row,out_dir,delay,timeout,retries):
                body=bodies[row["original"]]
                ctype=row.get("content_type") or {
                    "text/html":"text/html","text/css":"text/css","image/gif":"image/gif"
                }.get(row["mimetype"],row["mimetype"])
                (out_dir/(row["label"]+".body")).write_bytes(body)
                (out_dir/(row["label"]+".headers")).write_text(
                    "HTTP/2 200 OK\r\n"
                    "X-Archive-Orig-Status: 200 OK\r\n"
                    f"X-Archive-Orig-Content-Type: {ctype}\r\n"
                    "Memento-Datetime: Mon, 04 Mar 2024 12:00:00 GMT\r\n\r\n",
                    encoding="latin-1",
                )
                return {"label":row["label"],"timestamp":row["timestamp"],"original":row["original"],
                        "expected_digest":row["expected_digest"],"http_status":"200",
                        "content_type":ctype,"bytes":str(len(body)),"sha256":hashlib.sha256(body).hexdigest(),
                        "memento_datetime":"Mon, 04 Mar 2024 12:00:00 GMT","result":"ok",
                        "mimetype":row["mimetype"]}
            with patch.object(MOD,"select_pages",return_value=[page]), patch.object(MOD,"acquire_one",side_effect=fake_acquire):
                result=MOD.run(cdx,"20240304",root/"stage",max_delta_days=1,delay=0,max_resources=10)
            self.assertTrue(result["buildable"])
            self.assertTrue(result["complete"])
            self.assertEqual(result["pageCount"],1)
            self.assertEqual(result["selectedResourceCount"],2)
            self.assertEqual(result["resourceAcquisitionRounds"],2)
            with (root/"stage"/"report.tsv").open(encoding="utf-8",newline="") as stream:
                rows=list(csv.DictReader(stream,delimiter="\t"))
            self.assertEqual({row["original"] for row in rows},{page_url,css_url,image_url})
            self.assertEqual(result["missingReferenceCount"],0)

    def test_accepts_exact_historical_origin_404_returned_as_transport_404(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);body=b"historical not found body"
            digest=base64.b32encode(hashlib.sha1(body).digest()).decode("ascii").rstrip("=")
            headers={
                "Memento-Datetime":"Wed, 30 Aug 2023 20:13:16 GMT",
                "X-Archive-Orig-Status":"404 Not Found",
                "X-Archive-Orig-Content-Type":"text/html",
                "Content-Type":"text/html",
            }
            url=MOD.capture_url("20230830201316","http://www.taniecerotycznygdansk.pl/button3.jpg")
            error=urllib.error.HTTPError(url,404,"Not Found",headers,io.BytesIO(body))
            row={"label":"origin-404","timestamp":"20230830201316",
                 "original":"http://www.taniecerotycznygdansk.pl/button3.jpg",
                 "expected_digest":digest,"http_status":"404","mimetype":"text/html"}
            with patch("urllib.request.urlopen",side_effect=error):
                result=MOD.acquire_one(row,root,delay=0,timeout=5,retries=0)
            self.assertEqual(result["result"],"ok")
            self.assertIsNone(result["retrievalError"])
            self.assertEqual(result["transportStatus"],404)
            self.assertEqual(result["originStatus"],"404")
            self.assertEqual((root/"origin-404.body").read_bytes(),body)
            self.assertIn("X-Archive-Orig-Status: 404 Not Found",(root/"origin-404.headers").read_text(encoding="latin-1"))

    def test_accepts_exact_cdx_404_transport_when_wayback_omits_origin_status_header(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);body=b"exact archived 404 response"
            digest=base64.b32encode(hashlib.sha1(body).digest()).decode("ascii").rstrip("=")
            headers={
                "Memento-Datetime":"Wed, 30 Aug 2023 20:13:16 GMT",
                "Content-Type":"text/html",
            }
            url=MOD.capture_url("20230830201316","http://www.taniecerotycznygdansk.pl/button3.jpg")
            error=urllib.error.HTTPError(url,404,"Not Found",headers,io.BytesIO(body))
            row={"label":"origin-404-no-header","timestamp":"20230830201316",
                 "original":"http://www.taniecerotycznygdansk.pl/button3.jpg",
                 "expected_digest":digest,"http_status":"404","mimetype":"text/html"}
            with patch("urllib.request.urlopen",side_effect=error):
                result=MOD.acquire_one(row,root,delay=0,timeout=5,retries=0)
            self.assertEqual(result["result"],"ok")
            self.assertIsNone(result["retrievalError"])
            self.assertEqual(result["originStatus"],"404")

    def test_rejects_transport_404_when_archived_origin_status_is_200(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);body=b"not the requested capture"
            digest=base64.b32encode(hashlib.sha1(body).digest()).decode("ascii").rstrip("=")
            headers={
                "Memento-Datetime":"Wed, 30 Aug 2023 20:13:16 GMT",
                "X-Archive-Orig-Status":"200 OK",
                "X-Archive-Orig-Content-Type":"text/html",
            }
            url=MOD.capture_url("20230830201316","http://www.taniecerotycznygdansk.pl/button3.jpg")
            error=urllib.error.HTTPError(url,404,"Not Found",headers,io.BytesIO(body))
            row={"label":"wrong-404","timestamp":"20230830201316",
                 "original":"http://www.taniecerotycznygdansk.pl/button3.jpg",
                 "expected_digest":digest,"http_status":"404","mimetype":"text/html"}
            with patch("urllib.request.urlopen",side_effect=error):
                result=MOD.acquire_one(row,root,delay=0,timeout=5,retries=0)
            self.assertEqual(result["result"],"rejected")

    def test_falls_back_to_http_wayback_endpoint_after_https_transport_timeout(self):
        from email.message import Message
        body=b"exact archived image bytes"
        digest=base64.b32encode(hashlib.sha1(body).digest()).decode("ascii").rstrip("=")
        class Response:
            status=200
            reason="OK"
            headers=Message()
            def __init__(self):
                self.headers["Memento-Datetime"]="Mon, 04 Mar 2024 12:00:00 GMT"
                self.headers["X-Archive-Orig-Status"]="200 OK"
                self.headers["X-Archive-Orig-Content-Type"]="image/gif"
            def read(self): return body
            def __enter__(self): return self
            def __exit__(self,*args): return False
        row={"label":"fallback","timestamp":"20240304120000",
             "original":"https://taniecerotycznygdansk.pl/logo.gif",
             "expected_digest":digest,"http_status":"200","mimetype":"image/gif"}
        calls=[]
        def fake_open(request,timeout):
            calls.append(request.full_url)
            if len(calls)==1:
                raise urllib.error.URLError("timed out")
            return Response()
        with tempfile.TemporaryDirectory() as d, patch("urllib.request.urlopen",side_effect=fake_open):
            result=MOD.acquire_one(row,Path(d),delay=0,timeout=5,retries=0)
            self.assertEqual((Path(d)/"fallback.body").read_bytes(),body)
        self.assertEqual(len(calls),2)
        self.assertTrue(calls[0].startswith("https://web.archive.org/"))
        self.assertTrue(calls[1].startswith("http://web.archive.org/"))
        self.assertEqual(result["result"],"ok")
        self.assertIsNone(result["retrievalError"])

    def test_does_not_fallback_after_successful_but_wrong_payload(self):
        from email.message import Message
        class Response:
            status=200
            reason="OK"
            headers=Message()
            def __init__(self):
                self.headers["Memento-Datetime"]="Mon, 04 Mar 2024 12:00:00 GMT"
                self.headers["X-Archive-Orig-Status"]="200 OK"
                self.headers["X-Archive-Orig-Content-Type"]="text/html"
            def read(self): return b"not the CDX payload"
            def __enter__(self): return self
            def __exit__(self,*args): return False
        row={"label":"mismatch","timestamp":"20240304120000",
             "original":"https://taniecerotycznygdansk.pl/logo.gif",
             "expected_digest":"A"*32,"http_status":"200","mimetype":"image/gif"}
        with tempfile.TemporaryDirectory() as d, patch("urllib.request.urlopen",return_value=Response()) as open_url:
            result=MOD.acquire_one(row,Path(d),delay=0,timeout=5,retries=0)
        self.assertEqual(result["result"],"rejected")
        self.assertEqual(open_url.call_count,1)

    def test_builds_http_header_dump_and_exact_capture_url(self):
        class Headers(dict):
            pass
        self.assertEqual(MOD.capture_url("20240304114339","https://taniecerotycznygdansk.pl/"),"https://web.archive.org/web/20240304114339id_/https://taniecerotycznygdansk.pl/")
        raw=MOD.header_dump(200,"OK",Headers({"Memento-Datetime":"Mon, 04 Mar 2024 11:43:39 GMT"}))
        self.assertTrue(raw.startswith("HTTP/1.1 200 OK\r\n"))
        self.assertIn("Memento-Datetime:",raw)
        self.assertTrue(raw.endswith("\r\n\r\n"))

    def test_accepts_exact_origin_404_transport_response(self):
        import base64,hashlib
        from unittest.mock import patch
        from email.message import Message
        class Response:
            status=404
            code=404
            reason="Not Found"
            def __init__(self):
                self.headers=Message()
                self.headers["Memento-Datetime"]="Wed, 30 Aug 2023 20:13:16 GMT"
                self.headers["X-Archive-Orig-Status"]="404 Not Found"
                self.headers["X-Archive-Orig-Content-Type"]="image/jpeg"
            def read(self): return b"historical 404 response"
            def __enter__(self): return self
            def __exit__(self,*args): return False
        body=b"historical 404 response"
        digest=base64.b32encode(hashlib.sha1(body).digest()).decode().rstrip("=")
        row={"label":"missing-image","timestamp":"20230830201316","original":"http://www.taniecerotycznygdansk.pl/missing.jpg","expected_digest":digest,"http_status":"404","mimetype":"image/jpeg"}
        with tempfile.TemporaryDirectory() as d:
            with patch("urllib.request.urlopen",return_value=Response()):
                result=MOD.acquire_one(row,Path(d),delay=0,timeout=5,retries=0)
            self.assertEqual(result["result"],"ok")
            self.assertEqual(result["transportStatus"],404)
            self.assertEqual(result["originStatus"],"404")
            self.assertEqual((Path(d)/"missing-image.body").read_bytes(),body)

    def test_rejects_transport_404_when_cdx_expected_success(self):
        from unittest.mock import patch
        from email.message import Message
        class Response:
            status=404
            code=404
            reason="Not Found"
            headers=Message()
            def read(self): return b"wrong status"
            def __enter__(self): return self
            def __exit__(self,*args): return False
        row={"label":"wrong","timestamp":"20230830201316","original":"http://www.taniecerotycznygdansk.pl/missing.jpg","expected_digest":"A"*32,"http_status":"200","mimetype":"image/jpeg"}
        with tempfile.TemporaryDirectory() as d:
            with patch("urllib.request.urlopen",return_value=Response()):
                result=MOD.acquire_one(row,Path(d),delay=0,timeout=5,retries=0)
            self.assertEqual(result["result"],"rejected")


    def test_continues_later_rounds_after_a_rejected_resource_and_recomputes_unresolved(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            cdx=root/"cdx.json"
            cdx.write_text(json.dumps({"ok":True,"records":[]}),encoding="utf-8")
            page={"label":"page-0","timestamp":"20240304120000",
                  "original":"https://taniecerotycznygdansk.pl/index.htm",
                  "expected_digest":"A"*32,"http_status":"200","mimetype":"text/html"}
            first={"label":"resource-000","timestamp":"20240304120000",
                   "original":"https://taniecerotycznygdansk.pl/bad.css",
                   "expected_digest":"B"*32,"http_status":"200","mimetype":"text/css"}
            second={"label":"resource-001","timestamp":"20240304120000",
                    "original":"https://taniecerotycznygdansk.pl/good.gif",
                    "expected_digest":"C"*32,"http_status":"200","mimetype":"image/gif"}
            selections=[
                {"resources":[first],"unresolved":[{"url":"stale.css","reason":"missing-referring-page-time"}]},
                {"resources":[second],"unresolved":[]},
                {"resources":[],"unresolved":[]},
                {"resources":[],"unresolved":[]},
            ]
            validations=[
                {"verifiedCount":1,"rejectedCount":0,"payloads":[]},
                {"verifiedCount":1,"rejectedCount":1,"payloads":[{"verified":False,"original":first["original"],"timestamp":first["timestamp"],"errors":["cdx-digest-mismatch"]}]},
                {"verifiedCount":2,"rejectedCount":1,"payloads":[
                    {"verified":False,"original":first["original"],"timestamp":first["timestamp"],"errors":["cdx-digest-mismatch"]},
                    {"verified":True,"original":second["original"],"timestamp":second["timestamp"],"errors":[]},
                ]},
                {"verifiedCount":2,"rejectedCount":1,"payloads":[
                    {"verified":False,"original":first["original"],"timestamp":first["timestamp"],"errors":["cdx-digest-mismatch"]},
                    {"verified":True,"original":second["original"],"timestamp":second["timestamp"],"errors":[]},
                ]},
            ]
            coverage={"complete":False,"sameOriginResourceReferenceCount":2,
                      "missingReferenceCount":1,"knownNotFoundReferenceCount":0,
                      "externalReferenceCount":0}
            acquired=[]
            def fake_acquire(row,out_dir,delay,timeout,retries):
                if row["label"]!="page-0":
                    acquired.append(row["original"])
                return {"label":row["label"],"timestamp":row["timestamp"],
                        "original":row["original"],"expected_digest":row["expected_digest"],
                        "http_status":"200","content_type":"text/css","bytes":"1",
                        "sha256":"0"*64,"memento_datetime":"Mon, 04 Mar 2024 12:00:00 GMT",
                        "result":"rejected" if row["original"]==first["original"] else "ok",
                        "mimetype":row["mimetype"],"retrievalError":None}
            with patch.object(MOD,"select_pages",return_value=[page]), \
                 patch.object(MOD,"select_resources",side_effect=selections), \
                 patch.object(MOD,"acquire_one",side_effect=fake_acquire), \
                 patch.object(MOD,"validate",side_effect=validations), \
                 patch.object(MOD,"audit",return_value=coverage):
                result=MOD.run(cdx,"20240304",root/"stage",max_delta_days=1,delay=0,max_resources=10)
            self.assertEqual(sorted(acquired),sorted([first["original"],second["original"]]))
            self.assertEqual(result["resourceAcquisitionRounds"],2)
            self.assertEqual(result["selectedResourceCount"],2)
            self.assertEqual(result["rejectedPayloadCount"],1)
            self.assertEqual(result["unresolvedResourceCount"],1)
            self.assertEqual(result["resourceSelection"]["unresolved"][0]["reason"],"acquisition-failed")


    def test_retries_transient_connection_failure_and_returns_verified_capture(self):
        failed={"label":"page-01","result":"rejected","retrievalError":"connection refused","transportStatus":0}
        recovered={"label":"page-01","result":"ok","retrievalError":None,"transportStatus":200}
        with patch.object(MOD,"acquire_one",side_effect=[failed,recovered]) as acquire, \
             patch.object(MOD.time,"sleep") as sleep:
            result=MOD.acquire_with_recovery(
                {"label":"page-01"},Path("unused"),delay=0,timeout=10,retries=2
            )
        self.assertEqual(result["result"],"ok")
        self.assertEqual(result["recoveryAttempts"],1)
        self.assertEqual(acquire.call_count,2)
        sleep.assert_called_once_with(10)

    def test_does_not_retry_deterministic_digest_rejection(self):
        rejected={"label":"asset-01","result":"rejected","retrievalError":None,"transportStatus":200}
        with patch.object(MOD,"acquire_one",return_value=rejected) as acquire:
            result=MOD.acquire_with_recovery(
                {"label":"asset-01"},Path("unused"),delay=0,timeout=10,retries=2
            )
        self.assertEqual(result["result"],"rejected")
        self.assertEqual(result["recoveryAttempts"],0)
        acquire.assert_called_once()


    def test_does_not_retry_wayback_frontdoor_404_when_cdx_expected_success(self):
        rejected={"label":"missing","result":"rejected","retrievalError":"HTTP 404","transportStatus":404}
        with patch.object(MOD,"acquire_one",return_value=rejected) as acquire, \
             patch.object(MOD.time,"sleep") as sleep:
            result=MOD.acquire_with_recovery(
                {"label":"missing","http_status":"200"},Path("unused"),delay=0,timeout=10,retries=1
            )
        self.assertEqual(result["result"],"rejected")
        self.assertEqual(result["recoveryAttempts"],0)
        acquire.assert_called_once()
        sleep.assert_not_called()

    def test_retries_wayback_rate_limit(self):
        failed={"label":"page-02","result":"rejected","retrievalError":"HTTP 503","transportStatus":503}
        recovered={"label":"page-02","result":"ok","retrievalError":None,"transportStatus":200}
        with patch.object(MOD,"acquire_one",side_effect=[failed,recovered]) as acquire, \
             patch.object(MOD.time,"sleep") as sleep:
            result=MOD.acquire_with_recovery(
                {"label":"page-02"},Path("unused"),delay=0,timeout=10,retries=1
            )
        self.assertEqual(result["result"],"ok")
        self.assertEqual(result["recoveryAttempts"],1)
        self.assertEqual(acquire.call_count,2)
        sleep.assert_called_once_with(10)


    def test_acquires_from_scheme_alias_but_keeps_replay_target_identity(self):
        class Response:
            status=200
            reason="OK"
            headers={
                "Memento-Datetime":"Mon, 04 Mar 2024 12:00:00 GMT",
                "X-Archive-Orig-Status":"200 OK",
                "X-Archive-Orig-Content-Type":"image/gif",
                "Content-Type":"image/gif",
            }
            def read(self): return b"GIF89a"
            def __enter__(self): return self
            def __exit__(self,*args): return False
        body=b"GIF89a"
        digest=base64.b32encode(hashlib.sha1(body).digest()).decode("ascii").rstrip("=")
        row={"label":"alias","timestamp":"20240304120000",
             "original":"https://taniecerotycznygdansk.pl/logo.gif",
             "capture_original":"http://taniecerotycznygdansk.pl/logo.gif",
             "expected_digest":digest,"http_status":"200","mimetype":"image/gif"}
        with tempfile.TemporaryDirectory() as d, patch("urllib.request.urlopen",return_value=Response()) as open_url:
            result=MOD.acquire_one(row,Path(d),delay=0,timeout=5,retries=0)
        self.assertIn("/20240304120000id_/http://taniecerotycznygdansk.pl/logo.gif",open_url.call_args.args[0].full_url)
        self.assertEqual(result["original"],row["original"])
        self.assertEqual(result["capture_original"],row["capture_original"])
        self.assertEqual(result["result"],"ok")


    def test_persists_each_completed_resource_before_slow_batch_finishes(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            report=root/"report.tsv"
            cdx_path=root/"cdx.json"
            cdx_path.write_text(json.dumps({"ok":True,"records":[]}),encoding="utf-8")
            page={"label":"page-0","timestamp":"20240304120000",
                  "original":"https://taniecerotycznygdansk.pl/index.htm",
                  "expected_digest":"A"*32,"http_status":"200","mimetype":"text/html"}
            resources=[
                {"label":f"resource-{i:03d}","timestamp":"20240304120000",
                 "original":f"https://taniecerotycznygdansk.pl/image{i}.jpg",
                 "expected_digest":"B"*32,"http_status":"200","mimetype":"image/jpeg"}
                for i in range(2)
            ]
            coverage={"complete":False,"sameOriginResourceReferenceCount":2,
                      "missingReferenceCount":0,"knownNotFoundReferenceCount":0,
                      "externalReferenceCount":0}
            selection={"resources":resources,"unresolved":[]}
            validation={"verifiedCount":3,"rejectedCount":0,"payloads":[]}
            persisted=[]
            def fake_acquire(row,*args,**kwargs):
                return {**row,"result":"ok","retrievalError":None,"bytes":"1",
                        "sha256":"0"*64,"memento_datetime":"Mon, 04 Mar 2024 12:00:00 GMT",
                        "content_type":"image/jpeg","capture_original":row["original"],
                        "mimetype":"image/jpeg"}
            def fake_write(path,rows):
                persisted.append(len(rows))
                with path.open("w",encoding="utf-8") as stream:
                    stream.write("persisted")
            executor_factory=MOD.ThreadPoolExecutor
            executor_workers=[]
            def recording_executor(*,max_workers):
                executor_workers.append(max_workers)
                return executor_factory(max_workers=max_workers)
            with patch.object(MOD,"ThreadPoolExecutor",side_effect=recording_executor), \
                 patch.object(MOD,"select_pages",return_value=[page]), \
                 patch.object(MOD,"select_resources",return_value=selection), \
                 patch.object(MOD,"acquire_with_recovery",side_effect=fake_acquire), \
                 patch.object(MOD,"validate",return_value=validation), \
                 patch.object(MOD,"audit",return_value=coverage), \
                 patch.object(MOD,"write_report",side_effect=fake_write):
                MOD.run(cdx_path,"20240304",root/"stage",delay=0,max_resources=10)
            self.assertGreaterEqual(persisted.count(2),1)
            self.assertGreaterEqual(persisted.count(3),1)
            self.assertEqual(executor_workers,[3])

if __name__=="__main__":unittest.main(verbosity=2)
