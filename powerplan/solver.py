from time import perf_counter
from ortools.sat.python import cp_model
from .model import bounds, greedy, verify

def solve(p, seconds=2.5):
    """Integer job shop with per-slot energy constraints and independent verifier."""
    tick=perf_counter()
    m=cp_model.CpModel()
    h=len(p.caps)
    kw=[[] for _ in p.caps]
    machine={}
    drop=[]; changes=[]; cost=[]; marks={}; present={}
    prior=p.previous or {}
    fixed=p.frozen()
    b=greedy(p)
    b_valid=verify(p,b)["valid"]
    for job in p.jobs:
        keep=m.new_bool_var(f"keep_{job.key}")
        present[job.key]=keep
        drop.append(job.priority*(1-keep))
        if any(o.key in fixed for o in job.ops): m.add(keep==1)
        prev_start=None
        prev_duration=0
        for o in job.ops:
            tchoices=bounds(p,job,o)
            marks[o.key]=opts={t:m.new_bool_var(f"{o.key}@{t}") for t in tchoices}
            m.add(sum(opts.values())==keep)
            start=sum(t*x for t,x in opts.items())
            if prev_start is not None: m.add(start>=prev_start+prev_duration).only_enforce_if(keep)
            prev_start,prev_duration=start,o.duration
            for t,x in opts.items():
                for k in range(t,t+o.duration):
                    kw[k].append(o.kw*x)
                    machine.setdefault((o.machine,k),[]).append(x)
                if o.key in prior and o.key not in fixed:
                    changes.append(abs(t-prior[o.key])*x)
                cost.append(o.kw*sum(p.tariff[t:t+o.duration])*x)
    for xs in machine.values():
        if len(xs)>1: m.add_at_most_one(xs)
    peak=m.new_int_var(0,max(p.caps),"peak_kw")
    for i,vals in enumerate(kw):
        power=sum(vals)+p.background[i]
        m.add(power<=p.caps[i])
        m.add(peak>=power)
    # One unit of a higher objective dominates the entire range of lower objectives.
    energy_max=sum(a*b for a,b in zip(p.caps,p.tariff))
    churn_max=h*sum(k not in fixed for k in prior)
    peak_weight=energy_max+1
    churn_weight=(max(p.caps)+1)*peak_weight
    priority_weight=(churn_max+1)*churn_weight
    m.minimize(priority_weight*sum(drop)+churn_weight*sum(changes)+peak_weight*peak+sum(cost))
    if b_valid:
        for j in p.jobs:
            m.add_hint(present[j.key],int(j.ops[0].key in b))
        for k,opts in marks.items():
            for t,x in opts.items(): m.add_hint(x,int(b.get(k)==t))
        m.add_hint(peak,max(verify(p,b)["load"]))
    slv=cp_model.CpSolver()
    slv.parameters.num_search_workers=1
    slv.parameters.random_seed=2026
    slv.parameters.max_time_in_seconds=seconds
    status=slv.solve(m)
    name=slv.status_name(status)
    algorithm="cp_sat"
    if status in (cp_model.OPTIMAL,cp_model.FEASIBLE):
        starts={key:t for key,opts in marks.items() for t,x in opts.items() if slv.value(x)}
    elif status==cp_model.UNKNOWN and b_valid:
        starts=b
        algorithm="verified_greedy_fallback"
    else:
        starts=None
    report=None if starts is None else verify(p,starts)
    if report and not report["valid"]:
        raise RuntimeError("Planner output failed independent validation")
    if name=="INFEASIBLE":
        detail=verify(p,fixed)["errors"]
        diagnostics=[v for v in detail if v.startswith(("capacity:", "blackout:"))]
    else:
        diagnostics=[]
    return {"status":name,"algorithm":algorithm,"starts":starts,"report":report,
            "diagnostics":diagnostics,"missed_reasons":explain(p,starts,report) if report else {},"elapsed_ms":round((perf_counter()-tick)*1000,3),
            "solver_ms":round(slv.wall_time*1000,3)}


def explain(p, starts, report):
    reasons={}
    for j in p.jobs:
        if j.key not in report["missed"]: continue
        absent=[o.key for o in j.ops if not bounds(p,j,o)]
        if absent:
            reasons[j.key]={"type":"no_individual_window","operations":absent}
        else:
            reasons[j.key]={"type":"not_selected_in_joint_schedule","operations":[]}
    return reasons

