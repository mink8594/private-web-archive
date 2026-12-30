#!/usr/bin/env python3
import importlib.util, json, tempfile, unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SPEC=importlib.util.spec_from_file_location("wayback_staging",ROOT/"scripts/wayback_staging.py")
MOD=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(MOD)

class WaybackStagingTests(unittest.TestCase):
    def write_source(self, root):
        data={"ok":True,"source":"Internet Archive Wayback CDX","retrievedAtUtc":"2026-12-30T15:25:26Z",
              "recordCount":3,"htmlRecordCount":2,"query":{"matchType":"domain"},
              "records":[
                {"timestamp":"20240304110000","original":"https://taniecerotycznygdansk.pl/","mimetype":"text/html","statuscode":"200","digest":"A"},
                {"timestamp":"20240304120000","original":"https://taniecerotycznygdansk.pl/grafik.htm","mimetype":"text/html","statuscode":"200","digest":"B"},
                {"timestamp":"20240304121000","original":"https://taniecerotycznygdansk.pl/a.jpg","mimetype":"image/jpeg","statuscode":"200","digest":"C"}]}
        path=root/"cdx.json";path.write_text(json.dumps(data),encoding="utf-8");return path
    def test_builds_day_manifest_without_calling_it_atomic(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source=self.write_source(root)
            result=MOD.build(source,["20240304"])
            self.assertEqual(result["candidateCount"],1)
            item=result["candidates"][0]
            self.assertEqual(item["uniqueSuccessfulHtmlUrlCount"],2)
            self.assertEqual(item["recordCount"],3)
            self.assertFalse(item["atomicSnapshot"])
            self.assertFalse(item["waczBuilt"])
            self.assertEqual(item["acquisitionStatus"],"blocked-payload-not-retrieved")
    def test_rejects_out_of_scope_or_malformed_cdx_rows(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source=self.write_source(root)
            data=json.loads(source.read_text())
            data["records"].append({"timestamp":"20240304120000","original":"https://evil.example/","mimetype":"text/html","statuscode":"200"})
            source.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError,"invalid/out-of-scope"):
                MOD.build(source,["20240304"])
    def test_requires_successful_cdx_source_report(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source=self.write_source(root)
            data=json.loads(source.read_text());data["ok"]=False;source.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError,"ok=true"):
                MOD.build(source,["20240304"])
    def test_accepts_raw_cdx_json_array(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            source=root/"raw.json"
            source.write_text(json.dumps([
                ["timestamp","original","mimetype","statuscode","digest","length"],
                ["20240304110000","https://taniecerotycznygdansk.pl/","text/html","200","A","100"]
            ]),encoding="utf-8")
            result=MOD.build(source,["20240304"])
            self.assertEqual(result["source"]["recordCount"],1)
            self.assertEqual(result["candidates"][0]["uniqueSuccessfulHtmlUrlCount"],1)

    def test_rejects_impossible_calendar_date_and_omits_empty_day(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source=self.write_source(root)
            with self.assertRaisesRegex(ValueError,"calendar date"):
                MOD.build(source,["20241340"])
            result=MOD.build(source,["20240305"])
            self.assertEqual(result["candidateCount"],0)

    def test_ignores_malformed_catalog_page_collection_safely(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source=self.write_source(root)
            catalog=root/"catalog.json"
            catalog.write_text(json.dumps({"snapshots":[{"name":"broken.wacz","pages":"not-a-list"}]}))
            result=MOD.build(source,["20240304"],catalog)
            self.assertEqual(result["candidates"][0]["overlapWithCurrentArchiveUrls"],0)

    def test_existing_catalog_overlap_is_url_only_not_claimed_digest_identity(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source=self.write_source(root)
            catalog=root/"catalog.json"
            catalog.write_text(json.dumps({"snapshots":[{"name":"existing.wacz","pages":["https://taniecerotycznygdansk.pl/"]}]}))
            item=MOD.build(source,["20240304"],catalog)["candidates"][0]
            self.assertEqual(item["overlapWithCurrentArchiveUrls"],1)
            self.assertEqual(item["overlapUrls"],["https://taniecerotycznygdansk.pl/"])
            self.assertNotIn("digestMatch",item)

if __name__=="__main__": unittest.main(verbosity=2)
