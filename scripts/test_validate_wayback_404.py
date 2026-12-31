#!/usr/bin/env python3
"""Regression tests for the historical Wayback HTTP header parser."""
import unittest
from scripts.validate_wayback_404 import header_value

class HeaderValueTests(unittest.TestCase):
    def test_reads_memento_datetime_case_insensitively(self):
        headers = "HTTP/1.1 404 Not Found\r\nMemento-Datetime: Wed, 30 Aug 2023 12:00:00 GMT\r\n"
        self.assertEqual(header_value(headers, "memento-datetime"), "Wed, 30 Aug 2023 12:00:00 GMT")

    def test_trims_header_name_and_value(self):
        self.assertEqual(header_value("  Memento-Datetime :  date  \r\n", " MEMENTO-DATETIME "), "date")

    def test_does_not_match_header_name_substrings(self):
        headers = "X-Memento-Datetime: wrong\r\nMemento-Datetime: right\r\n"
        self.assertEqual(header_value(headers, "Memento-Datetime"), "right")

    def test_missing_or_malformed_header_returns_empty_string(self):
        self.assertEqual(header_value("HTTP/1.1 404 Not Found\r\n", "Memento-Datetime"), "")
        self.assertEqual(header_value(None, "Memento-Datetime"), "")
        self.assertEqual(header_value("Memento-Datetime: value", ""), "")

if __name__ == "__main__":
    unittest.main(verbosity=2)
