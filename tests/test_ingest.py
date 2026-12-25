import tempfile, unittest, shutil,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ingest_worker import submit,process_one,list_jobs
class Tests(unittest.TestCase):
 def test_local_ingestion(self):
  with tempfile.TemporaryDirectory() as t:
   root=Path(t);inbox=root/'inbox';inbox.mkdir();workspace=root/'work'
   src=Path(__file__).resolve().parents[1]/'media-streams/dust-observatory/240p/clip.mp4'
   shutil.copyfile(src,inbox/'sample.mp4');(inbox/'bad.mp4').write_bytes(b'not a video')
   with self.assertRaises(ValueError):submit(workspace,inbox,'sample.mp4','test-one',False)
   with self.assertRaises(ValueError):submit(workspace,inbox,'../sample.mp4','test-one',True)
   job=submit(workspace,inbox,'sample.mp4','test-one',True)
   with self.assertRaises(ValueError):submit(workspace,inbox,'sample.mp4','test-two',True)
   invalid=submit(workspace,inbox,'bad.mp4','test-bad',True)
   self.assertEqual(process_one(workspace),job);self.assertEqual(process_one(workspace),invalid)
   rows={r['id']:r for r in list_jobs(workspace)}
   self.assertEqual(rows[job]['state'],'ready');self.assertEqual(rows[invalid]['state'],'failed')
   out=workspace/'ready/test-one';self.assertTrue((out/'thumbnail.jpg').is_file());self.assertTrue((out/'master.m3u8').is_file())
   data=json.loads((out/'manifest.json').read_text());self.assertEqual(data['source_height'],240);self.assertEqual(len(data['variants']),1)
   self.assertFalse(list((workspace/'pending').iterdir()))
   self.assertIsNone(process_one(workspace))
if __name__=='__main__':unittest.main()
