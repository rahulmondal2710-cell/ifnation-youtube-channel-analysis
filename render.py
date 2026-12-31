import sys
from full import *
from PIL import Image,ImageDraw,ImageFont,ImageFilter
import cv2
cv2.setNumThreads(1)
NM={}
for l in open('scenes.txt'):
    if l[0]=='#': continue
    g,r=l.strip().split(' ',1)
    for k,n in enumerate(r.split(' | ')): NM[n]=(g,k%2,k//2)
for g,r in dict(g1='town burnt_toast float_toast mom_kneel',g2='chest_sun candles ceiling_dog mustache_photo',g3='dodgeball boring_class kid_benny couch_secret',g4='ambulances walk_home benny_asks hand_snow',g5='street_snow_up benny_cries wes_bed gray_car_night',g6='barn_walk tractor benny_upside barn_cat',g7='coins slow_test life_jackets liftoff',g8='x x x headlights').items():
    for k,n in enumerate(r.split()):
        if n!='x': NM[n]=(g,k%2,k//2)
NM.update(bridge=('sb1',0,0),smoke=('sb2',1,1),machine=('sb3',0,0),crane=('sb3',0,1))
from functools import lru_cache
@lru_cache(3)
def grid(g): return cv2.imread(f'img/{g}.png')[...,::-1]
@lru_cache(8)
def panel(n):
    g,c,r=NM[n];p=grid(g)[r*1080+6:r*1080+1074,c*1920+10:c*1920+1910]
    return cv2.resize(p,(W,H),interpolation=cv2.INTER_CUBIC)
fnt=lambda s:ImageFont.truetype('fonts/LuckiestGuy.ttf',s)
F74,F64,F150=fnt(74),fnt(64),fnt(132)
def cap(s):
    im=Image.new('RGBA',(W,170),(0,0,0,0));d=ImageDraw.Draw(im);q=s.replace('"','').replace('—','-')
    f=74
    while d.textlength(q,font=fnt(f))>1640: f-=4
    hot=len(q)<16 and sum(c.isupper() for c in q)>3 and q.upper()==q
    d.text((W/2,90),q,font=fnt(f),anchor='mm',fill=(255,214,64) if hot else (255,248,228),stroke_width=9,stroke_fill=(48,24,16))
    return np.asarray(im)
cap=lru_cache(6)(cap)
@lru_cache(2)
def card(i):
    a,b,n=CARD[i];bg=cv2.GaussianBlur(panel(n),(0,0),9)
    bg=(bg*np.array([.42,.36,.40])).astype('uint8');im=Image.fromarray(bg);t=Image.new('RGBA',(W,H),(0,0,0,0));d=ImageDraw.Draw(t)
    d.text((W/2,410),a,font=F64,anchor='mm',fill=(255,248,228),stroke_width=6,stroke_fill=(48,24,16))
    z=132
    while d.textlength(b,font=fnt(z))>1600: z-=6
    d.text((W/2,550),b,font=fnt(z),anchor='mm',fill=(255,206,72),stroke_width=13,stroke_fill=(48,24,16))
    return bg,np.asarray(t)
def over(a,rgba,x,y,al=1.0):
    h,w=rgba.shape[:2];x0,y0=max(x,0),max(y,0);x1,y1=min(x+w,W),min(y+h,H)
    if x1<=x0 or y1<=y0: return
    s=rgba[y0-y:y1-y,x0-x:x1-x];m=s[...,3:].astype(np.float32)*(al/255);r=a[y0:y1,x0:x1]
    a[y0:y1,x0:x1]=(r*(1-m)+s[...,:3]*m).astype('uint8')
rng2=random.Random(4)
FLK=[(rng2.random(),rng2.random(),rng2.uniform(.03,.12),rng2.uniform(-.05,.02),rng2.choice([3,4,5,7,10])) for _ in range(90)]
def dot(r,c,soft):
    n=int(r*6)|1;y,x=np.mgrid[:n,:n]-n//2;d=np.sqrt(x*x+y*y)
    m=np.clip(r-d+.5,0,1)*.8 if not soft else np.clip(np.exp(-(d/r)**2)*1.0,0,1)*np.clip((n/2-d)/3,0,1)
    o=np.zeros((n,n,4),'uint8');o[...,:3]=c;o[...,3]=(m*255);return o
WH={r:dot(r,(255,255,255),0) for r in(3,4,5,7,10)};GD={r:dot(r*1.1,(255,214,110),1) for r in(3,4,5,7,10)}
yy,xx=np.mgrid[0:H,0:W].astype(np.float32)
vig=(1-.26*np.clip((((xx/W-.5)/.62)**2+((yy/H-.5)/.62)**2)-.5,0,1))[...,None];vig=cv2.merge([vig[...,0]]*3)
def pic(s,t):
    u=min(max((t-s['a'])/min(s['b']-s['a'],20),0),1);k=u*u*(3-2*u)*.4+u*.6
    z,cx,cy=[a+(b-a)*k for a,b in zip(s['A'],s['Z'])];n=s['n']
    c='card' in s
    if n in SHAKE and not c: cx+=.003*math.sin(t*31);cy+=.004*math.sin(t*41+1)
    w,h=W/z,H/z;x0=min(max(cx*W-w/2,0),W-w);y0=min(max(cy*H-h/2,0),H-h)
    src=card(s['card'])[0] if c else panel(n)
    a=cv2.warpAffine(src,np.float32([[z,0,-x0*z],[0,z,-y0*z]]),(W,H),flags=cv2.INTER_LINEAR if c else cv2.INTER_CUBIC,borderMode=cv2.BORDER_REPLICATE)
    a=cv2.multiply(a,vig,dtype=cv2.CV_8U)
    if c:
        p=min((t-s['a'])/.35,1);over(a,card(s['card'])[1],0,int(26*(1-p)**2),p);return a
    if n in SNOW or n in UP:
        d=-1 if n in UP else 1
        for x,y,vy,vx,r in FLK: over(a,WH[r],int(((x+vx*t*2)%1.1-.05)*W),int(((y+d*vy*t*2.2)%1.1-.05)*H))
    if n in GOLD:
        for x,y,vy,vx,r in FLK[:42]: over(a,GD[r],int(((x+vx*t+.012*math.sin(t*1.3+y*9))%1.1-.05)*W),int(((y-vy*t*.9)%1.1-.05)*H),.55+.45*math.sin(t*3+x*40))
    return a
ST=[s['a'] for s in SHOT];CT=[c[0] for c in CAP]
for i,c in enumerate(CAP): c[1]=min(c[1]+.3,CAP[i+1][0] if i+1<len(CAP) else 1e9)
import bisect
def frame(n):
    t=n/FPS;j=max(bisect.bisect_right(ST,t+1e-6)-1,0);s=SHOT[j];a=pic(s,t)
    dt=t-s['a']
    if j and dt<.4 and ('card' in s or 'card' in SHOT[j-1] or any(abs(s['a']-x)<.02 for x in XF)):
        a=cv2.addWeighted(pic(SHOT[j-1],t),1-dt/.4,a,dt/.4,0)
    if s['n'] in('burst','field_gold') and dt<.4 and SHOT[j-1]['n']!=s['n']: a=cv2.addWeighted(np.full_like(a,(255,236,170)),.85*(1-dt/.4),a,1-.85*(1-dt/.4),0)
    c=bisect.bisect_right(CT,t+1e-6)-1
    if c>=0 and t<CAP[c][1]:
        q=cap(CAP[c][2]);p=min((t-CAP[c][0])/.1,1)
        if p<1: sc=.86+.14*p;q=cv2.resize(q,(int(W*sc),int(170*sc)))
        over(a,q,(W-q.shape[1])//2,888+(170-q.shape[0])//2)
    if t<PRE+.4: a=(a*max((t-PRE)/.4,0)).astype('uint8')
    if t>TOTAL-1.5: a=(a*max(0,(TOTAL-t)/1.5)).astype('uint8')
    return a
if sys.argv[1]=='check':
    ts=[float(x) for x in sys.argv[3:]];sh=np.zeros((((len(ts)+3)//4)*270,1920,3),'uint8')
    import time;t0=time.time()
    for i,t in enumerate(ts): sh[i//4*270:i//4*270+270,i%4*480:i%4*480+480]=cv2.resize(frame(int(t*FPS)),(480,270),interpolation=cv2.INTER_AREA)
    print((time.time()-t0)/len(ts),'s/frame incl load');Image.fromarray(sh).save(sys.argv[2],quality=88)
elif sys.argv[1]=='work':
    N=48;A0,Z0=int(PRE*FPS),int(round(TOTAL*FPS))
    for i in range(N):
        out=f'out/full/s{i:02d}.mp4'
        try: os.close(os.open(out+'.lock',os.O_CREAT|os.O_EXCL))
        except FileExistsError: continue
        a=A0+(Z0-A0)*i//N;e=A0+(Z0-A0)*(i+1)//N
        p=subprocess.Popen(['ffmpeg','-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-c:v','libx264','-threads','1','-preset','veryfast','-crf','20','-pix_fmt','yuv420p',out+'.tmp.mp4'],stdin=subprocess.PIPE)
        for n in range(a,e): p.stdin.write(frame(n).tobytes())
        p.stdin.close();assert p.wait()==0;os.rename(out+'.tmp.mp4',out);print(i,flush=True)
