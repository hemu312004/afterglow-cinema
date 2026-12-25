"""Private local ingestion queue for explicitly authorized silent sample clips only.

No URL fetches, no server endpoint, no public publishing. Admin must verify rights.
"""
import argparse, hashlib, json, os, re, shutil, sqlite3, stat, subprocess, tempfile, time
from pathlib import Path
from build_ladders import convert, probe, run
MAX_BYTES=64*1024*1024
SLUG=re.compile(r'[a-z0-9][a-z0-9-]{0,78}[a-z0-9]\Z')
def connect(workspace):
    workspace.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(workspace/'jobs.sqlite3',timeout=10)
    db.row_factory=sqlite3.Row
    db.execute('''CREATE TABLE IF NOT EXISTS jobs (
       id INTEGER PRIMARY KEY, slug TEXT NOT NULL UNIQUE, hash TEXT NOT NULL UNIQUE,
       state TEXT NOT NULL CHECK(state IN ('queued','validating','transcoding','ready','failed')),
       step TEXT NOT NULL, created REAL NOT NULL, updated REAL NOT NULL,
       summary TEXT NOT NULL DEFAULT ''
    )''')
    db.commit();return db
def submit(workspace,inbox,filename,slug,authorized=False):
    if authorized is not True:raise ValueError("Explicit confirmation of media rights required.")
    if not SLUG.fullmatch(slug):raise ValueError("Use a valid lowercase clip ID.")
    if Path(filename).name!=filename or not filename.lower().endswith('.mp4'):raise ValueError("Choose a local MP4 filename inside the designated inbox.")
    source=inbox.resolve()/filename
    if source.is_symlink() or not source.is_file():raise ValueError("Source missing or not a regular file.")
    handle=os.open(source,os.O_RDONLY|getattr(os,"O_NOFOLLOW",0))
    staged=workspace/'pending';staged.mkdir(parents=True,exist_ok=True)
    target=None
    try:
        fstat=os.fstat(handle)
        if not stat.S_ISREG(fstat.st_mode) or not 0<fstat.st_size<=MAX_BYTES:raise ValueError("File exceeds permitted size or is not regular.")
        total=0; digest=hashlib.sha256()
        with os.fdopen(handle,'rb',closefd=False) as inp, tempfile.NamedTemporaryFile(dir=staged,suffix='.mp4',delete=False) as out:
            target=Path(out.name)
            while chunk:=inp.read(1024*1024):
                total+=len(chunk)
                if total>MAX_BYTES:raise ValueError("File exceeds permitted size.")
                digest.update(chunk);out.write(chunk)
        with connect(workspace) as db:
            now=time.time()
            try:
                cur=db.execute("INSERT INTO jobs(slug,hash,state,step,created,updated,summary) VALUES(?,?,'queued','Queued',?,?,'')",(slug,digest.hexdigest(),now,now));job=cur.lastrowid
            except sqlite3.IntegrityError:raise ValueError("Duplicate clip ID or identical source content.")
            final=staged/f'{job}.mp4';target.replace(final);target=None
        return int(job)
    finally:
        os.close(handle)
        if target is not None and target.exists():target.unlink()
def state(workspace,job,state,step,summary=""):
    with connect(workspace) as db:db.execute('UPDATE jobs SET state=?,step=?,summary=?,updated=? WHERE id=?',(state,step,summary,time.time(),job))
def process_one(workspace):
    with connect(workspace) as db:
        db.execute('BEGIN IMMEDIATE')
        row=db.execute("SELECT * FROM jobs WHERE state='queued' ORDER BY id LIMIT 1").fetchone()
        if row is None:return None
        job=int(row['id']);slug=row['slug']
        db.execute("UPDATE jobs SET state='validating',step='Checking media',updated=? WHERE id=?",(time.time(),job))
    src=workspace/'pending'/f'{job}.mp4';tmp=None
    try:
        data=probe(src);streams=data.get('streams',[])
        if len(streams)!=1 or streams[0].get('codec_type')!='video':raise ValueError("Only silent, single-video-stream MP4 files are permitted.")
        video=streams[0];w,h=int(video['width']),int(video['height']);duration=float(data['format']['duration'])
        if not(160<=w<=1280 and 160<=h<=720 and 0.5<=duration<=60):raise ValueError("Sample must be 0.5–60 seconds and no larger than 1280×720.")
        if not src.is_file() or hashlib.sha256(src.read_bytes()).hexdigest()!=row['hash']:raise ValueError("Staged source integrity mismatch.")
        tmp=Path(tempfile.mkdtemp(prefix='process-',dir=workspace))
        named=tmp/(slug+'.mp4');shutil.copyfile(src,named)
        state(workspace,job,'transcoding','Creating source-bounded MP4 and HLS renditions')
        key,manifest=convert(named,tmp/'output')
        asset=tmp/'output'/key
        run('ffmpeg','-hide_banner','-loglevel','error','-y','-i',str(named),'-frames:v','1','-vf','scale=min(640\\,iw):-2',str(asset/'thumbnail.jpg'))
        (asset/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
        target=workspace/'ready'/slug;target.parent.mkdir(exist_ok=True)
        if target.exists():raise ValueError("An output clip with this ID already exists.")
        asset.rename(target)
        state(workspace,job,'ready','Ready for admin review',json.dumps({'variants':len(manifest['variants']),'duration':duration,'source_width':w,'source_height':h,'output':slug}))
    except ValueError as exc:state(workspace,job,'failed','Rejected',str(exc))
    except (subprocess.SubprocessError,KeyError,TypeError,OverflowError,FileNotFoundError):state(workspace,job,'failed','Processing failed','Input could not be validated or transcoded within limits.')
    finally:
        if tmp:shutil.rmtree(tmp,ignore_errors=True)
        if src.exists():src.unlink()
    return job
def list_jobs(workspace):
    with connect(workspace) as db:return [dict(r) for r in db.execute('SELECT id,slug,state,step,created,updated,summary FROM jobs ORDER BY id DESC')]
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--workspace',type=Path,required=True);sub=ap.add_subparsers(dest='action',required=True)
    a=sub.add_parser('submit');a.add_argument('--inbox',type=Path,required=True);a.add_argument('--filename',required=True);a.add_argument('--slug',required=True);a.add_argument('--authorized',action='store_true')
    sub.add_parser('work');sub.add_parser('status');args=ap.parse_args()
    if args.action=='submit':print(json.dumps({'job_id':submit(args.workspace,args.inbox,args.filename,args.slug,args.authorized)}))
    elif args.action=='work':print(json.dumps({'processed_job':process_one(args.workspace)}))
    else:print(json.dumps(list_jobs(args.workspace),indent=2))
if __name__=='__main__':main()
