"""Advanced discovery, publication scheduling and privacy-conscious analytics.

Extends the tested baseline; all records remain local SQLite. No collaboration,
geo license guessing, synthetic scores, watch-minute estimates, streams, or payments.
"""
from __future__ import annotations
import difflib,json,math,re,time,unicodedata
from collections import Counter,defaultdict
from accounts import APIError,fail
from catalog_backend import CatalogMixin,_body_fields,_int,_text,_bool,_identifier,_query,_query_int,KIND_FILTERS,KIDS_ALLOWED

DAY=86400
ADV_SCHEMA="""
CREATE TABLE IF NOT EXISTS catalog_schedule(
 content_id TEXT PRIMARY KEY REFERENCES catalog_content(id) ON DELETE CASCADE,
 available_from INTEGER,available_until INTEGER,
 CHECK(available_from IS NULL OR available_until IS NULL OR available_from<available_until));
CREATE TABLE IF NOT EXISTS catalog_events(
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 profile_id INTEGER NOT NULL REFERENCES ag_profiles(id) ON DELETE CASCADE,
 title_id TEXT REFERENCES catalog_content(id) ON DELETE CASCADE,
 event TEXT NOT NULL CHECK(event IN ('progress','complete','manual_complete','search','play','pause','seek','buffer_start','buffer_end','error','startup')),
 created INTEGER NOT NULL,metric_ms INTEGER,search_label TEXT);
CREATE INDEX IF NOT EXISTS catalog_events_recent ON catalog_events(created,event,title_id);
CREATE INDEX IF NOT EXISTS catalog_events_profile ON catalog_events(profile_id,created,event);
CREATE TABLE IF NOT EXISTS catalog_recommendation_feedback(
 profile_id INTEGER NOT NULL REFERENCES ag_profiles(id) ON DELETE CASCADE,
 title_id TEXT NOT NULL REFERENCES catalog_content(id) ON DELETE CASCADE,
 hidden INTEGER NOT NULL DEFAULT 1 CHECK(hidden IN(0,1)),
 created INTEGER NOT NULL,PRIMARY KEY(profile_id,title_id));
CREATE TABLE IF NOT EXISTS catalog_admin_audit(
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 account_id INTEGER REFERENCES ag_accounts(id) ON DELETE SET NULL,
 action TEXT NOT NULL,target TEXT NOT NULL,created INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS catalog_admin_audit_recent ON catalog_admin_audit(created,id);
"""
EVENTS={"play","pause","seek","buffer_start","buffer_end","error","startup"}
SORTS={"featured","newest","oldest","title","rating","popular","relevance"}
def _fold(s):return "".join(c for c in unicodedata.normalize("NFKD",s.casefold()) if not unicodedata.combining(c) and c not in "\u200c\u200d")
def _tokens(s):return re.findall(r"[^\W_]+",_fold(s),flags=re.UNICODE)
def _edit_distance(a,b):
    """Optimal-string alignment distance: bounded adjacent-transposition typo support."""
    if a==b:return 0
    prevprev=None;prev=list(range(len(b)+1))
    for i,ca in enumerate(a,1):
        curr=[i]
        for j,cb in enumerate(b,1):
            best=min(prev[j]+1,curr[-1]+1,prev[j-1]+(ca!=cb))
            if prevprev is not None and j>1 and ca==b[j-2] and a[i-2]==cb:
                best=min(best,prevprev[j-2]+1)
            curr.append(best)
        prevprev,prev=prev,curr
    return prev[-1]
def _fuzzy(q,short,long=""):
    """Literal/prefix matching first; bounded token typos across all catalogue metadata."""
    q=_fold(q).strip();short=_fold(short);long=_fold(long)
    if not q:return 1.0
    if q in short:return 2.5+int(short.startswith(q))
    if q in long:return 1.75
    words=_tokens(q);heads=_tokens(short);body=_tokens(long)
    if not words or not (heads or body):return 0.0
    scores=[]
    for word in words:
        if word in heads:scores.append(1.4);continue
        if word in body:scores.append(1.0);continue
        if len(word)>=2 and any(h.startswith(word) for h in heads):scores.append(1.1);continue
        if len(word)>=3 and any(h.startswith(word) for h in body):scores.append(0.8);continue
        if len(word)<4 or word.isdigit():return 0.0
        maximum=1 if len(word)<=5 else 2
        best=0.0
        for hay,weight in ((heads,1.0),(body,0.72)):
            for h in set(hay):
                if len(h)<3 or abs(len(word)-len(h))>maximum:continue
                distance=_edit_distance(word,h)
                if distance<=maximum and distance/max(len(word),len(h))<=0.34:
                    best=max(best,weight*(1-distance/max(len(word),len(h))))
        if not best:return 0.0
        scores.append(best)
    return sum(scores)/len(scores)
FORMAT_LABELS={"film":"Film concept","series":"Series concept"}
LANGUAGE_LABELS={"en":"English","ja":"Japanese","hi":"Hindi","te":"Telugu","es":"Spanish","fr":"French","de":"German","ko":"Korean","zh":"Chinese","pt":"Portuguese"}
ACTIVITY_LABELS={"recommended":"Recommended","saved":"Saved","liked":"Liked","watched":"Watched","unwatched":"Unwatched"}
def _format_filter(value):
    if value in ("",None):return ""
    if not isinstance(value,str):fail(422,"format","Choose Film concept or Series concept.")
    key=value.strip().casefold()
    aliases={"film":"film","film concept":"film","movie":"film","series":"series","series concept":"series"}
    if key not in aliases:fail(422,"format","Choose Film concept or Series concept.")
    return aliases[key]
def _filter_toggle(value,label):
    if value is True or type(value) is int and value==1 or type(value) is str and value in ("1","true"):return True
    if value is False or value is None or type(value) is int and value==0 or type(value) is str and value in ("","0","false"):return False
    fail(422,"filter",label+" must be 1/0 or true/false.")
def _format_key(t):
    # The stored concept format is independent of membership in a genuine anthology.
    return "series" if t["format"].casefold()=="series concept" or t["kind"]=="series" else "film"
def _number(value,low,high,label):
    if type(value) is str and re.fullmatch(r"\d{1,6}",value):value=int(value)
    return _int(value,low,high,label)
def _rating_number(value):
    if type(value) is str and re.fullmatch(r"[1-5](?:\.\d{1,2})?",value):value=float(value)
    if type(value) not in (int,float) or not 1<=value<=5 or not math.isfinite(float(value)):fail(422,"rating","Minimum rating must be from 1 to 5.")
    return float(value)

class CatalogAdvancedMixin(CatalogMixin):
    def init_catalog(self,*args,**kwargs):
        super().init_catalog(*args,**kwargs)
        with self.connect() as c:c.executescript(ADV_SCHEMA)
        # Add missing translations from trusted bundled original catalogue metadata to
        # an already seeded database. Per-locale markers mean future restarts won't
        # re-add a locale that an administrator subsequently removes.
        self._migrate_seed_localizations()
    def _migrate_seed_localizations(self):
        source=json.loads(self.catalog_seed_path.read_text(encoding="utf-8"))
        with self.tx() as c:
            for record in source:
                tid=_identifier(record["id"])
                row=c.execute("SELECT id FROM catalog_content WHERE id=? AND kind='movie' AND deleted=0",(tid,)).fetchone()
                if not row:continue
                for locale,entry in self._locals(record.get("localizations",{})).items():
                    key="seed-locale:"+tid+":"+locale
                    if c.execute("SELECT 1 FROM catalog_meta WHERE key=?",(key,)).fetchone():continue
                    c.execute("INSERT OR IGNORE INTO catalog_localizations(content_id,locale,title,description) VALUES(?,?,?,?)",(tid,locale,entry["title"],entry["description"]))
                    c.execute("INSERT OR IGNORE INTO catalog_meta(key,value) VALUES(?,'1')",(key,))
    def _catalog_audit(self,c,ctx,action,target):
        c.execute("INSERT INTO catalog_admin_audit(account_id,action,target,created) VALUES(?,?,?,?)",(ctx["account_id"],action,target,self.now()))
        c.execute("DELETE FROM catalog_admin_audit WHERE id NOT IN (SELECT id FROM catalog_admin_audit ORDER BY id DESC LIMIT 10000)")
    def _schedule(self,c,tid):
        row=c.execute("SELECT available_from,available_until FROM catalog_schedule WHERE content_id=?",(tid,)).fetchone()
        return dict(row) if row else {"available_from":None,"available_until":None}
    def _window(self,c,tid,now=None):
        d=self._schedule(c,tid);now=self.now() if now is None else now
        return (d["available_from"] is None or d["available_from"]<=now) and (d["available_until"] is None or now<d["available_until"])
    def _allowed(self,c,ctx,row):
        if not super()._allowed(c,ctx,row) or not self._window(c,row["id"]):return False
        if row["kind"]=="movie":
            parent=self._membership(c,row["id"])
            if parent and not self._window(c,parent["series_id"]):return False
        return True
    def _effective_window(self,c,row):
        d=self._schedule(c,row["id"]);m=self._membership(c,row["id"]) if row["kind"]=="movie" else None
        if m:
            p=self._schedule(c,m["series_id"])
            starts=[v for v in [d["available_from"],p["available_from"]] if v is not None]
            ends=[v for v in [d["available_until"],p["available_until"]] if v is not None]
            return {"available_from":max(starts) if starts else None,"available_until":min(ends) if ends else None}
        return d
    def _status(self,c,ctx,row):
        window=self._effective_window(c,row);now=self.now()
        if row["deleted"]:return "archived"
        if not row["available"]:return "draft"
        if ctx["kids"] and row["classification"] not in KIDS_ALLOWED:return "restricted"
        if window["available_until"] is not None and now>=window["available_until"]:return "expired"
        if window["available_from"] is not None and now<window["available_from"]:return "scheduled"
        return "published" if self._allowed(c,ctx,row) else "unavailable"
    def _present(self,c,ctx,row,admin=False,details=False):
        t=super()._present(c,ctx,row,admin,details)
        t.update(self._schedule(c,row["id"]));window=self._effective_window(c,row)
        t["effective_available_from"]=window["available_from"];t["effective_available_until"]=window["available_until"]
        t["publication_status"]=self._status(c,ctx,row);t["published"]=bool(row["available"] and not row["deleted"])
        t["is_available_now"]=bool(self._allowed(c,ctx,row) and (row["kind"]!="series" or self._episode_rows(c,ctx,row["id"])))
        t["recently_added"]=0<=self.now()-row["created"]<=30*DAY
        t["format_filter"]=_format_key(t)
        t["watched"]=self._profile_watched(c,ctx,row,t)
        t["unwatched"]=not t["watched"]
        t["saved"]=bool(t.get("in_watchlist"))
        t["rating_scope"]="Ratings recorded in this local preview catalogue only; not official film ratings."
        if not admin and not t["is_available_now"]:
            t.update({"available":False,"playable":False,"clip":None,"play_title_id":None,"trailer":None,"subtitle":None,"subtitles":[],"progress":None})
        return t
    def _teaser_allowed(self,c,ctx,row):
        if self._status(c,ctx,row)!="scheduled":return False
        # Scheduling must not weaken classification or parent publication rules.
        if not row["available"] or row["deleted"] or (ctx["kids"] and row["classification"] not in KIDS_ALLOWED):return False
        m=self._membership(c,row["id"]) if row["kind"]=="movie" else None
        if m:
            parent=c.execute("SELECT * FROM catalog_content WHERE id=?",(m["series_id"],)).fetchone()
            if not parent or parent["deleted"] or not parent["available"] or (ctx["kids"] and parent["classification"] not in KIDS_ALLOWED):return False
        return True
    def detail(self,token,tid):
        with self.connect() as c:
            ctx=self.catalog_context(c,token);row=self._row(c,tid)
            if self._teaser_allowed(c,ctx,row):
                t=self._present(c,ctx,row);t.update({"similar_ids":[],"similar":[],"availability_note":"Scheduled for release; media is unavailable until the configured window opens."})
                return t
        return super().detail(token,tid)
    def _popularity(self,c,since):
        views=defaultdict(set)
        for r in c.execute("SELECT DISTINCT profile_id,title_id FROM catalog_events WHERE event IN ('progress','complete','play') AND title_id IS NOT NULL AND created>=?",(since,)):
            views[r["title_id"]].add(r["profile_id"])
            m=self._membership(c,r["title_id"])
            if m:views[m["series_id"]].add(r["profile_id"])
        return {tid:len(ids) for tid,ids in views.items()}
    def _profile_watched(self,c,ctx,row,presented=None):
        """Completion, not a cursor position, determines watched state."""
        pid=ctx["profile_id"]
        if row["kind"]=="movie":
            progress=presented.get("progress") if presented is not None else self.state(c,pid,row["id"]).get("progress")
            return bool(progress and progress.get("completed"))
        episode_ids=[e["id"] for e in self._episode_rows(c,ctx,row["id"])]
        # Empty or unavailable series cannot be watched.
        return bool(episode_ids) and all(bool((self.state(c,pid,tid).get("progress") or {}).get("completed")) for tid in episode_ids)
    def _affinity(self,c,ctx):
        """Scores from real current profile data, never editor-seeded popularity."""
        pid=ctx["profile_id"];weights=defaultdict(int);people=defaultdict(int);excluded=set()
        for r in c.execute("SELECT title_id FROM catalog_recommendation_feedback WHERE profile_id=? AND hidden=1",(pid,)):excluded.add(r["title_id"])
        records=c.execute("""SELECT title_id,2 AS weight,0 AS finished FROM ag_watchlist WHERE profile_id=?
              UNION ALL SELECT title_id,CASE WHEN rating>=4 THEN rating WHEN rating<=2 THEN -2 ELSE 0 END,0 FROM ag_ratings WHERE profile_id=?
              UNION ALL SELECT title_id,CASE WHEN completed=1 THEN 3 ELSE 1 END,completed FROM ag_progress WHERE profile_id=? AND position_ms>0""",(pid,pid,pid))
        for record in records:
            if record["finished"]:excluded.add(record["title_id"])
            row=c.execute("SELECT * FROM catalog_content WHERE id=?",(record["title_id"],)).fetchone()
            if not self._allowed(c,ctx,row):continue
            metadata=self._metadata(c,row)
            for genre in metadata["genres"]:weights[genre]+=record["weight"]
            for person in metadata["cast"]+metadata["crew"]:people[_fold(person)]+=record["weight"]
        # Preferred interface metadata locale is a tie-breaker, not evidence of viewing taste.
        locale="en"
        if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='ag_profile_ui'").fetchone():
            row=c.execute("SELECT ui_language FROM ag_profile_ui WHERE profile_id=?",(pid,)).fetchone()
            if row:locale=row["ui_language"]
        return weights,people,excluded,locale
    def _apply_affinity(self,t,weights,people,excluded,locale):
        score=sum(weights.get(g,0) for g in t["genres"])+sum(people.get(_fold(p),0) for p in t["cast"]+t["crew"])
        t["recommendation_score"]=score
        t["recommendation_score_note"]="Local ordinal affinity from saved, rated and watched genres/credited people; not a real-world match percentage."
        t["recommended"]=bool(score>0 and t["id"] not in excluded and not t["watched"])
        t["preferred_metadata_match"]=bool(locale!="en" and locale in t["localizations"])
        return t
    def catalog(self,token,query="",genre="",year="",kind="",actor="",sort="featured",limit=100,offset=0,*,director="",language="",min_rating="",min_duration="",max_duration="",format="",recent=False,recommended=False,saved=False,liked=False,watched=False,unwatched=False,activity=""):
        query=_text(query,80,"Search",False,allow_joiners=True);genre=_text(genre,40,"Genre",False);actor=_text(actor,80,"Actor or crew",False);director=_text(director,80,"Director",False);language=_text(language,12,"Metadata language",False)
        if not isinstance(kind,str) or not isinstance(sort,str) or kind not in KIND_FILTERS or sort not in SORTS:fail(400,"filter","Unknown content kind or sort.")
        year=None if year in ("",None) else _number(year,1888,2100,"Year")
        min_rating=None if min_rating in ("",None) else _rating_number(min_rating)
        # Kept for compatibility with the older API and existing tests; there is no duration filter in corrected UI.
        minimum=None if min_duration in ("",None) else _number(min_duration,0,86400,"Minimum duration (seconds)")
        maximum=None if max_duration in ("",None) else _number(max_duration,0,86400,"Maximum duration (seconds)")
        if minimum is not None and maximum is not None and minimum>maximum:fail(422,"duration","Minimum duration cannot exceed maximum.")
        if language and not re.fullmatch(r"[a-z]{2}(?:-[A-Z]{2})?",language):fail(422,"language","Use an actual metadata locale such as en or ja; not audio availability.")
        format=_format_filter(format);recent=_filter_toggle(recent,"Recently added")
        chosen={"format":format,"genre":genre.casefold(),"year":year,"language":language,"kind":kind,"recent":recent,
            "recommended":_filter_toggle(recommended,"Recommended"),"saved":_filter_toggle(saved,"Saved"),"liked":_filter_toggle(liked,"Liked"),
            "watched":_filter_toggle(watched,"Watched"),"unwatched":_filter_toggle(unwatched,"Unwatched")}
        if activity:
            if not isinstance(activity,str) or activity not in ACTIVITY_LABELS:fail(422,"filter","Unknown activity filter.")
            chosen[activity]=True
        limit=_int(limit,1,100,"Limit");offset=_int(offset,0,10000,"Offset")
        with self.connect() as c:
            c.execute("BEGIN");ctx=self.catalog_context(c,token)
            registered={r["name"].casefold() for r in c.execute("SELECT name FROM catalog_genres")}
            if genre and genre.casefold() not in registered:fail(400,"genre","Unknown genre.")
            popularity=self._popularity(c,self.now()-7*DAY);weights,people,excluded,locale=self._affinity(c,ctx)
            candidates=[]
            for row in c.execute("SELECT * FROM catalog_content WHERE available=1 AND deleted=0"):
                if not self._allowed(c,ctx,row) or (row["kind"]=="series" and not self._episode_rows(c,ctx,row["id"])):continue
                t=self._apply_affinity(self._present(c,ctx,row),weights,people,excluded,locale)
                if min_rating is not None and (t["rating"]["average"] is None or t["rating"]["average"]<min_rating):continue
                if minimum is not None and t["duration"]<minimum:continue
                if maximum is not None and t["duration"]>maximum:continue
                credits=t["cast"]+t["crew"];directors=[p.split(":",1)[1].strip() for p in t["crew"] if p.casefold().startswith("director:")]
                if actor and not _fuzzy(actor," ".join(credits)):continue
                if director and not _fuzzy(director," ".join(directors)):continue
                short=" ".join([t["title"],str(t["year"]),*t["genres"],*credits,*[v["title"] for v in t["localizations"].values()]])
                long=" ".join([t["description"],t["tagline"],*[v["description"] for v in t["localizations"].values()]])
                relevance=_fuzzy(query,short,long)
                if query and not relevance:continue
                t["search_relevance"]=round(relevance,3) if query else None
                t["weekly_viewer_count"]=popularity.get(t["id"],0)
                t["popularity_scope"]="Distinct local profiles reporting preview activity, not a global streaming chart."
                candidates.append(t)
            def values(t,facet):
                if facet=="format":return [t["format_filter"]]
                if facet=="genre":return t["genres"]
                if facet=="year":return [t["year"]]
                if facet=="language":return list({"en",*t["localizations"]})
                if facet=="kind":return [t["kind"]]
                return [bool(t["recently_added"] if facet=="recent" else t.get(facet,False))]
            def matches(t,except_facet=None):
                for key,wanted in chosen.items():
                    if key==except_facet or wanted in ("",None,False):continue
                    opts=values(t,key)
                    if key=="genre":opts=[g.casefold() for g in opts]
                    if wanted not in opts:return False
                return True
            items=[t for t in candidates if matches(t)]
            def facet_options(key,labels=None,reverse=False):
                counts=Counter()
                for t in candidates:
                    if matches(t,key):counts.update(values(t,key))
                ordered=sorted(counts,reverse=reverse,key=lambda x:x if type(x) is int else str(x).casefold())
                return [{"value":str(v) if key=="year" else v,"label":str((labels or {}).get(v,v)),"count":counts[v]} for v in ordered if counts[v]>0]
            formats=facet_options("format",FORMAT_LABELS)
            gf=facet_options("genre");yf=facet_options("year",reverse=True);lf=facet_options("language",LANGUAGE_LABELS)
            kinds=facet_options("kind",{"movie":"Standalone concept","episode":"Anthology episode","series":"Anthology collection"})
            recent_count=sum(bool(t["recently_added"]) for t in candidates if matches(t,"recent"))
            activities=[]
            for key,label in ACTIVITY_LABELS.items():
                count=sum(bool(t[key]) for t in candidates if matches(t,key))
                if count:activities.append({"value":key,"label":label,"count":count})
            facets={"formats":formats,"genres":gf,"years":yf,"languages":lf,"kinds":kinds,"recently_added":recent_count,"activities":activities}
            keys={"featured":lambda t:(not t["featured"],-t["year"],t["title"].casefold()),
              "newest":lambda t:(-t["year"],-t["created"],t["title"].casefold()),"oldest":lambda t:(t["year"],t["title"].casefold()),
              "title":lambda t:(t["title"].casefold(),),"rating":lambda t:(-(t["rating"]["average"] or 0),-t["rating"]["count"],t["title"].casefold()),
              "popular":lambda t:(-t["weekly_viewer_count"],not t["featured"],t["title"].casefold()),
              "relevance":lambda t:(-(t["search_relevance"] or 0),not t["featured"],t["title"].casefold())}
            items.sort(key=keys[sort]);out={"titles":items[offset:offset+limit],"genres":[v["value"] for v in gf],"total":len(items),"limit":limit,"offset":offset,"years":[int(v["value"]) for v in yf],"languages":[v["value"] for v in lf],"sort":sort,
                "facets":facets,"applied":chosen,"catalogue_scope":"Fictional preview concepts and genuine local anthology collections; results and activity are for this active profile. Recently added reflects persistent catalog insertion date, not advertised release date."}
            c.commit();return out
    def suggest(self,token,query):
        q=_text(query,80,"Search",False,allow_joiners=True)
        if not q:
            with self.connect() as c:self.catalog_context(c,token)
            return {"titles":[]}
        r=self.catalog(token,query=q,sort="relevance",limit=8)
        return {"titles":[{key:t.get(key) for key in ("id","title","kind","format","year","genre","poster","play_title_id","search_relevance","localizations")} for t in r["titles"]]}
    def _history_enabled(self,c,ctx):
        if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='ag_account_details'").fetchone():return True
        row=c.execute("SELECT history_enabled FROM ag_account_details WHERE account_id=?",(ctx["account_id"],)).fetchone()
        return bool(row[0]) if row is not None else True
    def _record_event(self,c,ctx,event,tid=None,metric=None,label=None,throttle=True):
        if not self._history_enabled(c,ctx):return False
        now=self.now();pid=ctx["profile_id"]
        c.execute("DELETE FROM catalog_events WHERE created<?",(now-90*DAY,))
        if throttle and c.execute("SELECT COUNT(*) FROM catalog_events WHERE profile_id=? AND created>=?",(pid,now-60)).fetchone()[0]>=120:fail(429,"event_limit","Too many diagnostic events. Try again in a minute.")
        c.execute("INSERT INTO catalog_events(profile_id,title_id,event,created,metric_ms,search_label) VALUES(?,?,?,?,?,?)",(pid,tid,event,now,metric,label))
        c.execute("""DELETE FROM catalog_events WHERE profile_id=? AND id NOT IN
             (SELECT id FROM catalog_events WHERE profile_id=? ORDER BY id DESC LIMIT 10000)""",(pid,pid))
        return True
    def progress(self,token,tid,position_ms,completed,profile_id):
        _int(position_ms,0,86_400_000,"Position milliseconds");_bool(completed,"completed")
        with self.tx() as c:
            ctx=self.require_active_profile(c,token,profile_id);row=self._get_visible(c,ctx,tid)
            if row["kind"]!="movie":fail(422,"episode","Record progress for a playable title.")
            duration=self._duration_ms(c,row)
            if position_ms>duration or (completed and position_ms<max(0,duration-300)):fail(422,"progress","Position/completion must fit the actual clip duration.")
            if not self._history_enabled(c,ctx):return {**self._present(c,ctx,row),"history_enabled":False}
            prior=self.state(c,ctx["profile_id"],tid).get("progress")
            self.progress_set(c,ctx,tid,position_ms,completed,duration)
            # Store real saved playback position events; never treat seeks or positions as watched minutes.
            if position_ms>0:
                if completed and (not prior or not prior["completed"]):
                    self._record_event(c,ctx,"complete",tid,position_ms,throttle=False)
                elif not prior or prior["position_ms"]!=position_ms:
                    recent=c.execute("SELECT 1 FROM catalog_events WHERE profile_id=? AND title_id=? AND event='progress' AND created>=?",(ctx["profile_id"],tid,self.now()-15)).fetchone()
                    if not recent:self._record_event(c,ctx,"progress",tid,position_ms,throttle=False)
            return self._present(c,ctx,row)
    def playback_event(self,token,profile_id,tid,event,value_ms=None):
        if not isinstance(event,str) or event not in EVENTS:fail(422,"event","Unsupported playback diagnostic.")
        if value_ms is not None:
            _int(value_ms,0,120000,"Measured milliseconds")
            if event!="startup":fail(422,"event","Timing values are accepted only for reported playback startup.")
        with self.tx() as c:
            ctx=self.require_active_profile(c,token,profile_id);row=self._get_visible(c,ctx,tid)
            if row["kind"]!="movie":fail(422,"event","Send diagnostics for real playable media only.")
            recorded=self._record_event(c,ctx,event,tid,value_ms)
            return {"ok":True,"recorded":recorded}
    @staticmethod
    def _search_result(c,pid,enabled=True):
        history=[dict(r) for r in c.execute("SELECT query,created FROM catalog_search_history WHERE profile_id=? ORDER BY created DESC,rowid DESC LIMIT 25",(pid,))]
        return {"ok":True,"history":history,"searches":[r["query"] for r in history],"history_enabled":enabled}
    def search_history(self,token):
        with self.connect() as c:
            ctx=self.catalog_context(c,token);return self._search_result(c,ctx["profile_id"],self._history_enabled(c,ctx))
    def search_clear(self,token,profile_id):
        with self.tx() as c:
            ctx=self.require_active_profile(c,token,profile_id);pid=ctx["profile_id"]
            c.execute("DELETE FROM catalog_search_history WHERE profile_id=?",(pid,))
            c.execute("DELETE FROM catalog_events WHERE profile_id=? AND event='search'",(pid,))
            return self._search_result(c,pid,self._history_enabled(c,ctx))
    def search_record(self,token,query,profile_id):
        q=_text(query,80,"Search",allow_joiners=True)
        with self.tx() as c:
            ctx=self.require_active_profile(c,token,profile_id);pid=ctx["profile_id"]
            if not self._history_enabled(c,ctx):return self._search_result(c,pid,False)
            c.execute("DELETE FROM catalog_search_history WHERE profile_id=? AND normalized=?",(pid,q.casefold()))
            c.execute("INSERT INTO catalog_search_history VALUES(?,?,?,?)",(pid,q,q.casefold(),self.now()))
            c.execute("""DELETE FROM catalog_search_history WHERE profile_id=? AND rowid NOT IN
                (SELECT rowid FROM catalog_search_history WHERE profile_id=? ORDER BY created DESC,rowid DESC LIMIT 25)""",(pid,pid))
            # Do not expose raw cross-user query text; only recognize exact public title/genre labels.
            label=None
            for row in c.execute("SELECT * FROM catalog_content WHERE available=1 AND deleted=0"):
                if self._allowed(c,ctx,row) and _fold(row["title"])==_fold(q):label=row["title"];break
            if label is None:
                for g in c.execute("SELECT name FROM catalog_genres"):
                    if _fold(g["name"])==_fold(q):label=g["name"];break
            self._record_event(c,ctx,"search",label=label)
            return self._search_result(c,pid)
    def trending_searches(self,token):
        with self.connect() as c:
            ctx=self.catalog_context(c,token)
            allowed_labels=set()
            for row in c.execute("SELECT * FROM catalog_content WHERE available=1 AND deleted=0"):
                if self._allowed(c,ctx,row):
                    allowed_labels.add(row["title"]);allowed_labels.update(self._metadata(c,row)["genres"])
            rows=c.execute("""SELECT search_label AS query,COUNT(DISTINCT profile_id) AS count FROM catalog_events
                  WHERE event='search' AND search_label IS NOT NULL AND created>=? GROUP BY search_label
                  HAVING count>=3 ORDER BY count DESC,query LIMIT 30""",(self.now()-7*DAY,)).fetchall()
            return {"searches":[dict(r) for r in rows if r["query"] in allowed_labels][:10],"note":"Catalogue-recognized labels only, at least three distinct profiles; raw searches are never exposed."}
    def feedback(self,token,tid,enabled,profile_id):
        _bool(enabled,"enabled")
        with self.tx() as c:
            ctx=self.require_active_profile(c,token,profile_id);row=self._get_visible(c,ctx,tid)
            if enabled:c.execute("INSERT INTO catalog_recommendation_feedback VALUES(?,?,1,?) ON CONFLICT(profile_id,title_id) DO UPDATE SET hidden=1,created=excluded.created",(ctx["profile_id"],tid,self.now()))
            else:c.execute("DELETE FROM catalog_recommendation_feedback WHERE profile_id=? AND title_id=?",(ctx["profile_id"],tid))
            return {"ok":True,"title_id":tid,"hidden":enabled}
    def progress_remove(self,token,tid,profile_id):
        _identifier(tid)
        with self.tx() as c:
            ctx=self.require_active_profile(c,token,profile_id)
            c.execute("DELETE FROM ag_progress WHERE profile_id=? AND title_id=?",(ctx["profile_id"],tid))
            # Delete telemetry for this specific title and profile as part of removal; other profiles untouched.
            c.execute("DELETE FROM catalog_events WHERE profile_id=? AND title_id=?",(ctx["profile_id"],tid))
            return {"ok":True,"title_id":tid}
    def season_watched(self,token,season_id,profile_id):
        with self.tx() as c:
            ctx=self.require_active_profile(c,token,profile_id);season=self._season(c,season_id)
            if not self._history_enabled(c,ctx):fail(409,"history_disabled","Enable playback history in account preferences before marking a season watched.")
            self._get_visible(c,ctx,season["series_id"]);rows=[r for r in self._episode_rows(c,ctx,season["series_id"]) if r["season_id"]==season_id]
            if not rows:fail(422,"season","No currently available episodes in this season.")
            for row in rows:
                duration=self._duration_ms(c,row);self.progress_set(c,ctx,row["id"],duration,True,duration)
                self._record_event(c,ctx,"manual_complete",row["id"],duration,throttle=False)
            return {"ok":True,"season_id":season_id,"title_ids":[r["id"] for r in rows],"count":len(rows)}
    def admin_schedule(self,token,obj):
        _body_fields(obj,("title_id","available","available_from","available_until"))
        with self.tx() as c:
            ctx=self.catalog_context(c,token,require_admin=True);row=self._row(c,obj["title_id"])
            published=_bool(obj["available"],"available")
            start=None if obj["available_from"] is None else _int(obj["available_from"],0,4_133_980_800,"Available from UTC seconds")
            end=None if obj["available_until"] is None else _int(obj["available_until"],0,4_133_980_800,"Available until UTC seconds")
            if start is not None and end is not None and start>=end:fail(422,"schedule","Release must precede expiration.")
            raw=self._metadata(c,row);raw["available"]=bool(published);self._validate_content(c,raw)
            c.execute("UPDATE catalog_content SET available=? WHERE id=?",(published,row["id"]))
            c.execute("INSERT INTO catalog_schedule VALUES(?,?,?) ON CONFLICT(content_id) DO UPDATE SET available_from=excluded.available_from,available_until=excluded.available_until",(row["id"],start,end))
            self._catalog_audit(c,ctx,"schedule_content",row["id"]);updated=self._row(c,row["id"])
            return {"ok":True,"title_id":row["id"],"title":self._present(c,ctx,updated,admin=True,details=True)}
    def _recommendation_rank(self,c,ctx):
        weights,people,excluded,locale=self._affinity(c,ctx)
        counts=self._popularity(c,self.now()-7*DAY);items=[]
        for row in c.execute("SELECT * FROM catalog_content WHERE available=1 AND deleted=0"):
            if row["id"] in excluded or not self._allowed(c,ctx,row) or (row["kind"]=="series" and not self._episode_rows(c,ctx,row["id"])):continue
            t=self._apply_affinity(self._present(c,ctx,row),weights,people,excluded,locale)
            if t["watched"]:continue
            t["weekly_viewer_count"]=counts.get(t["id"],0);items.append(t)
        items.sort(key=lambda t:(-t["recommendation_score"],not t["preferred_metadata_match"],-t["weekly_viewer_count"],not t["featured"],-t["year"],t["title"].casefold()))
        return items,weights,excluded
    def recommendations(self,token):
        with self.connect() as c:
            c.execute("BEGIN");ctx=self.catalog_context(c,token)
            items,weights,_=self._recommendation_rank(c,ctx);chosen=items[:10];personal=any(t["recommendation_score"]>0 for t in chosen)
            result={"personalized":personal,"reason":"Based on this profile's actual saved, rated and viewed genres and credited people; hidden/completed titles excluded." if personal else "Editorial and actual viewing-popularity selection; no matching profile activity yet.",
                    "genres":sorted(g for g,w in weights.items() if w>0),"favourite_genres":[{"genre":g,"weight":w} for g,w in sorted(weights.items(),key=lambda x:(-x[1],x[0])) if w>0],"titles":chosen,"scope":"Calculated from the active local profile; no external ratings or charts."}
            c.commit();return result
    def discover(self,token):
        with self.connect() as c:
            c.execute("BEGIN");ctx=self.catalog_context(c,token);now=self.now()
            day=self._popularity(c,now-DAY);week=self._popularity(c,now-7*DAY)
            visible=[];upcoming=[]
            for row in c.execute("SELECT * FROM catalog_content WHERE available=1 AND deleted=0"):
                if self._teaser_allowed(c,ctx,row):
                    window=self._effective_window(c,row)
                    if window["available_from"] is not None and window["available_from"]<=now+30*DAY:
                        teaser=self._present(c,ctx,row);teaser["availability_note"]="Scheduled for release; not currently playable.";upcoming.append(teaser)
                    continue
                if not self._allowed(c,ctx,row) or (row["kind"]=="series" and not self._episode_rows(c,ctx,row["id"])):continue
                t=self._present(c,ctx,row);t["weekly_viewer_count"]=week.get(t["id"],0);t["today_viewer_count"]=day.get(t["id"],0);visible.append(t)
            def trending(counts):
                return sorted([t for t in visible if counts.get(t["id"],0)>0],key=lambda t:(-counts[t["id"]],-t["year"],t["title"].casefold()))[:10]
            ranked,weights,excluded=self._recommendation_rank(c,ctx);top=ranked[:10]
            personal=any(t["recommendation_score"]>0 for t in top)
            latest=None
            for r in c.execute("SELECT t.* FROM catalog_content t JOIN ag_progress p ON t.id=p.title_id WHERE p.profile_id=? AND p.position_ms>0 ORDER BY p.updated DESC,t.id",(ctx["profile_id"],)):
                if self._allowed(c,ctx,r):latest=self._metadata(c,r);break
            because=[]
            if latest:
                genres=set(latest["genres"]);because=[t for t in ranked if t["id"]!=latest["id"] and genres&set(t["genres"])][:8]
            recent=sorted([t for t in visible if t["recently_added"]],key=lambda t:(-t["created"],-t["year"],t["title"].casefold()))[:12]
            leaving=sorted([t for t in visible if t["effective_available_until"] is not None and now<t["effective_available_until"]<=now+7*DAY],key=lambda t:t["effective_available_until"])[:12]
            # A hidden gem requires actual positive audience evidence, not an invented rating.
            gems=sorted([t for t in visible if t["rating"]["count"]>=2 and t["rating"]["average"]>=4 and week.get(t["id"],0)<=3 and t["id"] not in excluded],key=lambda t:(-t["rating"]["average"],-t["rating"]["count"],t["title"].casefold()))[:10]
            latest_state={r["title_id"]:r["updated"] for r in c.execute("SELECT title_id,updated FROM ag_progress WHERE profile_id=? AND position_ms>0",(ctx["profile_id"],))}
            saved_order={r["title_id"]:r["added"] for r in c.execute("SELECT title_id,added FROM ag_watchlist WHERE profile_id=?",(ctx["profile_id"],))}
            recently_watched=sorted([t for t in visible if t["id"] in latest_state],key=lambda t:(-latest_state[t["id"]],t["title"].casefold()))[:12]
            saved_collection=sorted([t for t in visible if t["id"] in saved_order],key=lambda t:(-saved_order[t["id"]],t["title"].casefold()))[:12]
            result={"trending_today":trending(day),"trending_week":trending(week),"top10":top,"because_watched":because,
                "favourite_genres":[{"genre":g,"weight":w} for g,w in sorted(weights.items(),key=lambda x:(-x[1],x[0])) if w>0],
                "recently_watched":recently_watched,"saved_collection":saved_collection,"unwatched_discoveries":[t for t in ranked if t["unwatched"]][:12],
                "because_title":latest["title"] if latest else None,"hidden_gems":gems,"new_and_noteworthy":recent,"recently_added":recent,
                "coming_soon":sorted(upcoming,key=lambda t:t["effective_available_from"])[:12],"leaving_soon":leaving,
                "recommendation_reason":"Personalized from actual saved, rated and viewed content." if personal else "Editorial/popularity fallback; no matching profile activity yet.",
                "trending_note":"Distinct profiles with actual playback/start or completion reports in rolling 24 hours/7 days; empty is valid."}
            c.commit();return result
    def admin_bulk_content(self,token,obj):
        """Bounded all-or-nothing import/edit of metadata for already registered assets."""
        _body_fields(obj,("action","records"))
        if obj["action"] not in ("create","update") or not isinstance(obj["records"],list) or not 1<=len(obj["records"])<=20:
            fail(422,"bulk","Choose create or update and 1–20 records.")
        items=[];seen=set();action=obj["action"]
        for record in obj["records"]:
            if not isinstance(record,dict) or record.get("kind") not in ("movie","series"):
                fail(422,"bulk","Each record needs kind movie or series.")
            payload=dict(record);kind=payload.pop("kind");tid=_identifier(payload.get("id"))
            if tid in seen:fail(422,"bulk","Duplicate content ID within bulk request.")
            seen.add(tid);items.append((kind,payload))
        with self.tx() as c:
            ctx=self.catalog_context(c,token,require_admin=True);changed=[]
            for kind,payload in items:
                try:
                    patch,duration=self._content_payload(payload,kind,action=="update")
                    if action=="create":
                        patch["kind"]=kind;d=self._insert_content(c,patch)
                    else:
                        row=self._row(c,patch["id"])
                        if row["kind"]!=kind:fail(404,"title","Content kind does not match.")
                        raw=self._metadata(c,row);raw.update(patch);raw["kind"]=kind;d=self._validate_content(c,raw)
                        c.execute("UPDATE catalog_content SET title=?,description=?,tagline=?,year=?,classification=?,poster=?,backdrop=?,clip=?,trailer=?,subtitle=?,featured=?,available=? WHERE id=?",
                            (d["title"],d["description"],d["tagline"],d["year"],d["classification"],d["poster"],d["backdrop"],d["clip"],d["trailer"],d["subtitle"],d["featured"],d["available"],d["id"]))
                        self._write_metadata(c,d)
                    row=self._row(c,d["id"])
                    if duration is not None and (kind!="movie" or type(duration) is not int or duration!=(self._duration_ms(c,row)+999)//1000):
                        fail(422,"duration","Duration must match the registered clip.")
                    self._catalog_audit(c,ctx,"bulk_"+action+"_"+kind,d["id"]);changed.append({"id":d["id"],"kind":kind,"title":d["title"]})
                except APIError as e:
                    fail(e.status,e.code,"Bulk record "+payload["id"]+": "+str(e)+" (no changes committed).")
            return {"ok":True,"action":action,"count":len(changed),"records":changed}
    def admin_audit_log(self,token,limit=100):
        limit=_int(limit,1,100,"Limit")
        with self.connect() as c:
            self.catalog_context(c,token,require_admin=True)
            return {"events":[dict(r) for r in c.execute("""SELECT a.id,a.account_id,a.action,a.target,a.created,u.username FROM catalog_admin_audit a
                LEFT JOIN ag_accounts u ON a.account_id=u.id ORDER BY a.id DESC LIMIT ?""",(limit,))],"note":"Server-generated successful content administration operations. No credentials, request bodies or private viewing detail."}
    def admin_analytics(self,token):
        with self.connect() as c:
            c.execute("BEGIN");self.catalog_context(c,token,require_admin=True);now=self.now()
            def count(sql,args=()):return c.execute(sql,args).fetchone()[0]
            def active(since,until):
                return {r[0] for r in c.execute("""SELECT DISTINCT p.account_id FROM catalog_events e JOIN ag_profiles p ON p.id=e.profile_id
                    WHERE e.created>=? AND e.created<?""",(since,until))}
            dau=len(active(now-DAY,now+1));mau=len(active(now-30*DAY,now+1));last=active(now-7*DAY,now+1);previous=active(now-14*DAY,now-7*DAY)
            retention=round(100*len(last&previous)/len(previous),1) if previous else None
            viewer_counts=self._popularity(c,now-30*DAY)
            content=[];series=[]
            for tid,n in viewer_counts.items():
                row=c.execute("SELECT title,kind FROM catalog_content WHERE id=?",(tid,)).fetchone()
                if not row:continue
                item={"id":tid,"title":row["title"],"distinct_viewing_profiles":n}
                if row["kind"]=="series":series.append(item)
                elif not self._membership(c,tid):content.append(item)
            sort=lambda x:(-x["distinct_viewing_profiles"],x["title"].casefold());content.sort(key=sort);series.sort(key=sort)
            genres=[{"genre":r["genre"],"distinct_viewing_profiles":r["n"]} for r in c.execute("""
                SELECT g.genre,COUNT(DISTINCT e.profile_id) AS n FROM catalog_events e JOIN catalog_content_genres g ON g.content_id=e.title_id
                WHERE e.created>=? AND e.event IN('progress','complete','play') GROUP BY g.genre ORDER BY n DESC,g.genre LIMIT 12""",(now-30*DAY,))]
            pairs=count("SELECT COUNT(*) FROM (SELECT DISTINCT profile_id,title_id FROM catalog_events WHERE event IN('progress','play','complete') AND title_id IS NOT NULL AND created>=?)",(now-30*DAY,))
            complete=count("SELECT COUNT(*) FROM (SELECT DISTINCT profile_id,title_id FROM catalog_events WHERE event='complete' AND title_id IS NOT NULL AND created>=?)",(now-30*DAY,))
            pos=count("SELECT AVG(position_ms) FROM ag_progress WHERE updated>=? AND position_ms>0",(now-30*DAY,))
            startup=count("SELECT AVG(metric_ms) FROM catalog_events WHERE event='startup' AND metric_ms IS NOT NULL AND created>=?",(now-30*DAY,))
            assets=[dict(r) for r in c.execute("SELECT path,bytes FROM catalog_assets")]
            referenced={row[f] for row in c.execute("SELECT poster,backdrop,clip,trailer,subtitle FROM catalog_content") for f in ("poster","backdrop","clip","trailer","subtitle") if row[f]}
            missing=0
            for a in assets:
                p=self.catalog_asset_root/a["path"]
                if not p.is_file() or not p.resolve().is_relative_to(self.catalog_asset_root):missing+=1
            result={"daily_active_users":dau,"monthly_active_users":mau,
              "new_registrations":count("SELECT COUNT(*) FROM ag_accounts WHERE guest=0 AND created>=?",(now-30*DAY,)),
              "most_watched_movies":content[:10],"most_watched_series":series[:10],"popular_genres":genres,
              "playback_sessions_profile_title_pairs":pairs,"playback_completion_pairs":complete,
              "completion_rate":round(100*complete/pairs,1) if pairs else None,
              "average_saved_position_seconds":round(pos/1000,2) if pos is not None else None,
              "average_reported_startup_ms":round(startup,1) if startup is not None else None,
              "playback_failures":count("SELECT COUNT(*) FROM catalog_events WHERE event='error' AND created>=?",(now-30*DAY,)),
              "buffering_events":count("SELECT COUNT(*) FROM catalog_events WHERE event='buffer_start' AND created>=?",(now-30*DAY,)),
              "search_activity":count("SELECT COUNT(*) FROM catalog_events WHERE event='search' AND created>=?",(now-30*DAY,)),
              "weekly_return_rate":retention,"weekly_return_sample":len(previous),
              "manual_season_completion_events":count("SELECT COUNT(*) FROM catalog_events WHERE event='manual_complete' AND created>=?",(now-30*DAY,)),
              "registered_media_bytes":sum(a["bytes"] for a in assets),"missing_media_assets":missing,"orphaned_media_assets":[a["path"] for a in assets if a["path"] not in referenced],
              "notes":{"active":"Distinct accounts with recorded playback, manual completion or search activity, including guests still retained; rolling 24h/30d.",
              "registrations":"New non-guest accounts in 30 days, including operator-provisioned accounts.",
              "watching":"Distinct profiles reporting play/progress/completion by title; series aggregates actual member episode activity. No cumulative watch-minute claim.",
              "positions":"Latest saved positive media positions (not elapsed watch duration; seeking affects position).",
              "completion":"Distinct profile/title pairs that reported actual ending, not manual season marking.",
              "diagnostics":"Client-reported startup/error/buffering events, not inferred performance. Null means no measured samples.",
              "retention":"Share of accounts active in prior seven days also recorded as active in latest seven days; null when there is no prior-week sample.",
              "privacy":"Opted-out profiles produce no new events; raw queries are not shared. Guest expiry deletes their events. Retention 90 days, max 10,000 events/profile."}}
            c.commit();return result

def handle_catalog_advanced_route(handler,method,path,query,token):
    """Route advanced endpoints before baseline handle_catalog_route."""
    store=handler.server.store
    if method in ("GET","HEAD"):
        if path in ("/api/catalog","/api/search"):
            q=_query(query,("q","genre","year","kind","actor","director","language","min_rating","min_duration","max_duration","sort","limit","offset","format","recent","recently_added","recommended","saved","liked","watched","unwatched","activity"))
            if "recent" in q and "recently_added" in q:fail(400,"query","Specify only one recent filter.")
            handler.reply(200,store.catalog(token,q.get("q",""),q.get("genre",""),q.get("year",""),q.get("kind",""),q.get("actor",""),
                q.get("sort","relevance" if q.get("q") else "featured"),_query_int(q.get("limit"),100),_query_int(q.get("offset"),0),
                director=q.get("director",""),language=q.get("language",""),min_rating=q.get("min_rating",""),min_duration=q.get("min_duration",""),max_duration=q.get("max_duration",""),format=q.get("format",""),recent=q.get("recent",q.get("recently_added","")),recommended=q.get("recommended",""),saved=q.get("saved",""),liked=q.get("liked",""),watched=q.get("watched",""),unwatched=q.get("unwatched",""),activity=q.get("activity","")));return True
        routes={"/api/discover":store.discover,"/api/search/trending":store.trending_searches,"/api/admin/analytics":store.admin_analytics}
        if path in routes:_query(query,());handler.reply(200,routes[path](token));return True
        if path=="/api/admin/audit":
            q=_query(query,("limit",));handler.reply(200,store.admin_audit_log(token,_query_int(q.get("limit"),100)));return True
    if method=="POST":
        if path=="/api/admin/content/bulk":
            _query(query,());
            with store.connect() as c:store.catalog_context(c,token,require_admin=True)
            handler.reply(200,store.admin_bulk_content(token,handler.body(max_bytes=65536)));return True
        if path in ("/api/playback/event","/api/recommendation/feedback","/api/progress/remove","/api/seasons/watched","/api/admin/schedule"):
            _query(query,());obj=handler.body()
            if path=="/api/playback/event":
                _body_fields(obj,("profile_id","title_id","event"),("value_ms",));r=store.playback_event(token,obj["profile_id"],obj["title_id"],obj["event"],obj.get("value_ms"))
            elif path=="/api/recommendation/feedback":
                _body_fields(obj,("title_id","profile_id","enabled"));r=store.feedback(token,obj["title_id"],obj["enabled"],obj["profile_id"])
            elif path=="/api/progress/remove":
                _body_fields(obj,("title_id","profile_id"));r=store.progress_remove(token,obj["title_id"],obj["profile_id"])
            elif path=="/api/seasons/watched":
                _body_fields(obj,("season_id","profile_id"));r=store.season_watched(token,obj["season_id"],obj["profile_id"])
            else:r=store.admin_schedule(token,obj)
            handler.reply(200,r);return True
    return False
