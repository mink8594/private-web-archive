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
    if p.returncode == 0: subprocess.run(["git","push"],check=True)

def log_text():
    p=subprocess.run(["gh","run","view",RUN_ID,"--repo",REPO,"--log-failed"],text=True,capture_output=True)
    return p.stdout + "\n" + p.stderr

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

def main():
    s=load()
    mode=os.environ.get("AGENT_MODE","event")
    if mode=="event":
        if not RUN_ID or s.get("last_processed_run")==RUN_ID:
            print("Run already processed or missing; no action.")
            return
        s["last_processed_run"]=RUN_ID
        if CONCLUSION=="success":
            s.update({"failure_streak":0,"next_retry_at":None,"last_success_run":RUN_ID,"last_success_at":NOW.isoformat()})
            save(s); git_commit([str(STATE)],"Reset archive recovery state after successful run")
            print("Successful archive run observed; retry counter reset.")
            return
        log=log_text()
        Path(os.environ.get("RUNNER_TEMP","/tmp"),"archive-failure.log").write_text(log)
        changed,repairs=deterministic_repair(log)
        s["failure_streak"]=int(s.get("failure_streak",0))+1
        delay=min(5*(2**(s["failure_streak"]-1)),60)
        # A workflow-file commit itself triggers the archive workflow via push;
        # do not dispatch a second overlapping attempt.
        s["next_retry_at"]=None if changed else (NOW+timedelta(minutes=delay)).isoformat()
        s["last_failure_run"]=RUN_ID
        s["last_failure_at"]=NOW.isoformat()
        s["last_repairs"]=repairs
        s["last_error_excerpt"]=log[-6000:]
        s["status"]="repair-committed" if changed else "retry-pending-review" 
        save(s)
        paths=[str(STATE)]
        if changed: paths.append(str(WORKFLOW))
        git_commit(paths,"Agent: repair known archive failure and schedule retry" if changed else "Agent: record archive failure and schedule bounded retry")
        print(json.dumps({"changed":changed,"repairs":repairs,"retry_minutes":None if changed else delay,"status":s["status"]}))
        return
    # Scheduled recovery: dispatch one retry when due; cap retries to avoid loops.
    due=s.get("next_retry_at")
    if not due or NOW < datetime.fromisoformat(due):
        print("No recovery attempt due.")
        return
    if int(s.get("failure_streak",0))>5:
        print("Retry safety limit reached; create/inspect the issue before further retries.")
        sys.exit(2)
    subprocess.run(["gh","workflow","run","weekly-archive.yml","--repo",REPO,"--ref","main"],check=True)
    s["next_retry_at"]=None
    s["last_dispatch_at"]=NOW.isoformat()
    save(s); git_commit([str(STATE)],"Agent: dispatch scheduled archive recovery attempt")
    print("Dispatched recovery attempt.")

if __name__=="__main__":
    main()
