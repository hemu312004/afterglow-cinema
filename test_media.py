"""Decode each original silent bundled clip using FFmpeg and validate metadata."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parent
@unittest.skipUnless(shutil.which("ffprobe") and shutil.which("ffmpeg"),"FFmpeg/FFprobe required for independent media decoding")
class Media(unittest.TestCase):
    def test_all_twenty_four_original_clips_are_video_only_decodable(self):
        catalog=json.loads((ROOT/"catalog.json").read_text())
        self.assertEqual(len(catalog),24)
        for t in catalog:
            with self.subTest(t=t["id"]):
                clip=ROOT/"web"/"assets"/t["clip"]
                self.assertTrue((ROOT/"web"/"assets"/t["poster"]).is_file())
                self.assertTrue((ROOT/"web"/"assets"/t["backdrop"]).is_file())
                info=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration:stream=codec_type,codec_name,width,height,nb_frames","-of","json",str(clip)]))
                streams=info["streams"]
                self.assertEqual(len(streams),1)
                self.assertEqual(streams[0]["codec_type"],"video")
                self.assertEqual(streams[0]["codec_name"],"h264")
                self.assertEqual((streams[0]["width"],streams[0]["height"]),(854,480) if t["media_kind"]=="Silent photographic motion preview" else (640,360))
                self.assertEqual(float(info["format"]["duration"]),8.0)
                self.assertEqual(int(streams[0]["nb_frames"]),192 if t["media_kind"]=="Silent photographic motion preview" else 96)
                result=subprocess.run(["ffmpeg","-v","error","-i",str(clip),"-map","0:v:0","-f","null","-"],capture_output=True)
                self.assertEqual(result.returncode,0,result.stderr.decode())
                self.assertEqual(result.stderr,b"")
if __name__=="__main__":unittest.main()
