"""Local authenticated adaptive media with short-lived profile/session-bound grants.
No DRM/CDN claims. All manifest assets are derived from original authorized silent clips."""
from __future__ import annotations
import hashlib, hmac, json, re, secrets, time
from pathlib import Path
from urllib.parse import parse_qs
from accounts import fail
GRANT_TTL=600
KEY=secrets.token_bytes(32)
ROOT=Path(__file__).resolve().parent/"media-streams"
SLUG=re.compile(r"[a-z0-9-]{1,100}\Z")
FILE=re.compile(r"(?:(\d{3}p)/(clip\.mp4|index\.m3u8|seg\d{3}\.ts)|master\.m3u8)\Z")
GRANT=re.compile(r"(\d{1,12})\.([a-f0-9]{64})\Z")
def manifest():
    p=ROOT/"manifest.json"
    if not p.is_file():return {}
    try:return json.loads(p.read_text("utf-8"))
    except (OSError,ValueError):fail(503,"stream_config","Streaming index unavailable.")
def get_ctx(store,token):
    with store.connect() as c:
        ctx=store.catalog_context(c,token)
        return ctx,store.entitlements_for(c,ctx)
def signature(token,pid,slug,expires):
    message=f"{hashlib.sha256(token.encode()).hexdigest()}|{pid}|{slug}|{expires}".encode()
    return hmac.new(KEY,message,hashlib.sha256).hexdigest()
def grant_for(store,token,pid,slug):
    expires=store.now()+GRANT_TTL
    return f"{expires}.{signature(token,pid,slug,expires)}"
def validate_grant(store,token,pid,slug,query):
    try:q=parse_qs(query,max_num_fields=1)
    except ValueError:fail(403,"playback_grant","Invalid playback grant.")
    if set(q)!={"grant"} or len(q["grant"])!=1:fail(403,"playback_grant","Playback grant required.")
    grant=q["grant"][0];m=GRANT.fullmatch(grant)
    if not m:fail(403,"playback_grant","Invalid playback grant.")
    exp=int(m[1]);now=store.now()
    if exp<=now or exp>now+GRANT_TTL or not hmac.compare_digest(m[2],signature(token,pid,slug,exp)):
        fail(403,"playback_grant","Playback grant expired or invalid.")
    return grant
def selected_variants(data,ent):
    return [v for v in data["variants"] if int(v["height"])<=int(ent.get("max_quality",480))]
def safe_file(slug,rel):
    if not SLUG.fullmatch(slug) or not FILE.fullmatch(rel):fail(404,"stream_asset","Media not found.")
    base=ROOT.resolve();p=(base/slug/rel).resolve()
    if not p.is_relative_to(base) or not p.is_file():fail(404,"stream_asset","Media not found.")
    return p
def handle_stream_route(handler,method,path,query,token):
    if method not in ("GET","HEAD"):return False
    store=handler.server.store
    m=re.fullmatch(r"/api/stream/([a-z0-9-]{1,100})",path)
    if m:
        if query:fail(422,"query","Unexpected request parameter.")
        t=store.detail(token,m[1])
        if t["kind"]=="series":t=store.detail(token,t["play_title_id"])
        clip=t.get("clip") or "";slug=Path(clip).stem
        store.authorize_media(token,clip)
        ctx,ent=get_ctx(store,token)
        data=manifest().get(slug)
        if not data:fail(404,"stream_unavailable","No adaptive rendition for this title.")
        grant=grant_for(store,token,ctx["profile_id"],slug)
        variants=selected_variants(data,ent)
        if not variants:fail(403,"membership_quality","This membership has no compatible quality.")
        def signed(rel):return rel+"?grant="+grant
        out={"master":signed(data["master"]),"duration":data["duration"],"source_sha256":data["source_sha256"],
             "variants":[{**v,"mp4":signed(v["mp4"]),"playlist":signed(v["playlist"])} for v in variants],
             "offlineSample":bool(ent.get("offline")),"grant_expires_in":GRANT_TTL}
        # Offline CacheStorage key is bound to the short active grant, not a durable download.
        handler.reply(200,out);return True
    m=re.fullmatch(r"/assets/streams/([a-z0-9-]{1,100})/(.+)",path)
    if not m:return False
    slug,rel=m.groups()
    if not FILE.fullmatch(rel):fail(404,"stream_asset","Media not found.")
    store.authorize_media(token,f"clips/{slug}.mp4")
    ctx,ent=get_ctx(store,token)
    grant=validate_grant(store,token,ctx["profile_id"],slug,query)
    if hasattr(handler.server,"media_throttle"):handler.server.media_throttle(token)
    data=manifest().get(slug)
    if not data:fail(404,"stream_asset","Media not found.")
    variants=selected_variants(data,ent)
    if rel=="master.m3u8":
        lines=["#EXTM3U","#EXT-X-VERSION:3","#EXT-X-INDEPENDENT-SEGMENTS"]
        for v in variants:
            lines += [f'#EXT-X-STREAM-INF:BANDWIDTH={int(v["bandwidth"])},AVERAGE-BANDWIDTH={int(v["average_bandwidth"])},RESOLUTION={int(v["width"])}x{int(v["height"])}',
                      f'{int(v["height"])}p/index.m3u8?grant={grant}']
        handler.reply(200,("\n".join(lines)+"\n").encode(),"application/vnd.apple.mpegurl");return True
    level,name=rel.split("/",1)
    v=next((x for x in variants if str(x["height"])+"p"==level),None)
    if v is None:fail(403,"membership_quality","Quality not available for current membership.")
    p=safe_file(slug,rel)
    if name=="clip.mp4":handler.media(p);return True
    if name=="index.m3u8":
        lines=p.read_text().splitlines()
        revised=[]
        for line in lines:
            if line and not line.startswith("#"):
                if not re.fullmatch(r"seg\d{3}\.ts",line):fail(503,"stream_config","Unexpected segment in media playlist.")
                safe_file(slug,f"{level}/{line}")
                line+=f"?grant={grant}"
            revised.append(line)
        handler.reply(200,("\n".join(revised)+"\n").encode(),"application/vnd.apple.mpegurl");return True
    if re.fullmatch(r"seg\d{3}\.ts",name):
        # Segments must belong to the actual generated playlist.
        playlist=safe_file(slug,f"{level}/index.m3u8")
        if name not in playlist.read_text().splitlines():fail(404,"stream_asset","Media not found.")
        handler.reply(200,p.read_bytes(),"video/mp2t");return True
    fail(404,"stream_asset","Media not found.")
