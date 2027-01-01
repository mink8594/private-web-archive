#!/usr/bin/env python3
"""Bounded recovery controller for the website archive workflow.

This agent applies only reviewed, deterministic repairs. Unknown failures are
recorded for human review; it never deletes or rewrites existing WACZ files.
"""
import json, os, re, subprocess, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

STATE = Path("archives/agent-state.json")
WORKFLOW = Path(".github/workflows/weekly-archive.yml")
REPO = os.environ["GITHUB_REPOSITORY"]
RUN_ID = os.environ.get("FAILED_RUN_ID", "")
CONCLUSION = os.environ.get("RUN_CONCLUSION", "")
NOW = datetime.now(timezone.utc)

def load():
    if STATE.exists():
        return json.loads(STATE.read_text())
    return {"failure_streak": 0, "next_retry_at": None, "last_processed_run": None}

def save(s):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(s, indent=2) + "\n")

def git_commit(paths, message):
    subprocess.run(["git","config","user.name","github-actions[bot]"],check=True)
    subprocess.run(["git","config","user.email","41898282+github-actions[bot]@users.noreply.github.com"],check=True)
    subprocess.run(["git","add",*paths],check=True)
    p=subprocess.run(["git","commit","-m",message],text=True,capture_output=True)
    if p.returncode not in (0,1): raise RuntimeError(p.stderr)
    if p.returncode == 0:
        last_error=None
        for attempt in range(5):
            push=subprocess.run(["git","push"],text=True,capture_output=True)
            if push.returncode == 0:
                last_error=None
                break
            last_error=push.stderr or push.stdout
            # Rebase only the agent's own local commit onto the latest main.
            fetch=subprocess.run(["git","fetch","origin","main"],text=True,capture_output=True)
            if fetch.returncode != 0:
                last_error += "\\n" + (fetch.stderr or fetch.stdout)
                break
            rebase=subprocess.run(["git","rebase","origin/main"],text=True,capture_output=True)
            if rebase.returncode != 0:
                subprocess.run(["git","rebase","--abort"],capture_output=True)
                last_error += "\\n" + (rebase.stderr or rebase.stdout)
                break
        if last_error:
            raise RuntimeError("Unable to push recovery-agent commit after retries: " + last_error)

def schedule_verification_retry(state):
    count=int(state.get("verification_retry_count",0))
    if count>=4:
        state["next_retry_at"]=None
        state["status"]="publication-verification-retry-exhausted"
        return None
    delay_hours=2**count
    state["verification_retry_count"]=count+1
    state["next_retry_at"]=(NOW+timedelta(hours=delay_hours)).isoformat()
    state["status"]="publication-verification-retry-pending"
    return delay_hours

def log_text():
    p=subprocess.run(["gh","run","view",RUN_ID,"--repo",REPO,"--log-failed"],text=True,capture_output=True)
    return p.stdout + "\n" + p.stderr

def fetch_run_jobs():
    """Read workflow step outcomes so a skipped/no-op run cannot be called a publication."""
    endpoint=f"repos/{REPO}/actions/runs/{RUN_ID}/jobs?per_page=100"
    p=subprocess.run(["gh","api",endpoint],text=True,capture_output=True,check=True)
    payload=json.loads(p.stdout)
    jobs=payload.get("jobs",[])
    if not isinstance(jobs,list) or not jobs:
        raise RuntimeError("Workflow run has no readable jobs; publication cannot be verified")
    return jobs

def archive_attempt_status(jobs):
    """Classify capture+publish steps; only two successful steps count as a run."""
    wanted={
        "Check website and create WACZ":None,
        "Publish WACZ and archive manifest":None,
    }
    for job in jobs:
        for step in job.get("steps",[]):
            name=step.get("name")
            if name in wanted:
                outcome=step.get("conclusion") or step.get("status")
                if wanted[name] is not None and wanted[name] != outcome:
                    raise RuntimeError(f"Duplicate workflow step with conflicting outcome: {name}")
                wanted[name]=outcome
    if any(value is None for value in wanted.values()):
        raise RuntimeError("Workflow run is missing capture or publication step evidence")
    values=list(wanted.values())
    if values==["skipped","skipped"]:
        return "not-attempted"
    if values==["success","success"]:
        return "published"
    return "incomplete"

def deterministic_repair(log):
    text=WORKFLOW.read_text()
    changed=False
    repairs=[]
    # Repair the known Browsertrix singular collection directory mismatch.
    if "crawls/collections/taniecerotycznygdansk" in text:
        text=text.replace("crawls/collections/taniecerotycznygdansk","crawls/collection/taniecerotycznygdansk")
        changed=True; repairs.append("Corrected Browsertrix collection output directory")
    # Keep newline escapes valid in Python source embedded in YAML.
    bad='json.dumps({"resources": resources}, ensure_ascii=False, indent=2) + "\\\\n"'
    good='json.dumps({"resources": resources}, ensure_ascii=False, indent=2) + "\\n"'
    if bad in text:
        text=text.replace(bad,good); changed=True; repairs.append("Corrected MultiWACZ JSON newline")
    # Do not attempt speculative edits for arbitrary errors.
    if changed:
        WORKFLOW.write_text(text)
    return changed, repairs

def verify_published():
    import hashlib, zipfile
    index_path=Path("archives/index.json")
    manifest_path=Path("archives/multiwacz.json")
    if not index_path.is_file() or not manifest_path.is_file():
        raise RuntimeError("index.json or multiwacz.json is missing")
    items=json.loads(index_path.read_text())
    manifest=json.loads(manifest_path.read_text())
    resources={r.get("name"):r for r in manifest.get("resources",[]) if isinstance(r,dict)}
    if not items or not resources:
        raise RuntimeError("archive index or MultiWACZ resource list is empty")

    indexed={}
    indexed_crawl_ids={}
    for item in items:
        name=item.get("name")
        if not isinstance(name,str) or Path(name).name != name or not name.endswith(".wacz"):
            raise RuntimeError(f"invalid archive index entry: {name!r}")
        path=Path("archives")/name
        if not path.is_file():
            raise RuntimeError(f"indexed archive is missing from disk: {name}")
        size=path.stat().st_size
        if size <= 0 or (item.get("size") is not None and size != int(item["size"])):
            raise RuntimeError(f"indexed archive size mismatch: {name}")
        with zipfile.ZipFile(path) as zf:
            bad=zf.testzip()
            if bad:
                raise RuntimeError(f"corrupt WACZ {name}: {bad}")
            if "datapackage.json" not in zf.namelist():
                raise RuntimeError(f"datapackage.json missing in {name}")
        indexed[name]=path
        indexed_crawl_ids[name]=item.get("crawlId")

    # In SAFE REPLAY mode the manifest intentionally contains only the current
    # standalone WACZ. Historical standalone WACZ files remain indexed and
    # independently validated; they are not required to be MultiWACZ resources.
    for name,r in resources.items():
        path=indexed.get(name)
        if path is None:
            raise RuntimeError(f"MultiWACZ resource is not present in archive index: {name}")
        digest=hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != r.get("hash") or path.stat().st_size != int(r.get("size",-1)):
            raise RuntimeError(f"hash/size mismatch in MultiWACZ: {name}")
        crawl_id=r.get("crawlId")
        if (not isinstance(crawl_id,str) or not re.fullmatch(r"[A-Za-z0-9._:-]{1,200}",crawl_id) or
            ".." in crawl_id):
            raise RuntimeError(f"crawlId is missing or invalid in MultiWACZ: {name}")
        expected_crawl_id=indexed_crawl_ids.get(name)
        if expected_crawl_id and crawl_id!=expected_crawl_id:
            raise RuntimeError(f"MultiWACZ crawlId does not match archive index metadata: {name}")
    if not Path("replay.html").is_file() or not Path("index.html").is_file():
        raise RuntimeError("archive viewer entry points are missing")
    print(f"Verified {len(indexed)} indexed standalone WACZ files and {len(resources)} current manifest resources.")

def main():
    s=load()
    mode=os.environ.get("AGENT_MODE","event")
    if mode=="event":
        if CONCLUSION=="cancelled":
            print("Archive run was cancelled; cancellation is not treated as a capture failure.")
            return
        if not RUN_ID or s.get("last_processed_run")==RUN_ID:
            print("Run already processed or missing; no action.")
            return
        s["last_processed_run"]=RUN_ID
        if CONCLUSION=="success":
            try:
                attempt_status=archive_attempt_status(fetch_run_jobs())
            except Exception as exc:
                s["failure_streak"]=int(s.get("failure_streak",0))+1
                delay_hours=schedule_verification_retry(s)
                s.update({"last_failure_run":RUN_ID,"last_error_excerpt":str(exc)})
                save(s); git_commit([str(STATE)],"Agent: schedule retry after missing archive run evidence")
                if delay_hours is None:
                    print(f"Archive run evidence unavailable: {exc}; retry budget exhausted")
                else:
                    print(f"Archive run evidence unavailable: {exc}; retry in {delay_hours} hour(s)")
                return
            if attempt_status=="not-attempted":
                s.update({"status":"no-archive-attempt","last_noop_run":RUN_ID,
                          "last_noop_at":NOW.isoformat(),"next_retry_at":None})
                save(s); git_commit([str(STATE)],"Agent: record scheduled archive no-op")
                print("Weekly workflow was a no-op (capture and publish were skipped); existing files are not counted as a new successful archive.")
                return
            try:
                if attempt_status!="published":
                    raise RuntimeError("Workflow reported success but capture and publication steps did not both succeed")
                verify_published()
            except Exception as exc:
                s["failure_streak"]=int(s.get("failure_streak",0))+1
                delay_hours=schedule_verification_retry(s)
                s.update({"last_failure_run":RUN_ID,"last_error_excerpt":str(exc)})
                save(s); git_commit([str(STATE)],"Agent: schedule bounded retry after archive publication verification failure")
                if delay_hours is None:
                    print(f"Publication verification failed: {exc}; 1h/2h/4h/8h retry budget exhausted")
                else:
                    print(f"Publication verification failed: {exc}; retry in {delay_hours} hour(s)")
                return
            s.update({"failure_streak":0,"verification_retry_count":0,"next_retry_at":None,"last_success_run":RUN_ID,"last_success_at":NOW.isoformat(),"status":"verified"})
            save(s); git_commit([str(STATE)],"Agent: mark archive publication verified")
            print("Archive files, MultiWACZ hashes, crawl IDs and replay entry points verified.")
            return
        log=log_text()
        Path(os.environ.get("RUNNER_TEMP","/tmp"),"archive-failure.log").write_text(log)
        changed,repairs=deterministic_repair(log)
        s["failure_streak"]=int(s.get("failure_streak",0))+1
        # The weekly workflow owns the 1h/2h/4h/8h retry schedule for crawl failures.
        # Do not create a second, faster retry queue here.
        s["next_retry_at"]=None
        s["last_failure_run"]=RUN_ID
        s["last_failure_at"]=NOW.isoformat()
        s["last_repairs"]=repairs
        s["last_error_excerpt"]=log[-6000:]
        s["status"]="repair-committed" if changed else "retry-managed-by-weekly-workflow" 
        save(s)
        paths=[str(STATE)]
        if changed: paths.append(str(WORKFLOW))
        git_commit(paths,"Agent: repair known archive failure" if changed else "Agent: record archive failure; weekly workflow owns retry")
        if changed:
            subprocess.run(["gh","workflow","run","weekly-archive.yml","--repo",REPO,"--ref","main"],check=True)
            s["last_dispatch_at"]=NOW.isoformat()
            save(s); git_commit([str(STATE)],"Agent: dispatch archive run after safe repair")
        print(json.dumps({"changed":changed,"repairs":repairs,"retry_managed_by":"weekly-archive" if not changed else "immediate-safe-repair","status":s["status"]}))
        return
    # Scheduled recovery: dispatch one retry when due; cap retries to avoid loops.
    due=s.get("next_retry_at")
    if not due or NOW < datetime.fromisoformat(due):
        print("No recovery attempt due.")
        return
    if int(s.get("verification_retry_count",0))>=4:
        print("Publication verification retry safety limit reached; create/inspect the issue before further retries.")
        sys.exit(2)
    subprocess.run(["gh","workflow","run","weekly-archive.yml","--repo",REPO,"--ref","main"],check=True)
    s["next_retry_at"]=None
    s["last_dispatch_at"]=NOW.isoformat()
    save(s); git_commit([str(STATE)],"Agent: dispatch scheduled archive recovery attempt")
    print("Dispatched recovery attempt.")

if __name__=="__main__":
    main()
