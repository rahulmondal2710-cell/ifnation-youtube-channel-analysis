import json,subprocess,numpy as np
from full import WD,LN
C={};R={}
for i,(f,ws,a,b) in WD.items():
    if f not in C:
        r=subprocess.run(['ffmpeg','-loglevel','error','-i',f'audio/{f}.mp3','-ac','1','-ar','48000','-f','f32le','-'],capture_output=True).stdout;C[f]=np.frombuffer(r,'f4')
    x=C[f][int(a*48000):int(b*48000)];n=len(x)//2400;e=np.sqrt((x[:n*2400].reshape(n,2400)**2).mean(1)+1e-12)
    s=e[e>e.max()*.1];R.setdefault(f,[]).append((i,round(20*np.log10(np.sqrt((s**2).mean())),1),round(20*np.log10(np.abs(x).max()),1)))
for f,v in R.items():
    x=C[f];n=len(x)//2400;e=np.sqrt((x[:n*2400].reshape(n,2400)**2).mean(1)+1e-12)
    print(f,'floor',round(20*np.log10(np.percentile(e,4)),1),'rms',[q[1] for q in v],'peak',max(q[2] for q in v))
