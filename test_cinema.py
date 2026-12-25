"""Real HTTP/SQLite tests for fictional catalog, isolated demo sessions and video serving."""
from __future__ import annotations
import http.client
import json
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path
from cinema import Store, DEMO_USER, DEMO_PASSWORD, SESSION_TTL
from server import Server
class Clock:
    now=1800000000
    def __call__(self):return self.now
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.db=Path(self.tmp.name)/"test.sqlite";self.clock=Clock();self.store=Store(self.db,self.clock)
        self.server=Server(("127.0.0.1",0),self.store);self.port=self.server.server_address[1]
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start();self.addCleanup(self.close)
    def close(self):
        self.server.shutdown();self.server.server_close();self.thread.join(3)
    def request(self,method,path,body=None,cookie=None,headers=None):
        h=dict(headers or {})
        if cookie:h["Cookie"]=cookie
        if isinstance(body,dict):body=json.dumps(body).encode();h.setdefault("Content-Type","application/json")
        conn=http.client.HTTPConnection("127.0.0.1",self.port,timeout=5)
        try:
            conn.request(method,path,body=body,headers=h);r=conn.getresponse();raw=r.read()
            if r.headers.get_content_type()=="application/json" and raw:raw=json.loads(raw)
            return r.status,raw,r.headers
        finally:conn.close()
    def login(self):
        status,res,h=self.request("POST","/api/login",{"username":DEMO_USER,"password":DEMO_PASSWORD})
        self.assertEqual(status,200)
        cookie=h["Set-Cookie"]
        self.assertIn("HttpOnly",cookie);self.assertIn("SameSite=Strict",cookie)
        self.assertNotIn(DEMO_PASSWORD,cookie)
        return cookie.split(";",1)[0],res
    def test_create_fifth_profile_and_isolation(self):
        c,p=self.login();other,other_state=self.login()
        self.assertEqual(p["max_profiles"],5)
        self.assertEqual(self.request("POST","/api/profiles/create",{"name":"real@example.com","color":"blue"},c)[0],422)
        self.assertEqual(self.request("POST","/api/profiles/create",{"name":"Alex","color":"blue"},c)[0],409)
        code,created,_=self.request("POST","/api/profiles/create",{"name":"Nova","color":"violet"},c)
        self.assertEqual(code,201);self.assertEqual(len(created["profiles"]),5)
        self.assertEqual(created["active_profile"],p["active_profile"])
        pid=created["profiles"][-1]["id"]
        self.assertEqual(self.request("POST","/api/profiles/create",{"name":"Sky","color":"red"},c)[0],409)
        self.assertEqual(self.request("POST","/api/profiles/select",{"profile_id":pid},other)[0],404)
        self.assertEqual(len(self.request("GET","/api/me",cookie=other)[1]["profiles"]),4)
        self.assertEqual(self.request("POST","/api/profiles/select",{"profile_id":pid},c)[0],200)
        self.assertEqual(self.request("GET","/api/library",cookie=c)[1]["watchlist"],[])
    def test_root_assets_and_auth_required(self):
        code,data,h=self.request("GET","/");self.assertEqual(code,200);self.assertIn(b"NETFLIX CLONE",data)
        self.assertIn("media-src 'self'",h["Content-Security-Policy"])
        self.assertEqual(self.request("GET","/app.js")[0],200);self.assertEqual(self.request("GET","/style.css")[0],200)
        self.assertEqual(self.request("GET","/cinema.py")[0],404)
        self.assertEqual(self.request("GET","/api/catalog")[0],401)
        self.assertEqual(self.request("GET","/assets/clips/mile-79.mp4")[0],401)
    def test_hashed_demo_login_and_wrong_password(self):
        self.assertEqual(self.request("POST","/api/login",{"username":"viewer","password":"wrong"})[0],401)
        c,p=self.login();self.assertEqual(p["username"],DEMO_USER);self.assertEqual(len(p["profiles"]),4);self.assertEqual(self.request("GET","/api/me",cookie=c)[0],200)
        with sqlite3.connect(self.db) as conn:
            salt,digest=conn.execute("SELECT salt,password_hash FROM credentials").fetchone()
            sid=conn.execute("SELECT id FROM sessions").fetchone()[0]
        self.assertEqual(len(salt),24);self.assertEqual(len(digest),32);self.assertNotEqual(digest,DEMO_PASSWORD.encode())
        self.assertNotIn(sid,c);self.assertNotIn(c.split("=",1)[1],sid)
    def test_catalog_search_and_genre_and_all_original_assets(self):
        c,_=self.login();code,res,_=self.request("GET","/api/catalog",cookie=c);self.assertEqual(code,200)
        self.assertEqual(len(res["titles"]),12);self.assertEqual(len(set(t["id"] for t in res["titles"])),12)
        self.assertEqual(len([t for t in res["titles"] if t["featured"]]),1)
        for t in res["titles"]:
            self.assertEqual(t["duration"],8)
            self.assertEqual(self.request("GET","/assets/"+t["poster"],cookie=c)[0],200)
            self.assertEqual(self.request("HEAD","/assets/"+t["clip"],cookie=c)[0],200)
        filtered=self.request("GET","/api/catalog?genre=Sci-Fi",cookie=c)[1]["titles"]
        self.assertTrue(filtered);self.assertTrue(all(t["genre"]=="Sci-Fi" for t in filtered))
        query=self.request("GET","/api/catalog?q=lighthouse",cookie=c)[1]["titles"];self.assertEqual([t["id"] for t in query],["glass-tides"])
        self.assertEqual(self.request("GET","/api/catalog?q=notfound",cookie=c)[1]["titles"],[])
        self.assertEqual(self.request("GET","/api/catalog?genre=bogus",cookie=c)[0],400)
        self.assertEqual(self.request("GET","/api/catalog?q=x&q=y",cookie=c)[0],400)
    def test_real_title_references_are_metadata_only(self):
        c,_=self.login()
        code,data,_=self.request("GET","/api/references",cookie=c)
        self.assertEqual(code,200)
        self.assertEqual(data["region"],"Japan")
        self.assertEqual(data["week"],"2026-12-14 through 2026-12-20")
        self.assertEqual(len(data["titles"]),12)
        self.assertTrue(all(t["playable"] is False and "clip" not in t for t in data["titles"]))
        self.assertEqual(self.request("GET","/assets/clips/ref-movie-1.mp4",cookie=c)[0],404)
        self.assertEqual(self.request("GET","/api/titles/ref-movie-1",cookie=c)[0],404)
        self.assertEqual(self.request("GET","/api/references")[0],401)

    def test_watchlist_idempotent_and_profile_session_isolation(self):
        c,p=self.login();pid=p["active_profile"]
        body={"title_id":"mile-79","enabled":True,"profile_id":pid}
        self.assertEqual(self.request("POST","/api/watchlist",body,c)[0],200)
        self.assertEqual(self.request("POST","/api/watchlist",body,c)[0],200)
        self.assertEqual(len(self.request("GET","/api/library",cookie=c)[1]["watchlist"]),1)
        profile2=p["profiles"][1]["id"]
        self.assertEqual(self.request("POST","/api/profiles/select",{"profile_id":profile2},c)[0],200)
        self.assertEqual(self.request("GET","/api/library",cookie=c)[1]["watchlist"],[])
        self.assertEqual(self.request("POST","/api/watchlist",body,c)[0],409)
        c2,p2=self.login();self.assertNotEqual(p2["active_profile"],pid)
        self.assertEqual(self.request("POST","/api/profiles/select",{"profile_id":pid},c2)[0],404)
        self.assertEqual(self.request("GET","/api/library",cookie=c2)[1]["watchlist"],[])
        self.request("POST","/api/profiles/select",{"profile_id":pid},c)
        self.assertEqual(len(self.request("GET","/api/library",cookie=c)[1]["watchlist"]),1)
        self.request("POST","/api/watchlist",{**body,"enabled":False},c)
        self.assertEqual(self.request("GET","/api/library",cookie=c)[1]["watchlist"],[])
    def test_fictional_profile_editor_scoped_and_rec_genre_affinity(self):
        c,p=self.login();pid=p["active_profile"]
        empty=self.request("GET","/api/recommendations",cookie=c)[1]
        self.assertFalse(empty["personalized"])
        self.assertEqual(self.request("POST","/api/profiles/update",{"profile_id":pid,"name":"real@example.com","color":"blue"},c)[0],422)
        self.assertEqual(self.request("POST","/api/profiles/update",{"profile_id":pid,"name":"Riley","color":"blue"},c)[0],409)
        status,data,_=self.request("POST","/api/profiles/update",{"profile_id":pid,"name":"Sky","color":"red"},c)
        self.assertEqual(status,200)
        self.assertEqual(next(x for x in data["profiles"] if x["id"]==pid)["name"],"Sky")
        self.assertEqual(next(x for x in data["profiles"] if x["id"]==pid)["color"],"red")
        c2,p2=self.login()
        self.assertEqual(self.request("POST","/api/profiles/update",{"profile_id":pid,"name":"Avery","color":"blue"},c2)[0],404)
        self.request("POST","/api/watchlist",{"title_id":"glass-tides","enabled":True,"profile_id":pid},c)
        rec=self.request("GET","/api/recommendations",cookie=c)[1]
        self.assertTrue(rec["personalized"])
        self.assertTrue(all(t["genre"]=="Drama" for t in rec["titles"]))
        self.assertEqual(rec["genres"],["Drama"])
        self.assertFalse(self.request("GET","/api/recommendations",cookie=c2)[1]["personalized"])
        self.request("POST","/api/profiles/select",{"profile_id":p["profiles"][1]["id"]},c)
        self.assertFalse(self.request("GET","/api/recommendations",cookie=c)[1]["personalized"])

    def test_progress_resume_completion_validation_and_storage(self):
        c,p=self.login();body={"title_id":"mile-79","position_ms":3400,"completed":False,"profile_id":p["active_profile"]}
        code,r,_=self.request("POST","/api/progress",body,c);self.assertEqual(code,200);self.assertEqual(r["progress"]["position_ms"],3400)
        self.assertEqual(self.request("GET","/api/library",cookie=c)[1]["continue"][0]["progress"]["position_ms"],3400)
        self.assertEqual(self.request("POST","/api/progress",{**body,"position_ms":9000},c)[0],422)
        self.assertEqual(self.request("POST","/api/progress",{**body,"completed":True},c)[0],422)
        self.assertEqual(self.request("POST","/api/progress",{**body,"position_ms":True},c)[0],422)
        reopened=Store(self.db,self.clock)
        self.assertEqual(reopened.library(c.split("=",1)[1])["continue"][0]["progress"]["position_ms"],3400)
        self.assertEqual(self.request("POST","/api/progress",{**body,"completed":True,"position_ms":8000},c)[0],200)
        data=self.request("GET","/api/library",cookie=c)[1];self.assertEqual(data["continue"],[]);self.assertEqual(len(data["completed"]),1)
        self.request("POST","/api/progress",{**body,"position_ms":0},c)
        self.assertEqual(self.request("GET","/api/library",cookie=c)[1]["completed"],[])
    def test_video_range_seek_and_full_matches_actual_asset(self):
        c,_=self.login();path="/assets/clips/mile-79.mp4"
        f=(Path(__file__).parent/"web"/"assets"/"clips"/"mile-79.mp4").read_bytes()
        code,raw,h=self.request("GET",path,cookie=c);self.assertEqual(code,200);self.assertEqual(raw,f);self.assertEqual(h["Accept-Ranges"],"bytes")
        code,raw,h=self.request("GET",path,cookie=c,headers={"Range":"bytes=0-255"});self.assertEqual(code,206);self.assertEqual(raw,f[:256]);self.assertEqual(h["Content-Range"],f"bytes 0-255/{len(f)}")
        code,raw,_=self.request("GET",path,cookie=c,headers={"Range":"bytes=-100"});self.assertEqual(code,206);self.assertEqual(raw,f[-100:])
        code,raw,h=self.request("GET",path,cookie=c,headers={"Range":"bytes=99999999-"});self.assertEqual(code,416);self.assertEqual(h["Content-Range"],f"bytes */{len(f)}")
        self.assertEqual(self.request("GET",path,cookie=c,headers={"Range":"bytes=0-5,8-9"})[0],416)
        code,raw,h=self.request("HEAD",path,cookie=c);self.assertEqual(code,200);self.assertEqual(raw,b"");self.assertEqual(int(h["Content-Length"]),len(f))
    def test_logout_expiry_and_cascade(self):
        c,p=self.login();body={"title_id":"mile-79","enabled":True,"profile_id":p["active_profile"]}
        self.request("POST","/api/watchlist",body,c)
        code,_,h=self.request("POST","/api/logout",{},c);self.assertEqual(code,200);self.assertIn("Max-Age=0",h["Set-Cookie"])
        self.assertEqual(self.request("GET","/api/me",cookie=c)[0],401)
        with sqlite3.connect(self.db) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM profiles").fetchone()[0],0)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM watchlist").fetchone()[0],0)
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0],"ok")
        c2,_=self.login();self.clock.now+=SESSION_TTL+1
        self.assertEqual(self.request("GET","/api/me",cookie=c2)[0],401)
    def test_origin_host_and_input_validation(self):
        c,p=self.login()
        self.assertEqual(self.request("GET","/api/me",cookie=c,headers={"Host":"example.invalid"})[0],403)
        self.assertEqual(self.request("POST","/api/logout",{},c,{"Origin":"https://example.invalid"})[0],403)
        self.assertEqual(self.request("POST","/api/watchlist",{"title_id":"not-real","enabled":True,"profile_id":p["active_profile"]},c)[0],404)
        self.assertEqual(self.request("POST","/api/watchlist",{"title_id":"mile-79","enabled":"true","profile_id":p["active_profile"]},c)[0],422)
        self.assertEqual(self.request("POST","/api/login",b'{"username":"viewer","username":"x","password":"afterglow-demo"}',headers={"Content-Type":"application/json"})[0],400)
        self.assertEqual(self.request("GET","/assets/posters/../../server.py",cookie=c)[0],404)
        self.assertEqual(self.request("POST","/api/logout",b"x"*8193,c,{"Content-Type":"application/json"})[0],413)
if __name__=="__main__":unittest.main()
