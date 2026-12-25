"""Generate entirely original fictional title metadata, posters and SILENT clips.
Requires Pillow, NumPy, and FFmpeg only to regenerate bundled media.
No external assets, recordings, audio tracks or network access.
"""
from pathlib import Path
import json, math, random, subprocess, os
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

BASE=Path(__file__).resolve().parent
ASSETS=BASE/"web"/"assets"
FONTS=Path(os.environ.get("AFTERGLOW_FONT_DIR","/usr/share/fonts/truetype/dejavu"))
def font(size,bold=False):
    name="DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    return ImageFont.truetype(str(FONTS/name),size)

# Original fictional loglines; genre and title used only in this demo catalog.
TITLE_DATA=[
("mile-79","Mile 79 of Nowhere","Thriller","2026","A solitary driver follows an impossible road through a desert that keeps changing its horizon.","desert",("#101323","#5c2d49","#eb9b64"),"OUT HERE, THE MAP ENDS."),
("glass-tides","Tides Beneath the Glass","Drama","2025","A lighthouse keeper records the quiet rhythms of an island as the sea begins to reveal forgotten memories.","ocean",("#071e34","#1c5570","#b6d8c4"),"SOME STORIES RISE WITH THE TIDE."),
("dust-observatory","The Dust Observatory","Sci-Fi","2026","An abandoned observatory sends a single anomalous signal from a distant and uncharted sky.","orbit",("#13122f","#4a2969","#f2af80"),"THE SKY HAS BEEN LISTENING."),
("orbit-nine","Letters from Orbit Nine","Sci-Fi","2025","A courier aboard a quiet orbital station discovers correspondence addressed to a person who does not exist.","planet",("#071a2b","#174f7c","#9be1de"),"EVERY MESSAGE HAS A DESTINATION."),
("harbor-unsaid","Harbor of the Unsaid","Drama","2026","Two strangers meet at a fog-bound ferry terminal and exchange memories rather than names.","harbor",("#102637","#4d6c6c","#f0c58e"),"WAITING CHANGES EVERYTHING."),
("clockwork-orchard","The Clockwork Orchard","Adventure","2024","An inventor's apprentice follows a trail of mechanical blossoms deep into a mysterious glasshouse.","forest",("#152b29","#3c694d","#e5bb77"),"EVERYTHING GROWS IN ITS OWN TIME."),
("mothlight","Mothlight Hotel","Thriller","2026","At a remote roadside hotel, a night clerk realizes each room is illuminated by a different version of the past.","city",("#17162d","#61344e","#f0a25f"),"CHECK IN. STAY INSIDE."),
("map-rain","A Map of Rain","Drama","2024","A cartographer learns the shape of her hometown through storms, street lights, and small acts of kindness.","rain",("#071e2c","#245779","#e3bb99"),"FOLLOW THE WATER."),
("violet-snow","Beneath Violet Snow","Adventure","2025","An expedition crosses a silent violet ridge to return an object to the place it was first found.","mountain",("#201a39","#675b92","#f0b6d6"),"THE QUIETEST JOURNEY."),
("atlas-silence","The Atlas of Silence","Mystery","2026","A librarian finds a book of empty maps that slowly fill with places she has never visited.","abstract",("#201828","#57466d","#e4c890"),"THE WORLD BETWEEN THINGS."),
("signal-dawn","Signal at Dawn","Sci-Fi","2024","A technician at the edge of civilization watches the last transmitter wake to an unknown sequence.","tower",("#142839","#366b80","#ffd096"),"ONE LAST SIGNAL."),
("paper-midnight","Paper Cities, Midnight","Mystery","2025","A miniature city built from paper unfolds at night and leaves clues for its maker in the morning.","paper",("#25182e","#6b435e","#f7c87e"),"A CITY MADE OF SECRETS."),
]
def hexrgb(v):return tuple(int(v[i:i+2],16) for i in (1,3,5))
def multicolor(w,h,palette,seed):
    r=np.random.default_rng(seed)
    a,b,c=[np.array(hexrgb(x),dtype=float) for x in palette]
    y=np.linspace(0,1,h)[:,None,None]; x=np.linspace(0,1,w)[None,:,None]
    blend=np.clip(0.5*y+0.35*x,0,1)
    arr=a*(1-blend)+b*blend
    glow=np.exp(-(((x-.67)/.40)**2+((y-.44)/.45)**2))*0.22
    arr=arr*(1-glow)+c*glow
    arr=np.clip(arr+r.normal(0,1.8,(h,w,1)),0,255).astype(np.uint8)
    return Image.fromarray(arr,"RGB")

def art(row,w,h,seed,phase=0,background=None):
    slug,title,genre,year,desc,theme,palette,tagline=row
    img=(background.copy() if background else multicolor(w,h,palette,seed))
    d=ImageDraw.Draw(img,"RGBA"); rng=random.Random(seed)
    a,b,c=map(hexrgb,palette)
    def xy(x,y):return (int(x*w),int(y*h))
    def polygon(points,fill):d.polygon([xy(x,y) for x,y in points],fill=fill)
    def line(points,fill,width=1):d.line([xy(x,y) for x,y in points],fill=fill,width=max(1,int(width*w/640)))
    def ellipse(cx,cy,rx,ry,fill,outline=None,width=1):
        d.ellipse([xy(cx-rx,cy-ry),xy(cx+rx,cy+ry)],fill=fill,outline=outline,width=max(1,int(width*w/640)))
    # Layered skyline and atmospheric motif, independently composed.
    sunx=.68+.025*math.sin(phase*math.tau); suny=.34
    ellipse(sunx,suny,.16,.16*w/h,(*c,35))
    ellipse(sunx,suny,.115,.115*w/h,(*c,165))
    ellipse(sunx,suny,.09,.09*w/h,(*c,240))
    for j in range(30):
        x,y=rng.random(),rng.random()*.68
        y=(y+phase*.035)%0.68
        ellipse(x,y,.0009,.0014,(*c,90 if j%3 else 155))
    if theme in {"orbit","planet","abstract"}:
        center=(.66,.42);skew=.14 if theme=="planet" else .21
        for rad in [.21,.29,.37]:
            pts=[xy(center[0]+rad*math.cos(k*math.pi/90),center[1]+rad*skew*math.sin(k*math.pi/90)+.08*math.cos(k*math.pi/90)) for k in range(181)]
            d.line(pts,fill=(*c,125),width=max(1,w//500))
        if theme=="abstract":
            for n in range(9):
                x=.18+n*.075;y=.53+.10*math.sin(n*.9+phase*2)
                polygon([(x,y),(x+.045,y-.13),(x+.09,y),(x+.045,y+.14)],(*c,75+12*n))
        else:
            ellipse(.65,.43,.155,.155*w/h,(*a,255),(*c,200),2)
            for i in range(6):
                x=.53+i*.048; y=.43+math.sin(i+phase*3)*.025
                line([(x-.02,y),(x+.02,y+.035)],(*c,120),2)
            polygon([(.19,.55),(.27,.52),(.31,.55),(.27,.59)],(*c,220))
    elif theme in {"ocean","harbor"}:
        for j in range(12):
            y=.56+j*.038;points=[(i/50,y+(.004+j*.0007)*math.sin(i*.55+j+phase*math.tau)) for i in range(51)]
            polygon(points+[(1,1),(0,1)],(*a,35+8*j));line(points,(*c,50+4*j))
        if theme=="ocean":
            polygon([(.27,.72),(.30,.38),(.34,.38),(.37,.72)],(*a,255))
            polygon([(.285,.38),(.35,.38),(.32,.34)],(*a,255))
            polygon([(.29,.41),(.34,.41),(.34,.45),(.29,.45)],(*c,215))
            line([(.315,.43),(.75,.4+phase*.02)],(*c,72),2)
        else:
            polygon([(.20,.68),(.55,.68),(.49,.73),(.29,.73)],(*a,255))
            polygon([(.33,.68),(.33,.57),(.46,.57),(.46,.68)],(*a,255))
            for i in range(4):ellipse(.35+i*.025,.61,.005,.008,(*c,185))
    elif theme in {"city","rain","paper"}:
        for k in range(2):
            for i in range(11):
                x=i*.095+rng.uniform(-.035,.025);bw=.05+rng.random()*.06;top=.35+rng.random()*.3+(.06 if k==1 else -.05)
                polygon([(x,1),(x,top),(x+bw,top-.02*(theme=="paper")),(x+bw,1)],(*a,220 if k else 190))
                for wx in range(2):
                    for wy in range(4):
                        if rng.random()>.45:
                            xx=x+.015+wx*.022;yy=top+.04+wy*.045
                            polygon([(xx,yy),(xx+.008,yy),(xx+.008,yy+.014),(xx,yy+.014)],(*c,70+rng.randint(0,130)))
        if theme=="rain":
            for i in range(60):
                x=rng.random();y=(rng.random()+phase*.35)%1
                line([(x,y),(x-.014,y+.048)],(*c,65))
            polygon([(.03,.9),(.47,.68),(.53,.68),(.95,1),(0,1)],(*c,38))
        elif theme=="city":
            polygon([(.28,.81),(.28,.52),(.50,.52),(.52,.81)],(*b,235))
            for j in range(3):polygon([(.31,.56+j*.075),(.47,.56+j*.075),(.47,.60+j*.075),(.31,.60+j*.075)],(*c,120))
        else:
            for i in range(4):
                x=.21+i*.15
                polygon([(x,.86),(x,.45),(x+.14,.57),(x+.14,.95)],(*c,90))
                line([(x,.45),(x+.14,.57),(x+.14,.95)],(*c,180),2)
    elif theme=="forest":
        for i in range(16):
            x=rng.random();y=.42+rng.random()*.34
            line([(x,.98),(x,y)],(*a,255),4)
            for j in range(3):polygon([(x,y+j*.07),(x-.075,y+.16+j*.07),(x+.075,y+.16+j*.07)],(*a,175))
        for i in range(14):
            x=rng.random();y=.45+rng.random()*.4;ellipse(x,y,.009,.009*w/h,(*c,140))
    elif theme in {"mountain","desert","tower"}:
        for k in range(3):
            pts=[(-.05,1),(-.05,.6+k*.1)]
            for i in range(12):
                x=i/11; y=.50+k*.13+rng.random()*.17
                pts.append((x,y))
            pts.extend([(1.1,1),(-.05,1)])
            color=tuple(int(a[j]*(.8+k*.06)+b[j]*(.2-k*.06)) for j in range(3))
            polygon(pts,(*color,255))
        if theme=="desert":
            polygon([(.50,1),(.61,.64),(.64,.64),(.80,1)],(*c,65))
            line([(.65,1),(.63,.65)],(*c,155),2)
        if theme=="mountain":
            polygon([(.15,.63),(.33,.32),(.48,.58),(.54,.49),(.70,.69)],(*a,240))
            polygon([(.26,.43),(.33,.32),(.41,.47),(.34,.45),(.32,.5)],(*c,150))
        if theme=="tower":
            line([(.34,.84),(.40,.23),(.46,.84)],(*a,255),5)
            for j in range(5):line([(.35+j*.009,.75-j*.10),(.45-j*.009,.75-j*.10)],(*a,255),3)
            for radius in (.025,.05,.09):ellipse(.40,.29,radius,radius*w/h,None,(*c,100),2)
            ellipse(.40,.29,.008,.008*w/h,(*c,255))
    # subtle film-study foreground silhouettes / vignette
    polygon([(-.05,.95),(.18,.87),(.38,.93),(.64,.88),(1.05,.95),(1.05,1),(-.05,1)],(*a,255))
    return img

def center_text(draw,text,y,w,size,color=(248,246,240),bold=True):
    f=font(size,bold); bbox=draw.textbbox((0,0),text,font=f);draw.text(((w-(bbox[2]-bbox[0]))/2,y),text,font=f,fill=color)
def wrap_title(title):
    words=title.split();lines=[];line=""
    for word in words:
        if len(line)+len(word)+1>16 and line:lines.append(line);line=word
        else:line=(line+" "+word).strip()
    lines.append(line);return lines

def generate():
 catalog=[]
 for i,row in enumerate(TITLE_DATA):
    slug,title,genre,year,desc,theme,palette,tagline=row
    poster=art(row,360,540,1200+i)
    d=ImageDraw.Draw(poster,"RGBA")
    d.rectangle([0,0,359,55],fill=(5,9,20,145))
    center_text(d,"AFTERGLOW  •  ORIGINAL STUDY",20,360,13,(226,221,209),False)
    for y in range(330,540):d.line([(0,y),(360,y)],fill=(4,8,18,int(230*(y-330)/210)))
    lines=wrap_title(title)
    top=391-(len(lines)-2)*12
    for n,line in enumerate(lines):
        center_text(d,line.upper(),top+n*34,360,27 if len(line)<=18 else 22)
    center_text(d,genre.upper()+"  ·  "+year,505,360,12,(229,205,165),False)
    poster.save(ASSETS/"posters"/(slug+".jpg"),quality=89,optimize=True)
    backdrop=art(row,1200,675,1200+i)
    backdrop.save(ASSETS/"backdrops"/(slug+".jpg"),quality=87,optimize=True)
    w,h,fps,frames=640,360,12,96
    bg=multicolor(w,h,palette,1200+i)
    out=ASSETS/"clips"/(slug+".mp4")
    cmd=["ffmpeg","-hide_banner","-loglevel","error","-y","-f","rawvideo","-pixel_format","rgb24","-video_size",f"{w}x{h}","-framerate",str(fps),"-i","pipe:0","-an","-c:v","libx264","-preset","fast","-crf","27","-pix_fmt","yuv420p","-movflags","+faststart",str(out)]
    with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
        for frame in range(frames):
            phase=frame/frames
            image=art(row,w,h,1200+i,phase,bg)
            d=ImageDraw.Draw(image,"RGBA")
            d.rectangle([0,0,w,38],fill=(5,10,20,150));d.text((14,12),"AFTERGLOW  /  ORIGINAL SILENT MOTION STUDY",font=font(12,True),fill=(238,230,208))
            d.rectangle([0,h-66,w,h],fill=(3,8,17,185))
            d.text((18,h-55),title,font=font(21,True),fill=(244,243,232))
            d.text((18,h-28),tagline+"   •   FICTIONAL PORTFOLIO CLIP",font=font(9),fill=(202,207,220))
            proc.stdin.write(image.tobytes())
        proc.stdin.close()
        if proc.wait()!=0:raise RuntimeError("FFmpeg failed")
    catalog.append({"id":slug,"title":title,"genre":genre,"year":int(year),"description":desc,"tagline":tagline,"duration":8,"poster":"posters/"+slug+".jpg","backdrop":"backdrops/"+slug+".jpg","clip":"clips/"+slug+".mp4","featured":i==0})
    print("Generated",slug,flush=True)
 (BASE/"catalog.json").write_text(json.dumps(catalog,indent=2)+"\n")
if __name__=="__main__":generate()
