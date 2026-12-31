# exact speech start/end for every line, from the longest real silence between neighbouring lines
import json,subprocess,numpy as np
from full import SR,ex,AL
O={}
for f,s in SR.items():
    x=np.frombuffer(subprocess.run(['ffmpeg','-loglevel','error','-i',f'audio/{f}.mp3','-ac','1','-ar','16000','-f','f32le','-'],capture_output=True).stdout,'f4')
    n=len(x)//160;e=10*np.log10((x[:n*160].reshape(n,160)**2).mean(1)+1e-12);e=np.convolve(np.pad(e,1,mode='edge'),np.ones(3)/3,'valid')
    ids=ex(s);W=[p['words'] for p in AL[f]];lo=max(np.percentile(e,70)-32,np.percentile(e,5)+9)
    def on(a,b): return e[int(a*100):int(b*100)]>lo
    st=[None]*len(ids);en=[None]*len(ids)
    st[0]=max(np.argmax(e>lo)/100-.05,0);en[-1]=min((n-np.argmax(e[::-1]>lo))/100+.12,n/100)
    for j in range(len(ids)-1):
        a=W[j][-1][1];b=W[j+1][min(1,len(W[j+1])-1)][1]+.05
        r=e[int(a*100):int(b*100)];v=~(r>max(lo,np.percentile(r,3)+9));best=(0,0);c=0
        for k,q in enumerate(list(v)+[False]):
            if q: c+=1
            else:
                if c>best[0]: best=(c,k-c)
                c=0
        L,k=best;p=int(a*100)/100+k/100;q=p+L/100
        en[j]=min(p+.15,q);st[j+1]=max(q-.06,p)
        off=(round(p-W[j][-1][2],2),round(W[j+1][0][1]-q,2))
        if L<25 or abs(off[1])>.35: print(f,ids[j],ids[j+1],'sil',L/100,'tail/head shift',off)
    for i,a,b in zip(ids,st,en): O[i]=(round(float(a),3),round(float(b),3))
json.dump(O,open('cuts.json','w'))
