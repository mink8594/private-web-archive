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
        a=[{"date":"2026-12-30","name":"a.wacz","size":10,"url":"./archives/a.wacz"}]
        b=[{"date":"2026-12-30","name":"a.wacz","size":10,"url":"./archives/a.wacz"}]
        merged=resolver.merge_index(a,b)
        self.assertEqual(len(merged),1)
        self.assertEqual(merged[0]["size"],10)

    def test_index_preserves_verified_crawl_id_when_other_side_omits_it(self):
        a=[{"date":"2026-12-30","name":"a.wacz","size":10,"crawlId":"exact-crawl-id"}]
        b=[{"date":"2026-12-30","name":"a.wacz","size":10}]
        merged=resolver.merge_index(a,b)
        self.assertEqual(merged[0]["crawlId"],"exact-crawl-id")

    def test_index_rejects_conflicting_crawl_ids_for_same_immutable_file(self):
        a=[{"date":"2026-12-30","name":"a.wacz","size":10,"crawlId":"crawl-a"}]
        b=[{"date":"2026-12-30","name":"a.wacz","size":10,"crawlId":"crawl-b"}]
        with self.assertRaisesRegex(ValueError,"conflicting crawlId"):
            resolver.merge_index(a,b)

    def test_index_rejects_size_conflict_for_same_immutable_file(self):
        a=[{"date":"2026-12-30","name":"a.wacz","size":10}]
        b=[{"date":"2026-12-30","name":"a.wacz","size":11}]
        with self.assertRaisesRegex(ValueError,"conflicting sizes"):
            resolver.merge_index(a,b)

    def test_successful_publication_clears_stale_retry(self):
        base={"last_success_date":"2026-12-29","last_success_at":"2026-12-29T10:00:00+00:00","retry_count":3,"retry_after":"2026-12-30T12:00:00+00:00","last_error_at":"2026-12-29T11:00:00+00:00"}
        incoming={"last_success_date":"2026-12-30","last_success_at":"2026-12-30T13:00:00+00:00","retry_count":0,"retry_after":None}
        merged=resolver.merge_retry(base,incoming)
        self.assertEqual(merged["retry_count"],0)
        self.assertIsNone(merged["retry_after"])
        self.assertNotIn("last_error_at",merged)

    def test_newer_retry_does_not_lose_success_date(self):
        base={"last_success_date":"2026-12-30","last_success_at":"2026-12-30T12:00:00+00:00","retry_count":0}
        incoming={"retry_count":2,"retry_after":"2026-12-30T14:00:00+00:00","last_error_at":"2026-12-30T13:00:00+00:00"}
        merged=resolver.merge_retry(base,incoming)
        self.assertEqual(merged["last_success_date"],"2026-12-30")
        self.assertEqual(merged["retry_count"],2)

    def test_failure_after_same_day_success_preserves_retry_schedule(self):
        base={"last_success_date":"2026-12-30","last_success_at":"2026-12-30T12:00:00+00:00","retry_count":0,"retry_after":None}
        incoming={"last_success_date":"2026-12-30","retry_count":1,"retry_after":"2026-12-30T14:00:00+00:00","last_error_at":"2026-12-30T13:00:00+00:00"}
        merged=resolver.merge_retry(base,incoming)
        self.assertEqual(merged["retry_count"],1)
        self.assertEqual(merged["retry_after"],incoming["retry_after"])

    def test_same_timestamp_retry_conflict_keeps_more_advanced_retry(self):
        base={"last_success_date":"2026-12-30","last_success_at":"2026-12-30T12:00:00+00:00","retry_count":1,"retry_after":"2026-12-30T14:00:00+00:00","last_error_at":"2026-12-30T13:00:00+00:00"}
        incoming={"retry_count":3,"retry_after":"2026-12-30T16:00:00+00:00","last_error_at":"2026-12-30T13:00:00+00:00"}
        merged=resolver.merge_retry(base,incoming)
        self.assertEqual(merged["retry_count"],3)
        self.assertEqual(merged["retry_after"],incoming["retry_after"])

    def test_success_after_same_day_failure_clears_retry_schedule(self):
        base={"last_success_date":"2026-12-30","last_success_at":"2026-12-30T14:00:00+00:00","retry_count":0,"retry_after":None}
        incoming={"last_success_date":"2026-12-30","retry_count":1,"retry_after":"2026-12-30T14:00:00+00:00","last_error_at":"2026-12-30T13:00:00+00:00"}
        merged=resolver.merge_retry(base,incoming)
        self.assertEqual(merged["retry_count"],0)
        self.assertIsNone(merged["retry_after"])

if __name__=="__main__":
    unittest.main(verbosity=2)
