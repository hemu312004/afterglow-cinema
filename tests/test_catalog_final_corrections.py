"""Regression tests for meaningful profile facets, metadata search, and seed localization migration.

Uses actual published-equivalent catalog/24 original media fixture; no third-party fetch.
"""
import contextlib,json,os,pathlib,shutil,tempfile,threading,time,unittest,urllib.error,urllib.parse,urllib.request
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from accounts import APIError
from accounts_advanced import AdvancedAccountStore
from catalog_backend import handle_catalog_route
from catalog_advanced import CatalogAdvancedMixin,handle_catalog_advanced_route
ROOT=pathlib.Path(__file__).resolve().parents[1]
ASSETS=pathlib.Path(os.environ.get("AFTERGLOW_ASSET_ROOT",str(ROOT/"web/assets")))
PACK=ROOT/"catalog.json"
OLD_CATALOG=pathlib.Path(__file__).resolve().parent/"fixtures/catalog_before_localizations.json"
DAY=86400
class FinalStore(AdvancedAccountStore,CatalogAdvancedMixin):
    def __init__(self,path,assets,seed,clock):
        super().__init__(path,clock=clock)
        self.init_catalog(seed,assets)
class FinalCatalogCorrections(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.root=pathlib.Path(cls.tmp.name);cls.assets=cls.root/"actual-assets"
        shutil.copytree(ASSETS,cls.assets)
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def setUp(self):
        self.tmpdir=tempfile.TemporaryDirectory(dir=self.root);self.path=pathlib.Path(self.tmpdir.name)/"test.sqlite";self.clock=int(time.time())
        self.s=FinalStore(self.path,self.assets,PACK,lambda:self.clock);self.token,self.me=self.s.guest();self.pid=self.me["active_profile"]
    def tearDown(self):self.tmpdir.cleanup()
    def ids(self,result):return {t["id"] for t in result["titles"]}
    def labels(self,items):return {x["value"]:x["count"] for x in items}
    def rejects(self,status,callback):
        with self.assertRaises(APIError) as result:callback()
        self.assertEqual(status,result.exception.status,result.exception)
    def test_all_real_formats_facets_and_localization_counts_no_guaranteed_empty_options(self):
        r=self.s.catalog(self.token)
        self.assertEqual(27,r["total"]);self.assertEqual(24,len([t for t in r["titles"] if t["kind"]!="series"]))
        self.assertEqual(24,len({t["clip"] for t in r["titles"] if t["kind"]!="series"}))
        self.assertEqual({"film","series"},set(self.labels(r["facets"]["formats"])))
        self.assertEqual(27,sum(self.labels(r["facets"]["formats"]).values()))
        self.assertEqual({"Adventure","Drama","Mystery","Sci-Fi","Thriller"},set(r["genres"]))
        self.assertEqual([2026,2025,2024],r["years"])
        self.assertEqual({"en","es","te","fr","pt","ja","de","hi","ko"},set(r["languages"]))
        counts=self.labels(r["facets"]["languages"])
        self.assertEqual(27,counts["en"])
        for lang in set(counts)-{"en"}:self.assertEqual(6,counts[lang])
        self.assertEqual({"unwatched":27},self.labels(r["facets"]["activities"]))
        self.assertNotIn("duration",r["facets"])
        self.assertEqual(27,r["facets"]["recently_added"])
        for facet,query_key in (("formats","format"),("genres","genre"),("years","year"),("languages","language")):
            for option in r["facets"][facet]:
                expected=self.s.catalog(self.token,**{query_key:option["value"]})["total"]
                self.assertEqual(expected,option["count"],f"{facet}:{option}")
                self.assertGreater(option["count"],0)
    def test_combinations_activity_state_facet_alternatives_reset(self):
        chosen={"format":"series","genre":"Sci-Fi","year":2026,"language":"ja","recent":1}
        r=self.s.catalog(self.token,**chosen);self.assertEqual({"blue-hour-district"},self.ids(r))
        t=r["titles"][0];self.assertEqual("Series concept",t["format"]);self.assertEqual("movie",t["kind"])  # standalone fictional series concept, no fabricated episodes
        self.assertEqual(["unwatched"],[x["value"] for x in r["facets"]["activities"]])
        self.s.watchlist(self.token,"blue-hour-district",True,self.pid);self.s.like(self.token,"blue-hour-district",True,self.pid)
        self.s.progress(self.token,"blue-hour-district",3000,False,self.pid)
        filtered=self.s.catalog(self.token,**chosen,saved=1,liked=1,unwatched=1,recommended=1)
        self.assertEqual({"blue-hour-district"},self.ids(filtered))
        self.assertTrue(filtered["titles"][0]["recommended"]);self.assertTrue(filtered["titles"][0]["unwatched"])
        self.s.progress(self.token,"blue-hour-district",8000,True,self.pid)
        watched=self.s.catalog(self.token,**chosen,saved=1,liked=1,watched=1)
        self.assertEqual({"blue-hour-district"},self.ids(watched));self.assertFalse(watched["titles"][0]["recommended"])
        self.assertNotIn("recommended",self.labels(watched["facets"]["activities"]))
        self.assertEqual(0,self.s.catalog(self.token,**chosen,watched=1,unwatched=1)["total"])
        self.assertEqual(0,self.s.catalog(self.token,**chosen,unwatched=1)["total"])
        alt=self.s.catalog(self.token,format="series",year=2026)
        for option in alt["facets"]["genres"]:
            self.assertEqual(option["count"],self.s.catalog(self.token,format="series",year=2026,genre=option["value"])["total"])
        for option in alt["facets"]["formats"]:
            self.assertEqual(option["count"],self.s.catalog(self.token,format=option["value"],year=2026)["total"])
        self.assertEqual(27,self.s.catalog(self.token)["total"]) # reset, not data deletion
        self.assertEqual(1,self.s.catalog(self.token,saved=True)["total"])
    def test_profile_isolation_and_kid_facets_do_not_offer_unavailable_genres(self):
        self.s.watchlist(self.token,"glass-tides",True,self.pid);self.s.like(self.token,"glass-tides",True,self.pid);self.s.progress(self.token,"glass-tides",8000,True,self.pid)
        self.assertIn("glass-tides",self.ids(self.s.catalog(self.token,saved=True,liked=True,watched=True)))
        other=next(p for p in self.me["profiles"] if p["id"]!=self.pid and not p["kids"])
        self.s.select_profile(self.token,other["id"])
        for flag in ("saved","liked","watched","recommended"):
            result=self.s.catalog(self.token,**{flag:True});self.assertEqual(0,result["total"],flag)
        self.assertEqual({"unwatched":27},self.labels(self.s.catalog(self.token)["facets"]["activities"]))
        self.rejects(409,lambda:self.s.watchlist(self.token,"glass-tides",False,self.pid))
        kid=next(p for p in self.me["profiles"] if p["kids"]);self.s.select_profile(self.token,kid["id"])
        r=self.s.catalog(self.token)
        self.assertNotIn("Thriller",r["genres"])
        self.assertFalse(any(t["classification"] not in ("PG","G") for t in r["titles"]))
        self.assertEqual(0,self.s.catalog(self.token,genre="Thriller")["total"])
        separate,_=self.s.guest();self.assertEqual(0,self.s.catalog(separate,saved=True)["total"])
    def test_parent_completion_requires_all_actual_episodes_and_recent_batch_persists(self):
        parent=self.s.detail(self.token,"beyond-blue-hour");self.assertFalse(parent["watched"])
        s1,s2=[x["id"] for x in parent["seasons"]]
        self.s.season_watched(self.token,s1,self.pid);self.assertFalse(self.s.detail(self.token,parent["id"])["watched"])
        self.s.season_watched(self.token,s2,self.pid);self.assertTrue(self.s.detail(self.token,parent["id"])["watched"])
        watched=self.ids(self.s.catalog(self.token,watched=1))
        self.assertTrue({"dust-observatory","orbit-nine","signal-dawn","midnight-frequency","beyond-blue-hour"}<=watched)
        self.assertNotIn(parent["id"],self.ids(self.s.catalog(self.token,recommended=1)))
        with self.s.tx() as c:c.execute("UPDATE catalog_content SET created=? WHERE id=?",(self.clock-31*DAY,"mothlight"))
        self.assertNotIn("mothlight",self.ids(self.s.catalog(self.token,recent=1)))
        self.assertEqual(26,self.s.catalog(self.token)["facets"]["recently_added"])
        reopened=FinalStore(self.path,self.assets,PACK,lambda:self.clock)
        self.assertNotIn("mothlight",self.ids(reopened.catalog(self.token,recent=1)))
        self.assertEqual(27,reopened.catalog(self.token)["total"])
    def test_title_genre_year_localized_and_description_fuzzy_search(self):
        for q,id in [("Mlie 79","mile-79"),("anomalus","dust-observatory"),("cartograhper","map-rain"),("La milal 79","mile-79"),("終電の秘密","train-station")]:
            results=self.s.catalog(self.token,query=q,sort="relevance")
            self.assertIn(id,self.ids(results),q)
        self.assertEqual({2024},{t["year"] for t in self.s.catalog(self.token,query="2024")["titles"]})
        self.assertTrue(any("Sci-Fi" in t["genres"] for t in self.s.catalog(self.token,query="Sci-Fi")["titles"]))
        telugu=next(t for t in json.loads(PACK.read_text()) if t["id"]=="glass-tides")["localizations"]["te"]["description"]
        term=next(word for word in telugu.split() if "\u200c" in word)
        self.assertIn("glass-tides",self.ids(self.s.catalog(self.token,query=term)))
        self.rejects(422,lambda:self.s.catalog(self.token,query="bad\u202econtrol"))
        self.assertEqual("mile-79",self.s.suggest(self.token,"Mlie 79")["titles"][0]["id"])
        self.assertEqual([],self.s.suggest(self.token,"xyznotatitle987")["titles"])
        # A real search suggestion must not silently create history.
        self.assertEqual([],self.s.search_history(self.token)["history"])
        self.s.search_record(self.token,"Mlie 79",self.pid)
        self.assertEqual(["Mlie 79"],self.s.search_history(self.token)["searches"])
        self.s.search_clear(self.token,self.pid);self.assertEqual([],self.s.search_history(self.token)["searches"])
        self.assertEqual([],self.s.trending_searches(self.token)["searches"])
    def test_localization_additive_migration_preserves_admin_edits_archive_and_intentional_removal(self):
        oldpath=pathlib.Path(self.tmpdir.name)/"old.sqlite"
        # Use the actual earlier catalogue snapshot, before the new 8-language pack.
        old=FinalStore(oldpath,self.assets,OLD_CATALOG,lambda:self.clock)
        old.create_admin("migrationadmin","fictional-migration-pass!")
        admin,_=old.login("migrationadmin","fictional-migration-pass!")
        old.admin_update_content(admin,{"id":"blue-hour-district","localizations":{"ja":{"title":"Administrator Japanese title","description":"Administrator-preserved text"}}},"movie")
        old.admin_delete_content(admin,{"id":"mile-79"},"movie")
        # New bundled pack is installed; existing user's DB remains unchanged except missing locales.
        new=FinalStore(oldpath,self.assets,PACK,lambda:self.clock)
        catalog=new.admin_catalog(admin)
        blue=next(t for t in catalog["titles"] if t["id"]=="blue-hour-district")
        self.assertEqual("Administrator Japanese title",blue["localizations"]["ja"]["title"])
        self.assertIn("ko",blue["localizations"])
        self.assertTrue(all(t["id"]!="mile-79" for t in catalog["titles"]))
        with new.connect() as c:
            self.assertEqual(0,c.execute("SELECT COUNT(*) FROM catalog_localizations WHERE content_id='mile-79'").fetchone()[0])
            self.assertEqual(1,c.execute("SELECT deleted FROM catalog_content WHERE id='mile-79'").fetchone()[0])
        new.admin_update_content(admin,{"id":"blue-hour-district","localizations":{"ja":{"title":"Administrator Japanese title","description":"Administrator-preserved text"}}},"movie")
        again=FinalStore(oldpath,self.assets,PACK,lambda:self.clock)
        blue2=next(t for t in again.admin_catalog(admin)["titles"] if t["id"]=="blue-hour-district")
        self.assertNotIn("ko",blue2["localizations"])
    def test_actual_http_combined_routes_fuzzy_suggestions_history_and_reset(self):
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def body(self,max_bytes=8192):
                n=int(self.headers.get("Content-Length","0"))
                if not 0<n<=max_bytes:raise APIError(413,"body","Too large")
                return json.loads(self.rfile.read(n))
            def reply(self,status,payload):
                data=json.dumps(payload).encode();self.send_response(status);self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(data)));self.end_headers();self.wfile.write(data)
            def route(self,method):
                p=urllib.parse.urlparse(self.path);token=self.headers.get("X-Test-Session")
                try:
                    if not handle_catalog_advanced_route(self,method,p.path,p.query,token) and not handle_catalog_route(self,method,p.path,p.query,token):self.reply(404,{"error":{"code":"not_found"}})
                except APIError as e:self.reply(e.status,{"error":{"code":e.code,"message":str(e)}})
            def do_GET(self):self.route("GET")
            def do_POST(self):self.route("POST")
        server=ThreadingHTTPServer(("127.0.0.1",0),Handler);server.store=self.s;thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        base="http://127.0.0.1:"+str(server.server_address[1])
        def req(path,body=None,token=self.token):
            data=None if body is None else json.dumps(body).encode()
            headers={"X-Test-Session":token}
            if data:headers["Content-Type"]="application/json"
            try:
                with urllib.request.urlopen(urllib.request.Request(base+path,data=data,headers=headers),timeout=4) as r:return r.status,json.load(r)
            except urllib.error.HTTPError as e:return e.code,json.load(e)
        try:
            self.assertEqual(27,req("/api/catalog")[1]["total"])
            q="/api/catalog?format=series&genre=Sci-Fi&year=2026&language=ja&recent=1"
            self.assertEqual({"blue-hour-district"},self.ids(req(q)[1]))
            self.assertEqual(200,req("/api/watchlist",{"title_id":"blue-hour-district","enabled":True,"profile_id":self.pid})[0])
            self.assertEqual(200,req("/api/like",{"title_id":"blue-hour-district","enabled":True,"profile_id":self.pid})[0])
            self.assertEqual({"blue-hour-district"},self.ids(req(q+"&saved=1&liked=1&unwatched=1&recommended=1")[1]))
            self.assertEqual(0,req(q+"&watched=1")[1]["total"])
            self.assertEqual("mile-79",req("/api/search/suggest?q=Mlie+79")[1]["titles"][0]["id"])
            self.assertEqual(200,req("/api/search/history",{"query":"Mlie 79","profile_id":self.pid})[0])
            self.assertEqual(["Mlie 79"],req("/api/search/history")[1]["searches"])
            self.assertEqual([],req("/api/search/history/clear",{"profile_id":self.pid})[1]["searches"])
            self.assertEqual(27,req("/api/catalog")[1]["total"])
            self.assertEqual(400,req("/api/catalog?recent=1&recently_added=1")[0])
            self.assertEqual(422,req("/api/catalog?saved=invalid")[0])
            self.assertEqual(401,req("/api/catalog",token="")[0])
        finally:server.shutdown();server.server_close();thread.join(2)

if __name__=="__main__":unittest.main(verbosity=2)
