#!/usr/bin/env python3
import csv,importlib.util,tempfile,unittest,hashlib,base64
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SPEC=importlib.util.spec_from_file_location("validate_wayback_payloads",ROOT/"scripts/validate_wayback_payloads.py")
MOD=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(MOD)

class PayloadValidationTests(unittest.TestCase):
    def make_case(self,root,timestamp="20240304114339",body=b"historical html",memento="Mon, 04 Mar 2024 11:43:39 GMT",redirect=False):
        (root/"root.body").write_bytes(body)
        prefix="HTTP/2 302\r\nX-Archive-Redirect-Reason: found capture\r\n" if redirect else "HTTP/2 200 OK\r\n"
        headers=prefix+"Content-Type: text/html\r\nX-Archive-Orig-Content-Type: text/html\r\nX-Archive-Orig-Status: 200 OK\r\nMemento-Datetime: "+memento+"\r\n"
        (root/"root.headers").write_text(headers,encoding="latin-1")
        digest=base64.b32encode(hashlib.sha1(body).digest()).decode().rstrip("=")
        report=root/"report.tsv"
        with report.open("w",encoding="utf-8",newline="") as stream:
            writer=csv.DictWriter(stream,fieldnames=["label","timestamp","original","expected_digest","http_status","content_type","bytes","sha256","memento_datetime","result"],delimiter="\t")
            writer.writeheader()
            writer.writerow({"label":"root","timestamp":timestamp,"original":"https://taniecerotycznygdansk.pl/","expected_digest":digest,"http_status":"200","content_type":"text/html","memento_datetime":memento})
        return report

    def test_accepts_exact_capture_and_matching_cdx_digest(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);report=self.make_case(root)
            result=MOD.validate(report,root)
            self.assertEqual(result["verifiedCount"],1)
            self.assertEqual(result["rejectedCount"],0)

    def test_accepts_verified_binary_resource_mime(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);report=self.make_case(root,body=b"GIF89a fixture")
            with report.open(encoding="utf-8",newline="") as stream:
                rows=list(csv.DictReader(stream,delimiter="\t"))
            rows[0]["content_type"]="image/gif"
            (root/"root.headers").write_text(
                "HTTP/2 200 OK\r\nContent-Type: image/gif\r\nX-Archive-Orig-Content-Type: image/gif\r\nX-Archive-Orig-Status: 200 OK\r\nMemento-Datetime: Mon, 04 Mar 2024 11:43:39 GMT\r\n",
                encoding="latin-1",
            )
            with report.open("w",encoding="utf-8",newline="") as stream:
                writer=csv.DictWriter(stream,fieldnames=rows[0].keys(),delimiter="\t")
                writer.writeheader();writer.writerows(rows)
            result=MOD.validate(report,root)
            self.assertEqual(result["verifiedCount"],1)

    def test_accepts_exact_origin_404_when_cdx_and_memento_agree(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);report=self.make_case(root,body=b"historical not found body")
            (root/"root.headers").write_text(
                "HTTP/2 200 OK\r\nContent-Type: text/html\r\nX-Archive-Orig-Content-Type: text/html\r\nX-Archive-Orig-Status: 404 Not Found\r\nMemento-Datetime: Wed, 30 Aug 2023 20:13:16 GMT\r\n",
                encoding="latin-1",
            )
            with report.open(encoding="utf-8",newline="") as stream:
                rows=list(csv.DictReader(stream,delimiter="\t"))
            rows[0]["http_status"]="404"
            rows[0]["timestamp"]="20230830201316"
            rows[0]["memento_datetime"]="Wed, 30 Aug 2023 20:13:16 GMT"
            with report.open("w",encoding="utf-8",newline="") as stream:
                writer=csv.DictWriter(stream,fieldnames=rows[0].keys(),delimiter="\t")
                writer.writeheader();writer.writerows(rows)
            result=MOD.validate(report,root)
            self.assertEqual(result["verifiedCount"],1)
            self.assertEqual(result["rejectedCount"],0)

    def test_accepts_exact_origin_404_returned_as_transport_404(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);report=self.make_case(root,body=b"historical not found body")
            (root/"root.headers").write_text(
                "HTTP/2 404 Not Found\r\nContent-Type: text/html\r\nX-Archive-Orig-Content-Type: text/html\r\nX-Archive-Orig-Status: 404 Not Found\r\nMemento-Datetime: Wed, 30 Aug 2023 20:13:16 GMT\r\n",
                encoding="latin-1",
            )
            with report.open(encoding="utf-8",newline="") as stream:
                rows=list(csv.DictReader(stream,delimiter="\t"))
            rows[0]["http_status"]="404";rows[0]["timestamp"]="20230830201316"
            rows[0]["memento_datetime"]="Wed, 30 Aug 2023 20:13:16 GMT"
            with report.open("w",encoding="utf-8",newline="") as stream:
                writer=csv.DictWriter(stream,fieldnames=rows[0].keys(),delimiter="\t")
                writer.writeheader();writer.writerows(rows)
            result=MOD.validate(report,root)
            self.assertEqual(result["verifiedCount"],1)
            self.assertEqual(result["rejectedCount"],0)

    def test_accepts_cdx_404_transport_without_origin_status_header(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);report=self.make_case(root,body=b"historical not found body")
            (root/"root.headers").write_text(
                "HTTP/2 404 Not Found\r\nContent-Type: text/html\r\nMemento-Datetime: Wed, 30 Aug 2023 20:13:16 GMT\r\n",
                encoding="latin-1",
            )
            with report.open(encoding="utf-8",newline="") as stream:
                rows=list(csv.DictReader(stream,delimiter="\t"))
            rows[0]["http_status"]="404";rows[0]["timestamp"]="20230830201316"
            rows[0]["memento_datetime"]="Wed, 30 Aug 2023 20:13:16 GMT"
            with report.open("w",encoding="utf-8",newline="") as stream:
                writer=csv.DictWriter(stream,fieldnames=rows[0].keys(),delimiter="\t")
                writer.writeheader();writer.writerows(rows)
            result=MOD.validate(report,root)
            self.assertEqual(result["verifiedCount"],1)
            self.assertEqual(result["rejectedCount"],0)

    def test_rejects_transport_404_when_cdx_expected_origin_200(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);report=self.make_case(root)
            (root/"root.headers").write_text(
                "HTTP/2 404 Not Found\r\nContent-Type: text/html\r\nX-Archive-Orig-Content-Type: text/html\r\nX-Archive-Orig-Status: 200 OK\r\nMemento-Datetime: Mon, 04 Mar 2024 11:43:39 GMT\r\n",
                encoding="latin-1",
            )
            result=MOD.validate(report,root)
            self.assertIn("transport-origin-status-mismatch",result["payloads"][0]["errors"])

    def test_rejects_path_traversal_label_without_reading_outside_payload_dir(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);report=self.make_case(root)
            with report.open(encoding="utf-8",newline="") as stream:
                rows=list(csv.DictReader(stream,delimiter="\t"))
            rows[0]["label"]="../outside"
            with report.open("w",encoding="utf-8",newline="") as stream:
                writer=csv.DictWriter(stream,fieldnames=rows[0].keys(),delimiter="\t")
                writer.writeheader();writer.writerows(rows)
            result=MOD.validate(report,root)
            self.assertIn("invalid-payload-label",result["payloads"][0]["errors"])
            self.assertEqual(result["payloads"][0]["actualBytes"],0)

    def test_rejects_nearby_capture_substituted_by_wayback(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);report=self.make_case(root,memento="Thu, 08 Aug 2024 16:13:26 GMT")
            result=MOD.validate(report,root)
            self.assertIn("memento-timestamp-mismatch",result["payloads"][0]["errors"])

    def test_rejects_digest_mismatch_even_when_http_200(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);report=self.make_case(root,body=b"different body")
            with report.open(encoding="utf-8",newline="") as stream:
                rows=list(csv.DictReader(stream,delimiter="\t"))
            rows[0]["expected_digest"]="AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
            with report.open("w",encoding="utf-8",newline="") as stream:
                writer=csv.DictWriter(stream,fieldnames=rows[0].keys(),delimiter="\t")
                writer.writeheader();writer.writerows(rows)
            result=MOD.validate(report,root)
            self.assertIn("cdx-digest-mismatch",result["payloads"][0]["errors"])

    def test_rejects_wayback_fallback_redirect(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);report=self.make_case(root,redirect=True)
            result=MOD.validate(report,root)
            self.assertIn("wayback-fallback-redirect",result["payloads"][0]["errors"])


    def test_accepts_www_and_bare_host_alias_with_same_path(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);report=self.make_case(root)
            with report.open(encoding="utf-8",newline="") as stream:
                rows=list(csv.DictReader(stream,delimiter="\t"))
            rows[0]["capture_original"]="https://www.taniecerotycznygdansk.pl/"
            with report.open("w",encoding="utf-8",newline="") as stream:
                writer=csv.DictWriter(stream,fieldnames=rows[0].keys(),delimiter="\t")
                writer.writeheader();writer.writerows(rows)
            result=MOD.validate(report,root)
            self.assertEqual(result["verifiedCount"],1)
            self.assertEqual(result["rejectedCount"],0)


    def test_accepts_http_capture_provenance_for_https_replay_target(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);report=self.make_case(root)
            with report.open(encoding="utf-8",newline="") as stream:
                rows=list(csv.DictReader(stream,delimiter="\t"))
            rows[0]["capture_original"]="http://taniecerotycznygdansk.pl/"
            with report.open("w",encoding="utf-8",newline="") as stream:
                writer=csv.DictWriter(stream,fieldnames=rows[0].keys(),delimiter="\t")
                writer.writeheader();writer.writerows(rows)
            result=MOD.validate(report,root)
            self.assertEqual(result["verifiedCount"],1)
            self.assertEqual(result["rejectedCount"],0)

    def test_rejects_capture_provenance_that_changes_path(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);report=self.make_case(root)
            with report.open(encoding="utf-8",newline="") as stream:
                rows=list(csv.DictReader(stream,delimiter="\t"))
            rows[0]["capture_original"]="http://taniecerotycznygdansk.pl/other.gif"
            with report.open("w",encoding="utf-8",newline="") as stream:
                writer=csv.DictWriter(stream,fieldnames=rows[0].keys(),delimiter="\t")
                writer.writeheader();writer.writerows(rows)
            result=MOD.validate(report,root)
            self.assertIn("capture-original-not-domain-or-extension-alias",result["payloads"][0]["errors"])


    def test_accepts_extension_case_alias_for_same_resource_path(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);report=self.make_case(root)
            with report.open(encoding="utf-8",newline="") as stream:
                rows=list(csv.DictReader(stream,delimiter="\t"))
            rows[0]["original"]="https://taniecerotycznygdansk.pl/logo.gif"
            rows[0]["capture_original"]="http://taniecerotycznygdansk.pl/logo.GIF"
            with report.open("w",encoding="utf-8",newline="") as stream:
                writer=csv.DictWriter(stream,fieldnames=rows[0].keys(),delimiter="\t")
                writer.writeheader();writer.writerows(rows)
            result=MOD.validate(report,root)
            self.assertEqual(result["verifiedCount"],1)
            self.assertEqual(result["rejectedCount"],0)

if __name__=="__main__":
    unittest.main(verbosity=2)
