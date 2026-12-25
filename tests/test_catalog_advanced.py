import pathlib,shutil,tempfile,unittest,os,time
from accounts import AccountStore, APIError
from catalog_advanced import CatalogAdvancedMixin,handle_catalog_advanced_route
ROOT=pathlib.Path(__file__).resolve().parents[1]
ASSETS=pathlib.Path(os.environ.get("AFTERGLOW_ASSET_ROOT",str(ROOT/"web/assets")))
PASSWORD="fictional-Advanced-password!"
class Store(AccountStore,CatalogAdvancedMixin):
    def __init__(self,path,assets,clock):
        super().__init__(path,clock=clock)
        self.init_catalog(ROOT/"catalog.json",assets)
class AdvancedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.f=tempfile.TemporaryDirectory(); cls.root=pathlib.Path(cls.f.name);cls.assets=cls.root/"assets"
        shutil.copytree(ASSETS,cls.assets,ignore=shutil.ignore_patterns("subtitles"));shutil.copytree(ROOT/"web/assets/subtitles",cls.assets/"subtitles")
    @classmethod
    def tearDownClass(cls):cls.f.cleanup()
    def setUp(self):
        self.t=tempfile.TemporaryDirectory(dir=self.root);self.path=pathlib.Path(self.t.name)/"advanced.sqlite";self.clock=int(time.time())
        self.s=Store(self.path,self.assets,lambda:self.clock)
        self.viewer,self.me=self.s.guest();self.pid=self.me["active_profile"]
    def tearDown(self):self.t.cleanup()
    def admin(self):
        self.s.create_admin("advadmin",PASSWORD);token,_=self.s.login("advadmin",PASSWORD);return token
    def rejects(self,status,callback):
        with self.assertRaises(APIError) as result:callback()
        self.assertEqual(status,result.exception.status,result.exception)
    def test_schedule_future_teaser_no_playback_exact_boundary_and_expiration(self):
        a=self.admin();now=self.clock
        self.s.admin_schedule(a,{"title_id":"blue-hour-district","available":True,"available_from":now+60,"available_until":now+120})
        titles={x["id"] for x in self.s.catalog(self.viewer)["titles"]};self.assertNotIn("blue-hour-district",titles)
        teaser=self.s.detail(self.viewer,"blue-hour-district")
        self.assertEqual("scheduled",teaser["publication_status"]);self.assertFalse(teaser["playable"]);self.assertIsNone(teaser["clip"]);self.assertIsNone(teaser["subtitle"])
        self.assertIn("blue-hour-district",{x["id"] for x in self.s.discover(self.viewer)["coming_soon"]})
        self.rejects(404,lambda:self.s.authorize_media(self.viewer,"clips/blue-hour-district.mp4"))
        self.rejects(404,lambda:self.s.authorize_media(self.viewer,"subtitles/blue-hour-district.vtt"))
        self.clock=now+60
        self.assertEqual("blue-hour-district",self.s.detail(self.viewer,"blue-hour-district")["play_title_id"])
        self.assertTrue(self.s.authorize_media(self.viewer,"clips/blue-hour-district.mp4").exists())
        self.assertIn("blue-hour-district",{x["id"] for x in self.s.discover(self.viewer)["leaving_soon"]})
        self.clock=now+120
        self.rejects(404,lambda:self.s.detail(self.viewer,"blue-hour-district"))
        self.rejects(404,lambda:self.s.authorize_media(self.viewer,"clips/blue-hour-district.mp4"))
        self.rejects(422,lambda:self.s.admin_schedule(a,{"title_id":"blue-hour-district","available":True,"available_from":now+200,"available_until":now+100}))
    def test_parent_schedule_protects_episode_media_and_children_navigation(self):
        a=self.admin();now=self.clock
        self.s.admin_schedule(a,{"title_id":"beyond-blue-hour","available":True,"available_from":now+60,"available_until":None})
        self.assertFalse(self.s.detail(self.viewer,"beyond-blue-hour")["playable"])
        self.assertFalse(self.s.detail(self.viewer,"dust-observatory")["playable"])
        self.rejects(404,lambda:self.s.authorize_media(self.viewer,"clips/dust-observatory.mp4"))
        self.assertNotIn("dust-observatory",{x["id"] for x in self.s.catalog(self.viewer)["titles"]})
        self.clock=now+60
        self.assertEqual("orbit-nine",self.s.detail(self.viewer,"dust-observatory")["next_episode_id"])
        self.s.admin_schedule(a,{"title_id":"orbit-nine","available":False,"available_from":None,"available_until":None})
        self.assertEqual("signal-dawn",self.s.detail(self.viewer,"dust-observatory")["next_episode_id"])
    def test_fuzzy_literal_actor_director_and_combined_filters(self):
        r=self.s.catalog(self.viewer,query="Dust Observtory",sort="relevance")
        self.assertEqual("dust-observatory",r["titles"][0]["id"])
        self.assertEqual(0,self.s.catalog(self.viewer,query="unrelatedxyz")["total"])
        self.assertTrue(all(t["duration"]<=8 for t in self.s.catalog(self.viewer,max_duration="8")["titles"]))
        self.assertEqual(3,self.s.catalog(self.viewer,min_duration=30,max_duration=33)["total"])
        self.assertTrue(all("ja" in t["localizations"] for t in self.s.catalog(self.viewer,language="ja")["titles"]))
        a=self.admin();self.s.admin_update_content(a,{"id":"blue-hour-district","crew":["Director: Fictional Director"],"cast":["Fictional Actress"]},"movie")
        self.s.rate(self.viewer,"blue-hour-district",5,self.pid)
        r=self.s.catalog(self.viewer,actor="Fictional Actres",director="Fictional Directr",genre="Sci-Fi",year=2026,min_rating=4.5,max_duration=8,kind="movie")
        self.assertEqual(["blue-hour-district"],[t["id"] for t in r["titles"]])
        self.rejects(422,lambda:self.s.catalog(self.viewer,min_duration=9,max_duration=8))
        self.rejects(422,lambda:self.s.catalog(self.viewer,min_rating="9"))
    def test_real_trending_and_feedback_empty_then_actual_profile_activity(self):
        initial=self.s.discover(self.viewer);self.assertEqual([],initial["trending_today"]);self.assertEqual([],initial["trending_week"]);self.assertEqual([],initial["hidden_gems"])
        self.assertIn("fallback",initial["recommendation_reason"].lower())
        self.s.progress(self.viewer,"dust-observatory",3000,False,self.pid)
        self.s.playback_event(self.viewer,self.pid,"dust-observatory","play")
        self.s.playback_event(self.viewer,self.pid,"dust-observatory","play")
        r=self.s.discover(self.viewer);trending={x["id"]:x for x in r["trending_today"]}
        self.assertEqual(1,trending["dust-observatory"]["today_viewer_count"]);self.assertEqual(1,trending["beyond-blue-hour"]["today_viewer_count"])
        self.assertEqual("The Dust Observatory",r["because_title"])
        self.assertNotEqual([],r["because_watched"]);self.assertTrue(self.s.recommendations(self.viewer)["personalized"])
        self.s.feedback(self.viewer,"orbit-nine",True,self.pid)
        self.assertNotIn("orbit-nine",{x["id"] for x in self.s.recommendations(self.viewer)["titles"]})
        self.s.feedback(self.viewer,"orbit-nine",False,self.pid)
        self.s.progress_remove(self.viewer,"dust-observatory",self.pid)
        self.assertEqual([],self.s.library(self.viewer)["continue"]);self.assertEqual([],self.s.discover(self.viewer)["trending_today"])
    def test_season_mark_watched_does_not_fake_trending_or_playback_completions(self):
        d=self.s.detail(self.viewer,"beyond-blue-hour");sid=d["seasons"][0]["id"]
        r=self.s.season_watched(self.viewer,sid,self.pid)
        self.assertEqual(["dust-observatory","orbit-nine"],r["title_ids"])
        self.assertTrue(self.s.detail(self.viewer,"dust-observatory")["progress"]["completed"])
        self.assertEqual([],self.s.discover(self.viewer)["trending_today"])
        a=self.admin();stats=self.s.admin_analytics(a);self.assertEqual(2,stats["manual_season_completion_events"]);self.assertEqual(0,stats["playback_completion_pairs"])
        self.assertIsNone(stats["completion_rate"])
        self.rejects(422,lambda:self.s.season_watched(self.viewer,0,self.pid))
    def test_privacy_aggregate_search_threshold_and_history_opt_out(self):
        pids=[p["id"] for p in self.me["profiles"]]
        for pid in pids:
            self.s.select_profile(self.viewer,pid)
            self.s.search_record(self.viewer,"The Dust Observatory",pid)
            self.s.search_record(self.viewer,"private raw query",pid)
        result=self.s.trending_searches(self.viewer);self.assertEqual([{"query":"The Dust Observatory","count":3}],result["searches"])
        self.s.select_profile(self.viewer,self.pid)
        self.assertEqual(["private raw query","The Dust Observatory"],self.s.search_history(self.viewer)["searches"])
        self.assertEqual([],self.s.search_clear(self.viewer,self.pid)["searches"])
        self.assertEqual([],self.s.trending_searches(self.viewer)["searches"])
        with self.s.tx() as c:
            ctx=self.s.catalog_context(c,self.viewer);c.execute("CREATE TABLE ag_account_details(account_id INTEGER PRIMARY KEY,history_enabled INTEGER NOT NULL)")
            c.execute("INSERT INTO ag_account_details VALUES(?,0)",(ctx["account_id"],))
        self.assertFalse(self.s.search_record(self.viewer,"Mystery",self.pid)["history_enabled"])
        self.assertEqual([],self.s.search_history(self.viewer)["history"])
        self.assertFalse(self.s.progress(self.viewer,"dust-observatory",4000,False,self.pid)["history_enabled"])
        self.assertIsNone(self.s.detail(self.viewer,"dust-observatory")["progress"])
        self.assertFalse(self.s.playback_event(self.viewer,self.pid,"dust-observatory","play")["recorded"])
    def test_analytics_real_reported_values_and_admin_audit_permissions_persist(self):
        self.rejects(403,lambda:self.s.admin_analytics(self.viewer));self.rejects(403,lambda:self.s.admin_audit_log(self.viewer))
        a=self.admin();self.s.admin_create_genre(a,{"name":"Experimental New"})
        self.rejects(409,lambda:self.s.admin_create_genre(a,{"name":"Experimental New"}))
        self.s.admin_update_content(a,{"id":"blue-hour-district","title":"Updated original study"},"movie")
        self.s.admin_schedule(a,{"title_id":"blue-hour-district","available":True,"available_from":None,"available_until":None})
        logs=self.s.admin_audit_log(a)["events"];self.assertEqual(["schedule_content","update_movie","create_genre"],[x["action"] for x in logs])
        initial=self.s.admin_analytics(a);self.assertIsNone(initial["average_reported_startup_ms"]);self.assertIsNone(initial["completion_rate"])
        self.s.playback_event(self.viewer,self.pid,"dust-observatory","startup",1230)
        self.s.playback_event(self.viewer,self.pid,"dust-observatory","error")
        self.s.playback_event(self.viewer,self.pid,"dust-observatory","buffer_start")
        self.s.progress(self.viewer,"dust-observatory",4000,False,self.pid)
        self.s.progress(self.viewer,"dust-observatory",8000,True,self.pid)
        self.s.search_record(self.viewer,"Sci-Fi",self.pid)
        analytics=self.s.admin_analytics(a)
        self.assertEqual(1,analytics["daily_active_users"]);self.assertEqual(1,analytics["monthly_active_users"])
        self.assertEqual(1230,analytics["average_reported_startup_ms"]);self.assertEqual(8,analytics["average_saved_position_seconds"])
        self.assertEqual(1,analytics["playback_failures"]);self.assertEqual(1,analytics["buffering_events"]);self.assertEqual(1,analytics["search_activity"])
        self.assertEqual(100,analytics["completion_rate"]);self.assertEqual("beyond-blue-hour",analytics["most_watched_series"][0]["id"])
        self.assertGreater(analytics["registered_media_bytes"],0);self.assertEqual(0,analytics["missing_media_assets"])
        reopened=Store(self.path,self.assets,lambda:self.clock)
        self.assertEqual(3,len(reopened.admin_audit_log(a)["events"]));self.assertEqual(1,reopened.admin_analytics(a)["search_activity"])
    def test_atomic_bulk_metadata_create_update_and_rollback(self):
        a=self.admin()
        def record(slug):
            return {"kind":"movie","id":slug,"title":"Fictional draft "+slug,"description":"Original test only","genres":["Sci-Fi"],"year":2026,"classification":"PG","poster":"posters/blue-hour-district.jpg","backdrop":"backdrops/blue-hour-district.jpg","clip":"clips/blue-hour-district.mp4","available":False}
        self.rejects(403,lambda:self.s.admin_bulk_content(self.viewer,{"action":"create","records":[record("bulk-one")]}))
        broken=record("bulk-bad");broken["clip"]="https://example.invalid/unsafe.mp4"
        self.rejects(422,lambda:self.s.admin_bulk_content(a,{"action":"create","records":[record("bulk-one"),broken]}))
        self.assertFalse(any(x["id"]=="bulk-one" for x in self.s.admin_catalog(a)["titles"]))
        self.assertEqual([],self.s.admin_audit_log(a)["events"])
        result=self.s.admin_bulk_content(a,{"action":"create","records":[record("bulk-one"),record("bulk-two")]})
        self.assertEqual(2,result["count"])
        self.rejects(422,lambda:self.s.admin_bulk_content(a,{"action":"update","records":[{"kind":"movie","id":"bulk-one","title":"Should roll back"},{"kind":"movie","id":"bulk-two","year":-1}]}))
        self.assertEqual("Fictional draft bulk-one",next(t["title"] for t in self.s.admin_catalog(a)["titles"] if t["id"]=="bulk-one"))
        self.assertEqual(2,self.s.admin_bulk_content(a,{"action":"update","records":[{"kind":"movie","id":"bulk-one","title":"First"},{"kind":"movie","id":"bulk-two","title":"Second"}]})["count"])
        self.assertEqual(4,len(self.s.admin_audit_log(a)["events"]))
    def test_advanced_api_dispatcher_contract(self):
        class Server:pass
        class Handler:
            def __init__(self,store,obj=None):self.server=Server();self.server.store=store;self.obj=obj;self.result=None
            def body(self):return self.obj
            def reply(self,status,payload):self.result=(status,payload)
        h=Handler(self.s);self.assertTrue(handle_catalog_advanced_route(h,"GET","/api/catalog","q=Dust+Observtory",self.viewer))
        self.assertEqual("dust-observatory",h.result[1]["titles"][0]["id"])
        h=Handler(self.s);self.assertTrue(handle_catalog_advanced_route(h,"GET","/api/discover","",self.viewer));self.assertEqual(200,h.result[0])
        h=Handler(self.s,{"profile_id":self.pid,"title_id":"dust-observatory","event":"play"})
        self.assertTrue(handle_catalog_advanced_route(h,"POST","/api/playback/event","",self.viewer));self.assertTrue(h.result[1]["recorded"])
        h=Handler(self.s);self.rejects(403,lambda:handle_catalog_advanced_route(h,"GET","/api/admin/analytics","",self.viewer))
