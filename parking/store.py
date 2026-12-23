"""SQLite persistence; vision observations and reservations are independent."""
from __future__ import annotations
import sqlite3,json,time,secrets,csv,io
from pathlib import Path
from PIL import Image
from . import demo,vision

class Store:
    def __init__(self, path):
        self.path=Path(path)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.connect() as c:
            c.executescript("""
            CREATE TABLE IF NOT EXISTS lots(id TEXT PRIMARY KEY, name TEXT, slots TEXT, threshold REAL, reference BLOB, frame BLOB, updated INTEGER);
            CREATE TABLE IF NOT EXISTS state(lot TEXT, slot TEXT, occupied INTEGER, score REAL, uncertain INTEGER, PRIMARY KEY(lot,slot));
            CREATE TABLE IF NOT EXISTS reservations(lot TEXT, slot TEXT, code TEXT, expires INTEGER, PRIMARY KEY(lot,slot));
            CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT, lot TEXT, ts INTEGER, slot TEXT, action TEXT, detail TEXT);
            CREATE TABLE IF NOT EXISTS samples(id INTEGER PRIMARY KEY AUTOINCREMENT, lot TEXT, ts INTEGER, occupied INTEGER, total INTEGER);
            """)
            if not c.execute("SELECT 1 FROM lots WHERE id='demo'").fetchone():
                self._configure(c,"demo","Demo parking lot",demo.slots(),.22,demo.scene(),demo.scene(demo.INITIAL))
    def connect(self):
        c=sqlite3.connect(self.path,timeout=15)
        c.row_factory=sqlite3.Row
        return c
    def _lot(self,c,lot):
        row=c.execute("SELECT * FROM lots WHERE id=?",(lot,)).fetchone()
        if not row: raise ValueError("Calibrate a parking lot first.")
        return row
    def _event(self,c,lot,slot,action,detail):
        c.execute("INSERT INTO events(lot,ts,slot,action,detail) VALUES(?,?,?,?,?)",(lot,int(time.time()),slot,action,detail))
    def _configure(self,c,lot,name,slots,threshold,reference,frame):
        # Recalibration resets state and reservations, but maintains event/history logs.
        c.execute("DELETE FROM state WHERE lot=?",(lot,))
        c.execute("DELETE FROM reservations WHERE lot=?",(lot,))
        c.execute("INSERT OR REPLACE INTO lots VALUES(?,?,?,?,?,?,?)",(lot,name,json.dumps(slots),threshold,vision.jpeg(reference),vision.jpeg(frame),int(time.time())))
        self._event(c,lot,"—","calibrated",f"{len(slots)} spaces configured")
        self._observe(c,lot,frame)
    def configure(self,name,slots,threshold,reference):
        slots=vision.validate_slots(slots)
        if not .03 <= threshold <= .8: raise ValueError("Threshold must be 0.03–0.80.")
        name=str(name).strip()[:60] or "Camera parking lot"
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            self._configure(c,"camera",name,slots,threshold,reference,reference)
        return self.dashboard("camera")
    def _expire(self,c,lot):
        rows=c.execute("SELECT * FROM reservations WHERE lot=? AND expires<=?",(lot,int(time.time()))).fetchall()
        for r in rows:
            self._event(c,lot,r["slot"],"expired","Reservation expired")
        c.execute("DELETE FROM reservations WHERE lot=? AND expires<=?",(lot,int(time.time())))
    def _observe(self,c,lot,frame):
        cfg=self._lot(c,lot)
        with Image.open(io.BytesIO(cfg["reference"])) as ref:
            # Analyze compressed frames the same way as the stored reference.
            encoded=vision.jpeg(frame)
            with Image.open(io.BytesIO(encoded)) as normalized:
                results=vision.analyze(ref,normalized,json.loads(cfg["slots"]),cfg["threshold"])
        self._expire(c,lot)
        for result in results:
            slot=result["id"]; occupied=int(result["occupied"])
            previous=c.execute("SELECT occupied FROM state WHERE lot=? AND slot=?",(lot,slot)).fetchone()
            if previous and previous["occupied"]!=occupied:
                self._event(c,lot,slot,"occupied" if occupied else "available","Space occupancy changed")
            c.execute("INSERT OR REPLACE INTO state VALUES(?,?,?,?,?)",(lot,slot,occupied,result["score"],int(result["uncertain"])))
            if occupied:
                if c.execute("DELETE FROM reservations WHERE lot=? AND slot=?",(lot,slot)).rowcount:
                    self._event(c,lot,slot,"arrived","Reserved space became occupied")
        c.execute("UPDATE lots SET frame=?,updated=? WHERE id=?",(encoded,int(time.time()),lot))
        c.execute("INSERT INTO samples(lot,ts,occupied,total) VALUES(?,?,?,?)",(lot,int(time.time()),sum(r["occupied"] for r in results),len(results)))
    def observe(self,lot,frame):
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            self._observe(c,lot,frame)
        return self.dashboard(lot)
    def simulate(self,slot=None):
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            state=c.execute("SELECT * FROM state WHERE lot='demo' ORDER BY slot").fetchall()
            if slot is None: slot=secrets.choice([r["slot"] for r in state])
            if slot not in {r["slot"] for r in state}: raise ValueError("Unknown space.")
            occupied={r["slot"] for r in state if r["occupied"]}
            occupied.symmetric_difference_update({slot})
            self._observe(c,"demo",demo.scene(occupied))
        return self.dashboard("demo")
    def reset_demo(self):
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            self._configure(c,"demo","Demo parking lot",demo.slots(),.22,demo.scene(),demo.scene(demo.INITIAL))
        return self.dashboard("demo")
    def image(self,lot,which):
        with self.connect() as c:
            cfg=self._lot(c,lot)
            return cfg["reference" if which=="reference" else "frame"]
    def _spaces(self,c,lot):
        cfg=self._lot(c,lot)
        self._expire(c,lot)
        states={r["slot"]:dict(r) for r in c.execute("SELECT * FROM state WHERE lot=?",(lot,))}
        res={r["slot"]:dict(r) for r in c.execute("SELECT * FROM reservations WHERE lot=?",(lot,))}
        spaces=[]
        for s in json.loads(cfg["slots"]):
            state=states.get(s["id"],{})
            reserve=res.get(s["id"])
            status="occupied" if state.get("occupied") else "review" if state.get("uncertain") else "reserved" if reserve else "available"
            spaces.append({**s,"status":status,"score":state.get("score",0),"uncertain":bool(state.get("uncertain")),"reservation":None if not reserve else {"code":reserve["code"],"expires":reserve["expires"]}})
        return cfg,spaces
    def dashboard(self,lot):
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            cfg,spaces=self._spaces(c,lot)
            events=[dict(x) for x in c.execute("SELECT ts,slot,action,detail FROM events WHERE lot=? ORDER BY id DESC LIMIT 100",(lot,))]
            samples=[dict(x) for x in c.execute("SELECT ts,occupied,total FROM samples WHERE lot=? ORDER BY id DESC LIMIT 30",(lot,))][::-1]
            total=len(spaces)
            counts={s:sum(x["status"]==s for x in spaces) for s in ["available","occupied","reserved","review"]}
            return dict(lot=lot,name=cfg["name"],threshold=cfg["threshold"],updated=cfg["updated"],spaces=spaces,counts=counts,total=total,events=events,samples=samples,
                        has_camera=bool(c.execute("SELECT 1 FROM lots WHERE id='camera'").fetchone()))
    def reserve(self,lot,kind,slot=None,minutes=10):
        if kind not in {"standard","accessible","ev"}: raise ValueError("Invalid parking type.")
        if not isinstance(minutes,int) or not 1<=minutes<=60: raise ValueError("Duration must be 1–60 minutes.")
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            _,spaces=self._spaces(c,lot)
            eligible=[s for s in spaces if s["status"]=="available" and s["kind"]==kind and (slot is None or s["id"]==slot)]
            if not eligible: raise ValueError("No available space matches this selection.")
            chosen=min(eligible,key=lambda s:(s["distance"],s["id"]))
            code=secrets.token_hex(3).upper()
            expires=int(time.time())+minutes*60
            c.execute("INSERT INTO reservations VALUES(?,?,?,?)",(lot,chosen["id"],code,expires))
            self._event(c,lot,chosen["id"],"reserved",f"{minutes}-minute reservation")
        return {"slot":chosen["id"],"code":code,"expires":expires,"dashboard":self.dashboard(lot)}
    def release(self,lot,slot):
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            self._lot(c,lot)
            if not c.execute("DELETE FROM reservations WHERE lot=? AND slot=?",(lot,slot)).rowcount:
                raise ValueError("No active reservation for this space.")
            self._event(c,lot,slot,"released","Reservation cancelled")
        return self.dashboard(lot)
    def export(self,lot):
        with self.connect() as c:
            self._lot(c,lot)
            rows=c.execute("SELECT ts,slot,action,detail FROM events WHERE lot=? ORDER BY id DESC",(lot,)).fetchall()
        output=io.StringIO()
        writer=csv.writer(output)
        writer.writerow(["unix_timestamp","space","action","detail"])
        for r in rows:
            # Spreadsheet formula injection protection for user-defined space IDs.
            writer.writerow([("'"+str(v)) if isinstance(v,str) and v.startswith(("=","+","-","@","\t","\r")) else v for v in r])
        return output.getvalue()
