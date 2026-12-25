"""Afterglow Cinema integrated local server. Bind loopback; deployment requires a
production transport, HTTPS, durable storage, and a separate security review."""
from __future__ import annotations
import argparse, json, mimetypes, os, re, sqlite3, threading, time, hmac, shutil
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
from accounts import APIError, fail, strict_json
from accounts_advanced import AdvancedAccountStore
from catalog_backend import handle_catalog_route
from catalog_advanced import CatalogAdvancedMixin, handle_catalog_advanced_route
from stream_routes import handle_stream_route
from ingest_service import IngestService, MAX_JSON_BODY

ROOT=Path(__file__).resolve().parent
COOKIE="afterglow_session"
STATIC={
 "/":"index.html","/index.html":"index.html","/style.css":"style.css","/app.js":"app.js",
 "/account.html":"account.html","/admin.html":"admin.html","/studio.css":"studio.css",
 "/studio-api.js":"studio-api.js","/account.js":"account.js","/admin.js":"admin.js",
 "/discovery.js":"discovery.js","/discovery.css":"discovery.css","/account-settings.js":"account-settings.js","/streaming.js":"streaming.js","/streaming.css":"streaming.css","/vendor/hls.light.min.js":"vendor/hls.light.min.js","/player.js":"player.js","/player.css":"player.css","/404.html":"404.html"
}
ASSET=re.compile(r"/assets/(posters|backdrops|clips|subtitles)/([a-z0-9-]{1,100}\.(?:jpg|jpeg|png|webp|mp4|vtt))\Z")
MIME={".html":"text/html; charset=utf-8",".js":"text/javascript; charset=utf-8",".css":"text/css; charset=utf-8",".jpg":"image/jpeg",".jpeg":"image/jpeg",".png":"image/png",".webp":"image/webp",".mp4":"video/mp4",".vtt":"text/vtt; charset=utf-8"}
class Store(AdvancedAccountStore,CatalogAdvancedMixin):
    def __init__(self,path,clock=time.time,allow_demo_login=False):
        AdvancedAccountStore.__init__(self,path,clock=clock,allow_demo_login=allow_demo_login)
        self.init_catalog(catalog_path=ROOT/"catalog.json",asset_root=ROOT/"web"/"assets")

class Server(ThreadingHTTPServer):
    daemon_threads=True
    allow_reuse_address=True
    def __init__(self,address,store):
        self.store=store; self._lock=threading.Lock(); self._attempts={}; self._metrics={}; self._started=time.monotonic(); self._ingest=None
        super().__init__(address,Handler)
    def ingest(self):
        with self._lock:
            if self._ingest is None:
                db=Path(self.store.path).resolve();self._ingest=IngestService(db.parent/(db.name+".ingest"))
            return self._ingest
    def observe(self,path,status,elapsed):
        if path.startswith("/api/v1/"):path="/api/"+path[8:]
        segments=path.strip("/").split("/")
        if segments[0]=="api":
            group="/api/"+(segments[1] if len(segments)>1 and re.fullmatch("[a-z-]+",segments[1]) else "other")
            if group=="/api/admin":group="/api/admin"
        elif path.startswith("/assets/streams/"):group="/assets/streams"
        elif path.startswith("/assets/"):group="/assets/media"
        else:group="pages"
        with self._lock:
            if group not in self._metrics and len(self._metrics)>=40:group="other"
            item=self._metrics.setdefault(group,{"requests":0,"errors":0,"elapsed_ms":0.0,"max_ms":0.0,"status":{}})
            item["requests"]+=1;item["errors"]+=int(status>=400)
            item["elapsed_ms"]+=elapsed;item["max_ms"]=max(item["max_ms"],elapsed)
            key=str(status);item["status"][key]=item["status"].get(key,0)+1
    def system_status(self,token):
        if self.store.me(token)["role"]!="admin":fail(403,"admin_required","Admin access required.")
        t=time.monotonic()
        with self.store.connect() as c:ok=c.execute("PRAGMA quick_check").fetchone()[0]=="ok"
        db_ms=(time.monotonic()-t)*1000
        with self._lock:
            routes=[{"group":k,"requests":v["requests"],"errors":v["errors"],"avg_ms":round(v["elapsed_ms"]/max(1,v["requests"]),2),"max_ms":round(v["max_ms"],2),"statuses":dict(v["status"])} for k,v in sorted(self._metrics.items())]
        media=ROOT/"media-streams";disk=shutil.disk_usage(ROOT)
        media_bytes=sum(x.stat().st_size for x in media.rglob("*") if x.is_file()) if media.exists() else 0
        return {"uptime_seconds":int(time.monotonic()-self._started),"database_ok":ok,"db_check_ms":round(db_ms,2),"stream_bytes":media_bytes,"storage_free_bytes":disk.free,"requests_by_group":routes,"notes":"Local process counters since startup. No request bodies, account IDs, queries or tokens stored here."}
    def media_throttle(self,token):
        key=("media",__import__("hashlib").sha256(token.encode()).hexdigest());now=time.monotonic()
        with self._lock:
            q=self._attempts.setdefault(key,deque())
            while q and q[0]<now-60:q.popleft()
            if len(q)>=300:fail(429,"media_rate","Too many media requests. Try again shortly.")
            q.append(now)
    def throttle(self,addr,route):
        now=time.monotonic()
        with self._lock:
            for key,q in list(self._attempts.items()):
                while q and q[0]<now-60:q.popleft()
                if not q:self._attempts.pop(key,None)
            key=(addr,route); q=self._attempts.setdefault(key,deque())
            if len(q)>=12:fail(429,"too_many_requests","Too many attempts. Try again in a minute.")
            q.append(now)
class Handler(BaseHTTPRequestHandler):
    server_version="Afterglow"
    sys_version=""
    def log_message(self,*args):pass
    @property
    def store(self):return self.server.store
    def safety(self,method):
        port=self.server.server_address[1]
        allowed={f"127.0.0.1:{port}",f"localhost:{port}"}
        host=self.headers.get("Host")
        if host not in allowed:fail(403,"host","Local loopback host required.")
        origin=self.headers.get("Origin")
        if origin is not None and origin!=f"http://{host}":fail(403,"origin","Cross-origin request rejected.")
        if self.headers.get("Sec-Fetch-Site")=="cross-site":fail(403,"origin","Cross-site request rejected.")
        if method=="POST" and origin!=f"http://{host}":fail(403,"origin","Same-origin request required.")
    def common(self,mime,length):
        self.send_header("Content-Type",mime);self.send_header("Content-Length",str(length))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff");self.send_header("X-API-Version","1")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("X-Frame-Options","DENY")
        self.send_header("Permissions-Policy","camera=(), microphone=(), geolocation=()")
        self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; media-src 'self' blob:; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'self'; form-action 'none'")
        self.send_header("Connection","close")
    def reply(self,status,payload,kind="application/json; charset=utf-8",cookie=None):
        raw=json.dumps(payload,separators=(",",":"),ensure_ascii=False).encode() if kind.startswith("application/json") else payload
        self.observed_status=status;self.send_response(status);self.common(kind,len(raw))
        if cookie:self.send_header("Set-Cookie",cookie)
        self.end_headers()
        if self.command!="HEAD":self.wfile.write(raw)
        self.close_connection=True
    def token(self):
        try:
            c=SimpleCookie(self.headers.get("Cookie",""))
            return c[COOKIE].value if COOKIE in c else None
        except Exception:return None
    def cookie(self,token=None,data=None):
        if not token:return f"{COOKIE}=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0"
        ttl=max(0,int(data["expires"])-self.store.now())
        return f"{COOKIE}={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={ttl}"
    def body(self,max_bytes=8192):
        if type(max_bytes) is not int or not 1<=max_bytes<=3_000_000:fail(500,"body_limit","Invalid request limit.")
        if self.headers.get("Transfer-Encoding"):fail(400,"transfer_encoding","Chunked requests are unsupported.")
        if self.headers.get("Content-Type","").split(";",1)[0].strip().lower()!="application/json":fail(415,"content_type","Send application/json.")
        lengths=self.headers.get_all("Content-Length",[])
        if len(lengths)!=1 or not re.fullmatch(r"[0-9]{1,8}",lengths[0]):fail(411,"length","Exactly one content length required.")
        n=int(lengths[0])
        if not 1<=n<=max_bytes:fail(413,"body","Request exceeds its size limit.")
        self.connection.settimeout(8);raw=self.rfile.read(n)
        if len(raw)!=n:fail(400,"length","Incomplete request.")
        try:obj=strict_json(raw.decode("utf-8"))
        except (ValueError,UnicodeError,RecursionError):fail(400,"json","Malformed JSON.")
        if not isinstance(obj,dict):fail(422,"schema","JSON object required.")
        return obj
    def fields(self,required=(),optional=()):
        o=self.body()
        if not set(required)<=set(o) or not set(o)<=set(required)|set(optional):fail(422,"schema","Unexpected or missing fields.")
        return o
    def media(self,path):
        size=path.stat().st_size; start,end=0,size-1; partial=False
        range_header=self.headers.get("Range")
        if range_header:
            m=re.fullmatch(r"bytes=(\d{0,12})-(\d{0,12})",range_header)
            try:
                if not m or not (m[1] or m[2]):raise ValueError()
                if not m[1]:
                    n=int(m[2]);start=max(0,size-n)
                    if n==0:raise ValueError()
                else:
                    start=int(m[1]);end=min(size-1,int(m[2])) if m[2] else size-1
                    if start>=size or start>end:raise ValueError()
                partial=True
            except ValueError:
                self.observed_status=416;self.send_response(416);self.common("video/mp4",0);self.send_header("Content-Range",f"bytes */{size}");self.send_header("Accept-Ranges","bytes");self.end_headers();self.close_connection=True;return
        count=end-start+1;self.observed_status=206 if partial else 200;self.send_response(self.observed_status);self.common("video/mp4",count)
        self.send_header("Accept-Ranges","bytes")
        if partial:self.send_header("Content-Range",f"bytes {start}-{end}/{size}")
        self.end_headers()
        if self.command!="HEAD":
            with path.open("rb") as f:
                f.seek(start);left=count
                while left:
                    chunk=f.read(min(left,65536))
                    if not chunk:break
                    self.wfile.write(chunk);left-=len(chunk)
        self.close_connection=True
    def route(self,method):
        self.safety(method);parsed=urlsplit(self.path);path=parsed.path;token=self.token();s=self.store
        if path.startswith("/api/v1/"):path="/api/"+path[len("/api/v1/"):]
        if method in ("GET","HEAD"):
            if handle_stream_route(self,method,path,parsed.query,token):return
            if path in STATIC:
                if path=="/admin.html":
                    if s.me(token)["role"]!="admin":fail(403,"admin_required","Admin access required.")
                p=ROOT/"web"/STATIC[path]
                if p.is_file():self.reply(200,p.read_bytes(),MIME[p.suffix]);return
                fail(404,"route","Page not found.")
            m=ASSET.fullmatch(path)
            if m:
                kind,name=m.groups();base=ROOT/"web"/"assets";p=(base/kind/name).resolve()
                if not p.is_relative_to(base.resolve()) or not p.is_file():fail(404,"asset","Asset not found.")
                allowed={"posters":{".jpg",".jpeg",".png",".webp"},"backdrops":{".jpg",".jpeg",".png",".webp"},"clips":{".mp4"},"subtitles":{".vtt"}}
                if p.suffix not in allowed[kind]:fail(404,"asset","Asset not found.")
                if kind in {"clips","subtitles"}:p=s.authorize_media(token,f"{kind}/{name}")
                else:p=s.authorize_artwork(f"{kind}/{name}")
                if kind=="clips":self.media(p);return
                self.reply(200,p.read_bytes(),MIME[p.suffix]);return
            if path=="/api/health":
                with s.connect() as c:c.execute("SELECT 1").fetchone()
                self.reply(200,{"ok":True,"mode":"local-full-stack","service":"Afterglow Cinema"});return
            if path=="/api/me":self.reply(200,s.me(token));return
            if path=="/api/admin/users":self.reply(200,s.admin_users(token));return
            if path=="/api/admin/system":self.reply(200,self.server.system_status(token));return
            if path=="/api/admin/ingest/status":
                if s.me(token)["role"]!="admin":fail(403,"admin_required","Admin access required.")
                self.reply(200,self.server.ingest().status(actor_is_admin=True));return
            if path=="/api/account":self.reply(200,s.account_settings(token));return
            if path=="/api/admin/memberships":self.reply(200,s.admin_memberships(token));return
            if path=="/api/account/export":self.reply(200,s.export_account(token));return
        if method=="POST":
            if path in {"/api/signup","/api/login","/api/guest","/api/password/recover"}:
                self.server.throttle(self.client_address[0],path)
                if path in {"/api/signup","/api/login"}:
                    o=self.fields(("username","password"),("device_label",)); fn=s.signup if path=="/api/signup" else s.login
                    new,d=fn(o["username"],o["password"],old_token=token,device_label=o.get("device_label"));self.reply(201 if path=="/api/signup" else 200,d,cookie=self.cookie(new,d));return
                if path=="/api/guest":
                    o=self.fields((),("device_label",));new,d=s.guest(old_token=token,device_label=o.get("device_label"));self.reply(201,d,cookie=self.cookie(new,d));return
                o=self.fields(("username","recovery_code","new_password"));d=s.recover(o["username"],o["recovery_code"],o["new_password"]);self.reply(200,d,cookie=self.cookie());return
            s.check_csrf(token,self.headers.get("X-CSRF-Token"))
            if path=="/api/logout":
                self.fields();s.logout(token);self.reply(200,{"ok":True},cookie=self.cookie());return
            if path=="/api/password/recovery-code":
                o=self.fields(("current_password",));self.reply(200,s.rotate_recovery(token,o["current_password"]));return
            if path=="/api/account/password":
                o=self.fields(("current_password","new_password"));new,d=s.change_password(token,o["current_password"],o["new_password"]);self.reply(200,d,cookie=self.cookie(new,d));return
            if path=="/api/profiles/select":
                o=self.fields(("profile_id",),("pin",));self.reply(200,s.select_profile(token,o["profile_id"],pin=o.get("pin")));return
            if path=="/api/profiles/create":
                o=self.fields(("name","color"),("kids",));self.reply(201,s.create_profile(token,o["name"],o["color"],o.get("kids",False)));return
            if path=="/api/profiles/update":
                o=self.fields(("profile_id","name","color"),("kids",));self.reply(200,s.update_profile(token,o["profile_id"],o["name"],o["color"],o.get("kids")));return
            if path=="/api/profiles/delete":
                o=self.fields(("profile_id",));self.reply(200,s.delete_profile(token,o["profile_id"]));return
            if path=="/api/settings":
                o=self.fields(("profile_id","reduce_motion"),("subtitles","audio_language","autoplay_next"));self.reply(200,s.settings(token,**o));return
            if path=="/api/history/clear":
                o=self.fields(("profile_id",));self.reply(200,s.clear_history(token,o["profile_id"]));return
            if path=="/api/discovery/settings":
                o=self.fields(("profile_id","ui_language","tv_mode","hover_preview"));self.reply(200,s.discovery_settings(token,**o));return
            if path in {"/api/admin/ingest/submit","/api/admin/ingest/start","/api/admin/ingest/retry"}:
                if s.me(token)["role"]!="admin":fail(403,"admin_required","Admin access required.")
                try:
                    svc=self.server.ingest()
                    if path.endswith("/submit"):
                        d=svc.submit_upload(self.body(MAX_JSON_BODY),actor_is_admin=True);self.reply(201,d);return
                    if path.endswith("/start"):
                        self.fields();self.reply(202,svc.start_next(actor_is_admin=True));return
                    o=self.fields(("job_id",));self.reply(200,svc.retry(o["job_id"],actor_is_admin=True));return
                except PermissionError:fail(403,"admin_required","Admin access required.")
                except ValueError as e:fail(422,"ingest_input",str(e))
            if path=="/api/admin/memberships/change":
                o=self.fields(("account_id","plan","cycle"));self.reply(200,s.admin_membership_change(token,**o));return
            if path=="/api/admin/memberships/cancel":
                o=self.fields(("account_id",));self.reply(200,s.admin_membership_cancel(token,**o));return
            if path=="/api/account/update":
                self.reply(200,s.update_account(token,self.body()));return
            if path=="/api/account/sessions/revoke":
                o=self.fields(("session_id",));self.reply(200,s.revoke_session(token,o["session_id"]));return
            if path=="/api/account/sessions/signout":
                o=self.fields(("scope",));d=s.signout_sessions(token,o["scope"]);self.reply(200,d,cookie=self.cookie() if d["current_signed_out"] else None);return
            if path=="/api/account/devices/revoke":
                o=self.fields(("device_id",));self.reply(200,s.revoke_device(token,o["device_id"]));return
            if path=="/api/account/pin":
                o=self.fields(("current_password","pin"));self.reply(200,s.set_parental_pin(token,o["current_password"],o["pin"]));return
            if path=="/api/account/delete":
                o=self.fields(("current_password","confirmation"));self.reply(200,s.delete_account(token,o["current_password"],o["confirmation"]),cookie=self.cookie());return
            if path=="/api/membership/change":
                o=self.fields(("plan","cycle"));self.reply(200,s.change_membership(token,o["plan"],o["cycle"]));return
            if path=="/api/membership/renew":
                self.fields();self.reply(200,s.renew_membership(token));return
            if path=="/api/membership/cancel":
                self.fields();self.reply(200,s.cancel_membership(token));return
            if path=="/api/admin/users/status":
                o=self.fields(("account_id","disabled"));self.reply(200,s.admin_status(token,o["account_id"],o["disabled"]));return
            if path=="/api/admin/users/revoke":
                o=self.fields(("account_id",));self.reply(200,s.admin_revoke(token,o["account_id"]));return
            if path=="/api/admin/profiles/update":
                o=self.fields(("account_id","profile_id","name","color","kids"));self.reply(200,s.admin_update_profile(token,**o));return
            if path=="/api/admin/profiles/delete":
                o=self.fields(("account_id","profile_id"));self.reply(200,s.admin_delete_profile(token,**o));return
        if handle_catalog_advanced_route(self,method,path,parsed.query,token):return
        if handle_catalog_route(self,method,path,parsed.query,token):return
        fail(404,"route","Route not found.")
    def handle_request(self,method):
        start=time.monotonic();self.observed_status=200
        try:self.route(method)
        except APIError as e:self.reply(e.status,{"error":{"code":e.code,"message":str(e)}})
        except (BrokenPipeError,ConnectionResetError,TimeoutError):self.observed_status=499;self.close_connection=True
        except sqlite3.Error:self.reply(503,{"error":{"code":"storage","message":"Database unavailable."}})
        except Exception:
            # Do not log request bodies, credentials or tokens.
            self.reply(500,{"error":{"code":"internal","message":"Unexpected service error."}})
        finally:
            try:self.server.observe(urlsplit(self.path).path,self.observed_status,(time.monotonic()-start)*1000)
            except Exception:pass
    def do_GET(self):self.handle_request("GET")
    def do_HEAD(self):self.handle_request("HEAD")
    def do_POST(self):self.handle_request("POST")

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--port",type=int,default=8766);p.add_argument("--db",default="afterglow-master.sqlite");p.add_argument("--demo-login",action="store_true",help="Enable local legacy demo only; guest is safer")
    a=p.parse_args()
    if not 1024<=a.port<=65535:p.error("Choose local port 1024–65535.")
    if os.environ.get("AFTERGLOW_PUBLIC_MODE"):p.error("This release's stdlib transport is loopback-only. A deployment review is required.")
    srv=Server(("127.0.0.1",a.port),Store(a.db,allow_demo_login=a.demo_login))
    print(f"Afterglow Cinema: http://127.0.0.1:{a.port}",flush=True)
    try:srv.serve_forever()
    except KeyboardInterrupt:pass
    finally:srv.server_close()
if __name__=="__main__":main()
