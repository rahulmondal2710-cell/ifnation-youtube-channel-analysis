import sys,math,random,subprocess
import numpy as np
from PIL import Image,ImageDraw,ImageFont,ImageFilter
W,H,FPS,DUR=1920,1080,30,88.0
P=lambda s,c,r:Image.open(f'img/{s}.png').convert('RGB').crop((c*1920+10,r*1080+6,c*1920+1910,r*1080+1074)).resize((W,H),Image.LANCZOS)
F=lambda s:Image.open(f'img/{s}.png').convert('RGB').resize((W,H),Image.LANCZOS)
I=dict(bridge=P('sb1',0,0),hand=P('sb1',0,1),sneeze=P('sb1',1,1),land=P('sb2',0,0),benny=P('sb2',0,1),smoke=P('sb2',1,1),
 machine=P('sb3',0,0),bulb=P('sb3',1,0),crane=P('sb3',0,1),hero=P('sb3',1,1),fall=F('fall'),shut=F('shut'))
b=Image.open('img/banner_raw.png').convert('RGB'); I['end']=b.resize((W,H),Image.LANCZOS)
# start,end,img,(zoom,cx,cy)->(zoom,cx,cy),snow,shake,glow(cx,cy,strength)
S=[(0,2.1,'bridge',(1.02,.5,.5),(1.18,.45,.4),1,1,None),
(2.1,4.0,'fall',(1.05,.5,.5),(1.16,.55,.5),1,1,None),
(4.0,6.65,'bridge',(1.5,.45,.3),(1.35,.6,.75),1,.4,None),
(6.65,12.2,'fall',(1.15,.5,.5),(1.75,.25,.45),1,.6,None),
(12.2,14.4,'sneeze',(1.7,.2,.6),(1.45,.25,.6),.5,0,(.25,.6,.5)),
(14.4,20.6,'hand',(1.3,.45,.45),(1.02,.5,.5),1,0,(.45,.5,.35)),
(20.6,23.2,'hand',(1.5,.3,.55),(1.6,.38,.5),1,0,(.35,.55,.35)),
(23.2,29.3,'sneeze',(1.08,.5,.5),(1.5,.62,.4),.5,.12,(.25,.6,.3)),
(29.3,30.6,'hand',(1.1,.5,.5),(1.25,.45,.4),1,0,(.45,.5,.5)),
(30.6,36.9,'land',(1.3,.5,.55),(1.03,.5,.5),1,0,(.4,.7,.3)),
(36.9,38.1,'land',(1.35,.35,.6),(1.4,.35,.6),1,0,None),
(38.1,44.5,'shut',(1.03,.5,.5),(1.45,.5,.42),0,0,None),
(44.5,48.1,'benny',(1.02,.5,.5),(1.22,.5,.42),0,0,None),
(48.1,51.95,'smoke',(1.05,.5,.5),(1.45,.78,.4),0,0,(.8,.45,.3)),
(51.95,55.8,'benny',(1.35,.5,.42),(1.55,.5,.45),0,0,None),
(55.8,63.9,'machine',(1.25,.45,.5),(1.05,.5,.5),0,0,None),
(63.9,68.1,'machine',(1.6,.6,.2),(1.75,.55,.22),0,0,None),
(68.1,71.45,'machine',(1.9,.3,.38),(2.3,.3,.4),0,0,None),
(71.45,72.95,'bulb',(1.05,.5,.5),(1.5,.46,.32),0,0,(.46,.32,.6)),
(72.95,76.6,'crane',(1.05,.5,.5),(1.3,.55,.35),0,0,(.5,1.0,.25)),
(76.6,80.9,'hero',(1.6,.4,.3),(1.35,.42,.4),1,0,(.385,.375,.4)),
(80.9,84.4,'hero',(1.2,.5,.38),(1.02,.5,.5),1,0,(.385,.375,.4)),
(84.4,88,'end',(1.55,.5,.52),(1.68,.5,.52),0,0,None)]
FLASH=[14.4,71.45,84.4]
CAP=[(0.0,1.9,"The school bus is falling off the bridge."),(2.26,3.82,"Thirty-one kids are screaming."),(4.19,6.43,"The river is forty feet down, and it's frozen."),(6.85,9.06,"And you, the quiet kid in seat nineteen,"),(9.38,11.93,"do the one thing your mother made you promise never to do."),(12.46,13.55,"You put your hand on the window."),(14.52,15.15,"And you catch it."),(15.71,19.54,"The whole bus. Eleven tons of it. Just..."),(19.87,20.42,"hanging there."),(20.9,23.03,"In the air. Held up by one hand,"),(23.34,26.33,"a gold light, and you, trying really, REALLY hard not to sneeze."),(26.93,28.79,"Because if you sneeze, everybody dies."),(29.71,30.2,"You push."),(30.91,33.58,"The bus floats backward, up over the broken rail,"),(33.94,36.34,"and lands on the road as softly as a cat on a couch."),(37.15,37.79,"The light goes out."),(38.38,39.25,"Nobody is screaming anymore."),(40.16,42.46,"All thirty-one kids have their eyes squeezed shut."),(43.11,43.96,"Nobody saw a thing."),(44.91,46.12,"Except the kid in seat twenty."),(46.66,47.95,"Your best friend, Benny."),(48.37,49.36,"Who is staring at your hand."),(50.19,51.5,"And your hand is still smoking."),
(52.24,53.1,"Dude."),(53.68,55.5,"What... was THAT?")]
o=56.0;CAP+=[(o+.24,o+1.9,"Nine hundred miles away,"),(o+2,o+4,"in a room with no windows,"),(o+4.16,o+7.8,"there's a machine that hasn't made a sound in thirteen years."),(o+7.92,o+9.3,"It's covered in dust."),(o+9.52,o+11.9,"Somebody has been using it as a coffee table."),(o+12.14,o+13.1,"And right now,"),(o+13.2,o+15.5,"one tiny gold light on the front of it..."),(o+15.64,o+16.4,"turns on.")]
o=72.9;CAP+=[(o+.32,o+1.48,"Well, well."),(o+2.16,o+3.5,"There's one left.")]
o=76.9;CAP+=[(o+.16,o+3.2,"What if you were the last person on Earth with magic?"),(o+4.24,o+7.1,"And what if the whole world was about to find out?")]
font=ImageFont.truetype('fonts/LuckiestGuy.ttf',74)
def chunks():
    out=[]
    for a,e,t in CAP:
        ws=t.split();n=max(1,math.ceil(len(t)/26));L=len(t)/n;g=[[]]
        for w in ws:
            if g[-1] and (g[-1][-1][-1] in '.?!' and not g[-1][-1].endswith('...') or len(' '.join(g[-1]))+len(w)/2>L and len(' '.join(g[-1]))>9): g.append([])
            g[-1].append(w)
        tot=sum(len(' '.join(x)) for x in g);x0=a
        for x in g:
            s=' '.join(x);d=(e-a)*len(s)/tot;out.append([x0,x0+d,s]);x0+=d
    for i,c in enumerate(out):
        nx=out[i+1][0] if i+1<len(out) else 99
        c[1]=min(c[1]+.3,nx)
    return out
CH=chunks()
def capimg(s):
    im=Image.new('RGBA',(W,150),(0,0,0,0));d=ImageDraw.Draw(im)
    f=font;w=d.textlength(s,font=f)
    hot=s.isupper() and len(s)<14
    d.text((W/2,80),s,font=f,anchor='mm',fill=(255,214,64) if hot else (255,248,228),stroke_width=9,stroke_fill=(48,24,16))
    return im
rng=random.Random(4)
FL=[(rng.random(),rng.random(),rng.uniform(.03,.12),rng.uniform(-.05,.02),rng.choice([3,4,5,7,10])) for _ in range(110)]
sp={r:Image.new('RGBA',(r*4,r*4),(255,255,255,0)) for r in(3,4,5,7,10)}
for r in sp:
    ImageDraw.Draw(sp[r]).ellipse((r,r,3*r,3*r),fill=(255,255,255,200)); sp[r]=sp[r].filter(ImageFilter.GaussianBlur(r/4))
yy,xx=np.mgrid[0:H//4,0:W//4].astype(np.float32)
vig=1-.28*np.clip((((xx/(W/4)-.5)/.62)**2+((yy/(H/4)-.5)/.62)**2)-.5,0,1)
vig=np.asarray(Image.fromarray((vig*255).astype('uint8')).resize((W,H),Image.BILINEAR),dtype=np.uint16)[...,None]
def frame(n):
    t=n/FPS
    s=next(x for x in S if x[0]<=t<x[1]) if t<DUR else S[-1]
    a,e,nm,A,Z,snow,shk,gl=s;u=(t-a)/(e-a);k=u*u*(3-2*u)*.5+u*.5
    z,cx,cy=[A[i]+(Z[i]-A[i])*k for i in range(3)]
    if shk: cx+=.004*shk*math.sin(t*47);cy+=.006*shk*math.sin(t*61+1);z=max(z,1.03)
    w,h=W/z,H/z;x0=min(max(cx*W-w/2,0),W-w);y0=min(max(cy*H-h/2,0),H-h)
    im=I[nm].resize((W,H),Image.BICUBIC,box=(x0,y0,x0+w,y0+h))
    if gl:
        gx=(gl[0]*W-x0)*z/4;gy=(gl[1]*H-y0)*z/4;R=110*z
        g=np.exp(-((xx-gx)**2+(yy-gy)**2)/(2*R*R))*gl[2]*(.65+.35*math.sin(t*4.2))
        if nm=='bulb': g*=min(max((t-71.3)*4,0),1)
        G=np.stack([g*150,g*105,g*25],-1).clip(0,255).astype('uint8')
        from PIL import ImageChops
        im=ImageChops.screen(im,Image.fromarray(G).resize((W,H),Image.BILINEAR))
    arr=(np.asarray(im,dtype=np.uint16)*vig//255).astype('uint8')
    pass
    im=Image.fromarray(arr)
    if snow:
        slow=.15 if nm=='hand' and t<29 else 1
        for i in range(int(len(FL)*snow)):
            x,y,vy,vx,r=FL[i];X=((x+vx*t*slow*2)%1.1-.05)*W;Y=((y+vy*t*slow*2.5)%1.1-.05)*H
            im.paste(sp[r],(int(X),int(Y)),sp[r])
    for f in FLASH:
        if 0<=t-f<.35: im=Image.blend(im,Image.new('RGB',(W,H),(255,236,170)),.85*(1-(t-f)/.35))
    for c in CH:
        if c[0]<=t<c[1]:
            ci=CC.setdefault(c[2],capimg(c[2]));p=min((t-c[0])/.1,1);sc=.86+.14*p
            q=ci if p>=1 else ci.resize((int(W*sc),int(150*sc)),Image.BILINEAR)
            im.paste(q,((W-q.width)//2,900+(150-q.height)//2),q);break
    if t>DUR-.7: im=Image.blend(im,Image.new('RGB',(W,H)),min(1,(t-DUR+.7)/.65))
    return im
CC={}
if sys.argv[1]=='check':
    for c in CH: assert ImageDraw.Draw(Image.new('L',(9,9))).textlength(c[2],font=font)<1760,c
    ts=[1,3,5.5,11,13.2,16.5,22,28,30,33,37.5,42,46,51,54.5,58,66,71.5,74.5,79,83,86]
    sh=Image.new('RGB',(480*4,270*6))
    for i,t in enumerate(ts): sh.paste(frame(int(t*FPS)).resize((480,270)),(i%4*480,i//4*270))
    sh.save('out/sheet.jpg',quality=88)
else:
    i,N=int(sys.argv[2]),4;tot=int(DUR*FPS);a=tot*i//N;e=tot*(i+1)//N
    p=subprocess.Popen(['ffmpeg','-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-c:v','libx264','-threads','1','-preset','veryfast','-crf','18','-pix_fmt','yuv420p',f'out/c{i}.mp4'],stdin=subprocess.PIPE)
    for n in range(a,e): p.stdin.write(frame(n).tobytes())
    p.stdin.close();sys.exit(p.wait())
