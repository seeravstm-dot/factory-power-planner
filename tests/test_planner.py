from dataclasses import replace
import json, tempfile, threading, unittest
from pathlib import Path
from urllib import request, error
from powerplan.model import demo, tiny, verify, greedy, naive, synthetic
from powerplan.solver import solve
from powerplan.server import Store, Server, Conflict

class TestModel(unittest.TestCase):
    def test_pitched_fixture(self):
        p=tiny()
        b=verify(p,{"A-1":0,"A-2":2,"B":0,"C":0})
        self.assertEqual(b["metrics"]["peak_kw"],165)
        self.assertFalse(b["valid"])
        x=solve(p)
        self.assertEqual(x["status"],"OPTIMAL")
        self.assertEqual(x["report"]["metrics"]["peak_kw"],95)
        self.assertEqual(x["report"]["metrics"]["done_orders"],3)

    def test_shock_has_zero_violations(self):
        p=replace(demo(),caps=(110,)*24)
        x=solve(p)
        self.assertTrue(x["report"]["valid"])
        self.assertLessEqual(x["report"]["metrics"]["peak_kw"],110)

    def test_no_feasible_frozen_schedule(self):
        p=replace(tiny(),now=1,previous={"A-1":0},caps=(100,80,100,100,100))
        x=solve(p)
        self.assertEqual(x["status"],"INFEASIBLE")
        self.assertIsNone(x["starts"])
        self.assertIn("capacity: 1 (90 > 80 kW)",x["diagnostics"])

    def test_frozen_must_not_move(self):
        p=replace(tiny(),now=1,previous={"A-1":0})
        x=solve(p)
        self.assertEqual(x["starts"]["A-1"],0)
        self.assertFalse(verify(p,x["starts"]|{"A-1":1})["valid"])

    def test_wrong_order_rejected(self):
        r=verify(tiny(),{"A-1":2,"A-2":0})
        self.assertIn("precedence: A-2",r["errors"])

    def test_partial_order_rejected(self):
        self.assertIn("partial order: A",verify(tiny(),{"A-1":0})["errors"])

    def test_machine_overlap_rejected(self):
        r=verify(tiny(),{"A-1":0,"A-2":2,"C":2})
        self.assertTrue(any("machine overlap" in e for e in r["errors"]))

    def test_maintenance_and_late_starts_reported(self):
        p=replace(tiny(),blackout=(("M2",1,3),))
        self.assertIn("blackout: B",verify(p,{"B":0})["errors"])
        short=replace(p,jobs=(replace(p.jobs[0],due=3),*p.jobs[1:]))
        self.assertIn("deadline: A-1", verify(short,{"A-1":2,"A-2":4})["errors"])

    def test_background_alone_can_be_infeasible(self):
        self.assertEqual(solve(replace(tiny(),caps=(10,)*5))["status"],"INFEASIBLE")

    def test_timeout_uses_validator(self):
        x=solve(tiny(),seconds=0)
        self.assertEqual(x["algorithm"],"verified_greedy_fallback")
        self.assertTrue(x["report"]["valid"])

    def test_baseline_same_constraints(self):
        p=synthetic(3,28)
        self.assertTrue(verify(p,greedy(p))["valid"])

class TestStore(unittest.TestCase):
    shape={"id":"c1","type":"cap","from":2,"to":4,"kw":110}

    def test_duplicate_is_noop(self):
        s=Store()
        self.assertFalse(s.event(self.shape)["duplicate"])
        self.assertTrue(s.event(self.shape)["duplicate"])
        self.assertEqual(s.snapshot()[0],1)

    def test_id_collision_does_not_advance(self):
        s=Store()
        s.event(self.shape)
        with self.assertRaises(Conflict):s.event(self.shape|{"kw":90})
        self.assertEqual(s.snapshot()[0],1)

    def test_snapshot_persists_reopen(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"events.sqlite"
            s=Store(path);s.event(self.shape);s.db.close()
            t=Store(path)
            self.assertEqual(t.snapshot()[1].caps[2:4],(110,110))
            self.assertTrue(t.event(self.shape)["duplicate"])
            t.db.close()

    def test_plan_rejected_when_telemetry_changes(self):
        s=Store(fixture=tiny)
        r=s.propose()
        s.event(self.shape)
        with self.assertRaises(Conflict):s.apply(r["version"],r["starts"])

    def test_accepted_plan_survives_advance(self):
        s=Store(fixture=tiny)
        r=s.propose()
        result=s.apply(r["version"],r["starts"])
        self.assertEqual(result["version"],1)
        s.event({"id":"clock","type":"clock","slot":1})
        self.assertEqual(s.snapshot()[1].frozen(),{k:t for k,t in r["starts"].items() if t<1})

    def test_scenario_never_writes(self):
        s=Store(fixture=tiny)
        r=s.propose(99)
        self.assertTrue(r["what_if"])
        self.assertEqual(s.snapshot()[1].caps,(100,)*5)

    def test_malformed_and_historical_update(self):
        s=Store()
        s.event({"id":"clock","type":"clock","slot":4})
        with self.assertRaises(ValueError):s.event(self.shape)
        with self.assertRaises(ValueError):s.event(self.shape|{"from":4,"to":5,"kw":True})

class TestHTTP(unittest.TestCase):
    def setUp(self):
        self.server=Server(("127.0.0.1",0),Store(fixture=tiny))
        self.base=f"http://127.0.0.1:{self.server.server_port}"
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.thread.join()
    def post(self,path,payload,headers=None):
        r=request.Request(self.base+path,data=json.dumps(payload).encode(),
            headers={"Content-Type":"application/json"}|(headers or {}))
        with request.urlopen(r,timeout=7) as res:return json.load(res)

    def test_ui_and_apply(self):
        with request.urlopen(self.base+"/") as res:self.assertIn("FACTORY POWER PLANNER",res.read().decode())
        p=self.post("/api/plan",{})
        a=self.post("/api/apply",{"version":p["version"],"starts":p["starts"]})
        self.assertEqual(a["version"],1)

    def test_cross_origin_forbidden(self):
        with self.assertRaises(error.HTTPError) as ctx:self.post("/api/plan",{},{"Origin":"http://example.com"})
        self.assertEqual(ctx.exception.code,403)

if __name__=="__main__": unittest.main()

