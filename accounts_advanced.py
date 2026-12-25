"""Advanced Afterglow account management, simulated memberships, devices and PIN.

Isolated phase 2; imports unchanged baseline accounts.py. User-owned data is
scoped to account IDs. No email sending, payment collection or actual billing.
"""
from __future__ import annotations
import calendar, hashlib,hmac,re,secrets,unicodedata,sqlite3
from contextvars import ContextVar
from datetime import datetime,timezone
from accounts import (AccountStore,APIError,fail,digest,password_hash,PBKDF2_ROUNDS,
                      TOKEN_RE,ALLOWED_PROFILE_NAMES,ALLOWED_PROFILE_COLORS,MAX_PROFILES,
                      boolval,valid_pid,normalize_profile,normalize_username,validate_login_password)

ADV_VERSION=2
_DEVICE_LABEL=ContextVar('afterglow_device_label', default='Browser session')
LOCALES={"en","ja","hi","te","es","fr","de","ko","zh"}
PLANS={
 "starter":{"id":"starter","name":"Starter demo","max_quality":480,"max_devices":4,"offline":False,"monthly_demo_minor":0,"annual_demo_minor":0},
 "standard":{"id":"standard","name":"Standard demo","max_quality":720,"max_devices":5,"offline":True,"monthly_demo_minor":899,"annual_demo_minor":8999},
 "premium":{"id":"premium","name":"Premium demo","max_quality":1080,"max_devices":8,"offline":True,"monthly_demo_minor":1399,"annual_demo_minor":13999}
}
# Price fields are illustrative simulated USD cents, never charged. Device limits
# bound active signed-in sessions; no real hardware/device-attestation claim.
SCHEMA="""
CREATE TABLE IF NOT EXISTS ag_advanced_migrations(version INTEGER PRIMARY KEY,applied INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS ag_account_details(
 account_id INTEGER PRIMARY KEY REFERENCES ag_accounts(id) ON DELETE CASCADE,
 display_name TEXT NOT NULL DEFAULT '',email TEXT NOT NULL DEFAULT '',
 locale TEXT NOT NULL DEFAULT 'en',notify_news INTEGER NOT NULL DEFAULT 0 CHECK(notify_news IN(0,1)),
 notify_security INTEGER NOT NULL DEFAULT 1 CHECK(notify_security IN(0,1)),
 history_enabled INTEGER NOT NULL DEFAULT 1 CHECK(history_enabled IN(0,1)),
 pin_salt BLOB,pin_hash BLOB,pin_rounds INTEGER,
 CHECK((pin_salt IS NULL AND pin_hash IS NULL AND pin_rounds IS NULL) OR
 (pin_salt IS NOT NULL AND pin_hash IS NOT NULL AND pin_rounds>=600000))
);
CREATE TABLE IF NOT EXISTS ag_profile_ui(
 profile_id INTEGER PRIMARY KEY REFERENCES ag_profiles(id) ON DELETE CASCADE,
 ui_language TEXT NOT NULL DEFAULT 'en' CHECK(ui_language IN('en','ja','hi','te','es','ko','fr','de')),
 tv_mode INTEGER NOT NULL DEFAULT 0 CHECK(tv_mode IN(0,1)),
 hover_preview INTEGER NOT NULL DEFAULT 1 CHECK(hover_preview IN(0,1))
);
CREATE TABLE IF NOT EXISTS ag_devices(
 id INTEGER PRIMARY KEY AUTOINCREMENT,account_id INTEGER NOT NULL REFERENCES ag_accounts(id) ON DELETE CASCADE,
 label TEXT NOT NULL,first_seen INTEGER NOT NULL,last_seen INTEGER NOT NULL,revoked INTEGER NOT NULL DEFAULT 0 CHECK(revoked IN(0,1))
);
CREATE INDEX IF NOT EXISTS ag_devices_account ON ag_devices(account_id,last_seen);
CREATE TABLE IF NOT EXISTS ag_session_devices(
 session_hash TEXT PRIMARY KEY REFERENCES ag_sessions(session_id) ON DELETE CASCADE,
 device_id INTEGER NOT NULL REFERENCES ag_devices(id) ON DELETE CASCADE,
 public_id TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS ag_login_activity(
 id INTEGER PRIMARY KEY AUTOINCREMENT,account_id INTEGER NOT NULL REFERENCES ag_accounts(id) ON DELETE CASCADE,
 event TEXT NOT NULL,at INTEGER NOT NULL,device_label TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ag_activity_account ON ag_login_activity(account_id,id DESC);
CREATE TABLE IF NOT EXISTS ag_memberships(
 account_id INTEGER PRIMARY KEY REFERENCES ag_accounts(id) ON DELETE CASCADE,
 plan TEXT NOT NULL CHECK(plan IN('starter','standard','premium')),cycle TEXT NOT NULL CHECK(cycle IN('monthly','annual')),
 status TEXT NOT NULL CHECK(status IN('active','expired','cancelled')),renewal_at INTEGER NOT NULL,
 cancel_at_period_end INTEGER NOT NULL DEFAULT 0 CHECK(cancel_at_period_end IN(0,1)),updated INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS ag_membership_history(
 id INTEGER PRIMARY KEY AUTOINCREMENT,account_id INTEGER NOT NULL REFERENCES ag_accounts(id) ON DELETE CASCADE,
 event TEXT NOT NULL,plan TEXT NOT NULL,cycle TEXT NOT NULL,at INTEGER NOT NULL,renewal_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS ag_advanced_limits(
 account_id INTEGER NOT NULL REFERENCES ag_accounts(id) ON DELETE CASCADE,
 action TEXT NOT NULL,bucket INTEGER NOT NULL,attempts INTEGER NOT NULL,PRIMARY KEY(account_id,action,bucket)
);
"""

def clean_text(value,maxlen,label,required=False):
    if not isinstance(value,str):fail(422,label,"Invalid "+label+".")
    value=unicodedata.normalize("NFC",value.strip())
    if (required and not value) or len(value)>maxlen or any(unicodedata.category(c).startswith("C") for c in value):fail(422,label,"Invalid "+label+".")
    return value

def device_label(value):
    if value is None:return "Browser session"
    return clean_text(value,60,"device_label",True)

def advance_period(timestamp,cycle):
    dt=datetime.fromtimestamp(timestamp,timezone.utc);months=12 if cycle=="annual" else 1
    y,m=divmod(dt.year*12+dt.month-1+months,12);month=m+1;day=min(dt.day,calendar.monthrange(y,month)[1])
    return int(dt.replace(year=y,month=month,day=day).timestamp())

class AdvancedAccountStore(AccountStore):
    def __init__(self,path,clock=None,allow_demo_login=False):
        super().__init__(path,**({"clock":clock} if clock else {}),allow_demo_login=allow_demo_login)
        with self.connect() as c:
            if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='ag_advanced_migrations'").fetchone():
                version=c.execute("SELECT MAX(version) FROM ag_advanced_migrations").fetchone()[0]
                if version is not None and version>ADV_VERSION:fail(503,"schema","Unsupported advanced account database.")
            c.executescript("BEGIN IMMEDIATE;\n"+SCHEMA+"\nCOMMIT;")
        with self.tx() as c:
            ddl=c.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='ag_profile_ui'").fetchone()[0]
            if "'es'" not in ddl:
                # Rebuild only the child-table CHECK constraint, retaining every existing preference.
                c.execute("""CREATE TABLE ag_profile_ui_v2(
                    profile_id INTEGER PRIMARY KEY REFERENCES ag_profiles(id) ON DELETE CASCADE,
                    ui_language TEXT NOT NULL DEFAULT 'en' CHECK(ui_language IN('en','ja','hi','te','es','ko','fr','de')),
                    tv_mode INTEGER NOT NULL DEFAULT 0 CHECK(tv_mode IN(0,1)),
                    hover_preview INTEGER NOT NULL DEFAULT 1 CHECK(hover_preview IN(0,1)))""")
                c.execute("INSERT INTO ag_profile_ui_v2 SELECT profile_id,ui_language,tv_mode,hover_preview FROM ag_profile_ui")
                c.execute("DROP TABLE ag_profile_ui")
                c.execute("ALTER TABLE ag_profile_ui_v2 RENAME TO ag_profile_ui")
            c.execute("INSERT OR IGNORE INTO ag_advanced_migrations VALUES(?,?)",(ADV_VERSION,self.now()))
    def me_data(self,c,session):
        result=super().me_data(c,session)
        for p in result["profiles"]:
            row=c.execute("SELECT ui_language,tv_mode,hover_preview FROM ag_profile_ui WHERE profile_id=?",(p["id"],)).fetchone()
            p.update(ui_language=row["ui_language"] if row else "en",tv_mode=bool(row["tv_mode"]) if row else False,hover_preview=bool(row["hover_preview"]) if row else True)
        return result
    def discovery_settings(self,token,profile_id,ui_language,tv_mode,hover_preview):
        if not isinstance(ui_language,str) or ui_language not in ("en","ja","hi","te","es","ko","fr","de"):fail(422,"ui_language","Unsupported UI language.")
        tv=boolval(tv_mode,"tv_mode");hover=boolval(hover_preview,"hover_preview")
        with self.tx() as c:
            ctx=self.require_active_profile(c,token,profile_id)
            c.execute("""INSERT INTO ag_profile_ui VALUES(?,?,?,?) ON CONFLICT(profile_id) DO UPDATE SET
                       ui_language=excluded.ui_language,tv_mode=excluded.tv_mode,hover_preview=excluded.hover_preview""",
                      (ctx["profile_id"],ui_language,tv,hover))
            return self.me_data(c,self.auth(c,token))
    def ensure_details(self,c,uid):
        c.execute("INSERT OR IGNORE INTO ag_account_details(account_id) VALUES(?)",(uid,))
        return c.execute("SELECT * FROM ag_account_details WHERE account_id=?",(uid,)).fetchone()
    def add_event(self,c,uid,event,label):
        c.execute("INSERT INTO ag_login_activity(account_id,event,at,device_label) VALUES(?,?,?,?)",(uid,event,self.now(),label))
        c.execute("DELETE FROM ag_login_activity WHERE id IN (SELECT id FROM ag_login_activity WHERE account_id=? ORDER BY id DESC LIMIT -1 OFFSET 100)",(uid,))
    def membership_event(self,c,uid,event,row):
        c.execute("INSERT INTO ag_membership_history(account_id,event,plan,cycle,at,renewal_at) VALUES(?,?,?,?,?,?)",(uid,event,row["plan"],row["cycle"],self.now(),row["renewal_at"]))
        c.execute("DELETE FROM ag_membership_history WHERE id IN (SELECT id FROM ag_membership_history WHERE account_id=? ORDER BY id DESC LIMIT -1 OFFSET 100)",(uid,))
    def ensure_membership(self,c,uid):
        row=c.execute("SELECT * FROM ag_memberships WHERE account_id=?",(uid,)).fetchone()
        if row is None:
            at=advance_period(self.now(),"monthly")
            c.execute("INSERT INTO ag_memberships(account_id,plan,cycle,status,renewal_at,updated) VALUES(?,'starter','monthly','active',?,?)",(uid,at,self.now()))
            row=c.execute("SELECT * FROM ag_memberships WHERE account_id=?",(uid,)).fetchone()
            self.membership_event(c,uid,"started_demo_membership",row)
        if row["status"]=="active" and row["renewal_at"]<=self.now():
            status="cancelled" if row["cancel_at_period_end"] else "expired"
            c.execute("UPDATE ag_memberships SET status=?,updated=? WHERE account_id=?",(status,self.now(),uid))
            row=c.execute("SELECT * FROM ag_memberships WHERE account_id=?",(uid,)).fetchone();self.membership_event(c,uid,status,row)
        return row
    def entitlements_for(self,c,ctx):
        uid=ctx["account_id"]
        guest=c.execute("SELECT guest FROM ag_accounts WHERE id=?",(uid,)).fetchone()
        if not guest:fail(404,"account","Account not found.")
        if guest["guest"]:return {"plan":"guest","status":"active","max_quality":480,"max_devices":1,"offline":False,"simulated":True}
        row=c.execute("SELECT * FROM ag_memberships WHERE account_id=?",(uid,)).fetchone()
        # Read-only, fail-safe derivation: legacy accounts default to starter
        # until initialized, and expired/cancelled plans fall back to starter.
        active=bool(row and row["status"]=="active" and row["renewal_at"]>self.now())
        effective=row["plan"] if active else "starter";p=PLANS[effective]
        status="active" if active else ("starter_default" if row is None else ("cancelled" if row["status"]=="cancelled" or row["cancel_at_period_end"] else "expired"))
        return {"plan":effective,"status":status,"max_quality":p["max_quality"],"max_devices":p["max_devices"],"offline":p["offline"],"simulated":True}
    def membership_data(self,c,uid,guest=False):
        if guest:
            return {"plan":"guest","status":"active","cycle":None,"renewal_at":None,"cancel_at_period_end":False,
                    "entitlements":self.entitlements_for(c,{"account_id":uid}),"plans":list(PLANS.values()),"history":[],"simulated":True}
        row=self.ensure_membership(c,uid)
        history=[dict(r) for r in c.execute("SELECT event,plan,cycle,at,renewal_at FROM ag_membership_history WHERE account_id=? ORDER BY id DESC",(uid,))]
        return {"plan":row["plan"],"status":row["status"],"cycle":row["cycle"],"renewal_at":row["renewal_at"],
                "cancel_at_period_end":bool(row["cancel_at_period_end"]),"entitlements":self.entitlements_for(c,{"account_id":uid}),"plans":list(PLANS.values()),"history":history,"simulated":True}
    def record_device(self,c,uid,session_hash,label):
        existing=c.execute("SELECT public_id FROM ag_session_devices WHERE session_hash=?",(session_hash,)).fetchone()
        if existing:return existing["public_id"]
        id=c.execute("INSERT INTO ag_devices(account_id,label,first_seen,last_seen) VALUES(?,?,?,?)",(uid,label,self.now(),self.now())).lastrowid
        public=secrets.token_hex(16)
        c.execute("INSERT INTO ag_session_devices(session_hash,device_id,public_id) VALUES(?,?,?)",(session_hash,id,public))
        # Retain at most 50 inactive device entries; active sessions are exempt.
        c.execute("""DELETE FROM ag_devices WHERE id IN
          (SELECT d.id FROM ag_devices d LEFT JOIN ag_session_devices s ON s.device_id=d.id
            WHERE d.account_id=? AND s.session_hash IS NULL ORDER BY d.last_seen DESC,d.id DESC LIMIT -1 OFFSET 50)""",(uid,))
        return public
    def session_device(self,c,s):
        device=c.execute("SELECT d.id,d.label,s.public_id FROM ag_session_devices s JOIN ag_devices d ON d.id=s.device_id WHERE s.session_hash=? AND d.account_id=?",(s["session_id"],s["account_id"])).fetchone()
        if not device:
            self.record_device(c,s["account_id"],s["session_id"],"Migrated browser session")
            device=c.execute("SELECT d.id,d.label,s.public_id FROM ag_session_devices s JOIN ag_devices d ON d.id=s.device_id WHERE s.session_hash=?",(s["session_id"],)).fetchone()
        return device
    def new_session(self,c,account_id,old_token=None,device_label_arg=None):
        # Called by baseline signup/login/password change. Keep default method signature compatible.
        self.cleanup(c);row=c.execute("SELECT guest FROM ag_accounts WHERE id=?",(account_id,)).fetchone()
        if not row:fail(401,"credentials","Account unavailable.")
        if not row["guest"]:self.ensure_details(c,account_id);self.ensure_membership(c,account_id)
        limit=self.entitlements_for(c,{"account_id":account_id})["max_devices"]
        exclude=digest(old_token) if isinstance(old_token,str) and TOKEN_RE.fullmatch(old_token) else ""
        count=c.execute("SELECT count(*) FROM ag_sessions WHERE account_id=? AND expires>? AND session_id<>?",(account_id,self.now(),exclude)).fetchone()[0]
        if count>=limit:fail(409,"device_limit","Simulated plan session limit reached. Sign out another browser session first.")
        token,me=super().new_session(c,account_id,old_token)
        # A fresh password-authenticated login can restore the adult owner's access
        # even if the lowest profile ID belongs to a kids profile.
        details=c.execute("SELECT pin_hash FROM ag_account_details WHERE account_id=?",(account_id,)).fetchone()
        if details and details["pin_hash"]:
            adult=c.execute("SELECT id FROM ag_profiles WHERE account_id=? AND kids=0 ORDER BY id LIMIT 1",(account_id,)).fetchone()
            if adult:
                c.execute("UPDATE ag_sessions SET active_profile=? WHERE session_id=?",(adult["id"],digest(token)))
                me=self.me_data(c,self.auth(c,token))
        label=device_label(device_label_arg) if device_label_arg is not None else _DEVICE_LABEL.get()
        self.record_device(c,account_id,digest(token),label);self.add_event(c,account_id,"signed_in",label)
        return token,me
    def signup(self,username,password,old_token=None,device_label=None):
        label=device_label_fn(device_label) if device_label is not None else _DEVICE_LABEL.get()
        marker=_DEVICE_LABEL.set(label)
        try:return super().signup(username,password,old_token)
        finally:_DEVICE_LABEL.reset(marker)
    def login(self,username,password,old_token=None,device_label=None):
        label=device_label_fn(device_label) if device_label is not None else _DEVICE_LABEL.get()
        marker=_DEVICE_LABEL.set(label)
        try:return super().login(username,password,old_token)
        except APIError as e:
            if e.status==401 and isinstance(username,str):
                with self.tx() as c:
                    row=c.execute("SELECT id FROM ag_accounts WHERE username=? COLLATE NOCASE AND guest=0",(username,)).fetchone()
                    if row:self.add_event(c,row["id"],"failed_sign_in","Unknown browser")
            raise
        finally:_DEVICE_LABEL.reset(marker)
    def guest(self,old_token=None,device_label=None):
        label=device_label_fn(device_label) if device_label is not None else _DEVICE_LABEL.get()
        marker=_DEVICE_LABEL.set(label)
        try:return super().guest(old_token)
        finally:_DEVICE_LABEL.reset(marker)
    def logout(self,token):
        if not isinstance(token,str) or not TOKEN_RE.fullmatch(token):return False
        with self.tx() as c:
            row=c.execute("SELECT s.*,a.guest FROM ag_sessions s JOIN ag_accounts a ON a.id=s.account_id WHERE s.session_id=?",(digest(token),)).fetchone()
            if not row:return False
            device=c.execute("SELECT d.label FROM ag_session_devices sd JOIN ag_devices d ON d.id=sd.device_id WHERE sd.session_hash=?",(row["session_id"],)).fetchone()
            uid=row["account_id"]
            c.execute("DELETE FROM ag_sessions WHERE session_id=?",(row["session_id"],))
            if row["guest"]:
                c.execute("DELETE FROM ag_sessions WHERE account_id=?",(uid,));c.execute("DELETE FROM ag_accounts WHERE id=?",(uid,))
            else:self.add_event(c,uid,"signed_out",device["label"] if device else "Browser session")
            return True
    def own_persistent(self,c,token,allow_kids=False):
        s=self.auth(c,token)
        if s["guest"]:fail(403,"guest","Sign up for a persistent account first.")
        row=c.execute("SELECT kids FROM ag_profiles WHERE id=? AND account_id=?",(s["active_profile"],s["account_id"])).fetchone()
        if not allow_kids and row and row["kids"] and self.ensure_details(c,s["account_id"])["pin_hash"] is not None:
            fail(403,"parental_pin_required","Select an adult profile using the parental PIN first.")
        return s
    def account_bundle(self,c,s):
        uid=s["account_id"];d=self.ensure_details(c,uid);current=self.session_device(c,s)
        c.execute("UPDATE ag_devices SET last_seen=? WHERE id=? AND account_id=?",(self.now(),current["id"],uid))
        # Backfill pre-phase2 sessions on first account settings request.
        for row in c.execute("SELECT * FROM ag_sessions WHERE account_id=? AND expires>?",(uid,self.now())).fetchall():self.session_device(c,row)
        devices=[]
        for row in c.execute("""SELECT d.id,d.label,d.first_seen,d.last_seen,d.revoked,
           (SELECT count(*) FROM ag_session_devices sd JOIN ag_sessions ss ON ss.session_id=sd.session_hash WHERE sd.device_id=d.id AND ss.expires>?) AS active_sessions
           FROM ag_devices d WHERE d.account_id=? ORDER BY d.last_seen DESC,d.id DESC""",(self.now(),uid)):
            item=dict(row);item["revoked"]=bool(item["revoked"]);item["current"]=item["id"]==current["id"];devices.append(item)
        sessions=[{**dict(r),"current":r["id"]==current["public_id"]} for r in c.execute("""SELECT sd.public_id AS id,sd.device_id,d.label AS device_label,s.created,s.expires
           FROM ag_sessions s JOIN ag_session_devices sd ON sd.session_hash=s.session_id JOIN ag_devices d ON d.id=sd.device_id
           WHERE s.account_id=? AND s.expires>? ORDER BY s.created DESC,sd.public_id""",(uid,self.now()))]
        activity=[dict(r) for r in c.execute("SELECT event,at,device_label FROM ag_login_activity WHERE account_id=? ORDER BY id DESC LIMIT 100",(uid,))]
        return {"account":{"id":uid,"username":"Guest" if s["guest"] else s["username"],"display_name":d["display_name"] or ("Guest" if s["guest"] else s["username"]),"email":d["email"],"email_verified":False,
                 "locale":d["locale"],"notifications":{"news":bool(d["notify_news"]),"security":bool(d["notify_security"])},"history_enabled":bool(d["history_enabled"]),
                 "profile_pin_enabled":bool(d["pin_hash"]),"role":s["role"],"is_guest":bool(s["guest"])},
                "devices":devices,"sessions":sessions,"login_activity":activity,"membership":self.membership_data(c,uid,bool(s["guest"]))}
    def account_settings(self,token):
        with self.tx() as c:
            s=self.own_persistent(c,token) # avoid allowing kids access to account secrets/settings under active PIN
            return self.account_bundle(c,s)
    def update_account(self,token,payload):
        if not isinstance(payload,dict) or set(payload)!={"display_name","email","locale","notifications","history_enabled"}:fail(422,"account_fields","Invalid account settings.")
        name=clean_text(payload["display_name"],48,"display_name",True);email=clean_text(payload["email"],120,"email")
        if email and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",email):fail(422,"email","Invalid optional email address.")
        locale=payload["locale"];notif=payload["notifications"]
        if not isinstance(locale,str) or locale not in LOCALES or not isinstance(notif,dict) or set(notif)!={"news","security"}:fail(422,"account_fields","Unsupported preference.")
        news=boolval(notif["news"],"news");security=boolval(notif["security"],"security");history=boolval(payload["history_enabled"],"history_enabled")
        with self.tx() as c:
            s=self.own_persistent(c,token);uid=s["account_id"];self.ensure_details(c,uid)
            c.execute("UPDATE ag_account_details SET display_name=?,email=?,locale=?,notify_news=?,notify_security=?,history_enabled=? WHERE account_id=?",(name,email,locale,news,security,history,uid))
            return self.account_bundle(c,s)
    def revoke_session(self,token,session_id):
        if not isinstance(session_id,str) or not re.fullmatch(r"[0-9a-f]{32}",session_id):fail(422,"session_id","Invalid session ID.")
        with self.tx() as c:
            s=self.own_persistent(c,token)
            row=c.execute("SELECT sd.session_hash,d.label FROM ag_session_devices sd JOIN ag_sessions ss ON ss.session_id=sd.session_hash JOIN ag_devices d ON d.id=sd.device_id WHERE sd.public_id=? AND ss.account_id=?",(session_id,s["account_id"])).fetchone()
            if not row:fail(404,"session","Session not found.")
            if row["session_hash"]==s["session_id"]:fail(409,"current_session","Use sign out to end your current session.")
            c.execute("DELETE FROM ag_sessions WHERE session_id=?",(row["session_hash"],));self.add_event(c,s["account_id"],"session_revoked",row["label"])
            return self.account_bundle(c,s)
    def signout_sessions(self,token,scope):
        if scope not in ("others","all"):fail(422,"scope","Choose others or all.")
        with self.tx() as c:
            s=self.own_persistent(c,token);uid=s["account_id"]
            if scope=="others":count=c.execute("DELETE FROM ag_sessions WHERE account_id=? AND session_id<>?",(uid,s["session_id"])).rowcount
            else:count=c.execute("DELETE FROM ag_sessions WHERE account_id=?",(uid,)).rowcount
            self.add_event(c,uid,"signed_out_"+scope,"Account settings")
            return {"ok":True,"signed_out":count,"current_signed_out":scope=="all"}
    def revoke_device(self,token,device_id):
        valid_pid(device_id)
        with self.tx() as c:
            s=self.own_persistent(c,token);current=self.session_device(c,s)
            if device_id==current["id"]:fail(409,"current_device","Use sign out for this browser session.")
            row=c.execute("SELECT * FROM ag_devices WHERE id=? AND account_id=?",(device_id,s["account_id"])).fetchone()
            if not row:fail(404,"device","Device not found.")
            c.execute("DELETE FROM ag_sessions WHERE session_id IN (SELECT session_hash FROM ag_session_devices WHERE device_id=?) AND account_id=?",(device_id,s["account_id"]))
            c.execute("UPDATE ag_devices SET revoked=1 WHERE id=? AND account_id=?",(device_id,s["account_id"]));self.add_event(c,s["account_id"],"device_revoked",row["label"])
            return self.account_bundle(c,s)
    def set_parental_pin(self,token,current_password,pin):
        if pin is not None and (not isinstance(pin,str) or not re.fullmatch(r"\d{6}",pin,flags=re.ASCII)):
            fail(422,"parental_pin","PIN must contain six ASCII digits, or null to remove.")
        self.throttle()
        with self.tx() as c:
            s=self.own_persistent(c,token);uid=s["account_id"];self.verify_current(c,uid,current_password);self.ensure_details(c,uid)
            if pin is None:c.execute("UPDATE ag_account_details SET pin_salt=NULL,pin_hash=NULL,pin_rounds=NULL WHERE account_id=?",(uid,))
            else:
                if not c.execute("SELECT 1 FROM ag_profiles WHERE account_id=? AND kids=0",(uid,)).fetchone():
                    fail(409,"last_adult","Create at least one adult profile before setting a parental PIN.")
                salt=secrets.token_bytes(24);p=password_hash(pin,salt)
                c.execute("UPDATE ag_account_details SET pin_salt=?,pin_hash=?,pin_rounds=? WHERE account_id=?",(salt,p,PBKDF2_ROUNDS,uid))
            c.execute("DELETE FROM ag_advanced_limits WHERE account_id=? AND action='parental_pin'",(uid,))
            return self.account_bundle(c,s)
    def parental_locked(self,c,s):
        d=c.execute("SELECT pin_hash FROM ag_account_details WHERE account_id=?",(s["account_id"],)).fetchone()
        p=c.execute("SELECT kids FROM ag_profiles WHERE id=? AND account_id=?",(s["active_profile"],s["account_id"])).fetchone()
        return bool(d and d["pin_hash"] and p and p["kids"])
    def select_profile(self,token,pid,pin=None):
        valid_pid(pid);error=None;result=None
        with self.tx() as c:
            s=self.auth(c,token);target=c.execute("SELECT kids FROM ag_profiles WHERE id=? AND account_id=?",(pid,s["account_id"])).fetchone()
            if not target:fail(404,"profile","Profile not found.")
            if self.parental_locked(c,s) and not target["kids"]:
                if not isinstance(pin,str) or not re.fullmatch(r"\d{6}",pin,flags=re.ASCII):fail(403,"parental_pin_required","Enter the parental PIN to switch to an adult profile.")
                uid=s["account_id"];bucket=self.now()//900
                c.execute("DELETE FROM ag_advanced_limits WHERE account_id=? AND action='parental_pin' AND bucket<?",(uid,bucket-1))
                row=c.execute("SELECT attempts FROM ag_advanced_limits WHERE account_id=? AND action='parental_pin' AND bucket=?",(uid,bucket)).fetchone()
                if row and row[0]>=5:fail(429,"parental_pin_throttle","Too many PIN attempts. Wait up to 15 minutes.")
                c.execute("INSERT INTO ag_advanced_limits(account_id,action,bucket,attempts) VALUES(?,'parental_pin',?,1) ON CONFLICT(account_id,action,bucket) DO UPDATE SET attempts=attempts+1",(uid,bucket))
                d=self.ensure_details(c,uid)
                if not hmac.compare_digest(password_hash(pin,d["pin_salt"],d["pin_rounds"]),d["pin_hash"]):
                    error=APIError(403,"parental_pin_invalid","Incorrect parental PIN.")
                else:c.execute("DELETE FROM ag_advanced_limits WHERE account_id=? AND action='parental_pin'",(uid,))
            if error is None:
                c.execute("UPDATE ag_sessions SET active_profile=? WHERE session_id=?",(pid,s["session_id"]));result=self.me_data(c,self.auth(c,token))
        if error:raise error # failed attempt counter committed, not rolled back
        return result
    def adult_profile_guard(self,c,uid,profile_id,new_kids_or_delete=True):
        d=c.execute("SELECT pin_hash FROM ag_account_details WHERE account_id=?",(uid,)).fetchone()
        p=c.execute("SELECT kids FROM ag_profiles WHERE id=? AND account_id=?",(profile_id,uid)).fetchone()
        if d and d["pin_hash"] and p and not p["kids"] and new_kids_or_delete:
            if not c.execute("SELECT 1 FROM ag_profiles WHERE account_id=? AND id<>? AND kids=0",(uid,profile_id)).fetchone():
                fail(409,"last_adult","Keep at least one adult profile while parental PIN is enabled.")
    def profile_edit_guard(self,c,s):
        if self.parental_locked(c,s):fail(403,"parental_pin_required","Switch to an adult profile before managing profiles.")
    def create_profile(self,token,name,color,kids=False):
        with self.tx() as c:
            s=self.auth(c,token);self.profile_edit_guard(c,s)
            if s["guest"] and (not isinstance(name,str) or name not in ALLOWED_PROFILE_NAMES):fail(422,"profile_alias","Choose a fictional demo alias.")
            self.insert_profile(c,s["account_id"],name,color,kids)
            return self.me_data(c,s)
    def update_profile(self,token,pid,name,color,kids=None):
        valid_pid(pid);name,key=normalize_profile(name)
        if not isinstance(color,str) or color not in ALLOWED_PROFILE_COLORS:fail(422,"profile_color","Choose an available avatar color.")
        with self.tx() as c:
            s=self.auth(c,token);self.profile_edit_guard(c,s)
            p=c.execute("SELECT * FROM ag_profiles WHERE id=? AND account_id=?",(pid,s["account_id"])).fetchone()
            if not p:fail(404,"profile","Profile not found.")
            if s["guest"] and name not in ALLOWED_PROFILE_NAMES:fail(422,"profile_alias","Choose a fictional demo alias.")
            k=p["kids"] if kids is None else boolval(kids,"kids")
            self.adult_profile_guard(c,s["account_id"],pid,bool(k))
            try:c.execute("UPDATE ag_profiles SET name=?,name_key=?,color=?,kids=? WHERE account_id=? AND id=?",(name,key,color,k,s["account_id"],pid))
            except sqlite3.IntegrityError:fail(409,"profile_name_taken","Another profile already uses that name.")
            return self.me_data(c,s)
    def delete_profile(self,token,pid):
        valid_pid(pid)
        with self.tx() as c:
            s=self.auth(c,token);self.profile_edit_guard(c,s)
            if not c.execute("SELECT 1 FROM ag_profiles WHERE account_id=? AND id=?",(s["account_id"],pid)).fetchone():fail(404,"profile","Profile not found.")
            self.adult_profile_guard(c,s["account_id"],pid)
            fallback=c.execute("SELECT id FROM ag_profiles WHERE account_id=? AND id<>? ORDER BY id LIMIT 1",(s["account_id"],pid)).fetchone()
            if not fallback:fail(409,"last_profile","Keep at least one profile.")
            c.execute("UPDATE ag_sessions SET active_profile=? WHERE account_id=? AND active_profile=?",(fallback["id"],s["account_id"],pid))
            c.execute("DELETE FROM ag_profiles WHERE account_id=? AND id=?",(s["account_id"],pid))
            return self.me_data(c,self.auth(c,token))
    def admin_update_profile(self,token,account_id,profile_id,name,color,kids):
        valid_pid(profile_id);name,key=normalize_profile(name);k=boolval(kids,"kids")
        if not isinstance(color,str) or color not in ALLOWED_PROFILE_COLORS:fail(422,"profile_color","Choose an available avatar color.")
        with self.tx() as c:
            self.catalog_context(c,token,require_admin=True);target=self.admin_target(c,account_id)
            if target["guest"] and name not in ALLOWED_PROFILE_NAMES:fail(422,"profile_alias","Choose a fictional demo alias.")
            if not c.execute("SELECT 1 FROM ag_profiles WHERE id=? AND account_id=?",(profile_id,account_id)).fetchone():fail(404,"profile","Profile not found.")
            self.adult_profile_guard(c,account_id,profile_id,bool(k))
            try:c.execute("UPDATE ag_profiles SET name=?,name_key=?,color=?,kids=? WHERE id=? AND account_id=?",(name,key,color,k,profile_id,account_id))
            except sqlite3.IntegrityError:fail(409,"profile_name_taken","Another profile already uses that name.")
            return self.admin_users_data(c)
    def admin_delete_profile(self,token,account_id,profile_id):
        valid_pid(profile_id)
        with self.tx() as c:
            self.catalog_context(c,token,require_admin=True);self.admin_target(c,account_id)
            if not c.execute("SELECT 1 FROM ag_profiles WHERE id=? AND account_id=?",(profile_id,account_id)).fetchone():fail(404,"profile","Profile not found.")
            self.adult_profile_guard(c,account_id,profile_id)
            other=c.execute("SELECT id FROM ag_profiles WHERE account_id=? AND id<>? ORDER BY id LIMIT 1",(account_id,profile_id)).fetchone()
            if not other:fail(409,"last_profile","Keep at least one profile.")
            c.execute("UPDATE ag_sessions SET active_profile=? WHERE account_id=? AND active_profile=?",(other["id"],account_id,profile_id))
            c.execute("DELETE FROM ag_profiles WHERE id=? AND account_id=?",(profile_id,account_id))
            return self.admin_users_data(c)
    def progress_set(self,c,ctx,title_id,position_ms,completed,duration_ms):
        d=c.execute("SELECT history_enabled FROM ag_account_details WHERE account_id=?",(ctx["account_id"],)).fetchone()
        if d and not d["history_enabled"]:
            if type(position_ms)is not int or type(duration_ms)is not int or duration_ms<=0 or not 0<=position_ms<=duration_ms:fail(422,"progress","Invalid media position.")
            complete=boolval(completed,"completed")
            if complete and position_ms<max(0,duration_ms-300):fail(422,"progress","Completion must reach the clip ending.")
            # No new activity recorded; old rows remain until explicitly erased.
            return self.state(c,ctx["profile_id"],title_id)
        return super().progress_set(c,ctx,title_id,position_ms,completed,duration_ms)
    def clear_history(self,token,profile_id):
        with self.tx() as c:
            ctx=self.require_active_profile(c,token,profile_id);pid=ctx["profile_id"]
            c.execute("DELETE FROM ag_progress WHERE profile_id=?",(pid,))
            if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='catalog_events'").fetchone():
                c.execute("DELETE FROM catalog_events WHERE profile_id=? AND event<>'search'",(pid,))
            return {"ok":True}
    def membership_throttle(self,c,uid):
        day=self.now()//86400
        c.execute("DELETE FROM ag_advanced_limits WHERE account_id=? AND action='membership' AND bucket<?",(uid,day))
        prev=c.execute("SELECT attempts FROM ag_advanced_limits WHERE account_id=? AND action='membership' AND bucket=?",(uid,day)).fetchone()
        if prev and prev[0]>=24:fail(429,"membership_limit","Simulated membership change limit reached for today.")
        c.execute("INSERT INTO ag_advanced_limits(account_id,action,bucket,attempts) VALUES(?,'membership',?,1) ON CONFLICT(account_id,action,bucket) DO UPDATE SET attempts=attempts+1",(uid,day))
    def change_membership(self,token,plan,cycle):
        if not isinstance(plan,str) or plan not in PLANS or cycle not in ("monthly","annual"):fail(422,"membership","Invalid simulated plan or billing cycle.")
        with self.tx() as c:
            s=self.own_persistent(c,token);uid=s["account_id"];row=self.ensure_membership(c,uid)
            if row["plan"]==plan and row["cycle"]==cycle and row["status"]=="active" and not row["cancel_at_period_end"]:fail(409,"membership","Membership already uses that plan and cycle.")
            # Downgrade never silently revokes sessions. Require current device count to fit.
            active=c.execute("SELECT count(*) FROM ag_sessions WHERE account_id=? AND expires>?",(uid,self.now())).fetchone()[0]
            if active>PLANS[plan]["max_devices"]:fail(409,"device_limit","Sign out other browser sessions before downgrading.")
            self.membership_throttle(c,uid)
            c.execute("UPDATE ag_memberships SET plan=?,cycle=?,status='active',renewal_at=?,cancel_at_period_end=0,updated=? WHERE account_id=?",(plan,cycle,advance_period(self.now(),cycle),self.now(),uid))
            new=c.execute("SELECT * FROM ag_memberships WHERE account_id=?",(uid,)).fetchone();self.membership_event(c,uid,"changed_demo_plan",new)
            return self.account_bundle(c,s)
    def renew_membership(self,token):
        with self.tx() as c:
            s=self.own_persistent(c,token);uid=s["account_id"];row=self.ensure_membership(c,uid)
            self.membership_throttle(c,uid)
            base=max(self.now(),row["renewal_at"])
            # Bounded simulation: no repeated advance more than 24 months ahead.
            end=advance_period(base,row["cycle"])
            if end>advance_period(advance_period(self.now(),"annual"),"annual"):fail(409,"membership","Demo renewal cannot extend beyond 24 months.")
            c.execute("UPDATE ag_memberships SET status='active',renewal_at=?,cancel_at_period_end=0,updated=? WHERE account_id=?",(end,self.now(),uid))
            new=c.execute("SELECT * FROM ag_memberships WHERE account_id=?",(uid,)).fetchone();self.membership_event(c,uid,"renewed_demo_membership",new)
            return self.account_bundle(c,s)
    def cancel_membership(self,token):
        with self.tx() as c:
            s=self.own_persistent(c,token);uid=s["account_id"];row=self.ensure_membership(c,uid)
            if row["status"]!="active" or row["cancel_at_period_end"]:fail(409,"membership","Membership is already scheduled to end or inactive.")
            self.membership_throttle(c,uid)
            c.execute("UPDATE ag_memberships SET cancel_at_period_end=1,updated=? WHERE account_id=?",(self.now(),uid))
            new=c.execute("SELECT * FROM ag_memberships WHERE account_id=?",(uid,)).fetchone();self.membership_event(c,uid,"cancelled_at_period_end",new)
            return self.account_bundle(c,s)
    def admin_memberships_data(self,c):
        rows=[]
        for account in c.execute("SELECT id,username,disabled FROM ag_accounts WHERE guest=0 AND role='viewer' ORDER BY id"):
            data=self.membership_data(c,account["id"])
            rows.append({"account_id":account["id"],"username":account["username"],"disabled":bool(account["disabled"]),
                         **{k:v for k,v in data.items() if k not in ("history","plans")}})
        return {"memberships":rows,"plans":list(PLANS.values()),"simulated":True}
    def admin_memberships(self,token):
        with self.tx() as c:
            self.catalog_context(c,token,require_admin=True);return self.admin_memberships_data(c)
    def admin_membership_change(self,token,account_id,plan,cycle):
        if not isinstance(plan,str) or plan not in PLANS or cycle not in ("monthly","annual"):fail(422,"membership","Invalid simulated plan or billing cycle.")
        with self.tx() as c:
            self.catalog_context(c,token,require_admin=True);target=self.admin_target(c,account_id)
            if target["guest"]:fail(403,"guest","Guest workspaces cannot have memberships.")
            self.ensure_membership(c,account_id)
            active=c.execute("SELECT count(*) FROM ag_sessions WHERE account_id=? AND expires>?",(account_id,self.now())).fetchone()[0]
            if active>PLANS[plan]["max_devices"]:fail(409,"device_limit","Revoke sessions before downgrading.")
            self.membership_throttle(c,account_id)
            c.execute("UPDATE ag_memberships SET plan=?,cycle=?,status='active',renewal_at=?,cancel_at_period_end=0,updated=? WHERE account_id=?",(plan,cycle,advance_period(self.now(),cycle),self.now(),account_id))
            row=c.execute("SELECT * FROM ag_memberships WHERE account_id=?",(account_id,)).fetchone();self.membership_event(c,account_id,"admin_changed_demo_plan",row)
            return self.admin_memberships_data(c)
    def admin_membership_cancel(self,token,account_id):
        with self.tx() as c:
            self.catalog_context(c,token,require_admin=True);target=self.admin_target(c,account_id)
            if target["guest"]:fail(403,"guest","Guest workspaces cannot have memberships.")
            row=self.ensure_membership(c,account_id)
            if row["status"]!="active" or row["cancel_at_period_end"]:fail(409,"membership","Membership is already inactive or scheduled to end.")
            self.membership_throttle(c,account_id)
            c.execute("UPDATE ag_memberships SET cancel_at_period_end=1,updated=? WHERE account_id=?",(self.now(),account_id))
            row=c.execute("SELECT * FROM ag_memberships WHERE account_id=?",(account_id,)).fetchone();self.membership_event(c,account_id,"admin_cancelled_demo_membership",row)
            return self.admin_memberships_data(c)
    def export_account(self,token):
        with self.tx() as c:
            s=self.own_persistent(c,token);uid=s["account_id"];bundle=self.account_bundle(c,s)
            profiles=[dict(row) for row in c.execute("SELECT id,name,color,kids,reduce_motion,subtitles,audio_language,autoplay_next,created FROM ag_profiles WHERE account_id=? ORDER BY id",(uid,))]
            for p in profiles:
                pid=p["id"]
                ui=c.execute("SELECT ui_language,tv_mode,hover_preview FROM ag_profile_ui WHERE profile_id=?",(pid,)).fetchone()
                p.update(ui_language=ui["ui_language"] if ui else "en",tv_mode=bool(ui["tv_mode"]) if ui else False,hover_preview=bool(ui["hover_preview"]) if ui else True)
                p["watchlist"]=[dict(r) for r in c.execute("SELECT title_id,added FROM ag_watchlist WHERE profile_id=?",(pid,))]
                p["ratings"]=[dict(r) for r in c.execute("SELECT title_id,rating,updated FROM ag_ratings WHERE profile_id=?",(pid,))]
                p["progress"]=[dict(r) for r in c.execute("SELECT title_id,position_ms,completed,updated FROM ag_progress WHERE profile_id=?",(pid,))]
                if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='catalog_search_history'").fetchone():
                    p["search_history"]=[dict(r) for r in c.execute("SELECT query,created FROM catalog_search_history WHERE profile_id=? ORDER BY created",(pid,))]
                if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='catalog_events'").fetchone():
                    p["viewing_events"]=[dict(r) for r in c.execute("SELECT title_id,event,created,metric_ms,search_label FROM catalog_events WHERE profile_id=? ORDER BY created,id",(pid,))]
            return {"schema":1,"exported_at":self.now(),"account":bundle["account"],"profiles":profiles,
                    "devices":bundle["devices"],"sessions":[{k:v for k,v in r.items() if k!="id"} for r in bundle["sessions"]],
                    "login_activity":bundle["login_activity"],"membership":bundle["membership"],"notice":"Simulated membership. Export excludes all authentication and recovery secrets."}
    def delete_account(self,token,current_password,confirmation):
        if confirmation!="DELETE MY ACCOUNT":fail(422,"confirmation","Type DELETE MY ACCOUNT to confirm.")
        self.throttle()
        with self.tx() as c:
            s=self.own_persistent(c,token);uid=s["account_id"]
            if s["role"]=="admin":fail(403,"admin_delete","Administrator accounts cannot be deleted here.")
            self.verify_current(c,uid,current_password)
            c.execute("DELETE FROM ag_sessions WHERE account_id=?",(uid,));c.execute("DELETE FROM ag_accounts WHERE id=?",(uid,))
            return {"ok":True}
# Resolve parameter name without shadowing validator.
device_label_fn=device_label
