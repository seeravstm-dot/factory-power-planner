# Factory Power Planner

An executable portfolio demo for a power-constrained job shop. A cap can change mid-shift; the planner searches for schedules while holding already started operations fixed. The simulator never contacts or controls equipment.

```bash
python -m pip install -r requirements.txt
python -m powerplan.server
go run ./telemetry
```

Run the Go command in a separate shell. Visit http://127.0.0.1:8765. Use the slider to solve a hypothetical scenario; that never mutates the SQLite simulation. The current scenario can be applied only while its source revision is still current. Graph colors show the starting plan, new plan and cap. All data is synthetic.

**Observed:** at 110 kW, a constrained greedy baseline scheduled 5/8 orders and CP-SAT scheduled 6/8 with a 108 kW peak and zero violations. The largest bundled synthetic benchmark contains 305 operations and kept, rather than improved, the greedy outcome within the time limit. Detailed outputs: [benchmark](benchmark.json), [replay](replay.json). Two of the five cases are solved to a proven optimum and come out identical anywhere; the three large ones stop on a three-second wall clock, so their plans depend on how fast the machine is. A [second run on different hardware](benchmark-windows.json) is included, and `tooling/check-claims.py` re-derives the quoted numbers in CI on Linux and Windows. Reproduce with `python tooling/check-claims.py`, `python -m powerplan.benchmark --seconds 3`, `python -m powerplan.replay`, `python -m unittest discover -v` and `go test ./...`.

This is not equipment control, a production scheduler, a savings claim or an electrical safety verification. The local model uses half-hour slots, synthetic static power per operation, known machine windows and integer scenario caps. A proposed plan is validated independently before it may become the simulation state.

