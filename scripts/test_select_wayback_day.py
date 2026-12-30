#!/usr/bin/env python3
import importlib.util,json,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SPEC=importlib.util.spec_from_file_location("select_wayback_day",ROOT/"scripts/select_wayback_day.py")
MOD=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(MOD)

class SelectWaybackDayTests(unittest.TestCase):
    def make_cdx(self,root,rows):
        path=root/"cdx.json"
        path.write_text(json.dumps({"ok":True,"records":rows}),encoding="utf-8")
        return path
    def row(self,ts,url,status="200",mime="text/html",digest="A"*32):
        return {"timestamp":ts,"original":url,"statuscode":status,"mimetype":mime,"digest":digest}
    def test_selects_all_unique_exact_day_html_pages_in_capture_order(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);cdx=self.make_cdx(root,[
                self.row("20240304120000","https://taniecerotycznygdansk.pl/a.htm"),
                self.row("20240304110000","https://www.taniecerotycznygdansk.pl/b.htm"),
                self.row("20240304130000","https://taniecerotycznygdansk.pl/logo.gif",mime="image/gif"),
                self.row("20240304140000","https://taniecerotycznygdansk.pl/missing.htm",status="404"),
                self.row("20240305120000","https://taniecerotycznygdansk.pl/next.htm"),
                self.row("20240304150000","https://outside.example/page.htm"),
                self.row("20240304160000","https://taniecerotycznygdansk.pl/leyla7.jpg",mime="text/html"),
            ])
            rows=MOD.select(cdx,"20240304")
            self.assertEqual(len(rows),2)
            self.assertEqual([x["label"] for x in rows],["page-00","page-01"])
            self.assertEqual(rows[0]["timestamp"],"20240304110000")
    def test_rejects_bad_day_and_failed_cdx_report(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);cdx=self.make_cdx(root,[])
            with self.assertRaises(ValueError): MOD.select(cdx,"2024-03-04")
            cdx.write_text(json.dumps({"ok":False,"records":[]}),encoding="utf-8")
            with self.assertRaises(ValueError): MOD.select(cdx,"20240304")

if __name__=="__main__":unittest.main(verbosity=2)
