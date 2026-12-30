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
            z.writestr("pages/pages.jsonl",json.dumps({"url":"https://taniecerotycznygdansk.pl/grafik.htm"}))\n            z.writestr("pages/extraPages.jsonl",json.dumps({"url":"https://taniecerotycznygdansk.pl/galeria.htm"}))
            payload=b"not-gzip" if broken else gzip.compress(b"HTTP/1.1 200 OK\\r\\n\\r\\nfixture")
            z.writestr("archive/data.warc.gz",payload)
            z.writestr("indexes/index.cdxj","")
    def test_valid_wacz_passes_all_integrity_checks(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"valid.wacz";self.make_wacz(p)
            r=MOD.inspect(p)
            self.assertEqual(r["status"],"healthy")
            self.assertTrue(r["zipValid"] and r["crcValid"] and r["packageValid"])
            self.assertTrue(r["pagesFile"] and r["warcGzipValid"])
            self.assertEqual(r["uniquePages"],2)\n            self.assertTrue(r["extraPagesFile"])
    def test_corrupt_warc_is_detected_even_when_zip_crc_is_valid(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"broken.wacz";self.make_wacz(p,True)
            r=MOD.inspect(p)
            self.assertEqual(r["status"],"failed")
            self.assertTrue(r["crcValid"])
            self.assertFalse(r["warcGzipValid"])
            self.assertTrue(any(x.startswith("invalid-warc-gzip:") for x in r["errors"]))
    def test_missing_archive_is_not_reported_as_healthy(self):
        with tempfile.TemporaryDirectory() as d:
            r=MOD.inspect(Path(d)/"missing.wacz")
            self.assertEqual(r["status"],"failed")
            self.assertIn("missing-file",r["errors"])
if __name__=="__main__": unittest.main(verbosity=2)
