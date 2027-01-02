// Makes every page of the shop from products.json, settings.json and lang/. Needs only Node, no packages.
//   node shop/build.mjs                preview pages in shop/ (never with the seller's details, never a buy button)
//   node shop/build.mjs --out FOLDER   the clean folder to publish, with private/seller.json and buy buttons
// --strict ends with an error when something marked on_sale cannot be bought. README.md explains the rest.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const MARK = '<meta name="generator" content="shop/build.mjs">';
const CHANGED = '2027-01-01';               // date shown on the policy pages: change it when their words change
const MENU = ['refund', 'licence', 'terms', 'privacy', 'contact'];
const SELLER = ['email', 'phone', 'sellerName', 'sellerAddress', 'grievanceName', 'grievanceContact'];

const stop = m => { console.error('STOPPED, nothing was written: ' + m); process.exit(2); };
const arg = n => { const i = process.argv.indexOf(n); if (i < 0) return ''; const v = process.argv[i + 1]; if (!v || v.startsWith('--')) stop(`${n} needs a value`); return path.resolve(v); };
const known = ['--out', '--from', '--strict'];
process.argv.slice(2).forEach((a, i, all) => { if (!known.includes(a) && !['--out', '--from'].includes(all[i - 1])) stop(`unknown word ${a}`); });
const OUT = arg('--out'), FROM = arg('--from') || HERE;   // --from: other products.json, settings.json and private/ (for tests)
const read = f => { try { return JSON.parse(fs.readFileSync(f, 'utf8').replace(/^\uFEFF/, '')); } catch (e) { stop(`${path.basename(f)}: ${e.message}`); } };
const isObj = v => v && typeof v === 'object' && !Array.isArray(v);
const str = v => typeof v === 'string' ? v.trim() : '';

// ---- where to write
const under = (a, b) => { const r = path.relative(b, a); return r === '' || (!r.startsWith('..') && !path.isAbsolute(r)); };
if (OUT) {
  const real = p => { let q = p, rest = []; while (!fs.existsSync(q)) { rest.unshift(path.basename(q)); q = path.dirname(q); } return path.join(fs.realpathSync(q), ...rest); };
  const o = real(OUT), repo = fs.realpathSync(path.dirname(HERE)), shop = fs.realpathSync(HERE);
  if (under(repo, o)) stop('--out would replace the whole project');
  if (under(o, repo) && !['out', 'private'].some(d => under(o, path.join(shop, d)) && o !== path.join(shop, d)))
    stop('the folder would hold the seller\'s address, and this repository is public. Use a folder in shop/out/ or outside the repository');
  if (fs.existsSync(OUT)) {
    const has = fs.readdirSync(OUT);
    if (has.length && !(has.includes('index.html') && fs.readFileSync(path.join(OUT, 'index.html'), 'utf8').includes(MARK))) stop('--out is not empty and was not made by this program');
  }
}

// ---- data
const LANGS = read(path.join(HERE, 'lang/languages.json')), codes = Object.keys(LANGS);
const TEXT = Object.fromEntries(codes.map(c => [c, read(path.join(HERE, `lang/${c}.json`))]));
const S = read(path.join(FROM, 'settings.json'));
for (const k of SELLER) if (k in S) stop(`${k} must not be in settings.json, because this repository is public. Put it in private/seller.json`);
const sellerFile = path.join(FROM, 'private/seller.json');
if (OUT && fs.existsSync(sellerFile)) {
  const own = read(sellerFile);
  if (!isObj(own) || Object.keys(own).some(k => !SELLER.includes(k))) stop('private/seller.json may hold only ' + SELLER.join(', '));
  Object.assign(S, own);
}
const PRODUCTS = read(path.join(FROM, 'products.json'));
if (!Array.isArray(PRODUCTS)) stop('products.json must be a list');
const STATES = ['coming', 'checking', 'ready', 'on_sale'], PIC = /^[a-z0-9-]+(\{lang\})?[a-z0-9-]*\.(jpg|png|mp4)$/;
const pageKeys = Object.keys(TEXT.en.pages);
PRODUCTS.forEach((p, i) => {
  const at = `product ${i + 1} (${p?.id})`;
  if (!isObj(p) || !/^[a-z0-9-]+$/.test(p.id || '')) stop(at + ': id must be small letters, digits and -');
  if (pageKeys.includes(p.id) || PRODUCTS.findIndex(q => q.id === p.id) !== i) stop(at + ': id is already used');
  if (!STATES.includes(p.status)) stop(at + ': status must be one of ' + STATES.join(', '));
  p.langs ??= []; p.soon ??= []; p.shots ??= [];
  for (const k of ['langs', 'soon', 'shots']) if (!Array.isArray(p[k])) stop(`${at}: ${k} must be a list`);
  for (const l of [...p.langs, ...p.soon]) if (!codes.includes(l)) stop(`${at}: no page language ${l}`);
  for (const f of [p.cover, ...p.shots, p.video].filter(Boolean)) if (!PIC.test(f)) stop(`${at}: picture name ${f}`);
  if (!p.cover) stop(at + ': cover is missing');
  for (const c of codes) if (!TEXT[c].product[p.id]) stop(`lang/${c}.json has no words for ${p.id}`);
});

// ---- may it be sold?
const email = /^[^\s@<>"'()]+@[a-z0-9-]+(\.[a-z0-9-]+)+$/i;
const shopName = l => str(isObj(S.shopName) ? S.shopName[l] : S.shopName);
let SITE = '';
if (str(S.site)) {
  let u; try { u = new URL(S.site); } catch { stop('site in settings.json is not an address'); }
  if (u.protocol !== 'https:' || u.username || u.port || u.search || u.hash || !u.hostname.includes('.')) stop('site must be a plain https address');
  SITE = u.href.replace(/\/*$/, '/');
}
const days = Number.isInteger(S.refundDays) && S.refundDays > 0 && S.refundDays <= 365 ? S.refundDays : 0;
if (S.refundDays != null && S.refundDays !== '' && !days) stop('refundDays must be a whole number from 1 to 365');
const missing = [
  ...codes.filter(l => !shopName(l)).map(l => `shopName (${l})`),
  ...(days ? [] : ['refundDays']), ...(SITE ? [] : ['site']),
  ...(str(S.sellerName) ? [] : ['sellerName (private/seller.json)']), ...(str(S.sellerAddress) ? [] : ['sellerAddress (private/seller.json)']),
  ...(email.test(str(S.email)) ? [] : ['email (private/seller.json)'])];
const COMPLETE = !missing.length, LIVE = !!OUT && COMPLETE;
const HOSTS = (Array.isArray(S.payHosts) ? S.payHosts : []).map(h => String(h).toLowerCase());

const payLink = url => {
  let u; try { u = new URL(url); } catch { return null; }
  // exactly an allowed host, plain https, and a real page on it, not the company's front page
  return /^https:\/\/[a-z0-9.-]+\/[A-Za-z0-9._~\/%?=&+-]+$/.test(url) && u.protocol === 'https:' && HOSTS.includes(u.hostname) && u.pathname.length > 1 ? u : null;
};
const amounts = (p, l) => Object.entries(isObj(p.price?.[l]) ? p.price[l] : {}).filter(([c, n]) => {
  if (n === null || n === '') return false;
  if (!/^[A-Z]{3}$/.test(c) || typeof n !== 'number' || !(n > 0) || !Number.isFinite(n) || n > 1e6) stop(`${p.id}, ${l}: price must look like {"INR": 199}`);
  return true;
}).sort((a, b) => (b[0] === 'INR') - (a[0] === 'INR'));
const blocked = (p, l) => {
  const why = [];
  if (p.status !== 'on_sale') why.push('status is ' + p.status);
  if (!p.langs.includes(l)) why.push('no file in this language');
  if (!amounts(p, l).length) why.push('no price');
  if (!str(p.buy?.[l])) why.push('no payment link'); else if (!payLink(str(p.buy[l]))) why.push('payment link is not an https page on ' + (HOSTS.join(', ') || 'an allowed host'));
  if (!COMPLETE) why.push('settings are not complete');
  if (!OUT) why.push('preview only');
  return why;
};
const sells = (p, l) => !blocked(p, l).length;
const SELLING = PRODUCTS.some(p => codes.some(l => sells(p, l)));

// ---- small writing helpers. Everything from a file goes through esc().
const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const fill = (s, o) => s.replace(/\{(\w+)\}/g, (m, k) => k in o ? o[k] : stop(`unknown {${k}} in lang/: ${s.slice(0, 50)}`));
const ending = OUT && S.cleanLinks !== false ? '' : '.html';
const to = (l, k) => (k ? `${l}-${k}` : l) + ending;
const abs = (l, k) => SITE + to(l, k);
const rich = (s, l, o = {}) => esc(fill(s, o)).replace(/\[([^\]]+)\]\(([a-z-]+)\)/g, (m, t, k) => pageKeys.includes(k) ? `<a href="${to(l, k)}">${t}</a>` : stop(`lang/${l}.json links to ${k}, which is not a page`));
const P = (s, l, o) => `<p>${rich(s, l, o)}</p>`;
const UL = (a, l) => `<ul>${a.map(x => `<li>${rich(x, l)}</li>`).join('')}</ul>`;
const DL = a => `<dl>${a.map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join('')}</dl>`;
const money = (l, [c, n]) => new Intl.NumberFormat(LANGS[l].locale, { style: 'currency', currency: c, currencyDisplay: c === 'INR' ? 'symbol' : 'code', minimumFractionDigits: Number.isInteger(n) ? 0 : 2 }).format(n).replace(/\u00A0/g, ' ');
const count = (l, n) => new Intl.NumberFormat(LANGS[l].locale).format(n);

// ---- pictures
const used = new Set();
const jpgSize = f => { // width and height, so that the page does not jump while loading
  const b = fs.readFileSync(f);
  for (let i = 2; i < b.length - 9;) { if (b[i] !== 0xFF) break; if (b[i + 1] >= 0xC0 && b[i + 1] <= 0xC2) return [b.readUInt16BE(i + 7), b.readUInt16BE(i + 5)]; i += 2 + b.readUInt16BE(i + 2); }
  return stop('cannot read ' + f);
};
const file = (p, f, l) => f.replace('{lang}', [...p.langs, ...p.soon].includes(l) ? l : 'en');
const use = f => { const q = path.join(HERE, 'img', f); if (!fs.existsSync(q)) stop(`img/${f} is missing`); if (fs.statSync(q).size > 200 * 1024) stop(`img/${f} is over 200 KB`); used.add(f); return 'img/' + f; };
const img = (f, alt, sizes, now) => {
  const src = use(f), small = f.replace(/\.jpg$/, '-s.jpg'), [w, h] = jpgSize(path.join(HERE, src));
  const set = fs.existsSync(path.join(HERE, 'img', small)) ? ` srcset="${use(small)} ${jpgSize(path.join(HERE, 'img', small))[0]}w, ${src} ${w}w" sizes="${sizes}"` : '';
  return `<img src="${src}"${set} width="${w}" height="${h}" alt="${esc(alt)}"${now ? '' : ' loading="lazy"'}>`;
};

// ---- parts of a page
const FISH = `<svg class="fish" viewBox="0 0 150 190" aria-hidden="true" focusable="false"><g class="swing"><path class="thread" d="M68 0V86"/><path d="M104 122l38-27c-7 17-7 37 2 57z" fill="#d9541e"/><path d="M116 120l20-15M117 126l20 0M116 131l21 11" stroke="#8f2416" stroke-width="2.5" fill="none"/><path d="M58 88l25-19 9 22z" fill="#e9692a"/><path d="M10 124c14-30 44-43 70-34 17 6 28 20 32 33-7 17-20 31-40 35-26 5-50-10-62-34z" fill="#d8321f"/><path d="M10 124c14-30 44-43 70-34 17 6 28 20 32 33z" fill="#e8492f"/><path d="M48 98q14 25-1 50M62 92q17 32-1 64M77 91q16 32 0 64M91 98q9 25 0 49" stroke="#ffc46b" stroke-width="2.5" fill="none"/><path d="M60 156l18 15 3-17z" fill="#d9541e"/><circle cx="33" cy="117" r="8" fill="#fff"/><circle cx="31" cy="117" r="4" fill="#26130f"/></g></svg>`;
const CSP = "default-src 'none'; img-src 'self'; media-src 'self'; style-src 'self'; font-src 'self'; script-src 'self'; connect-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'; require-trusted-types-for 'script'";
const nameOf = l => shopName(l) || TEXT[l].workingName;

const shell = ({ l, k, title, desc, body, share, noindex, data, root = '', langKey = k, home = false }) => {
  const T = TEXT[l], index = LIVE && !noindex;
  const pic = share || `share-${l}.jpg`, full = `${title} · ${nameOf(l)}`;
  used.add(pic); use(pic);
  const other = codes.map(c => c === l ? `<span aria-current="true">${esc(LANGS[c].name)}</span>` : `<a href="${root}${to(c, langKey)}" lang="${c}" hreflang="${c}" data-lang="${c}">${esc(LANGS[c].name)}</a>`).join('');
  return `<!DOCTYPE html>
<html lang="${l}"${LANGS[l].dir === 'rtl' ? ' dir="rtl"' : ''}><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="${CSP}">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>${esc(full)}</title>
<meta name="description" content="${esc(desc)}">
${MARK}
<meta name="referrer" content="strict-origin-when-cross-origin">
<meta name="color-scheme" content="light dark">
<meta name="robots" content="${index ? 'index,follow,max-image-preview:large' : 'noindex'}">
${SITE && !noindex ? `<link rel="canonical" href="${abs(l, k)}">
${codes.map(c => `<link rel="alternate" hreflang="${c}" href="${abs(c, k)}">`).join('\n')}
<link rel="alternate" hreflang="x-default" href="${k ? abs('en', k) : SITE}">
<meta property="og:url" content="${abs(l, k)}">
<meta property="og:image" content="${SITE}img/${pic}">
<meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">
` : ''}<meta property="og:type" content="website">
<meta property="og:title" content="${esc(title)}">
<meta property="og:description" content="${esc(desc)}">
<meta property="og:site_name" content="${esc(nameOf(l))}">
<meta property="og:locale" content="${LANGS[l].locale.replace('-', '_')}">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="${root}img/icon.svg" type="image/svg+xml">
<link rel="stylesheet" href="${root}style.css">
<script src="${root}site.js" defer></script>
${data ? `<script type="application/ld+json">${JSON.stringify(data).replace(/</g, '\\u003c')}</script>\n` : ''}</head>
<body${home ? ' class="home"' : ''}>
<a class="skip" href="#main">${esc(T.skip)}</a>
<header><div class="in top">
<a class="logo" href="${root}${to(l)}">${esc(nameOf(l))}</a>
<nav aria-label="${esc(T.language)}" class="langs">${other}</nav>
<nav aria-label="${esc(T.menu)}" class="menu"><a href="${root}${to(l)}#books">${esc(T.navBooks)}</a><a href="${root}${to(l)}#how">${esc(T.navHow)}</a><a href="${root}${to(l, 'help')}">${esc(T.navHelp)}</a><a href="${root}${to(l, 'contact')}">${esc(T.navContact)}</a></nav>
</div></header>
${SELLING ? '' : `<p class="notice"><span class="in">${esc(LIVE ? T.closedNotice : T.draftNotice)}</span></p>\n`}<main id="main" tabindex="-1">
${body}
</main>
<footer><div class="in foot">
<div><p class="logo">${esc(nameOf(l))}</p><p>${esc(T.tagline)}</p>${LIVE ? `<p>${esc(T.seller)}: ${esc(S.sellerName)}</p>` : ''}</div>
<nav aria-label="${esc(nameOf(l))}">${MENU.map(m => `<a href="${root}${to(l, m)}">${esc(T.pages[m].title)}</a>`).join('')}</nav>
<p class="plain">${esc(T.footNote)}</p>
</div></footer>
</body></html>
`;
};

// ---- buying
const status = (p, l) => sells(p, l) ? `<p class="price">${money(l, amounts(p, l)[0])}</p>` : `<p class="state ${p.status === 'coming' ? 'later' : ''}">${esc(TEXT[l].status[p.status === 'on_sale' ? 'ready' : p.status])}</p>`;
const buyBox = (p, l) => {
  const T = TEXT[l];
  if (!sells(p, l)) return `<div class="box"><p class="wait">${esc(T.statusLong[p.status === 'on_sale' ? 'ready' : p.status])}</p></div>`;
  const url = payLink(str(p.buy[l])), host = url.hostname, [first, ...rest] = amounts(p, l);
  const fee = Number(S.buyerFee?.[host]?.[first[0]]) || 0;
  return `<div class="box"><p class="price">${money(l, first)}</p>
${rest.map(a => `<p>${esc(fill(T.abroad, { price: money(l, a) }))}</p>`).join('')}
<p>${esc(fee > 0 ? fill(T.feeNote, { host, fee: money(l, [first[0], fee]), total: money(l, [first[0], first[1] + fee]) }) : T.priceNote)}</p>
<p><a class="btn buy" href="${esc(url.href)}" rel="noopener">${esc(fill(T.buy, { price: money(l, first) }))}</a></p>
<p class="small">${esc(fill(T.payNote, { host }))} ${rich(T.buyTerms, l)}</p></div>`;
};
const seller = l => { const c = TEXT[l].contactLabels; return LIVE ? DL([[c.seller, S.sellerName], [c.address, S.sellerAddress]]) : P(TEXT[l].sellerMissing, l); };
const refundText = l => days ? P(TEXT[l].refundShort, l, { days: count(l, days) }) : P(TEXT[l].refundShortNoDays, l);

// ---- home
const home = l => {
  const T = TEXT[l], made = PRODUCTS.filter(p => p.status !== 'coming'), later = PRODUCTS.filter(p => p.status === 'coming');
  const row = p => { const t = T.product[p.id], link = to(l, p.id);
    return `<article class="book"><a class="cov" href="${link}" tabindex="-1" aria-hidden="true">${img(file(p, p.cover, l), '', '(max-width:700px) 44vw, 260px')}</a>
<div class="say"><h3><a href="${link}">${esc(t.name)}</a></h3><p class="facts"><b>${esc(t.kind)}</b> ${esc(t.facts)}</p><p>${esc(t.short)}</p>${status(p, l)}<p><a class="btn" href="${link}" aria-label="${esc(T.lookInside + ': ' + t.name)}">${esc(T.lookInside)}</a></p></div>
<div class="peek">${p.shots.slice(0, 2).map((s, i) => img(file(p, s, l), fill(T.sample, { name: t.name, n: count(l, i + 1) }), '(max-width:700px) 44vw, 190px')).join('')}</div></article>`; };
  return shell({ l, k: '', title: T.homeTitle, desc: T.homeDesc, home: true, body: `<section class="hero"><div class="in"><div class="words"><h1>${esc(T.h1)}</h1><p class="lead">${esc(T.lead)}</p><p><a class="btn" href="#books">${esc(T.heroLink)}</a></p></div>
<div class="shelf">${FISH}${made.slice(0, 2).map(p => `<a href="${to(l, p.id)}">${img(file(p, p.cover, l), T.product[p.id].name, '(max-width:800px) 42vw, 270px', true)}</a>`).join('')}</div></div></section>
<section class="band" id="books"><div class="in"><h2>${esc(T.booksTitle)}</h2>${made.map(row).join('')}</div></section>
<section class="band tint" id="how"><div class="in"><h2>${esc(T.howTitle)}</h2><ol class="steps">${T.steps.map(s => `<li><h3>${esc(s[0])}</h3><p>${esc(s[1])}</p></li>`).join('')}</ol></div></section>
<section class="band" id="ways"><div class="in"><h2>${esc(T.waysTitle)}</h2><ul class="ways">${T.ways.map(w => `<li><h3>${esc(w[0])}</h3><p>${esc(w[1])}</p></li>`).join('')}</ul></div></section>
<section class="band tint" id="questions"><div class="in two"><h2>${esc(T.faqTitle)}</h2><div>${T.faq.map(q => `<details><summary>${esc(q[0])}</summary>${P(q[1], l)}</details>`).join('')}</div></div></section>
${later.length ? `<section class="band later-band" id="later"><div class="in"><h2>${esc(T.laterTitle)}</h2><p>${esc(T.laterText)}</p><ul class="later-list">${later.map(p => `<li>${img(file(p, p.cover, l), '', '120px')}<div><h3><a href="${to(l, p.id)}">${esc(T.product[p.id].name)}</a></h3><p>${esc(T.product[p.id].short)}</p></div></li>`).join('')}</ul></div></section>` : ''}` });
};

// ---- one product
const product = (p, l) => {
  const T = TEXT[l], t = T.product[p.id], coming = p.status === 'coming', sell = sells(p, l);
  const cover = file(p, p.cover, l), sum = str(p.checksum?.[l]).toLowerCase();
  const sec = (h, b, c = '') => `<section${c ? ` class="${c}"` : ''}><h2>${esc(h)}</h2>${b}</section>`;
  const more = codes.filter(c => c !== l && p.langs.includes(c));
  const offers = sell && amounts(p, l).map(([c, n]) => ({ '@type': 'Offer', url: abs(l, p.id), price: String(n), priceCurrency: c, availability: 'https://schema.org/InStock', seller: { '@type': 'Organization', name: nameOf(l) } }));
  const shareName = `share-${p.id}-${l}.jpg`;
  return shell({ l, k: p.id, title: t.name, desc: `${t.short} ${t.facts}.`, share: fs.existsSync(path.join(HERE, 'img', shareName)) ? shareName : '',
    data: sell && { '@context': 'https://schema.org', '@type': 'Product', name: t.name, description: t.long, category: t.kind, sku: `${p.id}-${l}`, image: [SITE + 'img/' + cover, ...p.shots.map(s => SITE + 'img/' + file(p, s, l))], offers },
    body: `<div class="in prod"><p class="back"><a href="${to(l)}#${coming ? 'later' : 'books'}">← ${esc(T.allBooks)}</a></p>
<div class="first"><div class="pic">${img(cover, fill(coming ? T.picture : T.cover, { name: t.name }), '(max-width:800px) 70vw, 420px', true)}</div>
<div class="intro"><h1>${esc(t.name)}</h1><p class="facts"><b>${esc(t.kind)}</b> ${esc(t.facts)}</p><p class="lead">${esc(t.long)}</p>${buyBox(p, l)}
${more.length ? `<p class="also">${esc(T.otherLangs)}: ${more.map(c => `<a href="${to(c, p.id)}" lang="${c}" hreflang="${c}" data-lang="${c}">${esc(TEXT[c].product[p.id].name)}</a>`).join(', ')}</p>` : ''}</div></div>
${p.shots.length || p.video ? `<section class="samples"><h2>${esc(T.samplesTitle)}</h2><p>${esc(T.samplesNote)}</p><div class="shots">${p.video ? `<video controls playsinline preload="none" poster="img/${cover}" src="${use(file(p, p.video, l))}" aria-label="${esc(t.name)}"></video>` : ''}${p.shots.map((s, i) => `<a href="img/${file(p, s, l)}" data-big>${img(file(p, s, l), fill(T.sample, { name: t.name, n: count(l, i + 1) }), '(max-width:700px) 78vw, 420px')}</a>`).join('')}</div></section>
<dialog id="big" aria-label="${esc(T.samplesTitle)}"><button type="button">${esc(T.close)}</button><div><img alt=""></div></dialog>` : ''}
<div class="facts-grid">
${sec(coming ? T.insideComing : T.inside, UL(t.list, l))}
${t.files && !coming ? sec(T.files, DL(t.files) + P(T.zipNote, l) + (sell && /^[0-9a-f]{64}$/.test(sum) ? `<details class="sum"><summary>${esc(T.checksum)}</summary><code>${sum}</code></details>` : '')) : ''}
${sec(coming ? T.knowComing : T.know, UL(t.know, l))}
${sec(T.who, P(t.who, l))}
${coming ? '' : sec(T.arrives, P(T.arrivesText, l)) + sec(T.refund, refundText(l))
      + sec(T.licence, `<h3>${esc(T.may)}</h3>${UL(t.may, l)}<h3>${esc(T.mayNot)}</h3>${UL(t.mayNot, l)}${t.extra ? P(t.extra, l) : ''}`)}
${sec(T.ai, P(t.ai, l))}
${coming ? '' : sec(T.seller, seller(l))}
</div></div>` });
};

// ---- help, rules, contact
const page = (k, l) => {
  const T = TEXT[l], g = T.pages[k], c = T.contactLabels;
  const contact = () => LIVE ? `<dl class="reach"><div><dt>${esc(c.email)}</dt><dd><a href="mailto:${esc(S.email)}">${esc(S.email)}</a></dd></div>${str(S.phone) ? `<div><dt>${esc(c.phone)}</dt><dd><a href="tel:${esc(S.phone.replace(/[^+\d]/g, ''))}">${esc(S.phone)}</a></dd></div>` : ''}<div><dt>${esc(c.seller)}</dt><dd>${esc(S.sellerName)}</dd></div><div><dt>${esc(c.address)}</dt><dd>${esc(S.sellerAddress)}</dd></div>${str(S.grievanceName) ? `<div><dt>${esc(c.grievance)}</dt><dd>${esc(S.grievanceName)}${str(S.grievanceContact) ? ', ' + esc(S.grievanceContact) : ''}</dd></div>` : ''}</dl>` : `<p class="box">${esc(T.contactMissing)}</p>`;
  const part = s => `<section><h2>${esc(s.h)}</h2>${s.seller ? seller(l) : ''}${s.days ? P(days ? s.days[0] : s.days[1], l, { days: count(l, days) }) : ''}${s.ol ? `<ol>${s.ol.map(x => `<li>${rich(x, l)}</li>`).join('')}</ol>` : ''}${s.ul ? UL(s.ul, l) : ''}${s.table ? DL(s.table) : ''}${(s.p || []).map(x => P(x, l)).join('')}</section>`;
  return shell({ l, k, title: g.title, desc: g.desc, noindex: !!g.hidden, body: `<div class="in text"><h1>${esc(g.title)}</h1>
${g.draft && !LIVE ? `<p class="box">${esc(T.draftPage)}</p>` : ''}${(g.intro || []).map(x => P(x, l)).join('')}${g.contact ? contact() : ''}
${g.licences ? PRODUCTS.filter(p => p.status !== 'coming').map(p => { const t = T.product[p.id]; return `<section id="${p.id}"><h2>${esc(t.name)}</h2><h3>${esc(T.may)}</h3>${UL(t.may, l)}<h3>${esc(T.mayNot)}</h3>${UL(t.mayNot, l)}${t.extra ? P(t.extra, l) : ''}</section>`; }).join('') : ''}
${g.sections.map(part).join('\n')}
${g.draft ? `<p class="small">${esc(fill(T.updated, { date: new Intl.DateTimeFormat(LANGS[l].locale, { dateStyle: 'long', timeZone: 'UTC' }).format(new Date(CHANGED)) }))}</p>` : ''}</div>` });
};

// ---- the first page asks for the language; site.js goes on by itself when it knows it
const front = () => shell({ l: 'en', k: '', title: TEXT.en.homeTitle, desc: TEXT.en.homeDesc, body: '' })
  .replace(/<body[\s\S]*<\/body>/, () => `<body class="pick"><main>${FISH}<div>${codes.map(c => `<a href="${to(c)}" lang="${c}" hreflang="${c}" data-lang="${c}"><b>${esc(LANGS[c].name)}</b><span>${esc(TEXT[c].homeTitle)}</span></a>`).join('')}</div></main></body>`)
  .replace(`<link rel="canonical" href="${abs('en')}">`, `<link rel="canonical" href="${SITE}">`);
const lost = () => { const root = OUT && SITE ? new URL(SITE).pathname : '';
  return shell({ l: 'en', k: '', root, title: TEXT.en.notFound.title, desc: TEXT.en.notFound.text, noindex: true, body: '' })
    .replace(/<body[\s\S]*<\/body>/, () => `<body class="pick"><main>${FISH}<div>${codes.map(c => `<a href="${root}${to(c)}" lang="${c}"><b>${esc(TEXT[c].notFound.title)}</b><span>${esc(TEXT[c].notFound.text)}</span><u>${esc(TEXT[c].notFound.link)}</u></a>`).join('')}</div></main></body>`); };

// ---- make everything first, write afterwards
const files = { 'index.html': front(), '404.html': lost() };
const keys = ['', ...PRODUCTS.map(p => p.id), ...pageKeys];
for (const l of codes) for (const k of keys) files[(k ? `${l}-${k}` : l) + '.html'] = !k ? home(l) : pageKeys.includes(k) ? page(k, l) : product(PRODUCTS.find(p => p.id === k), l);
const open = keys.filter(k => !TEXT.en.pages[k]?.hidden);
files['robots.txt'] = 'User-agent: *\nAllow: /\n' + (LIVE ? `\nSitemap: ${SITE}sitemap.xml\n` : '');
if (LIVE) files['sitemap.xml'] = `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">\n${open.flatMap(k => codes.map(l => `<url><loc>${esc(abs(l, k))}</loc>${codes.map(c => `<xhtml:link rel="alternate" hreflang="${c}" href="${esc(abs(c, k))}"/>`).join('')}</url>`)).join('\n')}\n</urlset>\n`;
// Read by Cloudflare Pages and Netlify. frame-ancestors works only here, not inside a page.
files['_headers'] = `/*
  Content-Security-Policy: ${CSP}; frame-ancestors 'none'
  X-Content-Type-Options: nosniff
  X-Frame-Options: DENY
  Referrer-Policy: strict-origin-when-cross-origin
  Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=(), usb=()
  Cross-Origin-Opener-Policy: same-origin
  Strict-Transport-Security: max-age=31536000
/fonts/*
  Cache-Control: public, max-age=31536000, immutable
/img/*
  Cache-Control: public, max-age=86400
`;

const dir = OUT || HERE;
if (OUT) {
  fs.rmSync(OUT, { recursive: true, force: true });
  for (const d of ['img', 'fonts']) fs.mkdirSync(path.join(OUT, d), { recursive: true });
  for (const f of [...used, 'icon.svg']) fs.copyFileSync(path.join(HERE, 'img', f), path.join(OUT, 'img', f));
  for (const f of fs.readdirSync(path.join(HERE, 'fonts'))) if (/\.(woff2|txt)$/.test(f)) fs.copyFileSync(path.join(HERE, 'fonts', f), path.join(OUT, 'fonts', f));
  for (const f of ['style.css', 'site.js']) fs.copyFileSync(path.join(HERE, f), path.join(OUT, f));
} else {
  for (const f of fs.readdirSync(HERE)) if (/\.html$/.test(f) && !files[f] && fs.readFileSync(path.join(HERE, f), 'utf8').includes(MARK)) fs.rmSync(path.join(HERE, f));
}
for (const [f, t] of Object.entries(files)) fs.writeFileSync(path.join(dir, f), t);

// ---- say what happened
console.log(`${Object.keys(files).length} files written to ${OUT || 'shop/ (preview)'}`);
console.log(COMPLETE ? 'Settings: complete' : OUT ? 'Settings still missing: ' + missing.join(', ') : 'Preview: no seller details, no buy buttons');
let wrong = 0;
for (const p of PRODUCTS) for (const l of p.langs) {
  const why = blocked(p, l);
  if (p.status === 'on_sale' && why.length) wrong++;
  console.log(`${p.id} ${l}: ${why.length ? 'not for sale (' + why.join('; ') + ')' : 'ON SALE, ' + amounts(p, l).map(a => a.join(' ')).join(', ')}`);
}
if (wrong && process.argv.includes('--strict')) { console.error(`${wrong} editions are marked on_sale but cannot be bought`); process.exit(3); }
