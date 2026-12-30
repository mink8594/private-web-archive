#!/usr/bin/env python3
import importlib.util,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SPEC=importlib.util.spec_from_file_location("acquire_wayback_day",ROOT/"scripts/acquire_wayback_day.py")
MOD=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(MOD)

class AcquireWaybackDayTests(unittest.TestCase):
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

if __name__=="__main__":unittest.main(verbosity=2)
