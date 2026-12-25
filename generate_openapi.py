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
post("/api/signup","Create viewer account",("username","password"),status=201,public=True)
post("/api/login","Authenticate account",("username","password"),public=True)
post("/api/guest","Create isolated fictional guest workspace",status=201,public=True)
post("/api/password/recover","Recover with private recovery code",("username","recovery_code","new_password"),public=True)
post("/api/logout","End current session")
post("/api/password/recovery-code","Rotate account recovery code",("current_password",))
post("/api/account/password","Change password and rotate session",("current_password","new_password"))
for action,req,opt,status in [("select",("profile_id",),(),200),("create",("name","color"),("kids",),201),("update",("profile_id","name","color"),("kids",),200),("delete",("profile_id",),(),200)]:
    post("/api/profiles/"+action,action.title()+" profile",req,opt,status=status)
post("/api/settings","Save profile playback and accessibility preferences",("profile_id","reduce_motion"),("subtitles","audio_language","autoplay_next"))
post("/api/history/clear","Clear active profile watch history",("profile_id",))
for path in ("/api/catalog","/api/search"):get(path,"Query server-side catalog",query=("q","genre","year","kind","actor","sort","limit","offset"))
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
for path,methods in paths.items():
    if "get" in methods:
        import copy
        head=copy.deepcopy(methods["get"]);head["summary"]="Headers only: "+head["summary"]
        for response in head["responses"].values():response.pop("content",None)
        methods["head"]=head
doc={"openapi":"3.0.3","info":{"title":"Afterglow Cinema local API","version":"1.0-local","description":"Documented inspected integrated routes; URL version prefix is not implemented. Local loopback only. Response bodies are intentionally broad, schema not exhaustive. No public production API claim."},"servers":[{"url":"http://127.0.0.1:8766"}],"paths":paths,
     "components":{"securitySchemes":{"sessionCookie":{"type":"apiKey","in":"cookie","name":"afterglow_session"},"csrfHeader":{"type":"apiKey","in":"header","name":"X-CSRF-Token"}},"schemas":{"Error":{"type":"object","required":["error"],"properties":{"error":{"type":"object","required":["code","message"],"properties":{"code":S,"message":S}}}}}}}
Path(__file__).with_name("openapi.json").write_text(json.dumps(doc,indent=2,sort_keys=True)+"\n")
print(f"{len(paths)} paths, {sum(len(v) for v in paths.values())} method contracts")
