import argparse, json, sqlite3, threading
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from .model import demo, greedy, naive, verify
from .solver import solve

WEB=Path(__file__).resolve().parent.parent/"web"

class Conflict(ValueError): pass

def integer(value, minimum, maximum, label):
    if type(value) is not int or not minimum<=value<=maximum:
        raise ValueError(f"{label}: expected integer in [{minimum}, {maximum}]")
    return value

class Store:
    def __init__(self,path=":memory:",fixture=demo):
        self.db=sqlite3.connect(path,check_same_thread=False)
        self.mu=threading.RLock()
        self.factory=fixture()
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS state(id INTEGER PRIMARY KEY CHECK(id=1),version INTEGER NOT NULL,body TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS events(event_id TEXT PRIMARY KEY,payload TEXT NOT NULL,version INTEGER NOT NULL);
        """)
        initial={"caps":self.factory.caps,"now":0,"previous":greedy(self.factory)}
        self.db.execute("INSERT OR IGNORE INTO state VALUES(1,0,?)",(json.dumps(initial),))
        self.db.commit()

    def snapshot(self):
        with self.mu:
            rev,body=self.db.execute("SELECT version,body FROM state WHERE id=1").fetchone()
            o=json.loads(body)
            return rev,replace(self.factory,caps=tuple(o["caps"]),now=o["now"],previous=o["previous"])

    def write(self,new,p):
        self.db.execute("UPDATE state SET version=?,body=? WHERE id=1",(new,
            json.dumps({"caps":p.caps,"now":p.now,"previous":p.previous})))

    def event(self,o):
        if not isinstance(o,dict): raise ValueError("expected event object")
        k=o.get("id"); kind=o.get("type")
        if not isinstance(k,str) or not k or len(k)>80: raise ValueError("invalid event id")
        shape={"cap":{"id","type","from","to","kw"},"clock":{"id","type","slot"}}
        if not isinstance(kind,str) or kind not in shape or set(o)!=shape[kind]:
            raise ValueError("unknown event type or fields")
        signed=json.dumps(o,sort_keys=True,separators=(",",":"))
        with self.mu,self.db:
            old=self.db.execute("SELECT payload,version FROM events WHERE event_id=?",(k,)).fetchone()
            if old:
                if old[0]!=signed: raise Conflict("event id reused with different payload")
                return {"duplicate":True,"version":old[1]}
            rev,p=self.snapshot()
            h=len(p.caps)
            if kind=="clock":
                slot=integer(o["slot"],p.now,h,"slot")
                # A previous recommendation whose start is in the past is treated
                # as executed only if it was accepted into the simulation.
                p=replace(p,now=slot)
            else:
                start=integer(o["from"],p.now,h-1,"from")
                end=integer(o["to"],start+1,h,"to")
                kw=integer(o["kw"],0,300,"kw")
                p=replace(p,caps=p.caps[:start]+(kw,)*(end-start)+p.caps[end:])
            self.write(rev+1,p)
            self.db.execute("INSERT INTO events VALUES(?,?,?)",(k,signed,rev+1))
            return {"duplicate":False,"version":rev+1}

    def apply(self, version, starts):
        integer(version,0,2**53-1,"version")
        if not isinstance(starts,dict) or any(type(x) is not int for x in starts.values()):
            raise ValueError("starts must map operation id to integer slot")
        with self.mu,self.db:
            rev,p=self.snapshot()
            if rev!=version: raise Conflict("stale revision; recalculate")
            v=verify(p,starts)
            if not v["valid"]: raise ValueError("schedule rejected: "+v["errors"][0])
            self.write(rev+1,replace(p,previous=starts))
            return {"version":rev+1,"report":v}

    def read(self):
        rev,p=self.snapshot()
        baseline=naive(p) if rev==0 else p.previous
        return {"version":rev,"problem":p.state(),"baseline":baseline,"baseline_report":verify(p,baseline)}

    def propose(self,kw=None):
        rev,p=self.snapshot()
        if kw is not None:
            kw=integer(kw,0,300,"cap_kw")
            p=replace(p,caps=p.caps[:p.now]+(kw,)*(len(p.caps)-p.now))
        return {"version":rev,"what_if":kw is not None,"caps":p.caps,**solve(p)}

class Handler(BaseHTTPRequestHandler):
    def reply(self,status,data,content="application/json; charset=utf-8"):
        if not isinstance(data,bytes): data=json.dumps(data,ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type",content)
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Security-Policy","default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        self.send_header("Content-Length",str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path=="/api/state": self.reply(200,self.server.store.read()); return
        static={"/":("index.html","text/html"),"/app.js":("app.js","text/javascript"),"/style.css":("style.css","text/css")}
        if self.path not in static: self.reply(404,{"error":"not found"}); return
        name,mime=static[self.path]
        self.reply(200,(WEB/name).read_bytes(),mime+"; charset=utf-8")

    def do_POST(self):
        if self.path not in {"/api/plan","/api/events","/api/apply"}:
            self.reply(404,{"error":"not found"}); return
        try:
            hosts={f"127.0.0.1:{self.server.server_port}",f"localhost:{self.server.server_port}"}
            host=self.headers.get("Host")
            origin=self.headers.get("Origin")
            if host not in hosts or (origin is not None and origin!="http://"+host):
                self.reply(403,{"error":"only same-origin local requests are allowed"}); return
            n=integer(int(self.headers.get("Content-Length","-1")),0,65_536,"Content-Length")
            if self.headers.get_content_type()!="application/json": raise ValueError("expected application/json")
            data=json.loads(self.rfile.read(n))
            if not isinstance(data,dict): raise ValueError("expected JSON object")
            if self.path=="/api/plan":
                if set(data)-{"cap_kw"}: raise ValueError("unknown plan fields")
                if not self.server.slots.acquire(blocking=False):
                    self.reply(503,{"error":"planner busy; retry in a moment"}); return
                try: result=self.server.store.propose(data.get("cap_kw"))
                finally: self.server.slots.release()
            elif self.path=="/api/events": result=self.server.store.event(data)
            else:
                if set(data)!={"version","starts"}: raise ValueError("expected version and starts")
                result=self.server.store.apply(data["version"],data["starts"])
        except Conflict as e: self.reply(409,{"error":str(e)}); return
        except (ValueError, KeyError, TypeError) as e: self.reply(400,{"error":str(e)}); return
        self.reply(200,result)

class Server(ThreadingHTTPServer):
    def __init__(self,addr,store):
        super().__init__(addr,Handler)
        self.store=store
        self.slots=threading.BoundedSemaphore(2)

    def get_request(self):
        sock, addr=super().get_request()
        sock.settimeout(10)
        return sock,addr

def main():
    ap=argparse.ArgumentParser(description="Local simulation, no equipment control")
    ap.add_argument("--port",default=8765,type=int)
    ap.add_argument("--db",default=":memory:")
    args=ap.parse_args()
    if args.port not in range(1,65536): ap.error("invalid port")
    with Server(("127.0.0.1",args.port),Store(args.db)) as server:
        print(f"http://127.0.0.1:{server.server_port}",flush=True)
        try: server.serve_forever()
        except KeyboardInterrupt: pass

if __name__=="__main__": main()

