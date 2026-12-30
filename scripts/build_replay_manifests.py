#!/usr/bin/env python3
"""Build per-snapshot MultiWACZ manifests for verified dependencies without modifying WACZ files."""
import argparse, hashlib, json
from pathlib import Path

def build(archives, index_path, quality_path, output_dir):
    index=json.loads(index_path.read_text(encoding="utf-8"))
    quality=json.loads(quality_path.read_text(encoding="utf-8"))
    if not isinstance(quality,dict) or not isinstance(quality.get("snapshots"),list):
        raise ValueError("quality report must contain a snapshots array")
    if not isinstance(index,list):
        raise ValueError("archive index must be a JSON array")
    indexed={}
    for item in index:
        name=item.get("name") if isinstance(item,dict) else None
        if not isinstance(name,str) or Path(name).name!=name or not name.endswith(".wacz"):
            raise ValueError(f"invalid archive index entry: {item!r}")
        indexed[name]=item
    snapshots={}
    for item in quality["snapshots"]:
        name=item.get("name") if isinstance(item,dict) else None
        if not isinstance(name,str) or Path(name).name!=name or not name.endswith(".wacz") or name not in indexed:
            raise ValueError(f"invalid or unindexed quality snapshot: {item!r}")
        snapshots[name]=item
    hashes={}
    for name in indexed:
        path=archives/name
        if path.is_file():
            h=hashlib.sha256()
            with path.open("rb") as f:
                for chunk in iter(lambda:f.read(1024*1024),b""): h.update(chunk)
            hashes[name]=h.hexdigest()
    output_dir.mkdir(parents=True,exist_ok=True)
    created=[]
    for name,meta in snapshots.items():
        declared=meta.get("declaredDependencies") or []
        deps=[]
        for item in declared:
            if isinstance(item,str): dep_name=item
            elif isinstance(item,dict): dep_name=item.get("filename") or item.get("name")
            else: continue
            if dep_name and dep_name!=name: deps.append(dep_name)
        deps=sorted(set(deps) | set((meta.get("revisitResolution") or {}).get("externalSources") or []))
        target=output_dir/(name+".json")
        if not deps:
            target.unlink(missing_ok=True)
            continue
        ordered=[];visiting=set();visited=set();errors=[]
        def visit(dep):
            if dep in visited or dep==name: return
            if dep in visiting:
                errors.append("dependency-cycle:"+dep);return
            if dep not in indexed or dep not in hashes:
                errors.append("missing-dependency:"+dep);return
            visiting.add(dep)
            dep_meta=snapshots.get(dep,{})
            child=dep_meta.get("declaredDependencies") or []
            child_names=set()
            for item in child:
                child_name=item if isinstance(item,str) else (item.get("filename") or item.get("name") if isinstance(item,dict) else None)
                if child_name and child_name!=dep: child_names.add(child_name)
            child_names.update(
                child_name for child_name in ((dep_meta.get("revisitResolution") or {}).get("externalSources") or [])
                if isinstance(child_name,str) and child_name!=dep
            )
            for child_name in sorted(child_names): visit(child_name)
            visiting.remove(dep);visited.add(dep);ordered.append(dep)
        for dep in deps: visit(dep)
        if (meta.get("revisitResolution") or {}).get("unresolvedCount",0):
            errors.append("unresolved-revisit-records:"+str(meta["revisitResolution"]["unresolvedCount"]))
        if errors:
            target.unlink(missing_ok=True)
            print(f"SKIP {name}: {'; '.join(sorted(set(errors)))}")
            continue
        resource_names=[name]+ordered
        resources=[]
        for resource_name in resource_names:
            path=archives/resource_name
            digest=hashes[resource_name]
            dep_meta=snapshots.get(resource_name,{})
            crawl_id=dep_meta.get("crawlId")
            crawl_ids=dep_meta.get("crawlIds") or []
            index_crawl_id=indexed[resource_name].get("crawlId")
            if not crawl_id:
                if len(crawl_ids)==1:
                    crawl_id=crawl_ids[0]
                elif len(crawl_ids)>1:
                    if index_crawl_id and index_crawl_id in crawl_ids:
                        crawl_id=index_crawl_id
                    else:
                        errors.append("ambiguous-crawl-ids:"+resource_name)
            if not crawl_id:
                crawl_id=index_crawl_id
            if crawl_ids and crawl_id and crawl_id not in crawl_ids:
                errors.append("crawl-id-not-present-in-wacz-crawlIds:"+resource_name)
            if (not isinstance(crawl_id,str) or not crawl_id.strip() or crawl_id.startswith("/") or
                chr(92) in crawl_id or " " in crawl_id or ":" in crawl_id or ".." in crawl_id):
                errors.append("missing-or-invalid-crawl-id:"+resource_name)
                continue
            resources.append({
                "name":resource_name,
                "path":"../"+resource_name,
                "hash":digest,
                "size":path.stat().st_size,
                "crawlId":crawl_id
            })
        if errors:
            target.unlink(missing_ok=True)
            print(f"SKIP {name}: {'; '.join(sorted(set(errors)))}")
            continue
        manifest={
            "profile":"multi-wacz-package",
            "id":"replay-"+name.removesuffix(".wacz"),
            "description":"Replay manifest including verified revisit dependencies for "+name,
            "resources":resources
        }
        target.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        meta["replayManifest"]="replay-manifests/"+target.name
        meta["replayDependencies"]=ordered
        created.append(target.name)
        print(f"BUILT {name}: "+", ".join(ordered))
    return created

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--archives",type=Path,default=Path("archives"))
    ap.add_argument("--index",type=Path,default=None)
    ap.add_argument("--quality",type=Path,default=None)
    ap.add_argument("--output-dir",type=Path,default=None)
    args=ap.parse_args()
    build(args.archives,args.index or args.archives/"index.json",
          args.quality or args.archives/"quality-report.json",
          args.output_dir or args.archives/"replay-manifests")
if __name__=="__main__": main()
