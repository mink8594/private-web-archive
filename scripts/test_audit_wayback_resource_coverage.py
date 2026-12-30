#!/usr/bin/env python3
import csv,gzip,importlib.util,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SPEC=importlib.util.spec_from_file_location("audit_wayback_resource_coverage",ROOT/"scripts/audit_wayback_resource_coverage.py")
MOD=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(MOD)

class ResourceCoverageTests(unittest.TestCase):
    def make_fixture(self,root,include_image=True):
        html=b'<html><img src="logo.gif" style><a href="other.htm">other</a><img src="https://outside.example/x.png"></html>'
        compressed=gzip.compress(html)
        (root/"page.body").write_bytes(compressed)
        (root/"page.headers").write_text("HTTP/2 200 OK\r\ncontent-encoding: gzip\r\n\r\n")
        rows=[{"label":"page","timestamp":"20230830201303","original":"https://taniecerotycznygdansk.pl/index.htm","expected_digest":"x","http_status":"200","content_type":"text/html","bytes":str(len(compressed)),"sha256":"x","memento_datetime":"Wed, 30 Aug 2023 20:13:03 GMT","result":"ok","mimetype":"text/html"}]
        if include_image:
            (root/"image.body").write_bytes(b"GIF89a")
            (root/"image.headers").write_text("HTTP/2 200 OK\r\ncontent-type: image/gif\r\n\r\n")
            rows.append({"label":"image","timestamp":"20230830201304","original":"https://taniecerotycznygdansk.pl/logo.gif","expected_digest":"y","http_status":"200","content_type":"image/gif","bytes":"6","sha256":"y","memento_datetime":"Wed, 30 Aug 2023 20:13:04 GMT","result":"ok","mimetype":"image/gif"})
        report=root/"report.tsv"
        with report.open("w",encoding="utf-8",newline="") as stream:
            writer=csv.DictWriter(stream,fieldnames=rows[0].keys(),delimiter="\t")
            writer.writeheader();writer.writerows(rows)
        return report

    def test_detects_missing_same_origin_resource_and_ignores_links(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);report=self.make_fixture(root,False)
            result=MOD.audit(report,root)
            self.assertEqual(result["missingReferenceCount"],1)
            self.assertTrue(result["missingReferences"][0]["resource"].endswith("/logo.gif"))

    def test_detects_images_preloaded_from_inline_event_handlers(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);report=self.make_fixture(root,True)
            body=b"<html><body onload=\"FP_preloadImgs('button3.jpg')\"></body></html>"
            (root/"page.body").write_bytes(gzip.compress(body))
            result=MOD.audit(report,root)
            self.assertEqual(result["missingReferenceCount"],1)
            self.assertTrue(result["missingReferences"][0]["resource"].endswith("/button3.jpg"))

    def test_srcset_parser_preserves_data_urls_and_extracts_real_candidates(self):
        refs=MOD.parse_srcset("data:image/png;base64,AAAA 1x, /images/real.jpg 2x")
        self.assertIn("data:image/png;base64,AAAA",refs)
        self.assertIn("/images/real.jpg",refs)
        self.assertEqual(len(refs),2)

    def test_html_parser_discovers_social_preview_and_svg_resources(self):
        parser=MOD.ResourceParser()
        parser.feed('<meta property="og:image" content="/social.jpg"><svg><image xlink:href="/vector-image.png"></image></svg><input type="image" src="/submit.gif">')
        self.assertIn("/social.jpg",parser.refs)
        self.assertIn("/vector-image.png",parser.refs)
        self.assertIn("/submit.gif",parser.refs)

    def test_audits_external_svg_document_references(self):
        row={"http_status":"200","mimetype":"image/svg+xml","content_type":"image/svg+xml","original":"https://taniecerotycznygdansk.pl/icons/sprite.svg"}
        self.assertEqual(MOD.document_kind(row),"svg")
        refs=MOD.extract_references("svg",'<svg><image href="photo.png"/><use xlink:href="other.svg#shape"/></svg>')
        self.assertIn("photo.png",refs)
        self.assertIn("other.svg#shape",refs)

    def test_scans_inline_css_and_script_resource_literals(self):
        parser=MOD.ResourceParser()
        parser.feed('<style>.hero{background:url("css-bg.jpg")}</style><script>var icon="js-icon.gif";</script>')
        self.assertIn("css-bg.jpg",parser.refs)
        self.assertIn("js-icon.gif",parser.refs)

    def test_treats_exact_origin_404_as_archived_not_missing(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);report=self.make_fixture(root,False)
            body=b"<html><body onload=\"FP_preloadImgs('button3.jpg')\"></body></html>"
            (root/"page.body").write_bytes(gzip.compress(body))
            (root/"notfound.body").write_bytes(b"historical 404 response")
            (root/"notfound.headers").write_text("HTTP/2 200 OK\r\nX-Archive-Orig-Status: 404 Not Found\r\n")
            with report.open(encoding="utf-8",newline="") as stream:
                rows=list(csv.DictReader(stream,delimiter="\t"))
            row=dict(rows[0]);row.update({"label":"notfound","timestamp":"20230830201316","original":"https://taniecerotycznygdansk.pl/button3.jpg","http_status":"404","content_type":"text/html","mimetype":"text/html"})
            rows.append(row)
            with report.open("w",encoding="utf-8",newline="") as stream:
                writer=csv.DictWriter(stream,fieldnames=rows[0].keys(),delimiter="\t")
                writer.writeheader();writer.writerows(rows)
            result=MOD.audit(report,root)
            self.assertTrue(result["complete"])
            self.assertEqual(result["missingReferenceCount"],0)
            self.assertEqual(result["knownNotFoundReferenceCount"],1)

    def test_malformed_resource_url_is_reported_and_fails_closed(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);report=self.make_fixture(root,True)
            body=b'<html><img src="http://[invalid"></html>'
            (root/"page.body").write_bytes(gzip.compress(body))
            result=MOD.audit(report,root)
            self.assertFalse(result["complete"])
            self.assertEqual(result["invalidReferenceCount"],1)
            self.assertEqual(result["invalidReferences"][0]["resource"],"http://[invalid")

    def test_passes_when_same_origin_resource_is_present(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);report=self.make_fixture(root,True)
            result=MOD.audit(report,root)
            self.assertTrue(result["complete"])
            self.assertEqual(result["sameOriginResourceReferenceCount"],1)
            self.assertEqual(result["externalReferenceCount"],1)

    def test_recursively_scans_captured_css_and_javascript_assets(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);report=self.make_fixture(root,True)
            (root/"style.body").write_text('@import "nested.css"; .hero{background:url(bg.jpg)}',encoding="utf-8")
            (root/"style.headers").write_text("HTTP/2 200 OK\r\nContent-Type: text/css\r\n")
            (root/"script.body").write_text('const icon = "script-icon.gif";',encoding="utf-8")
            (root/"script.headers").write_text("HTTP/2 200 OK\r\nContent-Type: application/javascript\r\n")
            with report.open(encoding="utf-8",newline="") as stream:
                rows=list(csv.DictReader(stream,delimiter="\t"))
            for label,url,ctype,mime in [
                ("style","https://taniecerotycznygdansk.pl/css/site.css","text/css","text/css"),
                ("script","https://taniecerotycznygdansk.pl/js/site.js","application/javascript","application/javascript"),
            ]:
                row=dict(rows[0]);row.update({"label":label,"original":url,"content_type":ctype,"mimetype":mime})
                rows.append(row)
            with report.open("w",encoding="utf-8",newline="") as stream:
                writer=csv.DictWriter(stream,fieldnames=rows[0].keys(),delimiter="\t")
                writer.writeheader();writer.writerows(rows)
            result=MOD.audit(report,root)
            missing={item["resource"] for item in result["missingReferences"]}
            self.assertIn("https://taniecerotycznygdansk.pl/css/nested.css",missing)
            self.assertIn("https://taniecerotycznygdansk.pl/css/bg.jpg",missing)
            self.assertIn("https://taniecerotycznygdansk.pl/css/nested.css",missing)
            self.assertIn("https://taniecerotycznygdansk.pl/js/script-icon.gif",missing)
            self.assertEqual(result["cssDocumentCount"],1)
            self.assertEqual(result["javascriptDocumentCount"],1)

    def test_requires_asset_capture_within_referring_page_time_window(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);report=self.make_fixture(root,True)
            with report.open(encoding="utf-8",newline="") as stream:
                rows=list(csv.DictReader(stream,delimiter="\t"))
            rows[1]["timestamp"]="20230831120000"
            with report.open("w",encoding="utf-8",newline="") as stream:
                writer=csv.DictWriter(stream,fieldnames=rows[0].keys(),delimiter="\t")
                writer.writeheader();writer.writerows(rows)
            strict=MOD.audit(report,root,max_delta_days=0)
            relaxed=MOD.audit(report,root,max_delta_days=1)
            self.assertEqual(strict["missingReferenceCount"],1)
            self.assertFalse(strict["complete"])
            self.assertEqual(relaxed["missingReferenceCount"],0)
            self.assertTrue(relaxed["complete"])


    def test_accepts_verified_resource_capture_within_ten_year_window(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);report=self.make_fixture(root,True)
            with report.open(encoding="utf-8",newline="") as stream:
                rows=list(csv.DictReader(stream,delimiter="\t"))
            rows[1]["timestamp"]="20180830201304"
            with report.open("w",encoding="utf-8",newline="") as stream:
                writer=csv.DictWriter(stream,fieldnames=rows[0].keys(),delimiter="\t")
                writer.writeheader();writer.writerows(rows)
            result=MOD.audit(report,root,max_delta_days=3650)
            self.assertEqual(result["missingReferenceCount"],0)
            self.assertTrue(result["complete"])

if __name__=="__main__":unittest.main(verbosity=2)
