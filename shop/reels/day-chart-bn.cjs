// First reel: the picture day chart, Bengali, 20 s, 1080 x 1920. Run: node day-chart-bn.cjs PICTURES_FOLDER OUT.mp4
const {chromium}=require('playwright'),fs=require('fs'),path=require('path'),{spawnSync}=require('child_process');
const W=path.resolve(process.argv[2]),OUT=path.resolve(process.argv[3]),only=process.argv[4];
const im=f=>'data:image/png;base64,'+fs.readFileSync(path.join(W,f)).toString('base64');
const font=(n,f,w)=>`@font-face{font-family:${n};font-weight:${w};src:url(data:font/woff2;base64,${fs.readFileSync(path.join(__dirname,'../fonts',f)).toString('base64')})}`;
const sym=fs.readFileSync(path.join(W,'sym.html'),'utf8'),brush=fs.readFileSync(path.join(W,'brush.svg'),'utf8');
const box=JSON.parse(fs.readFileSync(path.join(W,'box.json')));
const html=`<meta charset=utf8><style>${font('HS','hind-siliguri-bengali-600-normal.woff2',600)}
${font('HL','hind-siliguri-latin-600-normal.woff2',600)}
*{box-sizing:border-box;margin:0}body{width:1080px;height:1920px;overflow:hidden;position:relative;font:600 60px/1.3 HS,HL;color:#20302f}
.s{position:absolute;inset:0;overflow:hidden}.c{position:absolute;left:60px;right:60px;text-align:center;text-wrap:balance}
#a{background:#ffd04d}#b{background:#0d5c5d;color:#fff}#p,#k{background:#eaf4f3}#q{background:#1f2e6b;color:#fff}
.bub{position:absolute;background:#fff;border:8px solid #20302f;border-radius:60px;padding:14px 50px;white-space:nowrap}
#br{position:absolute;left:290px;top:1240px;width:500px;height:500px}#br svg{width:100%;height:100%}
.ph{position:absolute;left:190px;top:430px;width:700px;height:1364px;border:16px solid #20302f;border-radius:64px;overflow:hidden;background:#fff}.ph img{width:100%;position:absolute;left:0;top:0}
#dot{position:absolute;width:110px;height:110px;margin:-55px;border-radius:50%;background:#e8492f99;border:6px solid #fff}
#sh{position:absolute;left:130px;top:420px;width:900px;height:1273px;box-shadow:0 20px 60px #20302f33}#clip{position:absolute;left:40px;width:190px;height:84px}
</style><div hidden>${sym}</div>
<div class=s id=a><div class=c style="top:230px;font-size:150px;line-height:1.1">রোজ সকালে ক’বার বলেন?</div><div id=br>${brush}</div><div class=bub>দাঁত মাজো!</div><div class=bub>দাঁত মাজো!</div><div class=bub>দাঁত মাজো!!</div><div class=bub style="background:#e8492f;color:#fff">দাঁত মাজোওও!!!</div></div>
<div class=s id=b><div class=c id=b1 style="top:690px;font-size:130px;line-height:1.2">এবার ছবিতে দেখিয়ে দিন</div></div>
<div class=s id=p><div class=c id=pc style="top:230px;font-size:84px"></div><div class=ph><img id=ps></div><div id=dot></div></div>
<div class=s id=k><div class=c style="top:220px;font-size:80px">ক্লিপ যেখানে, এখন সেই কাজ</div><img id=sh src="${im('c-1.png')}"><svg id=clip viewBox="0 0 190 84"><g stroke="#20302f" stroke-width="5" stroke-linejoin="round"><path d="M4 12Q60 2 120 26L186 20V38H4z" fill="#c98a52"/><path d="M4 72Q60 82 120 58L186 64V44H4z" fill="#dba068"/></g><path d="M108 20V64M118 20V64" stroke="#8d9696" stroke-width="7"/></svg></div>
<div class=s id=q><div class=c style="top:560px;font-size:112px;line-height:1.25">আপনার বাড়িতে কোন কাজটা রোজ মনে করাতে হয়?</div><div class=c style="top:1230px;font-size:56px;color:#ffd04d">আমার দিন · বাচ্চার ছবির রুটিন<br>শিগগিরই আসছে</div><div class=c style="top:1450px;font-size:38px;color:#d5dcf7">লেখা আর ছবিতে AI-এর সাহায্য আছে</div></div>
<script>const SH=${JSON.stringify([0,1,2,3,4].map(i=>im('s'+i+'.png')).concat(im('o.png'),im('p.png')))},BX=${JSON.stringify(box)};
const $=i=>document.getElementById(i),cl=(x,a=0,b=1)=>Math.min(b,Math.max(a,x)),pop=x=>{x=cl(x);return x<=0?0:1+2.2*Math.pow(x-1,3)+1.2*Math.pow(x-1,2)},ez=x=>{x=cl(x);return x*x*(3-2*x)};
const pre=SH.map(s=>{const i=new Image;i.src=s;return i});window.ready=Promise.all(pre.map(i=>i.decode())).then(()=>Promise.all([document.fonts.load('600 60px HS','দ'),document.fonts.load('600 60px HL','A?')]));
const B=[...document.querySelectorAll('.bub')],P=[[70,620,76,-5,-9],[500,790,92,4,.45],[90,930,112,-4,.95],[60,1090,136,3,1.5]];
window.at=t=>{const S=[['a',0,3],['b',3,4.8],['p',4.8,11.6],['k',11.6,16.6],['q',16.6,99]];S.forEach(([i,a,z])=>$(i).style.display=t>=a&&t<z?'block':'none');
 const sc=1+.05*cl(t/3);$('br').style.transform='rotate('+14*Math.sin(t*(9+t*5))+'deg) scale('+sc+')';
 B.forEach((b,i)=>{const[x,y,f,r,s]=P[i],k=pop((t-s)/.22);b.style.cssText+=';left:'+x+'px;top:'+y+'px;font-size:'+f+'px;transform:rotate('+(r+(i==3||i==0?2*Math.sin(t*26):0))+'deg) scale('+k+');display:'+(k?'block':'none')});
 $('b1').style.transform='scale('+pop((t-3)/.3)+')';
 const u=t-5.1;let n=u<.6?0:u<1.3?1:u<2?2:u<2.7?3:u<3.7?4:u<5?5:6;$('ps').src=SH[n];$('pc').textContent=n<5?'সকালের কাজগুলো ছুঁয়ে দিন':n==5?'পরপর সাজিয়ে নিন':'ছেপে দেয়ালে লাগান';
 const tg=[.6,1.3,2,2.7],i=tg.findIndex(v=>u<v+.18),d=$('dot');if(i>=0&&n<5){const k=668/390,g=j=>[206+BX[j][0]*k,446+BX[j][1]*k],c=g(i),o=i?g(i-1):[800,1500],m=ez((u-(i?tg[i-1]+.18:0))/.45);d.style.display='block';d.style.left=o[0]+(c[0]-o[0])*m+'px';d.style.top=o[1]+(c[1]-o[1])*m+'px';d.style.transform='scale('+(Math.abs(u-tg[i])<.12?.75:1)+')'}else d.style.display='none';
 const v=t-11.9,st=Math.floor(cl(v,0,4.19)/.7),m=st+ez((cl(v,0,4.2)-st*.7-.4)/.25);$('clip').style.top=420+1273*(.171+.1172*Math.min(6,m))-42+'px';
 document.querySelector('#q .c').style.transform='scale('+pop((t-16.6)/.3)+')'};</script>`;
(async()=>{const b=await chromium.launch(),open=async()=>{const p=await b.newPage({viewport:{width:1080,height:1920}});await p.setContent(html);await p.evaluate(()=>window.ready);return p};
 if(only){const p=await open();for(const t of only.split(',')){await p.evaluate(t=>at(t),+t);await p.screenshot({path:`${W}/t${t}.jpg`,type:'jpeg'})}return b.close()}
 const F=W+'/f';fs.rmSync(F,{recursive:true,force:true});fs.mkdirSync(F);const N=600,K=4;
 await Promise.all([...Array(K)].map(async(_,k)=>{const p=await open();for(let i=k;i<N;i+=K){await p.evaluate(t=>at(t),i/30);await p.screenshot({path:`${F}/${String(i).padStart(4,'0')}.jpg`,type:'jpeg',quality:92})}}));await b.close();
 const r=spawnSync('ffmpeg',['-y','-v','error','-framerate','30','-i',F+'/%04d.jpg','-i',W+'/music.wav','-c:v','libx264','-crf','18','-pix_fmt','yuv420p','-c:a','aac','-b:a','160k','-shortest','-movflags','+faststart',OUT]);console.log(r.stderr+'',fs.statSync(OUT).size)})();
