"""Run the local Intelligent Parking Assistant web app."""
from __future__ import annotations
import argparse, base64, binascii, json, mimetypes, sys
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse,parse_qs
from parking.store import Store
from parking.vision import decode_photo

ROOT=Path(__file__).resolve().parent
MAX_BODY=17_000_000

def photo(value):
    if not isinstance(value,str): raise ValueError("An image is required.")
    try:
        if value.startswith("data:"): value=value.split(",",1)[1]
        return decode_photo(base64.b64decode(value,validate=True))
    except (binascii.Error,IndexError):
        raise ValueError("Invalid image data.") from None

def handler(store):
    class Handler(BaseHTTPRequestHandler):
        def respond(self,code,data,typ="application/json; charset=utf-8",attachment=None):
            self.send_response(code)
            self.send_header("Content-Type",typ)
            self.send_header("Content-Length",str(len(data)))
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.send_header("Referrer-Policy","no-referrer")
            self.send_header("Content-Security-Policy","default-src 'self'; img-src 'self' data: blob:; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; media-src 'self' blob:; frame-ancestors 'none'")
            if attachment: self.send_header("Content-Disposition",f'attachment; filename="{attachment}"')
            self.end_headers()
            self.wfile.write(data)
        def js(self,code,data):
            self.respond(code,json.dumps(data,ensure_ascii=False,allow_nan=False).encode())
        def lot(self,query):
            lot=query.get("lot",["demo"])[0]
            if lot not in ("demo","camera"): raise ValueError("Unknown parking lot.")
            return lot
        def do_GET(self):
            url=urlparse(self.path); query=parse_qs(url.query)
            try:
                if url.path=="/api/dashboard": return self.js(200,store.dashboard(self.lot(query)))
                if url.path=="/api/frame": return self.respond(200,store.image(self.lot(query),"frame"),"image/jpeg")
                if url.path=="/api/reference": return self.respond(200,store.image(self.lot(query),"reference"),"image/jpeg")
                if url.path=="/api/export": return self.respond(200,store.export(self.lot(query)).encode("utf-8"),"text/csv; charset=utf-8","parking-events.csv")
                files={"/":"index.html","/style.css":"style.css","/app.js":"app.js"}
                if url.path in files:
                    p=ROOT/"static"/files[url.path]
                    return self.respond(200,p.read_bytes(),mimetypes.guess_type(p.name)[0] or "application/octet-stream")
                self.js(404,{"error":"Not found."})
            except ValueError as exc: self.js(400,{"error":str(exc)})
            except Exception as exc:
                print(f"GET error: {exc}",file=sys.stderr); self.js(500,{"error":"Unexpected server error."})
        def do_POST(self):
            try:
                url=urlparse(self.path)
                # Local-only API, reject cross-origin form submissions.
                if "application/json" not in self.headers.get("Content-Type",""): return self.js(415,{"error":"JSON required."})
                origin=self.headers.get("Origin")
                if origin and urlparse(origin).netloc!=self.headers.get("Host"): return self.js(403,{"error":"Cross-origin request denied."})
                size=int(self.headers.get("Content-Length",0))
                if not 0<size<=MAX_BODY: return self.js(413,{"error":"Request is empty or too large."})
                try: body=json.loads(self.rfile.read(size))
                except (ValueError,UnicodeDecodeError): raise ValueError("Invalid JSON.") from None
                if not isinstance(body,dict): raise ValueError("Expected JSON object.")
                lot=body.get("lot","demo")
                if lot not in ("demo","camera"): raise ValueError("Unknown parking lot.")
                if url.path=="/api/simulate": result=store.simulate(body.get("slot"))
                elif url.path=="/api/reset-demo": result=store.reset_demo()
                elif url.path=="/api/calibrate":
                    try: threshold=float(body.get("threshold",.22))
                    except (ValueError,TypeError): raise ValueError("Invalid threshold.") from None
                    result=store.configure(body.get("name","Camera parking lot"),body.get("slots"),threshold,photo(body.get("image")))
                elif url.path=="/api/scan":
                    if lot!="camera": raise ValueError("Select the camera parking lot to scan.")
                    result=store.observe(lot,photo(body.get("image")))
                elif url.path=="/api/reserve": result=store.reserve(lot,body.get("kind","standard"),body.get("slot"),body.get("minutes",10))
                elif url.path=="/api/release": result=store.release(lot,body.get("slot"))
                else: return self.js(404,{"error":"Not found."})
                self.js(200,result)
            except ValueError as exc: self.js(400,{"error":str(exc)})
            except Exception as exc:
                print(f"POST error: {exc}",file=sys.stderr); self.js(500,{"error":"Unexpected server error."})
    return Handler

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port",type=int,default=8000)
    parser.add_argument("--db",default=str(ROOT/"data"/"parking.sqlite3"))
    args=parser.parse_args()
    server=ThreadingHTTPServer(("127.0.0.1",args.port),handler(Store(args.db)))
    print(f"Intelligent Parking Assistant: http://localhost:{args.port}",flush=True)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()

if __name__=="__main__": main()
