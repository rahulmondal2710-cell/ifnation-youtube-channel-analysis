import json,re,math,random,sys,subprocess,os
import numpy as np
W,H,FPS=1920,1080,30
LN={l['i']:l for l in json.load(open('lines.json'))}
AL=json.load(open('align.json'))
SR=dict(n0='10,11,12,14,15,17-24',n1='25,27-29,31-33,35-37,39,40,42,43',n2='44,46-48,50-53,55-57',n3='58-63,65,67,68,70-72,74-76',n4='77,79-82,84,86-91',n5='93,94,96-100,102-104,106-108',n6='110,112-116,118,119,121-127',n7='128,129,131,132,134-137,139,140,142,144-146,148,149,151',n8='153,155-158,160,163-168,170',n9='171-173,176,178,180-188',n10='189-195,197-203,205,206',
 d_benny1='26,30,34,41,45,49',d_benny2='130,133,147,150,152,169,204',d_crane='83,120,175,177,179',d_mom='13,16,54,174',d_riley='64,66,69,73,105,109,111,138',d_walt='92,95,101,141,143',d_doyle='78,161',d_tank='159,162',d_dad='196')
def ex(s):
    o=[]
    for p in s.split(','):
        a,*b=p.split('-');o+=range(int(a),int(b[0] if b else a)+1)
    return o
WD={}
for f,s in SR.items():
    ids=ex(s);assert len(ids)==len(AL[f]),(f,len(ids),len(AL[f]))
    for j,(i,p) in enumerate(zip(ids,AL[f])):
        tw=LN[i]['t'].split();assert len(tw)==len(p['words']),(f,i,LN[i]['t'],p['text'])
        ws=[[w,a,b] for w,(_,a,b) in zip(tw,p['words'])]
        nx=AL[f][j+1]['words'][0][1] if j+1<len(ids) else 1e9
        WD[i]=(f,ws,max(ws[0][1]-.1,0),min(ws[-1][2]+.4,nx-.12))
SH={}
for l in open('shots.txt'):
    i,r=l.strip().split(' ',1);SH[int(i)]=[(x.strip().split('@')+[None])[:2] for x in r.split(' | ')]
# extra breathing room AFTER a line (s); default .35
GAP={12:.7,16:1.4,17:.9,18:.9,19:.9,20:.9,21:1.2,23:1,24:1.2,26:.8,27:1.2,28:1.6,30:.7,32:1.6,34:1.4,35:1,36:1.2,37:2.5,41:.8,42:.8,43:1.5,45:1.2,46:1.4,47:2,49:1.2,50:2,51:.7,53:.8,55:2,57:.8,58:.9,60:1.2,61:1.4,63:.7,64:.25,65:.8,66:.9,68:.8,70:.8,71:2,73:1,74:1.4,75:2,76:2.2,78:1.4,79:1,80:1,81:1.2,83:.8,84:2.5,86:.8,87:.8,88:1,89:1,90:1.2,92:1,93:1.4,94:1.2,95:1,97:1.6,98:2,100:.7,101:1.2,102:1.4,103:1.6,104:.5,105:.9,107:1.4,109:1.4,110:1,111:1,112:2,114:1,115:1.2,116:2.5,118:1.2,119:.8,120:1.4,121:1.6,122:1.2,123:1.4,124:2,125:1.2,126:1.2,127:1.6,129:1,130:.8,131:1.2,132:1.4,133:1,134:.9,135:1.6,136:1.8,138:1,139:2.4,141:1,143:1.2,144:1.6,145:2.8,147:.8,148:1.2,149:.9,150:1.2,151:1.2,152:1.2,153:2.8,155:1.4,156:1.4,157:1,158:.9,159:1.2,161:.5,162:2,163:1.4,164:1.2,165:1.4,166:1.6,167:1.4,168:.7,169:1.2,170:2.2,171:1.6,172:1.2,174:.7,175:.7,176:1.4,177:.9,178:1.4,179:.9,180:1.2,181:1,182:1.8,183:1.8,184:2.2,185:2.2,186:2.6,187:1.2,188:1.2,189:1.8,190:2,191:1.6,192:2,193:1.4,194:2.2,195:.9,196:.9,197:1.4,198:2.6,199:1.4,200:1.4,201:1.8,203:.6,204:1.8,205:2.2}
CARD={0:('PART ONE','THE BUS','town'),38:('PART TWO','THE GOOD PART','barn_walk'),85:('PART THREE','THE TRUTH IN THE BARN','walt_broom'),117:('PART FOUR','WHAT IT COSTS','empty_diner'),154:('PART FIVE','THE LAST PERSON WITH MAGIC','stadium')}
PRE=88.0;CARDL=4.0;END=14.0
MUS={10:'play',13:'tender',17:'play',22:'tender',25:'play',28:'tender',37:'tense',39:'play',46:'music',51:'play',67:'tense',72:'tender',77:'play',79:'tense',86:'music',91:'tense',94:'tender',97:'tense',98:'tender',105:'play',108:'tender',112:'music',114:'tense',118:'tense',125:'play',126:'tender',140:'tender',145:'tense',146:'tender',155:'music',157:'play',163:'tense',171:'tender',173:'tense',181:'music',187:'tender',198:'music',199:'play',205:'tender'}
SFX=[(11,'and the black','magic'),(32,'and you make','magic'),(46,'just...','magic'),(52,'just a touch','magic'),(58,None,'magic'),(65,None,'s_pop'),(70,'pop.','s_pop'),(74,'and you let','magic'),(75,None,'magic'),(103,'and every photograph','magic'),(132,'it comes out','magic'),(145,'END','s_knock'),(151,'and all nine','magic'),(183,None,'magic'),(184,None,'s_glass'),(184,'and ten million','magic'),(185,'and the entire','magic'),(198,'something flickers','bulb'),(203,'and it wobbles','magic')]
FO=dict(town=(.35,.6),burnt_toast=(.5,.5),mom_kneel=(.5,.42),walk_home=(.5,.5),tank_hug=(.68,.2),coffee_touch=(.42,.35),diner_line=(.33,.4),mom_pencil=(.4,.35),critic_hugs=(.45,.35),tank_lunch=(.6,.45),tank_pushback=(.4,.35),wes_laugh=(.4,.35),riley_watch=(.55,.35),riley_asks=(.4,.35),photo_slide=(.3,.35),wes_nervous=(.4,.4),hi_pop=(.7,.35),carousel_old=(.5,.6),rail_gold=(.3,.4),riley_sleeve=(.45,.35),doyle_mic=(.45,.3),crane_enters=(.52,.3),crane_tables=(.53,.3),crane_lean=(.6,.4),grab_sleeve=(.5,.35),bear_soup=(.42,.4),kitchen_door=(.65,.4),fence=(.6,.35),carwash=(.47,.4),gray_car=(.5,.4),gnomes=(.4,.6),walt_broom=(.52,.35),trapdoor=(.6,.4),photo_room=(.35,.6),laundry=(.4,.4),walt_tells=(.5,.3),polite=(.25,.35),well=(.27,.6),dishes=(.5,.35),dad_moon=(.4,.3),lighthouse=(.75,.35),photos_float=(.45,.45),riley_ladder=(.4,.3),hands_up=(.35,.5),riley_photo=(.4,.4),film=(.35,.4),grandma_hands=(.47,.4),field_dead=(.6,.4),phone=(.35,.4),empty_diner=(.6,.45),letter=(.5,.5),barber=(.4,.35),patterson=(.33,.4),curtain=(.4,.45),mailbox=(.45,.4),napkin=(.5,.4),wes_sad=(.28,.4),shoulder=(.55,.5),ribbon=(.5,.4),benny_empty=(.5,.4),benny_gray=(.45,.6),riley_door=(.72,.4),alone_barn=(.4,.6),walt_sits=(.45,.35),dark_sun=(.45,.45),benny_pj=(.5,.45),note=(.45,.5),pour_back=(.7,.45),hug=(.5,.4),glow_hand=(.55,.5),stadium=(.65,.45),cross=(.5,.6),tank_locker=(.35,.35),stairs=(.6,.4),door1=(.55,.4),door2=(.42,.4),door3=(.45,.4),guard=(.35,.35),peppermints=(.45,.45),door6=(.4,.4),cathedral=(.35,.65),jar=(.5,.6),mom_chair=(.48,.4),crane_jar=(.45,.4),crane_slip=(.3,.35),crane_steps=(.5,.3),machine_wakes=(.42,.6),beam=(.6,.45),hand_chest=(.5,.4),burst=(.43,.35),crack=(.45,.45),stands=(.45,.4),tuba=(.55,.4),grandma_scarves=(.35,.45),watch_dark=(.5,.4),pour_out=(.45,.35),field_gold=(.4,.4),nose_light=(.5,.4),crane_cries=(.47,.35),soup_gift=(.45,.35),ordinary=(.5,.35),dad_stairs=(.47,.35),mom_runs=(.6,.4),dad_looks=(.6,.4),flicker=(.5,.4),family=(.45,.35),pancakes=(.45,.35),walt_cloud=(.4,.45),ceiling_kid=(.52,.35),class_photo=(.45,.45),riley_booth=(.45,.35),benny_booth=(.35,.35),toast_up=(.5,.4),town_magic=(.4,.5),wes_sunset=(.45,.5),wes_reach=(.5,.4),shelves=(.45,.4),crane=(.55,.35),bridge=(.5,.45),machine=(.4,.4),smoke=(.75,.4))
SNOW=set('walk_home benny_asks hand_snow benny_cries gray_car_night barn_walk diner_line winter_fair carousel_old rail_gold carousel_lit kitchen_door twelve fence gray_car gnomes patterson mailbox benny_gray benny_pj stadium stands tuba grandma_scarves bridge town_magic liftoff'.split())
UP={'street_snow_up'}
GOLD=set('float_toast chest_sun hand_snow coffee_touch sandwich liftoff rail_gold carousel_lit horse photos_float lighthouse laundry ribbon pour_back hug glow_hand cathedral jar hand_chest burst crack pour_out field_gold stands tuba grandma_scarves nose_light crane_cries flicker family toast_up town_magic wes_reach shelves smoke class_photo'.split())
SHAKE=set('soup_chaos carwash bear_soup beam burst pour_out goose bridge'.split())
norm=lambda s:re.sub(r"[^a-z0-9' ]",'',s.lower().replace('’',"'"))
def find(i,cue):
    f,ws,a,b=WD[i];q=norm(cue).split();n=[norm(w[0]) for w in ws]
    for k in range(len(n)-len(q)+1):
        if n[k:k+len(q)]==q: return k
    raise Exception((i,cue))
# ---- timeline
VO=[];CAP=[];SHOT=[];MC=[];FX=[];CH=[(0.0,'The Bus on the Bridge')];XF=set()
t=PRE;TS={}
for i in sorted(LN):
    if i in CARD:
        SHOT.append(dict(a=t,b=t+CARDL,n=CARD[i][2],card=i));MC.append((t,'card'));FX.append((t+.15,'magic'))
        CH.append((t,CARD[i][1].title().replace(' In ',' in ').replace(' The ',' the ').replace(' It ',' It ').replace(' With ',' With ')));t+=CARDL;continue
    if i<10: continue
    f,ws,a,b=WD[i];g=GAP.get(i,.38);TS[i]=t
    if i in MUS: MC.append((t-.3,MUS[i]))
    VO.append((t,f,a,b));o=t-a
    # captions
    sen=[[]]
    for w in ws:
        p=sen[-1]
        if p and (p[-1][0].strip('"')[-1] in '.?!' or w[1]-p[-1][2]>.45): sen.append([]);p=sen[-1]
        p.append(w)
    for p in sen:
        L=lambda q:len(' '.join(c[0] for c in q))
        n=max(1,math.ceil(L(p)/27))
        while True:
            best=None;INF=1e9;m=len(p);dp={(0,0):(0,None)}
            for q in range(1,n+1):
                for e in range(1,m+1):
                    for c in range(e):
                        if (q-1,c) in dp:
                            l=L(p[c:e])
                            if l>29 and e-c>1: continue
                            k=dp[q-1,c][0]+(l-L(p)/n)**2+(0 if e==m else -45 if p[e-1][0][-1] in ',:' else 30 if norm(p[e-1][0]) in ('a','the','to','of','and','your','his','her','in','is','on','with','an','for','you','at') else 0)
                            if (q,e) not in dp or k<dp[q,e][0]: dp[q,e]=(k,c)
            if (n,m) in dp: break
            n+=1
        e=m;out=[]
        for q in range(n,0,-1): c=dp[q,e][1];out.append(p[c:e]);e=c
        for q in out[::-1]: CAP.append([q[0][1]+o,q[-1][2]+o,' '.join(c[0] for c in q)])
    te=t+b-a+g
    cs=[(0,SH[i][0][0])]+[(find(i,c),n) for n,c in SH[i][1:]]
    pts=[(t if k==0 else ws[k][1]+o-.12,n,k) for k,n in cs]
    sent=[k for k in range(1,len(ws)) if ws[k-1][0].strip('"')[-1] in '.?!,']
    for j,(s0,n,k) in enumerate(pts):
        e0=pts[j+1][0] if j+1<len(pts) else te
        k1=pts[j+1][2] if j+1<len(pts) else len(ws)
        cuts=[s0]
        while e0-cuts[-1]>8.2:
            tgt=cuts[-1]+min(6,(e0-cuts[-1])/2)
            c=[ws[x][1]+o-.1 for x in sent if k<x<k1 and cuts[-1]+3<ws[x][1]+o<min(cuts[-1]+8.2,e0-2.2)]
            cuts.append(min(c,key=lambda x:abs(x-tgt)) if c else tgt)
        cuts.append(e0)
        for x,y in zip(cuts,cuts[1:]):
            SHOT.append(dict(a=x,b=y,n=n,line=i))
        if s0==t and GAP.get(sorted(WD)[sorted(WD).index(i)-1] if i>10 else 10,0)>=1.2: XF.add(round(t,3))
    for l,c,s in SFX:
        if l==i: FX.append((t+b-a+.1 if c=='END' else (ws[find(i,c)][1]+o if c else ws[0][1]+o),s))
    t=te
SHOT[-1]['b']+=END;TOTAL=round((t+END)*FPS)/FPS;SHOT[-1]['b']=TOTAL+1
# merge neighbours with same picture & short pieces, then give each a move
M=[]
for s in SHOT:
    p=M[-1] if M else None
    if p and p['n']==s['n'] and 'card' not in p and 'card' not in s and s['b']-p['a']<7.5: p['b']=s['b']
    else: M.append(dict(s))
SHOT=M;rng=random.Random(7);run=0
for j,s in enumerate(SHOT):
    run=run+1 if j and SHOT[j-1]['n']==s['n'] and 'card' not in SHOT[j-1] else 0
    d=min(s['b']-s['a'],20);x,y=FO.get(s['n'],(.5,.45));r=.012*d+.03
    if 'card' in s: s['A'],s['Z']=(1.05,.5,.5),(1.16,.5,.5);continue
    if s['n']=='tank_hug': s['A'],s['Z']=(1.8,.722,.28),(1.88,.73,.29);continue
    k=(run+ (0 if run else (j%2)*2))%4
    if k==0: s['A'],s['Z']=(1.03,.5,.5),(1.03+r,x,y)
    elif k==1: s['A'],s['Z']=(1.36,x,y),(1.36+r,x,y)
    elif k==2: s['A'],s['Z']=(1.06+r,x,y),(1.03,.5,.5)
    else: s['A'],s['Z']=(1.28,min(x+.12,.9),y+.05),(1.28+.4*r,max(x-.08,.1),y)
if os.environ.get('INFO') or __name__=='__main__' and sys.argv[1]=='info':
    print('total',TOTAL,TOTAL/60,'shots',len(SHOT),'avg',(TOTAL-88)/len(SHOT),'max',max(s['b']-s['a'] for s in SHOT[:-1]),'min',min(s['b']-s['a'] for s in SHOT),'caps',len(CAP))
    for a,n in CH: print(f'{int(a//60)}:{int(a%60):02d} {n}')
