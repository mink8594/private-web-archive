#!/usr/bin/env python3
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class LegacyReplayPolicyTests(unittest.TestCase):
    def test_exact_site_http_and_https_are_allowed(self):
        source=(ROOT/"replay.html").read_text(encoding="utf-8")
        self.assertIn("['http:','https:'].includes(u.protocol)",source)
        self.assertIn("'taniecerotycznygdansk.pl','www.taniecerotycznygdansk.pl'",source)
    def test_credentials_ports_and_other_hosts_remain_rejected(self):
        source=(ROOT/"replay.html").read_text(encoding="utf-8")
        self.assertIn("!u.username&&!u.password&&!u.port",source)
        self.assertIn("(active.pages||[]).filter(isAllowedArchivedUrl)",source)
        self.assertNotIn("u.startsWith(site)",source)
        self.assertIn("allowedHosts.has(u.hostname.toLowerCase())",source)
    def test_previous_https_only_origin_gate_is_gone(self):
        source=(ROOT/"replay.html").read_text(encoding="utf-8")
        self.assertNotIn("u.protocol!=='https:'",source)
        self.assertNotIn("u.origin!==new URL(site).origin",source)
if __name__=="__main__":unittest.main(verbosity=2)
