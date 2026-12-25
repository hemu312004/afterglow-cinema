"""Normalized, locally sourced Afterglow Cinema catalog. Mixin for AccountStore.

Asset paths are relative, bounded and verified. Original silent motion studies are
the only bundled playable assets. Anthology seasons group distinct real studies.
No external URL fetching, soundtrack, or third-party stream integration.
"""
from __future__ import annotations
import base64, binascii, hashlib, io, json, re, sqlite3, time, unicodedata
from pathlib import Path
from urllib.parse import parse_qs
from accounts import APIError, fail

ID_RE=re.compile(r"[a-z0-9-]{1,60}\Z")
ASSET_RE=re.compile(r"(posters|backdrops|clips|subtitles)/([a-z0-9-]{1,60})\.(jpg|mp4|vtt)\Z")
RATINGS={"G","PG","PG-13","R"}
KIDS_ALLOWED={"G","PG"}
SORTS={"featured","newest","oldest","title","rating","popular"}
KIND_FILTERS={"","movie","series","episode"}
GENRE_RE=re.compile(r"[\w][\w &/+-]{0,39}\Z",re.UNICODE)
LOCALE_RE=re.compile(r"[a-z]{2}(?:-[A-Z]{2})?\Z")
ASSET_EXT={"posters":"jpg","backdrops":"jpg","clips":"mp4","subtitles":"vtt"}
BODY_LIMIT=2_000_000
DEFAULT_GENRES=["Action","Adventure","Comedy","Documentary","Drama","Horror","Mystery","Romance","Sci-Fi","Thriller"]
SERIES_SEED=[
 {"id":"beyond-blue-hour","title":"Beyond the Blue Hour","genre":"Sci-Fi","description":"An anthology of independent science-fiction motion studies, tracing mysterious signals and distant places.","tagline":"AN ANTHOLOGY OF DISTANT SIGNALS.","seasons":[("Signals",["dust-observatory","orbit-nine"]),("Transmission",["signal-dawn","midnight-frequency"])]},
 {"id":"quiet-coordinates","title":"Quiet Coordinates","genre":"Drama","description":"An anthology of independent atmospheric motion studies about memory, solitude, and journeys home.","tagline":"SMALL MOMENTS. WIDE HORIZONS.","seasons":[("Tides",["glass-tides","harbor-unsaid"]),("Distances",["map-rain","ocean-between"])]},
 {"id":"nightfall-dispatches","title":"Nightfall Dispatches","genre":"Thriller","description":"An anthology of independent suspense motion studies, following strange roads and unsettling places.","tagline":"AFTER DARK, THE WORLD CHANGES.","seasons":[("Uncertain roads",["mile-79","mothlight"]),("Cold horizons",["fogline","under-the-ice"])]}
]
SCHEMA="""
CREATE TABLE IF NOT EXISTS catalog_meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS catalog_assets(
 path TEXT PRIMARY KEY,kind TEXT NOT NULL CHECK(kind IN ('posters','backdrops','clips','subtitles')),
 sha256 TEXT NOT NULL,bytes INTEGER NOT NULL CHECK(bytes>0),duration_ms INTEGER,
 CHECK((kind='clips' AND duration_ms>0) OR (kind!='clips' AND duration_ms IS NULL)));
CREATE TABLE IF NOT EXISTS catalog_genres(name TEXT PRIMARY KEY COLLATE NOCASE);
CREATE TABLE IF NOT EXISTS catalog_content(
 id TEXT PRIMARY KEY,kind TEXT NOT NULL CHECK(kind IN ('movie','series')),
 title TEXT NOT NULL,description TEXT NOT NULL,tagline TEXT NOT NULL,year INTEGER NOT NULL,
 classification TEXT NOT NULL CHECK(classification IN ('G','PG','PG-13','R')),
 poster TEXT NOT NULL REFERENCES catalog_assets(path),backdrop TEXT NOT NULL REFERENCES catalog_assets(path),
 clip TEXT REFERENCES catalog_assets(path),trailer TEXT REFERENCES catalog_assets(path),subtitle TEXT REFERENCES catalog_assets(path),
 featured INTEGER NOT NULL CHECK(featured IN(0,1)),available INTEGER NOT NULL CHECK(available IN(0,1)),
 deleted INTEGER NOT NULL DEFAULT 0 CHECK(deleted IN(0,1)),format TEXT NOT NULL,media_kind TEXT NOT NULL,created INTEGER NOT NULL,
 CHECK((kind='movie' AND clip IS NOT NULL) OR (kind='series' AND clip IS NULL)));
CREATE UNIQUE INDEX IF NOT EXISTS catalog_active_clip ON catalog_content(clip) WHERE kind='movie' AND available=1 AND deleted=0;
CREATE TABLE IF NOT EXISTS catalog_content_genres(
 content_id TEXT NOT NULL REFERENCES catalog_content(id) ON DELETE CASCADE,
 genre TEXT COLLATE NOCASE NOT NULL REFERENCES catalog_genres(name) ON UPDATE CASCADE,
 position INTEGER NOT NULL,PRIMARY KEY(content_id,genre),UNIQUE(content_id,position));
CREATE TABLE IF NOT EXISTS catalog_people(
 content_id TEXT NOT NULL REFERENCES catalog_content(id) ON DELETE CASCADE,
 role TEXT NOT NULL CHECK(role IN ('cast','crew')),name TEXT NOT NULL,position INTEGER NOT NULL,
 PRIMARY KEY(content_id,role,position));
CREATE TABLE IF NOT EXISTS catalog_localizations(
 content_id TEXT NOT NULL REFERENCES catalog_content(id) ON DELETE CASCADE,locale TEXT NOT NULL,
 title TEXT NOT NULL,description TEXT NOT NULL,PRIMARY KEY(content_id,locale));
CREATE TABLE IF NOT EXISTS catalog_seasons(
 id INTEGER PRIMARY KEY AUTOINCREMENT,series_id TEXT NOT NULL REFERENCES catalog_content(id) ON DELETE CASCADE,
 number INTEGER NOT NULL CHECK(number BETWEEN 1 AND 99),title TEXT NOT NULL,
 UNIQUE(series_id,number));
CREATE TABLE IF NOT EXISTS catalog_episodes(
 title_id TEXT PRIMARY KEY REFERENCES catalog_content(id) ON DELETE CASCADE,
 season_id INTEGER NOT NULL REFERENCES catalog_seasons(id) ON DELETE CASCADE,
 number INTEGER NOT NULL CHECK(number BETWEEN 1 AND 999),UNIQUE(season_id,number));
CREATE INDEX IF NOT EXISTS catalog_episode_season ON catalog_episodes(season_id,number);
CREATE TABLE IF NOT EXISTS catalog_search_history(
 profile_id INTEGER NOT NULL REFERENCES ag_profiles(id) ON DELETE CASCADE,
 query TEXT NOT NULL,normalized TEXT NOT NULL,created INTEGER NOT NULL,
 PRIMARY KEY(profile_id,normalized));
CREATE INDEX IF NOT EXISTS catalog_search_by_profile ON catalog_search_history(profile_id,created DESC);
"""
def _identifier(v,label="Content ID"):
    if not isinstance(v,str) or not ID_RE.fullmatch(v):fail(422,"id",label+" must be 1–60 lowercase letters, digits or hyphens.")
    return v
def _int(v,low,high,label):
    if type(v) is not int or not low<=v<=high:fail(422,"schema",f"{label} must be an integer from {low} to {high}.")
    return v
def _text(v,maxlen,label,required=True,allow_joiners=False):
    if not isinstance(v,str):fail(422,"schema",label+" must be text.")
    v=unicodedata.normalize("NFC",v).strip()
    if (required and (not v or allow_joiners and not v.replace("\u200c","").replace("\u200d","").strip())) or len(v)>maxlen or any(unicodedata.category(x).startswith("C") and x not in "\n\t" and not (allow_joiners and x in "\u200c\u200d") for x in v):
        fail(422,"schema",f"{label} must be {'nonempty and ' if required else ''}at most {maxlen} characters.")
    return v
def _bool(v,label):
    if type(v) is not bool:fail(422,"schema",label+" must be boolean.")
    return int(v)
def _body_fields(obj,required=(),allowed=()):
    if type(obj) is not dict:fail(422,"schema","JSON object required.")
    if not set(required)<=set(obj)<=set(required)|set(allowed):fail(422,"schema","Missing or unknown fields.")
def _list_text(v,maxitems,maxlen,label,required=False):
    if not isinstance(v,list) or len(v)>maxitems or (required and not v):fail(422,"schema",label+" must be a bounded list.")
    result=[_text(x,maxlen,label) for x in v]
    if len(set(s.casefold() for s in result))!=len(result):fail(422,"schema","Duplicate "+label+".")
    return result

class CatalogMixin:
    """Requires AccountStore connect(), tx(), now(), auth/profile/role and state helpers."""
    def init_catalog(self,catalog_path=None,asset_root=None):
        self.catalog_asset_root=Path(asset_root).resolve()
        self.catalog_seed_path=Path(catalog_path).resolve()
        with self.connect() as c:c.executescript(SCHEMA)
        # Restore seed only on first initialization; user edits/deletions persist on restart.
        with self.tx() as c:
            if c.execute("SELECT 1 FROM catalog_meta WHERE key='seed-version'").fetchone():return
            source=json.loads(self.catalog_seed_path.read_text(encoding="utf-8"))
            if not isinstance(source,list):raise ValueError("Invalid seed catalogue.")
            for name in DEFAULT_GENRES:
                c.execute("INSERT OR IGNORE INTO catalog_genres(name) VALUES(?)",(name,))
            for t in source:
                for kind,field in (("posters","poster"),("backdrops","backdrop"),("clips","clip")):
                    p=t[field];duration_ms=int(t["duration"]*1000) if kind=="clips" else None
                    self._register_asset(c,p,kind,duration_ms)
                sub=f"subtitles/{t['id']}.vtt"
                if (self.catalog_asset_root/sub).is_file():self._register_asset(c,sub,"subtitles")
                else:sub=None
                c.execute("INSERT OR IGNORE INTO catalog_genres(name) VALUES(?)",(t["genre"],))
                classification="PG-13" if t["genre"]=="Thriller" else "PG"
                self._insert_content(c,{"id":t["id"],"kind":"movie","title":t["title"],"description":t["description"],"tagline":t["tagline"],"year":t["year"],"classification":classification,
                    "poster":t["poster"],"backdrop":t["backdrop"],"clip":t["clip"],"trailer":None,"subtitle":sub,"featured":bool(t["featured"]),"available":True,
                    "format":t["format"],"media_kind":t["media_kind"],"genres":[t["genre"]],"cast":[],"crew":[], "localizations":t.get("localizations",{})})
            byid={t["id"]:t for t in source}
            for group in SERIES_SEED:
                if any(tid not in byid for _,ids in group["seasons"] for tid in ids): continue
                first=byid[group["seasons"][0][1][0]]
                self._insert_content(c,{"id":group["id"],"kind":"series","title":group["title"],"description":group["description"],"tagline":group["tagline"],
                    "year":max(byid[tid]["year"] for _,ids in group["seasons"] for tid in ids),"genres":[group["genre"]],
                    "classification":"PG-13" if group["genre"]=="Thriller" else "PG","cast":[],"crew":[],"poster":first["poster"],"backdrop":first["backdrop"],"clip":None,
                    "trailer":None,"subtitle":None,"available":True,"featured":False,"format":"Series concept","media_kind":"Anthology of separate original silent motion studies","localizations":{}})
                for number,(season_name,ids) in enumerate(group["seasons"],1):
                    sid=c.execute("INSERT INTO catalog_seasons(series_id,number,title) VALUES(?,?,?)",(group["id"],number,season_name)).lastrowid
                    for ep,tid in enumerate(ids,1):
                        c.execute("INSERT INTO catalog_episodes(title_id,season_id,number) VALUES(?,?,?)",(tid,sid,ep))
            c.execute("INSERT INTO catalog_meta VALUES('seed-version','1')")
    def _asset_file(self,path,kind=None):
        if not isinstance(path,str):fail(422,"asset","Choose a registered local media path.")
        m=ASSET_RE.fullmatch(path)
        if not m or m[3]!=ASSET_EXT[m[1]] or (kind and m[1]!=kind):fail(422,"asset","Invalid local asset path or type.")
        candidate=self.catalog_asset_root/path
        resolved=candidate.resolve()
        if not resolved.is_relative_to(self.catalog_asset_root) or candidate.is_symlink() or not resolved.is_file():
            fail(422,"asset","Local media asset is missing or unsafe.")
        if resolved.stat().st_size<=0:fail(422,"asset","Empty media asset.")
        return resolved
    def _register_asset(self,c,path,kind,duration_ms=None):
        p=self._asset_file(path,kind)
        data=p.read_bytes()
        if kind in ("posters","backdrops") and not (data.startswith(b"\xff\xd8") and data.endswith(b"\xff\xd9")):fail(422,"asset","Artwork must be JPEG.")
        if kind=="clips" and (len(data)<12 or data[4:8]!=b"ftyp" or not duration_ms):fail(422,"asset","Expected a validated original MP4 with known duration.")
        if kind=="subtitles" and not data.startswith(b"WEBVTT"):fail(422,"asset","Subtitle must be WebVTT.")
        sha=hashlib.sha256(data).hexdigest()
        c.execute("INSERT OR IGNORE INTO catalog_assets(path,kind,sha256,bytes,duration_ms) VALUES(?,?,?,?,?)",(path,kind,sha,len(data),duration_ms))
        return path
    def _asset(self,c,path,kind,optional=False):
        if optional and path is None:return None
        self._asset_file(path,kind)
        if not c.execute("SELECT 1 FROM catalog_assets WHERE path=? AND kind=?",(path,kind)).fetchone():fail(422,"asset","Select an allowed registered local asset.")
        return path
    def _genres(self,c,genres):
        names=_list_text(genres,8,40,"genres",True)
        out=[]
        for value in names:
            row=c.execute("SELECT name FROM catalog_genres WHERE name=?",(value,)).fetchone()
            if row is None:fail(422,"genre","Choose an existing genre.")
            out.append(row["name"])
        return out
    def _locals(self,value):
        if not isinstance(value,dict) or len(value)>12:fail(422,"localization","Invalid localizations.")
        result={}
        for key,entry in value.items():
            if not isinstance(key,str) or not LOCALE_RE.fullmatch(key):fail(422,"localization","Invalid locale.")
            _body_fields(entry,("title","description"))
            result[key]={"title":_text(entry["title"],120,"Localized title",allow_joiners=True),"description":_text(entry["description"],1200,"Localized description",allow_joiners=True)}
        return result
    def _validate_content(self,c,d):
        kind=d["kind"]
        if kind not in ("movie","series"):fail(422,"kind","Choose movie or series.")
        if not isinstance(d["classification"],str) or d["classification"] not in RATINGS:fail(422,"classification","Choose G, PG, PG-13 or R demo advisory.")
        out={"id":_identifier(d["id"]),"kind":kind,"title":_text(d["title"],120,"Title"),"description":_text(d["description"],1200,"Description"),"tagline":_text(d.get("tagline",""),180,"Tagline",False),
             "year":_int(d["year"],1888,2100,"Year"),"classification":d["classification"],"genres":self._genres(c,d["genres"]),
             "cast":_list_text(d.get("cast",[]),20,80,"cast"),"crew":_list_text(d.get("crew",[]),20,80,"crew"),
             "poster":self._asset(c,d["poster"],"posters"),"backdrop":self._asset(c,d["backdrop"],"backdrops"),
             "clip":self._asset(c,d.get("clip"),"clips",optional=kind=="series"),"trailer":self._asset(c,d.get("trailer"),"clips",optional=True),
             "subtitle":self._asset(c,d.get("subtitle"),"subtitles",optional=True),"featured":_bool(d.get("featured",False),"featured"),
             "available":_bool(d.get("available",False),"available"),"format":d.get("format","Series concept" if kind=="series" else "Film concept"),
             "media_kind":d.get("media_kind","Anthology of independent original silent motion studies" if kind=="series" else "Original silent motion study"),
             "localizations":self._locals(d.get("localizations",{}))}
        if kind=="series" and (out["clip"] or out["subtitle"]):fail(422,"series","Set playable video/captions on episodes, not series.")
        if out["clip"] and out["available"]:
            collision=c.execute("""SELECT t.id FROM catalog_content t JOIN catalog_assets a ON t.clip=a.path
                 WHERE t.kind='movie' AND t.available=1 AND t.deleted=0 AND t.id!=? AND a.sha256=(SELECT sha256 FROM catalog_assets WHERE path=?)""",(out["id"],out["clip"])).fetchone()
            if collision:fail(409,"media_in_use","This original clip is already assigned to another available title. Save as draft or archive that title first.")
        return out
    def _write_metadata(self,c,d):
        tid=d["id"]
        c.execute("DELETE FROM catalog_content_genres WHERE content_id=?",(tid,))
        c.executemany("INSERT INTO catalog_content_genres VALUES(?,?,?)",[(tid,x,i) for i,x in enumerate(d["genres"])])
        c.execute("DELETE FROM catalog_people WHERE content_id=?",(tid,))
        for role in ("cast","crew"):
            c.executemany("INSERT INTO catalog_people VALUES(?,?,?,?)",[(tid,role,x,i) for i,x in enumerate(d[role])])
        c.execute("DELETE FROM catalog_localizations WHERE content_id=?",(tid,))
        c.executemany("INSERT INTO catalog_localizations VALUES(?,?,?,?)",[(tid,key,value["title"],value["description"]) for key,value in d["localizations"].items()])
    def _insert_content(self,c,raw):
        d=self._validate_content(c,raw)
        if c.execute("SELECT 1 FROM catalog_content WHERE id=?",(d["id"],)).fetchone():fail(409,"id_taken","Content ID already exists.")
        c.execute("""INSERT INTO catalog_content(id,kind,title,description,tagline,year,classification,poster,backdrop,clip,trailer,subtitle,featured,available,deleted,format,media_kind,created)
              VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,0,?,?,?)""",(d["id"],d["kind"],d["title"],d["description"],d["tagline"],d["year"],d["classification"],d["poster"],d["backdrop"],d["clip"],d["trailer"],d["subtitle"],d["featured"],d["available"],d["format"],d["media_kind"],self.now()))
        self._write_metadata(c,d)
        return d
    def _row(self,c,tid,include_deleted=False):
        _identifier(tid)
        row=c.execute("SELECT * FROM catalog_content WHERE id=?",(tid,)).fetchone()
        if not row or (row["deleted"] and not include_deleted):fail(404,"title","Title not found.")
        return row
    def _membership(self,c,tid):
        return c.execute("""SELECT e.title_id,e.number AS episode_number,s.id AS season_id,s.number AS season_number,s.series_id
            FROM catalog_episodes e JOIN catalog_seasons s ON e.season_id=s.id WHERE e.title_id=?""",(tid,)).fetchone()
    def _allowed(self,c,ctx,row):
        if not row or row["deleted"] or not row["available"]:return False
        if ctx["kids"] and row["classification"] not in KIDS_ALLOWED:return False
        if row["kind"]=="movie":
            membership=self._membership(c,row["id"])
            if membership:
                series=c.execute("SELECT available,deleted,classification FROM catalog_content WHERE id=?",(membership["series_id"],)).fetchone()
                if not series or series["deleted"] or not series["available"] or (ctx["kids"] and series["classification"] not in KIDS_ALLOWED):return False
        return True
    def _get_visible(self,c,ctx,tid):
        row=self._row(c,tid)
        if not self._allowed(c,ctx,row):fail(404,"title","Title not available for this profile.")
        if row["kind"]=="series" and not self._episode_rows(c,ctx,tid):fail(404,"title","Series has no available episodes for this profile.")
        return row
    def _episode_rows(self,c,ctx,series_id,admin=False):
        rows=c.execute("""SELECT t.*,s.id AS season_id,s.number AS season_number,s.title AS season_title,e.number AS episode_number
            FROM catalog_seasons s JOIN catalog_episodes e ON s.id=e.season_id JOIN catalog_content t ON t.id=e.title_id
            WHERE s.series_id=? ORDER BY s.number,e.number,t.id""",(series_id,)).fetchall()
        return [r for r in rows if not r["deleted"] and (admin or self._allowed(c,ctx,r))]
    def _metadata(self,c,row):
        tid=row["id"]
        genres=[r["genre"] for r in c.execute("SELECT genre FROM catalog_content_genres WHERE content_id=? ORDER BY position",(tid,))]
        people={role:[r["name"] for r in c.execute("SELECT name FROM catalog_people WHERE content_id=? AND role=? ORDER BY position",(tid,role))] for role in ("cast","crew")}
        loc={r["locale"]:{"title":r["title"],"description":r["description"]} for r in c.execute("SELECT * FROM catalog_localizations WHERE content_id=? ORDER BY locale",(tid,))}
        return {**dict(row),"genre":genres[0] if genres else "Other","genres":genres,**people,"localizations":loc,
            "featured":bool(row["featured"]),"available":bool(row["available"]),"deleted":bool(row["deleted"]),
            "classification_note":"Fictional demo advisory, not an official film classification.",
            "subtitles":[{"src":row["subtitle"],"label":"English descriptive captions","lang":"en"}] if row["subtitle"] else [],
            "trailer_kind":"Configured original silent preview" if row["trailer"] else None}
    def _rating(self,c,pid,tid):
        rating=c.execute("SELECT COUNT(*) AS n,AVG(rating) AS avg FROM ag_ratings WHERE title_id=?",(tid,)).fetchone()
        own=c.execute("SELECT rating FROM ag_ratings WHERE title_id=? AND profile_id=?",(tid,pid)).fetchone()
        return {"average":round(float(rating["avg"]),1) if rating["n"] else None,"count":rating["n"],"mine":own["rating"] if own else None}
    def _duration_ms(self,c,row):
        return c.execute("SELECT duration_ms FROM catalog_assets WHERE path=?",(row["clip"],)).fetchone()["duration_ms"]
    def _present(self,c,ctx,row,admin=False,details=False):
        t=self._metadata(c,row)
        tid=t["id"];t["playable"]=bool(t["available"] and not t["deleted"])
        t["series_id"]=None;t["season_number"]=None;t["episode_number"]=None;t["prev_episode_id"]=None;t["next_episode_id"]=None
        t["duration"]=0;t["duration_ms"]=0;t["play_title_id"]=tid
        if row["kind"]=="movie":
            d=self._duration_ms(c,row);t["duration_ms"]=d;t["duration"]=(d+999)//1000
            m=self._membership(c,tid)
            if m:
                t.update({"kind":"episode","series_id":m["series_id"],"season_number":m["season_number"],"episode_number":m["episode_number"],"season_id":m["season_id"]})
                ordered=[r["id"] for r in self._episode_rows(c,ctx,m["series_id"],admin)]
                if tid in ordered:
                    pos=ordered.index(tid);t["prev_episode_id"]=ordered[pos-1] if pos>0 else None;t["next_episode_id"]=ordered[pos+1] if pos+1<len(ordered) else None
        else:
            episodes=self._episode_rows(c,ctx,tid,admin)
            available_episodes=[e for e in episodes if self._allowed(c,ctx,e)]
            t["episode_count"]=len(episodes);t["season_count"]=len({e["season_id"] for e in episodes})
            t["duration_ms"]=sum(self._duration_ms(c,e) for e in episodes);t["duration"]=(t["duration_ms"]+999)//1000
            first=available_episodes[0] if available_episodes else None
            t["play_title_id"]=first["id"] if first else None;t["clip"]=first["clip"] if first else None;t["subtitle"]=None;t["subtitles"]=[]
            t["playable"]=bool(first)
            if details or admin:
                seasons=[]
                for season in c.execute("SELECT * FROM catalog_seasons WHERE series_id=? ORDER BY number",(tid,)):
                    es=[]
                    for ep in episodes:
                        if ep["season_id"]!=season["id"]:continue
                        obj=self._present(c,ctx,ep,admin,False)
                        obj.update({"title_id":ep["id"],"number":ep["episode_number"]});es.append(obj)
                    if es or admin:seasons.append({"id":season["id"],"series_id":tid,"number":season["number"],"title":season["title"],"episodes":es})
                t["seasons"]=seasons
        t["rating"]=self._rating(c,ctx["profile_id"],tid)
        base_state=self.state(c,ctx["profile_id"],tid);t.update(base_state)
        # AccountStore state may contain scalar profile rating; expose canonical aggregate shape.
        t["rating"]=self._rating(c,ctx["profile_id"],tid)
        if row["kind"]=="series":
            # Series watchlist/ratings use parent ID; resume uses actual episode states.
            if not admin:
                episodes=self._episode_rows(c,ctx,tid)
                progress_rows=[]
                for ep in episodes:
                    p=self.state(c,ctx["profile_id"],ep["id"]).get("progress")
                    if p and p.get("position_ms",0)>0:progress_rows.append((ep,p))
                if progress_rows:
                    ep,p=max(progress_rows,key=lambda x:x[1].get("updated",0))
                    if not p.get("completed"):
                        t["play_title_id"]=ep["id"];t["clip"]=ep["clip"];t["progress"]={**p,"episode_title_id":ep["id"]}
                    else:
                        order=[x["id"] for x in episodes];idx=order.index(ep["id"])
                        if idx+1<len(episodes):
                            t["play_title_id"]=episodes[idx+1]["id"];t["clip"]=episodes[idx+1]["clip"]
                            t["progress"]=None
        return t
    def catalog(self,token,query="",genre="",year="",kind="",actor="",sort="featured",limit=100,offset=0):
        query=_text(query,80,"Search",False).casefold()
        actor=_text(actor,80,"Actor or crew",False).casefold()
        genre=_text(genre,40,"Genre",False)
        if not isinstance(kind,str) or not isinstance(sort,str) or kind not in KIND_FILTERS or sort not in SORTS:fail(400,"filter","Unknown content kind or sort.")
        if year not in ("",None):
            if type(year) is str and re.fullmatch(r"\d{4}",year):year=int(year)
            year=_int(year,1888,2100,"Year")
        else:year=None
        limit=_int(limit,1,100,"Limit");offset=_int(offset,0,10000,"Offset")
        with self.connect() as c:
            c.execute("BEGIN");ctx=self.catalog_context(c,token)
            genres=[r["name"] for r in c.execute("SELECT name FROM catalog_genres ORDER BY name COLLATE NOCASE")]
            if genre and genre.casefold() not in {g.casefold() for g in genres}:fail(400,"genre","Unknown genre.")
            rows=c.execute("SELECT * FROM catalog_content WHERE available=1 AND deleted=0").fetchall()
            items=[]
            for row in rows:
                if not self._allowed(c,ctx,row):continue
                if row["kind"]=="series" and not self._episode_rows(c,ctx,row["id"]):continue
                t=self._present(c,ctx,row)
                if genre and genre.casefold() not in {g.casefold() for g in t["genres"]}:continue
                if year and t["year"]!=year:continue
                if kind and t["kind"]!=kind:continue
                if actor and not any(actor in p.casefold() for p in (t["cast"]+t["crew"])):continue
                searchable=" ".join([t["title"],t["description"],t["tagline"],str(t["year"]),*t["genres"],*t["cast"],*t["crew"]]+[x for local in t["localizations"].values() for x in local.values()]).casefold()
                if query and query not in searchable:continue
                items.append(t)
            def population(x):
                tid=x["id"]
                return c.execute("SELECT (SELECT COUNT(*) FROM ag_progress WHERE title_id=? AND position_ms>0)+(SELECT COUNT(*) FROM ag_watchlist WHERE title_id=?)+(SELECT COUNT(*) FROM ag_ratings WHERE title_id=?) AS n",(tid,tid,tid)).fetchone()["n"]
            keys={
              "featured":lambda t:(not t["featured"],-t["year"],t["title"].casefold()),
              "newest":lambda t:(-t["year"],-t["created"],t["title"].casefold()),
              "oldest":lambda t:(t["year"],t["title"].casefold()),
              "title":lambda t:(t["title"].casefold(),),
              "rating":lambda t:(-(t["rating"]["average"] or 0),-t["rating"]["count"],t["title"].casefold()),
              "popular":lambda t:(-population(t),not t["featured"],t["title"].casefold())}
            items.sort(key=keys[sort])
            out={"titles":items[offset:offset+limit],"genres":genres,"total":len(items),"limit":limit,"offset":offset,"years":sorted({t["year"] for t in items},reverse=True),"sort":sort}
            c.commit();return out
    def detail(self,token,tid):
        with self.connect() as c:
            c.execute("BEGIN");ctx=self.catalog_context(c,token);row=self._get_visible(c,ctx,tid)
            t=self._present(c,ctx,row,details=True)
            own=set(t["genres"]);similar=[]
            for other in c.execute("SELECT * FROM catalog_content WHERE id!=? AND available=1 AND deleted=0 ORDER BY featured DESC,year DESC,title",(tid,)):
                if not self._allowed(c,ctx,other):continue
                genres={r["genre"] for r in c.execute("SELECT genre FROM catalog_content_genres WHERE content_id=?",(other["id"],))}
                if not own&genres or (other["kind"]=="series" and not self._episode_rows(c,ctx,other["id"])):continue
                similar.append(self._present(c,ctx,other))
                if len(similar)>=6:break
            t["similar_ids"]=[x["id"] for x in similar];t["similar"]=similar;c.commit();return t
    def suggest(self,token,query):
        q=_text(query,80,"Search",False)
        if not q:
            # Protected even when suggestion is empty.
            with self.connect() as c:self.catalog_context(c,token)
            return {"titles":[]}
        r=self.catalog(token,query=q,sort="title",limit=8)
        return {"titles":[{key:t.get(key) for key in ("id","title","kind","year","genre","poster","play_title_id")} for t in r["titles"]]}
    def search_history(self,token):
        with self.connect() as c:
            ctx=self.catalog_context(c,token)
            return {"history":[dict(r) for r in c.execute("SELECT query,created FROM catalog_search_history WHERE profile_id=? ORDER BY created DESC,rowid DESC LIMIT 25",(ctx["profile_id"],))]}
    def search_record(self,token,query,profile_id):
        q=_text(query,80,"Search")
        with self.tx() as c:
            ctx=self.require_active_profile(c,token,profile_id);pid=ctx["profile_id"]
            c.execute("DELETE FROM catalog_search_history WHERE profile_id=? AND normalized=?",(pid,q.casefold()))
            c.execute("INSERT INTO catalog_search_history VALUES(?,?,?,?)",(pid,q,q.casefold(),self.now()))
            c.execute("""DELETE FROM catalog_search_history WHERE profile_id=? AND rowid NOT IN
                (SELECT rowid FROM catalog_search_history WHERE profile_id=? ORDER BY created DESC,rowid DESC LIMIT 25)""",(pid,pid))
            return {"ok":True,"history":[dict(r) for r in c.execute("SELECT query,created FROM catalog_search_history WHERE profile_id=? ORDER BY created DESC,rowid DESC",(pid,))]}
    def search_clear(self,token,profile_id):
        with self.tx() as c:
            ctx=self.require_active_profile(c,token,profile_id);c.execute("DELETE FROM catalog_search_history WHERE profile_id=?",(ctx["profile_id"],))
            return {"ok":True,"history":[]}
    def watchlist(self,token,tid,enabled,profile_id):
        _bool(enabled,"enabled")
        with self.tx() as c:
            ctx=self.require_active_profile(c,token,profile_id);row=self._get_visible(c,ctx,tid)
            self.watchlist_set(c,ctx,tid,enabled);return self._present(c,ctx,row,details=row["kind"]=="series")
    def rate(self,token,tid,value,profile_id):
        if value is not None:_int(value,1,5,"Rating")
        with self.tx() as c:
            ctx=self.require_active_profile(c,token,profile_id);row=self._get_visible(c,ctx,tid)
            self.rating_set(c,ctx,tid,value);return self._present(c,ctx,row,details=row["kind"]=="series")
    def like(self,token,tid,enabled,profile_id):
        _bool(enabled,"enabled");return self.rate(token,tid,5 if enabled else None,profile_id)
    def progress(self,token,tid,position_ms,completed,profile_id):
        _int(position_ms,0,86_400_000,"Position milliseconds");_bool(completed,"completed")
        with self.tx() as c:
            ctx=self.require_active_profile(c,token,profile_id);row=self._get_visible(c,ctx,tid)
            if row["kind"]!="movie":fail(422,"episode","Record progress for a playable movie or episode ID, not a series collection.")
            duration=self._duration_ms(c,row)
            if position_ms>duration:fail(422,"progress","Position exceeds actual clip duration.")
            if completed and position_ms<max(0,duration-300):fail(422,"progress","Completed position must reach the end.")
            self.progress_set(c,ctx,tid,position_ms,completed,duration);return self._present(c,ctx,row)
    def library(self,token):
        with self.connect() as c:
            c.execute("BEGIN");ctx=self.catalog_context(c,token);pid=ctx["profile_id"]
            queries={
              "watchlist":"SELECT t.* FROM catalog_content t JOIN ag_watchlist w ON w.title_id=t.id WHERE w.profile_id=? ORDER BY w.added DESC,t.title",
              "continue":"SELECT t.* FROM catalog_content t JOIN ag_progress p ON p.title_id=t.id WHERE p.profile_id=? AND p.completed=0 AND p.position_ms>0 ORDER BY p.updated DESC,t.title",
              "completed":"SELECT t.* FROM catalog_content t JOIN ag_progress p ON p.title_id=t.id WHERE p.profile_id=? AND p.completed=1 ORDER BY p.updated DESC,t.title",
              "recent":"SELECT t.* FROM catalog_content t JOIN ag_progress p ON p.title_id=t.id WHERE p.profile_id=? AND p.position_ms>0 ORDER BY p.updated DESC,t.title"}
            out={}
            for key,sql in queries.items():
                out[key]=[self._present(c,ctx,row) for row in c.execute(sql,(pid,)) if self._allowed(c,ctx,row) and (row["kind"]!="series" or self._episode_rows(c,ctx,row["id"]))]
            out["recently_watched"]=out["recent"];c.commit();return out
    def recommendations(self,token):
        with self.connect() as c:
            c.execute("BEGIN");ctx=self.catalog_context(c,token);pid=ctx["profile_id"];weights={};excluded=set()
            records=c.execute("""SELECT title_id,2 AS weight,0 AS finished FROM ag_watchlist WHERE profile_id=?
                 UNION ALL SELECT title_id,CASE WHEN rating>=4 THEN rating ELSE 0 END AS weight,0 AS finished FROM ag_ratings WHERE profile_id=?
                 UNION ALL SELECT title_id,CASE WHEN completed=1 THEN 3 ELSE 1 END AS weight,completed AS finished FROM ag_progress WHERE profile_id=? AND position_ms>0""",(pid,pid,pid))
            for r in records:
                if r["finished"]:excluded.add(r["title_id"])
                row=c.execute("SELECT * FROM catalog_content WHERE id=?",(r["title_id"],)).fetchone()
                if not self._allowed(c,ctx,row):continue
                for g in c.execute("SELECT genre FROM catalog_content_genres WHERE content_id=?",(r["title_id"],)):
                    weights[g["genre"]]=weights.get(g["genre"],0)+r["weight"]
            def pop(tid):
                return c.execute("SELECT (SELECT COUNT(*) FROM ag_progress WHERE title_id=? AND position_ms>0)+(SELECT COUNT(*) FROM ag_watchlist WHERE title_id=?) AS n",(tid,tid)).fetchone()["n"]
            scored=[]
            for row in c.execute("SELECT * FROM catalog_content WHERE available=1 AND deleted=0"):
                if row["id"] in excluded or not self._allowed(c,ctx,row) or (row["kind"]=="series" and not self._episode_rows(c,ctx,row["id"])):continue
                t=self._present(c,ctx,row);weight=sum(weights.get(g,0) for g in t["genres"])
                scored.append((weight,pop(t["id"]),t))
            scored.sort(key=lambda x:(-x[0],-x[1],not x[2]["featured"],-x[2]["year"],x[2]["title"].casefold()))
            chosen=scored[:8];personal=any(x[0]>0 for x in chosen)
            out={"personalized":personal,"reason":"Based on genres from this profile's saved, rated and watched original studies." if personal else "Editorial and actual viewing-popularity selection; no matching profile history yet.",
                 "genres":sorted({g for score,_,t in chosen if score>0 for g in t["genres"]}),"titles":[t for _,_,t in chosen]}
            c.commit();return out
    def authorize_media(self,token,path):
        # Prevent arbitrary path fetch, asset path aliases, and uncatalogued playback.
        with self.connect() as c:
            ctx=self.catalog_context(c,token)
            match=ASSET_RE.fullmatch(path) if isinstance(path,str) else None
            if not match or match[1] not in ("clips","subtitles"):fail(404,"media","Media not found.")
            kind=match[1]
            self._asset(c,path,kind)
            fields=("clip","trailer") if kind=="clips" else ("subtitle",)
            rows=c.execute("SELECT * FROM catalog_content WHERE "+" OR ".join(f"{f}=?" for f in fields),tuple(path for _ in fields)).fetchall()
            if not any(self._allowed(c,ctx,r) and (r["kind"]!="series" or self._episode_rows(c,ctx,r["id"])) for r in rows):
                fail(404,"media","Media is not available for this profile.")
            return self._asset_file(path,kind)
    def authorize_artwork(self,path):
        with self.connect() as c:
            m=ASSET_RE.fullmatch(path) if isinstance(path,str) else None
            if not m or m[1] not in ("posters","backdrops"):fail(404,"asset","Artwork not found.")
            self._asset(c,path,m[1]);return self._asset_file(path,m[1])
    def _catalog_audit(self,c,ctx,action,target):
        """Optional transactional audit hook implemented by the advanced mixin."""
        return None
    def admin_catalog(self,token):
        with self.connect() as c:
            ctx=self.catalog_context(c,token,require_admin=True)
            rows=c.execute("SELECT * FROM catalog_content WHERE deleted=0 ORDER BY title").fetchall()
            result={"titles":[self._present(c,ctx,r,admin=True) for r in rows if r["kind"]=="movie"],
                    "series":[self._present(c,ctx,r,admin=True,details=True) for r in rows if r["kind"]=="series"],
                    "genres":[r["name"] for r in c.execute("SELECT name FROM catalog_genres ORDER BY name COLLATE NOCASE")]}
            return result
    def admin_assets(self,token):
        with self.connect() as c:
            self.catalog_context(c,token,require_admin=True)
            return {kind:[r["path"] for r in c.execute("SELECT path FROM catalog_assets WHERE kind=? ORDER BY path",(kind,)) if (self.catalog_asset_root/r["path"]).is_file()] for kind in ASSET_EXT}
    def admin_stats(self,token):
        with self.connect() as c:
            self.catalog_context(c,token,require_admin=True)
            def n(sql):return c.execute(sql).fetchone()[0]
            return {"titles":n("SELECT COUNT(*) FROM catalog_content WHERE deleted=0"),
             "movies":n("SELECT COUNT(*) FROM catalog_content WHERE kind='movie' AND deleted=0 AND id NOT IN (SELECT title_id FROM catalog_episodes)"),
             "series":n("SELECT COUNT(*) FROM catalog_content WHERE kind='series' AND deleted=0"),
             "seasons":n("SELECT COUNT(*) FROM catalog_seasons"),
             "episodes":n("SELECT COUNT(*) FROM catalog_episodes"),
             "genres":n("SELECT COUNT(*) FROM catalog_genres"),
             "ratings":n("SELECT COUNT(*) FROM ag_ratings"),
             "available":n("SELECT COUNT(*) FROM catalog_content WHERE available=1 AND deleted=0"),
             "deleted":n("SELECT COUNT(*) FROM catalog_content WHERE deleted=1"),
             "media_assets":n("SELECT COUNT(*) FROM catalog_assets"),
             "users":n("SELECT COUNT(*) FROM ag_accounts"),"accounts":n("SELECT COUNT(*) FROM ag_accounts"),"profiles":n("SELECT COUNT(*) FROM ag_profiles"),"guests":n("SELECT COUNT(*) FROM ag_accounts WHERE guest=1"),"active_sessions":c.execute("SELECT COUNT(*) FROM ag_sessions WHERE expires>?",(self.now(),)).fetchone()[0],
             "playbacks":n("SELECT COUNT(*) FROM ag_progress WHERE position_ms>0"),"saved":n("SELECT COUNT(*) FROM ag_watchlist")}
    def _content_payload(self,obj,kind,editing=False):
        optional={"title","description","tagline","year","genres","genre","classification","cast","crew","poster","backdrop","featured","available","trailer","localizations"}
        if kind=="movie":optional|={"clip","subtitle","duration"}
        _body_fields(obj,("id",),optional)
        out=dict(obj)
        if "genre" in out:
            if "genres" in out and (not out["genres"] or not isinstance(out["genres"],list) or out["genre"]!=out["genres"][0]):fail(422,"genre","Primary genre and genre list conflict.")
            out.setdefault("genres",[out["genre"]]);out.pop("genre")
        if not editing:
            required={"title","description","year","genres","classification","poster","backdrop"}
            if kind=="movie":required.add("clip")
            if not required<=set(out):fail(422,"schema","Required title metadata or media fields are missing.")
        duration=out.pop("duration",None)
        return out,duration
    def admin_create_content(self,token,obj,kind):
        with self.tx() as c:
            ctx=self.catalog_context(c,token,require_admin=True);d,expected_duration=self._content_payload(obj,kind)
            d["kind"]=kind
            valid=self._insert_content(c,d)
            row=self._row(c,valid["id"])
            if expected_duration is not None and (kind!="movie" or type(expected_duration) is not int or expected_duration!=(self._duration_ms(c,row)+999)//1000):fail(422,"duration","Duration must match the registered clip; it is derived from the media.")
            key="series" if kind=="series" else "title"
            self._catalog_audit(c,ctx,"create_"+kind,row["id"])
            return {"ok":True,"id":row["id"],key:self._present(c,ctx,row,admin=True,details=True)}
    def admin_update_content(self,token,obj,kind):
        with self.tx() as c:
            ctx=self.catalog_context(c,token,require_admin=True);patch,expected_duration=self._content_payload(obj,kind,True)
            row=self._row(c,patch["id"])
            if row["kind"]!=kind:fail(404,"title","Content kind does not match this endpoint.")
            raw=self._metadata(c,row);raw.update(patch);raw["kind"]=kind;d=self._validate_content(c,raw)
            c.execute("""UPDATE catalog_content SET title=?,description=?,tagline=?,year=?,classification=?,poster=?,backdrop=?,clip=?,trailer=?,subtitle=?,featured=?,available=? WHERE id=?""",
                (d["title"],d["description"],d["tagline"],d["year"],d["classification"],d["poster"],d["backdrop"],d["clip"],d["trailer"],d["subtitle"],d["featured"],d["available"],d["id"]))
            self._write_metadata(c,d);updated=self._row(c,d["id"])
            if expected_duration is not None and (kind!="movie" or type(expected_duration) is not int or expected_duration!=(self._duration_ms(c,updated)+999)//1000):fail(422,"duration","Duration must match registered media.")
            key="series" if kind=="series" else "title"
            self._catalog_audit(c,ctx,"update_"+kind,d["id"])
            return {"ok":True,"id":d["id"],key:self._present(c,ctx,updated,admin=True,details=True)}
    def admin_delete_content(self,token,obj,kind):
        _body_fields(obj,("id",))
        with self.tx() as c:
            ctx=self.catalog_context(c,token,require_admin=True);row=self._row(c,obj["id"])
            if row["kind"]!=kind:fail(404,"title","Content kind does not match.")
            c.execute("UPDATE catalog_content SET deleted=1,available=0,featured=0 WHERE id=?",(row["id"],))
            if kind=="movie":c.execute("DELETE FROM catalog_episodes WHERE title_id=?",(row["id"],))
            else:c.execute("DELETE FROM catalog_seasons WHERE series_id=?",(row["id"],))
            self._catalog_audit(c,ctx,"archive_"+kind,row["id"])
            return {"ok":True,"id":row["id"],"archived":True}
    def _season(self,c,sid):
        _int(sid,1,2_147_483_647,"Season ID")
        row=c.execute("SELECT s.* FROM catalog_seasons s JOIN catalog_content t ON s.series_id=t.id WHERE s.id=? AND t.kind='series' AND t.deleted=0",(sid,)).fetchone()
        if not row:fail(404,"season","Season not found.")
        return row
    def admin_create_season(self,token,obj):
        _body_fields(obj,("series_id","number","title"))
        with self.tx() as c:
            ctx=self.catalog_context(c,token,require_admin=True);series=self._row(c,obj["series_id"])
            if series["kind"]!="series":fail(422,"series","Choose an existing series.")
            number=_int(obj["number"],1,99,"Season number");title=_text(obj["title"],100,"Season title")
            if c.execute("SELECT 1 FROM catalog_seasons WHERE series_id=? AND number=?",(series["id"],number)).fetchone():fail(409,"season_number","Season number already exists.")
            sid=c.execute("INSERT INTO catalog_seasons(series_id,number,title) VALUES(?,?,?)",(series["id"],number,title)).lastrowid
            self._catalog_audit(c,ctx,"create_season",str(sid))
            return {"ok":True,"id":sid,"season":{"id":sid,"series_id":series["id"],"number":number,"title":title,"episodes":[]}}
    def admin_update_season(self,token,obj):
        _body_fields(obj,("id",),("number","title"))
        with self.tx() as c:
            ctx=self.catalog_context(c,token,require_admin=True);row=self._season(c,obj["id"])
            n=_int(obj.get("number",row["number"]),1,99,"Season number");title=_text(obj.get("title",row["title"]),100,"Season title")
            if c.execute("SELECT 1 FROM catalog_seasons WHERE series_id=? AND number=? AND id!=?",(row["series_id"],n,row["id"])).fetchone():fail(409,"season_number","Season number already exists.")
            c.execute("UPDATE catalog_seasons SET number=?,title=? WHERE id=?",(n,title,row["id"]))
            self._catalog_audit(c,ctx,"update_season",str(row["id"]))
            return {"ok":True,"id":row["id"],"season":{"id":row["id"],"series_id":row["series_id"],"number":n,"title":title}}
    def admin_delete_season(self,token,obj):
        _body_fields(obj,("id",))
        with self.tx() as c:
            ctx=self.catalog_context(c,token,require_admin=True);row=self._season(c,obj["id"])
            c.execute("DELETE FROM catalog_seasons WHERE id=?",(row["id"],));self._catalog_audit(c,ctx,"delete_season",str(row["id"]));return {"ok":True,"id":row["id"],"episodes_detached":True}
    def _episode(self,c,title_id):
        _identifier(title_id)
        r=c.execute("SELECT * FROM catalog_episodes WHERE title_id=?",(title_id,)).fetchone()
        if not r:fail(404,"episode","Episode not found.")
        return r
    def admin_create_episode(self,token,obj):
        _body_fields(obj,("season_id","title_id","number"))
        with self.tx() as c:
            ctx=self.catalog_context(c,token,require_admin=True);row=self._row(c,obj["title_id"]);season=self._season(c,obj["season_id"])
            if row["kind"]!="movie":fail(422,"episode","Choose a playable original study, not another series.")
            n=_int(obj["number"],1,999,"Episode number")
            if c.execute("SELECT 1 FROM catalog_episodes WHERE title_id=?",(row["id"],)).fetchone():fail(409,"episode_exists","One original study can belong to only one season.")
            if c.execute("SELECT 1 FROM catalog_episodes WHERE season_id=? AND number=?",(season["id"],n)).fetchone():fail(409,"episode_number","Episode number already exists.")
            # Existing movies may be draft; publishing still requires unique media.
            c.execute("INSERT INTO catalog_episodes VALUES(?,?,?)",(row["id"],season["id"],n))
            ep=self._present(c,ctx,row,admin=True);ep.update({"title_id":row["id"],"number":n})
            self._catalog_audit(c,ctx,"create_episode",row["id"])
            return {"ok":True,"id":row["id"],"episode":ep}
    def admin_update_episode(self,token,obj):
        _body_fields(obj,("title_id",),("season_id","number"))
        with self.tx() as c:
            ctx=self.catalog_context(c,token,require_admin=True);old=self._episode(c,obj["title_id"]);row=self._row(c,obj["title_id"])
            season=self._season(c,obj.get("season_id",old["season_id"]));n=_int(obj.get("number",old["number"]),1,999,"Episode number")
            if c.execute("SELECT 1 FROM catalog_episodes WHERE season_id=? AND number=? AND title_id!=?",(season["id"],n,row["id"])).fetchone():fail(409,"episode_number","Episode number already exists.")
            c.execute("UPDATE catalog_episodes SET season_id=?,number=? WHERE title_id=?",(season["id"],n,row["id"]))
            ep=self._present(c,ctx,row,admin=True);ep.update({"title_id":row["id"],"number":n})
            self._catalog_audit(c,ctx,"update_episode",row["id"])
            return {"ok":True,"id":row["id"],"episode":ep}
    def admin_delete_episode(self,token,obj):
        _body_fields(obj,("title_id",))
        with self.tx() as c:
            ctx=self.catalog_context(c,token,require_admin=True);row=self._episode(c,obj["title_id"])
            c.execute("DELETE FROM catalog_episodes WHERE title_id=?",(row["title_id"],))
            self._catalog_audit(c,ctx,"detach_episode",row["title_id"])
            return {"ok":True,"id":row["title_id"],"detached":True}
    def _genre_name(self,name):
        name=_text(name,40,"Genre")
        if not GENRE_RE.fullmatch(name):fail(422,"genre","Genre name contains unsupported characters.")
        return name
    def admin_create_genre(self,token,obj):
        _body_fields(obj,("name",))
        with self.tx() as c:
            ctx=self.catalog_context(c,token,require_admin=True);name=self._genre_name(obj["name"])
            if c.execute("SELECT 1 FROM catalog_genres WHERE name=?",(name,)).fetchone():fail(409,"genre","Genre already exists.")
            c.execute("INSERT INTO catalog_genres VALUES(?)",(name,));self._catalog_audit(c,ctx,"create_genre",name);return {"ok":True,"name":name}
    def admin_update_genre(self,token,obj):
        _body_fields(obj,("name","new_name"))
        with self.tx() as c:
            ctx=self.catalog_context(c,token,require_admin=True);name=self._genre_name(obj["name"]);new=self._genre_name(obj["new_name"])
            row=c.execute("SELECT name FROM catalog_genres WHERE name=?",(name,)).fetchone()
            if not row:fail(404,"genre","Genre not found.")
            if row["name"].casefold()==new.casefold():
                if row["name"]!=new:fail(422,"genre","Choose a different genre name, not only case.")
                return {"ok":True,"name":new}
            if c.execute("SELECT 1 FROM catalog_genres WHERE name=?",(new,)).fetchone():fail(409,"genre","Genre already exists.")
            c.execute("UPDATE catalog_genres SET name=? WHERE name=?",(new,row["name"]));self._catalog_audit(c,ctx,"rename_genre",new);return {"ok":True,"name":new}
    def admin_delete_genre(self,token,obj):
        _body_fields(obj,("name",))
        with self.tx() as c:
            ctx=self.catalog_context(c,token,require_admin=True);name=self._genre_name(obj["name"])
            if c.execute("SELECT 1 FROM catalog_content_genres WHERE genre=?",(name,)).fetchone():fail(409,"genre_in_use","Genre is assigned to content; remove it from content first.")
            if not c.execute("DELETE FROM catalog_genres WHERE name=?",(name,)).rowcount:fail(404,"genre","Genre not found.")
            self._catalog_audit(c,ctx,"delete_genre",name)
            return {"ok":True,"name":name}
    def admin_upload_artwork(self,token,obj):
        _body_fields(obj,("kind","name","data"))
        with self.connect() as c:self.catalog_context(c,token,require_admin=True)
        kind=obj["kind"]
        if kind not in ("posters","backdrops"):fail(422,"asset","Only poster/backdrop JPEG uploads are supported.")
        name=_identifier(obj["name"],"Artwork filename stem")
        if len(name)>40:fail(422,"asset","Artwork filename stem must be at most 40 characters.")
        raw=obj["data"]
        if not isinstance(raw,str) or len(raw)>1_500_000:fail(413,"asset","JPEG upload is too large (max ~1.1 MB).")
        try:data=base64.b64decode(raw,validate=True)
        except (ValueError,binascii.Error):fail(422,"asset","Send base64 JPEG bytes.")
        if len(data)>1_125_000 or not data.startswith(b"\xff\xd8"):fail(422,"asset","Expected a bounded JPEG.")
        try:
            from PIL import Image
            with Image.open(io.BytesIO(data)) as im:
                w,h=im.size
                if im.format!="JPEG" or not (64<=w<=5000 and 64<=h<=5000 and w*h<=12_000_000):fail(422,"asset","JPEG dimensions must be 64–5000 pixels and at most 12 megapixels.")
                im.verify()
            with Image.open(io.BytesIO(data)) as im:
                im.load();out=io.BytesIO();im.convert("RGB").save(out,format="JPEG",quality=88,optimize=True)
                cleaned=out.getvalue()
        except APIError:raise
        except ImportError:fail(503,"image_processing","Install free Pillow locally to enable validated artwork upload.")
        except Exception:fail(422,"asset","Invalid or unreadable JPEG.")
        if len(cleaned)>2_000_000:fail(413,"asset","Processed JPEG exceeds local upload size.")
        import secrets
        filename=f"{name}-{secrets.token_hex(5)}.jpg";rel=f"{kind}/{filename}";dest=self.catalog_asset_root/rel
        if dest.parent.is_symlink() or not dest.parent.resolve().is_relative_to(self.catalog_asset_root) or not dest.parent.is_dir():fail(422,"asset","Invalid local artwork directory.")
        created=False
        try:
            with self.tx() as c:
                ctx=self.catalog_context(c,token,require_admin=True)
                with dest.open("xb") as f:created=True;f.write(cleaned)
                self._register_asset(c,rel,kind)
                self._catalog_audit(c,ctx,"upload_artwork",rel)
            return {"ok":True,"path":rel,"kind":kind,"bytes":len(cleaned)}
        except BaseException:
            if created:
                try:dest.unlink()
                except OSError:pass
            raise

def _query(raw,allowed):
    try:result=parse_qs(raw,keep_blank_values=True,max_num_fields=len(allowed))
    except ValueError:fail(400,"query","Invalid query.")
    if not set(result)<=set(allowed) or any(len(v)!=1 for v in result.values()):fail(400,"query","Unknown or duplicate query parameter.")
    return {k:v[0] for k,v in result.items()}
def _query_int(value,default):
    if value is None:return default
    if not re.fullmatch(r"\d{1,6}",value):fail(400,"query","Invalid integer query parameter.")
    return int(value)
def handle_catalog_route(handler,method,path,query,token):
    """HTTP dispatcher; return True only when handled. Host performs auth/CSRF/origin checks."""
    store=handler.server.store
    if method in ("GET","HEAD"):
        if path in ("/api/catalog","/api/search"):
            q=_query(query,("q","genre","year","kind","actor","sort","limit","offset"))
            handler.reply(200,store.catalog(token,q.get("q",""),q.get("genre",""),q.get("year",""),q.get("kind",""),q.get("actor",""),
                q.get("sort","featured"),_query_int(q.get("limit"),100),_query_int(q.get("offset"),0)));return True
        m=re.fullmatch(r"/api/(?:titles|series|episodes)/([a-z0-9-]{1,60})",path)
        if m:
            _query(query,())
            result=store.detail(token,m[1])
            if path.startswith("/api/series/") and result["kind"]!="series":fail(404,"series","Series not found.")
            if path.startswith("/api/episodes/") and result["kind"]!="episode":fail(404,"episode","Episode not found.")
            handler.reply(200,result);return True
        if path in ("/api/search/suggest","/api/search/suggestions"):
            q=_query(query,("q",));handler.reply(200,store.suggest(token,q.get("q","")));return True
        get_routes={"/api/search/history":store.search_history,"/api/library":store.library,"/api/recommendations":store.recommendations,
            "/api/admin/catalog":store.admin_catalog,"/api/admin/assets":store.admin_assets,"/api/admin/stats":store.admin_stats}
        if path in get_routes:
            _query(query,());handler.reply(200,get_routes[path](token));return True
    if method=="POST":
        if path in ("/api/watchlist","/api/like","/api/progress","/api/ratings","/api/rate","/api/search/history","/api/search/history/clear"):
            obj=handler.body();_query(query,())
            if path=="/api/watchlist":
                _body_fields(obj,("title_id","enabled","profile_id"));r=store.watchlist(token,obj["title_id"],obj["enabled"],obj["profile_id"])
            elif path=="/api/like":
                _body_fields(obj,("title_id","enabled","profile_id"));r=store.like(token,obj["title_id"],obj["enabled"],obj["profile_id"])
            elif path=="/api/progress":
                _body_fields(obj,("title_id","position_ms","completed","profile_id"));r=store.progress(token,obj["title_id"],obj["position_ms"],obj["completed"],obj["profile_id"])
            elif path in ("/api/ratings","/api/rate"):
                _body_fields(obj,("title_id","profile_id"),("value","rating"))
                if ("value" in obj)==("rating" in obj):fail(422,"rating","Specify exactly one rating value, or null to clear.")
                r=store.rate(token,obj["title_id"],obj.get("value",obj.get("rating")),obj["profile_id"])
            elif path=="/api/search/history":
                _body_fields(obj,("query","profile_id"));r=store.search_record(token,obj["query"],obj["profile_id"])
            else:
                _body_fields(obj,("profile_id",));r=store.search_clear(token,obj["profile_id"])
            handler.reply(200,r);return True
        cpath=re.fullmatch(r"/api/admin/(titles|series)(?:/(update|delete))?",path)
        if cpath:
            _query(query,());obj=handler.body();kind="movie" if cpath[1]=="titles" else "series";action=cpath[2]
            operation=store.admin_update_content if action=="update" else store.admin_delete_content if action=="delete" else store.admin_create_content
            handler.reply(201 if action is None else 200,operation(token,obj,kind));return True
        direct={"/api/admin/seasons":(201,store.admin_create_season),"/api/admin/seasons/update":(200,store.admin_update_season),"/api/admin/seasons/delete":(200,store.admin_delete_season),
          "/api/admin/episodes":(201,store.admin_create_episode),"/api/admin/episodes/update":(200,store.admin_update_episode),"/api/admin/episodes/delete":(200,store.admin_delete_episode),
          "/api/admin/genres":(201,store.admin_create_genre),"/api/admin/genres/update":(200,store.admin_update_genre),"/api/admin/genres/delete":(200,store.admin_delete_genre)}
        if path in direct:
            _query(query,());status,operation=direct[path];handler.reply(status,operation(token,handler.body()));return True
        if path=="/api/admin/artwork/upload":
            _query(query,())
            # Authorize before continuing to a larger bounded request body.
            with store.connect() as c:store.catalog_context(c,token,require_admin=True)
            obj=handler.body(max_bytes=BODY_LIMIT)
            handler.reply(201,store.admin_upload_artwork(token,obj));return True
    return False
