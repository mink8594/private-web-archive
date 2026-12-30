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
        if not isinstance(item, dict):
            raise ValueError(f"invalid archive index entry: {item!r}")
        name = item.get("name")
        if not isinstance(name, str) or Path(name).name != name or "\\" in name or not name.endswith(".wacz"):
            raise ValueError(f"invalid archive index entry: {item!r}")
        try:
            size = int(item.get("size", 0))
        except (TypeError, ValueError):
            raise ValueError(f"invalid archive size for {name}: {item.get('size')!r}")
        if size <= 0:
            raise ValueError(f"invalid archive size for {name}: {size}")
        old = merged.get(name)
        if old is None:
            merged[name] = dict(item)
            continue
        if int(old.get("size", 0)) != size:
            raise ValueError(f"immutable archive filename has conflicting sizes: {name}")
        for key in ("date", "url", "crawlId"):
            old_value, new_value = old.get(key), item.get(key)
            if old_value not in (None, "") and new_value not in (None, "") and old_value != new_value:
                raise ValueError(f"conflicting {key} metadata for immutable archive {name}")
            if old_value in (None, "") and new_value not in (None, ""):
                old[key] = new_value
        for key, value in item.items():
            if key not in old or old[key] in (None, ""):
                if value not in (None, ""):
                    old[key] = value
    return sorted(merged.values(), key=lambda x: (x.get("date", ""), x["name"]), reverse=True)


def parse_event_time(value, date_only=False):
    if not isinstance(value, str) or not value:
        return None
    try:
        if date_only and len(value) == 10:
            from datetime import datetime, timezone
            return datetime.fromisoformat(value).replace(tzinfo=timezone.utc)
        from datetime import datetime, timezone
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed
    except ValueError:
        return None


def merge_retry(base, incoming):
    result = dict(base)
    result.update(incoming)
    success_dates = [value for value in (base.get("last_success_date"), incoming.get("last_success_date")) if value]
    if success_dates:
        result["last_success_date"] = max(success_dates)
    explicit_success_times = [
        parse_event_time(state.get("last_success_at"))
        for state in (base, incoming)
    ]
    explicit_success_times = [value for value in explicit_success_times if value is not None]
    success_times = [
        parse_event_time(state.get("last_success_at")) or
        parse_event_time(state.get("last_success_date"), date_only=True)
        for state in (base, incoming)
    ]
    success_times = [value for value in success_times if value is not None]
    latest_success = max(success_times) if success_times else None
    latest_success_at = max(explicit_success_times) if explicit_success_times else None

    failure_states = []
    for state in (base, incoming):
        has_failure = (
            state.get("retry_after") is not None or
            int(state.get("retry_count", 0) or 0) > 0 or
            bool(state.get("retry_exhausted")) or
            bool(state.get("last_error_at"))
        )
        if not has_failure:
            continue
        failure_time = parse_event_time(state.get("last_error_at")) or parse_event_time(state.get("retry_after"))
        failure_states.append((failure_time, state))
    epoch = parse_event_time("1970-01-01", date_only=True)
    latest_failure = max(
        failure_states,
        key=lambda pair: (
            pair[0] or epoch,
            int(pair[1].get("retry_count", 0) or 0),
            bool(pair[1].get("retry_exhausted")),
            parse_event_time(pair[1].get("retry_after")) or epoch,
        ),
        default=None,
    )

    # A timestamped success only clears failures that happened before it.
    # Equal timestamps favor the failure state to avoid silently losing a retry.
    if latest_failure is None or (
        latest_success is not None and
        latest_failure[0] is not None and
        latest_success > latest_failure[0]
    ):
        result["retry_after"] = None
        result["retry_count"] = 0
        result.pop("last_error_at", None)
        result.pop("last_failed_run_id", None)
        result.pop("last_failed_run_number", None)
        result.pop("retry_exhausted", None)
    else:
        state = latest_failure[1]
        result["retry_after"] = state.get("retry_after")
        result["retry_count"] = int(state.get("retry_count", 0) or 0)
        for key in ("last_error_at", "last_failed_run_id", "last_failed_run_number", "retry_exhausted"):
            if key in state:
                result[key] = state[key]
            else:
                result.pop(key, None)
    success_at_values = [value for value in (base.get("last_success_at"), incoming.get("last_success_at")) if value]
    if latest_success_at is not None:
        result["last_success_at"] = latest_success_at.isoformat()
    elif success_at_values:
        result["last_success_at"] = success_at_values[-1]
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
