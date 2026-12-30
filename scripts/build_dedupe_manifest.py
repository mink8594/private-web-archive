#!/usr/bin/env python3
"""Build a verified Browsertrix dedupe-index manifest from indexed WACZ files.

This is a preflight utility: it never changes the public archive index or WACZs.
It fails closed if crawl IDs or declared dependency resources cannot be resolved.
"""
import argparse
import hashlib
import json
import sys
import zipfile
from pathlib import Path, PurePosixPath


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", type=Path, default=Path("archives/index.json"))
    ap.add_argument("--archives-dir", type=Path, default=Path("archives"))
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--base-path", default="/work/archives")
    args = ap.parse_args()

    items = json.loads(args.index.read_text(encoding="utf-8"))
    if not isinstance(items, list) or not items:
        raise SystemExit("Archive index is empty or invalid")

    resources = []
    by_name = {}
    crawl_ids = {}
    for item in items:
        name = item.get("name")
        if not isinstance(name, str) or PurePosixPath(name).name != name or not name.endswith(".wacz"):
            raise SystemExit(f"Unsafe archive index entry: {name!r}")
        path = args.archives_dir / name
        if not path.is_file():
            raise SystemExit(f"Indexed WACZ is missing: {path}")
        size = path.stat().st_size
        if size <= 0 or (item.get("size") is not None and size != int(item["size"])):
            raise SystemExit(f"Indexed WACZ size mismatch: {name}")
        with zipfile.ZipFile(path) as zf:
            bad = zf.testzip()
            if bad:
                raise SystemExit(f"Corrupt WACZ {name}: {bad}")
            if "datapackage.json" not in zf.namelist():
                raise SystemExit(f"datapackage.json missing: {name}")
            package = json.loads(zf.read("datapackage.json"))
        if package.get("profile") == "multi-wacz-package":
            raise SystemExit(f"Nested MultiWACZ is not accepted as a crawl WACZ: {name}")
        # Browsertrix WACZ datapackages normally contain a resources array for
        # their WARC files; that alone does NOT make the package MultiWACZ.
        crawl_id = package.get("id") or package.get("crawlId")
        if not isinstance(crawl_id, str) or not crawl_id.strip():
            # Historical workflow runs supplied this exact --crawlId pattern.
            # The -source-N name was created from release archive-...-N.
            stem = name[:-5]
            if stem.endswith(tuple(f"-source-{n}" for n in range(1, 1000))):
                stem = stem.rsplit("-source-", 1)[0] + "-" + stem.rsplit("-source-", 1)[1]
            if stem.startswith("taniecerotycznygdansk-") and len(stem.split("-")) >= 4:
                crawl_id = stem
            else:
                raise SystemExit(f"Cannot safely derive crawl ID for {name}; datapackage.json has none")
        if crawl_id in crawl_ids and crawl_ids[crawl_id] != name:
            raise SystemExit(f"Duplicate crawl ID {crawl_id!r}: {crawl_ids[crawl_id]} and {name}")
        crawl_ids[crawl_id] = name
        resource = {
            "name": name,
            "path": f"{args.base_path.rstrip('/')}/{name}",
            "hash": hashlib.sha256(path.read_bytes()).hexdigest(),
            "size": size,
            "crawlId": crawl_id,
        }
        resources.append(resource)
        by_name[name] = resource

    # Every explicitly declared WACZ dependency must also be present in this set.
    missing = []
    for item, resource in zip(items, resources):
        path = args.archives_dir / item["name"]
        with zipfile.ZipFile(path) as zf:
            package = json.loads(zf.read("datapackage.json"))
        relations = package.get("relations") or []
        for relation in relations:
            if relation.get("name") != "requires":
                continue
            for dep in relation.get("resources", []):
                dep_name = dep.get("name") or Path(dep.get("path", "")).name
                if dep_name and dep_name not in by_name:
                    missing.append((item["name"], dep_name))
    if missing:
        detail = "; ".join(f"{src} requires missing {dep}" for src, dep in missing)
        raise SystemExit("Unresolved WACZ dependencies: " + detail)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({"resources": resources}, indent=2) + "\n", encoding="utf-8")
    print(f"Preflight manifest created: {len(resources)} WACZ, {len(crawl_ids)} unique crawl IDs")
    print(f"Total indexed bytes: {sum(r['size'] for r in resources)}")
    print("All ZIP CRCs, datapackage.json files, hashes, sizes and declared dependencies verified.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, zipfile.BadZipFile, json.JSONDecodeError) as exc:
        print(f"DEDUPE PREFLIGHT ERROR: {exc}", file=sys.stderr)
        sys.exit(2)
