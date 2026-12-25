"""Persistent account and profile tests, with temporary real SQLite databases."""
import concurrent.futures, json, sqlite3, tempfile, unittest
from pathlib import Path
from accounts import AccountStore,APIError,SESSION_TTL,GUEST_TTL,DEMO_USER,DEMO_PASSWORD,PBKDF2_ROUNDS

PASSWORD="demo-only-password!"
PASSWORD2="renewed-password!"
class Checks(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.db=Path(self.tmp.name)/"test.sqlite";self.tick=1700000000;self.store=AccountStore(self.db,clock=lambda:self.tick)
    def tearDown(self):self.tmp.cleanup()
    def expect(self,status,fn,*a,**kw):
        with self.assertRaises(APIError) as e:fn(*a,**kw)
        self.assertEqual(e.exception.status,status,str(e.exception))
    def account(self,name="filmlover"):
        return self.store.signup(name,PASSWORD)
    def ctx(self,c,token,pid):return self.store.require_active_profile(c,token,pid)
    def test_signup_hash_and_auth_csrf(self):
        token,me=self.account()
        self.assertEqual(me["role"],"viewer");self.assertFalse(me["guest"]);self.assertEqual(me["expires"],self.tick+SESSION_TTL)
        self.assertIn("recovery_code",me);self.assertEqual(len(me["recovery_code"]),43)
        self.assertEqual(self.store.me(token)["username"],"filmlover");self.assertNotIn("recovery_code",self.store.me(token))
        self.store.check_csrf(token,me["csrf_token"])
        self.expect(403,self.store.check_csrf,token,"0"*64)
        self.expect(401,self.store.me,"0"*64)
        self.expect(409,self.store.signup,"FILMLOVER",PASSWORD)
        self.expect(422,self.store.signup,"guest_abcd",PASSWORD)
        self.expect(422,self.store.signup,"name123","short")
        other,_=self.account("otheruser")
        with self.store.connect() as c:
            accounts=c.execute("SELECT salt,password_hash,rounds,recovery_hash FROM ag_accounts ORDER BY id").fetchall()
            self.assertEqual(len(accounts),2);self.assertEqual(accounts[0]["rounds"],PBKDF2_ROUNDS);self.assertNotEqual(accounts[0]["salt"],accounts[1]["salt"]);self.assertNotEqual(accounts[0]["password_hash"],accounts[1]["password_hash"])
            self.assertEqual(len(accounts[0]["password_hash"]),32);self.assertNotEqual(accounts[0]["recovery_hash"],me["recovery_code"])
            self.assertFalse(c.execute("SELECT 1 FROM ag_sessions WHERE session_id=?",(token,)).fetchone())
        self.assertNotIn(PASSWORD.encode(),self.db.read_bytes())
        self.expect(401,self.store.login,"filmlover","wrongpasswrong")
        # No shared default account on normal deployments.
        self.expect(401,self.store.login,DEMO_USER,DEMO_PASSWORD)
        fresh,logged=self.store.login("FILMLOVER",PASSWORD,old_token=token);self.assertNotEqual(fresh,token);self.expect(401,self.store.me,token)
        self.assertTrue(self.store.logout(fresh));self.expect(401,self.store.me,fresh);self.assertTrue(self.store.me(other))
    def test_profile_switch_edit_delete_and_ownership(self):
        a,me=self.account();main=me["active_profile"];b,other=self.account("otheruser")
        result=self.store.create_profile(a,"Family","blue",True);kids=result["profiles"][-1]["id"]
        self.assertTrue(result["profiles"][-1]["kids"]);self.store.select_profile(a,kids)
        with self.store.connect() as c:self.assertTrue(self.store.catalog_context(c,a)["kids"])
        self.expect(404,self.store.select_profile,b,kids)
        self.expect(404,self.store.update_profile,b,kids,"Other","red")
        self.expect(404,self.store.delete_profile,b,kids)
        self.expect(409,self.store.settings,a,main,True)
        self.expect(409,self.store.create_profile,a,"FAMILY","red")
        data=self.store.update_profile(a,kids,"聴覚","cyan",True)
        self.assertEqual(data["profiles"][-1]["name"],"聴覚")
        self.store.settings(a,kids,True,"ja","en",False)
        self.assertEqual(self.store.me(a)["profiles"][-1]["subtitles"],"ja")
        self.assertFalse(self.store.me(a)["profiles"][-1]["autoplay_next"])
        # Another session using the removed profile is automatically redirected.
        second,_=self.store.login("filmlover",PASSWORD);self.store.select_profile(second,kids)
        self.store.delete_profile(a,kids)
        self.assertEqual(self.store.me(a)["active_profile"],main);self.assertEqual(self.store.me(second)["active_profile"],main)
        self.expect(409,self.store.delete_profile,a,main)
        for i in range(4):self.store.create_profile(a,"Profile"+str(i),"green")
        self.expect(409,self.store.create_profile,a,"Overflow","red")
    def test_persistent_state_and_separate_profiles(self):
        a,m=self.account();pid=m["active_profile"]
        with self.store.tx() as c:
            ctx=self.ctx(c,a,pid)
            self.store.watchlist_set(c,ctx,"sample-movie",True)
            self.store.rating_set(c,ctx,"sample-movie",5)
            self.store.progress_set(c,ctx,"sample-movie",2500,False,10000)
            self.assertTrue(self.store.state(c,pid,"sample-movie")["liked"])
        self.store.create_profile(a,"Second","green");second=self.store.me(a)["profiles"][-1]["id"]
        self.store.select_profile(a,second)
        with self.store.tx() as c:
            self.expect(409,self.ctx,c,a,pid) 
    def test_state_reload_clear_delete(self):
        a,m=self.account();pid=m["active_profile"]
        with self.store.tx() as c:
            ctx=self.ctx(c,a,pid)
            self.store.watchlist_set(c,ctx,"sample-movie",True)
            self.store.rating_set(c,ctx,"sample-movie",4)
            self.store.progress_set(c,ctx,"sample-movie",2500,False,10000)
            self.expect(422,self.store.progress_set,c,ctx,"sample-movie",1000,True,10000)
            self.expect(422,self.store.rating_set,c,ctx,"sample-movie",True)
        self.store.logout(a);reopened=AccountStore(self.db,clock=lambda:self.tick);new,me=reopened.login("filmlover",PASSWORD)
        self.assertEqual(me["active_profile"],pid)
        with reopened.connect() as c:
            state=reopened.state(c,pid,"sample-movie");self.assertEqual(state["progress"]["position_ms"],2500);self.assertEqual(state["rating"],4);self.assertTrue(state["in_watchlist"]);self.assertFalse(state["liked"])
        data=reopened.create_profile(new,"Other","amber");second=data["profiles"][-1]["id"];reopened.select_profile(new,second)
        with reopened.connect() as c:self.assertEqual(reopened.state(c,second,"sample-movie"),{"in_watchlist":False,"rating":None,"liked":False,"progress":None})
        self.expect(409,reopened.clear_history,new,pid);reopened.select_profile(new,pid);reopened.clear_history(new,pid)
        with reopened.connect() as c:
            state=reopened.state(c,pid,"sample-movie");self.assertIsNone(state["progress"]);self.assertTrue(state["in_watchlist"]);self.assertEqual(state["rating"],4)
        reopened.delete_profile(new,pid)
        with reopened.connect() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM ag_watchlist WHERE profile_id=?",(pid,)).fetchone()[0],0)
            self.assertEqual(c.execute("SELECT count(*) FROM ag_ratings WHERE profile_id=?",(pid,)).fetchone()[0],0)
    def test_recovery_single_use_and_password_rotation(self):
        a,me=self.account();recovery=me["recovery_code"]
        code=self.store.recover("FILMLOVER",recovery,PASSWORD2)["recovery_code"]
        self.assertNotEqual(code,recovery);self.expect(401,self.store.me,a);self.expect(401,self.store.recover,"filmlover",recovery,PASSWORD)
        self.expect(401,self.store.login,"filmlover",PASSWORD)
        a,_=self.store.login("filmlover",PASSWORD2);self.expect(401,self.store.rotate_recovery,a,PASSWORD)
        replacement=self.store.rotate_recovery(a,PASSWORD2)["recovery_code"];self.assertNotEqual(code,replacement)
        self.expect(401,self.store.recover,"filmlover",code,PASSWORD)
        other,_=self.store.login("filmlover",PASSWORD2)
        new,me=self.store.change_password(a,PASSWORD2,PASSWORD)
        self.assertNotEqual(new,a);self.expect(401,self.store.me,a);self.expect(401,self.store.me,other)
        self.assertIn("recovery_code",me);self.expect(401,self.store.recover,"filmlover",replacement,PASSWORD)
        self.assertEqual(self.store.me(new)["username"],"filmlover")
    def test_guest_isolation_ttl_cleanup_and_demo_optin(self):
        a,m=self.store.guest();b,n=self.store.guest()
        self.assertEqual(m["username"],"Guest");self.assertTrue(m["demo"]);self.assertEqual(m["expires"],self.tick+GUEST_TTL)
        self.assertNotEqual(m["account_id"],n["account_id"]);self.expect(404,self.store.select_profile,a,n["active_profile"])
        self.expect(422,self.store.create_profile,a,"Private Name","red")
        self.expect(403,self.store.rotate_recovery,a,PASSWORD)
        self.assertTrue(self.store.logout(a));self.expect(401,self.store.me,a);self.assertTrue(self.store.me(b))
        self.tick+=GUEST_TTL+1;self.expect(401,self.store.me,b)
        self.store.guest()
        with self.store.connect() as c:self.assertEqual(c.execute("SELECT count(*) FROM ag_accounts WHERE guest=1").fetchone()[0],1)
        opt=AccountStore(self.db,clock=lambda:self.tick,allow_demo_login=True)
        _,m=opt.login(DEMO_USER,DEMO_PASSWORD);self.assertTrue(m["guest"])
    def test_admin_role_user_management(self):
        user,me=self.account();aid=me["account_id"];pid=me["active_profile"]
        self.expect(403,self.store.admin_users,user);self.expect(403,self.store.admin_status,user,aid,True)
        self.store.create_admin("siteadmin","unique-admin-password")
        admin,adm=self.store.login("siteadmin","unique-admin-password");self.assertEqual(adm["role"],"admin")
        result=self.store.admin_users(admin)
        entries=result["users"]; self.assertEqual(len(entries),2)
        self.assertFalse(any(k in json.dumps(entries) for k in ["password_hash","csrf_token","recovery_hash","session_id","salt"]))
        self.expect(403,self.store.admin_status,admin,adm["account_id"],True)
        self.store.admin_status(admin,aid,True);self.expect(401,self.store.me,user);self.expect(401,self.store.login,"filmlover",PASSWORD)
        self.store.admin_status(admin,aid,False);user,_=self.store.login("filmlover",PASSWORD)
        self.store.admin_update_profile(admin,aid,pid,"Family","green",True)
        self.assertEqual(self.store.me(user)["profiles"][0]["name"],"Family")
        self.expect(409,self.store.admin_delete_profile,admin,aid,pid)
        other=self.store.create_profile(user,"Second","red")["profiles"][-1]["id"]
        self.store.admin_delete_profile(admin,aid,pid);self.assertEqual(self.store.me(user)["active_profile"],other)
        self.store.admin_revoke(admin,aid);self.expect(401,self.store.me,user)
    def test_concurrent_profile_limit(self):
        a,m=self.account()
        for i in range(3):self.store.create_profile(a,"Number"+str(i),"red")
        def create(i):
            try:self.store.create_profile(a,"Final"+str(i),"green");return 201
            except APIError as e:return e.status
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:out=list(ex.map(create,range(2)))
        self.assertEqual(sorted(out),[201,409]);self.assertEqual(len(self.store.me(a)["profiles"]),5)
    def test_safe_migration_and_foreign_keys(self):
        a,me=self.account()
        with sqlite3.connect(self.db) as c:
            c.execute("CREATE TABLE IF NOT EXISTS credentials(username TEXT)")
            c.execute("INSERT INTO credentials VALUES('legacy-bogus')")
            # Simulate version 1 prior to disabled column, preserve all data.
            c.execute("DELETE FROM ag_account_migrations WHERE version=2")
            c.execute("ALTER TABLE ag_accounts DROP COLUMN disabled")
        upgraded=AccountStore(self.db,clock=lambda:self.tick)
        self.assertEqual(upgraded.me(a)["username"],"filmlover")
        with upgraded.connect() as c:
            self.assertEqual(c.execute("SELECT username FROM credentials").fetchone()[0],"legacy-bogus")
            self.assertEqual(c.execute("SELECT MAX(version) FROM ag_account_migrations").fetchone()[0],2)
            self.assertEqual(c.execute("PRAGMA foreign_key_check").fetchall(),[])
            self.assertEqual(c.execute("PRAGMA integrity_check").fetchone()[0],"ok")
if __name__=="__main__":unittest.main()
