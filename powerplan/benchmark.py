import argparse, json
from dataclasses import replace
from .model import demo, tiny, synthetic, greedy, verify
from .solver import solve

def run(seconds):
    cases=[("small_exact",tiny()),
           ("demo_110kW",replace(demo(),caps=(110,)*24)),
           ("seed_11_24_orders",synthetic(11,24)),
           ("seed_29_60_orders",synthetic(29,60)),
           ("seed_37_120_orders",synthetic(37,120))]
    report=[]
    for name,p in cases:
        baseline=verify(p,greedy(p))
        assert baseline["valid"]
        result=solve(p,seconds)
        r=result["report"]
        if r is not None: assert r["valid"]
        report.append({"case":name,"orders":len(p.jobs),"operations":sum(len(j.ops) for j in p.jobs),
            "slots":len(p.caps),"baseline":baseline["metrics"],"status":result["status"],
            "algorithm":result["algorithm"],"plan":r["metrics"] if r else None,
            "violation_count":len(r["errors"]) if r else None,"elapsed_ms":result["elapsed_ms"],
            "solver_ms":result["solver_ms"]})
    return report

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--seconds",type=float,default=3)
    a=p.parse_args()
    if not 0<a.seconds<=120:p.error("seconds must be positive and at most 120")
    print(json.dumps(run(a.seconds),indent=2))

