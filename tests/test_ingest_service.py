import base64,tempfile,time,unittest,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
from ingest_service import IngestService,MAX_ENCODED
class TestService(unittest.TestCase):
 def test_admin_upload_process_status_retry(self):
  with tempfile.TemporaryDirectory() as t:
   s=IngestService(Path(t)/'private')
   original=(root/'media-streams/dust-observatory/240p/clip.mp4').read_bytes()
   payload={'filename':'sample.mp4','slug':'owned-sample','content_base64':base64.b64encode(original).decode(),'rights_confirmed':True}
   for call in [lambda:s.submit_upload(payload),lambda:s.status(),lambda:s.process_next(),lambda:s.start_next(),lambda:s.retry(1)]:
    with self.assertRaises(PermissionError):call()
   for bad in [{**payload,'rights_confirmed':False},{**payload,'filename':'../sample.mp4'},{**payload,'content_base64':'x'*(MAX_ENCODED+1)},{**payload,'content_base64':'@@@'},{**payload,'url':'https://example.com'}]:
    with self.assertRaises(ValueError):s.submit_upload(bad,actor_is_admin=True)
   job=s.submit_upload(payload,actor_is_admin=True)['job_id']
   with self.assertRaises(ValueError):s.submit_upload({**payload,'slug':'duplicate'},actor_is_admin=True)
   malformed=base64.b64encode(b'\x00\x00\x00\x18ftyp'+b'not-a-real-video').decode()
   bad=s.submit_upload({**payload,'slug':'bad-sample','content_base64':malformed},actor_is_admin=True)['job_id']
   self.assertTrue(s.start_next(actor_is_admin=True)['accepted'])
   for _ in range(200):
    rows={x['id']:x for x in s.status(actor_is_admin=True)['jobs']}
    if rows[job]['state']=='ready':break
    time.sleep(.05)
   self.assertEqual(rows[job]['state'],'ready')
   self.assertEqual(s.process_next(actor_is_admin=True)['processed_job'],bad)
   rows={x['id']:x for x in s.status(actor_is_admin=True)['jobs']}
   self.assertEqual(rows[bad]['state'],'failed');self.assertTrue(rows[bad]['can_retry'])
   self.assertEqual(s.retry(bad,actor_is_admin=True)['state'],'queued')
   self.assertEqual(s.process_next(actor_is_admin=True)['processed_job'],bad)
   rows={x['id']:x for x in s.status(actor_is_admin=True)['jobs']}
   self.assertEqual(rows[bad]['attempts'],2)
   self.assertEqual(rows[bad]['state'],'failed')
   with self.assertRaises(ValueError):s.retry(job,actor_is_admin=True)
   self.assertTrue((s.workspace/'ready/owned-sample/master.m3u8').is_file())
   self.assertNotIn('retained',rows[job])
if __name__=='__main__':unittest.main()
