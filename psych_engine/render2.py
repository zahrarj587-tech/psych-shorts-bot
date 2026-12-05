"""v2: timing.json -> frames (PIL) -> mp4 with voice + synthesised SFX. python render2.py out.mp4 [a b]  (resumable)"""
import json, math, os, sys, random, subprocess
from PIL import Image, ImageDraw, ImageFont, ImageChops, ImageFilter
W, H, FPS = 1080, 1920, 30
T = json.load(open("timing.json")); SEN = T["sentences"]; DUR = T["duration"]
FD = "assets/fonts/"
def _f(n, fb): return FD + n if os.path.exists(FD + n) else fb
DJ = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONTS = dict(xb=_f("Poppins-ExtraBold.ttf", DJ), bd=_f("Poppins-Bold.ttf", DJ), sb=_f("Poppins-SemiBold.ttf", DJ), md=_f("Poppins-Medium.ttf", DJ))
_fc = {}
def font(sz, w="sb"):
    k = (max(2, int(sz)), w)
    if k not in _fc: _fc[k] = ImageFont.truetype(FONTS[w], k[0])
    return _fc[k]
AMB=(245,166,35); LT=(255,255,255); DIM=(110,130,158); GH=(64,82,112); TILE=(26,44,76); GRN=(78,201,155); BROWN=(110,71,43)
def clamp(x,a=0,b=1): return max(a,min(b,x))
def ease(x): x=clamp(x); return x*x*(3-2*x)
def eo(x): x=clamp(x); return 1-(1-x)**3
def back(x):
    x=max(0.0,x)
    if x>=1.6: return 1.0
    return 1-math.exp(-6.5*x)*math.cos(10.5*x)   # damped spring: overshoots ~12%, settles by x~1
def lerp(a,b,k): return a+(b-a)*k
# ---------- background: gradient + soft lights + vignette + grain ----------
def make_bg():
    bg=Image.new("RGB",(W,H)); d=ImageDraw.Draw(bg)
    for y in range(H):
        k=y/H; d.line([(0,y),(W,y)],fill=(int(lerp(10,15,k)),int(lerp(22,32,k)),int(lerp(40,56,k))))
    return bg
BG=make_bg()
def blob(r,col,a):
    im=Image.new("RGBA",(r*4,r*4),(*col,0)); d=ImageDraw.Draw(im); d.ellipse([r,r,r*3,r*3],fill=(*col,a)); return im.filter(ImageFilter.GaussianBlur(r*.5))
BL1=blob(420,(245,166,35),34); BL2=blob(520,(60,100,190),40)
VIG=Image.new("L",(W,H),0); _vd=ImageDraw.Draw(VIG)
for k in range(60):
    a=int(150*(k/60)**2.2); _vd.rectangle([k*8,k*14,W-k*8,H-k*14],outline=None)
VIG=Image.radial_gradient("L").resize((W,H)).point(lambda v:int(min(255,max(0,(v-110)*1.6))))  # 0 centre -> bright edges
NOISE=[Image.effect_noise((W//2,H//2),24).resize((W,H)) for _ in range(4)]
SCRIM=Image.new("L",(W,H),0); _sd=ImageDraw.Draw(SCRIM)
for y in range(1180,H): _sd.line([(0,y),(W,y)],fill=int(150*((y-1180)/(H-1180))**1.3))
def backdrop(t):
    im=BG.copy().convert("RGBA")
    im.alpha_composite(BL1,(int(300+80*math.sin(t*.25)),int(850+60*math.cos(t*.2))))
    im.alpha_composite(BL2,(int(-640+120*math.cos(t*.17)),int(-200+80*math.sin(t*.21))))
    im=im.convert("RGB")
    im=Image.composite(Image.new("RGB",(W,H),(3,5,12)),im,VIG.point(lambda v:int(v*.5)))
    im=Image.composite(Image.new("RGB",(W,H),(4,6,14)),im,SCRIM)
    g=NOISE[int(t*FPS)%4]; g=g.point(lambda v:int(abs(v-128)*.0+ (v-128)*.18+128))
    return ImageChops.add(im,Image.merge("RGB",(g,g,g)),scale=1.0,offset=-128)
# ---------- stage drawing (2x supersampled) ----------
S=2
class St:
    def __init__(s): s.im=Image.new("RGBA",(1000*S,1000*S),(0,0,0,0)); s.d=ImageDraw.Draw(s.im); s.gl=Image.new("RGBA",(1000*S,1000*S),(0,0,0,0)); s.gd=ImageDraw.Draw(s.gl)
    def P(s,pts): return [(x*S,y*S) for x,y in pts]
    def L(s,pts,w,col,glow=False):
        for d in ((s.d,s.gd) if glow else (s.d,)):
            d.line(s.P(pts),fill=col,width=max(1,int(w*S)),joint="curve"); r=w*S/2
            for x,y in (pts[0],pts[-1]): d.ellipse([x*S-r,y*S-r,x*S+r,y*S+r],fill=col)
    def dash(s,pts,w,col,dl=14,gl=12):
        for a,b in zip(pts,pts[1:]):
            n=math.hypot(b[0]-a[0],b[1]-a[1]); i=0.0
            while i<n:
                j=min(n,i+dl); s.L([(lerp(a[0],b[0],i/n),lerp(a[1],b[1],i/n)),(lerp(a[0],b[0],j/n),lerp(a[1],b[1],j/n))],w,col); i+=dl+gl
    def E(s,cx,cy,rx,ry,fill=None,out=None,w=0,glow=False):
        for d in ((s.d,s.gd) if glow else (s.d,)): d.ellipse([(cx-rx)*S,(cy-ry)*S,(cx+rx)*S,(cy+ry)*S],fill=fill,outline=out,width=int(w*S))
    def R(s,x0,y0,x1,y1,r,fill=None,out=None,w=0):
        if x1>x0 and y1>y0: s.d.rounded_rectangle([x0*S,y0*S,x1*S,y1*S],radius=r*S,fill=fill,outline=out,width=int(w*S))
    def Tx(s,x,y,t,sz,col,w="xb",anchor="mm"): s.d.text((x*S,y*S),t,font=font(sz*S,w),fill=col,anchor=anchor)
    def Poly(s,pts,fill): s.d.polygon(s.P(pts),fill=fill)
    def shadow(s,x0,y0,x1,y1,r,a=110,blur=18):
        sh=Image.new("RGBA",s.im.size,(0,0,0,0)); ImageDraw.Draw(sh).rounded_rectangle([x0*S,(y0+14)*S,x1*S,(y1+14)*S],radius=r*S,fill=(0,0,0,a)); s.im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(blur*S/2)))
def finish(st):
    # glow layer blurred under, then the crisp drawing
    out=Image.new("RGBA",st.im.size,(0,0,0,0))
    if st.gl.getbbox(): out.alpha_composite(st.gl.filter(ImageFilter.GaussianBlur(10*S)))
    out.alpha_composite(st.im); return out
def tile(st,cx,cy,k,num="1"):
    if k<=0: return
    sx=lambda x:cx+(x-cx)*k; sy=lambda y:cy+(y-cy)*k
    st.shadow(sx(cx-120),sy(cy-150),sx(cx+120),sy(cy+150),30*k)
    st.R(sx(cx-120),sy(cy-150),sx(cx+120),sy(cy+150),30*k,fill=TILE,out=AMB,w=4)
    st.R(sx(cx-120),sy(cy-150),sx(cx+120),sy(cy-80),30*k,fill=AMB)
    st.d.rectangle([sx(cx-120)*S,(sy(cy-110))*S,sx(cx+120)*S,sy(cy-80)*S],fill=AMB)
    st.Tx(cx,sy(cy-117),"DAY",34*k,(52,34,10),"sb"); st.Tx(cx,sy(cy+20),num,170*k,LT,"xb")
def coin(st,cx,cy,r):
    st.E(cx,cy+4,r,r*.82,fill=(150,86,20)); st.E(cx,cy,r,r*.82,fill=AMB,out=(255,214,140),w=3); st.E(cx,cy,r*.68,r*.54,out=(214,128,34),w=2); st.Tx(cx,cy-2,"$",r*1.0,(120,66,10),"xb")
def dumbbell(st,cx,cy,s,col,outline=False):
    def part(x0,y0,x1,y1,r):
        if outline: st.R(x0,y0,x1,y1,r,out=col,w=3.5)
        else: st.R(x0,y0,x1,y1,r,fill=col)
    part(cx-40*s,cy-4*s,cx+40*s,cy+4*s,2*s)
    for sg in (-1,1):
        a,b=sorted([cx+sg*36*s,cx+sg*48*s]); part(a,cy-26*s,b,cy+26*s,5*s)
        a,b=sorted([cx+sg*48*s,cx+sg*58*s]); part(a,cy-17*s,b,cy+17*s,4*s)
fexp=lambda x:(math.exp(3.7*x)-1)/(math.exp(3.7)-1)
def axes(st,k=1.0):
    st.L([(110,860),(110,860-720*k)],4,DIM)
    if k>.9: st.Tx(175,152,"RESULT",28,DIM,"md"); st.L([(110,860),(110+790*k,860)],4,DIM)
    for i in range(1,5): st.L([(110,860-i*150*k),(124,860-i*150*k)],3,DIM)
def rot_text(st,x,y,txt,sz,col):
    f=font(sz*S,"md"); w=int(f.getlength(txt))+8; im=Image.new("RGBA",(w,int(sz*S*1.6)),(0,0,0,0)); ImageDraw.Draw(im).text((4,im.size[1]//2),txt,font=f,fill=col,anchor="lm")
    im=im.rotate(90,expand=True); st.im.alpha_composite(im,(int(x*S-im.size[0]/2),int(y*S-im.size[1]/2)))
def curve_pts(f,n,p=1.0): return [(110+790*i/n*p, 860-700*f(i/n*p)) for i in range(int(n)+1)]
def val(dd): return 1.01**dd
def ymap(v): return 860-700*(v-1)/(val(365)-1)
# ---------------- scenes ----------------
def sc_rich(st,u,d):
    tile(st,300,540,back(u/.6))
    st.L([(120,820),(880,820)],3,GH)
    y=lerp(240,764,clamp((u-.9)/.5))
    if u>1.4: y-=abs(math.sin((u-1.4)*7))*40*math.exp(-(u-1.4)*3.5)
    if u>.9: coin(st,515,y,36)
    if u>.3 and u<1.8: st.dash([(610,792),(810,792)],4,GH,12,10)
    n=int(clamp((u-1.6)/1.2)*9)
    for i in range(n): st.E(710,790-i*36,100,28,out=GH,w=3.5)
    if n>=9: st.Tx(710,430,"?",110,GH)
def sc_fit(st,u,d):
    tile(st,300,540,1)
    st.L([(120,820),(880,820)],3,GH)
    k=back((u-.3)/.6)
    if k>0: dumbbell(st,515,792-abs(math.sin(u*2.2))*14,1.2*k,LT)
    if u<1.8: st.dash([(620,640),(850,640)],4,GH,12,10); st.dash([(620,520),(850,520)],4,GH,12,10)
    n=clamp((u-1.5)/.9)
    if n>0: dumbbell(st,735,580,2.8*n,GH,outline=True)
def sc_small(st,u,d):
    for i in range(30):
        r,c=divmod(i,6); cx=175+c*130+0; cy=430+r*130
        t0=.25+i*(d-1.0)/30; k=back((u-t0)/.35)
        if k<=0: st.R(cx-50,cy-50,cx+50,cy+50,16,fill=(24,38,66)); continue
        h=50*lerp(.7,1,clamp(k)); st.R(cx-h,cy-h,cx+h,cy+h,16,fill=TILE,out=AMB,w=3.5)
        st.L([(cx-20,cy+2),(cx-5,cy+18),(cx+22,cy-16)],9,AMB)
def sc_comp(st,u,d):
    axes(st,ease(u/.6)); p=ease((u-.4)/max(.5,d-1.0)); pts=curve_pts(fexp,80,p)
    if len(pts)>1: st.L(pts,10,AMB,glow=True)
    full=curve_pts(fexp,80)
    for i in range(0,int(80*p)+1,4): st.E(full[i][0],full[i][1],9,9,fill=LT)
    st.Tx(505,930,"TIME",30,DIM,"md")
MS=[(1.5,"1.5x"),(3.4,"3.4x"),(9.2,"9.2x"),(22.3,"22.3x")]
MDAY=[math.log(m)/math.log(1.01) for m,_ in MS]
def sc_pct(st,u,d,wend):
    axes(st,1); st.dash([(110,858),(900,858)],3,GH)
    p=ease(clamp((u-.5)/max(.5,wend-.5))); dd=365*p
    pts=[(110+790*i/365,ymap(val(i))) for i in range(0,int(dd)+1,3)]+[(110+790*dd/365,ymap(val(dd)))]
    if len(pts)>1: st.L(pts,10,AMB,glow=True)
    x,y=pts[-1]; st.E(x,y,16,16,fill=LT); st.E(x,y,28,28,out=AMB,w=3)
    bump=0.0
    for (m,lab),md in zip(MS,MDAY):
        if dd>=md:
            mx,my=110+790*md/365,ymap(m); k=back((dd-md)/18.0)
            st.E(mx,my,12*k,12*k,fill=AMB); st.E(mx,my,12*k+8,12*k+8,out=LT,w=2)
            st.R(mx-52*k,my-80*k,mx+52*k,my-40*k,14*k,fill=TILE,out=AMB,w=3); st.Tx(mx,my-60*k,lab,30*k,LT,"bd")
            bump=max(bump,max(0,1-(dd-md)/10.0))
    q=(u*1.6)%1.0
    if 0<dd<350 and not any(0<=dd-md<22 for md in MDAY): st.Tx(min(x+20,830)-(40 if x>700 else 0),y-48-q*40,"+1%",50,AMB if q<.6 else GH,"sb","lm" if False else "mm")
    cs=1+.12*bump*math.sin(min(1,bump)*math.pi*.9)
    st.Tx(505,150,f"{val(dd):.1f}x",int(190*cs),LT,"xb"); st.Tx(505,262,f"DAY {int(dd)}",34,DIM,"md")
def sc_now(st,u,d):
    jx=math.sin(u*40)*3; cx,cy=500+jx,540
    st.R(cx-34,cy-290,cx+34,cy-243,12,fill=AMB); st.E(cx,cy+8,236,236,fill=(0,0,0,60)); st.E(cx,cy,230,230,fill=TILE,out=LT,w=12)
    for i in range(12):
        a=i*math.pi/6; st.L([(cx+math.sin(a)*195,cy-math.cos(a)*195),(cx+math.sin(a)*215,cy-math.cos(a)*215)],6,DIM)
    a=u*9.5; st.L([(cx,cy),(cx+math.sin(a)*170,cy-math.cos(a)*170)],10,AMB,glow=True); st.E(cx,cy,16,16,fill=LT)
    z=1+.08*abs(math.sin(u*6)); st.Tx(500,890,"NOW!",int(130*z),AMB,"xb")
def sc_wait(st,u,d):
    cx=500; rr=300+10*math.sin(u*1.3); st.E(cx,600,rr,rr,out=(54,72,106),w=4)
    st.E(cx,790,270,60,fill=BROWN)
    h=420*ease(u/(d-.3)); sway=math.sin(u*1.2)*10
    if h>2:
        st.L([(cx+sway*(i/20)**2,780-h*i/20) for i in range(21)],12,GRN)
        for hh,sg in ((150,-1),(260,1)):
            if h>hh:
                k=ease((h-hh)/90); bx=cx+sway*(hh/h)**2; by=780-hh; L=120*k
                st.Poly([(bx,by),(bx+sg*L*.5,by-L*.38),(bx+sg*L,by-L*.26),(bx+sg*L*.5,by+L*.06)],GRN)
    st.E(cx,780,18,12,fill=(140,92,56))
def sc_trust(st,u,d):
    axes(st,1); pts=curve_pts(fexp,80); st.L(pts,10,AMB,glow=True)
    g=.5+.5*math.sin(u*2); x,y=pts[-1]; st.E(x,y,34+8*g,34+8*g,out=AMB,w=3,glow=True); st.E(x,y,16,16,fill=LT)
    st.Tx(505,150,"37.8x",190,LT,"xb"); st.Tx(505,262,"IN ONE YEAR",34,DIM,"md")
SC=[sc_rich,sc_fit,sc_small,sc_comp,None,sc_now,sc_wait,sc_trust]
LABEL=["RICH IN ONE DAY","FIT IN ONE DAY","SMALL ACTIONS","THE COMPOUND EFFECT","1% EVERY DAY","WE WANT IT NOW","BE PATIENT","TRUST THE PROCESS"]
KICK=["THE MYTH","THE MYTH","THE METHOD","THE NAME","THE MATH","THE PROBLEM","THE FIX","THE RULE"]
A=[s["start"]-.2 for s in SEN]
def run_scene(i,u,d):
    st=St()
    if i==4:
        wend=[w for w in SEN[4]["words"] if w[2].startswith("year")][0][1]-A[4]; sc_pct(st,u,d,wend)
    else: SC[i](st,u,d)
    return finish(st).resize((1240,1240),Image.LANCZOS)
def end_of(i): return A[i+1] if i+1<len(A) else DUR
TR=.5
def spaced(d,x,y,txt,f,fill,sp):
    wd=sum(f.getlength(c) for c in txt)+sp*(len(txt)-1); xx=x-wd/2
    for c in txt: d.text((xx,y),c,font=f,fill=fill,anchor="lm"); xx+=f.getlength(c)+sp
def frame(t):
    im=backdrop(t).convert("RGBA")
    i=0
    for j in range(len(A)):
        if t>=A[j]: i=j
    layers=[(i,1.0,0.0)]
    if i>0 and t-A[i]<TR: layers=[(i-1,1-ease((t-A[i])/TR),-30*eo((t-A[i])/TR)),(i,ease((t-A[i])/TR),(1-back((t-A[i])/TR))*46)]
    head=[]
    for (j,al,dy) in layers:
        u=t-A[j]; d=end_of(j)-A[j]; stg=run_scene(j,max(0,u),d)
        if al<1: stg.putalpha(ImageChops.multiply(stg.getchannel("A"),Image.new("L",stg.size,int(255*al))))
        im.alpha_composite(stg,(-80,int(250+dy)) if -80>=0 else (0,0)) if False else None
        tmp=Image.new("RGBA",(W,H),(0,0,0,0)); tmp.paste(stg,(-80,int(250+dy)),stg); im.alpha_composite(tmp)
        head.append((j,al,dy))
    ov=Image.new("RGBA",(W,H),(0,0,0,0)); od=ImageDraw.Draw(ov)
    # progress bar
    od.rounded_rectangle([90,96,990,102],radius=3,fill=(255,255,255,34)); pw=int(900*clamp(t/DUR))
    if pw>6: od.rounded_rectangle([90,96,90+pw,102],radius=3,fill=(*AMB,255))
    # kicker + headline (slide up + fade)
    for (j,al,dy) in head:
        if len(head)>1: al=(1-ease((t-A[i])/(TR*.4))) if j!=i else ease((t-A[i]-TR*.45)/(TR*.4))
        a=int(255*clamp(al)); off=int(-dy*.5)
        spaced(od,W//2,196+off,KICK[j],font(26,"md"),(*AMB,a),7)
        spaced(od,W//2,262+off,LABEL[j],font(66,"bd"),(*LT,a),-1.5)
    s=SEN[i]; fc=font(58,"sb"); ch=[[]]
    for w in s["words"]:
        if len(ch[-1])>=4 or (ch[-1] and ch[-1][-1][2].endswith(",") ) or (ch[-1] and fc.getlength(" ".join(x[2] for x in ch[-1]+[w]))>860): ch.append([])
        ch[-1].append(w)
    cur=None
    for c in ch:
        if t>=c[0][0]-.05: cur=c
    if cur is not None:
        x=W//2-fc.getlength(" ".join(x[2] for x in cur))/2; k0=clamp((t-cur[0][0]+.05)/.18); yy=1600+int((1-eo(k0))*14)
        for w in cur:
            spoken=t>=w[0]-.02; isnow=spoken and t<=w[1]+.12
            col=AMB if isnow else (LT if spoken else (150,162,186)); al=int(255*k0*(1.0 if spoken else .55))
            od.text((x+2,yy+3),w[2],font=fc,fill=(0,0,0,int(150*k0)),anchor="lm"); od.text((x,yy),w[2],font=fc,fill=(*col,al),anchor="lm"); x+=fc.getlength(w[2]+" ")
    im=Image.alpha_composite(im,ov).convert("RGB")
    fo=ease((t-(DUR-1.0))/1.0)
    if fo>0: im=Image.blend(im,Image.new("RGB",(W,H),(4,6,14)),fo)
    return im
def mux(out):
    subprocess.run(["ffmpeg","-y","-v","error","-i","voice.mp3","-i","sfx.wav","-i","bed.wav","-filter_complex",
      "[0]asplit[v1][v2];[2]volume=0.55,lowpass=f=2400,aecho=0.8:0.6:90|170:0.35|0.22[b0];[b0][v2]sidechaincompress=threshold=0.02:ratio=6:attack=30:release=500[bd];[1]volume=0.20[s];[v1][s][bd]amix=inputs=3:normalize=0:duration=longest,apad[o]",
      "-map","[o]","-t",f"{DUR}","-b:a","192k","mix.m4a"],check=True)
    subprocess.run(["ffmpeg","-y","-v","error","-framerate",str(FPS),"-i","f/f%04d.png","-i","mix.m4a","-t",f"{DUR}","-c:v","libx264","-preset","veryfast","-crf","28","-maxrate","4500k","-bufsize","9000k","-pix_fmt","yuv420p","-c:a","copy",out],check=True); print("done",out)
if __name__=="__main__":
    out=sys.argv[1]; n=int(DUR*FPS); os.makedirs("f",exist_ok=True)
    a=int(sys.argv[2]) if len(sys.argv)>2 else 0; b=int(sys.argv[3]) if len(sys.argv)>3 else n
    for k in range(a,min(b,n)):
        p=f"f/f{k:04d}.png"
        if not os.path.exists(p): frame(k/FPS).save(p,compress_level=1)
    if len(os.listdir("f"))>=n and len(sys.argv)<=2: mux(out)
