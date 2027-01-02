// Draws the wide and the phone picture for the top of the Shopify home page. Run: node shop/shopify/make-images.cjs
const {chromium}=require('playwright'),fs=require('fs'),path=require('path');
const R=path.join(__dirname,'..'),b=f=>'data:image/jpeg;base64,'+fs.readFileSync(path.join(R,f)).toString('base64');
const fish=fs.readFileSync(path.join(R,'build.mjs'),'utf8').match(/const FISH = `([\s\S]*?)`/)[1];
(async()=>{const br=await chromium.launch();
 const ph=await br.newPage({viewport:{width:390,height:800},deviceScaleFactor:2,colorScheme:'light'});
 await ph.goto('file://'+path.join(R,'free/sample/tuition.html'));await ph.waitForTimeout(400);
 const shot='data:image/png;base64,'+(await ph.screenshot()).toString('base64');
 const css=`*{box-sizing:border-box}body{margin:0;overflow:hidden;position:relative;background:linear-gradient(#cfe8ec,#fff0c4)}
 .g{position:absolute;left:0;right:0;bottom:0;background:#b4694a}
 img{display:block;box-shadow:0 18px 50px #20302f40}.p{position:absolute;border:14px solid #20302f;border-radius:48px;overflow:hidden;background:#20302f}.p img{width:100%;border-radius:34px;box-shadow:none}
 .b{position:absolute}.fish{position:absolute;overflow:visible}.thread{stroke:#7c5a3c;stroke-width:1.5;fill:none}`;
 const draw=async(w,h,html,out)=>{const p=await br.newPage({viewport:{width:w,height:h}});await p.setContent(`<style>${css}</style>${html}`);await p.waitForTimeout(300);await p.screenshot({path:path.join(R,'img',out),type:'jpeg',quality:86});};
 const bk=(f,s)=>`<img class="b" src="${b('img/'+f)}" style="${s}">`;
 await draw(2400,1200,`<div class="g" style="height:90px"></div>
  <div style="position:absolute;left:1230px;top:0;width:190px">${fish.replace('class="fish"','class="fish" style="width:230px;left:0;top:-10px"')}</div>
  ${bk('storybook-cover-bn.jpg','width:430px;left:1150px;bottom:72px')}
  ${bk('sheets-cover.jpg','width:400px;left:1982px;bottom:72px')}
  <div class="p" style="width:410px;left:1575px;bottom:50px"><img src="${shot}"></div>`,'shopify-hero.jpg');
 await draw(1080,1500,`<div class="g" style="height:60px"></div>
  ${bk('storybook-cover-bn.jpg','width:330px;left:50px;bottom:46px')}
  ${bk('sheets-cover.jpg','width:330px;right:40px;bottom:46px')}
  <div class="p" style="width:330px;left:375px;bottom:30px"><img src="${shot}"></div>`,'shopify-hero-phone.jpg');
 await draw(1400,1200,`<div style="position:absolute;inset:0;background:#1f2e6b"></div>
  <div class="p" style="width:520px;left:440px;top:82px;border-color:#0a1233"><img src="${shot}"></div>`,'shopify-website.jpg');
 await draw(900,900,`<div class="g" style="height:60px"></div>${bk('storybook-cover-en.jpg','width:590px;left:155px;bottom:44px')}`,'shopify-storybook.jpg');
 await br.close()})();
