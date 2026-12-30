#!/usr/bin/env python3
import importlib.util,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
SPEC=importlib.util.spec_from_file_location("acquire_wayback_day",ROOT/"scripts/acquire_wayback_day.py")
MOD=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(MOD)

class AcquireWaybackDayTests(unittest.TestCase):
    def test_builds_http_header_dump_and_exact_capture_url(self):
        class Headers(dict):
            pass
        self.assertEqual(MOD.capture_url("20240304114339","https://taniecerotycznygdansk.pl/"),"https://web.archive.org/web/20240304114339id_/https://taniecerotycznygdansk.pl/")
        raw=MOD.header_dump(200,"OK",Headers({"Memento-Datetime":"Mon, 04 Mar 2024 11:43:39 GMT"}))
        self.assertTrue(raw.startswith("HTTP/1.1 200 OK\r\n"))
        self.assertIn("Memento-Datetime:",raw)
        self.assertTrue(raw.endswith("\r\n\r\n"))

if __name__=="__main__":unittest.main(verbosity=2)
