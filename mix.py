from full import *
SRT=48000;N=int(TOTAL*SRT)
def load(f,g=1.0,ch=2,af=None):
    r=subprocess.run(['ffmpeg','-loglevel','error','-i',f'audio/{f}.mp3']+(['-af',af] if af else [])+['-ac',str(ch),'-ar',str(SRT),'-f','f32le','-'],capture_output=True).stdout
    return np.frombuffer(r,'f4').reshape(-1,ch)*g
import re as _r
def loud(f):
    e=subprocess.run(['ffmpeg','-hide_banner','-i',f'audio/{f}.mp3','-af','ebur128','-f','null','-'],capture_output=True,text=True).stderr
    return float(_r.findall(r'I:\s+(-?[\d.]+) LUFS',e)[-1])
def level(x):
    # even out loudness inside a line (0.5 s window, 65 %) and bring each line to the same speech level
    x=x[:,0];hp=480;n=len(x)//hp;e=(x[:n*hp].reshape(n,hp)**2).mean(1)
    k=np.hanning(51);k/=k.sum();pad=np.pad(e,25,mode='edge');sm=np.convolve(pad,k,'valid')
    ref=np.percentile(sm,85);g=np.clip(sm/ref,10**-2.2,4)**(-.325);g=np.interp(np.arange(len(x)),(np.arange(n)+.5)*hp,g)
    y=x*g;q=(y[:n*hp].reshape(n,hp)**2).mean(1);r=np.sqrt(q[q>q.max()*.01].mean());y=y*(10**(-19/20)/r)
    return np.tanh(y/.9)[:,None].astype('f4')*.9
vo=np.zeros((N,1),'f4');C={}
O=json.load(open('cuts.json'));last=0
for (t,f,a0,b0),li in zip(VO,sorted(WD)):
    a,b=O[str(li)];t2=max(t+a-a0,last+.18)
    if t2-(t+a-a0)>.02: print('nudged',li,round(t2-(t+a-a0),2))
    t=t2;last=t+b-a
    if f not in C: C[f]=load(f,1.0,1,'highpass=f=75')
    x=level(C[f][int(a*SRT):int(b*SRT)]);n=int(.02*SRT);x[:n]*=np.linspace(0,1,n)[:,None];x[-n*3:]*=np.linspace(1,0,n*3)[:,None]
    i=int(t*SRT);vo[i:i+len(x)]+=x
p=subprocess.run(['ffmpeg','-loglevel','error','-f','f32le','-ac','1','-ar',str(SRT),'-i','-','-af','acompressor=threshold=-22dB:ratio=3:attack=6:release=140:makeup=1.8,alimiter=limit=0.8:level=0','-f','f32le','-'],input=vo.tobytes(),capture_output=True).stdout
vo=np.frombuffer(p,'f4')[:N].copy();vo=np.pad(vo,(0,N-len(vo)))[:,None]
np.save('out/vo.npy',vo)
# music: each cue continues its own track, 1.6 s crossfades, seamless-ish 4 s loop joins
trk={}
for k,f in dict(play='m_play',tense='m_tense',tender='m_tender',music='music').items():
    x=load(f,10**((-24-loud(f))/20));L=len(x);cf=4*SRT;w=np.linspace(0,1,cf)[:,None]
    x=x[:L-2*SRT];L=len(x);y=x[:L-cf].copy();y[:cf]=x[:cf]*np.sqrt(w)+x[L-cf:]*np.sqrt(1-w);trk[k]=y
trk['card']=trk['music']
mu=np.zeros((N,2),'f4');pos=dict(play=0,tense=0,tender=0,music=20*SRT)
MC.sort();cues=[]
for t,k in MC:
    k2='music' if k=='card' else k
    if cues and cues[-1][1]==k2: continue
    cues.append((t,k2))
for j,(t,k) in enumerate(cues):
    e=cues[j+1][0] if j+1<len(cues) else TOTAL;a=int((t-.5)*SRT);n=int((e-t+1.6)*SRT);n=min(n,N-a);y=trk[k]
    idx=(pos[k]+np.arange(n))%len(y);s=y[idx].copy();q=int(1.1*SRT);s[:q]*=np.linspace(0,1,q)[:,None]**.5;s[-q:]*=np.linspace(1,0,q)[:,None]**.5
    mu[a:a+n]+=s;pos[k]=(pos[k]+n+7*SRT)%len(y)
# duck under voice: envelope at 100 Hz
h=SRT//100;m=N//h;env=np.sqrt((vo[:m*h,0].reshape(m,h)**2).mean(1));on=(env>.008).astype('f4');g=np.zeros(m,'f4');v=0
hold=0
for i in range(m):
    if on[i]: hold=55
    tgt=1. if hold>0 else 0.;hold-=1
    v+=(tgt-v)*(.09 if tgt>v else .018);g[i]=v
duck=np.interp(np.arange(N),np.arange(m)*h,1-.62*g).astype('f4')[:,None]
mu*=duck
fx=np.zeros((N,2),'f4');G=dict(magic=.4,bulb=.45,s_pop=.5,s_knock=.7,s_glass=.5);S={k:load(k) for k in G}
for t,k in FX:
    x=S[k];x=x/np.abs(x).max()*G[k]*.8;i=int(t*SRT);e=min(i+len(x),N);fx[i:e]+=x[:e-i]
out=vo+mu+fx;fo=int(4*SRT);out[-fo:]*=np.linspace(1,0,fo)[:,None]
out=out[int(PRE*SRT):]
p=subprocess.Popen(['ffmpeg','-loglevel','error','-y','-f','f32le','-ac','2','-ar',str(SRT),'-i','-','-af','volume=2.6dB,alimiter=limit=0.84:level=0:attack=3:release=80','-c:a','pcm_s16le','out/rest.wav'],stdin=subprocess.PIPE)
p.communicate(out.astype('f4').tobytes());print(len(cues),'cues',p.returncode)
