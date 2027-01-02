"""Own simple music and tap sounds for the day chart reel. Run: python3 music.py OUT.wav"""
import sys, wave, numpy as np
R=44100; T=20; a=np.zeros(R*T)
def note(t,f,v=.2,d=.35,h=(1,.35,.12)):
    n=int(R*d*2); x=np.arange(n)/R; s=sum(k*np.sin(2*np.pi*f*(i+1)*x) for i,k in enumerate(h))*np.exp(-x/d*3)*np.minimum(1,x*400)*v
    i=int(t*R); e=min(len(a),i+n); a[i:e]+=s[:e-i]
for i,(t,f) in enumerate([(0,392),(.45,440),(.95,494),(1.5,587)]):           # each call is higher and louder
    for j in range(2+i): note(t+j*.09,f,.16+.05*i,.12)
for t in np.arange(0,1.5,.25): note(t,110,.1,.1)
note(3,523,.3,.6); note(3.12,659,.25,.6); note(3.24,784,.25,.8)
ch=[(262,330,392),(220,262,330),(175,220,262),(196,247,294)]
t=4.8; k=0
while t<18.6:
    c=ch[(k//8)%4]; note(t,c[[0,1,2,1][k%4]]*2,.09,.3)
    if k%4==0: note(t,c[0]/2,.16,.5)
    t+=.25; k+=1
for f in (262,330,392,523): note(18.8,f,.12,1)
for t in (5.7,6.4,7.1,7.8): note(t,1175,.22,.07)
for i in range(6): note(12.45+.7*i,523*2**([0,2,4,5,7,9][i]/12),.25,.18)
a=np.tanh(a*1.3); a[-R//3:]*=np.linspace(1,0,R//3); a*=.8/np.abs(a).max()
w=wave.open(sys.argv[1],'wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(R); w.writeframes((a*32767).astype('<i2').tobytes())
