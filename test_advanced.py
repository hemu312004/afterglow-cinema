"""Phase 2 persistence and scope checks, with actual SQLite files."""
import calendar,datetime,json,tempfile,unittest,sqlite3
from pathlib import Path
from accounts import AccountStore,APIError
from accounts_advanced import AdvancedAccountStore,advance_period
PW="local-test-password!"
class AdvancedChecks(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/"test.sqlite";self.tick=1700000000
        self.s=AdvancedAccountStore(self.path,clock=lambda:self.tick);self.t,self.me=self.s.signup("member",PW,device_label="Desktop browser")
        self.uid=self.me["account_id"]
    def tearDown(self):self.tmp.cleanup()
    def error(self,status,fn,*a,code=None,**kw):
        with self.assertRaises(APIError) as e:fn(*a,**kw)
        self.assertEqual(e.exception.status,status)
        if code:self.assertEqual(e.exception.code,code)
    def settings(self,history=True):
        return dict(display_name="Sample Viewer",email="example@sample.invalid",locale="ja",notifications={"news":False,"security":True},history_enabled=history)
    def test_prefs_persistence_and_privacy(self):
        b=self.s.update_account(self.t,self.settings(False))
        self.assertEqual(b["account"]["display_name"],"Sample Viewer");self.assertFalse(b["account"]["history_enabled"])
        self.assertFalse(b["account"]["email_verified"])
        self.error(422,self.s.update_account,self.t,{**self.settings(),"email":"bad"})
        self.error(422,self.s.update_account,self.t,{**self.settings(),"notifications":{"news":False}})
        self.error(422,self.s.update_account,self.t,{**self.settings(),"locale":"unknown"})
        with self.s.tx() as c:
            ctx=self.s.require_active_profile(c,self.t,self.me["active_profile"])
            self.assertIsNone(self.s.progress_set(c,ctx,"demo-episode",3000,False,10000)["progress"])
        re=AdvancedAccountStore(self.path,clock=lambda:self.tick)
        self.assertEqual(re.account_settings(self.t)["account"]["locale"],"ja")
        re.update_account(self.t,self.settings(True))
        with re.tx() as c:
            ctx=re.require_active_profile(c,self.t,self.me["active_profile"])
            self.assertEqual(re.progress_set(c,ctx,"demo-episode",3000,False,10000)["progress"]["position_ms"],3000)
    def test_session_and_device_isolation(self):
        other,om=self.s.signup("other",PW,device_label="Other browser")
        t2,_=self.s.login("member",PW,device_label="Tablet browser")
        t3,_=self.s.login("member",PW,device_label="TV browser")
        a=self.s.account_settings(self.t);self.assertEqual(len(a["sessions"]),3)
        self.assertEqual(len({r["id"] for r in a["sessions"]}),3)
        self.assertTrue(all(len(r["id"])==32 and r["id"] not in (self.t,t2,t3) for r in a["sessions"]))
        self.assertEqual(len(a["devices"]),3)
        o=self.s.account_settings(other);other_id=o["sessions"][0]["id"];other_device=o["devices"][0]["id"]
        self.error(404,self.s.revoke_session,self.t,other_id)
        self.error(404,self.s.revoke_device,self.t,other_device)
        now=next(x for x in a["sessions"] if x["current"])
        self.error(409,self.s.revoke_session,self.t,now["id"])
        self.error(409,self.s.revoke_device,self.t,now["device_id"])
        tablet=next(x for x in a["sessions"] if x["device_label"]=="Tablet browser")
        self.s.revoke_session(self.t,tablet["id"]);self.error(401,self.s.me,t2)
        tv=next(x for x in a["devices"] if x["label"]=="TV browser")
        result=self.s.revoke_device(self.t,tv["id"])
        self.assertTrue(next(x for x in result["devices"] if x["id"]==tv["id"])["revoked"])
        self.error(401,self.s.me,t3)
        self.assertTrue(self.s.me(other));self.assertEqual(len(self.s.account_settings(self.t)["sessions"]),1)
    def test_sign_out_others_all_and_activity(self):
        t2,_=self.s.login("member",PW,device_label="Tablet")
        self.error(401,self.s.login,"member","wrong-long-password")
        data=self.s.account_settings(self.t);self.assertIn("failed_sign_in",{x["event"] for x in data["login_activity"]})
        self.assertEqual(self.s.signout_sessions(self.t,"others")["signed_out"],1);self.error(401,self.s.me,t2)
        self.assertTrue(self.s.me(self.t))
        t3,_=self.s.login("member",PW)
        self.assertTrue(self.s.signout_sessions(self.t,"all")["current_signed_out"])
        self.error(401,self.s.me,self.t);self.error(401,self.s.me,t3)
    def test_membership_dates_status_history_and_limits(self):
        data=self.s.account_settings(self.t)["membership"];self.assertEqual(data["plan"],"starter");self.assertTrue(data["simulated"]);self.assertEqual(data["entitlements"]["max_devices"],4)
        for i in range(3):self.s.login("member",PW,device_label="Browser "+str(i))
        self.error(409,self.s.login,"member",PW,code="device_limit")
        changed=self.s.change_membership(self.t,"premium","annual")["membership"];self.assertEqual(changed["entitlements"]["max_quality"],1080);self.assertEqual(changed["renewal_at"],advance_period(self.tick,"annual"))
        extra,_=self.s.login("member",PW)
        self.error(409,self.s.change_membership,self.t,"starter","monthly",code="device_limit")
        self.s.signout_sessions(self.t,"others")
        changed=self.s.change_membership(self.t,"standard","monthly")["membership"];self.assertEqual(changed["entitlements"]["max_quality"],720)
        cancelled=self.s.cancel_membership(self.t)["membership"];self.assertTrue(cancelled["cancel_at_period_end"]);self.assertEqual(cancelled["status"],"active")
        self.tick=cancelled["renewal_at"]+1
        token,_=self.s.login("member",PW);expired=self.s.account_settings(token)["membership"]
        self.assertEqual(expired["status"],"cancelled");self.assertEqual(expired["entitlements"]["plan"],"starter")
        renewed=self.s.renew_membership(token)["membership"];self.assertEqual(renewed["status"],"active");self.assertFalse(renewed["cancel_at_period_end"])
        self.assertIn("renewed_demo_membership",{x["event"] for x in renewed["history"]})
        dt=int(datetime.datetime(2024,1,31,tzinfo=datetime.timezone.utc).timestamp())
        self.assertEqual(datetime.datetime.fromtimestamp(advance_period(dt,"monthly"),datetime.timezone.utc).day,29)
        # No payment token or provider appears in the data model.
        self.assertNotIn("card",json.dumps(renewed).lower())
    def test_pin_and_bypass_guards(self):
        adult=self.me["active_profile"];data=self.s.create_profile(self.t,"Kids","cyan",True);kid=data["profiles"][-1]["id"]
        self.error(422,self.s.set_parental_pin,self.t,PW,"123")
        self.s.set_parental_pin(self.t,PW,"123456")
        with self.s.connect() as c:
            p=c.execute("SELECT pin_salt,pin_hash FROM ag_account_details WHERE account_id=?",(self.uid,)).fetchone()
            self.assertEqual(len(p["pin_salt"]),24);self.assertNotEqual(p["pin_hash"],b"123456")
        self.s.select_profile(self.t,kid)
        self.error(403,self.s.select_profile,self.t,adult,code="parental_pin_required")
        self.error(403,self.s.account_settings,self.t,code="parental_pin_required")
        self.error(403,self.s.update_profile,self.t,kid,"Kids","red",False)
        self.error(403,self.s.create_profile,self.t,"Bypass","blue",False)
        self.error(403,self.s.delete_profile,self.t,kid)
        for _ in range(5):self.error(403,self.s.select_profile,self.t,adult,"654321",code="parental_pin_invalid")
        self.error(429,self.s.select_profile,self.t,adult,"123456",code="parental_pin_throttle")
        self.tick+=901
        response=self.s.select_profile(self.t,adult,"123456");self.assertEqual(response["active_profile"],adult)
        self.s.set_parental_pin(self.t,PW,None);self.s.select_profile(self.t,kid);self.s.select_profile(self.t,adult)
    def test_pin_cannot_orphan_adult_access(self):
        adult=self.me["active_profile"];self.s.create_profile(self.t,"Kids","cyan",True)
        self.s.set_parental_pin(self.t,PW,"123456")
        self.error(409,self.s.delete_profile,self.t,adult,code="last_adult")
        self.error(409,self.s.update_profile,self.t,adult,"Adult","red",True,code="last_adult")
        self.s.create_admin("pinadmin","admin-password-test!")
        admin,_=self.s.login("pinadmin","admin-password-test!")
        self.error(409,self.s.admin_delete_profile,admin,self.uid,adult,code="last_adult")
        self.error(409,self.s.admin_update_profile,admin,self.uid,adult,"Adult","red",True,code="last_adult")
        self.s.set_parental_pin(self.t,PW,None);self.s.update_profile(self.t,adult,"Kids2","red",True)
        self.error(409,self.s.set_parental_pin,self.t,PW,"123456",code="last_adult")
    def test_export_contains_owned_data_only_and_delete_cascade(self):
        other,om=self.s.signup("another",PW)
        self.s.update_account(self.t,self.settings())
        self.s.set_parental_pin(self.t,PW,"123456")
        with self.s.tx() as c:
            ctx=self.s.require_active_profile(c,self.t,self.me["active_profile"])
            self.s.watchlist_set(c,ctx,"owned-title",True);self.s.rating_set(c,ctx,"owned-title",5);self.s.progress_set(c,ctx,"owned-title",2001,False,10000)
            c.execute("CREATE TABLE catalog_search_history(profile_id INTEGER REFERENCES ag_profiles(id) ON DELETE CASCADE,query TEXT,created INTEGER)")
            c.execute("INSERT INTO catalog_search_history VALUES(?,?,?)",(self.me["active_profile"],"owned-query",self.tick))
            c.execute("INSERT INTO catalog_search_history VALUES(?,?,?)",(om["active_profile"],"private-other",self.tick))
        export=self.s.export_account(self.t);encoded=json.dumps(export)
        self.assertIn("owned-title",encoded);self.assertIn("owned-query",encoded);self.assertNotIn("private-other",encoded)
        for secret in (PW,self.t,self.me["recovery_code"],"pin_hash","password_hash","csrf_token"):self.assertNotIn(secret,encoded)
        self.error(422,self.s.delete_account,self.t,PW,"yes");self.error(401,self.s.delete_account,self.t,"wrong-long-password","DELETE MY ACCOUNT")
        self.assertTrue(self.s.delete_account(self.t,PW,"DELETE MY ACCOUNT")["ok"]);self.error(401,self.s.me,self.t)
        with self.s.connect() as c:
            for table in ("ag_accounts","ag_account_details","ag_devices","ag_login_activity","ag_memberships","ag_membership_history","ag_profiles"):
                key="id" if table=="ag_accounts" else "account_id"
                self.assertEqual(c.execute(f"SELECT COUNT(*) FROM {table} WHERE {key}=?",(self.uid,)).fetchone()[0],0,table)
            self.assertEqual(c.execute("SELECT COUNT(*) FROM catalog_search_history WHERE query='owned-query'").fetchone()[0],0)
            self.assertEqual(c.execute("PRAGMA foreign_key_check").fetchall(),[])
        self.assertTrue(self.s.me(other))
    def test_discovery_preferences_and_admin_memberships(self):
        p=self.me["active_profile"]
        result=self.s.discovery_settings(self.t,p,"ja",True,False)
        self.assertEqual(result["profiles"][0]["ui_language"],"ja");self.assertTrue(result["profiles"][0]["tv_mode"]);self.assertFalse(result["profiles"][0]["hover_preview"])
        data=self.s.create_profile(self.t,"Other","red");other=data["profiles"][-1]["id"]
        self.error(409,self.s.discovery_settings,self.t,other,"te",False,True)
        self.s.select_profile(self.t,other);self.assertEqual(self.s.me(self.t)["profiles"][-1]["ui_language"],"en")
        self.error(422,self.s.discovery_settings,self.t,other,"xx",False,True)
        self.error(403,self.s.admin_memberships,self.t)
        self.s.create_admin("admin2","admin-password-only!");admin,adm=self.s.login("admin2","admin-password-only!")
        self.assertEqual(len(self.s.admin_memberships(admin)["memberships"]),1)
        self.error(403,self.s.admin_membership_change,admin,adm["account_id"],"premium","monthly")
        self.s.admin_membership_change(admin,self.uid,"premium","annual");self.assertEqual(self.s.account_settings(self.t)["membership"]["plan"],"premium")
        self.s.admin_membership_cancel(admin,self.uid);self.assertTrue(self.s.account_settings(self.t)["membership"]["cancel_at_period_end"])
    def test_clear_history_removes_only_owned_viewing_telemetry(self):
        other,om=self.s.signup("someone",PW)
        p=self.me["active_profile"];q=om["active_profile"]
        with self.s.tx() as c:
            c.execute("CREATE TABLE catalog_events(id INTEGER PRIMARY KEY,profile_id INTEGER REFERENCES ag_profiles(id) ON DELETE CASCADE,title_id TEXT,event TEXT,created INTEGER,metric_ms INTEGER,search_label TEXT)")
            c.execute("INSERT INTO catalog_events(profile_id,title_id,event,created) VALUES(?,?,?,?)",(p,"my-film","play",self.tick))
            c.execute("INSERT INTO catalog_events(profile_id,title_id,event,created) VALUES(?,?,?,?)",(p,None,"search",self.tick))
            c.execute("INSERT INTO catalog_events(profile_id,title_id,event,created) VALUES(?,?,?,?)",(q,"other-film","play",self.tick))
        export=self.s.export_account(self.t)
        self.assertIn("my-film",json.dumps(export));self.assertNotIn("other-film",json.dumps(export))
        self.s.clear_history(self.t,p)
        with self.s.connect() as c:
            self.assertEqual(c.execute("SELECT event FROM catalog_events WHERE profile_id=?",(p,)).fetchone()[0],"search")
            self.assertEqual(c.execute("SELECT title_id FROM catalog_events WHERE profile_id=?",(q,)).fetchone()[0],"other-film")
    def test_guest_admin_and_migration(self):
        guest,_=self.s.guest();self.error(403,self.s.account_settings,guest);self.error(403,self.s.change_membership,guest,"premium","annual")
        self.s.create_admin("localadmin","local-admin-password!");admin,_=self.s.login("localadmin","local-admin-password!")
        self.error(403,self.s.delete_account,admin,"local-admin-password!","DELETE MY ACCOUNT")
        path=Path(self.tmp.name)/"legacy.sqlite";base=AccountStore(path,clock=lambda:self.tick);t,me=base.signup("legacy",PW)
        advanced=AdvancedAccountStore(path,clock=lambda:self.tick)
        self.assertEqual(advanced.me(t)["account_id"],me["account_id"]);bundle=advanced.account_settings(t);self.assertEqual(bundle["membership"]["plan"],"starter")
        self.assertEqual(bundle["devices"][0]["label"],"Migrated browser session")
        with advanced.connect() as c:self.assertEqual(c.execute("PRAGMA integrity_check").fetchone()[0],"ok")
if __name__=="__main__":unittest.main()
