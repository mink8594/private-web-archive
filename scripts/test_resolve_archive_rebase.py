#!/usr/bin/env python3
"""Regression tests for semantic archive metadata merge rules."""
import importlib.util
import unittest
from pathlib import Path

spec=importlib.util.spec_from_file_location("resolver", Path(__file__).with_name("resolve_archive_rebase.py"))
resolver=importlib.util.module_from_spec(spec)
spec.loader.exec_module(resolver)

class ResolverTests(unittest.TestCase):
    def test_index_union_keeps_both_concurrent_publications(self):
        a=[{"date":"2026-12-30","name":"a.wacz","size":10}]
        b=[{"date":"2026-12-30","name":"b.wacz","size":20}]
        merged=resolver.merge_index(a,b)
        self.assertEqual({x["name"] for x in merged},{"a.wacz","b.wacz"})

    def test_index_deduplicates_same_immutable_filename(self):
        a=[{"date":"2026-12-30","name":"a.wacz","size":10,"url":"old"}]
        b=[{"date":"2026-12-30","name":"a.wacz","size":12,"url":"new"}]
        merged=resolver.merge_index(a,b)
        self.assertEqual(len(merged),1)
        self.assertEqual(merged[0]["size"],12)

    def test_successful_publication_clears_stale_retry(self):
        base={"last_success_date":"2026-12-29","retry_count":3,"retry_after":"2026-12-30T12:00:00+00:00","last_error_at":"old"}
        incoming={"last_success_date":"2026-12-30","retry_count":0,"retry_after":None}
        merged=resolver.merge_retry(base,incoming)
        self.assertEqual(merged["retry_count"],0)
        self.assertIsNone(merged["retry_after"])
        self.assertNotIn("last_error_at",merged)

    def test_newer_retry_does_not_lose_success_date(self):
        base={"last_success_date":"2026-12-30","retry_count":0}
        incoming={"retry_count":2,"retry_after":"2026-12-30T13:00:00+00:00"}
        merged=resolver.merge_retry(base,incoming)
        self.assertEqual(merged["last_success_date"],"2026-12-30")
        self.assertEqual(merged["retry_count"],2)

if __name__=="__main__":
    unittest.main(verbosity=2)
