"""Deterministic event replay; emits a report rather than controlling equipment."""
import json
from .model import tiny
from .server import Store, Conflict

def run():
    s=Store(fixture=tiny)
    first=s.propose()
    assert first["report"]["valid"]
    s.apply(first["version"],first["starts"])
    a=first["starts"]["A-1"]
    s.event({"id":"advance","type":"clock","slot":a+1})
    pending=s.propose()
    drop={"id":"derating","type":"cap","from":a+1,"to":a+2,"kw":80}
    applied=s.event(drop)
    dup=s.event(drop)
    try: s.apply(pending["version"],pending["starts"])
    except Conflict: stale=True
    else: stale=False
    new=s.propose()
    assert stale and dup["duplicate"] and new["status"]=="INFEASIBLE"
    return {"scenario":"fixed in-flight job consumes 90 kW with background; cap drops to 80 kW",
            "clock":a+1,"event_version":applied["version"],"duplicates_ignored":1,
            "stale_plan_rejected":stale,"new_plan_status":new["status"],
            "diagnostics":new["diagnostics"],"final_version":s.snapshot()[0]}

if __name__=="__main__": print(json.dumps(run(),ensure_ascii=False,indent=2))

