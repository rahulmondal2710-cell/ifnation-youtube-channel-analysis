// Pictures 2, 3 and 4 of each product, from the real product files -> shop/img/store/<id>-<n>.jpg and pictures.json
// NODE_PATH=$(npm root -g) node shop/shopify/make-pictures.cjs [id ...]      all products run side by side
const {chromium}=require('playwright'),fs=require('fs'),path=require('path');
const S=path.join(__dirname,'..'),OUT=path.join(S,'img/store'),only=process.argv.slice(2);fs.mkdirSync(OUT,{recursive:true});
const faces=fs.readFileSync(path.join(S,'style.css'),'utf8').match(/@font-face\{.*\}/g).join('\n').replace(/url\((fonts\/[^)]+)\)/g,(_,f)=>`url(data:font/woff2;base64,${fs.readFileSync(path.join(S,f)).toString('base64')})`);
const LN={hi:'हिन्दी',en:'English',bn:'বাংলা'},LS=['hi','en','bn'];
const base=`${faces}*{box-sizing:border-box;margin:0}body{width:1200px;height:1200px;overflow:hidden;position:relative;color:#20302f;font:600 60px/1.2 Hind,'Hind Siliguri'}
h1{position:absolute;left:70px;right:60px;top:56px;font-size:128px;line-height:1.02;font-weight:600}.serif{font-family:'Tiro Bangla';font-weight:400}
img{display:block;width:100%}.a{position:absolute}.sh{box-shadow:0 14px 44px #0005}[lang=bn]{font-family:'Hind Siliguri'}`;
let br;
// opens the real file in one language, at a fixed day, and shows its own example
async function open(file,l,example,w=390){const c=await br.newContext({viewport:{width:w,height:844},deviceScaleFactor:3,locale:l+'-IN',timezoneId:'Asia/Kolkata',bypassCSP:true,colorScheme:'light'}),p=await c.newPage();
 p.setDefaultTimeout(8000);await p.clock.setFixedTime(new Date('2027-01-02T10:00:00+05:30'));await p.addInitScript(()=>{window.print=()=>{}});await p.goto('file://'+path.join(S,'out',file));
 const b=p.getByRole('button',{name:LN[l],exact:true}).filter({visible:true});if(await b.count())await b.first().click();if(example)await example(p,l);return p}
// photographs the box around everything the selectors find; fixed bars are hidden so that they do not cover it
async function cap(p,sel,pad=0,css=''){await p.addStyleTag({content:'nav,.bar,#nav,#tabs{display:none!important}:focus{outline:0!important}'+css});await p.evaluate(()=>{document.activeElement?.blur();return document.fonts.ready});await p.waitForTimeout(80);
 const r=await p.evaluate(sel=>{const b=sel.map(s=>{const[q,i]=Array.isArray(s)?s:[s,0];const e=document.querySelectorAll(q)[i];if(!e)throw Error('not found '+q);const r=e.getBoundingClientRect();return[r.left,r.top+scrollY,r.right,r.bottom+scrollY]});return[0,1].map(i=>Math.min(...b.map(x=>x[i]))).concat([2,3].map(i=>Math.max(...b.map(x=>x[i]))))},[].concat(sel));
 const P=[].concat(pad),x=P[0],y=P[1]??x,clip={x:r[0]-x,y:r[1]-y,width:r[2]-r[0]+2*x,height:r[3]-r[1]+2*y};
 return'data:image/png;base64,'+(await p.screenshot({fullPage:true,clip})).toString('base64')}
async function draw(id,n,css,html){const c=await br.newContext({viewport:{width:1200,height:1200}}),p=await c.newPage();await p.setContent(`<meta charset=utf-8><style>${base}${css}</style>${html}`);
 await p.evaluate(()=>Promise.all([document.fonts.ready,...[...document.images].map(i=>i.decode())]));await p.waitForTimeout(120);
 const o=path.join(OUT,`${id}-${n}.jpg`);let q=90;do{await p.screenshot({path:o,type:'jpeg',quality:q});q-=5}while(fs.statSync(o).size>178e3&&q>45);console.log(path.basename(o),Math.round(fs.statSync(o).size/1000)+' KB',q+5);await c.close()}
const three=f=>Promise.all(LS.map(f)),im=(src,style,cls='sh')=>`<div class="a ${cls}" style="${style}"><img src="${src}"></div>`,tag=(l,style)=>`<b class="a" lang="${l}" style="${style}">${LN[l]}</b>`;
const press=(p,t)=>p.locator('button',{hasText:t}).filter({visible:true}).first().click();

const A={
'day-chart':async id=>{const chart=(l,kind,pg,steps=['wake','brush','bath','eat','bag','school'])=>open('day-chart/day-chart.html',l,async p=>{await p.evaluate(o=>localStorage.setItem('my-day-chart',JSON.stringify(o)),{lang:l,kind,name:'',steps:steps.map(p=>({p,t:''}))});await p.reload();await p.click(`#tabs button:nth-child(${pg})`)},pg===3?700:390);
 const peg=(x,y)=>`<svg class="a" style="left:${x}px;top:${y}px" width="44" height="104" viewBox="0 0 44 104"><path d="M6 0h12v104H10zM26 0h12l-4 104h-8z" fill="#b4694a" stroke="#5b3f28" stroke-width="3"/><rect x="3" y="38" width="38" height="11" rx="4" fill="#9fb1ae" stroke="#5b3f28" stroke-width="2"/></svg>`,sky='body{background:linear-gradient(#cfe8ec,#fff0c4)}';
 const [o,w,t]=await Promise.all([chart('en','clip',2).then(p=>cap(p,[['ol li',0],['ol li',3]],[14,0])),chart('en','week',3).then(p=>cap(p,'#sheet')),three(l=>chart(l,'clip',3,['wake','brush','eat','school']).then(p=>cap(p,'#sheet')))]);
 await draw(id,2,sky+'h1{text-align:center;left:0;right:0;top:66px}',`<h1>Put the day in order</h1>${im(o,'left:70px;top:258px;width:1060px;background:#fff;border-radius:26px;overflow:hidden;padding:6px 0')}`);
 await draw(id,3,sky+'h1{text-align:center;left:0;right:0;top:44px}',`<h1>Print it. Hang it.</h1><div class="a" style="left:0;right:0;top:238px;height:7px;background:#7c5a3c"></div>${im(w,'left:215px;top:268px;width:770px')}${peg(300,196)}${peg(856,196)}`);
 await draw(id,4,sky,`<div class="a" style="left:0;right:0;top:330px;height:7px;background:#7c5a3c"></div>${LS.map((l,i)=>tag(l,`left:${20+i*390}px;width:380px;top:${120}px;text-align:center;font-size:112px`)+im(t[i],`left:${22+i*392}px;top:364px;width:372px;height:526px;transform:rotate(${[-2,1,-1][i]}deg)`)+peg(186+i*392,292)).join('')}<div class="a" style="left:0;right:0;bottom:0;height:150px;background:#b4694a;color:#fff;text-align:center;font-size:76px;line-height:160px">One file, three languages</div>`)},

'study-plan':async id=>{const ex=l=>open('study-plan/study-plan.html',l,p=>p.click('#s0 .hero .row button:nth-child(2)'));
 const [d,w,t]=await Promise.all([ex('en').then(p=>cap(p,['.due'],[16,0],'.due{border:0!important}')),ex('en').then(async p=>{await p.evaluate(()=>go(2));return cap(p,['.g7.wh',['.wk',0],['.wk',5]],[12,6])}),three(l=>ex(l).then(p=>cap(p,['.due .t',['.due>div',0]],[16,8],'.due{border:0!important}')))]);
 const c='body{background:#0d5c5d;color:#fff}';
 await draw(id,2,c,`<h1 class="serif">Revised it?<br>Press once.</h1>${im(d,'left:70px;top:410px;width:1060px;overflow:hidden;background:#fff;border-radius:18px;padding:34px 20px;border-bottom:16px solid #ffe49a')}<style>img{width:1380px}</style>`);
 await draw(id,3,c,`<h1 class="serif" style="width:470px;font-size:138px;top:110px">See<br>your<br>12<br>weeks</h1>${im(w,'left:480px;top:70px;width:720px;height:1130px;overflow:hidden;background:#fff;border-radius:18px 0 0 0;padding:20px 6px')}<svg class="a" style="left:0;top:860px" width="480" height="140" font-weight="600" font-size="52" text-anchor="middle"><path d="M0 70H480" stroke="#ffe49a" stroke-width="6"/>${[1,7,21].map((n,i)=>`<circle cx="${100+i*136}" cy="70" r="56" fill="#ffe49a"/><text x="${100+i*136}" y="88" fill="#3b2a05">+${n}</text>`).join('')}</svg>`);
 await draw(id,4,c,LS.map((l,i)=>im(t[i],`right:0;top:${40+i*385}px;width:800px;height:350px;overflow:hidden;background:#fff;border-radius:18px 0 0 18px;padding:10px 0`)+tag(l,`left:36px;top:${145+i*385}px;font-size:104px;color:#ffe49a`)).join('')+'<style>img{width:1120px}</style>')},

'interview':async id=>{const ex=l=>open('interview/my-own-words-interview.html',l,p=>press(p,{hi:/उदाहरण|नमूना/,en:/example/i,bn:/উদাহরণ|নমুনা/}[l])),ask=(l,css='')=>ex(l).then(async p=>{await p.evaluate(()=>begin([0,1,2]));return p});
 const [q,s,t]=await Promise.all([ask('en').then(p=>cap(p,['.ask','.main.big'],[6,6])),ex('en').then(async p=>{await p.setViewportSize({width:640,height:900});await p.evaluate(()=>go('sheet'));return cap(p,'#paper')}),three(l=>ask(l).then(p=>cap(p,'.ask',[0,0],'.ask{margin-bottom:60px!important}')))]);
 const c='body{background:#a3553a;color:#fff}';
 await draw(id,2,c,`<h1 class="serif" style="font-size:138px">They ask.<br>You say it aloud.</h1>${im(q,'left:130px;top:392px;width:940px;background:#fff;border-radius:34px;padding:22px')}`);
 await draw(id,3,c,`<h1 class="serif" style="text-align:center;left:0;right:0;font-size:120px">Take one page along</h1>${im(s,'left:170px;top:270px;width:860px;background:#fff;transform:rotate(-2deg);padding:10px')}`);
 await draw(id,4,c,LS.map((l,i)=>im(t[i],`${i===1?'right':'left'}:50px;top:${50+i*385}px;width:860px;border-radius:26px;overflow:hidden`,'')+tag(l,`${i===1?'left':'right'}:${i===1?40:30}px;top:${290+i*385}px;font-size:98px`)).join(''))},

'kitchen':async id=>{const yel='body,main,.tiffin{background:#ffe49a!important}';const ex=l=>open('kitchen/kitchen-week.html',l,async p=>{await p.click('#ex');await p.evaluate(()=>go(1))});
 const [d,b,t]=await Promise.all([ex('en').then(p=>cap(p,[['.day',0],['.day',1]],[0,0],yel)),ex('en').then(async p=>{await p.evaluate(()=>go(2));return cap(p,[['ul.buy li',0],['ul.buy li',2]],[10,0])}),three(l=>ex(l).then(p=>cap(p,'.day',0,yel)))]);
 const c='body{background:#ffe49a;color:#3b2a05}',lid='<svg class="a" style="left:110px;top:322px" width="980" height="110" viewBox="0 0 980 110"><path d="M390 60V20q0-14 14-14h172q14 0 14 14v40" fill="none" stroke="#9fb1ae" stroke-width="14"/><path d="M0 110q10-58 90-58h800q80 0 90 58z" fill="#dbe5e3" stroke="#9fb1ae" stroke-width="6"/></svg>';
 await draw(id,2,c,`<h1 style="font-size:134px">Decide the<br>meals once</h1>${lid}${im(d,'left:80px;top:424px;width:1040px;border-radius:22px;overflow:hidden','')}`);
 await draw(id,3,c,`${im(b,'left:60px;top:0;width:1080px;background:#fff;padding:80px 10px 10px;border-radius:0 0 30px 30px')}<p class="a" style="left:0;right:0;top:818px;text-align:center;font-size:58px">Example prices: you write your own</p><h1 style="top:auto;bottom:-1px;left:0;right:0;background:#b52c1a;color:#fff;padding:36px 60px 20px;font-size:122px">The shopping list<br>writes itself</h1>`);
 await draw(id,4,c,LS.map((l,i)=>im(t[i],`right:36px;top:${22+i*390}px;width:740px;border-radius:16px;overflow:hidden`,'')+tag(l,`left:30px;top:${140+i*390}px;font-size:108px;color:#8c2a16`)).join(''))},

'work-slip':async id=>{const home=l=>open('work-slip/work-slip.html',l,p=>p.click('#app > button:not(.main)'));
 const cust=l=>home(l).then(async p=>{await p.click('.card >> nth=0');await p.click('.main');return p});
 const [a,s,t]=await Promise.all([cust('en').then(p=>Promise.all([cap(p,['.what','.money'],[16,10]),cap(p,'.agree')])),home('en').then(async p=>{await p.click('.card >> nth=1');await press(p,'picture');await p.waitForFunction(()=>document.getElementById('pic').naturalWidth);return cap(p,'#pic')}),three(l=>cust(l).then(p=>cap(p,['.what','.money'],[16,12])))]);
 const c='body{background:#8c2a16;color:#fff}';
 await draw(id,2,c,`<h1 style="font-size:134px">They read it.<br>They say yes.</h1>${im(a[0],'left:120px;top:390px;width:960px;background:#fff')}${im(a[1],'left:60px;bottom:50px;width:1080px;border-radius:24px;overflow:hidden')}`);
 await draw(id,3,c,`${im(s,'left:160px;top:46px;width:870px;transform:rotate(-3deg);background:#fff')}<h1 style="top:auto;bottom:0;left:0;right:0;background:#20302f;padding:38px 60px 20px;font-size:124px">Send it as a picture</h1>`);
 await draw(id,4,c,LS.map((l,i)=>im(t[i],`left:${40+i*30}px;top:${40+i*385}px;width:570px;background:#fff;transform:rotate(${[-2,1,-1][i]}deg)`)+tag(l,`left:730px;top:${120+i*385}px;font-size:126px;color:#ffe49a`)).join(''))},

'wedding':async id=>{const ex=l=>open('wedding/wedding-book.html',l,p=>p.evaluate(()=>{example();go('today')}));
 const g=l=>ex(l).then(async p=>{await p.evaluate(()=>go('guests'));return p});
 const [h,n,t]=await Promise.all([ex('en').then(p=>cap(p,'.hero')),g('en').then(p=>cap(p,['.nums'],[16,6])),three(l=>g(l).then(p=>cap(p,['.nums'],[14,4],'.nums li:nth-child(n+3){display:none!important}')))]);
 const c='body{background:linear-gradient(#16243c,#4a3358 80%);color:#fff}',string=y=>`<svg class="a" style="left:0;top:${y}px" width="1200" height="120"><path d="M0 10Q150 80 300 10T600 10T900 10T1200 10" fill="none" stroke="#c9a983" stroke-width="4"/>${Array.from({length:12},(_,i)=>`<circle cx="${50+i*100}" cy="${[46,52,46][i%3]+6}" r="17" fill="#ffd257" stroke="#fff3c4" stroke-width="5"/>`).join('')}</svg>`;
 await draw(id,2,c,`${im(h,'left:0;top:0;width:1200px;height:1010px;overflow:hidden','')}<h1 class="serif" style="top:auto;bottom:0;left:0;right:0;text-align:center;background:#fff;color:#4a3358;padding:50px 0 40px;font-size:112px">Each job lights a lamp</h1>`);
 await draw(id,3,c,`${string(0)}<h1 class="serif" style="top:120px;text-align:center;left:0;right:0;font-size:136px">How many plates?<br><span style="color:#ffe08a">Counted.</span></h1>${im(n,'left:80px;top:460px;width:1040px;background:#fff;border-radius:20px;padding:20px')}`);
 await draw(id,4,c,string(0)+LS.map((l,i)=>tag(l,`left:0;width:410px;text-align:center;top:${200+i*345}px;font-size:106px;color:#ffe08a`)+im(t[i],`left:420px;top:${120+i*350}px;width:740px;background:#fff;border-radius:18px;padding:12px 4px`)).join(''))},

'health-file':async id=>{const ex=l=>open('health-file/family-health-file.html',l,p=>press(p,{hi:/उदाहरण|नमूना/,en:/example/i,bn:/উদাহরণ|নমুনা/}[l]));
 const sec=(l,k)=>ex(l).then(async p=>{await p.click(`[data-k=${k}]`);await p.waitForTimeout(150);return p});
 const [r,s,t]=await Promise.all([sec('en','read').then(p=>cap(p,[['#vPage ul li',0],['#vPage ul li',2]],[10,0])),ex('en').then(async p=>{await p.setViewportSize({width:700,height:1000});await p.click('#toDoc');return cap(p,'#sheet')}),three(l=>sec(l,'read').then(p=>cap(p,'#vPage ul li .open',[8,8],'li{border:0!important}')))]);
 const c='body{background:#eaf4f3;color:#0d4b4c}',folder=(y,x)=>`<div class="a" style="left:${x}px;top:${y-70}px;width:330px;height:90px;border-radius:26px 26px 0 0;background:#f4cf6a"></div><div class="a" style="left:36px;right:36px;top:${y}px;bottom:-30px;background:#f4cf6a;border-radius:26px"></div>`;
 await draw(id,2,c,`<h1 style="font-size:136px">Write it down<br>at home</h1>${folder(460,80)}${im(r,'left:80px;top:505px;width:1040px;background:#fff;border-radius:14px;padding:16px')}`);
 await draw(id,3,c,`<h1 style="left:60px;width:480px;font-size:128px;top:90px">One<br>page<br>for the<br>doctor</h1>${folder(760,70)}${im(s,'left:500px;top:60px;width:660px;background:#fff;border-radius:8px')}<div class="a" style="left:36px;right:36px;bottom:0;height:130px;background:#ffe49a;border-top:5px solid #e0b94d"></div>`);
 await draw(id,4,c,LS.map((l,i)=>`<div class="a" style="left:${40+i*380}px;top:${26+i*0}px;width:360px;height:190px;border-radius:26px 26px 0 0;background:${['#86d3cb','#ffb199','#f4cf6a'][i]}"></div>`+tag(l,`left:${40+i*380}px;width:360px;text-align:center;top:52px;font-size:98px;color:#20302f`)).join('')+`<div class="a" style="left:36px;right:36px;top:190px;bottom:-30px;background:#f4cf6a;border-radius:0 0 26px 26px"></div>`+LS.map((l,i)=>im(t[i],`left:${110+i*0}px;top:${220+i*322}px;width:980px;height:290px;display:flex;align-items:center;background:#fff;border-left:34px solid ${['#86d3cb','#ffb199','#f4cf6a'][i]};padding:2px 8px`)).join(''))},

'big-letter':async id=>{const sand='body,main{background:#e9dcc4!important}';const ex=(l,v)=>open('big-letter/big-letter.html',l,async p=>{await p.evaluate(([l,v])=>{change(o=>{o.lang=l},true);ex=example();draw();go(v)},[l,v]);await p.waitForTimeout(120)});
 const [n,s,t]=await Promise.all([ex('en','call').then(p=>cap(p,[['a.plate',0],['a.plate',1]],[8,8],sand)),ex('en','call').then(async p=>{await p.setViewportSize({width:560,height:900});await p.evaluate(()=>print_('p'));await p.emulateMedia({media:'print'});return cap(p,['#print'],[24,20],'#print{padding:24px!important}')}),three(l=>ex(l,'help').then(p=>cap(p,['main h1,main h2','main .plate'],[6,8],sand)))]);
 const c='body{background:#e9dcc4;color:#182624}';
 await draw(id,2,c,`${im(n,'left:30px;top:60px;width:1140px','')}<h1 style="top:auto;bottom:0;left:0;right:0;background:#182624;color:#fff;text-align:center;padding:44px 0 28px;font-size:128px">Press a name to ring</h1>`);
 await draw(id,3,c,`<h1 style="left:56px;width:520px;font-size:128px;top:110px">Put it<br>on the<br>wall</h1>${im(s,'left:500px;top:60px;width:640px;background:#fff;transform:rotate(1.5deg)')}<div class="a" style="left:795px;top:36px;width:56px;height:56px;border-radius:50%;background:#b52c1a;box-shadow:4px 8px 8px #0005"></div>`);
 await draw(id,4,c,LS.map((l,i)=>`<div class="a" style="left:0;top:${i*400}px;width:430px;height:400px;background:${['#8c2a16','#0b5558','#1d4a80'][i]}"></div>`+tag(l,`left:0;width:430px;text-align:center;top:${135+i*400}px;font-size:112px;color:#fff`)+im(t[i],`left:450px;top:${i*400}px;width:730px;height:400px;display:flex;align-items:center`,'')).join(''))}
};
const ALT={
'day-chart':['Four steps of a child’s day in order, with arrows to move them: wake up, brush teeth, have a bath, eat a meal.','Printed week chart with a picture for each step and seven empty circles to colour in, hung on a line with two pegs.','The same picture chart in Hindi, English and Bengali, side by side.'],
'study-plan':['A topic due today, Light and mirrors, two revisions ticked, with the buttons Revised and Again tomorrow.','The first weeks of the 12-week view: studied days filled, days to revise ringed in red.','The same topic due for revision in Hindi, English and Bengali.'],
'interview':['Practice screen with the question Tell me about yourself and the button I am starting to speak.','The printed page of a made-up example: short notes under each question.','The question Tell me about yourself in Hindi, English and Bengali.'],
'kitchen':['Example meals for Monday and Tuesday, midday and evening, and whose turn it is to cook.','Shopping list made from the meals: vegetables with amounts, example prices and boxes to tick.','Monday’s meals in Hindi, English and Bengali.'],
'work-slip':['Example slip shown to the customer in large letters: the work, the price of 900 rupees and the button Yes, I agree.','Picture of an example slip with price, extra work, advance and what is left to pay.','The same example slip in Hindi, English and Bengali.'],
'wedding':['First page of an example wedding: a house with one lamp lit for each finished job, 10 of 25 jobs done.','Plates to cook for three example ceremonies, counted from the families who are coming.','Plates for each ceremony in Hindi, English and Bengali.'],
'health-file':['Readings of an invented person with day and time: pressure, sugar, pressure.','The page for the doctor of an invented person: allergies, medicines, readings and questions together.','The same pressure reading in Hindi, English and Bengali.'],
'big-letter':['Large name buttons with a phone sign: Son Arun and Daughter Meera. The numbers are invented.','Printed page of phone numbers in large letters, with invented family numbers and government numbers.','The question What has happened? and the button for someone unwell, in Hindi, English and Bengali.']};
(async()=>{const t0=Date.now();br=await chromium.launch();let bad=0;const ids=Object.keys(A).filter(k=>!only.length||only.includes(k));
 await Promise.all(ids.map(k=>A[k](k).catch(e=>{bad++;console.log('FAILED',k,e.message.slice(0,500))})));await br.close();
 fs.writeFileSync(path.join(__dirname,'pictures.json'),JSON.stringify(Object.entries(ALT).flatMap(([id,a])=>a.map((alt,i)=>({id,file:`shop/img/store/${id}-${i+2}.jpg`,alt}))),null,1)+'\n');
 console.log((Date.now()-t0)/1000+' s');process.exit(bad?1:0)})();
