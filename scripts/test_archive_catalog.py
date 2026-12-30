#!/usr/bin/env python3
"""Regression tests for extracting timestamps and page history from WACZ."""
import importlib.util
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
SPEC=importlib.util.spec_from_file_location("build_archive_catalog",ROOT/"scripts/build_archive_catalog.py")
MODULE=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

class ArchiveCatalogTests(unittest.TestCase):
    def test_extracts_capture_time_page_urls_and_daily_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp); archives=base/"archives"; audits=archives/"audits"
            audits.mkdir(parents=True)
            name="taniecerotycznygdansk-2026-12-30-51.wacz"
            with zipfile.ZipFile(archives/name,"w") as zf:
                zf.writestr("pages/pages.jsonl","\n".join([
                    json.dumps({"url":"https://taniecerotycznygdansk.pl/grafik.htm","ts":"2026-12-30T11:00:02Z"}),
                    json.dumps({"url":"https://taniecerotycznygdansk.pl/galeria.htm","ts":"2026-12-30T11:00:08Z"}),
                    json.dumps({"url":"https://other.example/x","ts":"2026-12-30T11:00:09Z"})
                ]))
            (archives/"index.json").write_text(json.dumps([{"date":"2026-12-30","name":name,"size":123}]),encoding="utf-8")
            (audits/"page-audit-2026-12-30.json").write_text(json.dumps({
                "audit_available":True,"complete":True,"captured_count":16,"discovered_count":16,
                "retryable_missing_count":0,"skipped_count":0
            }),encoding="utf-8")
            with patch.object(MODULE,"ARCHIVES",archives),patch.object(MODULE,"INDEX",archives/"index.json"),patch.object(MODULE,"AUDITS",audits):
                MODULE.main()
            data=json.loads((archives/"catalog.json").read_text(encoding="utf-8"))
            self.assertEqual(data["snapshotCount"],1)
            item=data["snapshots"][0]
            self.assertEqual(item["capturedAt"],"2026-12-30T11:00:02Z")
            self.assertEqual(item["captureEndedAt"],"2026-12-30T11:00:08Z")
            self.assertEqual(item["pageCount"],2)
            self.assertTrue(item["auditComplete"])
            self.assertEqual(item["auditScope"],"day")

    def test_resource_hashes_include_verified_revisit_dependencies(self):
        with tempfile.TemporaryDirectory() as tmp:
            archives=Path(tmp)/"archives";audits=archives/"audits";manifests=archives/"replay-manifests"
            audits.mkdir(parents=True);manifests.mkdir(parents=True)
            main_name="taniecerotycznygdansk-2026-12-29.wacz"
            source_name="taniecerotycznygdansk-2026-12-29-source-6.wacz"
            for name in (main_name,source_name):
                with zipfile.ZipFile(archives/name,"w") as zf:
                    zf.writestr("pages/pages.jsonl",json.dumps({"url":"https://taniecerotycznygdansk.pl/grafik.htm","ts":"2026-12-29T20:00:00Z"}))
            (archives/"index.json").write_text(json.dumps([
                {"date":"2026-12-29","name":main_name,"size":100},
                {"date":"2026-12-29","name":source_name,"size":200}
            ]),encoding="utf-8")
            (archives/"quality-report.json").write_text(json.dumps({"snapshots":[
                {"name":main_name,"resourceHashes":{"https://example.test/shared":"primary","https://example.test/main":"main"}},
                {"name":source_name,"resourceHashes":{"https://example.test/shared":"source","https://example.test/dependency":"dependency"}}
            ]}),encoding="utf-8")
            (manifests/(main_name+".json")).write_text(json.dumps({"resources":[
                {"name":main_name},{"name":source_name}
            ]}),encoding="utf-8")
            with patch.object(MODULE,"ARCHIVES",archives),patch.object(MODULE,"INDEX",archives/"index.json"),patch.object(MODULE,"AUDITS",audits):
                MODULE.main()
            data=json.loads((archives/"catalog.json").read_text(encoding="utf-8"))
            item=next(x for x in data["snapshots"] if x["name"]==main_name)
            self.assertEqual(item["ownResourceHashes"],{
                "https://example.test/shared":"primary","https://example.test/main":"main"
            })
            self.assertEqual(item["resourceHashes"],{
                "https://example.test/shared":"primary",
                "https://example.test/main":"main",
                "https://example.test/dependency":"dependency"
            })
            self.assertEqual(item["replayDependencies"],[source_name])

    def test_missing_or_corrupt_wacz_does_not_invent_timestamp(self):
        with tempfile.TemporaryDirectory() as tmp:
            archives=Path(tmp)/"archives";(archives/"audits").mkdir(parents=True)
            name="taniecerotycznygdansk-2026-12-30-52.wacz"
            (archives/"index.json").write_text(json.dumps([{"date":"2026-12-30","name":name,"size":99}]),encoding="utf-8")
            with patch.object(MODULE,"ARCHIVES",archives),patch.object(MODULE,"INDEX",archives/"index.json"),patch.object(MODULE,"AUDITS",archives/"audits"):
                MODULE.main()
            item=json.loads((archives/"catalog.json").read_text(encoding="utf-8"))["snapshots"][0]
            self.assertIsNone(item["capturedAt"])
            self.assertFalse(item["metadataAvailable"])
            self.assertIsNone(item["pageCount"])

if __name__=="__main__":
    unittest.main(verbosity=2)
