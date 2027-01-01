// Tests the lessons as a learner meets them, served with the site's own security rule.
//   NODE_PATH=$(npm root -g) node shop/learn/test-learn.mjs [folder for pictures]
import { createRequire } from 'node:module'; import http from 'node:http'; import fs from 'node:fs'; import path from 'node:path'; import vm from 'node:vm'; import { fileURLToPath } from 'node:url';
const { chromium } = createRequire(path.join(process.env.NODE_PATH || '.', 'x.js'))('playwright');
const HERE = path.dirname(fileURLToPath(import.meta.url)), SHOP = path.dirname(HERE), SHOTS = process.argv[2];
let ok = 0; const bad = []; const is = (good, what) => { if (good) ok++; else if (!bad.includes(what)) bad.push(what); };
if (SHOTS) fs.mkdirSync(SHOTS, { recursive: true });

// ---- the words: every talk reaches its end, nothing is missing, nothing is left over
const DATA = {}, ways = {};
for (const l of ['bn', 'hi']) {
  const L = DATA[l] = vm.runInNewContext(fs.readFileSync(path.join(HERE, `lesson-${l}.js`), 'utf8') + ';LESSON'), used = new Set([L.cover[0]]); ways[l] = [];
  const own = l === 'bn' ? /[\u0980-\u09ff]/ : /[\u0900-\u097f]/, other = l === 'bn' ? /[\u0900-\u0963\u0966-\u097f]/ : /[\u0980-\u09ff]/;
  const triple = (s, where) => is(Array.isArray(s) && s.length === 3 && /^[\x20-\x7e’]+$/.test(s[0]) && own.test(s[1]) && own.test(s[2]) && !/[A-Za-z]/.test(s[1] + s[2]), `${l} ${where}: line not complete: ${s}`);
  L.stories.forEach((s, n) => { const met = new Set(); let count = 0; used.add(s.pic); used.add(s.end.pic); triple(s.end.today, `story ${n + 1} end`);
    const walk = (id, len) => { const t = s.turns[id]; if (!t) return is(false, `${l} story ${n + 1}: no turn ${id}`); if (len > 12) return is(false, `${l} story ${n + 1}: endless`); met.add(id);
      for (const a of t.answers) { const to = a.to || t.to; if (to === 'end') count++; else walk(to, len + 1); } };
    walk(s.first, 0); ways[l].push(count); is(met.size === Object.keys(s.turns).length, `${l} story ${n + 1}: a turn nobody reaches`);
    for (const [id, t] of Object.entries(s.turns)) { used.add(t.pic); t.say.forEach(x => triple(x, `${n + 1}${id}`)); is(t.answers.length > 1 && t.answers.some(a => a.mood !== 'weak'), `${l} ${n + 1}${id}: no good answer`);
      for (const a of t.answers) { if (a.say) triple(a.say, `${n + 1}${id} answer`); else is(a.quiet, `${l} ${n + 1}${id}: empty answer`); if (a.mood === 'weak') is(a.to && s.turns[a.to].part === (t.part || id), `${l} ${n + 1}${id}: a weak answer leads nowhere`); }
      if (t.guess) is(t.guess.options.length === 3 && (t.guess.open || t.guess.options[t.guess.right]), `${l} ${n + 1}${id}: guess`); } });
  for (const p of used) is(fs.existsSync(path.join(HERE, 'img', p + '.svg')) && (L.pics[p] || p === L.cover[0]), `${l}: picture ${p}`);
  for (const p of Object.keys(L.pics)) is(used.has(p), `${l}: picture ${p} is never shown`);
  is(!other.test(JSON.stringify({ ...L, ui: { ...L.ui, other: '' } })), `${l}: letters of the other language`);
}
is(JSON.stringify(Object.keys(DATA.bn.ui)) === JSON.stringify(Object.keys(DATA.hi.ui)), 'the two editions have different button names');

// ---- small server with the rule from _headers; also addresses without .html, as on the site
const head = Object.fromEntries([...fs.readFileSync(path.join(SHOP, '_headers'), 'utf8').split('\n/')[0].matchAll(/^ {2}([\w-]+): (.*)$/gm)].map(m => [m[1], m[2]]));
const TYPES = { html: 'text/html; charset=utf-8', css: 'text/css', js: 'text/javascript', svg: 'image/svg+xml', woff2: 'font/woff2' };
const server = http.createServer((q, r) => { let f = path.join(SHOP, decodeURIComponent(new URL(q.url, 'http://x').pathname)); if (!path.extname(f)) f += '.html'; const good = f.startsWith(SHOP) && fs.existsSync(f); r.writeHead(good ? 200 : 404, { ...head, 'Content-Type': TYPES[f.split('.').pop()] || 'text/plain' }); if (good) fs.createReadStream(f).pipe(r); else r.end(); });
await new Promise(go => server.listen(0, '127.0.0.1', go)); const URL_ = `http://127.0.0.1:${server.address().port}/learn/`;

const browser = await chromium.launch();
// a pretend voice; "how": works | quiet (starts never) | error | remote (only voices that send text away) | none
const fake = how => { window.spoken = [];
  const set = (k, v) => Object.defineProperty(window, k, { value: v, configurable: true, writable: true });
  if (how === 'none') { set('speechSynthesis', undefined); set('SpeechSynthesisUtterance', undefined); return; }
  let q = []; const voices = [{ lang: 'hi-IN', localService: true }, { lang: 'en-US', localService: how !== 'remote' }, { lang: 'en_IN', localService: how !== 'remote' }];
  set('SpeechSynthesisUtterance', class { constructor(t) { this.text = t; } });
  set('speechSynthesis', { speaking: false, pending: false, getVoices: () => voices, addEventListener() {}, cancel() { const old = q; q = []; this.speaking = false; old.forEach(u => setTimeout(() => u.onerror({ error: 'interrupted' }))); },
    speak(u) { window.spoken.push([u.text, u.rate, u.voice.lang]); if (how === 'quiet') return; if (how === 'error') return setTimeout(() => u.onerror({ error: 'synthesis-failed' })); q = [u]; this.speaking = true; setTimeout(() => { if (q[0] === u) u.onstart(); }, 5); setTimeout(() => { if (q[0] === u) { q = []; this.speaking = false; u.onend(); } }, 120); } }); };
const open = async ({ voice = 'works', width = 390, height = 800, dark = false, fast = false, store = true, hash = '', lang = 'bn', page = lang + '.html' } = {}) => {
  const c = await browser.newContext({ viewport: { width, height }, colorScheme: dark ? 'dark' : 'light', reducedMotion: 'reduce' }), p = await c.newPage();
  p.on('pageerror', e => is(false, `error on the page: ${e.message}`)); p.on('console', m => { if (m.type() === 'error' || m.type() === 'warning') is(false, 'console: ' + m.text()); });
  p.on('request', r => is(r.url().startsWith(URL_.replace('learn/', '')), 'request to another address: ' + r.url()));
  await p.addInitScript(fake, voice);
  if (fast) await p.addInitScript(() => { let t = 0; performance.now = () => t += 1000; });
  if (!store) await p.addInitScript(() => Object.defineProperty(window, 'localStorage', { get() { throw new Error('blocked'); } }));
  await p.goto(URL_ + page + hash); p.done = () => c.close(); return p;
};
const main = p => p.locator('.l-btn.main').last(), wait = p => p.waitForTimeout(380), step = p => p.evaluate(() => location.hash);

// ---- every way through every talk, pressed button by button
for (const lang of ['bn', 'hi']) {
  const p = await open({ lang, fast: true, voice: 'none' });
  const r = await p.evaluate(async () => {
    const errors = new Set(), ends = [], seen = new Set(), next = f => new Promise((ok, no) => { const t = setTimeout(() => no(new Error('stuck at ' + location.hash)), 2000); addEventListener('hashchange', () => { clearTimeout(t); ok(); }, { once: true }); f(); });
    const q = s => [...document.querySelectorAll(s)], mainBtn = () => q('.l-btn.main').at(-1); let screens = 0;
    const check = () => { screens++; if (/undefined|null|NaN|\[object/.test(document.body.innerText)) errors.add('broken text at ' + location.hash); if (q('h1').length !== 1) errors.add('not one heading at ' + location.hash); if (document.activeElement.tagName !== 'H1') errors.add('focus not on the heading at ' + location.hash); };
    const press = async b => { await next(() => b.click()); check(); };
    const toChoose = async () => { q('.l-play button')[0].click(); await press(mainBtn()); if (location.hash.includes('/guess/')) { for (const b of q('.l-pick')) { b.click(); if (!q('.l-answer')[0].textContent) errors.add('no reply at ' + location.hash); } await press(mainBtn()); } if (location.hash.includes('/words/')) await press(mainBtn()); };
    const walk = async (n, hash) => { location.hash = hash; await new Promise(r => setTimeout(r)); if (location.hash.includes('/listen/')) await toChoose(); const here = location.hash, count = q('.l-mine').length;
      for (let k = 0; k < count; k++) { if (location.hash !== here) await next(() => { location.hash = here; }); const weak = LESSON.stories[n - 1].turns[here.split('~').at(-1).split('/').at(-1)].answers[k].mood === 'weak'; await press(q('.l-mine')[k]);
        if (!weak) { if (!location.hash.includes('/say/')) errors.add('no "say it" after ' + here); await press(mainBtn()); }
        if (location.hash.includes('/again/')) { let i = 0; while (location.hash.includes('/again/')) { mainBtn().click(); if (q('.me .l-en').length !== 1) errors.add('answer not shown ' + location.hash); await press(mainBtn()); i++; } const good = location.hash.split('/')[2].split('~').filter(x => { const [id, a] = x.split('.'); return LESSON.stories[n - 1].turns[id].answers[a].mood !== 'weak'; }).length; if (i !== good || i < 4) errors.add(`${i} parts in the whole talk, not ${good}: ${location.hash}`); if (!location.hash.includes('/end/')) errors.add('no end'); ends.push(location.hash); }
        else await walk(n, location.hash); } };
    try { for (const n of [1, 2, 3]) { await next(() => { location.hash = '#' + n; }); check(); await press(mainBtn()); await walk(n, location.hash); await next(() => { location.hash = '#'; }); } } catch (e) { errors.add(e.message); }
    return { errors: [...errors], ends: [...new Set(ends)], screens };
  });
  r.errors.forEach(e => is(false, `${lang}: ${e}`)); [1, 2, 3].forEach(n => { const got = r.ends.filter(e => e.startsWith('#' + n)).length; is(got === ways[lang][n - 1], `${lang} story ${n}: ${got} of ${ways[lang][n - 1]} ways reached the end`); });
  console.log(`${lang}: ${ways[lang].join(' + ')} ways, ${r.screens} screens pressed through`); await p.done();
}

// ---- voice: two speeds, the Indian voice, hidden words; and every kind of silence
{ const p = await open({ hash: '#1' }); await wait(p); await main(p).click(); await p.waitForSelector('.l-bars'); is(await p.locator('.l-bubble .l-en').count() === 0, 'words are not hidden at first'); await wait(p);
  await p.locator('.l-hear').click(); await wait(p); await p.locator('.l-slow').click(); await p.waitForTimeout(300); const s = await p.evaluate(() => spoken);
  is(s.length === 2 && s[0][1] === 1 && s[1][1] < .7 && s[0][2] === 'en_IN' && s[0][0].includes('umbrella'), 'voice: ' + JSON.stringify(s)); is(await p.locator('.l-bars').count() === 1 && !await p.locator('.l-silent').textContent(), 'a working voice shows the words'); await p.done(); }
for (const voice of ['none', 'quiet', 'error', 'remote']) { const p = await open({ voice, hash: '#1/listen/a' }); await wait(p); await p.locator('.l-hear').click(); await p.waitForSelector('.l-bubble .l-en', { timeout: 6000 }).catch(() => is(false, `voice ${voice}: words not shown`));
  is((await p.locator('.l-silent').textContent()).length > 10, `voice ${voice}: no line that says so`); is(await main(p).isVisible(), `voice ${voice}: no way on`); if (voice === 'remote') is((await p.evaluate(() => spoken.length)) === 0, 'a voice that sends text away was used');
  if (SHOTS && voice === 'none') await p.screenshot({ path: path.join(SHOTS, 'no-voice.png'), fullPage: true }); await main(p).click({ delay: 20 }); await p.waitForTimeout(400); await main(p).count(); await p.done(); }
{ const p = await open({ hash: '#1/listen/a' }); await wait(p); await p.locator('.l-btn.quiet').click(); is(await p.locator('.l-bubble .l-en').count() === 3 && await main(p).isVisible(), '"show me the words" does not work'); await p.done(); }
// speaking stops when the page changes
{ const p = await open({ hash: '#1/listen/a' }); await wait(p); await p.locator('.l-hear').click(); await main(p).click(); await p.waitForSelector('.l-pick'); is(!await p.evaluate(() => speechSynthesis.speaking), 'the voice talks on after the page has changed'); await p.done(); }

// ---- quick presses: two presses on one spot move one screen only, and nothing breaks under a storm of presses
{ const p = await open({ hash: '#1' }); await wait(p); await main(p).dblclick(); await p.waitForTimeout(150); is(await step(p) === '#1/listen/a', 'double press went to ' + await step(p));
  await p.goto(URL_ + 'bn.html#1/choose/a'); await wait(p); await p.locator('.l-mine').first().dblclick(); await p.waitForTimeout(150); is(await step(p) === '#1/say/a.0', 'double press on an answer went to ' + await step(p));
  await p.evaluate(async () => { for (let i = 0; i < 300; i++) { const b = [...document.querySelectorAll('button')]; b[i * 7 % b.length].click(); await new Promise(r => setTimeout(r, i % 3 ? 2 : 30)); } }); await wait(p); is(await p.locator('h1').count() === 1, 'many presses broke the page'); await p.done(); }

// ---- back, forward, reload, own back button, strange addresses, both kinds of memory
{ const p = await open(); await wait(p); await main(p).click(); await wait(p); await main(p).click(); await wait(p); await p.locator('.l-hear').click(); await main(p).click(); await wait(p); is(await step(p) === '#1/guess/a', 'first steps');
  await p.reload(); is(await step(p) === '#1/guess/a' && await p.locator('.l-pick').count() === 3, 'reload loses the place'); await wait(p);
  await p.goBack(); is(await step(p) === '#1/listen/a', 'back'); await p.goForward(); is(await step(p) === '#1/guess/a', 'forward'); await wait(p);
  for (const want of ['#1/listen/a', '#1', '']) { await p.locator('.l-back').click(); await p.waitForTimeout(450); is(await step(p) === want, `own back button: ${await step(p)}, not ${want}`); }
  is(await main(p).textContent() === DATA.bn.ui.resume, 'home does not offer to go on'); await main(p).click(); await p.waitForTimeout(100); is(await step(p) === '#1/listen/a' || await step(p) === '#1/guess/a', 'going on leads to ' + await step(p));
  await p.goto(URL_ + 'bn.html'); await p.reload(); await wait(p); await p.locator('.l-forget').click(); is(await p.evaluate(() => localStorage.length) === 0 && await main(p).textContent() === DATA.bn.ui.begin, 'forgetting does not work'); await p.done(); }
{ const p = await open({ hash: '#1/say/a.2~a2.0' }); await wait(p); for (const want of ['#1/choose/a.2~a2', '#1/words/a.2~a2', '#1/listen/a.2~a2', '#1/choose/a', '#1/guess/a', '#1/listen/a', '#1', '']) { await p.locator('.l-back').click(); await p.waitForTimeout(450); is(await step(p) === want, `back from a fresh page: ${await step(p)}, not ${want}`); } await p.done(); }
for (const hash of ['#9', '#0', '#1/listen/zz', '#1/listen/constructor', '#1/say/a', '#1/end/a.0', '#1/again/a.0~b.0~c.0~d.0/99', '#1/choose/a.9', '#1/words/a', '#x/<img src=x>', '#%', '#1/listen/a.0~a.0', '#1/listen/']) { const p = await open({ hash }); is(await p.locator('.l-list').count() === 1, 'strange address not sent home: ' + hash); await p.done(); }
{ const p = await open({ store: false }); is(await p.locator('.l-kept').textContent() === DATA.bn.ui.notKept, 'no word about missing memory'); await wait(p); await main(p).click(); await wait(p); await main(p).click(); await wait(p); is(await step(p) === '#1/listen/a', 'without memory the talk does not start'); await p.reload(); is(await step(p) === '#1/listen/a', 'without memory reload loses the place');
  await p.goto(URL_ + 'bn.html#1/end/a.0~b.0~c.0~d.0'); is(await p.locator('.l-today').count() === 1, 'without memory no end'); await p.done(); }
{ const p = await open(); for (const junk of ['{', 'null', '5', '{"at":"#9/x/y","done":7}', '{"at":{},"done":[1,2,3]}', '{"at":"javascript:alert(1)"}']) { await p.evaluate(j => localStorage.setItem('learn-english-bn', j), junk); await p.reload(); is(await p.locator('.l-list').count() === 1, 'broken memory: ' + junk); } await p.done(); }

// ---- keyboard only
{ const p = await open({ hash: '#1' }); await wait(p); for (let i = 0; i < 12 && !(await p.evaluate(() => document.activeElement.matches('.l-btn.main'))); i++) await p.keyboard.press('Tab'); await p.keyboard.press('Enter'); await wait(p); is(await step(p) === '#1/listen/a', 'keyboard'); await p.keyboard.press('Tab'); await p.keyboard.press('Space'); await p.waitForTimeout(50); is((await p.evaluate(() => spoken.length)) === 1, 'keyboard cannot play'); await p.done(); }

// ---- how it looks: every kind of screen at three widths, light and dark; letters of 18 px, buttons of 56 px, contrast, names
const look = () => { const out = [], W = document.documentElement.clientWidth, box = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
  const rgb = c => { box.clearRect(0, 0, 1, 1); box.fillStyle = c; box.fillRect(0, 0, 1, 1); const d = box.getImageData(0, 0, 1, 1).data; return [d[0], d[1], d[2], d[3] / 255]; }, lum = c => { const [r, g, b] = c.map(v => (v /= 255) <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4); return .2126 * r + .7152 * g + .0722 * b; };
  if (document.documentElement.scrollWidth > W) out.push('sideways scroll');
  for (const e of document.querySelectorAll('body *')) { const r = e.getBoundingClientRect(), c = getComputedStyle(e), text = [...e.childNodes].some(n => n.nodeType === 3 && n.data.trim()); if (!r.width || e.closest('.l-sr')) continue;
    if (r.right > W + 1 || r.left < -1) out.push('outside: ' + e.className);
    if (e.matches('a,button') && (r.height < 56 || r.width < 44)) out.push(`small button ${Math.round(r.width)}x${Math.round(r.height)}: ${e.textContent}`);
    if (e.matches('img') && (!e.complete || !e.naturalWidth || !e.hasAttribute('alt'))) out.push('picture missing: ' + e.src);
    if (text) { if (parseFloat(c.fontSize) < 18) out.push(`letters ${c.fontSize}: ${e.textContent.slice(0, 20)}`); if (e.scrollWidth > e.clientWidth + 1 && c.display !== 'inline') out.push('text cut: ' + e.textContent.slice(0, 20));
      let b = e; while (b && rgb(getComputedStyle(b).backgroundColor)[3] < 1) b = b.parentElement; const f = lum(rgb(c.color).slice(0, 3)), g = lum(rgb(b ? getComputedStyle(b).backgroundColor : '#fff').slice(0, 3)), k = (Math.max(f, g) + .05) / (Math.min(f, g) + .05); if (k < 4.5) out.push(`contrast ${k.toFixed(1)}: ${e.textContent.slice(0, 20)}`); } }
  return [...new Set(out)]; };
for (const lang of ['bn', 'hi']) for (const width of [320, 390, 1280]) for (const dark of [false, true]) { const p = await open({ lang, width, dark, height: width > 1000 ? 800 : 760 });
  const all = [['home', ''], ...[1, 2, 3].flatMap(n => { const s = DATA[lang].stories[n - 1], g = id => s.turns[id], out = [[`${n}-intro`, `#${n}`]]; let way = '';
    for (const id of ['a', 'b', 'c', 'd']) { for (const st of ['listen', g(id).guess && 'guess', g(id).words !== 0 && 'words', 'choose']) if (st) out.push([`${n}${id}-${st}`, `#${n}/${st}/${way}${id}`]); out.push([`${n}${id}-say`, `#${n}/say/${way}${id}.0`]);
      g(id).answers.forEach((a, k) => { if (a.to) for (const st of ['listen', 'words', 'choose']) out.push([`${n}${a.to}-${st}`, `#${n}/${st}/${way}${id}.${k}~${a.to}`]); }); way += id + '.0~'; }
    way = way.slice(0, -1); out.push([`${n}-again`, `#${n}/again/${way}/0`], [`${n}-end`, `#${n}/end/${way}`]); return out; })];
  for (const [name, hash] of all) { await p.evaluate(h => { location.hash = h || '#'; }, hash); await p.waitForTimeout(25); is(await step(p) === hash, `screen ${name} not reached`); await p.evaluate(() => Promise.all([document.fonts.ready, ...[...document.images].map(i => i.decode().catch(() => {}))]));
    if (name.endsWith('guess')) await p.evaluate(() => { const real = performance.now.bind(performance); performance.now = () => real() + 9999; for (const b of document.querySelectorAll('.l-pick')) b.click(); performance.now = real; });
    for (const x of await p.evaluate(look)) is(false, `${lang} ${width}${dark ? ' dark' : ''} ${name}: ${x}`); ok++;
    if (SHOTS) await p.screenshot({ path: path.join(SHOTS, `${lang}-${width}${dark ? '-dark' : ''}-${name}.png`), fullPage: true }); }
  await p.done(); }

// ---- the address without .html, as Cloudflare Pages gives it
{ const p = await open({ page: 'hi' }); is(await p.locator('h1').textContent() === DATA.hi.ui.title, 'address without .html'); await p.done(); }
await browser.close(); server.close();
console.log(`${ok} checks good, ${bad.length} bad`); for (const b of bad.slice(0, 60)) console.log(' - ' + b); process.exit(bad.length ? 1 : 0);
