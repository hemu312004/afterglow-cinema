"""Transcode only supplied owned original silent MP4s, never upscale or add audio."""
from pathlib import Path
import argparse,concurrent.futures,json,subprocess,math,re,hashlib
def run(*args):subprocess.run(args,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=120)
def probe(p):
    return json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries','stream=codec_type,width,height,bit_rate:format=duration','-of','json',str(p)],timeout=20))
def convert(src,out):
    p=probe(src); stream=next(s for s in p['streams'] if s['codec_type']=='video')
    assert not any(s['codec_type']=='audio' for s in p['streams']),f'{src} not silent'
    source_height=stream['height']; source_width=stream['width']; duration=float(p['format']['duration'])
    heights=[h for h in (240,360,480) if h<=source_height]
    if not heights:heights=[source_height]
    if heights[-1]!=source_height:heights.append(source_height)
    dest=out/src.stem;dest.mkdir(parents=True,exist_ok=True)
    variants=[]; previous_bw=0
    for h in heights:
        width=round(source_width*h/source_height/2)*2
        tier=dest/f'{h}p';tier.mkdir(exist_ok=True)
        mp4=tier/'clip.mp4';playlist=tier/'index.m3u8'
        scale=f'scale={width}:{h}:flags=lanczos'
        # Reencode all levels with aligned 2-second keyframes and no audio.
        quality=27 if h<=240 else 24 if h<=360 else 22
        run('ffmpeg','-hide_banner','-loglevel','error','-y','-threads','1','-i',str(src),'-vf',scale,'-an','-c:v','libx264','-preset','fast','-crf',str(quality),'-pix_fmt','yuv420p','-force_key_frames','expr:gte(t,n_forced*2)','-sc_threshold','0','-movflags','+faststart','-threads','1',str(mp4))
        run('ffmpeg','-hide_banner','-loglevel','error','-y','-i',str(mp4),'-map','0:v:0','-an','-c:v','copy','-f','hls','-hls_time','2','-hls_playlist_type','vod','-hls_flags','independent_segments','-hls_segment_filename',str(tier/'seg%03d.ts'),str(playlist))
        text=playlist.read_text();segments=re.findall(r'#EXTINF:([\d.]+),\s*([^\n]+)',text)
        assert segments and '#EXT-X-ENDLIST' in text
        total=sum((tier/name).stat().st_size for _,name in segments); sec=sum(float(d) for d,_ in segments)
        avg=math.ceil(total*8/sec);peak=max(math.ceil((tier/name).stat().st_size*8/float(d)) for d,name in segments)
        # BANDWIDTH is a conservative upper bound for HLS transport rate.
        bw=max(previous_bw+1000,math.ceil(peak*1.1));previous_bw=bw
        meta=probe(mp4);v=meta['streams'][0];assert v['height']==h and v['width']==width and len(meta['streams'])==1
        variants.append({'height':h,'width':width,'mp4':f'{src.stem}/{h}p/clip.mp4','playlist':f'{src.stem}/{h}p/index.m3u8','bandwidth':bw,'average_bandwidth':avg,'mp4_bytes':mp4.stat().st_size,'duration':round(float(meta['format']['duration']),3),'segments':len(segments)})
    master='#EXTM3U\n#EXT-X-VERSION:3\n#EXT-X-INDEPENDENT-SEGMENTS\n'
    for v in variants:
        master+=f'#EXT-X-STREAM-INF:BANDWIDTH={v["bandwidth"]},AVERAGE-BANDWIDTH={v["average_bandwidth"]},RESOLUTION={v["width"]}x{v["height"]}\n{v["height"]}p/index.m3u8\n'
    (dest/'master.m3u8').write_text(master)
    return src.stem,{'master':f'{src.stem}/master.m3u8','duration':duration,'source_width':source_width,'source_height':source_height,'source_sha256':hashlib.sha256(src.read_bytes()).hexdigest(),'variants':variants}
def main():
    ap=argparse.ArgumentParser();ap.add_argument('source',type=Path);ap.add_argument('output',type=Path);ap.add_argument('--limit',type=int);ns=ap.parse_args()
    ns.output.mkdir(parents=True,exist_ok=True)
    all=sorted(ns.source.glob('*.mp4'));all=all[:ns.limit] if ns.limit else all
    data={}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for key,result in pool.map(lambda p:convert(p,ns.output),all):
            data[key]=result;print(key,','.join(str(v['height'])+'p' for v in result['variants']),flush=True)
    (ns.output/'manifest.json').write_text(json.dumps(data,indent=2)+'\n')
    print('Completed',len(data),'titles',sum(len(x['variants']) for x in data.values()),'variants')
if __name__=='__main__':main()
