"""Run with python -m unittest discover -s tests -v."""
import base64, io, json, tempfile, threading, unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen, Request
from urllib.error import HTTPError
from http.server import ThreadingHTTPServer
from PIL import Image,ImageEnhance
from parking import demo,vision
from parking.store import Store
from app import handler

class VisionTests(unittest.TestCase):
    def test_empty_and_initial(self):
        slots=demo.slots()
        ref=demo.scene()
        self.assertFalse(any(x["occupied"] for x in vision.analyze(ref,ref,slots)))
        result=vision.analyze(ref,demo.scene(demo.INITIAL),slots)
        self.assertEqual({x["id"] for x in result if x["occupied"]},demo.INITIAL)
    def test_each_single_vehicle(self):
        ref=demo.scene()
        for s in demo.slots():
            frame=demo.scene({s["id"]})
            actual={x["id"] for x in vision.analyze(ref,frame,demo.slots()) if x["occupied"]}
            self.assertEqual(actual,{s["id"]})
    def test_uniform_light_shift(self):
        ref=demo.scene()
        shifted=ImageEnhance.Brightness(ref).enhance(1.12)
        self.assertFalse(any(x["occupied"] for x in vision.analyze(ref,shifted,demo.slots())))
    def test_aspect_mismatch(self):
        with self.assertRaisesRegex(ValueError,"aspect ratio"):
            vision.analyze(demo.scene(),Image.new("RGB",(600,600)),demo.slots())
    def test_invalid_slot_and_photo(self):
        with self.assertRaises(ValueError): vision.validate_slots([{"id":"broken"}])
        with self.assertRaises(ValueError): vision.validate_slots([demo.slots()[0],demo.slots()[0]])
        with self.assertRaises(ValueError): vision.decode_photo(b"invalid")
    def test_photo_roundtrip(self):
        self.assertEqual(vision.decode_photo(vision.jpeg(demo.scene())).size,(demo.W,demo.H))

class StoreTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.path=Path(self.temp.name)/"test.sqlite3"
        self.store=Store(self.path)
    def tearDown(self): self.temp.cleanup()
    def test_initial_counts_and_reopen(self):
        d=self.store.dashboard("demo")
        self.assertEqual(d["counts"],dict(available=7,occupied=7,reserved=0,review=0))
        self.assertEqual(Store(self.path).dashboard("demo")["counts"],d["counts"])
    def test_simulate_arrival_departure(self):
        self.assertEqual(self.store.simulate("A03")["counts"]["occupied"],8)
        self.assertEqual(self.store.simulate("A03")["counts"]["occupied"],7)
        self.assertEqual(self.store.dashboard("demo")["events"][0]["action"],"available")
    def test_recommend_reserve_arrival(self):
        r=self.store.reserve("demo","standard")
        self.assertEqual(r["slot"],"B02")  # closest free standard spot
        self.assertEqual(r["dashboard"]["counts"]["reserved"],1)
        self.assertEqual(self.store.simulate(r["slot"])["counts"]["reserved"],0)
        self.assertIn("arrived",[e["action"] for e in self.store.dashboard("demo")["events"]])
    def test_recommend_type_cancel(self):
        r=self.store.reserve("demo","accessible")
        self.assertEqual(r["slot"],"A01")
        self.assertEqual(self.store.release("demo",r["slot"])["counts"]["reserved"],0)
        with self.assertRaises(ValueError): self.store.reserve("demo","standard","A01")
    def test_concurrent_reserve(self):
        def try_reserve():
            try:return self.store.reserve("demo","standard","A03")
            except ValueError:return None
        with ThreadPoolExecutor(2) as ex:
            results=list(ex.map(lambda _:try_reserve(),range(2)))
        self.assertEqual(sum(x is not None for x in results),1)
    def test_expiration(self):
        self.store.reserve("demo","standard")
        with self.store.connect() as c:c.execute("UPDATE reservations SET expires=0")
        self.assertEqual(self.store.dashboard("demo")["counts"]["reserved"],0)
        self.assertEqual(self.store.dashboard("demo")["events"][0]["action"],"expired")
    def test_custom_camera(self):
        d=self.store.configure("My lot",demo.slots(),.22,demo.scene())
        self.assertEqual(d["counts"]["occupied"],0)
        d=self.store.observe("camera",demo.scene(demo.INITIAL))
        self.assertEqual(d["counts"]["occupied"],7)
        self.assertIn("occupied",self.store.export("camera"))
        self.assertEqual(self.store.dashboard("demo")["counts"]["occupied"],7)

class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory()
        cls.server=ThreadingHTTPServer(("127.0.0.1",0),handler(Store(Path(cls.temp.name)/"http.sqlite3")))
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()
        cls.base="http://127.0.0.1:"+str(cls.server.server_port)
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.thread.join();cls.temp.cleanup()
    def get(self,path):
        with urlopen(self.base+path) as r:return r.read()
    def post(self,path,payload):
        with urlopen(Request(self.base+path,json.dumps(payload).encode(),headers={"Content-Type":"application/json"})) as r:return json.load(r)
    def test_dashboard_and_assets(self):
        self.assertIn(b"Parking overview",self.get("/"))
        self.assertIn(b"space-overlay",self.get("/style.css"))
        self.assertEqual(json.loads(self.get("/api/dashboard"))["total"],14)
        self.assertTrue(self.get("/api/frame").startswith(b"\xff\xd8"))
    def test_api_flow(self):
        image=lambda im:base64.b64encode(vision.jpeg(im)).decode()
        result=self.post("/api/calibrate",{"image":image(demo.scene()),"slots":demo.slots(),"name":"Test camera","threshold":.22})
        self.assertEqual(result["counts"]["available"],14)
        result=self.post("/api/scan",{"lot":"camera","image":image(demo.scene(demo.INITIAL))})
        self.assertEqual(result["counts"]["occupied"],7)
        result=self.post("/api/reserve",{"lot":"camera","kind":"standard"})
        self.assertEqual(result["slot"],"B02")
        self.assertIn(b"reserved",self.get("/api/export?lot=camera"))
        self.assertEqual(self.post("/api/release",{"lot":"camera","slot":"B02"})["counts"]["reserved"],0)
    def test_invalid_api(self):
        with self.assertRaises(HTTPError) as e:self.post("/api/scan",{"lot":"camera","image":"broken"})
        self.assertEqual(e.exception.code,400)

if __name__=="__main__":unittest.main()
