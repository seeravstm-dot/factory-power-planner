"""Re-run the numbers the README prints and fail if they moved.

Two of the benchmark cases are solved to a proven optimum, so their plans are a
fixed property of the model and must come out identical on any machine. The
other three stop on a wall-clock limit, so only their safety properties are
checked: a plan that passes the independent verifier with zero violations, and
the same solver status. The replay report is deterministic and compared whole.

Run from the repository root:

    python tooling/check-claims.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from powerplan.benchmark import run as run_benchmark
from powerplan.replay import run as run_replay

# Cases whose optimum is proven; their plans may not change.
EXACT = {"small_exact", "demo_110kW"}
SECONDS = 3


def main() -> int:
    recorded = json.loads((ROOT / "docs" / "benchmark.json").read_text(encoding="utf-8"))
    fresh = run_benchmark(SECONDS)
    failures = []

    by_name = {c["case"]: c for c in recorded}
    for case in fresh:
        name = case["case"]
        was = by_name.get(name)
        if was is None:
            failures.append(f"{name}: not present in docs/benchmark.json")
            continue
        if case["status"] != was["status"]:
            failures.append(f"{name}: status {was['status']} -> {case['status']}")
        if case["violation_count"]:
            failures.append(f"{name}: plan failed the verifier with {case['violation_count']} violations")
        for field in ("orders", "operations", "slots"):
            if case[field] != was[field]:
                failures.append(f"{name}: {field} {was[field]} -> {case[field]}")
        if case["baseline"] != was["baseline"]:
            failures.append(f"{name}: greedy baseline changed\n    was  {was['baseline']}\n    now  {case['baseline']}")
        if name in EXACT and case["plan"] != was["plan"]:
            failures.append(f"{name}: proven-optimal plan changed\n    was  {was['plan']}\n    now  {case['plan']}")
        verdict = "exact" if name in EXACT else "verified, time-limited"
        print(f"{name:20} {case['status']:10} {verdict:22} "
              f"done={case['plan']['done_orders'] if case['plan'] else '-'} "
              f"peak={case['plan']['peak_kw'] if case['plan'] else '-'} kW "
              f"violations={case['violation_count']}")

    recorded_replay = json.loads((ROOT / "docs" / "replay.json").read_text(encoding="utf-8"))
    fresh_replay = run_replay()
    if fresh_replay != recorded_replay:
        failures.append(f"replay changed\n    was  {recorded_replay}\n    now  {fresh_replay}")
    else:
        print(f"{'replay':20} {fresh_replay['new_plan_status']:10} "
              f"{'exact':22} duplicates_ignored={fresh_replay['duplicates_ignored']} "
              f"stale_plan_rejected={fresh_replay['stale_plan_rejected']}")

    if failures:
        print("\nFAILED:", file=sys.stderr)
        for f in failures:
            print("  " + f, file=sys.stderr)
        return 1
    print("\nEvery claim in the README reproduced.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
