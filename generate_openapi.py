"""Generate a local descriptive OpenAPI contract for the inspected master_server/catalog routes."""
import json
from pathlib import Path
S={"type":"string"};I={"type":"integer"};B={"type":"boolean"};N={"type":"integer","nullable":True};A={"type":"array","items":S}
fields={"username":S,"password":S,"current_password":S,"new_password":S,"recovery_code":S,"name":S,"color":S,"kids":B,
"profile_id":I,"account_id":I,"disabled":B,"reduce_motion":B,"subtitles":S,"audio_language":S,"autoplay_next":B,
"title_id":S,"enabled":B,"position_ms":I,"completed":B,"value":N,"rating":N,"query":S,"title":S,"description":S,
"tagline":S,"year":I,"genres":A,"genre":S,"classification":S,"cast":A,"crew":A,"poster":S,"backdrop":S,
"featured":B,"available":B,"trailer":{"type":"string","nullable":True},"localizations":{"type":"object"},
"clip":S,"subtitle":{"type":"string","nullable":True},"duration":I,"series_id":S,"season_id":I,"number":I,"new_name":S,"kind":S,"data":{"type":"string","format":"byte"}}
paths={}
def operation(path,method,summary,required=(),optional=(),status=200,public=False,admin=False,query=(),patharg=None,media=None,types=None):
    props={k:(types or {}).get(k,fields.get(k,S)) for k in (*required,*optional)}
    obj={"summary":summary,"tags":["Admin" if admin else "Media" if media else "Accounts" if "/password" in path or "/profiles" in path or path in ("/api/signup","/api/login","/api/logout","/api/guest","/api/me","/api/settings") else "Catalog"],
         "security":[] if public else [{"sessionCookie":[]}] if method=="get" else [{"sessionCookie":[],"csrfHeader":[]}],
         "responses":{str(status):{"description":"Success","content":{media or "application/json":{"schema":{"type":"string","format":"binary"} if media else {"type":"object","additionalProperties":True}}}},
                      "default":{"description":"Error; status depends on failure (validation, auth, permission, rate limit, storage)","content":{"application/json":{"schema":{"$ref":"#/components/schemas/Error"}}}}}}
    if admin:obj["description"]="Requires administrator role; ordinary users cannot perform this operation."
    ps=[{"name":q,"in":"query","schema":I if q in ("limit","offset") else S} for q in query]
    if patharg:ps.append({"name":patharg,"in":"path","required":True,"schema":S})
    if method=="post":
        ps.append({"name":"Origin","in":"header","required":True,"schema":S,"description":"Must match local application origin."})
        obj["requestBody"]={"required":True,"content":{"application/json":{"schema":{"type":"object","properties":props,"required":list(required),"additionalProperties":False}}}}
    if media=="video/mp4":
        ps.append({"name":"Range","in":"header","required":False,"schema":S})
        obj["responses"]["206"]={"description":"Partial video content","headers":{"Content-Range":{"schema":S},"Accept-Ranges":{"schema":S}},"content":{"video/mp4":{"schema":{"type":"string","format":"binary"}}}}
        obj["responses"]["416"]={"description":"Invalid or unsatisfiable range","headers":{"Content-Range":{"schema":S}}}
    if ps:obj["parameters"]=ps
    paths.setdefault(path,{})[method]=obj
def get(path,summary,**kw):operation(path,"get",summary,**kw)
def post(path,summary,*args,**kw):operation(path,"post",summary,*args,**kw)
get("/api/health","Local health check",public=True);get("/api/me","Read signed-in session and active profile")
post("/api/signup","Create viewer account",("username","password"),("device_label",),status=201,public=True)
post("/api/login","Authenticate account",("username","password"),("device_label",),public=True)
post("/api/guest","Create isolated fictional guest workspace",(),("device_label",),status=201,public=True)
post("/api/password/recover","Recover with private recovery code",("username","recovery_code","new_password"),public=True)
post("/api/logout","End current session")
post("/api/password/recovery-code","Rotate account recovery code",("current_password",))
post("/api/account/password","Change password and rotate session",("current_password","new_password"))
for action,req,opt,status in [("select",("profile_id",),("pin",),200),("create",("name","color"),("kids",),201),("update",("profile_id","name","color"),("kids",),200),("delete",("profile_id",),(),200)]:
    post("/api/profiles/"+action,action.title()+" profile",req,opt,status=status)
post("/api/settings","Save profile playback and accessibility preferences",("profile_id","reduce_motion"),("subtitles","audio_language","autoplay_next"))
post("/api/history/clear","Clear active profile watch history",("profile_id",))
for path in ("/api/catalog","/api/search"):get(path,"Query server-side catalog",query=("q","genre","year","kind","actor","director","language","min_rating","min_duration","max_duration","format","recent","recommended","saved","liked","watched","unwatched","sort","limit","offset"))
for kind in ("titles","series","episodes"):get("/api/"+kind+"/{id}","Read visible "+kind+" detail",patharg="id")
for path in ("/api/search/suggest","/api/search/suggestions"):get(path,"Live search suggestions",query=("q",))
for path,summary in [("search/history","Read active profile search history"),("library","Read watchlist and playback state"),("recommendations","Read profile recommendations")]:get("/api/"+path,summary)
post("/api/watchlist","Add or remove title from active My List",("title_id","enabled","profile_id"))
post("/api/like","Save title preference",("title_id","enabled","profile_id"))
post("/api/progress","Persist position and completion",("title_id","position_ms","completed","profile_id"))
for suffix in ("ratings","rate"):
    post("/api/"+suffix,"Rate title; specify exactly one of value or rating (null clears)",("title_id","profile_id"),("value","rating"))
post("/api/search/history","Record search",("query","profile_id"))
post("/api/search/history/clear","Clear active profile search history",("profile_id",))
for name in ("users","catalog","assets","stats"):get("/api/admin/"+name,"List administrative "+name,admin=True)
for path,req in [("users/status",("account_id","disabled")),("users/revoke",("account_id",)),("profiles/update",("account_id","profile_id","name","color","kids")),("profiles/delete",("account_id","profile_id"))]:
    post("/api/admin/"+path,"Manage "+path.replace("/"," "),req,admin=True)
base=("title","description","year","classification","poster","backdrop")
extra=("tagline","genres","genre","cast","crew","featured","available","trailer","localizations")
for kind in ("titles","series"):
    movie=("clip","subtitle","duration") if kind=="titles" else ()
    post("/api/admin/"+kind,"Create "+kind+"; provide genres or genre",("id",)+base+(("clip",) if movie else ()),extra+(("subtitle","duration") if movie else ()),status=201,admin=True)
    post("/api/admin/"+kind+"/update","Update "+kind,("id",),base+extra+movie,admin=True)
    post("/api/admin/"+kind+"/delete","Archive "+kind,("id",),admin=True)
for kind,create,update,opt,delete,types in [
  ("seasons",("series_id","number","title"),("id",),("number","title"),("id",),{"id":I}),
  ("episodes",("season_id","title_id","number"),("title_id",),("season_id","number"),("title_id",),{}),
  ("genres",("name",),("name","new_name"),(),("name",),{})]:
    post("/api/admin/"+kind,"Create "+kind,create,status=201,admin=True,types=types)
    post("/api/admin/"+kind+"/update","Update "+kind,update,opt,admin=True,types=types)
    post("/api/admin/"+kind+"/delete","Delete or detach "+kind,delete,admin=True,types=types)
post("/api/admin/artwork/upload","Upload validated JPEG poster/backdrop as bounded base64",("kind","name","data"),status=201,admin=True)
get("/assets/clips/{filename}","Authenticated local MP4 (GET supports one byte range)",patharg="filename",media="video/mp4")
get("/assets/subtitles/{filename}","Authenticated local WebVTT",patharg="filename",media="text/vtt")
for kind in ("posters","backdrops"):get("/assets/"+kind+"/{filename}","Local artwork",public=True,patharg="filename",media="image/jpeg")
# Integrated phase 2: inspected master_server, catalog_advanced, accounts_advanced,
# and stream_routes dispatchers. Engagement remains an optional separate extension.
fields.update({"display_name":S,"email":S,"locale":{"type":"string","enum":["en","ja","hi","te","es","fr","de","ko","zh"]},
"notifications":{"type":"object","properties":{"news":B,"security":B},"required":["news","security"],"additionalProperties":False},
"history_enabled":B,"device_label":S,"session_id":{"type":"string","pattern":"^[0-9a-f]{32}$"},"device_id":I,
"scope":{"type":"string","enum":["others","all"]},"pin":{"type":"string","nullable":True,"pattern":"^[0-9]{6}$"},
"confirmation":{"type":"string","enum":["DELETE MY ACCOUNT"]},"plan":{"type":"string","enum":["starter","standard","premium"]},
"cycle":{"type":"string","enum":["monthly","annual"]},"ui_language":{"type":"string","enum":["en","ja","hi","te","es","ko","fr","de"]},
"tv_mode":B,"hover_preview":B,"event":{"type":"string","enum":["play","pause","seek","buffer_start","buffer_end","error","startup"]},
"value_ms":{"type":"integer","minimum":0,"maximum":120000,"nullable":True},"available_from":N,"available_until":N,
"action":{"type":"string","enum":["create","update"]},"records":{"type":"array","minItems":1,"maxItems":20,"items":{"type":"object","required":["kind","id"],"additionalProperties":True}}})
for name in ("signup","login","guest"):
    paths["/api/"+name]["post"]["requestBody"]["content"]["application/json"]["schema"]["properties"]["device_label"]=S
paths["/api/profiles/select"]["post"]["requestBody"]["content"]["application/json"]["schema"]["properties"]["pin"]=fields["pin"]
get("/api/account","Read own persistent account settings, membership, devices and activity")
get("/api/account/export","Export own account data; excludes credentials, hashes and raw session secrets")
post("/api/account/update","Update account preferences; email is optional information only, no email delivery",("display_name","email","locale","notifications","history_enabled"))
post("/api/account/sessions/revoke","Revoke another own session by public session ID",("session_id",))
post("/api/account/sessions/signout","Sign out all or other own sessions",("scope",))
post("/api/account/devices/revoke","Revoke another own browser device",("device_id",))
post("/api/account/pin","Configure parental PIN after password check; null clears",("current_password","pin"))
post("/api/account/delete","Permanently remove own persistent account after password and exact confirmation",("current_password","confirmation"))
post("/api/membership/change","Change simulated membership only; no real billing",("plan","cycle"))
post("/api/membership/renew","Simulate membership renewal only")
post("/api/membership/cancel","Simulate cancellation at period end")
get("/api/admin/memberships","List simulated account memberships",admin=True)
post("/api/admin/memberships/change","Change simulated membership for account",("account_id","plan","cycle"),admin=True)
post("/api/admin/memberships/cancel","Cancel simulated membership for account",("account_id",),admin=True)
get("/api/discover","Discover profile-sensitive rankings, actual local activity and scheduled content")
get("/api/search/trending","Read actual permitted aggregated search trends")
post("/api/discovery/settings","Save UI language, television mode and hover preview settings",("profile_id","ui_language","tv_mode","hover_preview"))
post("/api/playback/event","Record client-reported playback diagnostics; optional milliseconds only for startup",("profile_id","title_id","event"),("value_ms",))
post("/api/recommendation/feedback","Hide or restore a recommendation for active profile",("title_id","profile_id","enabled"))
post("/api/progress/remove","Remove title viewing progress and associated viewing telemetry",("title_id","profile_id"))
post("/api/seasons/watched","Mark permitted season titles watched for the active profile",("season_id","profile_id"))
get("/api/admin/analytics","Read local aggregate analytics of actual stored reports",admin=True)
get("/api/admin/audit","Read bounded local admin audit history",admin=True,query=("limit",))
post("/api/admin/schedule","Set catalog availability window with UTC seconds or null; release must precede expiration",("title_id","available","available_from","available_until"),admin=True)
post("/api/admin/content/bulk","Create or update 1–20 catalog records atomically; registered media only",("action","records"),admin=True)
get("/api/stream/{title_id}","Authorize a visible title, return short-lived profile/session-bound adaptive media grant",patharg="title_id")
paths["/api/stream/{title_id}"]["get"]["description"]="Requires active session and title permission. Grant expires in 600 seconds or on server restart, profile switch, logout or session revocation. Renditions are limited to current membership. The returned master and variants contain relative signed media paths; no DRM/CDN claim."
paths["/api/stream/{title_id}"]["get"]["responses"]["200"]["content"]["application/json"]["schema"]={"type":"object","properties":{"master":S,"duration":{"type":"number"},"source_sha256":S,"variants":{"type":"array","items":{"type":"object","properties":{"height":I,"width":I,"bandwidth":I,"average_bandwidth":I,"mp4":S,"playlist":S}}},"offlineSample":B,"grant_expires_in":I}}
for path,mime,description,params in [
("/assets/streams/{slug}/master.m3u8","application/vnd.apple.mpegurl","Filtered HLS master playlist with expiring grant on each child",()),
("/assets/streams/{slug}/{quality}/index.m3u8","application/vnd.apple.mpegurl","Authorized HLS media playlist with expiring segment grants",("quality",)),
("/assets/streams/{slug}/{quality}/{segment}","video/mp2t","Authorized HLS .ts segment listed in generated playlist",("quality","segment")),
("/assets/streams/{slug}/{quality}/clip.mp4","video/mp4","Authorized progressive rendition with byte-range seeking",("quality",))]:
    get(path,description,patharg="slug",media=mime)
    entry=paths[path]["get"]
    entry["description"]="Current session cookie AND valid grant required. Membership/profile/title permissions rechecked on each request; signed grant is not standalone bearer authorization."
    for param in params:
        entry["parameters"].append({"name":param,"in":"path","required":True,"schema":{"type":"string","pattern":"^[0-9]{3}p$" if param=="quality" else "^seg[0-9]{3}[.]ts$"}})
    entry["parameters"].append({"name":"grant","in":"query","required":True,"schema":{"type":"string","pattern":"^[0-9]{1,12}[.][a-f0-9]{64}$"},"description":"Returned by authorized stream route; sensitive ephemeral token, do not log."})
for path,methods in paths.items():
    if "get" in methods:
        import copy
        head=copy.deepcopy(methods["get"]);head["summary"]="Headers only: "+head["summary"]
        for response in head["responses"].values():response.pop("content",None)
        methods["head"]=head
# Integrated local operations endpoints.
fields.update({"filename":S,"slug":S,"content_base64":{"type":"string","format":"byte","maxLength":2796204},"rights_confirmed":B,"job_id":I})
get("/api/admin/system","Actual local process counters and database/media/storage checks",admin=True)
get("/api/admin/ingest/status","Private local processing queue, status and retry eligibility",admin=True)
post("/api/admin/ingest/submit","Upload one rights-confirmed silent MP4 (2 MiB max) for private processing",("filename","slug","content_base64","rights_confirmed"),admin=True,status=201)
post("/api/admin/ingest/start","Start one bounded pending media processing job",admin=True,status=202)
post("/api/admin/ingest/retry","Retry a failed eligible local processing job",("job_id",),admin=True)
doc={"openapi":"3.0.3","info":{"title":"NETFLIX CLONE local API","version":"2.0-local","description":"Inspected integrated baseline and advanced phase 2 routes; unintegrated engagement/ingest excluded. URL version prefix is not implemented. Local loopback only. Response bodies are intentionally broad, schema not exhaustive. No public production API claim."},"servers":[{"url":"http://127.0.0.1:8766"}],"paths":paths,
     "components":{"securitySchemes":{"sessionCookie":{"type":"apiKey","in":"cookie","name":"afterglow_session"},"csrfHeader":{"type":"apiKey","in":"header","name":"X-CSRF-Token"}},"schemas":{"Error":{"type":"object","required":["error"],"properties":{"error":{"type":"object","required":["code","message"],"properties":{"code":S,"message":S}}}}}}}
Path(__file__).with_name("openapi.json").write_text(json.dumps(doc,indent=2,sort_keys=True)+"\n")
print(f"{len(paths)} paths, {sum(len(v) for v in paths.values())} method contracts")
