#!/usr/bin/env python3
"""Regression tests for standalone archive recovery verification."""
import importlib.util
import json
import os
import tempfile
import zipfile
from pathlib import Path

os.environ.setdefault("GITHUB_REPOSITORY", "mink8594/private-web-archive")
spec = importlib.util.spec_from_file_location("archive_agent", Path(__file__).with_name("archive_agent.py"))
agent = importlib.util.module_from_spec(spec)
spec.loader.exec_module(agent)


def make_wacz(path):
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("datapackage.json", json.dumps({"profile": "data-package"}))


def test_standalone_manifest_can_coexist_with_older_indexed_archives():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        archives = root / "archives"
        archives.mkdir()
        old = archives / "old-standalone.wacz"
        current = archives / "current-standalone.wacz"
        make_wacz(old)
        make_wacz(current)
        import hashlib
        manifest = {
            "resources": [{
                "name": current.name,
                "path": "./" + current.name,
                "hash": hashlib.sha256(current.read_bytes()).hexdigest(),
                "size": current.stat().st_size,
                "crawlId": "current-crawl-123"
            }]
        }
        (archives / "index.json").write_text(json.dumps([
            {"date": "2026-12-29", "name": old.name, "size": old.stat().st_size},
            {"date": "2026-12-30", "name": current.name, "size": current.stat().st_size}
        ]))
        (archives / "multiwacz.json").write_text(json.dumps(manifest))
        (root / "replay.html").write_text("ok")
        (root / "index.html").write_text("ok")
        previous = Path.cwd()
        try:
            os.chdir(root)
            agent.verify_published()
        finally:
            os.chdir(previous)


def test_rejects_multiwacz_crawl_id_that_differs_from_index_metadata():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp);archives=root/"archives";archives.mkdir()
        current=archives/"current-standalone.wacz";make_wacz(current)
        import hashlib
        (archives/"index.json").write_text(json.dumps([
            {"name":current.name,"size":current.stat().st_size,"crawlId":"authoritative-crawl-id"}
        ]))
        (archives/"multiwacz.json").write_text(json.dumps({"resources":[{
            "name":current.name,"hash":hashlib.sha256(current.read_bytes()).hexdigest(),
            "size":current.stat().st_size,"crawlId":"wrong-crawl-id"
        }]}))
        (root/"replay.html").write_text("ok");(root/"index.html").write_text("ok")
        previous=Path.cwd()
        try:
            os.chdir(root)
            try:
                agent.verify_published()
            except RuntimeError as exc:
                assert "does not match archive index metadata" in str(exc)
            else:
                raise AssertionError("Expected mismatched crawl ID to fail verification")
        finally:
            os.chdir(previous)


def test_publication_verification_retry_schedule_is_bounded_and_exponential():
    state={}
    delays=[agent.schedule_verification_retry(state) for _ in range(5)]
    assert delays==[1,2,4,8,None],delays
    assert state["verification_retry_count"]==4
    assert state["next_retry_at"] is None
    assert state["status"]=="publication-verification-retry-exhausted"


def test_missing_indexed_archive_fails():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        archives = root / "archives"
        archives.mkdir()
        current = archives / "current-standalone.wacz"
        make_wacz(current)
        (archives / "index.json").write_text(json.dumps([
            {"name": "missing-old.wacz", "size": 1},
            {"name": current.name, "size": current.stat().st_size}
        ]))
        (archives / "multiwacz.json").write_text(json.dumps({
            "resources": [{
                "name": current.name,
                "hash": "0" * 64,
                "size": current.stat().st_size,
                "crawlId": "current-crawl-123"
            }]
        }))
        (root / "replay.html").write_text("ok")
        (root / "index.html").write_text("ok")
        previous = Path.cwd()
        try:
            os.chdir(root)
            try:
                agent.verify_published()
            except RuntimeError as exc:
                assert "indexed archive is missing from disk" in str(exc)
            else:
                raise AssertionError("Expected missing indexed archive to fail verification")
        finally:
            os.chdir(previous)


def test_archive_attempt_status_rejects_noop_as_publication():
    jobs=[{"steps":[
        {"name":"Check website and create WACZ","conclusion":"skipped"},
        {"name":"Publish WACZ and archive manifest","conclusion":"skipped"},
    ]}]
    assert agent.archive_attempt_status(jobs)=="not-attempted"

def test_archive_attempt_status_requires_capture_and_publish_success():
    jobs=[{"steps":[
        {"name":"Check website and create WACZ","conclusion":"success"},
        {"name":"Publish WACZ and archive manifest","conclusion":"success"},
    ]}]
    assert agent.archive_attempt_status(jobs)=="published"
    jobs[0]["steps"][1]["conclusion"]="skipped"
    assert agent.archive_attempt_status(jobs)=="incomplete"

def test_archive_attempt_status_requires_both_step_evidences():
    try:
        agent.archive_attempt_status([{"steps":[]}])
    except RuntimeError as exc:
        assert "missing capture or publication" in str(exc)
    else:
        raise AssertionError("Missing step evidence must fail closed")

if __name__ == "__main__":
    test_standalone_manifest_can_coexist_with_older_indexed_archives()
    print("PASS: standalone manifest may contain only the current archive")
    test_missing_indexed_archive_fails()
    print("PASS: missing indexed WACZ fails verification")
    test_publication_verification_retry_schedule_is_bounded_and_exponential()
    print("PASS: publication verification retries are limited to 1h/2h/4h/8h")
    test_rejects_multiwacz_crawl_id_that_differs_from_index_metadata()
    print("PASS: MultiWACZ crawl ID must match archive index metadata")

    test_archive_attempt_status_rejects_noop_as_publication()
    print("PASS: no-op archive run is not counted as a publication")
    test_archive_attempt_status_requires_capture_and_publish_success()
    print("PASS: both capture and publish steps must succeed")
    test_archive_attempt_status_requires_both_step_evidences()
    print("PASS: missing workflow step evidence fails closed")
