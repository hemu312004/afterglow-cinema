import json, unittest, subprocess, re, hashlib, concurrent.futures
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
MEDIA=ROOT/'media-streams'
def inspect(v):
    p=MEDIA/v['playlist']
    playlist=p.read_text()
    segments=re.findall(r'#EXTINF:([\d.]+),\s*([^\n]+)',playlist)
    assert len(segments)==v['segments'] and '#EXT-X-ENDLIST' in playlist
    assert abs(sum(float(d) for d,_ in segments)-v['duration'])<.15
    assert all((p.parent/n).is_file() for _,n in segments)
    assert round(sum((p.parent/n).stat().st_size for _,n in segments)*8/sum(float(d) for d,_ in segments))<=v['average_bandwidth']
    assert v['bandwidth']>=max((p.parent/n).stat().st_size*8/float(d) for d,n in segments)
    assert (MEDIA/v['mp4']).stat().st_size==v['mp4_bytes']
    for path in [MEDIA/v['mp4'],p]:
        x=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries','stream=codec_type,width,height','-of','json',str(path)]))
        streams=x['streams'];assert len(streams)==1 and streams[0]['codec_type']=='video'
        assert streams[0]['width']==v['width'] and streams[0]['height']==v['height']
    return 1
class MediaTest(unittest.TestCase):
    def test_every_variant(self):
        m=json.loads((MEDIA/'manifest.json').read_text());self.assertEqual(len(m),24)
        variants=[]
        for slug,t in m.items():
            master=(MEDIA/t['master']).read_text()
            self.assertEqual(master.count('#EXT-X-STREAM-INF'),len(t['variants']))
            self.assertEqual(t['variants'][-1]['height'],t['source_height'])
            self.assertTrue(all(v['height']<=t['source_height'] and v['width']<=t['source_width'] for v in t['variants']))
            self.assertEqual(sorted(v['height'] for v in t['variants']),[v['height'] for v in t['variants']])
            self.assertEqual(len(set(v['height'] for v in t['variants'])),len(t['variants']))
            self.assertEqual(sorted(v['bandwidth'] for v in t['variants']),[v['bandwidth'] for v in t['variants']])
            variants.extend(t['variants'])
        self.assertEqual(len(variants),60)
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            self.assertEqual(sum(pool.map(inspect,variants)),60)
if __name__=='__main__':unittest.main()
