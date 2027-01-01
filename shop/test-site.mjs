// Tests the pages as a visitor meets them: preview with the real files, and a trial shop with a pretend payment company.
//   NODE_PATH=$(npm root -g) node shop/test-site.mjs [folder for pictures]
import { createRequire } from 'node:module';
import { spawnSync } from 'node:child_process';
import http from 'node:http'; import fs from 'node:fs'; import os from 'node:os'; import path from 'node:path'; import { fileURLToPath } from 'node:url';
const { chromium } = createRequire(path.join(process.env.NODE_PATH || '.', 'x.js'))('playwright');
const HERE = path.dirname(fileURLToPath(import.meta.url)), SHOTS = process.argv[2], T = fs.mkdtempSync(path.join(os.tmpdir(), 'shop-'));
let ok = 0; const bad = [];
const is = (good, what) => { if (good) ok++; else if (!bad.includes(what)) bad.push(what); };
const build = (...a) => { const r = spawnSync('node', [path.join(HERE, 'build.mjs'), ...a], { encoding: 'utf8' }); return { code: r.status, out: r.stdout + r.stderr }; };
const json = f => JSON.parse(fs.readFileSync(path.join(HERE, f)));
const LANGS = Object.keys(json('lang/languages.json'));

// ---- trial shops: settings, products and seller are changed, then built
let n = 0;
const trial = (change = () => {}) => {
  const d = path.join(T, 'from' + ++n), out = path.join(T, 'site' + n);
  fs.mkdirSync(path.join(d, 'private'), { recursive: true });
  const s = { ...json('settings.json'), shopName: 'Trial & Sons', refundDays: 7, site: 'https://shop.example/', payHosts: ['pay.example'], buyerFee: { 'pay.example': { INR: 5 } } };
  const p = json('products.json'), own = { email: 'help@shop.example', phone: '+91 00000 00000', sellerName: 'Trial <b>Seller</b>', sellerAddress: '1 "Test" Road, Kolkata' };
  for (const x of p.filter(x => x.status === 'ready')) { x.status = 'on_sale'; for (const l of x.langs) { x.price[l] = { INR: 199, USD: 5 }; x.buy[l] = `https://pay.example/p/${x.id}-${l}?a=1&b=2`; x.checksum[l] = 'ab'.repeat(32); } }
  change(s, p, own);
  for (const [f, v] of [['settings.json', s], ['products.json', p], ['private/seller.json', own]]) fs.writeFileSync(path.join(d, f), JSON.stringify(v));
  const r = build('--from', d, '--out', out);
  const buys = fs.existsSync(out) ? fs.readdirSync(out).filter(f => f.endsWith('.html')).reduce((a, f) => a + (fs.readFileSync(path.join(out, f), 'utf8').match(/class="btn buy"/g) || []).length, 0) : -1;
  return { ...r, dir: out, buys };
};
const TRIAL = trial();
is(TRIAL.code === 0 && TRIAL.buys === 6, `trial shop has ${TRIAL.buys} buy buttons, not 6: ${TRIAL.out}`);
for (const [what, want, f] of [
  ['status ready', 3, (s, p) => p[0].status = 'ready'], ['status checking', 3, (s, p) => p[0].status = 'checking'], ['status coming', 3, (s, p) => p[0].status = 'coming'],
  ['one price missing', 5, (s, p) => p[0].price.bn = {}], ['one link missing', 5, (s, p) => p[0].buy.hi = ''], ['one edition missing', 5, (s, p) => p[0].langs = ['bn', 'hi']],
  ['http link', 5, (s, p) => p[0].buy.bn = 'http://pay.example/x'], ['other host', 5, (s, p) => p[0].buy.bn = 'https://evil.example/x'],
  ['look-alike host', 5, (s, p) => p[0].buy.bn = 'https://pay.example.evil.example/x'], ['user trick', 5, (s, p) => p[0].buy.bn = 'https://pay.example@evil.example/x'],
  ['script link', 5, (s, p) => p[0].buy.bn = 'javascript:alert(1)'], ['front page only', 5, (s, p) => p[0].buy.bn = 'https://pay.example/'], ['port', 5, (s, p) => p[0].buy.bn = 'https://pay.example:8443/x'],
  ['quote in link', 5, (s, p) => p[0].buy.bn = 'https://pay.example/x"onclick="a'], ['no hosts', 0, s => s.payHosts = []],
  ['no shop name', 0, s => s.shopName = { bn: 'x', hi: 'x', en: '' }], ['no refund days', 0, s => s.refundDays = null], ['no site', 0, s => s.site = ''],
  ['no seller', 0, (s, p, o) => o.sellerName = ' '], ['no address', 0, (s, p, o) => delete o.sellerAddress], ['bad email', 0, (s, p, o) => o.email = 'help'],
  ['negative price', -1, (s, p) => p[0].price.bn = { INR: -1 }], ['price as words', -1, (s, p) => p[0].price.bn = { INR: '199' }], ['bad id', -1, (s, p) => p[0].id = '../x'],
  ['seller in public settings', -1, s => s.email = 'a@b.co'], ['picture path', -1, (s, p) => p[0].cover = '../x.jpg'], ['unknown seller key', -1, (s, p, o) => o.pan = 'x'], ['http site', -1, s => s.site = 'http://shop.example']]) {
  const r = trial(f); is(r.buys === want && (want < 0) === (r.code === 2), `${what}: ${r.buys} buy buttons, expected ${want} (code ${r.code})`);
}
// the payment company is one setting: no name in the texts, a fee line only when it is set, and a free address in a folder works too
{ const all = LANGS.map(l => fs.readFileSync(path.join(HERE, `lang/${l}.json`), 'utf8')).join(); is(!/topmate|payhip|instamojo|razorpay|gumroad|cashfree|payu/i.test(all), 'a payment company is named in lang/');
  const r = trial(s => { s.buyerFee = {}; s.site = 'https://name.pages.example/shop'; }), f = x => fs.readFileSync(path.join(r.dir, x), 'utf8');
  is(r.buys === 6 && !f('en-storybook.html').includes('₹204') && f('en-storybook.html').includes('This is the full price'), 'a fee is shown although none is set');
  is(f('en-help.html').includes('rel="canonical" href="https://name.pages.example/shop/en-help"') && f('404.html').includes('href="/shop/en"') && f('sitemap.xml').includes('https://name.pages.example/shop/hi'), 'a free address in a folder');
  const o = trial((s, p) => { s.payHosts = ['other.example']; for (const x of p) for (const l of x.langs) x.buy[l] = 'https://other.example/p'; }); is(o.buys === 6 && !fs.readFileSync(path.join(o.dir, 'en-storybook.html'), 'utf8').includes('pay.example'), 'changing the payment company'); }
is(build('--out', path.join(HERE, 'published')).code === 2 && !fs.existsSync(path.join(HERE, 'published')), 'a public folder in the repository was accepted for --out');
is(build('--out', path.dirname(HERE)).code === 2, '--out on the whole project was accepted');
const full = path.join(T, 'full'); fs.mkdirSync(full); fs.writeFileSync(path.join(full, 'keep.txt'), 'x');
is(build('--out', full).code === 2 && fs.existsSync(path.join(full, 'keep.txt')), '--out wiped a folder that is not ours');
const names = fs.readdirSync(TRIAL.dir).filter(f => !f.endsWith('.html')).sort().join();
is(names === '_headers,fonts,img,robots.txt,site.js,sitemap.xml,style.css', 'extra files would be published: ' + names);

// ---- a small web server: 'plain' gives files as they are, 'clean' behaves like Cloudflare Pages
const TYPES = { html: 'text/html; charset=utf-8', css: 'text/css', js: 'text/javascript', jpg: 'image/jpeg', svg: 'image/svg+xml', woff2: 'font/woff2', xml: 'text/xml', txt: 'text/plain' };
const serve = (dir, clean) => new Promise(go => { const h = http.createServer((q, r) => {
  let u = decodeURIComponent(new URL(q.url, 'http://x').pathname); const head = {};
  if (clean) { for (const m of fs.readFileSync(path.join(dir, '_headers'), 'utf8').split('\n/')[0].matchAll(/^ {2}([\w-]+): (.*)$/gm)) head[m[1]] = m[2]; }
  if (clean && u.endsWith('.html')) { r.writeHead(308, { Location: u.slice(0, -5) }); return r.end(); }
  let f = path.join(dir, u.endsWith('/') ? u + 'index.html' : u); if (clean && !path.extname(f)) f += '.html';
  let code = 200; if (!f.startsWith(dir) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { code = 404; f = path.join(dir, '404.html'); }
  r.writeHead(code, { ...head, 'Content-Type': TYPES[f.split('.').pop()] || 'application/octet-stream' }); fs.createReadStream(f).pipe(r);
}).listen(0, '127.0.0.1', () => go({ url: `http://127.0.0.1:${h.address().port}/`, end: () => h.close() })); });

// runs inside the page: layout, names, contrast
const look = () => {
  const out = [], W = document.documentElement.clientWidth;
  if (document.documentElement.scrollWidth > W) out.push('sideways scroll ' + document.documentElement.scrollWidth);
  if (document.querySelectorAll('h1').length !== 1 && !document.body.classList.contains('pick')) out.push('not one h1');
  for (const i of document.images) if (i.getAttribute('src') && i.complete && !i.naturalWidth) out.push('picture missing ' + i.src);
  for (const i of document.images) if (!i.hasAttribute('alt')) out.push('no alt');
  const seen = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width && r.height && s.visibility !== 'hidden'; };
  for (const a of document.querySelectorAll('nav a,.btn,summary,button')) if (seen(a) && a.getBoundingClientRect().height < 44) out.push(`small target "${a.textContent.trim()}" ${Math.round(a.getBoundingClientRect().height)}`);
  const c = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
  const rgb = v => { c.clearRect(0, 0, 1, 1); c.fillStyle = v; c.fillRect(0, 0, 1, 1); const d = c.getImageData(0, 0, 1, 1).data; return [d[0], d[1], d[2], d[3] / 255]; };
  const lum = k => { const f = k.slice(0, 3).map(x => (x /= 255) <= .03928 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4); return .2126 * f[0] + .7152 * f[1] + .0722 * f[2]; };
  const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + .05) / (y + .05); };
  const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let low = 99;
  while (walk.nextNode()) { const e = walk.currentNode.parentElement; if (!walk.currentNode.data.trim() || !seen(e) || e.closest('.skip,dialog')) continue;
    let b = e, grounds = null;
    while (b && !grounds) { const s = getComputedStyle(b); if (s.backgroundImage.includes('gradient')) grounds = s.backgroundImage.match(/rgba?\([^)]+\)/g).map(rgb); else if (rgb(s.backgroundColor)[3] > .99) grounds = [rgb(s.backgroundColor)]; b = b.parentElement; }
    for (const g of grounds || [[255, 255, 255]]) { const r = ratio(rgb(getComputedStyle(e).color), g); low = Math.min(low, r); if (r < 4.5) out.push(`contrast ${r.toFixed(2)} "${walk.currentNode.data.trim().slice(0, 30)}"`); } }
  return { out, low };
};

const browser = await chromium.launch(); let views = 0, low = 99;
for (const [mode, dir, clean] of [['preview', HERE, false], ['trial', TRIAL.dir, true]]) {
  const s = await serve(dir, clean), pages = fs.readdirSync(dir).filter(f => f.endsWith('.html'));
  const links = new Map();
  for (const scheme of ['light', 'dark']) for (const width of [360, 390, 768, 1280]) {
    const ctx = await browser.newContext({ viewport: { width, height: width < 700 ? 780 : 900 }, colorScheme: scheme, reducedMotion: 'reduce', locale: 'fr-FR' }), page = await ctx.newPage();
    let at = '';
    page.on('console', m => { if (['error', 'warning'].includes(m.type())) is(false, `${at} console: ${m.text()}`); });
    page.on('pageerror', e => is(false, `${at} error: ${e.message}`));
    page.on('request', r => is(r.url().startsWith(s.url), `${at} asks another site: ${r.url()}`));
    page.on('response', r => is(r.status() < 400, `${at} ${r.status()} ${r.url()}`));
    for (const f of pages) {
      at = `${mode} ${f} ${width} ${scheme}`; views++;
      await page.goto(s.url + (clean ? f.replace(/\.html$/, '').replace(/^index$/, '') : f), { waitUntil: 'load' });
      await page.evaluate(async () => { document.querySelectorAll('img').forEach(i => i.loading = 'eager'); document.querySelectorAll('details').forEach(d => d.open = true); await document.fonts.ready; await Promise.all([...document.images].filter(i => i.getAttribute('src')).map(i => i.decode().catch(() => {}))); });
      const r = await page.evaluate(look); low = Math.min(low, r.low); is(!r.out.length, `${at}: ${r.out.slice(0, 4).join('; ')}`);
      if (width === 360 && scheme === 'light') {
        for (const h of await page.$$eval('a', a => a.map(x => x.href))) links.set(h, f);
        const text = await page.locator('body').innerText();
        is(!/\{\w+\}|undefined|null|\[[^\]]*\]\(/.test(text), `${at}: unfinished words`);
        is(!/(গ্রামোফোন|ভয়েসওভার|voiceover|वॉइसओवर|gramophone)/i.test(text), `${at}: voice work is still on the page`);
      }
      if (SHOTS && mode === 'trial' ? /^(en|bn|hi)(-storybook|-activity|-help|-contact)?\.html$|^(404|index)/.test(f) : SHOTS && /^(en|bn|hi)(-storybook|-sheets)?\.html$/.test(f)) await page.screenshot({ path: path.join(SHOTS, `${mode}-${f.slice(0, -5)}-${width}-${scheme}.jpg`), type: 'jpeg', quality: 70, fullPage: true });
    }
    await ctx.close();
  }
  // every link leads somewhere
  const page = await browser.newPage();
  for (const [h, from] of links) {
    if (!h.startsWith(s.url)) { is(h.startsWith('https://pay.example/p/') || /^(mailto|tel):/.test(h), `${from} leads to ${h}`); continue; }
    const r = await page.request.get(h, { maxRedirects: 0 }); is(r.status() === 200, `${mode} ${from}: link ${h} gives ${r.status()}`);
    const id = new URL(h).hash.slice(1); if (id) is((await r.text()).includes(`id="${id}"`), `${mode} ${from}: no place ${h}`);
  }
  if (mode === 'preview') for (const f of pages) is(!/class="btn buy"|ld\+json|mailto:/.test(fs.readFileSync(path.join(dir, f), 'utf8')), `${f}: preview shows a buy button or details`);
  else {
    const t = f => fs.readFileSync(path.join(dir, f), 'utf8');
    is(t('en-storybook.html').includes('Trial &lt;b&gt;Seller&lt;/b&gt;') && !t('en-storybook.html').includes('<b>Seller'), 'seller name is not made safe');
    const d = JSON.parse(t('hi-activity.html').match(/ld\+json">(.*?)<\/script>/)[1]); is(d.offers[0].price === '199' && d.offers[0].priceCurrency === 'INR', 'structured data price');
    is(!t('en-sheets.html').includes('ld+json'), 'structured data on a product that is not for sale');
    for (const m of t('sitemap.xml').matchAll(/<loc>(.*?)<\/loc>/g)) is((await page.request.get(m[1].replace('https://shop.example/', s.url), { maxRedirects: 0 })).status() === 200, 'sitemap: ' + m[1]);
    await page.goto(s.url + 'en-storybook'); is(/₹199/.test(await page.locator('.box').innerText()) && /₹5/.test(await page.locator('.box').innerText()) && /₹204/.test(await page.locator('.box').innerText()), 'price, fee and total are not beside the button');
    is((await page.request.get(s.url + 'a/b/c')).status() === 404, 'not-found page'); await page.goto(s.url + 'a/b/c'); await page.click('a[lang=hi]'); is(page.url() === s.url + 'hi', 'not-found page leads to ' + page.url());
  }
  // language choice, large samples, keyboard
  for (const [locale, want] of [['bn-IN', 'bn'], ['hi-IN', 'hi'], ['en-US', 'en'], ['fr-FR', '']]) {
    const c = await browser.newContext({ locale }), q = await c.newPage(); await q.goto(s.url + (clean ? '' : 'index.html')); await q.waitForTimeout(250);
    is(want ? q.url().startsWith(s.url + want) : /(index\.html|\/)$/.test(q.url()), `browser in ${locale} came to ${q.url()}`);
    if (want === 'en') { await q.click('.langs a[lang=bn]'); await q.goto(s.url + (clean ? '' : 'index.html')); await q.waitForTimeout(250); is(q.url().startsWith(s.url + 'bn'), 'the chosen language is forgotten'); }
    await c.close();
  }
  const end = clean ? '' : '.html';
  await page.goto(s.url + 'en-activity' + end + '#"><img src=x onerror=alert(1)>'); is(!(await page.content()).includes('onerror'), 'the address got into the page');
  await page.goto(s.url + 'en-activity' + end); await page.keyboard.press('Tab'); is(await page.evaluate(() => document.activeElement.className === 'skip' && document.activeElement.getBoundingClientRect().top >= 0), 'skip link');
  let hit = false; for (let i = 0; i < 40 && !hit; i++) { await page.keyboard.press('Tab'); hit = await page.evaluate(() => document.activeElement.matches('[data-big]')); is(await page.evaluate(() => getComputedStyle(document.activeElement).outlineStyle !== 'none' || document.activeElement === document.body), 'focus is not visible'); }
  is(hit, 'samples cannot be reached with the keyboard'); await page.keyboard.press('Enter'); is(await page.locator('#big').evaluate(d => d.open), 'sample does not open');
  const a = await page.locator('#big img').getAttribute('src'); await page.keyboard.press('ArrowRight'); is(a !== await page.locator('#big img').getAttribute('src'), 'arrow key'); await page.keyboard.press('Escape'); is(!await page.locator('#big').evaluate(d => d.open), 'Escape');
  // without scripts, and on a slow line
  const nc = await browser.newContext({ javaScriptEnabled: false }), np = await nc.newPage(); await np.goto(s.url + (clean ? '' : 'index.html')); await np.click('a[lang=bn]'); await np.click('.shelf a'); is((await np.locator('h1').innerText()).length > 3, 'without scripts'); await nc.close();
  for (const l of LANGS) { const c = await browser.newContext({ viewport: { width: 360, height: 780 }, deviceScaleFactor: 2 }), q = await c.newPage(), d = await c.newCDPSession(q); await d.send('Network.enable'); await d.send('Network.emulateNetworkConditions', { offline: false, latency: 300, downloadThroughput: 50000, uploadThroughput: 50000 });
    let bytes = 0; d.on('Network.loadingFinished', e => bytes += e.encodedDataLength); await q.goto(s.url + l + end, { waitUntil: 'load' }); const t = await q.evaluate(() => Math.round(performance.getEntriesByName('first-contentful-paint')[0].startTime)); console.log(`${mode} ${l} home, 400 kbit/s line: words after ${(t / 1000).toFixed(1)} s, ${Math.round(bytes / 1024)} KB`); is(t < 4000, `${l} slow line ${t} ms`); await c.close(); }
  await page.close(); s.end();
}
await browser.close(); fs.rmSync(T, { recursive: true });
console.log(`${views} page views. ${ok} checks passed, ${bad.length} problems. Lowest contrast ${low.toFixed(2)}`); bad.slice(0, 40).forEach(x => console.log(' - ' + x));
process.exit(bad.length ? 1 : 0);
