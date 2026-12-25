"""Real advanced master HTTP and actual frontend script using its authenticated API."""
import json, tempfile, threading, unittest, subprocess, shutil
from pathlib import Path
import master_server as m
from test_master_http import Client
class DiscoveryPatchHTTP(unittest.TestCase):
    def test_live_discovery_and_ui(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=m.Store(Path(tmp)/'discovery.sqlite')
            server=m.Server(('127.0.0.1',0),store)
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            base=f'http://127.0.0.1:{server.server_address[1]}'
            try:
                c=Client(base)
                html,_=c.req('/',raw=True);self.assertIn(b'/discovery.js',html);self.assertIn(b'NETFLIX CLONE',html);self.assertNotIn(b'filterDuration',html)
                js,_=c.req('/discovery.js',raw=True);self.assertIn(b'AfterglowDiscovery',js)
                css,_=c.req('/discovery.css',raw=True);self.assertIn(b'hover-preview',css)
                me=c.req('/api/guest',{},status=201);pid=me['active_profile']
                d=c.req('/api/discover');self.assertIn('top10',d);self.assertIn('coming_soon',d);self.assertEqual(d['trending_today'],[])
                result=c.req('/api/search/suggest?q=Mile%2079');self.assertTrue(result['titles'])
                r=c.req('/api/catalog?year=2024&sort=title');self.assertTrue(r['titles']);self.assertTrue(all(t['year']==2024 for t in r['titles']))
                out=c.req('/api/discovery/settings',{'profile_id':pid,'ui_language':'ja','tv_mode':True,'hover_preview':False})
                profile=next(p for p in out['profiles'] if p['id']==pid);self.assertEqual(profile['ui_language'],'ja');self.assertTrue(profile['tv_mode']);self.assertFalse(profile['hover_preview'])
                history=c.req('/api/search/history',{'profile_id':pid,'query':'Mile 79'});self.assertIn('Mile 79',history['searches'])
                self.assertEqual(c.req('/api/search/history/clear',{'profile_id':pid})['searches'],[])
                c.req('/api/logout',{});c.req('/api/me',status=401)
                if shutil.which('node'):
                    run=subprocess.run(['node','verify_master_discovery.cjs',base],capture_output=True,text=True,timeout=60)
                    print(run.stdout);self.assertEqual(run.returncode,0,run.stderr)
            finally:
                server.shutdown();server.server_close();thread.join(timeout=4)
if __name__=='__main__':unittest.main()
