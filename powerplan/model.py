from dataclasses import dataclass, replace
from collections import Counter
import random

@dataclass(frozen=True)
class Op:
    key: str
    machine: str
    duration: int
    kw: int

@dataclass(frozen=True)
class Job:
    key: str
    due: int
    priority: int
    ops: tuple[Op, ...]

@dataclass(frozen=True)
class Problem:
    jobs: tuple[Job, ...]
    caps: tuple[int, ...]
    background: tuple[int, ...]
    tariff: tuple[int, ...]
    blackout: tuple[tuple[str,int,int], ...] = ()
    now: int = 0
    previous: dict | None = None
    step_minutes: int = 30

    def frozen(self):
        return {k:t for k,t in (self.previous or {}).items() if t < self.now}

    def state(self):
        return self.__dict__ | {"jobs":[{"key":j.key,"due":j.due,"priority":j.priority,
            "ops":[o.__dict__ for o in j.ops]} for j in self.jobs]}

def score(p, starts, load):
    energy_units=sum((kw-bg)*rate for kw,bg,rate in zip(load,p.background,p.tariff))
    skipped=sum(j.priority for j in p.jobs if not all(type(starts.get(o.key)) is int and 0<=starts[o.key] and starts[o.key]+o.duration<=j.due for o in j.ops))
    churn=sum(abs(starts[k]-v) for k,v in (p.previous or {}).items()
              if type(starts.get(k)) is int and k not in p.frozen())
    return {"missed_priority":skipped,"moved_slots":churn,"energy_units":energy_units,
            "peak_kw":max(load,default=0),"done_orders":sum(all(type(starts.get(o.key)) is int and 0<=starts[o.key] and starts[o.key]+o.duration<=j.due for o in j.ops) for j in p.jobs)}

def verify(p, starts):
    err=[]; load=list(p.background); cells=set(); missed=[]; h=len(p.caps)
    known={o.key for j in p.jobs for o in j.ops}
    if set(starts)-known: err.append("unknown operation")
    fixed=p.frozen()
    for k,t in fixed.items():
        if starts.get(k)!=t: err.append(f"frozen operation changed: {k}")
    for j in p.jobs:
        count=sum(o.key in starts for o in j.ops)
        if not count:
            missed.append(j.key)
            continue
        if count!=len(j.ops): err.append(f"partial order: {j.key}")
        end=0
        for o in j.ops:
            if o.key not in starts: continue
            t=starts[o.key]
            if type(t) is not int or t<0 or t+o.duration>h:
                err.append(f"time/deadline: {o.key}")
                continue
            if t+o.duration>j.due: err.append(f"deadline: {o.key}")
            if o.key not in fixed and t<p.now: err.append(f"past start: {o.key}")
            if t<end: err.append(f"precedence: {o.key}")
            end=t+o.duration
            for m,a,b in p.blackout:
                if m==o.machine and t<b and end>a: err.append(f"blackout: {o.key}")
            for i in range(t,end):
                if (o.machine,i) in cells: err.append(f"machine overlap: {o.machine} @ {i}")
                cells.add((o.machine,i))
                load[i]+=o.kw
    for i,(kw,cap) in enumerate(zip(load,p.caps)):
        if kw>cap: err.append(f"capacity: {i} ({kw} > {cap} kW)")
    return {"valid":not err,"errors":err,"load":load,"missed":missed,"metrics":score(p,starts,load)}

def bounds(p,j,o):
    fixed=p.frozen()
    if o.key in fixed:
        cand=[fixed[o.key]]
    else:
        i=j.ops.index(o)
        earliest=max(p.now,sum(i.duration for i in j.ops[:i]))
        latest=min(j.due,len(p.caps))-sum(i.duration for i in j.ops[i:])
        cand=range(earliest,latest+1)
    return [t for t in cand if t>=0 and t+o.duration<=min(j.due,len(p.caps))
            and not any(m==o.machine and t<b and t+o.duration>a for m,a,b in p.blackout)
            and all(p.background[s]+o.kw<=p.caps[s] for s in range(t,t+o.duration))]

def greedy(p):
    starts={}; load=list(p.background); busy=set(); frozen=p.frozen()
    jobs=sorted(p.jobs,key=lambda j:(not any(o.key in frozen for o in j.ops),j.due,-j.priority,j.key))
    for j in jobs:
        tentative=[]; end=0
        for op in j.ops:
            ok=None
            for t in bounds(p,j,op):
                if t<end: continue
                if all((op.machine,s) not in busy and load[s]+op.kw<=p.caps[s] for s in range(t,t+op.duration)):
                    ok=t
                    break
            if ok is None:
                for o,t in tentative:
                    for s in range(t,t+o.duration):
                        load[s]-=o.kw
                        busy.remove((o.machine,s))
                break
            end=ok+op.duration
            tentative.append((op,ok))
            for s in range(ok,end):
                load[s]+=op.kw
                busy.add((op.machine,s))
        else:
            starts.update((o.key,t) for o,t in tentative)
    return starts

def tiny():
    return Problem((Job("A",5,4,(Op("A-1","M1",2,70),Op("A-2","M3",1,15))),
        Job("B",5,3,(Op("B","M2",2,55),)),Job("C",5,2,(Op("C","M3",2,20),))),
        (100,)*5,(20,)*5,(2,3,5,4,1))

def demo():
    jobs=[]
    rows=[("P-101",16,9,[(1,3,65),(3,2,32)]),("P-102",14,8,[(2,4,55),(4,2,28)]),
        ("P-103",18,7,[(1,2,64),(4,3,38)]),("P-104",15,7,[(3,3,35),(2,2,56)]),
        ("P-105",18,5,[(4,2,42),(1,2,61)]),("P-106",19,4,[(2,3,54),(3,3,42)]),
        ("P-107",21,3,[(3,4,44),(4,2,34)]),("P-108",23,2,[(1,2,69),(2,3,52)])]
    for k,d,v,rr in rows:
        jobs.append(Job(k,d,v,tuple(Op(f"{k}.{n+1}",f"M{m}",s,w) for n,(m,s,w) in enumerate(rr))))
    return Problem(tuple(jobs),(160,)*24,(24,)*24,(2,)*5+(4,)*7+(7,)*6+(3,)*6,
                   (("M4",10,12),))

def naive(p):
    starts={}; free=Counter()
    for j in p.jobs:
        end=p.now
        for o in j.ops:
            t=max(end,free[o.machine]); end=t+o.duration
            for m,a,b in p.blackout:
                if m==o.machine and t<b and end>a: t=b; end=t+o.duration
            starts[o.key]=t; free[o.machine]=end
    return starts

def synthetic(seed, n):
    rng=random.Random(seed); h=48; machines=8
    return Problem(tuple(Job(f"J{i:03}",rng.randint(15,h),rng.randint(1,9),
        tuple(Op(f"J{i:03}.{k}",f"M{rng.randint(1,machines)}",rng.randint(1,4),
                 rng.randint(14,55)) for k in range(rng.randint(2,3))))
        for i in range(n)), (145,)*14+(105,)*16+(145,)*18, (21,)*h,
        (2,)*12+(5,)*12+(8,)*12+(3,)*12, (("M2",10,14),("M6",24,29)))

