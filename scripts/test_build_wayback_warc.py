#!/usr/bin/env python3
import base64,csv,gzip,hashlib,importlib.util,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SPEC=importlib.util.spec_from_file_location("build_wayback_warc",ROOT/"scripts/build_wayback_warc.py")
MOD=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(MOD)

class BuildWaybackWarcTests(unittest.TestCase):
    def make_payload(self,root,redirect=False):
        body=b"<html><title>Fixture</title></html>"
        (root/"root.body").write_bytes(body)
        hdr="HTTP/2 200 OK\r\ncontent-type: text/html\r\nx-archive-orig-content-type: text/html; charset=windows-1250\r\nx-archive-orig-status: 200 OK\r\nmemento-datetime: Mon, 04 Mar 2024 11:43:39 GMT\r\nx-archive-orig-date: Mon, 04 Mar 2024 11:43:39 GMT\r\n\r\n"
        if redirect: hdr="HTTP/2 302 Found\r\nx-archive-redirect-reason: found capture\r\n\r\n"+hdr
        (root/"root.headers").write_text(hdr,encoding="latin-1")
        digest=base64.b32encode(hashlib.sha1(body).digest()).decode().rstrip("=")
        with (root/"report.tsv").open("w",encoding="utf-8",newline="") as f:
            w=csv.DictWriter(f,fieldnames=["label","timestamp","original","expected_digest","http_status","content_type","bytes","sha256","memento_datetime","result"],delimiter="\t")
            w.writeheader();w.writerow({"label":"root","timestamp":"20240304114339","original":"https://taniecerotycznygdansk.pl/","expected_digest":digest,"http_status":"200","content_type":"text/html","memento_datetime":"Mon, 04 Mar 2024 11:43:39 GMT"})
    def test_builds_gzip_warc_with_exact_target_and_capture_date(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);self.make_payload(root)
            output=root/"sample.warc.gz"
            result=MOD.build(root/"report.tsv",root,output)
            self.assertEqual(result["recordCount"],1)
            self.assertEqual(result["pages"],[{"url":"https://taniecerotycznygdansk.pl/","ts":"2024-03-04T11:43:39Z"}])
            raw=gzip.decompress(output.read_bytes())
            self.assertIn(b"WARC-Type: response",raw)
            self.assertIn(b"WARC-Date: 2024-03-04T11:43:39Z",raw)
            self.assertIn(b"WARC-Target-URI: https://taniecerotycznygdansk.pl/",raw)
            self.assertTrue(raw.endswith(b"\r\n\r\n"))
    def test_preserves_original_gzip_content_encoding(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            body=gzip.compress(b"<html>compressed</html>")
            (root/"root.body").write_bytes(body)
            (root/"root.headers").write_text(
                "HTTP/2 200 OK\r\ncontent-type: text/html\r\ncontent-encoding: gzip\r\nx-archive-orig-content-type: text/html\r\nx-archive-orig-status: 200 OK\r\nmemento-datetime: Mon, 04 Mar 2024 11:43:39 GMT\r\n\r\n",
                encoding="latin-1",
            )
            digest=base64.b32encode(hashlib.sha1(body).digest()).decode().rstrip("=")
            with (root/"report.tsv").open("w",encoding="utf-8",newline="") as f:
                w=csv.DictWriter(f,fieldnames=["label","timestamp","original","expected_digest","http_status","content_type","bytes","sha256","memento_datetime","result","mimetype"],delimiter="\t")
                w.writeheader();w.writerow({"label":"root","timestamp":"20240304114339","original":"https://taniecerotycznygdansk.pl/","expected_digest":digest,"http_status":"200","content_type":"text/html","memento_datetime":"Mon, 04 Mar 2024 11:43:39 GMT","mimetype":"text/html"})
            output=root/"compressed.warc.gz"
            MOD.build(root/"report.tsv",root,output)
            raw=gzip.decompress(output.read_bytes())
            self.assertIn(b"Content-Encoding: gzip",raw)
            self.assertIn(body,raw)

    def test_binary_resource_is_written_to_warc_but_not_pages_index(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            body=b"GIF89a fixture bytes"
            (root/"root.body").write_bytes(body)
            (root/"root.headers").write_text(
                "HTTP/2 200 OK\r\ncontent-type: image/gif\r\nx-archive-orig-content-type: image/gif\r\nx-archive-orig-status: 200 OK\r\nmemento-datetime: Mon, 04 Mar 2024 11:43:39 GMT\r\n\r\n",
                encoding="latin-1",
            )
            digest=base64.b32encode(hashlib.sha1(body).digest()).decode().rstrip("=")
            with (root/"report.tsv").open("w",encoding="utf-8",newline="") as f:
                w=csv.DictWriter(f,fieldnames=["label","timestamp","original","expected_digest","http_status","content_type","bytes","sha256","memento_datetime","result","mimetype"],delimiter="\t")
                w.writeheader();w.writerow({"label":"root","timestamp":"20240304114339","original":"https://taniecerotycznygdansk.pl/logo.gif","expected_digest":digest,"http_status":"200","content_type":"image/gif","memento_datetime":"Mon, 04 Mar 2024 11:43:39 GMT","mimetype":"image/gif"})
            output=root/"asset.warc.gz"
            result=MOD.build(root/"report.tsv",root,output)
            self.assertEqual(result["recordCount"],1)
            self.assertEqual(result["pages"],[])
            raw=gzip.decompress(output.read_bytes())
            self.assertIn(b"Content-Type: image/gif",raw)
            self.assertIn(body,raw)

    def test_preserves_origin_404_without_indexing_error_page(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            body=b"<html><title>Not Found</title></html>"
            (root/"root.body").write_bytes(body)
            (root/"root.headers").write_text(
                "HTTP/2 200 OK\r\ncontent-type: text/html\r\nx-archive-orig-content-type: text/html\r\nx-archive-orig-status: 404 Not Found\r\nmemento-datetime: Mon, 04 Mar 2024 11:43:39 GMT\r\n\r\n",
                encoding="latin-1",
            )
            digest=base64.b32encode(hashlib.sha1(body).digest()).decode().rstrip("=")
            with (root/"report.tsv").open("w",encoding="utf-8",newline="") as f:
                w=csv.DictWriter(f,fieldnames=["label","timestamp","original","expected_digest","http_status","content_type","bytes","sha256","memento_datetime","result","mimetype"],delimiter="\t")
                w.writeheader();w.writerow({"label":"root","timestamp":"20240304114339","original":"https://taniecerotycznygdansk.pl/button3.jpg","expected_digest":digest,"http_status":"404","content_type":"text/html","memento_datetime":"Mon, 04 Mar 2024 11:43:39 GMT","mimetype":"text/html"})
            output=root/"not-found.warc.gz"
            result=MOD.build(root/"report.tsv",root,output)
            self.assertEqual(result["recordCount"],1)
            self.assertEqual(result["pages"],[])
            raw=gzip.decompress(output.read_bytes())
            self.assertIn(b"404 Not Found",raw)
            self.assertIn(b"WARC-Target-URI: https://taniecerotycznygdansk.pl/button3.jpg",raw)

    def test_does_not_index_static_url_mislabeled_as_html(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            body=b"<html><title>Proxy error</title></html>"
            (root/"root.body").write_bytes(body)
            (root/"root.headers").write_text(
                "HTTP/2 200 OK\\r\\ncontent-type: text/html\\r\\nx-archive-orig-content-type: text/html\\r\\nx-archive-orig-status: 200 OK\\r\\nmemento-datetime: Mon, 04 Mar 2024 11:43:39 GMT\\r\\n",
                encoding="latin-1",
            )
            digest=base64.b32encode(hashlib.sha1(body).digest()).decode().rstrip("=")
            with (root/"report.tsv").open("w",encoding="utf-8",newline="") as stream:
                writer=csv.DictWriter(stream,fieldnames=["label","timestamp","original","expected_digest","http_status","content_type","bytes","sha256","memento_datetime","result","mimetype"],delimiter="\\t")
                writer.writeheader();writer.writerow({"label":"root","timestamp":"20240304114339","original":"https://taniecerotycznygdansk.pl/leyla7.jpg","expected_digest":digest,"http_status":"200","content_type":"text/html","memento_datetime":"Mon, 04 Mar 2024 11:43:39 GMT","mimetype":"text/html"})
            result=MOD.build(root/"report.tsv",root,root/"static.warc.gz")
            self.assertEqual(result["recordCount"],1)
            self.assertEqual(result["pages"],[])

    def test_refuses_fallback_redirect(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);self.make_payload(root,redirect=True)
            with self.assertRaises(ValueError):
                MOD.build(root/"report.tsv",root,root/"bad.warc.gz")

if __name__=="__main__":unittest.main(verbosity=2)
