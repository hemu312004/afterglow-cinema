"""Actual HTTP adaptive-media authorization and quality tests."""
from __future__ import annotations
import tempfile,threading,unittest
from pathlib import Path
from master_server import Store,Server
from test_master_http import Client
class StreamingHTTP(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.s=Store(Path(self.tmp.name)/'test.sqlite')
        self.server=Server(('127.0.0.1',0),self.s);self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start();self.base=f'http://127.0.0.1:{self.server.server_address[1]}'
    def tearDown(self):self.server.shutdown();self.server.server_close();self.tmp.cleanup()
    def test_01_stream_signed_grant_range_segments_and_profile_binding(self):
        c=Client(self.base);c.req('/api/stream/mile-79',status=401)
        me=c.req('/api/guest',{},status=201)
        data=c.req('/api/stream/mile-79');self.assertEqual([240,360],[x['height'] for x in data['variants']])
        self.assertFalse(data['offlineSample'])
        base='/assets/streams/'
        master=data['master'];b,h=c.req(base+master,raw=True)
        self.assertIn(b'#EXT-X-STREAM-INF',b);self.assertIn(b'grant=',b)
        line=next(l for l in b.decode().splitlines() if l and not l.startswith('#'))
        variant='mile-79/'+line;body,h=c.req(base+variant,raw=True);self.assertIn(b'#EXTINF',body)
        seg=next(l for l in body.decode().splitlines() if l and not l.startswith('#'))
        segment='mile-79/'+line.split('/')[0]+'/'+seg;b,h=c.req(base+segment,raw=True)
        self.assertGreater(len(b),1024);self.assertEqual(h['Content-Type'],'video/mp2t')
        clip=data['variants'][0]['mp4'];b,h=c.req(base+clip,status=206,raw=True,headers={'Range':'bytes=0-511'});self.assertEqual(len(b),512)
        c.req(base+clip.split('?')[0],status=403);c.req(base+clip[:-1]+'x',status=403)
        c.req('/api/profiles/select',{'profile_id':me['profiles'][1]['id']})
        c.req(base+clip,status=403)
        c.req('/api/logout',{});c.req(base+clip,status=401)
    def test_02_membership_account_privacy_real_routes(self):
        c=Client(self.base);me=c.req('/api/signup',{'username':'localsecure','password':'Testing!Secret2026#','device_label':'Test desktop'},status=201)
        settings=c.req('/api/account');self.assertTrue(settings['membership']['simulated'])
        c.req('/api/membership/change',{'plan':'standard','cycle':'annual'})
        data=c.req('/api/stream/mile-79');self.assertTrue(data['offlineSample'])
        c.req('/api/discovery/settings',{'profile_id':me['active_profile'],'ui_language':'te','tv_mode':True,'hover_preview':False})
        p=c.req('/api/me')['profiles'][0];self.assertEqual(p['ui_language'],'te')
        c.req('/api/account/delete',{'current_password':'Testing!Secret2026#','confirmation':'DELETE MY ACCOUNT'})
        c.req('/api/me',status=401)
if __name__=='__main__':unittest.main()
