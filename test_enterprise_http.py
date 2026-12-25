"""Real local administration checks for health metrics and authorized media ingestion."""
from __future__ import annotations
import base64, tempfile, threading, time, unittest
from pathlib import Path
from master_server import Store,Server,ROOT
from test_master_http import Client
class EnterpriseHTTP(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.s=Store(Path(self.tmp.name)/'test.sqlite')
        self.s.create_admin('studio_ops','StrongTestAdmin!2026#')
        self.server=Server(('127.0.0.1',0),self.s);self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start();self.base=f'http://127.0.0.1:{self.server.server_address[1]}'
    def tearDown(self):
        if self.server._ingest and self.server._ingest._thread:self.server._ingest._thread.join(timeout=40)
        self.server.shutdown();self.server.server_close();self.tmp.cleanup()
    def test_admin_metrics_and_version(self):
        c=Client(self.base);self.assertTrue(c.req('/api/v1/health')['ok'])
        c.req('/api/guest',{},status=201);c.req('/api/admin/system',status=403)
        a=Client(self.base);a.req('/api/login',{'username':'studio_ops','password':'StrongTestAdmin!2026#'})
        data=a.req('/api/admin/system');self.assertTrue(data['database_ok']);self.assertTrue(data['stream_bytes']>0);self.assertTrue(any(x['group']=='/api/health' for x in data['requests_by_group']))
    def test_ingest_authorized_admin_jobs_and_publication_boundary(self):
        c=Client(self.base);c.req('/api/guest',{},status=201)
        c.req('/api/admin/ingest/status',status=403)
        payload={'filename':'sample.mp4','slug':'qa-authorized-preview','content_base64':base64.b64encode((ROOT/'web/assets/clips/mile-79.mp4').read_bytes()).decode(),'rights_confirmed':True}
        c.req('/api/admin/ingest/submit',payload,status=403)
        a=Client(self.base);a.req('/api/login',{'username':'studio_ops','password':'StrongTestAdmin!2026#'})
        a.req('/api/admin/ingest/submit',{**payload,'rights_confirmed':False},status=422)
        job=a.req('/api/admin/ingest/submit',payload,status=201)['job_id']
        a.req('/api/admin/ingest/start',{},status=202)
        for _ in range(150):
            status=a.req('/api/admin/ingest/status')
            row=next(x for x in status['jobs'] if x['id']==job)
            if row['state'] in {'ready','failed'}:break
            time.sleep(.1)
        self.assertEqual(row['state'],'ready',row)
        self.assertNotIn('qa-authorized-preview',[t['id'] for t in a.req('/api/catalog')['titles']])
        a.req('/api/admin/ingest/retry',{'job_id':job},status=422)
if __name__=='__main__':unittest.main()
