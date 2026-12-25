"""Admin-only bounded sample upload/service wrapper around the private ingest worker.

Callers must derive admin authorization from a verified server session, never from JSON.
No URL fetch, no automatic publication, no credential/payment data.
"""
from __future__ import annotations
import base64, binascii, hashlib, json, os, re, shutil, stat, tempfile, threading, time
from pathlib import Path
from ingest_worker import connect, submit, process_one, list_jobs, SLUG
MAX_UPLOAD_BYTES=2*1024*1024
MAX_ENCODED=4*((MAX_UPLOAD_BYTES+2)//3)
MAX_JSON_BODY=MAX_ENCODED+4096
MAX_RETAINED=32*1024*1024
MAX_JOBS=30
MAX_ATTEMPTS=3
FILE_NAME=re.compile(r'[A-Za-z0-9][A-Za-z0-9_. -]{0,100}\.mp4\Z',re.I)
class IngestService:
    def __init__(self, workspace:Path):
        self.workspace=Path(workspace).resolve()
        self.workspace.mkdir(mode=0o700,parents=True,exist_ok=True)
        self.inbox=self.workspace/'private-inbox';self.inbox.mkdir(mode=0o700,exist_ok=True)
        self._lock=threading.Lock();self._thread=None
        with connect(self.workspace) as db:
            db.execute('''CREATE TABLE IF NOT EXISTS service_uploads (
              job_id INTEGER PRIMARY KEY REFERENCES jobs(id), retained TEXT UNIQUE NOT NULL,
              attempts INTEGER NOT NULL DEFAULT 1 CHECK(attempts BETWEEN 1 AND 3),
              byte_count INTEGER NOT NULL CHECK(byte_count>0),
              rights_confirmed INTEGER NOT NULL CHECK(rights_confirmed=1)
            )''')
    @staticmethod
    def _admin(actor_is_admin):
        if actor_is_admin is not True:raise PermissionError("Admin authorization required.")
    def submit_upload(self,body,*,actor_is_admin=False):
        self._admin(actor_is_admin)
        if not isinstance(body,dict) or set(body)!={'filename','slug','content_base64','rights_confirmed'}:raise ValueError("Expected filename, slug, content_base64 and rights_confirmed.")
        if body['rights_confirmed'] is not True:raise ValueError("Explicit media-rights confirmation required.")
        filename,slug,encoded=body['filename'],body['slug'],body['content_base64']
        if not isinstance(filename,str) or not FILE_NAME.fullmatch(filename) or Path(filename).name!=filename:raise ValueError("Use an MP4 basename only.")
        if not isinstance(slug,str) or not SLUG.fullmatch(slug):raise ValueError("Invalid clip ID.")
        if not isinstance(encoded,str) or not 1<=len(encoded)<=MAX_ENCODED:raise ValueError("Upload exceeds 2 MiB or is empty.")
        try:data=base64.b64decode(encoded,validate=True)
        except (binascii.Error,ValueError):raise ValueError("Invalid base64 video data.") from None
        if not 12<=len(data)<=MAX_UPLOAD_BYTES:raise ValueError("Upload exceeds 2 MiB or is incomplete.")
        if data[4:8]!=b'ftyp':raise ValueError("Upload is not an MP4 file.")
        # Deep single silent video/duration/dimension checks happen in the worker.
        with self._lock:
            with connect(self.workspace) as db:
                count=db.execute("SELECT count(*) FROM service_uploads").fetchone()[0]
                total=db.execute("SELECT coalesce(sum(byte_count),0) FROM service_uploads").fetchone()[0]
            if count>=MAX_JOBS or total+len(data)>MAX_RETAINED:raise ValueError("Local ingestion storage limit reached; administrator review required.")
            retained=None
            try:
                with tempfile.NamedTemporaryFile(dir=self.inbox,prefix='sample-',suffix='.mp4',delete=False) as out:
                    retained=Path(out.name);out.write(data)
                os.chmod(retained,0o600)
                job_id=submit(self.workspace,self.inbox,retained.name,slug,authorized=True)
                with connect(self.workspace) as db:
                    db.execute("INSERT INTO service_uploads(job_id,retained,attempts,byte_count,rights_confirmed) VALUES(?,?,1,?,1)",(job_id,retained.name,len(data)))
                retained=None
            finally:
                if retained is not None and retained.exists():retained.unlink()
        return {"job_id":job_id,"state":"queued","byte_count":len(data)}
    def status(self,*,actor_is_admin=False):
        self._admin(actor_is_admin)
        with connect(self.workspace) as db:
            rows=db.execute("""SELECT j.id,j.slug,j.state,j.step,j.created,j.updated,j.summary,
                      u.attempts,u.byte_count FROM jobs j JOIN service_uploads u ON u.job_id=j.id ORDER BY id DESC""").fetchall()
        result=[]
        for row in rows:
            item=dict(row);item['can_retry']=item['state']=='failed' and item['attempts']<MAX_ATTEMPTS
            result.append(item)
        return {"jobs":result,"worker_running":bool(self._thread and self._thread.is_alive()),"upload_limit_bytes":MAX_UPLOAD_BYTES}
    def process_next(self,*,actor_is_admin=False):
        """Explicit synchronous, bounded local administrative processing. Prefer start_next for HTTP."""
        self._admin(actor_is_admin)
        # One service process at a time; SQLite worker claim also prevents duplicate job claim.
        with self._lock:
            if self._thread and self._thread.is_alive() and threading.current_thread() is not self._thread:
                return {"processed_job":None,"worker_running":True}
            processed=process_one(self.workspace)
        return {"processed_job":processed,"worker_running":False}
    def start_next(self,*,actor_is_admin=False):
        """HTTP-friendly single-worker trigger. Actual status is polled separately."""
        self._admin(actor_is_admin)
        with self._lock:
            if self._thread and self._thread.is_alive():return {"accepted":False,"worker_running":True}
            with connect(self.workspace) as db:
                count=db.execute("SELECT count(*) FROM jobs WHERE state='queued' AND id IN(SELECT job_id FROM service_uploads)").fetchone()[0]
            if not count:return {"accepted":False,"worker_running":False}
            self._thread=threading.Thread(target=self.process_next,kwargs={'actor_is_admin':True},name='afterglow-ingest-worker',daemon=True)
            self._thread.start()
            return {"accepted":True,"worker_running":True}
    def retry(self,job_id,*,actor_is_admin=False):
        self._admin(actor_is_admin)
        if type(job_id) is not int or job_id<=0:raise ValueError("Invalid job ID.")
        with self._lock, connect(self.workspace) as db:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("""SELECT j.state,j.hash,u.retained,u.attempts,u.byte_count FROM jobs j
                  JOIN service_uploads u ON u.job_id=j.id WHERE j.id=?""",(job_id,)).fetchone()
            if row is None:raise ValueError("Unknown ingestion job.")
            if row['state']!='failed' or row['attempts']>=MAX_ATTEMPTS:raise ValueError("Only failed jobs within retry limit can be retried.")
            retained=self.inbox/row['retained']
            if retained.is_symlink() or not retained.is_file() or not retained.resolve().is_relative_to(self.inbox.resolve()):raise ValueError("Retained source unavailable.")
            if retained.stat().st_size!=row['byte_count'] or hashlib.sha256(retained.read_bytes()).hexdigest()!=row['hash']:raise ValueError("Retained source integrity mismatch.")
            pending=self.workspace/'pending'/f'{job_id}.mp4'
            if pending.exists():raise ValueError("Pending source already exists.")
            shutil.copyfile(retained,pending);os.chmod(pending,0o600)
            db.execute("UPDATE jobs SET state='queued',step='Queued for retry',summary='',updated=? WHERE id=?",(time.time(),job_id))
            db.execute("UPDATE service_uploads SET attempts=attempts+1 WHERE job_id=?",(job_id,))
        return {"job_id":job_id,"state":"queued"}
