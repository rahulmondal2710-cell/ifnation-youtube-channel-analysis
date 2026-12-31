import json
lines=[];part=''
for l in open('script.txt').read().split('\n'):
    if l.startswith('#'): lines.append(dict(k='PART',t=l[2:]))
    elif ': ' in l: k,t=l.split(': ',1);lines.append(dict(k=k,t=t))
for i,x in enumerate(lines): x['i']=i
json.dump(lines,open('lines.json','w'))
st=next(i for i,x in enumerate(lines) if x['t'].startswith("Let's back up"))
ch=[];cur=[];n=0
for x in lines[st:]:
    if x['k']!='N': continue
    if n+len(x['t'])>2900: ch.append(cur);cur=[];n=0
    cur.append(x['i']);n+=len(x['t'])
ch.append(cur)
json.dump(ch,open('chunks.json','w'))
for j,c in enumerate(ch): open(f'audio/n{j}.txt','w').write('\n\n[pause]\n\n'.join(lines[i]['t'] for i in c)); print(j,c[0],c[-1],sum(len(lines[i]['t']) for i in c))
for k in('BENNY','CRANE','MOM','RILEY','DOYLE','WALT','TANK','DAD'): print(k,[x['i'] for x in lines[st:] if x['k']==k])
