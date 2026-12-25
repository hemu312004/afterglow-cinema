"""Afterglow Cinema — local-only fictional streaming demonstration."""
from __future__ import annotations
import argparse, json, re, sqlite3, threading, time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from cinema import Store, APIError, fail, strict_json, SESSION_TTL

ROOT=Path(__file__).resolve().parent
COOKIE="afterglow_demo_session"
STATIC={"/":("index.html","text/html; charset=utf-8"),"/index.html":("index.html","text/html; charset=utf-8"),"/style.css":("style.css","text/css; charset=utf-8"),"/app.js":("app.js","text/javascript; charset=utf-8")}
ASSET_RE=re.compile(r"/assets/(posters|backdrops)/([a-z0-9-]{1,60})\.jpg\Z")
VIDEO_RE=re.compile(r"/assets/clips/([a-z0-9-]{1,60})\.mp4\Z")

class Server(ThreadingHTTPServer):
    daemon_threads=True
    def __init__(self,address,store):
        self.store=store
        self.login_lock=threading.Lock()
        self.login_attempts={}
        super().__init__(address,Handler)
    def throttle(self,addr):
        now=time.monotonic()
        with self.login_lock:
            queue=self.login_attempts.setdefault(addr,deque())
            while queue and queue[0]<now-60:queue.popleft()
            if len(queue)>=12:fail(429,"login_throttle","Too many demo login attempts. Wait one minute.")
            queue.append(now)

class Handler(BaseHTTPRequestHandler):
    server_version="Afterglow/1.0"
    def log_message(self,fmt,*args):pass
    def safety(self):
        port=self.server.server_address[1]
        permitted={f"127.0.0.1:{port}",f"localhost:{port}"}
        if self.headers.get("Host") not in permitted:fail(403,"host","Local loopback Host is required.")
        origin=self.headers.get("Origin")
        if origin and origin not in {f"http://{host}" for host in permitted}:fail(403,"origin","Cross-origin requests are blocked.")
        if self.headers.get("Sec-Fetch-Site")=="cross-site":fail(403,"origin","Cross-site requests are blocked.")
    def common(self,kind,length):
        self.send_header("Content-Type",kind)
        self.send_header("Content-Length",str(length))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; media-src 'self'; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'self'; form-action 'none'")
        self.send_header("Connection","close")
    def reply(self,status,payload,kind="application/json; charset=utf-8",cookie=None):
        raw=json.dumps(payload,separators=(",",":"),ensure_ascii=True).encode() if kind.startswith("application/json") else payload
        self.send_response(status);self.common(kind,len(raw))
        if cookie:self.send_header("Set-Cookie",cookie)
        self.end_headers()
        if self.command!="HEAD":self.wfile.write(raw)
        self.close_connection=True
    def token(self):
        try:
            c=SimpleCookie(self.headers.get("Cookie",""))
            return c[COOKIE].value if COOKIE in c else None
        except Exception:return None
    def body(self):
        if self.headers.get("Transfer-Encoding"):fail(400,"transfer_encoding","Chunked requests are unsupported.")
        if self.headers.get("Content-Type","").split(";",1)[0].strip().lower()!="application/json":fail(415,"content_type","Send application/json.")
        lengths=self.headers.get_all("Content-Length",[])
        if len(lengths)!=1 or not re.fullmatch(r"[0-9]{1,6}",lengths[0]):fail(411,"length","Exactly one Content-Length required.")
        n=int(lengths[0])
        if not 1<=n<=8192:fail(413,"body","JSON body must be between 1 and 8192 bytes.")
        self.connection.settimeout(5);raw=self.rfile.read(n)
        if len(raw)!=n:fail(400,"length","Incomplete JSON body.")
        try:obj=strict_json(raw.decode("utf-8"))
        except (ValueError,UnicodeError,RecursionError):fail(400,"json","Malformed or ambiguous JSON.")
        if not isinstance(obj,dict):fail(422,"schema","JSON object required.")
        return obj
    def media(self,path):
        # Path is already constrained by a strict whitelist regex.
        if not path.is_file():fail(404,"media","Original demo clip not found.")
        size=path.stat().st_size
        start,end=0,size-1;partial=False
        r=self.headers.get("Range")
        if r:
            m=re.fullmatch(r"bytes=(\d{0,12})-(\d{0,12})",r)
            try:
                if not m or not(m[1] or m[2]):raise ValueError()
                if not m[1]:
                    n=int(m[2]);start=max(0,size-n)
                    if n==0:raise ValueError()
                else:
                    start=int(m[1]);end=min(size-1,int(m[2])) if m[2] else size-1
                if start>=size or start>end:raise ValueError()
                partial=True
            except ValueError:
                self.send_response(416);self.common("video/mp4",0);self.send_header("Content-Range",f"bytes */{size}");self.send_header("Accept-Ranges","bytes");self.end_headers();self.close_connection=True;return
        count=end-start+1
        self.send_response(206 if partial else 200);self.common("video/mp4",count);self.send_header("Accept-Ranges","bytes")
        if partial:self.send_header("Content-Range",f"bytes {start}-{end}/{size}")
        self.end_headers()
        if self.command!="HEAD":
            with path.open("rb") as f:
                f.seek(start);remaining=count
                while remaining:
                    chunk=f.read(min(65536,remaining))
                    if not chunk:break
                    self.wfile.write(chunk);remaining-=len(chunk)
        self.close_connection=True
    def route(self,method):
        self.safety()
        parsed=urlparse(self.path);path=parsed.path;store=self.server.store;token=self.token()
        if method in ("GET","HEAD"):
            if path in STATIC:
                f,kind=STATIC[path];self.reply(200,(ROOT/"web"/f).read_bytes(),kind);return
            m=ASSET_RE.fullmatch(path)
            if m:
                f=ROOT/"web"/"assets"/m[1]/(m[2]+".jpg")
                if not f.is_file():fail(404,"asset","Poster not found.")
                self.reply(200,f.read_bytes(),"image/jpeg");return
            m=VIDEO_RE.fullmatch(path)
            if m:
                store.detail(token,m[1]);self.media(ROOT/"web"/"assets"/"clips"/(m[1]+".mp4"));return
            if path=="/api/health":self.reply(200,{"ok":True,"mode":"fictional-local","media":"12 bundled original silent studies"});return
            if path=="/api/me":self.reply(200,store.me(token));return
            if path=="/api/catalog":
                try:q=parse_qs(parsed.query,keep_blank_values=True,max_num_fields=3)
                except ValueError:fail(400,"query","Invalid query.")
                if not set(q)<={"q","genre"} or any(len(v)!=1 for v in q.values()):fail(400,"query","Unknown or duplicate filter.")
                self.reply(200,store.catalog(token,q.get("q",[""])[0],q.get("genre",[""])[0]));return
            if path=="/api/library":self.reply(200,store.library(token));return
            if path=="/api/recommendations":self.reply(200,store.recommendations(token));return
            if path=="/api/references":
                store.me(token)  # references are separate from playable demo catalog
                refs=json.loads((ROOT/"references.json").read_text())
                refs["titles"]=[{**r,"playable":False,"playback":"unavailable in this demonstration"} for r in refs["titles"]]
                self.reply(200,refs);return
            m=re.fullmatch(r"/api/titles/([a-z0-9-]{1,60})",path)
            if m:self.reply(200,store.detail(token,m[1]));return
        if method=="POST":
            if path=="/api/login":
                obj=self.body()
                if set(obj)!={"username","password"}:fail(422,"schema","Enter supplied demo credentials.")
                self.server.throttle(self.client_address[0])
                new_token,data=store.login(obj["username"],obj["password"])
                # Invalidate a previous token if login occurs from an existing session.
                if token:store.logout(token)
                self.reply(200,data,cookie=f"{COOKIE}={new_token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={SESSION_TTL}");return
            if path=="/api/logout":
                if self.body()!={}:fail(422,"schema","Logout expects an empty JSON object.")
                store.logout(token)
                self.reply(200,{"ok":True},cookie=f"{COOKIE}=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0");return
            if path=="/api/profiles/select":
                obj=self.body()
                if set(obj)!={"profile_id"}:fail(422,"schema","Specify profile_id.")
                self.reply(200,store.select_profile(token,obj["profile_id"]));return
            if path=="/api/profiles/create":
                obj=self.body()
                if set(obj)!={"name","color"}:fail(422,"schema","Specify fictional alias and avatar color.")
                self.reply(201,store.create_profile(token,obj["name"],obj["color"]));return
            if path=="/api/profiles/update":
                obj=self.body()
                if set(obj)!={"profile_id","name","color"}:fail(422,"schema","Specify fictional profile_id, alias and avatar color.")
                self.reply(200,store.update_profile(token,obj["profile_id"],obj["name"],obj["color"]));return
            if path=="/api/watchlist":
                obj=self.body()
                if set(obj)!={"title_id","enabled","profile_id"}:fail(422,"schema","Specify title_id, enabled and profile_id.")
                self.reply(200,store.watchlist(token,obj["title_id"],obj["enabled"],obj["profile_id"]));return
            if path=="/api/progress":
                obj=self.body()
                if set(obj)!={"title_id","position_ms","completed","profile_id"}:fail(422,"schema","Specify title_id, position_ms, completed and profile_id.")
                self.reply(200,store.progress(token,obj["title_id"],obj["position_ms"],obj["completed"],obj["profile_id"]));return
        fail(404,"route","Route not found.")
    def handle_request(self,method):
        try:self.route(method)
        except APIError as e:self.reply(e.status,{"error":{"code":e.code,"message":str(e)}})
        except (ConnectionError,TimeoutError):self.close_connection=True
        except sqlite3.Error:self.reply(503,{"error":{"code":"storage","message":"Local SQLite storage unavailable."}})
        except Exception:self.reply(500,{"error":{"code":"internal","message":"Unexpected local error."}})
    def do_GET(self):self.handle_request("GET")
    def do_HEAD(self):self.handle_request("HEAD")
    def do_POST(self):self.handle_request("POST")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port",type=int,default=8766);p.add_argument("--db",default="afterglow.sqlite");a=p.parse_args()
    if not 1024<=a.port<=65535:p.error("Choose local port 1024–65535.")
    server=Server(("127.0.0.1",a.port),Store(a.db))
    print(f"Afterglow: http://127.0.0.1:{a.port}/ — original fictional silent clips only",flush=True)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
if __name__=="__main__":main()
