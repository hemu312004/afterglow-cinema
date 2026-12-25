"""Local-only, non-destructive Afterglow Cinema backup and integrity tools."""
from __future__ import annotations
import argparse, contextlib, datetime, hashlib, json, os, re, shutil, sqlite3, sys, time
from pathlib import Path
from urllib.request import build_opener, ProxyHandler

FORMAT="afterglow-backup/1"
ASSET=re.compile(r"(posters|backdrops|clips|subtitles)/[a-z0-9-]{1,100}\.(jpg|mp4|vtt)\Z")
EXT={"posters":"jpg","backdrops":"jpg","clips":"mp4","subtitles":"vtt"}
REQUIRED={"ag_accounts","ag_profiles","ag_sessions","ag_account_migrations","ag_watchlist","ag_ratings","ag_progress","catalog_assets","catalog_content","catalog_seasons","catalog_episodes","catalog_meta","catalog_content_genres","catalog_genres","catalog_search_history"}
class OpsError(Exception): pass
def require(ok,msg):
    if not ok: raise OpsError(msg)
def regular(path):
    p=Path(path)
    require(not p.is_symlink() and p.is_file(), "Expected a regular, existing file")
    return p.resolve(strict=True)
def directory(path):
    p=Path(path)
    require(not p.is_symlink() and p.is_dir(),"Expected a real, existing directory")
    return p.resolve(strict=True)
def new_directory(path):
    p=Path(path).absolute()
    require(p.parent.is_dir() and not p.parent.is_symlink(),"Destination parent must exist and be a real directory")
    p=p.parent.resolve(strict=True)/p.name
    require(not p.exists() and not p.is_symlink(),"Destination must be new; existing destinations are never overwritten")
    return p
def open_db(path):
    p=regular(path)
    return sqlite3.connect(p.as_uri()+"?mode=ro",uri=True,timeout=5)
def fingerprint(path):
    h=hashlib.sha256(); n=0
    with path.open("rb") as f:
        while block:=f.read(1024*1024):h.update(block);n+=len(block)
    return {"bytes":n,"sha256":h.hexdigest()}
def asset_path(root,rel,kind):
    m=ASSET.fullmatch(rel) if isinstance(rel,str) else None
    require(m and m[1]==kind and m[2]==EXT[kind],"Invalid registered asset path")
    p=root/rel
    require(not p.parent.is_symlink() and not p.is_symlink() and p.is_file(),"Missing or unsafe registered asset")
    require(p.resolve(strict=True).is_relative_to(root),"Asset escapes root")
    return p
def check_magic(path,kind):
    with path.open("rb") as f:
        pre=f.read(12)
        if kind in {"posters","backdrops"}:
            f.seek(-2,2);return pre[:2]==b"\xff\xd8" and f.read()==b"\xff\xd9"
        if kind=="clips":return pre[4:8]==b"ftyp"
        return pre.startswith(b"WEBVTT")
def inspect_database(c):
    tables={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    require(REQUIRED<=tables,"Expected integrated Afterglow account and catalog database schema")
    require(c.execute("PRAGMA integrity_check").fetchall()==[("ok",)],"SQLite integrity check failed")
    require(not c.execute("PRAGMA foreign_key_check").fetchall(),"SQLite foreign key check failed")
    checks={
      "session_account_mismatch":"SELECT count(*) FROM ag_sessions s JOIN ag_profiles p ON p.id=s.active_profile WHERE p.account_id!=s.account_id",
      "invalid_seasons":"SELECT count(*) FROM catalog_seasons s JOIN catalog_content c ON c.id=s.series_id WHERE c.kind!='series'",
      "invalid_episodes":"SELECT count(*) FROM catalog_episodes e JOIN catalog_content c ON c.id=e.title_id WHERE c.kind!='movie'",
      "active_duplicate_clip_groups":"SELECT count(*) FROM (SELECT clip FROM catalog_content WHERE kind='movie' AND available=1 AND deleted=0 GROUP BY clip HAVING count(*)>1)",
    }
    for table in ("ag_watchlist","ag_ratings","ag_progress"):
        checks["unresolved_"+table]="SELECT count(*) FROM "+table+" s LEFT JOIN catalog_content t ON s.title_id=t.id WHERE t.id IS NULL"
    logical={k:c.execute(q).fetchone()[0] for k,q in checks.items()}
    used=set()
    for row in c.execute("SELECT poster,backdrop,clip,trailer,subtitle FROM catalog_content"):
        used.update(x for x in row if x is not None)
    records=[{"path":p,"kind":k,"bytes":n,"sha256":h,"duration_ms":d} for p,k,h,n,d in c.execute("SELECT path,kind,sha256,bytes,duration_ms FROM catalog_assets ORDER BY path")]
    return records,used,logical,{t:c.execute("SELECT count(*) FROM "+t).fetchone()[0] for t in ("catalog_content","catalog_seasons","catalog_episodes","catalog_assets")}
def audit(db,assets):
    root=directory(assets)
    with contextlib.closing(open_db(db)) as c:
        c.execute("BEGIN")
        records,used,logical,counts=inspect_database(c)
    failures=[]; registered=set()
    for i,r in enumerate(records):
        rel=r["path"];registered.add(rel)
        try:
            p=asset_path(root,rel,r["kind"]); observed=fingerprint(p)
            require(observed["bytes"]==r["bytes"] and observed["sha256"]==r["sha256"],"Registered asset size/hash differs")
            require(check_magic(p,r["kind"]),"Registered asset signature differs")
            require((r["kind"]=="clips" and type(r["duration_ms"]) is int and r["duration_ms"]>0) or (r["kind"]!="clips" and r["duration_ms"] is None),"Invalid duration metadata")
        except (OpsError,OSError,ValueError,KeyError):
            failures.append({"asset_index":i,"path":rel if isinstance(rel,str) and ASSET.fullmatch(rel) else "[invalid path]","issue":"missing, unsafe, unreadable, or mismatched"})
    orphaned=0;storage=0
    for kind in EXT:
        folder=root/kind
        if not folder.is_dir() or folder.is_symlink(): continue
        for p in folder.iterdir():
            if p.is_file() and not p.is_symlink():
                storage+=p.stat().st_size
                orphaned+=f"{kind}/{p.name}" not in registered
    return {"ok":not failures and not any(logical.values()),"database":"integrity and foreign key checks passed","counts":counts,"logical_issues":logical,
            "media_failures":failures,"registered_unused_assets":len(registered-used),"unregistered_files":orphaned,"storage_bytes":storage,
            "registered_bytes":sum(r["bytes"] for r in records)},records
def sqlite_copy(source,dest):
    require(not dest.exists(),"Refusing to overwrite database")
    deadline=time.monotonic()+60
    def progress(status,remaining,total):
        if time.monotonic()>deadline:raise OpsError("SQLite backup exceeded 60-second deadline")
    with contextlib.closing(open_db(source)) as s,contextlib.closing(sqlite3.connect(str(dest),timeout=5)) as d:
        s.backup(d,pages=128,progress=progress,sleep=.05);d.commit()
    os.chmod(dest,0o600)
def copy_asset(root,dest,r):
    source=asset_path(root,r["path"],r["kind"])
    target=dest/r["path"];target.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with source.open("rb") as a,target.open("xb") as b:
        shutil.copyfileobj(a,b,1024*1024)
    os.chmod(target,0o600)
    require(fingerprint(target)=={k:r[k] for k in ("bytes","sha256")},"Media changed or corrupt during copy")
def protected_new(out,sources):
    out=new_directory(out)
    for source in sources:
        require(out!=source and not out.is_relative_to(source),"Destination must not be inside source tree")
    out.mkdir(mode=0o700)
    return out
def backup(db,assets,out):
    source=regular(db); root=directory(assets)
    dst=protected_new(out,[root])
    try:
        sqlite_copy(source,dst/"database.sqlite"); (dst/"assets").mkdir(mode=0o700)
        result,rows=audit(dst/"database.sqlite",root)
        require(result["ok"],"Snapshot failed integrity checks; no backup published")
        for r in rows:copy_asset(root,dst/"assets",r)
        verified,_=audit(dst/"database.sqlite",dst/"assets")
        require(verified["ok"],"Backup validation failed")
        manifest={"format":FORMAT,"created_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),
                  "database":fingerprint(dst/"database.sqlite"),"assets":rows}
        with (dst/"manifest.json").open("x",encoding="utf-8") as f:json.dump(manifest,f,indent=2,sort_keys=True)
        os.chmod(dst/"manifest.json",0o600)
        return {"ok":True,"type":"backup","assets":len(rows),"database_bytes":manifest["database"]["bytes"],"storage_bytes":verified["storage_bytes"]}
    except BaseException:
        shutil.rmtree(dst);raise
def verify_bundle(bundle):
    src=directory(bundle); manifest_path=regular(src/"manifest.json")
    require(manifest_path.stat().st_size<20_000_000,"Manifest is too large")
    manifest=json.loads(manifest_path.read_text(encoding="utf-8"))
    require(isinstance(manifest,dict) and manifest.get("format")==FORMAT,"Unknown backup format")
    require(fingerprint(regular(src/"database.sqlite"))==manifest.get("database"),"Backup database checksum failed")
    report,rows=audit(src/"database.sqlite",src/"assets")
    require(report["ok"] and rows==manifest.get("assets"),"Backup media, database, or manifest integrity check failed")
    return src,rows
def restore(bundle,out,confirm):
    dst=new_directory(out)
    require(confirm==str(dst),"Restore requires --confirm with the exact absolute destination path")
    src,rows=verify_bundle(bundle)
    dst=protected_new(dst,[src])
    try:
        sqlite_copy(src/"database.sqlite",dst/"database.sqlite")
        (dst/"assets").mkdir(mode=0o700)
        for r in rows:copy_asset(src/"assets",dst/"assets",r)
        report,_=audit(dst/"database.sqlite",dst/"assets")
        require(report["ok"],"Recovered database or media failed validation")
        return {"ok":True,"type":"restore","assets":len(rows),"counts":report["counts"]}
    except BaseException:
        shutil.rmtree(dst);raise
def health(port):
    require(1024<=port<=65535,"Expected local port from 1024 through 65535")
    start=time.monotonic()
    with build_opener(ProxyHandler({})).open(f"http://127.0.0.1:{port}/api/health",timeout=5) as r:
        data=json.loads(r.read(8192))
        require(r.status==200 and data.get("ok") is True and data.get("mode")=="local-full-stack","Integrated health endpoint did not report healthy")
    return {"ok":True,"mode":"local-full-stack","latency_ms":round((time.monotonic()-start)*1000,1)}
def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    cmds=p.add_subparsers(dest="action",required=True)
    for name in ("audit","backup"):
        s=cmds.add_parser(name);s.add_argument("--db",required=True);s.add_argument("--assets",required=True)
        if name=="backup":s.add_argument("--out",required=True)
    s=cmds.add_parser("restore");s.add_argument("--bundle",required=True);s.add_argument("--out",required=True);s.add_argument("--confirm",required=True)
    s=cmds.add_parser("verify-backup");s.add_argument("--bundle",required=True)
    s=cmds.add_parser("health");s.add_argument("--port",type=int,default=8766)
    a=p.parse_args(argv)
    try:
        if a.action=="audit":r,_=audit(a.db,a.assets)
        elif a.action=="backup":r=backup(a.db,a.assets,a.out)
        elif a.action=="restore":r=restore(a.bundle,a.out,a.confirm)
        elif a.action=="verify-backup":_,rows=verify_bundle(a.bundle);r={"ok":True,"assets":len(rows)}
        else:r=health(a.port)
        print(json.dumps(r,indent=2,sort_keys=True));return 0 if r["ok"] else 2
    except OpsError as e:print(json.dumps({"ok":False,"error":str(e)}),file=sys.stderr);return 2
    except (OSError,sqlite3.Error,ValueError,KeyError,TypeError):print(json.dumps({"ok":False,"error":"Operation failed: unable to read, validate or write requested files/service"}),file=sys.stderr);return 2
if __name__=="__main__":raise SystemExit(main())
