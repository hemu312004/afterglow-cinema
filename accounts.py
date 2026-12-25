"""Afterglow account/profile/session persistence. Python stdlib + SQLite.

No network requests or email delivery. Guest workspaces expire; persistent
accounts own their profiles and viewing state independently of sessions.
"""
from __future__ import annotations
import argparse, getpass, hashlib, hmac, json, re, secrets, sqlite3, time, unicodedata
from contextlib import contextmanager
from pathlib import Path

SESSION_TTL=24*3600; GUEST_TTL=2*3600
MAX_PROFILES=5; MAX_SESSIONS_PER_ACCOUNT=8; MAX_GUESTS=100; MAX_ACCOUNTS=1000
MAX_STATE_ROWS=2000; PBKDF2_ROUNDS=600_000; SCHEMA_VERSION=2
TOKEN_RE=re.compile(r"[0-9a-f]{64}\Z"); RECOVERY_RE=re.compile(r"[A-Za-z0-9_-]{43}\Z")
USERNAME_RE=re.compile(r"[A-Za-z][A-Za-z0-9_-]{2,31}\Z")
DEMO_USER="viewer"; DEMO_PASSWORD="afterglow-demo"
ALLOWED_PROFILE_COLORS={"violet","cyan","amber","red","blue","green","rainbow"}
ALLOWED_PROFILE_NAMES={"Alex","Riley","Guest","Avery","Sky","Nova","Quinn","River","Morgan","Jordan","Sam","Junior"}
LANGUAGES={"auto","original","en","ja","es","fr","de","hi","te","ko","zh"}
SUBTITLES={"off","auto","en","ja","es","fr","de","hi","te","ko","zh"}

class APIError(Exception):
    def __init__(self,status,code,message):self.status=status;self.code=code;super().__init__(message)
def fail(status,code,message):raise APIError(status,code,message)
def digest(token):return hashlib.sha256(token.encode("ascii")).hexdigest()
def password_hash(password,salt,rounds=PBKDF2_ROUNDS):return hashlib.pbkdf2_hmac("sha256",password.encode("utf-8"),salt,rounds)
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
CREATE TABLE IF NOT EXISTS ag_account_migrations (
 version INTEGER PRIMARY KEY, applied INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS ag_accounts(
 id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL UNIQUE COLLATE NOCASE,
 role TEXT NOT NULL DEFAULT 'viewer' CHECK(role IN ('viewer','admin')),
 guest INTEGER NOT NULL DEFAULT 0 CHECK(guest IN (0,1)),
 disabled INTEGER NOT NULL DEFAULT 0 CHECK(disabled IN (0,1)),
 salt BLOB, password_hash BLOB, rounds INTEGER, recovery_hash TEXT,
 created INTEGER NOT NULL, expires INTEGER,
 CHECK((guest=1 AND role='viewer' AND salt IS NULL AND password_hash IS NULL AND rounds IS NULL AND recovery_hash IS NULL AND expires IS NOT NULL)
 OR (guest=0 AND salt IS NOT NULL AND password_hash IS NOT NULL AND rounds>=600000 AND recovery_hash IS NOT NULL AND expires IS NULL))
);
CREATE TABLE IF NOT EXISTS ag_profiles(
 id INTEGER PRIMARY KEY AUTOINCREMENT, account_id INTEGER NOT NULL REFERENCES ag_accounts(id) ON DELETE CASCADE,
 name TEXT NOT NULL, name_key TEXT NOT NULL, color TEXT NOT NULL, kids INTEGER NOT NULL DEFAULT 0 CHECK(kids IN (0,1)),
 reduce_motion INTEGER NOT NULL DEFAULT 0 CHECK(reduce_motion IN (0,1)),
 subtitles TEXT NOT NULL DEFAULT 'off',audio_language TEXT NOT NULL DEFAULT 'original',
 autoplay_next INTEGER NOT NULL DEFAULT 1 CHECK(autoplay_next IN (0,1)),
 created INTEGER NOT NULL, UNIQUE(account_id,name_key), UNIQUE(account_id,id)
);
CREATE TABLE IF NOT EXISTS ag_sessions(
 session_id TEXT PRIMARY KEY, account_id INTEGER NOT NULL REFERENCES ag_accounts(id) ON DELETE CASCADE,
 active_profile INTEGER NOT NULL REFERENCES ag_profiles(id) ON DELETE RESTRICT,
 csrf_token TEXT NOT NULL, created INTEGER NOT NULL, expires INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS ag_sessions_account ON ag_sessions(account_id,expires);
CREATE INDEX IF NOT EXISTS ag_accounts_expiry ON ag_accounts(guest,expires);
CREATE TABLE IF NOT EXISTS ag_auth_limits (
 bucket INTEGER PRIMARY KEY,attempts INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS ag_watchlist(
 profile_id INTEGER NOT NULL REFERENCES ag_profiles(id) ON DELETE CASCADE,
 title_id TEXT NOT NULL,added INTEGER NOT NULL,PRIMARY KEY(profile_id,title_id)
);
CREATE TABLE IF NOT EXISTS ag_ratings(
 profile_id INTEGER NOT NULL REFERENCES ag_profiles(id) ON DELETE CASCADE,
 title_id TEXT NOT NULL,rating INTEGER NOT NULL CHECK(rating BETWEEN 1 AND 5),updated INTEGER NOT NULL,
 PRIMARY KEY(profile_id,title_id)
);
CREATE TABLE IF NOT EXISTS ag_progress(
 profile_id INTEGER NOT NULL REFERENCES ag_profiles(id) ON DELETE CASCADE,
 title_id TEXT NOT NULL,position_ms INTEGER NOT NULL CHECK(position_ms>=0),
 completed INTEGER NOT NULL CHECK(completed IN (0,1)),updated INTEGER NOT NULL,
 PRIMARY KEY(profile_id,title_id)
);
"""

def normalize_username(value):
    if not isinstance(value,str) or not USERNAME_RE.fullmatch(value):
        fail(422,"username","Username must be 3–32 ASCII characters; start with a letter, use letters/numbers/_/-.")
    return value

def validate_password(value):
    if not isinstance(value,str) or not 12<=len(value)<=128 or any(unicodedata.category(c).startswith("C") for c in value):
        fail(422,"password","Password must contain 12–128 characters with no control characters.")
    return value

def validate_login_password(value):
    if not isinstance(value,str) or len(value)>128 or any(unicodedata.category(c).startswith("C") for c in value):
        fail(422,"credentials","Invalid username or password.")
    return value

def normalize_profile(name):
    if not isinstance(name,str):fail(422,"profile_name","Enter a profile name.")
    name=unicodedata.normalize("NFC",name.strip())
    if not 1<=len(name)<=24 or len(name.encode("utf-8","surrogatepass"))>96 or any(unicodedata.category(c).startswith("C") for c in name):
        fail(422,"profile_name","Profile name must contain 1–24 characters without controls.")
    return name,name.casefold()

def boolval(value,field):
    if type(value)is not bool:fail(422,"invalid_"+field,field+" must be true or false.")
    return int(value)

def valid_pid(pid):
    if type(pid)is not int or not 1<=pid<=2**53-1:fail(422,"profile","Invalid profile ID.")
    return pid

def valid_tid(title_id):
    if not isinstance(title_id,str) or not re.fullmatch(r"[a-z0-9-]{1,60}",title_id):fail(404,"title","Title not found.")
    return title_id

class AccountStore:
    def __init__(self,path,clock=time.time,allow_demo_login=False):
        self.path=str(path);self.clock=clock;self.allow_demo_login=allow_demo_login
        with self.connect() as c:
            c.execute("PRAGMA journal_mode=WAL")
            # Isolated migration namespace, intentionally does not touch legacy demo tables.
            if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='ag_account_migrations'").fetchone():
                previous=c.execute("SELECT MAX(version) FROM ag_account_migrations").fetchone()[0]
                if previous is not None and previous>SCHEMA_VERSION:fail(503,"schema","Unsupported newer account database schema.")
            c.executescript("BEGIN IMMEDIATE;\n"+SCHEMA+"\nCOMMIT;")
        with self.tx() as c:
            columns={r["name"] for r in c.execute("PRAGMA table_info(ag_accounts)")}
            if "disabled" not in columns:
                c.execute("ALTER TABLE ag_accounts ADD COLUMN disabled INTEGER NOT NULL DEFAULT 0 CHECK(disabled IN (0,1))")
            for v in range(1,SCHEMA_VERSION+1):
                c.execute("INSERT OR IGNORE INTO ag_account_migrations(version,applied) VALUES(?,?)",(v,self.now()))
    @contextmanager
    def connect(self):
        c=sqlite3.connect(self.path,timeout=5,isolation_level=None);c.row_factory=sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON");c.execute("PRAGMA busy_timeout=5000")
        try:yield c
        finally:c.close()
    @contextmanager
    def tx(self):
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            try:yield c;c.commit()
            except BaseException:c.rollback();raise
    def now(self):return int(self.clock())
    def cleanup(self,c):
        now=self.now()
        c.execute("DELETE FROM ag_sessions WHERE expires<=?",(now,))
        # Sessions referencing guest profiles may still exist only if a bad prior schema;
        # remove those sessions before cascading the guest account deletion.
        c.execute("DELETE FROM ag_sessions WHERE account_id IN (SELECT id FROM ag_accounts WHERE guest=1 AND expires<=?)",(now,))
        c.execute("DELETE FROM ag_accounts WHERE guest=1 AND expires<=?",(now,))
    def throttle(self,max_per_minute=24):
        bucket=self.now()//60
        # Commit rate consumption even when a later auth operation fails.
        with self.tx() as c:
            c.execute("DELETE FROM ag_auth_limits WHERE bucket<?",(bucket-1,))
            row=c.execute("SELECT attempts FROM ag_auth_limits WHERE bucket=?",(bucket,)).fetchone()
            if row and row[0]>=max_per_minute:fail(429,"auth_throttle","Too many account attempts. Try again in a minute.")
            c.execute("INSERT INTO ag_auth_limits(bucket,attempts) VALUES(?,1) ON CONFLICT(bucket) DO UPDATE SET attempts=attempts+1",(bucket,))
    def auth(self,c,token):
        if not isinstance(token,str) or not TOKEN_RE.fullmatch(token):fail(401,"login_required","Sign in or start a demo workspace.")
        row=c.execute("""SELECT s.*,a.username,a.role,a.guest,a.expires AS account_expires FROM ag_sessions s
            JOIN ag_accounts a ON a.id=s.account_id JOIN ag_profiles p ON p.id=s.active_profile AND p.account_id=s.account_id
            WHERE s.session_id=? AND s.expires>? AND a.disabled=0 AND (a.expires IS NULL OR a.expires>?)""",(digest(token),self.now(),self.now())).fetchone()
        if not row:fail(401,"session_expired","Session expired. Sign in again.")
        return row
    def check_csrf(self,token,csrf):
        with self.connect() as c:
            session=self.auth(c,token)
            if not isinstance(csrf,str) or not TOKEN_RE.fullmatch(csrf) or not hmac.compare_digest(session["csrf_token"],csrf):
                fail(403,"csrf","Invalid request token. Refresh and retry.")
    def me_data(self,c,s):
        profiles=[]
        for r in c.execute("SELECT id,name,color,kids,reduce_motion,subtitles,audio_language,autoplay_next FROM ag_profiles WHERE account_id=? ORDER BY id",(s["account_id"],)):
            p=dict(r)
            for key in ("kids","reduce_motion","autoplay_next"):p[key]=bool(p[key])
            profiles.append(p)
        return {"username":"Guest" if s["guest"] else s["username"],"account_id":s["account_id"],"role":s["role"],
                "guest":bool(s["guest"]),"demo":bool(s["guest"]),"profiles":profiles,"active_profile":s["active_profile"],
                "expires":s["expires"],"csrf_token":s["csrf_token"],"avatar_colors":sorted(ALLOWED_PROFILE_COLORS),
                "alias_options":sorted(ALLOWED_PROFILE_NAMES),"max_profiles":MAX_PROFILES,
                "subtitle_options":sorted(SUBTITLES),"audio_language_options":sorted(LANGUAGES)}
    def me(self,token):
        with self.connect() as c:
            c.execute("BEGIN")
            result=self.me_data(c,self.auth(c,token));c.commit();return result
    def new_session(self,c,account_id,old_token=None):
        self.cleanup(c)
        if isinstance(old_token,str) and TOKEN_RE.fullmatch(old_token):
            c.execute("DELETE FROM ag_sessions WHERE session_id=?",(digest(old_token),))
        account=c.execute("SELECT * FROM ag_accounts WHERE id=?",(account_id,)).fetchone()
        if not account or account["disabled"]:fail(401,"credentials","Account unavailable.")
        profile=c.execute("SELECT id FROM ag_profiles WHERE account_id=? ORDER BY id LIMIT 1",(account_id,)).fetchone()
        if not profile:fail(409,"profile","Account has no profiles.")
        # Revoke older sessions when reaching per-account bound, retain most recent.
        c.execute("""DELETE FROM ag_sessions WHERE session_id IN
                   (SELECT session_id FROM ag_sessions WHERE account_id=? ORDER BY created DESC,session_id DESC LIMIT -1 OFFSET ?)""",
                   (account_id,MAX_SESSIONS_PER_ACCOUNT-1))
        token=secrets.token_hex(32);csrf=secrets.token_hex(32);expiry=self.now()+SESSION_TTL
        if account["expires"] is not None:expiry=min(expiry,account["expires"])
        c.execute("INSERT INTO ag_sessions(session_id,account_id,active_profile,csrf_token,created,expires) VALUES(?,?,?,?,?,?)",
                  (digest(token),account_id,profile["id"],csrf,self.now(),expiry))
        return token,self.me_data(c,self.auth(c,token))
    def insert_profile(self,c,account_id,name,color,kids=False):
        normalized,key=normalize_profile(name)
        if not isinstance(color,str) or color not in ALLOWED_PROFILE_COLORS:fail(422,"profile_color","Choose an available avatar color.")
        if c.execute("SELECT count(*) FROM ag_profiles WHERE account_id=?",(account_id,)).fetchone()[0]>=MAX_PROFILES:
            fail(409,"profile_limit","Maximum five profiles.")
        try:return c.execute("INSERT INTO ag_profiles(account_id,name,name_key,color,kids,created) VALUES(?,?,?,?,?,?)",
                             (account_id,normalized,key,color,boolval(kids,"kids"),self.now())).lastrowid
        except sqlite3.IntegrityError:fail(409,"profile_name_taken","Another profile already uses that name.")
    def add_account(self,c,username,password,role):
        username=normalize_username(username);password=validate_password(password)
        if username.lower() in ("viewer","guest","demo") or username.lower().startswith("guest_"):
            fail(422,"username_reserved","Choose a different username.")
        if role not in ("viewer","admin"):fail(422,"role","Invalid account role.")
        if role=="viewer" and username.lower() in ("admin","administrator","root","system"):
            fail(422,"username_reserved","Choose a different username.")
        if c.execute("SELECT count(*) FROM ag_accounts WHERE guest=0").fetchone()[0]>=MAX_ACCOUNTS:fail(429,"account_limit","Account capacity reached.")
        salt=secrets.token_bytes(24);ph=password_hash(password,salt);code=secrets.token_urlsafe(32)
        try:uid=c.execute("INSERT INTO ag_accounts(username,role,guest,salt,password_hash,rounds,recovery_hash,created) VALUES(?,?,0,?,?,?,?,?)",
                          (username,role,salt,ph,PBKDF2_ROUNDS,digest(code),self.now())).lastrowid
        except sqlite3.IntegrityError:fail(409,"username_taken","Username unavailable.")
        self.insert_profile(c,uid,"Main","violet")
        return uid,code
    def signup(self,username,password,old_token=None):
        self.throttle()
        with self.tx() as c:
            self.cleanup(c);uid,code=self.add_account(c,username,password,"viewer")
            token,me=self.new_session(c,uid,old_token);me["recovery_code"]=code;return token,me
    def guest(self,old_token=None):
        self.throttle()
        with self.tx() as c:
            self.cleanup(c)
            # Replacing an existing guest destroys its old temporary workspace rather than retaining it.
            if isinstance(old_token,str) and TOKEN_RE.fullmatch(old_token):
                current=c.execute("SELECT a.id FROM ag_sessions s JOIN ag_accounts a ON a.id=s.account_id WHERE s.session_id=? AND a.guest=1",(digest(old_token),)).fetchone()
                if current:
                    c.execute("DELETE FROM ag_sessions WHERE account_id=?",(current["id"],));c.execute("DELETE FROM ag_accounts WHERE id=?",(current["id"],))
            if c.execute("SELECT count(*) FROM ag_accounts WHERE guest=1").fetchone()[0]>=MAX_GUESTS:fail(429,"guest_limit","Demo capacity reached. Try again later.")
            name="guest_"+secrets.token_hex(16)
            uid=c.execute("INSERT INTO ag_accounts(username,role,guest,created,expires) VALUES(?,'viewer',1,?,?)",(name,self.now(),self.now()+GUEST_TTL)).lastrowid
            for alias,color,kids in [("Alex","blue",False),("Riley","amber",False),("Junior","rainbow",True)]:self.insert_profile(c,uid,alias,color,kids)
            return self.new_session(c,uid,old_token)
    def login(self,username,password,old_token=None):
        if self.allow_demo_login and username==DEMO_USER and password==DEMO_PASSWORD:return self.guest(old_token)
        self.throttle()
        username=normalize_username(username);password=validate_login_password(password)
        with self.connect() as c:row=c.execute("SELECT * FROM ag_accounts WHERE username=? COLLATE NOCASE AND guest=0 AND disabled=0",(username,)).fetchone()
        salt=row["salt"] if row else bytes(24);stored=row["password_hash"] if row else bytes(32);rounds=row["rounds"] if row else PBKDF2_ROUNDS
        provided=password_hash(password,salt,rounds)
        if not hmac.compare_digest(provided,stored) or row is None:fail(401,"credentials","Invalid username or password.")
        with self.tx() as c:
            # A concurrent reset/rotation cannot permit stale passwords to open a new session.
            current=c.execute("SELECT password_hash FROM ag_accounts WHERE id=? AND disabled=0",(row["id"],)).fetchone()
            if not current or not hmac.compare_digest(current["password_hash"],provided):fail(401,"credentials","Invalid username or password.")
            return self.new_session(c,row["id"],old_token)
    def logout(self,token):
        if not isinstance(token,str) or not TOKEN_RE.fullmatch(token):return False
        with self.tx() as c:
            session=c.execute("SELECT s.account_id,a.guest FROM ag_sessions s JOIN ag_accounts a ON a.id=s.account_id WHERE session_id=?",(digest(token),)).fetchone()
            if not session:return False
            c.execute("DELETE FROM ag_sessions WHERE session_id=?",(digest(token),))
            if session["guest"]:
                c.execute("DELETE FROM ag_sessions WHERE account_id=?",(session["account_id"],));c.execute("DELETE FROM ag_accounts WHERE id=?",(session["account_id"],))
            return True
    def create_admin(self,username,password):
        with self.tx() as c:
            self.cleanup(c);uid,code=self.add_account(c,username,password,"admin")
            return {"account_id":uid,"username":username,"recovery_code":code}
    def recover(self,username,recovery_code,new_password):
        self.throttle();username=normalize_username(username);new_password=validate_password(new_password)
        if not isinstance(recovery_code,str) or not RECOVERY_RE.fullmatch(recovery_code):fail(422,"recovery","Use the previously saved recovery code.")
        new_salt=secrets.token_bytes(24);new_hash=password_hash(new_password,new_salt);replacement=secrets.token_urlsafe(32)
        with self.tx() as c:
            row=c.execute("SELECT id,recovery_hash FROM ag_accounts WHERE username=? COLLATE NOCASE AND guest=0 AND disabled=0",(username,)).fetchone()
            expected=row["recovery_hash"] if row else "0"*64
            if not hmac.compare_digest(expected,digest(recovery_code)) or not row:fail(401,"recovery","Invalid username or recovery code.")
            c.execute("UPDATE ag_accounts SET salt=?,password_hash=?,rounds=?,recovery_hash=? WHERE id=?",(new_salt,new_hash,PBKDF2_ROUNDS,digest(replacement),row["id"]))
            c.execute("DELETE FROM ag_sessions WHERE account_id=?",(row["id"],))
            return {"ok":True,"recovery_code":replacement}
    def verify_current(self,c,uid,password):
        password=validate_login_password(password);row=c.execute("SELECT * FROM ag_accounts WHERE id=? AND guest=0",(uid,)).fetchone()
        if row is None or not hmac.compare_digest(password_hash(password,row["salt"],row["rounds"]),row["password_hash"]):fail(401,"credentials","Invalid current password.")
        return row
    def rotate_recovery(self,token,current_password):
        self.throttle()
        with self.tx() as c:
            s=self.auth(c,token)
            if s["guest"]:fail(403,"guest","Guest workspaces do not have recovery codes.")
            self.verify_current(c,s["account_id"],current_password)
            code=secrets.token_urlsafe(32);c.execute("UPDATE ag_accounts SET recovery_hash=? WHERE id=?",(digest(code),s["account_id"]))
            return {"ok":True,"recovery_code":code}
    def change_password(self,token,current_password,new_password):
        self.throttle();new_password=validate_password(new_password)
        with self.tx() as c:
            s=self.auth(c,token)
            if s["guest"]:fail(403,"guest","Guest workspaces do not have passwords.")
            self.verify_current(c,s["account_id"],current_password)
            salt=secrets.token_bytes(24);ph=password_hash(new_password,salt);code=secrets.token_urlsafe(32)
            c.execute("UPDATE ag_accounts SET salt=?,password_hash=?,rounds=?,recovery_hash=? WHERE id=?",(salt,ph,PBKDF2_ROUNDS,digest(code),s["account_id"]))
            c.execute("DELETE FROM ag_sessions WHERE account_id=?",(s["account_id"],))
            tok,me=self.new_session(c,s["account_id"]);me["recovery_code"]=code;return tok,me
    def select_profile(self,token,pid):
        valid_pid(pid)
        with self.tx() as c:
            s=self.auth(c,token)
            if not c.execute("SELECT 1 FROM ag_profiles WHERE id=? AND account_id=?",(pid,s["account_id"])).fetchone():fail(404,"profile","Profile not found.")
            c.execute("UPDATE ag_sessions SET active_profile=? WHERE session_id=?",(pid,s["session_id"]))
            return self.me_data(c,self.auth(c,token))
    def create_profile(self,token,name,color,kids=False):
        with self.tx() as c:
            s=self.auth(c,token)
            if s["guest"] and (not isinstance(name,str) or name not in ALLOWED_PROFILE_NAMES):fail(422,"profile_alias","Choose a fictional demo alias.")
            self.insert_profile(c,s["account_id"],name,color,kids)
            return self.me_data(c,s)
    def update_profile(self,token,pid,name,color,kids=None):
        valid_pid(pid);name,key=normalize_profile(name)
        if not isinstance(color,str) or color not in ALLOWED_PROFILE_COLORS:fail(422,"profile_color","Choose an available avatar color.")
        with self.tx() as c:
            s=self.auth(c,token);p=c.execute("SELECT * FROM ag_profiles WHERE id=? AND account_id=?",(pid,s["account_id"])).fetchone()
            if not p:fail(404,"profile","Profile not found.")
            if s["guest"] and name not in ALLOWED_PROFILE_NAMES:fail(422,"profile_alias","Choose a fictional demo alias.")
            k=p["kids"] if kids is None else boolval(kids,"kids")
            try:c.execute("UPDATE ag_profiles SET name=?,name_key=?,color=?,kids=? WHERE account_id=? AND id=?",(name,key,color,k,s["account_id"],pid))
            except sqlite3.IntegrityError:fail(409,"profile_name_taken","Another profile already uses that name.")
            return self.me_data(c,s)
    def delete_profile(self,token,pid):
        valid_pid(pid)
        with self.tx() as c:
            s=self.auth(c,token)
            if not c.execute("SELECT 1 FROM ag_profiles WHERE account_id=? AND id=?",(s["account_id"],pid)).fetchone():fail(404,"profile","Profile not found.")
            fallback=c.execute("SELECT id FROM ag_profiles WHERE account_id=? AND id<>? ORDER BY id LIMIT 1",(s["account_id"],pid)).fetchone()
            if not fallback:fail(409,"last_profile","Keep at least one profile.")
            # Every active session follows an account-owned fallback before delete/cascade.
            c.execute("UPDATE ag_sessions SET active_profile=? WHERE account_id=? AND active_profile=?",(fallback["id"],s["account_id"],pid))
            c.execute("DELETE FROM ag_profiles WHERE account_id=? AND id=?",(s["account_id"],pid))
            return self.me_data(c,self.auth(c,token))
    def settings(self,token,profile_id,reduce_motion,subtitles=None,audio_language=None,autoplay_next=None):
        motion=boolval(reduce_motion,"reduce_motion")
        if subtitles is not None and (not isinstance(subtitles,str) or subtitles not in SUBTITLES):fail(422,"subtitles","Unsupported subtitle preference.")
        if audio_language is not None and (not isinstance(audio_language,str) or audio_language not in LANGUAGES):fail(422,"audio_language","Unsupported language preference.")
        autoplay=None if autoplay_next is None else boolval(autoplay_next,"autoplay_next")
        with self.tx() as c:
            ctx=self.require_active_profile(c,token,profile_id)
            c.execute("""UPDATE ag_profiles SET reduce_motion=?,subtitles=COALESCE(?,subtitles),
                audio_language=COALESCE(?,audio_language),autoplay_next=COALESCE(?,autoplay_next) WHERE id=? AND account_id=?""",
                (motion,subtitles,audio_language,autoplay,ctx["profile_id"],ctx["account_id"]))
            return self.me_data(c,self.auth(c,token))
    def catalog_context(self,c,token,require_admin=False):
        s=self.auth(c,token)
        p=c.execute("SELECT kids FROM ag_profiles WHERE id=? AND account_id=?",(s["active_profile"],s["account_id"])).fetchone()
        if not p:fail(409,"profile_changed","Select an active profile.")
        if require_admin and (s["role"]!="admin" or s["guest"] or p["kids"]):fail(403,"admin_required","Administrator access is required.")
        return {"account_id":s["account_id"],"profile_id":s["active_profile"],"role":s["role"],"kids":bool(p["kids"])}
    def require_active_profile(self,c,token,profile_id):
        valid_pid(profile_id);ctx=self.catalog_context(c,token)
        if ctx["profile_id"]!=profile_id:fail(409,"profile_changed","Profile changed. Refresh before editing.")
        return ctx
    def state(self,c,profile_id,title_id):
        valid_pid(profile_id);valid_tid(title_id)
        in_watchlist=bool(c.execute("SELECT 1 FROM ag_watchlist WHERE profile_id=? AND title_id=?",(profile_id,title_id)).fetchone())
        r=c.execute("SELECT rating FROM ag_ratings WHERE profile_id=? AND title_id=?",(profile_id,title_id)).fetchone()
        p=c.execute("SELECT position_ms,completed,updated FROM ag_progress WHERE profile_id=? AND title_id=?",(profile_id,title_id)).fetchone()
        return {"in_watchlist":in_watchlist,"rating":r["rating"] if r else None,"liked":bool(r and r["rating"]==5),
                "progress":{"position_ms":p["position_ms"],"completed":bool(p["completed"]),"updated":p["updated"]} if p else None}
    def bound_state(self,c,table,pid,tid):
        if table not in ("ag_watchlist","ag_ratings","ag_progress"):raise ValueError("Unknown state table")
        if not c.execute(f"SELECT 1 FROM {table} WHERE profile_id=? AND title_id=?",(pid,tid)).fetchone() and c.execute(f"SELECT COUNT(*) FROM {table} WHERE profile_id=?",(pid,)).fetchone()[0]>=MAX_STATE_ROWS:
            fail(409,"state_limit","Viewing state limit reached.")
    def watchlist_set(self,c,ctx,title_id,enabled):
        tid=valid_tid(title_id);pid=ctx["profile_id"];boolval(enabled,"enabled")
        if enabled:
            self.bound_state(c,"ag_watchlist",pid,tid);c.execute("INSERT OR IGNORE INTO ag_watchlist(profile_id,title_id,added) VALUES(?,?,?)",(pid,tid,self.now()))
        else:c.execute("DELETE FROM ag_watchlist WHERE profile_id=? AND title_id=?",(pid,tid))
        return self.state(c,pid,tid)
    def rating_set(self,c,ctx,title_id,rating):
        tid=valid_tid(title_id);pid=ctx["profile_id"]
        if rating is None:c.execute("DELETE FROM ag_ratings WHERE profile_id=? AND title_id=?",(pid,tid))
        else:
            if type(rating)is not int or not 1<=rating<=5:fail(422,"rating","Rating must be an integer from 1–5 or null.")
            self.bound_state(c,"ag_ratings",pid,tid)
            c.execute("INSERT INTO ag_ratings VALUES(?,?,?,?) ON CONFLICT(profile_id,title_id) DO UPDATE SET rating=excluded.rating,updated=excluded.updated",(pid,tid,rating,self.now()))
        return self.state(c,pid,tid)
    def progress_set(self,c,ctx,title_id,position_ms,completed,duration_ms):
        tid=valid_tid(title_id);pid=ctx["profile_id"]
        if type(position_ms)is not int or type(duration_ms)is not int or duration_ms<=0 or not 0<=position_ms<=duration_ms:
            fail(422,"progress","Position must be a nonnegative integer within media duration.")
        complete=boolval(completed,"completed")
        if complete and position_ms<max(0,duration_ms-300):fail(422,"progress","Completion must reach the clip ending.")
        self.bound_state(c,"ag_progress",pid,tid)
        c.execute("""INSERT INTO ag_progress VALUES(?,?,?,?,?) ON CONFLICT(profile_id,title_id) DO UPDATE SET
                  position_ms=excluded.position_ms,completed=excluded.completed,updated=excluded.updated""",(pid,tid,position_ms,complete,self.now()))
        return self.state(c,pid,tid)
    def clear_history(self,token,profile_id):
        with self.tx() as c:
            ctx=self.require_active_profile(c,token,profile_id)
            c.execute("DELETE FROM ag_progress WHERE profile_id=?",(ctx["profile_id"],))
            return {"ok":True}

    def admin_users_data(self,c):
        users=[]
        for r in c.execute("""SELECT a.id,a.username,a.role,a.guest,a.disabled,a.created,a.expires,
                (SELECT COUNT(*) FROM ag_sessions s WHERE s.account_id=a.id AND s.expires>?) AS active_sessions
                FROM ag_accounts a ORDER BY a.role,a.created,a.id""",(self.now(),)):
            entry=dict(r)
            entry["guest"]=bool(entry["guest"]);entry["disabled"]=bool(entry["disabled"])
            if entry["guest"]:entry["username"]="Guest"
            entry["profiles"]=[{**dict(p),"kids":bool(p["kids"])} for p in c.execute("SELECT id,name,color,kids FROM ag_profiles WHERE account_id=? ORDER BY id",(entry["id"],))]
            users.append(entry)
        return {"users":users}
    def admin_users(self,token):
        with self.tx() as c:
            self.catalog_context(c,token,require_admin=True);self.cleanup(c);return self.admin_users_data(c)
    def admin_target(self,c,account_id):
        if type(account_id)is not int or account_id<1:fail(422,"account","Invalid account ID.")
        row=c.execute("SELECT id,role,guest,disabled FROM ag_accounts WHERE id=?",(account_id,)).fetchone()
        if not row:fail(404,"account","Account not found.")
        if row["role"]=="admin":fail(403,"admin_target","Administrator accounts cannot be managed here.")
        return row
    def admin_status(self,token,account_id,disabled):
        value=boolval(disabled,"disabled")
        with self.tx() as c:
            self.catalog_context(c,token,require_admin=True);self.admin_target(c,account_id)
            c.execute("UPDATE ag_accounts SET disabled=? WHERE id=?",(value,account_id))
            if value:c.execute("DELETE FROM ag_sessions WHERE account_id=?",(account_id,))
            return self.admin_users_data(c)
    def admin_revoke(self,token,account_id):
        with self.tx() as c:
            self.catalog_context(c,token,require_admin=True);self.admin_target(c,account_id)
            c.execute("DELETE FROM ag_sessions WHERE account_id=?",(account_id,))
            return self.admin_users_data(c)
    def admin_update_profile(self,token,account_id,profile_id,name,color,kids):
        valid_pid(profile_id);name,key=normalize_profile(name);k=boolval(kids,"kids")
        if not isinstance(color,str) or color not in ALLOWED_PROFILE_COLORS:fail(422,"profile_color","Choose an available avatar color.")
        with self.tx() as c:
            self.catalog_context(c,token,require_admin=True);target=self.admin_target(c,account_id)
            if target["guest"] and name not in ALLOWED_PROFILE_NAMES:fail(422,"profile_alias","Choose a fictional demo alias.")
            if not c.execute("SELECT 1 FROM ag_profiles WHERE id=? AND account_id=?",(profile_id,account_id)).fetchone():fail(404,"profile","Profile not found.")
            try:c.execute("UPDATE ag_profiles SET name=?,name_key=?,color=?,kids=? WHERE id=? AND account_id=?",(name,key,color,k,profile_id,account_id))
            except sqlite3.IntegrityError:fail(409,"profile_name_taken","Another profile already uses that name.")
            return self.admin_users_data(c)
    def admin_delete_profile(self,token,account_id,profile_id):
        valid_pid(profile_id)
        with self.tx() as c:
            self.catalog_context(c,token,require_admin=True);self.admin_target(c,account_id)
            if not c.execute("SELECT 1 FROM ag_profiles WHERE id=? AND account_id=?",(profile_id,account_id)).fetchone():fail(404,"profile","Profile not found.")
            other=c.execute("SELECT id FROM ag_profiles WHERE account_id=? AND id<>? ORDER BY id LIMIT 1",(account_id,profile_id)).fetchone()
            if not other:fail(409,"last_profile","Keep at least one profile.")
            c.execute("UPDATE ag_sessions SET active_profile=? WHERE account_id=? AND active_profile=?",(other["id"],account_id,profile_id))
            c.execute("DELETE FROM ag_profiles WHERE id=? AND account_id=?",(profile_id,account_id))
            return self.admin_users_data(c)
    def admin_account_stats(self,c):
        now=self.now()
        return {"accounts":c.execute("SELECT count(*) FROM ag_accounts WHERE guest=0").fetchone()[0],
                "guests":c.execute("SELECT count(*) FROM ag_accounts WHERE guest=1 AND expires>?",(now,)).fetchone()[0],
                "profiles":c.execute("SELECT count(*) FROM ag_profiles").fetchone()[0],
                "active_sessions":c.execute("SELECT count(*) FROM ag_sessions WHERE expires>?",(now,)).fetchone()[0]}

def cli():
    parser=argparse.ArgumentParser(description="Provision an Afterglow administrator in the selected local DB; no default credentials.")
    parser.add_argument("--db",required=True,type=Path)
    sub=parser.add_subparsers(dest="command",required=True)
    p=sub.add_parser("create-admin");p.add_argument("username")
    args=parser.parse_args()
    first=getpass.getpass("New administrator password (12–128 characters): ")
    if first!=getpass.getpass("Repeat administrator password: "):
        raise SystemExit("Passwords do not match.")
    store=AccountStore(args.db)
    try:result=store.create_admin(args.username,first)
    except APIError as error:raise SystemExit(str(error))
    print(f"Administrator account created: {result['username']}.")
    print("Save this one-time recovery code securely offline. It is not emailed:")
    print(result["recovery_code"])
if __name__=="__main__":cli()
