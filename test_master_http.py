"""Exercise real HTTP routes, cookies, account/role isolation and actual media bytes."""
from __future__ import annotations
import http.cookiejar,json,shutil,tempfile,threading,unittest,urllib.request,urllib.error
from pathlib import Path
import master_server as m

class Client:
    def __init__(self,base):
        self.base=base;self.jar=http.cookiejar.CookieJar()
        self.opener=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar));self.csrf=None
    def req(self,path,body=None,*,status=200,headers=None,csrf=True,origin=True,method=None,raw=False):
        h=dict(headers or {})
        if body is not None:
            h.setdefault("Content-Type","application/json")
            if origin:h.setdefault("Origin",self.base)
            if csrf and self.csrf:h.setdefault("X-CSRF-Token",self.csrf)
        req=urllib.request.Request(self.base+path,data=json.dumps(body).encode() if body is not None else None,headers=h,method=method)
        try:r=self.opener.open(req,timeout=10)
        except urllib.error.HTTPError as e:r=e
        with r:
            b=r.read();code=r.status;response_headers=r.headers
        if code!=status:raise AssertionError(f"{path} expected {status}, got {code}: {b[:250]!r}")
        if raw:return b,response_headers
        out=json.loads(b) if b else {}
        if code<400 and isinstance(out,dict) and out.get("csrf_token"):self.csrf=out["csrf_token"]
        return out
class MasterHTTP(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root=m.ROOT;cls.tmp=tempfile.TemporaryDirectory();p=Path(cls.tmp.name)
        shutil.copytree(cls.root/"web",p/"web");shutil.copy2(cls.root/"catalog.json",p/"catalog.json")
        m.ROOT=p;cls.db=p/"test.sqlite";cls.store=m.Store(cls.db);cls.store.create_admin("studio_admin","TestAdmin!12345long")
        cls.server=m.Server(("127.0.0.1",0),cls.store)
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()
        cls.base=f"http://127.0.0.1:{cls.server.server_address[1]}"
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();m.ROOT=cls.root;cls.tmp.cleanup()
    def client(self):return Client(self.base)
    def test_01_access_signup_profile_logout_and_return(self):
        c=self.client();c.req("/api/me",status=401);c.req("/api/catalog",status=401);c.req("/assets/clips/mile-79.mp4",status=401,raw=True);c.req("/admin.html",status=401)
        me=c.req("/api/signup",{"username":"viewer_persist","password":"StrongTest!12345"},status=201)
        self.assertEqual(len(me["recovery_code"]),43);pid=me["active_profile"];self.assertEqual(me["role"],"viewer")
        c.req("/api/admin/users",status=403);c.req("/admin.html",status=403)
        c.req("/api/profiles/create",{"name":"Second","color":"blue","kids":True},csrf=False,status=403)
        p=c.req("/api/profiles/create",{"name":"Second","color":"blue","kids":True},status=201)
        pid2=next(x["id"] for x in p["profiles"] if x["name"]=="Second")
        c.req("/api/watchlist",{"title_id":"mile-79","enabled":True,"profile_id":pid})
        c.req("/api/progress",{"title_id":"mile-79","position_ms":3100,"completed":False,"profile_id":pid})
        c.req("/api/profiles/select",{"profile_id":pid2})
        self.assertEqual(c.req("/api/library")["watchlist"],[])
        c.req("/api/watchlist",{"title_id":"mile-79","enabled":True,"profile_id":pid},status=409)
        c.req("/api/logout",{});c.req("/api/me",status=401);c.csrf=None
        c.req("/api/login",{"username":"viewer_persist","password":"StrongTest!12345"})
        c.req("/api/profiles/select",{"profile_id":pid})
        lib=c.req("/api/library");self.assertEqual(len(lib["watchlist"]),1);self.assertEqual(lib["continue"][0]["progress"]["position_ms"],3100)
    def test_02_catalog_series_media_settings_and_search(self):
        c=self.client();m=c.req("/api/guest",{},status=201);pid=m["active_profile"]
        cat=c.req("/api/catalog");self.assertGreaterEqual(len(cat["titles"]),27)
        parent=next(t for t in cat["titles"] if t["kind"]=="series");detail=c.req("/api/series/"+parent["id"])
        eps=[ep for season in detail["seasons"] for ep in season["episodes"]];self.assertEqual(len(eps),4);self.assertEqual(len({ep["clip"] for ep in eps}),4)
        ep=eps[0];path="/assets/"+ep["clip"];b,h=c.req(path,status=206,headers={"Range":"bytes=0-1023"},raw=True)
        self.assertEqual(len(b),1024);self.assertIn("ftyp",b[:30].decode("latin1"));c.req(path,status=416,headers={"Range":"bytes=999999999-"},raw=True)
        b,h=c.req(path,method="HEAD",raw=True);self.assertEqual(b,b"")
        track=ep["subtitles"][0]["src"];b,h=c.req("/assets/"+track,raw=True);self.assertTrue(b.startswith(b"WEBVTT"))
        self.assertIn("next_episode_id",ep);c.req("/api/like",{"title_id":ep["id"],"enabled":True,"profile_id":pid})
        rec=c.req("/api/recommendations");self.assertTrue(rec["personalized"])
        p=c.req("/api/settings",{"profile_id":pid,"reduce_motion":True,"autoplay_next":True,"subtitles":"en"});self.assertTrue(next(x for x in p["profiles"] if x["id"]==pid)["autoplay_next"])
        q=c.req("/api/catalog?q=harbor");self.assertTrue(q["titles"]);c.req("/api/search/history",{"query":"harbor","profile_id":pid})
        self.assertTrue(c.req("/api/search/history"));c.req("/api/search/history/clear",{"profile_id":pid})
        c.req("/api/logout",{});c.req(path,status=401,raw=True)
    def test_03_admin_crud_permissions_and_validation(self):
        a=self.client();me=a.req("/api/login",{"username":"studio_admin","password":"TestAdmin!12345long"});self.assertEqual(me["role"],"admin")
        a.req("/admin.html",raw=True);stats=a.req("/api/admin/stats");self.assertGreaterEqual(stats["episodes"],12)
        source=a.req("/api/admin/catalog")["titles"][0]
        body={"id":"integration-draft","title":"Local QA draft","description":"Draft content integration test","year":2026,"genres":[source["genre"]],"classification":source["classification"],"poster":source["poster"],"backdrop":source["backdrop"],"clip":source["clip"],"available":False}
        a.req("/api/admin/titles",body,status=201)
        a.req("/api/admin/titles/update",{"id":"integration-draft","title":"Updated QA draft"})
        a.req("/api/admin/titles/delete",{"id":"integration-draft"})
        a.req("/api/admin/artwork/upload",{"kind":"posters","name":"bad","data":"not-image"},status=422)
        a.req("/api/admin/genres",{"name":"integration-genre"},status=201)
        a.req("/api/admin/genres/delete",{"name":"integration-genre"})
    def test_04_origin_roles_and_profile_idor(self):
        c=self.client();c.req("/api/guest",{},origin=False,status=403)
        one=c.req("/api/guest",{},status=201)
        d=self.client();two=d.req("/api/guest",{},status=201)
        c.req("/api/profiles/select",{"profile_id":two["active_profile"]},status=404)
        c.req("/api/admin/catalog",status=403);c.req("/api/admin/artwork/upload",{"kind":"posters","name":"test","data":"bad"},status=403)
        d.req("/api/profile/delete",{},status=404)
        b,h=c.req("/assets/clips/mile-79.mp4",headers={"Range":"bytes=0-10"},status=206,raw=True)
        self.assertEqual(len(b),11)

if __name__=="__main__":unittest.main()
