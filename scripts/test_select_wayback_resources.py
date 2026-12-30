#!/usr/bin/env python3
import csv,importlib.util,json,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SPEC=importlib.util.spec_from_file_location("select_wayback_resources",ROOT/"scripts/select_wayback_resources.py")
MOD=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(MOD)

class SelectWaybackResourcesTests(unittest.TestCase):
    def test_selects_nearest_capture_and_prefers_200_on_equal_distance(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            cdx={"ok":True,"records":[
                {"timestamp":"20240303120000","original":"https://taniecerotycznygdansk.pl/logo.gif","statuscode":"200","mimetype":"image/gif","digest":"A"*32},
                {"timestamp":"20240305120000","original":"https://taniecerotycznygdansk.pl/logo.gif","statuscode":"404","mimetype":"text/html","digest":"B"*32},
            ]}
            (root/"cdx.json").write_text(json.dumps(cdx),encoding="utf-8")
            (root/"coverage.json").write_text(json.dumps({"missingReferences":[{"page":"https://taniecerotycznygdansk.pl/","resource":"https://taniecerotycznygdansk.pl/logo.gif"}]}),encoding="utf-8")
            with (root/"pages.tsv").open("w",encoding="utf-8",newline="") as stream:
                writer=csv.DictWriter(stream,fieldnames=["label","timestamp","original"],delimiter="\t")
                writer.writeheader();writer.writerow({"label":"page-0","timestamp":"20240304120000","original":"https://taniecerotycznygdansk.pl/"})
            result=MOD.select(root/"cdx.json",root/"coverage.json",root/"pages.tsv",90)
            self.assertEqual(result["selectedResourceCount"],1)
            self.assertEqual(result["resources"][0]["http_status"],"200")
            self.assertEqual(result["unresolvedCount"],0)
    def test_reports_resources_without_a_nearby_capture_as_unresolved(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/"cdx.json").write_text(json.dumps({"ok":True,"records":[]}),encoding="utf-8")
            (root/"coverage.json").write_text(json.dumps({"missingReferences":[{"page":"https://taniecerotycznygdansk.pl/","resource":"https://taniecerotycznygdansk.pl/missing.gif"}]}),encoding="utf-8")
            with (root/"pages.tsv").open("w",encoding="utf-8",newline="") as stream:
                writer=csv.DictWriter(stream,fieldnames=["label","timestamp","original"],delimiter="\t")
                writer.writeheader();writer.writerow({"label":"page-0","timestamp":"20240304120000","original":"https://taniecerotycznygdansk.pl/"})
            result=MOD.select(root/"cdx.json",root/"coverage.json",root/"pages.tsv",30)
            self.assertEqual(result["selectedResourceCount"],0)
            self.assertEqual(result["unresolvedCount"],1)

    def test_selects_distinct_asset_versions_for_pages_captured_at_different_times(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            url="https://taniecerotycznygdansk.pl/logo.gif"
            cdx={"ok":True,"records":[
                {"timestamp":"20240304100000","original":url,"statuscode":"200","mimetype":"image/gif","digest":"A"*32},
                {"timestamp":"20240304120000","original":url,"statuscode":"200","mimetype":"image/gif","digest":"B"*32},
            ]}
            (root/"cdx.json").write_text(json.dumps(cdx),encoding="utf-8")
            (root/"coverage.json").write_text(json.dumps({"missingReferences":[
                {"page":"https://taniecerotycznygdansk.pl/early.htm","resource":url},
                {"page":"https://taniecerotycznygdansk.pl/late.htm","resource":url},
            ]}),encoding="utf-8")
            with (root/"pages.tsv").open("w",encoding="utf-8",newline="") as stream:
                writer=csv.DictWriter(stream,fieldnames=["label","timestamp","original"],delimiter="\t")
                writer.writeheader()
                writer.writerow({"label":"page-0","timestamp":"20240304100100","original":"https://taniecerotycznygdansk.pl/early.htm"})
                writer.writerow({"label":"page-1","timestamp":"20240304115900","original":"https://taniecerotycznygdansk.pl/late.htm"})
            result=MOD.select(root/"cdx.json",root/"coverage.json",root/"pages.tsv",1)
            self.assertEqual(result["selectedResourceCount"],2)
            self.assertEqual({x["expected_digest"] for x in result["resources"]},{"A"*32,"B"*32})
            self.assertEqual(result["unresolvedCount"],0)

    def test_uses_each_exact_timestamp_when_same_page_url_has_multiple_captures(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);url="https://taniecerotycznygdansk.pl/logo.gif"
            (root/"cdx.json").write_text(json.dumps({"ok":True,"records":[
                {"timestamp":"20240304100000","original":url,"statuscode":"200","mimetype":"image/gif","digest":"A"*32},
                {"timestamp":"20240304120000","original":url,"statuscode":"200","mimetype":"image/gif","digest":"B"*32},
            ]}),encoding="utf-8")
            (root/"coverage.json").write_text(json.dumps({"missingReferences":[
                {"page":"https://taniecerotycznygdansk.pl/page.htm","resource":url,"referringTimestamp":"20240304100100"},
                {"page":"https://taniecerotycznygdansk.pl/page.htm","resource":url,"referringTimestamp":"20240304115900"},
            ]}),encoding="utf-8")
            with (root/"pages.tsv").open("w",encoding="utf-8",newline="") as stream:
                writer=csv.DictWriter(stream,fieldnames=["label","timestamp","original"],delimiter="\t")
                writer.writeheader();writer.writerow({"label":"page-0","timestamp":"20240304100100","original":"https://taniecerotycznygdansk.pl/page.htm"})
            result=MOD.select(root/"cdx.json",root/"coverage.json",root/"pages.tsv",1)
            self.assertEqual(result["selectedResourceCount"],2)
            self.assertEqual({x["expected_digest"] for x in result["resources"]},{"A"*32,"B"*32})
            self.assertEqual(result["unresolvedCount"],0)

    def test_uses_nested_css_capture_timestamp_instead_of_html_timestamp(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);url="https://taniecerotycznygdansk.pl/css/bg.jpg"
            (root/"cdx.json").write_text(json.dumps({"ok":True,"records":[
                {"timestamp":"20240304100000","original":url,"statuscode":"200","mimetype":"image/jpeg","digest":"A"*32},
                {"timestamp":"20240304120000","original":url,"statuscode":"200","mimetype":"image/jpeg","digest":"B"*32},
            ]}),encoding="utf-8")
            (root/"coverage.json").write_text(json.dumps({"missingReferences":[
                {"page":"https://taniecerotycznygdansk.pl/css/site.css","resource":url,"sourceType":"css","referringTimestamp":"20240304115900"},
            ]}),encoding="utf-8")
            with (root/"pages.tsv").open("w",encoding="utf-8",newline="") as stream:
                writer=csv.DictWriter(stream,fieldnames=["label","timestamp","original"],delimiter="\t")
                writer.writeheader();writer.writerow({"label":"page-0","timestamp":"20240304100100","original":"https://taniecerotycznygdansk.pl/index.htm"})
            result=MOD.select(root/"cdx.json",root/"coverage.json",root/"pages.tsv",1)
            self.assertEqual(result["selectedResourceCount"],1)
            self.assertEqual(result["resources"][0]["expected_digest"],"B"*32)
            self.assertEqual(result["resources"][0]["referringTimestamps"],["20240304115900"])

    def test_deduplicates_same_asset_capture_shared_by_multiple_pages(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            url="https://taniecerotycznygdansk.pl/logo.gif"
            (root/"cdx.json").write_text(json.dumps({"ok":True,"records":[
                {"timestamp":"20240304100000","original":url,"statuscode":"200","mimetype":"image/gif","digest":"A"*32}
            ]}),encoding="utf-8")
            (root/"coverage.json").write_text(json.dumps({"missingReferences":[
                {"page":"https://taniecerotycznygdansk.pl/a.htm","resource":url},
                {"page":"https://taniecerotycznygdansk.pl/b.htm","resource":url},
            ]}),encoding="utf-8")
            with (root/"pages.tsv").open("w",encoding="utf-8",newline="") as stream:
                writer=csv.DictWriter(stream,fieldnames=["label","timestamp","original"],delimiter="\t")
                writer.writeheader()
                writer.writerow({"label":"page-a","timestamp":"20240304100010","original":"https://taniecerotycznygdansk.pl/a.htm"})
                writer.writerow({"label":"page-b","timestamp":"20240304100020","original":"https://taniecerotycznygdansk.pl/b.htm"})
            result=MOD.select(root/"cdx.json",root/"coverage.json",root/"pages.tsv",1)
            self.assertEqual(result["selectedResourceCount"],1)
            self.assertEqual(result["resources"][0]["referringPages"],[
                "https://taniecerotycznygdansk.pl/a.htm",
                "https://taniecerotycznygdansk.pl/b.htm",
            ])


    def test_selects_http_capture_for_https_reference_as_explicit_scheme_alias(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);target="https://taniecerotycznygdansk.pl/logo.gif"
            source="http://taniecerotycznygdansk.pl/logo.gif"
            (root/"cdx.json").write_text(json.dumps({"ok":True,"records":[
                {"timestamp":"20240304115900","original":source,"statuscode":"200","mimetype":"image/gif","digest":"A"*32}
            ]}),encoding="utf-8")
            (root/"coverage.json").write_text(json.dumps({"missingReferences":[
                {"page":"https://taniecerotycznygdansk.pl/index.htm","resource":target,"referringTimestamp":"20240304120000"}
            ]}),encoding="utf-8")
            with (root/"pages.tsv").open("w",encoding="utf-8",newline="") as stream:
                writer=csv.DictWriter(stream,fieldnames=["label","timestamp","original"],delimiter="\t")
                writer.writeheader();writer.writerow({"label":"page-0","timestamp":"20240304120000","original":"https://taniecerotycznygdansk.pl/index.htm"})
            result=MOD.select(root/"cdx.json",root/"coverage.json",root/"pages.tsv",1)
            item=result["resources"][0]
            self.assertEqual(item["original"],target)
            self.assertEqual(item["capture_original"],source)
            self.assertEqual(item["captureMethod"],"scheme-alias")
            self.assertEqual(result["unresolvedCount"],0)

    def test_resolves_revisit_using_full_payload_with_matching_digest(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);url="https://taniecerotycznygdansk.pl/photo.jpg"
            digest="C"*32
            (root/"cdx.json").write_text(json.dumps({"ok":True,"records":[
                {"timestamp":"20211011203114","original":url,"statuscode":"200","mimetype":"image/jpeg","digest":digest},
                {"timestamp":"20220126110220","original":"https://taniecerotycznygdansk.pl/other-error.htm","statuscode":"404","mimetype":"text/html","digest":digest},
                {"timestamp":"20220126110226","original":url,"statuscode":"-","mimetype":"warc/revisit","digest":digest},
            ]}),encoding="utf-8")
            (root/"coverage.json").write_text(json.dumps({"missingReferences":[
                {"page":"https://taniecerotycznygdansk.pl/index.htm","resource":url,"referringTimestamp":"20220126110300"}
            ]}),encoding="utf-8")
            with (root/"pages.tsv").open("w",encoding="utf-8",newline="") as stream:
                writer=csv.DictWriter(stream,fieldnames=["label","timestamp","original"],delimiter="\t")
                writer.writeheader();writer.writerow({"label":"page-0","timestamp":"20220126110300","original":"https://taniecerotycznygdansk.pl/index.htm"})
            result=MOD.select(root/"cdx.json",root/"coverage.json",root/"pages.tsv",1)
            item=result["resources"][0]
            self.assertEqual(item["timestamp"],"20220126110226")
            self.assertEqual(item["http_status"],"200")
            self.assertEqual(item["mimetype"],"image/jpeg")
            self.assertEqual(item["captureMethod"],"revisit")

    def test_does_not_select_revisit_without_a_matching_full_payload(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);url="https://taniecerotycznygdansk.pl/missing.gif"
            (root/"cdx.json").write_text(json.dumps({"ok":True,"records":[
                {"timestamp":"20240304115900","original":url,"statuscode":"-","mimetype":"warc/revisit","digest":"D"*32}
            ]}),encoding="utf-8")
            (root/"coverage.json").write_text(json.dumps({"missingReferences":[
                {"page":"https://taniecerotycznygdansk.pl/index.htm","resource":url,"referringTimestamp":"20240304120000"}
            ]}),encoding="utf-8")
            with (root/"pages.tsv").open("w",encoding="utf-8",newline="") as stream:
                writer=csv.DictWriter(stream,fieldnames=["label","timestamp","original"],delimiter="\t")
                writer.writeheader();writer.writerow({"label":"page-0","timestamp":"20240304120000","original":"https://taniecerotycznygdansk.pl/index.htm"})
            result=MOD.select(root/"cdx.json",root/"coverage.json",root/"pages.tsv",1)
            self.assertEqual(result["selectedResourceCount"],0)
            self.assertEqual(result["unresolved"][0]["reason"],"unresolved-revisit-payload")

    def test_supports_ten_year_resource_window(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);url="https://taniecerotycznygdansk.pl/old.gif"
            (root/"cdx.json").write_text(json.dumps({"ok":True,"records":[
                {"timestamp":"20180304120000","original":url,"statuscode":"200","mimetype":"image/gif","digest":"E"*32}
            ]}),encoding="utf-8")
            (root/"coverage.json").write_text(json.dumps({"missingReferences":[
                {"page":"https://taniecerotycznygdansk.pl/index.htm","resource":url,"referringTimestamp":"20240304120000"}
            ]}),encoding="utf-8")
            with (root/"pages.tsv").open("w",encoding="utf-8",newline="") as stream:
                writer=csv.DictWriter(stream,fieldnames=["label","timestamp","original"],delimiter="\t")
                writer.writeheader();writer.writerow({"label":"page-0","timestamp":"20240304120000","original":"https://taniecerotycznygdansk.pl/index.htm"})
            result=MOD.select(root/"cdx.json",root/"coverage.json",root/"pages.tsv",3650)
            self.assertEqual(result["selectedResourceCount"],1)
            self.assertEqual(result["resources"][0]["timestamp"],"20180304120000")


    def test_selects_www_capture_for_bare_host_reference(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);target="https://taniecerotycznygdansk.pl/logo.gif"
            source="https://www.taniecerotycznygdansk.pl/logo.gif"
            (root/"cdx.json").write_text(json.dumps({"ok":True,"records":[
                {"timestamp":"20240304115900","original":source,"statuscode":"200","mimetype":"image/gif","digest":"F"*32}
            ]}),encoding="utf-8")
            (root/"coverage.json").write_text(json.dumps({"missingReferences":[
                {"page":"https://taniecerotycznygdansk.pl/index.htm","resource":target,"referringTimestamp":"20240304120000"}
            ]}),encoding="utf-8")
            with (root/"pages.tsv").open("w",encoding="utf-8",newline="") as stream:
                writer=csv.DictWriter(stream,fieldnames=["label","timestamp","original"],delimiter="\t")
                writer.writeheader();writer.writerow({"label":"page-0","timestamp":"20240304120000","original":"https://taniecerotycznygdansk.pl/index.htm"})
            result=MOD.select(root/"cdx.json",root/"coverage.json",root/"pages.tsv",1)
            item=result["resources"][0]
            self.assertEqual(item["original"],target)
            self.assertEqual(item["capture_original"],source)
            self.assertEqual(item["captureMethod"],"host-alias")


    def test_selects_case_variant_extension_capture_with_verified_digest(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);target="https://taniecerotycznygdansk.pl/rita1.jpg"
            source="http://www.taniecerotycznygdansk.pl/rita1.JPG"
            (root/"cdx.json").write_text(json.dumps({"ok":True,"records":[
                {"timestamp":"20190330153000","original":source,"statuscode":"200","mimetype":"image/jpeg","digest":"G"*32}
            ]}),encoding="utf-8")
            (root/"coverage.json").write_text(json.dumps({"missingReferences":[
                {"page":"https://taniecerotycznygdansk.pl/rita.htm","resource":target,"referringTimestamp":"20240304120000"}
            ]}),encoding="utf-8")
            with (root/"pages.tsv").open("w",encoding="utf-8",newline="") as stream:
                writer=csv.DictWriter(stream,fieldnames=["label","timestamp","original"],delimiter="\t")
                writer.writeheader();writer.writerow({"label":"page-0","timestamp":"20240304120000","original":"https://taniecerotycznygdansk.pl/rita.htm"})
            result=MOD.select(root/"cdx.json",root/"coverage.json",root/"pages.tsv",3650)
            item=result["resources"][0]
            self.assertEqual(item["original"],target)
            self.assertEqual(item["capture_original"],source)
            self.assertEqual(item["captureMethod"],"scheme+host+extension-case-alias")
if __name__=="__main__":unittest.main(verbosity=2)
