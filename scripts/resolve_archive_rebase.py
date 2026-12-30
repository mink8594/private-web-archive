#!/usr/bin/env python3
"""Resolve only known archive-publication JSON conflicts during a Git rebase.

The archive index is merged by immutable WACZ filename. Per-date audit reports
and the current standalone manifest prefer the publication being replayed.
Retry state preserves the latest success while avoiding stale retry schedules.
Unknown conflicts are deliberately left unresolved.
"""
import json
import subprocess
import sys
from pathlib import Path

KNOWN = {
    "archives/index.json",
    "archives/multiwacz.json",
    "archives/retry-state.json",
}


def git(*args, check=True):
    return subprocess.run(["git", *args], check=check, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout


def stage_json(stage, path):
    raw = git("show", f":{stage}:{path}", check=False)
    if not raw:
        return {}
    return json.loads(raw)


def merge_index(base, incoming):
    if not isinstance(base, list) or not isinstance(incoming, list):
        raise ValueError("archive index must be JSON arrays")
    merged = {}
    for item in base + incoming:
        name = item.get("name")
        if not isinstance(name, str) or not name.endswith(".wacz"):
            raise ValueError(f"invalid archive index entry: {item!r}")
        old = merged.get(name)
        if old is None or int(item.get("size", 0)) >= int(old.get("size", 0)):
            merged[name] = item
    return sorted(merged.values(), key=lambda x: (x.get("date", ""), x["name"]), reverse=True)


def merge_retry(base, incoming):
    result = dict(base)
    result.update(incoming)
    successes = [x for x in (base.get("last_success_date"), incoming.get("last_success_date")) if x]
    if successes:
        result["last_success_date"] = max(successes)
    # A successful archive publication clears stale retries; otherwise preserve
    # the more recent retry metadata instead of resetting it accidentally.
    if incoming.get("last_success_date") and incoming.get("last_success_date") >= base.get("last_success_date", ""):
        result["retry_after"] = None
        result["retry_count"] = 0
        result.pop("last_error_at", None)
    else:
        result["retry_count"] = max(int(base.get("retry_count", 0)), int(incoming.get("retry_count", 0)))
        if not incoming.get("retry_after"):
            result["retry_after"] = base.get("retry_after")
    return result


def write_json(path, value):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main():
    unmerged = git("diff", "--name-only", "--diff-filter=U").splitlines()
    if not unmerged:
        print("No unmerged files.")
        return
    unknown = [p for p in unmerged if p not in KNOWN and not (
        (p.startswith("archives/audits/archive-health-") or
         p.startswith("archives/audits/page-audit-")) and p.endswith(".json")
    )]
    if unknown:
        raise SystemExit("Unknown rebase conflicts; refusing automatic resolution: " + ", ".join(unknown))
    for path in unmerged:
        if path == "archives/index.json":
            write_json(path, merge_index(stage_json(2, path), stage_json(3, path)))
        elif path == "archives/retry-state.json":
            write_json(path, merge_retry(stage_json(2, path), stage_json(3, path)))
        else:
            # The incoming publication owns its standalone manifest and its
            # date-specific health report. Existing archive files are retained.
            incoming = git("show", f":3:{path}", check=False)
            if not incoming:
                raise SystemExit(f"Incoming side missing for {path}")
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            Path(path).write_text(incoming, encoding="utf-8")
        git("add", "--", path)
        print(f"Resolved known archive metadata conflict: {path}")
    remaining = git("diff", "--name-only", "--diff-filter=U").splitlines()
    if remaining:
        raise SystemExit("Unresolved conflicts remain: " + ", ".join(remaining))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, json.JSONDecodeError, subprocess.CalledProcessError) as exc:
        print(f"ARCHIVE REBASE RESOLVER ERROR: {exc}", file=sys.stderr)
        sys.exit(2)
