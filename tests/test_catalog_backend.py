import base64, contextlib, io, json, os, pathlib, shutil, tempfile, threading, unittest, urllib.error, urllib.request
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlparse
from accounts import AccountStore, APIError
from catalog_backend import CatalogMixin, handle_catalog_route
ROOT=pathlib.Path(__file__).resolve().parents[1]
ORIGINAL=pathlib.Path(os.environ.get("AFTERGLOW_ASSET_ROOT",str(ROOT/"web/assets")))
PASSWORD="fictional-Test-password!"
class Store(AccountStore,CatalogMixin):
    def __init__(self,path,assets):
        super().__init__(path)
        self.init_catalog(ROOT/"catalog.json",assets)

class CatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory();cls.root=pathlib.Path(cls.temp.name)
        cls.assets=cls.root/"assets"
        shutil.copytree(ORIGINAL,cls.assets,ignore=shutil.ignore_patterns("subtitles"))
        shutil.copytree(ROOT/"web/assets/subtitles",cls.assets/"subtitles")
    @classmethod
    def tearDownClass(cls):cls.temp.cleanup()
    def setUp(self):
        self.work=tempfile.TemporaryDirectory(dir=self.root)
        self.path=pathlib.Path(self.work.name)/"test.sqlite";self.s=Store(self.path,self.assets)
        self.viewer,self.me=self.s.guest();self.pid=self.me["active_profile"]
    def tearDown(self):self.work.cleanup()
    def administrator(self):
        self.s.create_admin("testadmin",PASSWORD);self.admin,self.adm=self.s.login("testadmin",PASSWORD);return self.admin
    def rejects(self,status,callback):
        with self.assertRaises(APIError) as result:callback()
        self.assertEqual(status,result.exception.status,result.exception)
        return result.exception
    def movie(self,slug="draft-film",clip="clips/blue-hour-district.mp4",available=False):
        return {"id":slug,"title":"Fictional admin test","description":"A fictional software test, not a real commercial film.",
                "tagline":"Original preview","year":2026,"genres":["Sci-Fi"],"classification":"PG","cast":["Fictional Actor"],"crew":["Fictional Director"],"poster":"posters/blue-hour-district.jpg","backdrop":"backdrops/blue-hour-district.jpg","clip":clip,"featured":False,"available":available}
    def series(self,slug="test-series"):
        d=self.movie(slug,available=True);d.pop("clip");return d
    def test_seed_distinct_playable_media_real_seasons_and_captions(self):
        r=self.s.catalog(self.viewer);self.assertEqual(27,r["total"])
        playable=[t for t in r["titles"] if t["kind"]!="series"]
        self.assertEqual(24,len(playable));self.assertEqual(24,len({t["clip"] for t in playable}))
        self.assertEqual(12,len([t for t in playable if t["kind"]=="movie"]));self.assertEqual(12,len([t for t in playable if t["kind"]=="episode"]))
        for parent in (t for t in r["titles"] if t["kind"]=="series"):
            d=self.s.detail(self.viewer,parent["id"]);self.assertEqual(2,len(d["seasons"]));self.assertEqual([2,2],[len(x["episodes"]) for x in d["seasons"]]);self.assertEqual(32,d["duration"]);self.assertEqual(d["seasons"][0]["episodes"][0]["id"],d["play_title_id"])
        for t in playable:
            self.assertEqual(8000,t["duration_ms"]);self.assertEqual("ftyp",self.s.authorize_media(self.viewer,t["clip"]).read_bytes()[4:8].decode())
            self.assertTrue(self.s.authorize_media(self.viewer,t["subtitle"]).read_text().startswith("WEBVTT"))
        self.assertEqual(10,len(r["genres"]));self.assertEqual(27,len({t["id"] for t in r["titles"]}))
    def test_real_search_filters_metadata_and_suggestions(self):
        self.assertEqual("dust-observatory",self.s.catalog(self.viewer,query="Dust Observatory")["titles"][0]["id"])
        self.assertTrue(all("Sci-Fi" in t["genres"] for t in self.s.catalog(self.viewer,genre="sci-fi")["titles"]))
        self.assertTrue(all(t["year"]==2025 for t in self.s.catalog(self.viewer,year="2025")["titles"]))
        self.assertEqual(3,self.s.catalog(self.viewer,kind="series")["total"])
        self.assertEqual(12,self.s.catalog(self.viewer,kind="movie")["total"])
        self.assertEqual(12,self.s.catalog(self.viewer,kind="episode")["total"])
        self.assertEqual("train-station",self.s.catalog(self.viewer,query="終電の秘密")["titles"][0]["id"])
        self.assertEqual(0,self.s.catalog(self.viewer,query="doesnotexist")["total"])
        self.assertEqual(2,len(self.s.catalog(self.viewer,limit=2,offset=2)["titles"]))
        self.assertEqual("mile-79",self.s.suggest(self.viewer,"Mile 79")["titles"][0]["id"])
        self.rejects(400,lambda:self.s.catalog(self.viewer,genre="not-real"))
        self.rejects(400,lambda:self.s.catalog(self.viewer,kind="bogus"))
        self.rejects(422,lambda:self.s.catalog(self.viewer,year="nonsense"))
    def test_episode_navigation_next_previous_and_series_resume(self):
        ep=self.s.detail(self.viewer,"dust-observatory");self.assertEqual("orbit-nine",ep["next_episode_id"]);self.assertIsNone(ep["prev_episode_id"])
        ep2=self.s.detail(self.viewer,"orbit-nine");self.assertEqual("dust-observatory",ep2["prev_episode_id"]);self.assertEqual("signal-dawn",ep2["next_episode_id"])
        self.assertIsNone(self.s.detail(self.viewer,"midnight-frequency")["next_episode_id"])
        self.s.progress(self.viewer,"dust-observatory",3000,False,self.pid)
        r=self.s.detail(self.viewer,"beyond-blue-hour");self.assertEqual("dust-observatory",r["play_title_id"]);self.assertEqual(3000,r["progress"]["position_ms"])
        self.s.progress(self.viewer,"dust-observatory",8000,True,self.pid)
        self.assertEqual("orbit-nine",self.s.detail(self.viewer,"beyond-blue-hour")["play_title_id"])
        self.rejects(422,lambda:self.s.progress(self.viewer,"beyond-blue-hour",4000,False,self.pid))
        self.rejects(422,lambda:self.s.progress(self.viewer,"orbit-nine",4000,True,self.pid))
    def test_kids_profile_media_search_and_episode_access_guard(self):
        kids=next(p for p in self.me["profiles"] if p["kids"]);self.s.select_profile(self.viewer,kids["id"])
        items=self.s.catalog(self.viewer)["titles"]
        self.assertTrue(all(x["classification"] in ("G","PG") for x in items))
        self.assertFalse(any(x["id"]=="nightfall-dispatches" for x in items))
        self.rejects(404,lambda:self.s.detail(self.viewer,"mile-79"))
        self.rejects(404,lambda:self.s.authorize_media(self.viewer,"clips/mile-79.mp4"))
        self.rejects(404,lambda:self.s.authorize_media(self.viewer,"subtitles/mile-79.vtt"))
        self.rejects(409,lambda:self.s.watchlist(self.viewer,"dust-observatory",True,self.pid))
        self.assertEqual([],self.s.suggest(self.viewer,"Mile 79")["titles"])
        self.assertTrue(self.s.authorize_media(self.viewer,"clips/dust-observatory.mp4").exists())
    def test_ratings_watchlist_recommendations_and_profile_isolation(self):
        t=self.s.watchlist(self.viewer,"quiet-coordinates",True,self.pid);self.assertTrue(t["in_watchlist"])
        movie=self.s.rate(self.viewer,"glass-tides",4,self.pid);self.assertEqual({"average":4.0,"count":1,"mine":4},movie["rating"])
        self.s.progress(self.viewer,"glass-tides",2000,False,self.pid)
        self.assertTrue(self.s.recommendations(self.viewer)["personalized"])
        self.assertEqual("quiet-coordinates",self.s.library(self.viewer)["watchlist"][0]["id"])
        self.assertEqual("glass-tides",self.s.library(self.viewer)["continue"][0]["id"])
        second=next(p for p in self.me["profiles"] if p["id"]!=self.pid and not p["kids"]);self.s.select_profile(self.viewer,second["id"])
        self.assertEqual([],self.s.library(self.viewer)["watchlist"]);self.assertEqual([],self.s.library(self.viewer)["continue"])
        self.assertIsNone(self.s.detail(self.viewer,"glass-tides")["rating"]["mine"])
        self.assertEqual(4.0,self.s.detail(self.viewer,"glass-tides")["rating"]["average"])
        self.s.select_profile(self.viewer,self.pid);self.assertTrue(self.s.like(self.viewer,"glass-tides",True,self.pid)["liked"])
        self.assertFalse(self.s.like(self.viewer,"glass-tides",False,self.pid)["liked"])
        self.assertTrue(self.s.watchlist(self.viewer,"quiet-coordinates",False,self.pid)["in_watchlist"] is False)
    def test_search_history_deduplicated_bounded_profile_scoped(self):
        self.s.search_record(self.viewer,"Sci-Fi",self.pid);self.s.search_record(self.viewer,"sci-fi",self.pid)
        self.assertEqual(1,len(self.s.search_history(self.viewer)["history"]))
        for i in range(30):self.s.search_record(self.viewer,"query "+str(i),self.pid)
        self.assertEqual(25,len(self.s.search_history(self.viewer)["history"]))
        second=next(p for p in self.me["profiles"] if p["id"]!=self.pid);self.s.select_profile(self.viewer,second["id"])
        self.assertEqual([],self.s.search_history(self.viewer)["history"])
        self.rejects(409,lambda:self.s.search_clear(self.viewer,self.pid))
        self.s.select_profile(self.viewer,self.pid);self.assertEqual([],self.s.search_clear(self.viewer,self.pid)["history"])
    def test_admin_rbac_crud_duplicate_clip_archive_and_playback(self):
        self.rejects(403,lambda:self.s.admin_catalog(self.viewer));self.rejects(403,lambda:self.s.admin_create_content(self.viewer,self.movie(),"movie"))
        a=self.administrator();r=self.s.admin_create_content(a,self.movie(),"movie");self.assertEqual("draft-film",r["id"])
        self.rejects(404,lambda:self.s.detail(self.viewer,"draft-film"))
        self.rejects(409,lambda:self.s.admin_update_content(a,{"id":"draft-film","available":True},"movie"))
        self.s.admin_delete_content(a,{"id":"blue-hour-district"},"movie")
        self.s.admin_update_content(a,{"id":"draft-film","available":True,"title":"Updated fictional movie"},"movie")
        d=self.s.detail(self.viewer,"draft-film");self.assertEqual("Updated fictional movie",d["title"]);self.assertEqual(8,d["duration"])
        self.assertEqual("draft-film",self.s.catalog(self.viewer,actor="Fictional Actor")["titles"][0]["id"])
        self.assertEqual("blue-hour-district.mp4",self.s.authorize_media(self.viewer,d["clip"]).name)
        self.s.watchlist(self.viewer,"draft-film",True,self.pid)
        self.s.admin_delete_content(a,{"id":"draft-film"},"movie")
        self.rejects(404,lambda:self.s.detail(self.viewer,"draft-film"));self.rejects(404,lambda:self.s.authorize_media(self.viewer,d["clip"]))
        self.assertEqual([],self.s.library(self.viewer)["watchlist"])
        self.assertEqual(2,self.s.admin_stats(a)["deleted"])
        # The archive and edits must survive reopening the database; seed must not overwrite.
        s2=Store(self.path,self.assets);self.rejects(404,lambda:s2.detail(self.viewer,"blue-hour-district"))
        self.assertEqual(2,s2.admin_stats(a)["deleted"])
    def test_admin_series_seasons_episode_crud_and_distinct_media_rules(self):
        a=self.administrator()
        self.s.admin_create_content(a,self.series(),"series")
        self.rejects(404,lambda:self.s.detail(self.viewer,"test-series"))
        s1=self.s.admin_create_season(a,{"series_id":"test-series","number":1,"title":"First"})["id"]
        s2=self.s.admin_create_season(a,{"series_id":"test-series","number":2,"title":"Second"})["id"]
        self.rejects(409,lambda:self.s.admin_create_season(a,{"series_id":"test-series","number":1,"title":"Duplicate"}))
        self.s.admin_create_episode(a,{"season_id":s1,"title_id":"blue-hour-district","number":1})
        self.s.admin_create_episode(a,{"season_id":s2,"title_id":"clockwork-orchard","number":1})
        self.rejects(409,lambda:self.s.admin_create_episode(a,{"season_id":s1,"title_id":"dust-observatory","number":2}))
        self.rejects(422,lambda:self.s.admin_create_episode(a,{"season_id":s2,"title_id":"quiet-coordinates","number":2}))
        r=self.s.detail(self.viewer,"test-series");self.assertEqual([1,2],[s["number"] for s in r["seasons"]])
        self.assertEqual("clockwork-orchard",r["seasons"][0]["episodes"][0]["next_episode_id"])
        self.s.admin_update_episode(a,{"title_id":"clockwork-orchard","season_id":s1,"number":2})
        self.assertEqual("clockwork-orchard",self.s.detail(self.viewer,"blue-hour-district")["next_episode_id"])
        self.s.admin_update_season(a,{"id":s1,"number":3,"title":"Reordered"})
        self.assertEqual(3,self.s.detail(self.viewer,"test-series")["seasons"][0]["number"])
        self.s.admin_delete_episode(a,{"title_id":"clockwork-orchard"});self.assertEqual("movie",self.s.detail(self.viewer,"clockwork-orchard")["kind"])
        self.s.admin_delete_season(a,{"id":s1});self.assertEqual("movie",self.s.detail(self.viewer,"blue-hour-district")["kind"])
        self.s.admin_delete_content(a,{"id":"test-series"},"series");self.rejects(404,lambda:self.s.detail(self.viewer,"test-series"))
    def test_genre_and_metadata_validation_and_safe_local_asset_selection(self):
        a=self.administrator();self.s.admin_create_genre(a,{"name":"Experimental"});d=self.movie();d["genres"]=["Sci-Fi","Experimental"];self.s.admin_create_content(a,d,"movie")
        self.s.admin_update_genre(a,{"name":"Experimental","new_name":"Experimental Cinema"})
        self.assertIn("Experimental Cinema",next(x for x in self.s.admin_catalog(a)["titles"] if x["id"]=="draft-film")["genres"])
        self.rejects(409,lambda:self.s.admin_delete_genre(a,{"name":"Experimental Cinema"}))
        self.s.admin_update_content(a,{"id":"draft-film","genres":["Sci-Fi"]},"movie");self.s.admin_delete_genre(a,{"name":"Experimental Cinema"})
        for patch in ({"poster":"../secret.jpg"},{"clip":"https://example.invalid/fake.mp4"},{"clip":"clips/../secret.mp4"},{"clip":"clips/not-in-catalog.mp4"},{"classification":["PG"]},{"year":False},{"duration":123},{"cast":["A","a"]},{"genres":[]},{"featured":1}):
            self.rejects(422,lambda:self.s.admin_update_content(a,{"id":"draft-film",**patch},"movie"))
        self.rejects(404,lambda:self.s.authorize_media(self.viewer,"../etc/passwd"))
        self.rejects(401,lambda:self.s.authorize_media(None,"clips/blue-hour-district.mp4"))
    def test_bounded_jpeg_upload_validates_reencodes_and_role_guards(self):
        from PIL import Image
        a=self.administrator();img=Image.new("RGB",(100,200),"#332244");buf=io.BytesIO();img.save(buf,format="JPEG")
        d={"kind":"posters","name":"test-artwork","data":base64.b64encode(buf.getvalue()).decode()}
        self.rejects(403,lambda:self.s.admin_upload_artwork(self.viewer,d))
        self.rejects(422,lambda:self.s.admin_upload_artwork(a,{**d,"name":"../bad"}))
        self.rejects(422,lambda:self.s.admin_upload_artwork(a,{**d,"kind":"clips"}))
        self.rejects(422,lambda:self.s.admin_upload_artwork(a,{**d,"data":"badbase64"}))
        r=self.s.admin_upload_artwork(a,d);self.assertIn(r["path"],self.s.admin_assets(a)["posters"])
        self.assertTrue(self.s.authorize_artwork(r["path"]).exists());self.assertTrue(r["path"].startswith("posters/test-artwork-"))
        d2=self.movie();d2["poster"]=r["path"];self.s.admin_create_content(a,d2,"movie")
        self.assertEqual(r["path"],next(x for x in self.s.admin_catalog(a)["titles"] if x["id"]=="draft-film")["poster"])

    def test_dispatcher_actual_http_method_and_body_contract(self):
        outer=self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def body(self,max_bytes=8192):
                n=int(self.headers.get("Content-Length","0"))
                if not 0<n<=max_bytes:raise APIError(413,"body","Too large")
                return json.loads(self.rfile.read(n))
            def reply(self,status,payload):
                data=json.dumps(payload).encode();self.send_response(status);self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(data)));self.end_headers();self.wfile.write(data)
            def route(self,method):
                parsed=urlparse(self.path);token=self.headers.get("X-Test-Session")
                try:
                    if not handle_catalog_route(self,method,parsed.path,parsed.query,token):self.reply(404,{"error":{"code":"not_found"}})
                except APIError as e:self.reply(e.status,{"error":{"code":e.code,"message":str(e)}})
            def do_GET(self):self.route("GET")
            def do_POST(self):self.route("POST")
        server=ThreadingHTTPServer(("127.0.0.1",0),Handler);server.store=self.s
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        base="http://127.0.0.1:"+str(server.server_address[1])
        def req(path,token,body=None):
            headers={"X-Test-Session":token}
            data=None if body is None else json.dumps(body).encode()
            if data:headers["Content-Type"]="application/json"
            op=urllib.request.Request(base+path,data=data,headers=headers)
            try:
                with urllib.request.urlopen(op,timeout=4) as r:return r.status,json.load(r)
            except urllib.error.HTTPError as e:return e.code,json.load(e)
        try:
            self.assertEqual(3,req("/api/catalog?kind=series",self.viewer)[1]["total"])
            self.assertEqual(400,req("/api/catalog?q=x&q=y",self.viewer)[0])
            self.assertEqual(403,req("/api/admin/catalog",self.viewer)[0])
            self.assertEqual(200,req("/api/series/beyond-blue-hour",self.viewer)[0])
            self.assertEqual(200,req("/api/ratings",self.viewer,{"title_id":"dust-observatory","value":4,"profile_id":self.pid})[0])
            self.assertEqual(422,req("/api/progress",self.viewer,{"title_id":"beyond-blue-hour","position_ms":10,"completed":False,"profile_id":self.pid})[0])
            a=self.administrator();self.assertEqual(201,req("/api/admin/titles",a,self.movie())[0])
            self.assertEqual(200,req("/api/admin/titles/update",a,{"id":"draft-film","title":"Edited"})[0])
            self.assertEqual(200,req("/api/admin/titles/delete",a,{"id":"draft-film"})[0])
        finally:server.shutdown();server.server_close();thread.join(2)

if __name__=="__main__":unittest.main(verbosity=2)
