#!/usr/bin/env python3
"""Build per-snapshot MultiWACZ manifests for verified dependencies without modifying WACZ files."""
import argparse, hashlib, json
from pathlib import Path

def build(archives, index_path, quality_path, output_dir):
    index=json.loads(index_path.read_text(encoding="utf-8"))
    quality=json.loads(quality_path.read_text(encoding="utf-8"))
    indexed={x["name"]:x for x in index if isinstance(x,dict) and x.get("name")}
    snapshots={x["name"]:x for x in quality.get("snapshots",[]) if x.get("name")}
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
            deps=list((meta.get("revisitResolution") or {}).get("externalSources") or [])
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
            child_names=[]
            for item in child:
                child_name=item if isinstance(item,str) else (item.get("filename") or item.get("name") if isinstance(item,dict) else None)
                if child_name and child_name!=dep: child_names.append(child_name)
            if not child_names: child_names=list((dep_meta.get("revisitResolution") or {}).get("externalSources") or [])
            for child_name in child_names: visit(child_name)
            visiting.remove(dep);visited.add(dep);ordered.append(dep)
        for dep in deps: visit(dep)
        if not deps: continue
        if (meta.get("revisitResolution") or {}).get("unresolvedCount",0):
            errors.append("unresolved-revisit-records:"+str(meta["revisitResolution"]["unresolvedCount"]))
        if errors: 
            print(f"SKIP {name}: {'; '.join(sorted(set(errors)))}")
            continue
        resource_names=[name]+ordered
        resources=[]
        for resource_name in resource_names:
            info=indexed[resource_name];path=archives/resource_name
            digest=hashes[resource_name]
            resources.append({
                "name":resource_name,
                "path":"../"+resource_name,
                "hash":digest,
                "size":path.stat().st_size,
                "crawlId":(snapshots.get(resource_name,{ }).get("crawlId") or resource_name.rsplit(".",1)[0])
            })
        manifest={
            "profile":"multi-wacz-package",
            "id":"replay-"+name.removesuffix(".wacz"),
            "description":"Replay manifest including verified revisit dependencies for "+name,
            "resources":resources
        }
        target=output_dir/(name+".json")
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
