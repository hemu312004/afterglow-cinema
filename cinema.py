"""SQLite catalog, hashed demo login, isolated session workspaces, and watch state."""
from __future__ import annotations
import hashlib, hmac, json, re, secrets, sqlite3, time
from contextlib import contextmanager
from pathlib import Path

ROOT=Path(__file__).resolve().parent
DEMO_USER="viewer"
DEMO_PASSWORD="afterglow-demo"
SESSION_TTL=24*3600
MAX_SESSIONS=100
PBKDF2_ROUNDS=210_000
GENRES={"Thriller","Drama","Sci-Fi","Adventure","Mystery"}
TOKEN_RE=re.compile(r"[0-9a-f]{64}\Z")

class APIError(Exception):
    def __init__(self,status,code,message):self.status=status;self.code=code;super().__init__(message)
def fail(status,code,message):raise APIError(status,code,message)
def digest(token):return hashlib.sha256(token.encode()).hexdigest()
def password_hash(password,salt):return hashlib.pbkdf2_hmac("sha256",password.encode(),salt,PBKDF2_ROUNDS)
def strict_json(text):
    def pairs(items):
        result={}
        for key,val in items:
            if key in result:raise ValueError("Duplicate JSON key")
            result[key]=val
        return result
    def invalid(_):raise ValueError("Invalid JSON constant")
    return json.loads(text,object_pairs_hook=pairs,parse_constant=invalid)

SCHEMA="""
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS titles (
 id TEXT PRIMARY KEY, title TEXT NOT NULL, genre TEXT NOT NULL, year INTEGER NOT NULL, description TEXT NOT NULL,
 tagline TEXT NOT NULL,duration INTEGER NOT NULL CHECK(duration>0),poster TEXT NOT NULL, backdrop TEXT NOT NULL,
 clip TEXT NOT NULL,featured INTEGER NOT NULL CHECK(featured IN (0,1)));
CREATE TABLE IF NOT EXISTS credentials (
 username TEXT PRIMARY KEY,salt BLOB NOT NULL,password_hash BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS sessions (
 id TEXT PRIMARY KEY,username TEXT NOT NULL REFERENCES credentials(username),created INTEGER NOT NULL,expires INTEGER NOT NULL,
 active_profile INTEGER);
CREATE TABLE IF NOT EXISTS profiles (
 id INTEGER PRIMARY KEY AUTOINCREMENT,session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
 name TEXT NOT NULL,color TEXT NOT NULL,UNIQUE(session_id,name),UNIQUE(session_id,id));
CREATE TABLE IF NOT EXISTS watchlist (
 session_id TEXT NOT NULL,profile_id INTEGER NOT NULL,title_id TEXT NOT NULL REFERENCES titles(id),added INTEGER NOT NULL,
 PRIMARY KEY(session_id,profile_id,title_id),
 FOREIGN KEY(session_id,profile_id) REFERENCES profiles(session_id,id) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS progress (
 session_id TEXT NOT NULL,profile_id INTEGER NOT NULL,title_id TEXT NOT NULL REFERENCES titles(id),
 position_ms INTEGER NOT NULL CHECK(position_ms>=0),completed INTEGER NOT NULL CHECK(completed IN (0,1)),updated INTEGER NOT NULL,
 PRIMARY KEY(session_id,profile_id,title_id),
 FOREIGN KEY(session_id,profile_id) REFERENCES profiles(session_id,id) ON DELETE CASCADE);
"""
ALLOWED_PROFILE_COLORS={"violet","cyan","amber","red","blue","green","rainbow"}
ALLOWED_PROFILE_NAMES={"Alex","Riley","Guest","Avery","Sky","Nova","Quinn","River","Morgan","Jordan","Sam","Junior"}
class Store:
    def __init__(self,path,clock=time.time):
        self.path=str(path);self.clock=clock
        catalog=json.loads((ROOT/"catalog.json").read_text())
        with self.connect() as c:
            c.execute("PRAGMA journal_mode=WAL");c.executescript(SCHEMA)
        with self.tx() as c:
            for t in catalog:
                c.execute("""INSERT OR IGNORE INTO titles VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                          (t["id"],t["title"],t["genre"],t["year"],t["description"],t["tagline"],t["duration"],t["poster"],t["backdrop"],t["clip"],int(t["featured"])))
            if not c.execute("SELECT 1 FROM credentials WHERE username=?",(DEMO_USER,)).fetchone():
                salt=secrets.token_bytes(24)
                c.execute("INSERT INTO credentials VALUES(?,?,?)",(DEMO_USER,salt,password_hash(DEMO_PASSWORD,salt)))
    @contextmanager
    def connect(self):
        c=sqlite3.connect(self.path,timeout=5,isolation_level=None);c.row_factory=sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
        try:yield c
        finally:c.close()
    @contextmanager
    def tx(self):
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            try:yield c;c.commit()
            except BaseException:c.rollback();raise
    def now(self):return int(self.clock())
    def auth(self,c,token):
        if not isinstance(token,str) or not TOKEN_RE.fullmatch(token):fail(401,"login_required","Start a demo session first.")
        row=c.execute("SELECT * FROM sessions WHERE id=? AND expires>?",(digest(token),self.now())).fetchone()
        if not row:fail(401,"session_expired","This demo session has expired. Sign in again.")
        return row
    def me_data(self,c,session):
        profiles=[dict(r) for r in c.execute("SELECT id,name,color FROM profiles WHERE session_id=? ORDER BY id",(session["id"],))]
        return {"username":session["username"],"profiles":profiles,"active_profile":session["active_profile"],"expires":session["expires"],"demo":True,"alias_options":sorted(ALLOWED_PROFILE_NAMES),"avatar_colors":sorted(ALLOWED_PROFILE_COLORS),"max_profiles":5}
    def login(self,username,password):
        if not isinstance(username,str) or not isinstance(password,str) or len(username)>64 or len(password)>128:
            fail(400,"credentials","Enter the provided fictional demo credentials.")
        with self.connect() as c:
            row=c.execute("SELECT * FROM credentials WHERE username=?",(username,)).fetchone()
        salt=row["salt"] if row else b"invalid-local-user-salt-24"
        expected=row["password_hash"] if row else bytes(32)
        if not hmac.compare_digest(password_hash(password,salt),expected) or not row:
            fail(401,"credentials","Invalid demo credentials.")
        token=secrets.token_hex(32);sid=digest(token);now=self.now()
        with self.tx() as c:
            c.execute("DELETE FROM sessions WHERE expires<=?",(now,))
            if c.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]>=MAX_SESSIONS:
                fail(429,"session_limit","Local demo session limit reached. Log out of unused sessions.")
            c.execute("INSERT INTO sessions(id,username,created,expires,active_profile) VALUES(?,?,?,?,NULL)",(sid,username,now,now+SESSION_TTL))
            ids=[]
            for name,color in [("Alex","blue"),("Riley","amber"),("Guest","red"),("Junior","rainbow")]:
                ids.append(c.execute("INSERT INTO profiles(session_id,name,color) VALUES(?,?,?)",(sid,name,color)).lastrowid)
            c.execute("UPDATE sessions SET active_profile=? WHERE id=?",(ids[0],sid))
            return token,self.me_data(c,c.execute("SELECT * FROM sessions WHERE id=?",(sid,)).fetchone())
    def me(self,token):
        with self.connect() as c:return self.me_data(c,self.auth(c,token))
    def logout(self,token):
        if not isinstance(token,str) or not TOKEN_RE.fullmatch(token):return False
        with self.tx() as c:return bool(c.execute("DELETE FROM sessions WHERE id=?",(digest(token),)).rowcount)
    def select_profile(self,token,pid):
        if type(pid) is not int or pid<1:fail(422,"profile","Invalid profile.")
        with self.tx() as c:
            s=self.auth(c,token)
            if not c.execute("SELECT 1 FROM profiles WHERE id=? AND session_id=?",(pid,s["id"])).fetchone():fail(404,"profile","Profile not found in this session.")
            c.execute("UPDATE sessions SET active_profile=? WHERE id=?",(pid,s["id"]))
            return self.me_data(c,c.execute("SELECT * FROM sessions WHERE id=?",(s["id"],)).fetchone())
    def create_profile(self,token,name,color):
        if not isinstance(name,str) or name not in ALLOWED_PROFILE_NAMES:
            fail(422,"profile_alias","Choose one fictional demo alias.")
        if not isinstance(color,str) or color not in ALLOWED_PROFILE_COLORS:
            fail(422,"profile_color","Choose an available fictional avatar color.")
        with self.tx() as c:
            session=self.auth(c,token);sid=session["id"]
            if c.execute("SELECT 1 FROM profiles WHERE session_id=? AND name=?",(sid,name)).fetchone():
                fail(409,"profile_name_taken","Another fictional profile already uses that alias.")
            if c.execute("SELECT COUNT(*) FROM profiles WHERE session_id=?",(sid,)).fetchone()[0]>=5:
                fail(409,"profile_limit","Five fictional profiles is the maximum.")
            c.execute("INSERT INTO profiles(session_id,name,color) VALUES(?,?,?)",(sid,name,color))
            return self.me_data(c,session)
    def update_profile(self,token,pid,name,color):
        if type(pid) is not int or pid<1 or not isinstance(name,str) or name not in ALLOWED_PROFILE_NAMES:
            fail(422,"profile_alias","Choose one fictional demo alias.")
        if not isinstance(color,str) or color not in ALLOWED_PROFILE_COLORS:
            fail(422,"profile_color","Choose an available fictional avatar color.")
        with self.tx() as c:
            s=self.auth(c,token)
            if not c.execute("SELECT 1 FROM profiles WHERE id=? AND session_id=?",(pid,s["id"])).fetchone():
                fail(404,"profile","Profile not found in this session.")
            if c.execute("SELECT 1 FROM profiles WHERE session_id=? AND name=? AND id!=?",(s["id"],name,pid)).fetchone():
                fail(409,"profile_name_taken","Another fictional profile already uses that alias.")
            c.execute("UPDATE profiles SET name=?,color=? WHERE session_id=? AND id=?",(name,color,s["id"],pid))
            return self.me_data(c,s)
    def recommendations(self,token):
        """Transparent genre affinity from this demo profile's actual activity; no AI."""
        with self.connect() as c:
            c.execute("BEGIN");s=self.auth(c,token);args=(s["id"],s["active_profile"])
            weights={}
            for r in c.execute("SELECT t.genre FROM titles t JOIN watchlist w ON t.id=w.title_id WHERE w.session_id=? AND w.profile_id=?",args):
                weights[r["genre"]]=weights.get(r["genre"],0)+2
            for r in c.execute("SELECT t.genre,p.completed FROM titles t JOIN progress p ON t.id=p.title_id WHERE p.session_id=? AND p.profile_id=? AND p.position_ms>0",args):
                weights[r["genre"]]=weights.get(r["genre"],0)+(2 if r["completed"] else 1)
            candidates=c.execute("""SELECT t.* FROM titles t WHERE t.id NOT IN
                (SELECT title_id FROM progress WHERE session_id=? AND profile_id=? AND completed=1)
                ORDER BY featured DESC,year DESC,title""",args).fetchall()
            matching=[r for r in candidates if weights.get(r["genre"],0)>0]
            matching.sort(key=lambda r:(-weights[r["genre"]],-r["year"],r["title"]))
            chosen=matching[:6] if matching else candidates[:6]
            result={"personalized":bool(matching),"reason":"Based on genres in your actual saved and viewed demo studies." if matching else "Editorial selection: no matching activity yet.",
                    "genres":sorted({r["genre"] for r in matching[:6]}),"titles":[self.present(c,s,r) for r in chosen]}
            c.commit();return result
    def title_row(self,c,tid):
        if not isinstance(tid,str) or not re.fullmatch(r"[a-z0-9-]{1,60}",tid):fail(404,"title","Title not found.")
        row=c.execute("SELECT * FROM titles WHERE id=?",(tid,)).fetchone()
        if not row:fail(404,"title","Title not found.")
        return row
    def present(self,c,s,row):
        t=dict(row);t["featured"]=bool(t["featured"])
        pid=s["active_profile"];sid=s["id"]
        t["in_watchlist"]=bool(c.execute("SELECT 1 FROM watchlist WHERE session_id=? AND profile_id=? AND title_id=?",(sid,pid,t["id"])).fetchone())
        p=c.execute("SELECT position_ms,completed,updated FROM progress WHERE session_id=? AND profile_id=? AND title_id=?",(sid,pid,t["id"])).fetchone()
        t["progress"]={"position_ms":p["position_ms"],"completed":bool(p["completed"]),"updated":p["updated"]} if p else None
        return t
    def catalog(self,token,query="",genre=""):
        if not isinstance(query,str) or len(query)>80 or (genre and genre not in GENRES):fail(400,"filter","Invalid genre or search.")
        with self.connect() as c:
            c.execute("BEGIN");s=self.auth(c,token)
            rows=c.execute("""SELECT * FROM titles WHERE (?='' OR genre=?) AND
              (?='' OR instr(lower(title),lower(?))>0 OR instr(lower(description),lower(?))>0 OR instr(lower(genre),lower(?))>0)
              ORDER BY featured DESC,year DESC,title""",(genre,genre,query,query,query,query)).fetchall()
            out={"titles":[self.present(c,s,r) for r in rows],"genres":sorted(GENRES)}
            c.commit();return out
    def detail(self,token,tid):
        with self.connect() as c:
            s=self.auth(c,token);return self.present(c,s,self.title_row(c,tid))
    def watchlist(self,token,tid,enabled,profile_id):
        if type(enabled) is not bool:fail(422,"watchlist","enabled must be boolean.")
        with self.tx() as c:
            s=self.auth(c,token);row=self.title_row(c,tid);sid=s["id"];pid=s["active_profile"]
            if type(profile_id) is not int or profile_id!=pid:fail(409,"profile_changed","Profile changed in another tab. Refresh before editing.")
            if enabled:c.execute("INSERT OR IGNORE INTO watchlist VALUES(?,?,?,?)",(sid,pid,tid,self.now()))
            else:c.execute("DELETE FROM watchlist WHERE session_id=? AND profile_id=? AND title_id=?",(sid,pid,tid))
            return self.present(c,s,row)
    def progress(self,token,tid,position_ms,completed,profile_id):
        if type(position_ms) is not int or position_ms<0 or type(completed) is not bool:
            fail(422,"progress","Position must be a nonnegative integer in milliseconds; completed must be boolean.")
        with self.tx() as c:
            s=self.auth(c,token);row=self.title_row(c,tid);duration=row["duration"]*1000
            if type(profile_id) is not int or profile_id!=s["active_profile"]:fail(409,"profile_changed","Profile changed in another tab. Refresh before saving.")
            if position_ms>duration:fail(422,"progress","Position exceeds the original demo clip duration.")
            if completed and position_ms<duration-300:fail(422,"progress","Completed position must reach the clip's end.")
            c.execute("""INSERT INTO progress(session_id,profile_id,title_id,position_ms,completed,updated) VALUES(?,?,?,?,?,?)
               ON CONFLICT(session_id,profile_id,title_id) DO UPDATE SET position_ms=excluded.position_ms,
               completed=excluded.completed,updated=excluded.updated""",(s["id"],s["active_profile"],tid,position_ms,int(completed),self.now()))
            return self.present(c,s,row)
    def library(self,token):
        with self.connect() as c:
            c.execute("BEGIN");s=self.auth(c,token);params=(s["id"],s["active_profile"])
            saved=c.execute("SELECT t.* FROM titles t JOIN watchlist w ON t.id=w.title_id WHERE w.session_id=? AND w.profile_id=? ORDER BY w.added DESC,t.title",params).fetchall()
            resume=c.execute("SELECT t.* FROM titles t JOIN progress p ON t.id=p.title_id WHERE p.session_id=? AND p.profile_id=? AND p.completed=0 AND p.position_ms>0 ORDER BY p.updated DESC,t.title",params).fetchall()
            done=c.execute("SELECT t.* FROM titles t JOIN progress p ON t.id=p.title_id WHERE p.session_id=? AND p.profile_id=? AND p.completed=1 ORDER BY p.updated DESC,t.title",params).fetchall()
            out={"watchlist":[self.present(c,s,r) for r in saved],"continue":[self.present(c,s,r) for r in resume],"completed":[self.present(c,s,r) for r in done]}
            c.commit();return out
