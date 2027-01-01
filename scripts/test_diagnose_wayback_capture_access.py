#!/usr/bin/env python3
import base64, hashlib, importlib.util, io, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
SPEC=importlib.util.spec_from_file_location("diagnose_wayback_capture_access",ROOT/"scripts/diagnose_wayback_capture_access.py")
MOD=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(MOD)

class DiagnoseWaybackCaptureAccessTests(unittest.TestCase):
    def test_marks_only_exact_cdx_digest_as_matching(self):
        body=b"verified historical bytes"
        digest=base64.b32encode(hashlib.sha1(body).digest()).decode("ascii").rstrip("=")
        class Response:
            status=200
            headers={"Memento-Datetime":"Mon, 04 Mar 2024 12:00:00 GMT",
                     "X-Archive-Orig-Status":"200 OK","Content-Type":"image/jpeg"}
            def read(self): return body
            def geturl(self): return "https://web.archive.org/capture"
            def __enter__(self): return self
            def __exit__(self,*args): return False
        with patch.object(MOD.urllib.request,"urlopen",return_value=Response()):
            result=MOD.probe({"label":"r1","timestamp":"20240304120000",
                "original":"https://taniecerotycznygdansk.pl/a.jpg",
                "capture_original":"http://www.taniecerotycznygdansk.pl/a.JPG",
                "expected_digest":digest},timeout=1)
        self.assertEqual(len(result["attempts"]),12)
        self.assertTrue(all(x["digestMatchesCdx"] for x in result["attempts"]))

    def test_never_marks_wayback_error_page_as_matching_payload(self):
        from email.message import Message
        error=__import__("urllib.error",fromlist=["HTTPError"]).HTTPError(
            "https://web.archive.org/x",404,"Not Found",Message(),io.BytesIO(b"Wayback error page"))
        with patch.object(MOD.urllib.request,"urlopen",side_effect=error):
            result=MOD.probe({"label":"r2","timestamp":"20240304120000",
                "original":"https://taniecerotycznygdansk.pl/a.jpg",
                "expected_digest":"A"*32},timeout=1)
        self.assertEqual(len(result["attempts"]),12)
        self.assertFalse(any(x.get("digestMatchesCdx") for x in result["attempts"]))

if __name__=="__main__": unittest.main(verbosity=2)
