#!/usr/bin/env python3
"""Tests for WACZ ZIP, page metadata and WARC gzip integrity auditing."""
import importlib.util, json, tempfile, unittest, zipfile, gzip
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SPEC=importlib.util.spec_from_file_location("audit_wacz_quality",ROOT/"scripts/audit_wacz_quality.py")
MOD=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(MOD)
class WaczQualityTests(unittest.TestCase):
    def make_wacz(self,path,broken=False):
        with zipfile.ZipFile(path,"w") as z:
            z.writestr("datapackage.json",json.dumps({"profile":"data-package"}))
            z.writestr("crawlIds/crawlIds.txt","fixture-crawl-id\n")
            z.writestr("pages/pages.jsonl",json.dumps({"url":"https://taniecerotycznygdansk.pl/grafik.htm"}))
            z.writestr("pages/extraPages.jsonl",json.dumps({"url":"https://taniecerotycznygdansk.pl/galeria.htm"}))
            if broken: payload=b"not-gzip"
            else:
                def response(url):
                    body=b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\n\r\nfixture"
                    head=(b"WARC/1.1\r\nWARC-Type: response\r\nWARC-Target-URI: "+url.encode()+b"\r\nContent-Length: "+str(len(body)).encode()+b"\r\n\r\n")
                    return head+body+b"\r\n\r\n"
                payload=gzip.compress(response("https://taniecerotycznygdansk.pl/grafik.htm")+response("https://taniecerotycznygdansk.pl/galeria.htm"))
            z.writestr("archive/data.warc.gz",payload)
            z.writestr("indexes/index.cdx.gz",gzip.compress(("com,taniecerotycznygdansk.pl)/ 20261230000000 "+json.dumps({"url":"https://taniecerotycznygdansk.pl/grafik.htm"})+"\n").encode()))
    def test_valid_wacz_passes_all_integrity_checks(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"valid.wacz";self.make_wacz(p)
            r=MOD.inspect(p)
            self.assertEqual(r["status"],"healthy")
            self.assertTrue(r["zipValid"] and r["crcValid"] and r["packageValid"])
            self.assertTrue(r["pagesFile"] and r["warcGzipValid"])
            self.assertEqual(r["uniquePages"],2)
            self.assertTrue(r["extraPagesFile"])
            self.assertTrue(r["indexValid"])
            self.assertEqual(r["crawlId"],"fixture-crawl-id")
            self.assertEqual(len(r["resourceHashes"]),2)
    def test_corrupt_warc_is_detected_even_when_zip_crc_is_valid(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"broken.wacz";self.make_wacz(p,True)
            r=MOD.inspect(p)
            self.assertEqual(r["status"],"failed")
            self.assertTrue(r["crcValid"])
            self.assertFalse(r["warcGzipValid"])
            self.assertTrue(any(x.startswith("invalid-warc-gzip:") for x in r["errors"]))
    def test_extracts_http_errors_from_warc_records(self):
        block=b"HTTP/1.1 404 Not Found\r\nContent-Type: image/png\r\n\r\nbroken"
        header=(b"WARC/1.1\r\nWARC-Type: response\r\n"
                b"WARC-Target-URI: https://taniecerotycznygdansk.pl/missing.png\r\n"
                b"Content-Length: "+str(len(block)).encode()+b"\r\n\r\n")
        rows=MOD.parse_warc_responses(header+block+b"\r\n\r\n")
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["status"],404)
        self.assertEqual(rows[0]["contentType"],"image/png")
        self.assertEqual(len(rows[0]["sha256"]),64)

    def test_detects_revisit_record_and_source_reference(self):
        header=(b"WARC/1.1\r\nWARC-Type: revisit\r\n"
                b"WARC-Target-URI: https://taniecerotycznygdansk.pl/old.htm\r\n"
                b"WARC-Refers-To: <urn:uuid:source-record>\r\n"
                b"WARC-Refers-To-Target-URI: https://taniecerotycznygdansk.pl/old.htm\r\n"
                b"WARC-Refers-To-Date: 2026-12-29T10:00:00Z\r\n"
                b"Content-Length: 0\r\n\r\n")
        rows=MOD.parse_warc_responses(header+b"\r\n")
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["recordType"],"revisit")
        self.assertEqual(rows[0]["refersTo"],"<urn:uuid:source-record>")
    def test_resource_hashes_ignore_redirect_and_error_responses(self):
        def record(kind,url,status,body=b""):
            http=(f"HTTP/1.1 {status} Fixture\\r\\nContent-Type: text/html\\r\\n\\r\\n".encode()+body)
            header=(b"WARC/1.1\\r\\nWARC-Type: response\\r\\nWARC-Target-URI: "+url.encode()+
                    b"\\r\\nWARC-Date: 2026-12-30T10:00:00Z\\r\\nContent-Length: "+
                    str(len(http)).encode()+b"\\r\\n\\r\\n")
            return header+http+b"\\r\\n\\r\\n"
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"responses.wacz"
            with zipfile.ZipFile(p,"w") as z:
                z.writestr("datapackage.json",json.dumps({"profile":"data-package"}))
                z.writestr("pages/pages.jsonl",json.dumps({"url":"https://taniecerotycznygdansk.pl/grafik.htm"}))
                payload=record("response","https://taniecerotycznygdansk.pl/redirect",302)+record("response","https://taniecerotycznygdansk.pl/missing.png",404,b"missing")
                z.writestr("archive/data.warc.gz",gzip.compress(payload))
            result=MOD.inspect(p)
            self.assertEqual(result["httpStatusCounts"],{"302":1,"404":1})
            self.assertEqual(result["httpErrorResponses"],1)
            self.assertEqual(result["resourceHashes"],{})

    def test_missing_archive_is_not_reported_as_healthy(self):
        with tempfile.TemporaryDirectory() as d:
            r=MOD.inspect(Path(d)/"missing.wacz")
            self.assertEqual(r["status"],"failed")
            self.assertIn("missing-file",r["errors"])
if __name__=="__main__": unittest.main(verbosity=2)
