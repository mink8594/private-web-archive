#!/usr/bin/env python3
"""Compare page coverage with previous snapshot and report archive growth."""
import argparse, json
from pathlib import Path
ap=argparse.ArgumentParser()
ap.add_argument("--audit",type=Path,required=True)
ap.add_argument("--audits-dir",type=Path,required=True)
ap.add_argument("--index",type=Path,required=True)
ap.add_argument("--output",type=Path,required=True)
a=ap.parse_args()
current=json.loads(a.audit.read_text(encoding="utf-8"))
previous_path=None
previous={"captured_urls":[]}
for p in sorted(a.audits_dir.glob("page-audit-*.json"),reverse=True):
    if p.resolve()==a.audit.resolve(): continue
    try:
        d=json.loads(p.read_text(encoding="utf-8"))
        if isinstance(d.get("captured_urls"),list):
            previous_path,previous=p,d
            break
    except Exception: pass
now=set(current.get("captured_urls",[])); before=set(previous.get("captured_urls",[]))
index=json.loads(a.index.read_text(encoding="utf-8")) if a.index.exists() else []
total=sum(int(x.get("size") or 0) for x in index)
result={
 "previous_audit":previous_path.name if previous_path else None,
 "new_urls":sorted(now-before),"no_longer_captured_urls":sorted(before-now),
 "new_url_count":len(now-before),"no_longer_captured_count":len(before-now),
 "current_captured_count":len(now),"previous_captured_count":len(before),
 "indexed_archive_count":len(index),"indexed_wacz_total_bytes":total,
 "indexed_wacz_total_mib":round(total/1048576,2),
 "size_warning":total>=500*1024*1024,"size_critical":total>=900*1024*1024
}
a.output.parent.mkdir(parents=True,exist_ok=True)
a.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\\n",encoding="utf-8")
print(f"Porównanie: +{result['new_url_count']} nowych URL, -{result['no_longer_captured_count']} względem poprzedniej migawki")
print(f"WACZ w indeksie: {result['indexed_archive_count']}, łącznie {result['indexed_wacz_total_mib']} MiB")
if result["size_critical"]: print("OSTRZEŻENIE KRYTYCZNE: suma WACZ przekroczyła 900 MiB")
elif result["size_warning"]: print("OSTRZEŻENIE: suma WACZ przekroczyła 500 MiB")
