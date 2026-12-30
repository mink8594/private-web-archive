#!/usr/bin/env python3
"""Tests for WACZ ZIP, page metadata and WARC gzip integrity auditing."""
import importlib.util, json, tempfile, unittest, zipfile, gzip
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SPEC=importlib.util.spec_from_file_location("audit_wacz_quality",ROOT/"scripts/audit_wacz_quality.py")
MOD=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(MOD)
class WaczQualityTests(unittest.TestCase):
    def make_wacz(self,path,broken=False,include_crawl_ids=True,package_crawl_id=None,crawl_ids=None):
        with zipfile.ZipFile(path,"w") as z:
            package={"profile":"data-package"}
            if package_crawl_id is not None: package["crawlId"]=package_crawl_id
            z.writestr("datapackage.json",json.dumps(package))
            if include_crawl_ids:
                ids=crawl_ids if crawl_ids is not None else ["fixture-crawl-id"]
                z.writestr("crawlIds/crawlIds.txt","".join(value+"\n" for value in ids))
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
            self.assertEqual(r["crawlIds"],["fixture-crawl-id"])
            self.assertEqual(r["crawlIdSource"],"crawlIds-file")
            self.assertEqual(len(r["resourceHashes"]),2)
    def test_applies_explicit_index_crawl_id_when_wacz_has_no_crawl_id_file(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"without-crawl-id.wacz";self.make_wacz(p,include_crawl_ids=False)
            result=MOD.inspect(p)
            self.assertIsNone(result["crawlId"])
            MOD.apply_index_crawl_id(result,{"crawlId":"taniecerotycznygdansk-2026-12-30-91"})
            self.assertEqual(result["crawlId"],"taniecerotycznygdansk-2026-12-30-91")
            self.assertEqual(result["indexedCrawlId"],"taniecerotycznygdansk-2026-12-30-91")
            self.assertEqual(result["crawlIdSource"],"archive-index")
            self.assertEqual(result["crawlIds"],[])

    def test_rejects_index_crawl_id_that_conflicts_with_wacz_crawl_ids(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"conflict.wacz";self.make_wacz(p)
            result=MOD.inspect(p)
            MOD.apply_index_crawl_id(result,{"crawlId":"different-crawl-id"})
            self.assertIn("index-crawl-id-not-present-in-wacz-crawlIds",result["errors"])
            self.assertEqual(result["status"],"failed")

    def test_does_not_guess_one_id_from_multiple_crawl_ids(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"multi-crawl.wacz"
            self.make_wacz(p,crawl_ids=["crawl-one","crawl-two"])
            result=MOD.inspect(p)
            self.assertIsNone(result["crawlId"])
            self.assertEqual(result["crawlIds"],["crawl-one","crawl-two"])
            self.assertIn("ambiguous-crawlIds",result["warnings"])
            MOD.apply_index_crawl_id(result,{"crawlId":"crawl-two"})
            self.assertEqual(result["crawlId"],"crawl-two")
            self.assertEqual(result["status"],"healthy-with-warnings")

    def test_rejects_filesystem_path_as_datapackage_crawl_id(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"bad-crawl-id.wacz"
            self.make_wacz(p,include_crawl_ids=False,package_crawl_id="/work/archives/source.wacz")
            result=MOD.inspect(p)
            self.assertIn("invalid-datapackage-crawlId",result["errors"])
            self.assertEqual(result["status"],"failed")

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
        crlf=bytes([13,10])
        def record(url,status,body=b""):
            http=b"HTTP/1.1 "+str(status).encode()+b" Fixture"+crlf+b"Content-Type: text/html"+crlf+crlf+body
            header=crlf.join([
                b"WARC/1.1",b"WARC-Type: response",b"WARC-Target-URI: "+url.encode(),
                b"WARC-Date: 2026-12-30T10:00:00Z",b"Content-Length: "+str(len(http)).encode()
            ])+crlf+crlf
            return header+http+crlf+crlf
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"responses.wacz"
            with zipfile.ZipFile(p,"w") as z:
                z.writestr("datapackage.json",json.dumps({"profile":"data-package"}))
                z.writestr("pages/pages.jsonl",json.dumps({"url":"https://taniecerotycznygdansk.pl/grafik.htm"}))
                payload=record("https://taniecerotycznygdansk.pl/redirect",302)+record("https://taniecerotycznygdansk.pl/missing.png",404,b"missing")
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
