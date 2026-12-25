"""Branded master web + real HTTP/facet interface regression tests (disposable DB)."""
import json,re,tempfile,threading,unittest,urllib.parse
from pathlib import Path
from html.parser import HTMLParser
import master_server as m
from test_master_http import Client
ROOT=Path(__file__).resolve().parent
DISCLAIMER="Unofficial independent portfolio demo. Not affiliated with Netflix."
class HTML(HTMLParser):
 def __init__(self,s):
  super().__init__();self.ids=[];self.feed(s)
 def handle_starttag(self,t,a):
  d=dict(a)
  if d.get("id"):self.ids.append(d["id"])
class MasterUI(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.tmp=tempfile.TemporaryDirectory();cls.store=m.Store(Path(cls.tmp.name)/"qa.sqlite")
  cls.store.create_admin("qa_studio","Synthetic-admin-2026!")
  cls.srv=m.Server(("127.0.0.1",0),cls.store);cls.worker=threading.Thread(target=cls.srv.serve_forever,daemon=True);cls.worker.start()
  cls.base="http://127.0.0.1:"+str(cls.srv.server_address[1])
 @classmethod
 def tearDownClass(cls):cls.srv.shutdown();cls.srv.server_close();cls.tmp.cleanup()
 def test_01_visible_brand_and_static_contract(self):
  for name in ("index","account","admin","404"):
   s=(ROOT/"web"/(name+".html")).read_text()
   self.assertIn("NETFLIX CLONE",s);self.assertIn(DISCLAIMER,s);self.assertNotRegex(s,r"(?i)afterglow cinema")
   h=HTML(s);self.assertEqual(len(h.ids),len(set(h.ids)),name)
  index=(ROOT/"web/index.html").read_text();self.assertNotIn("filterDuration",index)
  for field in ("Format","Genre","Year","Language","Recent","Recommended","Saved","Liked","Watched","Unwatched"):self.assertIn('id="filter'+field+'"',index)
  app=(ROOT/"web/app.js").read_text();self.assertIn("stream?.clearAll",app);self.assertIn("playRequest",app)
  a=Client(self.base);self.assertIn(b"NETFLIX CLONE",a.req("/",raw=True)[0]);self.assertIn(b"NETFLIX CLONE",a.req("/account.html",raw=True)[0]);a.req("/admin.html",status=401)
  a.req("/api/login",{"username":"qa_studio","password":"Synthetic-admin-2026!"});self.assertIn(b"NETFLIX CLONE",a.req("/admin.html",raw=True)[0])
 def test_02_facets_combined_and_reset_real_catalogue(self):
  a=Client(self.base);a.req("/api/guest",{},status=201)
  r=a.req("/api/catalog");self.assertEqual(len(r["titles"]),27);self.assertEqual(len([t for t in r["titles"] if t["kind"]!="series"]),24)
  self.assertEqual({v["value"] for v in r["facets"]["formats"]},{"film","series"})
  self.assertEqual(set(r["languages"]),{"en","ja","hi","te","es","ko","fr","de","pt"})
  t=next(t for t in r["titles"] if t["format_filter"]=="film" and t["localizations"])
  lang=next(iter(t["localizations"]))
  q=urllib.parse.urlencode({"format":t["format_filter"],"genre":t["genres"][0],"year":t["year"],"language":lang})
  rr=a.req("/api/catalog?"+q);self.assertTrue(any(x["id"]==t["id"] for x in rr["titles"]))
  for k in ("formats","genres","years","languages","activities"):
   self.assertTrue(all(x["count"]>0 for x in rr["facets"][k]))
  for x in rr["titles"]:
   self.assertEqual(x["format_filter"],t["format_filter"]);self.assertIn(t["genres"][0],x["genres"]);self.assertEqual(x["year"],t["year"]);self.assertIn(lang,x["localizations"])
  self.assertEqual(a.req("/api/catalog")["total"],27)
 def test_03_search_activity_and_interface_preferences(self):
  a=Client(self.base);me=a.req("/api/guest",{},status=201);pid=me["active_profile"];cat=a.req("/api/catalog")
  t=next(t for t in cat["titles"] if t["kind"]!="series" and t["localizations"])
  for term in [str(t["year"]),t["genre"],t["title"],next(iter(t["localizations"].values()))["title"]]:
   res=a.req("/api/search/suggest?q="+urllib.parse.quote(term));self.assertTrue(res["titles"],term)
  tid=t["id"];a.req("/api/watchlist",{"title_id":tid,"enabled":True,"profile_id":pid});a.req("/api/like",{"title_id":tid,"enabled":True,"profile_id":pid})
  selected=a.req("/api/catalog?saved=1&liked=1");self.assertEqual([x["id"] for x in selected["titles"]],[tid])
  self.assertTrue(any(x["value"]=="unwatched" for x in selected["facets"]["activities"]))
  a.req("/api/progress",{"title_id":tid,"position_ms":8000,"completed":True,"profile_id":pid})
  selected=a.req("/api/catalog?saved=1&liked=1&watched=1");self.assertEqual([x["id"] for x in selected["titles"]],[tid]);self.assertFalse(any(x["id"]==tid for x in a.req("/api/catalog?unwatched=1")["titles"]))
  for lang in ("es","ko","fr","de"):
   result=a.req("/api/discovery/settings",{"profile_id":pid,"ui_language":lang,"tv_mode":False,"hover_preview":True})
   self.assertEqual(next(p for p in result["profiles"] if p["id"]==pid)["ui_language"],lang)
if __name__=="__main__":unittest.main()
