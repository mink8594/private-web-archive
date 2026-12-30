#!/usr/bin/env python3
import importlib.util
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SPEC=importlib.util.spec_from_file_location("verify_wacz_page_coverage",ROOT/"scripts/verify_wacz_page_coverage.py")
MOD=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(MOD)

class WaczPageCoverageTests(unittest.TestCase):
    def make_files(self,root,pages):
        wacz=root/"sample.wacz"
        with zipfile.ZipFile(wacz,"w") as archive:
            archive.writestr("datapackage.json",json.dumps({"profile":"data-package"}))
            archive.writestr("pages/pages.jsonl","".join(json.dumps({"url":url,"ts":"2026-12-30T12:00:00Z"})+"\n" for url in pages))
        audit=root/"audit.json"
        audit.write_text(json.dumps({"captured_urls":[
            "https://taniecerotycznygdansk.pl/stronaglowna.htm",
            "https://taniecerotycznygdansk.pl/grafik.htm",
        ],"missing_required_seeds":[]}),encoding="utf-8")
        return wacz,audit

    def test_exact_page_set_matches_audit(self):
        with tempfile.TemporaryDirectory() as d:
            wacz,audit=self.make_files(Path(d),[
                "https://taniecerotycznygdansk.pl/stronaglowna.htm",
                "https://taniecerotycznygdansk.pl/grafik.htm",
            ])
            result=MOD.verify(wacz,audit)
            self.assertTrue(result["matchedAudit"])
            self.assertEqual(result["pageCount"],2)

    def test_missing_audited_page_fails_closed(self):
        with tempfile.TemporaryDirectory() as d:
            wacz,audit=self.make_files(Path(d),["https://taniecerotycznygdansk.pl/stronaglowna.htm"])
            with self.assertRaisesRegex(ValueError,"differs from audited collection"):
                MOD.verify(wacz,audit)

    def test_unexpected_external_page_fails_closed(self):
        with tempfile.TemporaryDirectory() as d:
            wacz,audit=self.make_files(Path(d),[
                "https://taniecerotycznygdansk.pl/stronaglowna.htm",
                "https://taniecerotycznygdansk.pl/grafik.htm",
                "https://outside.example/page.htm",
            ])
            with self.assertRaisesRegex(ValueError,"out-of-scope"):
                MOD.verify(wacz,audit)

    def test_missing_required_seed_fails_closed(self):
        with tempfile.TemporaryDirectory() as d:
            wacz,audit=self.make_files(Path(d),[
                "https://taniecerotycznygdansk.pl/stronaglowna.htm",
                "https://taniecerotycznygdansk.pl/grafik.htm",
            ])
            report=json.loads(audit.read_text())
            report["missing_required_seeds"]=["https://taniecerotycznygdansk.pl/grafik.htm"]
            audit.write_text(json.dumps(report),encoding="utf-8")
            with self.assertRaisesRegex(ValueError,"required seed"):
                MOD.verify(wacz,audit)

    def test_custom_port_and_malformed_site_url_are_rejected(self):
        for url in (
            "https://taniecerotycznygdansk.pl:8443/page.htm",
            "https://taniecerotycznygdansk.pl:bad/page.htm",
            "https://taniecerotycznygdansk.pl/[invalid",
        ):
            with self.subTest(url=url):
                with self.assertRaisesRegex(ValueError,"invalid|out-of-scope"):
                    MOD.normalized_site_url(url)

if __name__=="__main__":
    unittest.main(verbosity=2)
