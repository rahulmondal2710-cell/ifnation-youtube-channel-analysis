// NODE_PATH=$(npm root -g) node shop/free/build.mjs FOLDER : puts the free site together in FOLDER and takes its two sample pictures.
import fs from 'node:fs'; import path from 'node:path'; import http from 'node:http'; import { createRequire } from 'node:module'; import { fileURLToPath } from 'node:url';
const shop = path.join(path.dirname(fileURLToPath(import.meta.url)), '..'), out = process.argv[2]; if (!out) throw new Error('give a folder');
fs.rmSync(path.join(out, 'learn'), { recursive: true, force: true }); for (const d of ['img', 'fonts', 'learn/img', 'sample']) fs.mkdirSync(path.join(out, d), { recursive: true });
const cp = (a, b) => fs.copyFileSync(path.join(shop, a), path.join(out, b));
for (const f of ['index.html', 'free.css', 'home.js']) cp('free/' + f, f);
cp('free/sample/tuition.html', 'sample/tuition.html'); cp('maths/index.html', 'maths.html'); for (const f of ['words.js', 'sums.js', 'maths.js']) cp('maths/' + f, f);
cp('style.css', 'style.css'); for (const f of fs.readdirSync(path.join(shop, 'fonts'))) cp('fonts/' + f, 'fonts/' + f);
for (const f of ['lesson-bn.js', 'lesson-hi.js', 'learn.js', 'learn.css']) cp('learn/' + f, 'learn/' + f);
for (const f of fs.readdirSync(path.join(shop, 'learn/img'))) cp('learn/img/' + f, 'learn/img/' + f);
for (const l of ['bn', 'hi']) fs.writeFileSync(path.join(out, `learn/${l}.html`), fs.readFileSync(path.join(shop, `learn/${l}.html`), 'utf8').replace(/<meta http-equiv="Content-Security-Policy"[^>]*>\n/, '').replace('<body class="learn">', `<body class="learn"><p style="margin:0;padding:12px 20px"><a href="../index.html#${l}" style="display:inline-block;padding:8px 0">${l === 'bn' ? '‹ শুরুর পাতা' : '‹ पहला पन्ना'}</a></p>`));
const { chromium } = createRequire(import.meta.url)('playwright'), type = { html: 'text/html', css: 'text/css', js: 'text/javascript', woff2: 'font/woff2', svg: 'image/svg+xml', png: 'image/png' };
const srv = http.createServer((q, r) => { const f = path.join(out, decodeURIComponent(q.url.split(/[?#]/)[0])); fs.readFile(f, (e, d) => { r.writeHead(e ? 404 : 200, { 'content-type': type[f.split('.').pop()] || 'text/plain' }); r.end(d || ''); }); }).listen(0);
const at = `http://127.0.0.1:${srv.address().port}/`, b = await chromium.launch(), p = await b.newPage();
for (const l of ['bn', 'hi']) { await p.addInitScript(() => localStorage.clear()); await p.goto('about:blank'); await p.goto(at + 'maths.html#' + l); await p.waitForSelector('figure img');
  for (const k of ['borrow', 'mulcarry', 'remainder']) await p.check('#kind-' + k); await p.fill('#number', '27'); await p.press('#number', 'Tab');
  const pics = await p.$$eval('figure img', a => Promise.all(a.map(async (i, n) => { await i.decode(); const c = document.createElement('canvas'), h = n ? 800 : 700; c.width = 1240; c.height = h; c.getContext('2d').drawImage(i, 0, 0); return c.toDataURL('image/png'); })));
  ['sheet', 'answers'].forEach((n, i) => fs.writeFileSync(path.join(out, `img/${n}-${l}.png`), Buffer.from(pics[i].split(',')[1], 'base64'))); }
await b.close(); srv.close(); console.log('built in', out);
