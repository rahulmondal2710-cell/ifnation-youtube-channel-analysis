/**
 * Pay page and order book. Runs in the owner's own Google account (Google Apps Script). Setup: SETUP_BN.md. Tests: node test_pay.js
 *
 * The buyer pays by UPI straight into the owner's bank. This tool never holds or passes on money and cannot see the bank:
 * only the owner's press "Money has come" makes an order paid.
 *
 * A visitor of the public page can call EVERY function here whose name does not end in _ . So each of them is either made for strangers (pay...),
 * harmless (doGet, tick), or begins with owner_(). test_pay.js goes through all of them.
 *
 * Nothing is stored when somebody only looks or starts an order: the order number carries our seal. It is stored when a UPI reference is sent.
 * Money is counted in whole paise. One project and one lock, because a lock does not reach over two projects.
 */

const API = 'https://www.googleapis.com';
const MIN = 60 * 1000, HOUR = 60 * MIN, DAY = 24 * HOUR;
const PIECE = 3 * 1024 * 1024;      // a file goes to the buyer in pieces of this size
const UP = 4 * 1024 * 1024;         // and comes from the owner in these; Drive wants multiples of 256 KB
const MAX_FILE = 60 * 1024 * 1024;  // a phone must hold the whole file in memory
const MAX_WAIT = 300;               // unchecked orders at one time
const MAX_FULL = 350000;            // no new orders above this many letters; the store holds 500 KB, and paid orders must always find room
const MAX_TRIES = 5;                // reference numbers for one order
const MAX_SENDS = 10;               // and corrections of any kind
const KEEP = 50;                    // mails of the day that are kept for buyers whose money has come
const MAX_LOADS = 20;               // downloads of one order
const LOW = 10;                     // the owner is warned when a list has fewer codes than this
const SHOW_QR = DAY;                // how long a price holds
const CLAIM = 7 * DAY;              // how long a payment can still be reported
const LANGS = ['en', 'hi', 'bn'];

// ---- what the owner starts by hand

/** Press "Run" on this once. Running it again does no harm. */
function start() {
  owner_();
  if (!props_().getProperty('key')) props_().setProperty('key', random_() + random_());
  if (!get_('s')) put_('s', {days: 7, hours: 24, refund: 7});
  if (!get_('mode')) put_('mode', 'closed');
  if (!ScriptApp.getProjectTriggers().some(t => t.getHandlerFunction() === 'tick')) ScriptApp.newTrigger('tick').timeBased().everyHours(1).create();
  console.log('READY. Now: Deploy > New deployment > Web app.');
}

/** Closes the shop and stops the clock. Orders stay, and buyers can still open what they paid for. */
function stopEverything() {
  owner_();
  put_('mode', 'closed');
  ScriptApp.getProjectTriggers().forEach(t => ScriptApp.deleteTrigger(t));
  console.log('STOPPED.');
}

/** Brings back what is missing, from the newest copy in Drive. What is there stays. */
function restoreBackup() {
  owner_();
  const b = get_('backup');
  const id = b && b.id || (ask_(API + '/drive/v3/files?orderBy=modifiedTime%20desc&q=' + encodeURIComponent("name contains 'pay-backup-' and trashed = false") + '&fields=files(id)').files[0] || {}).id;
  if (!id) throw new Error('No copy found.');
  const a = call_('get', API + '/drive/v3/files/' + id + '?alt=media');
  if (a.s !== 200) throw new Error('The copy cannot be read.');
  console.log('Brought back: ' + locked_(() => take_(a.r.getContentText('UTF-8'))));
}

/** In a store without products and orders (new, or emptied) the copy also replaces the settings and the seal that start() made, or old links would stay dead. The shop then stays closed, and live needs a new Rs 1 trial, because the address for the money came out of a file. */
function take_(text) {
  const was = JSON.parse(text), have = props_().getProperties(), empty = !Object.keys(have).some(k => /^[op]:/.test(k));
  const keys = Object.keys(was).filter(k => /^(?:[opkub]:[\w:-]{1,120}|s|key)$/.test(k) && typeof was[k] === 'string');
  if (!keys.length || keys.some(k => !JSON.parse(k === 'key' ? '1' : was[k]))) throw new Error('This is not our copy.');
  let n = 0;
  for (const k of keys) {
    if (k in have && !(empty && /^(?:s|key)$/.test(k))) continue;
    props_().setProperty(k, was[k]);
    n++;
  }
  if (empty) {
    const s = get_('s') || {};
    delete s.url;  // in a new project the address is a new one; ownState fills it in
    put_('s', s);
    put_('mode', 'closed');
  }
  return n;
}

/** Every hour, by Google's clock. A stranger could start it too; then it does nothing, because it ran less than 50 minutes ago. */
function tick() {
  locked_(() => {
    if (now_() - (get_('ticked') || 0) < 50 * MIN) return;
    put_('ticked', now_());
    const all = props_().getProperties(), orders = orders_(all);
    for (const o of orders) if (o.m && o.tp && now_() - o.tp > 30 * DAY) { delete o.m; save_(o); }
    for (const o of orders.filter(o => o.m === 'paid').concat(orders.filter(o => o.m && o.m !== 'paid'))) post_(o);
    for (const o of orders) {  // what nobody paid does not stay
      const age = now_() - o.tc;
      if (o.st === 'wait' && age > 14 * DAY) { o.st = 'none'; save_(o); }
      if (o.st === 'none' && age > (o.z ? 3 : 30) * DAY) props_().deleteProperty('o:' + o.id);
    }
    for (const p of products_(all)) if (p.k === 'code' && p.on) low_(p);
    notice_(0);
    books_(orders, all);
    backup_();
  });
}

// ---- the pages

function doGet(e) {
  const q = e && e.parameter || {};
  const mine = isOwner_() && !['pay', 'o', 'p', 'shop', 'try'].some(k => k in q);
  return HtmlService.createHtmlOutput(mine ? OWNER_PAGE : PAY_PAGE).setTitle(mine ? 'Orders' : 'Pay').addMetaTag('viewport', 'width=device-width, initial-scale=1');
}

function isOwner_() {
  const me = Session.getEffectiveUser().getEmail();
  return !!me && Session.getActiveUser().getEmail() === me;  // empty for a stranger
}
function owner_() {
  if (!isOwner_()) throw new Error('Only for the owner.');
}

// ---- for everybody. Each answer is an object; {bad: word} when refused. The page knows the words.

function payInfo(key) {
  return safe_(() => {
    const s = get_('s') || {}, open = open_(key);
    const list = open ? products_(props_().getProperties()).filter(p => p.on).map(p => ({id: p.id, t: p.t, d: p.d, a: open === 'trial' ? 100 : p.a, k: p.k, left: p.k === 'code' ? p.free > 0 : true})) : [];
    return {open, base: s.url || '', paused: !!get_('pause'), list, seller: open ? {shop: s.shop, legal: s.legal, address: s.address, email: s.email, phone: s.phone, care: s.care} : {shop: s.shop}, hours: s.hours, days: s.days, refund: s.refund};
  });
}

/** kind p: a product of our own list, the price is ours. kind s: an order of the Shopify store; the amount is the buyer's word, and the owner types the real one before the press. */
function payStart(kind, what, total, key) {
  return safe_(() => {
    const open = open_(key);
    if (!open) throw new Fault('closed');
    if (get_('pause')) throw new Fault('paused');
    let a;
    what = text_(what, 40);
    if (kind === 'p') {
      const p = product_(what);
      if (!p || !p.on) throw new Fault('no_product');
      if (p.k === 'code' && free_(p.id, props_().getProperties()) < 1) throw new Fault('sold_out');
      a = open === 'trial' ? 100 : p.a;
      if (open === 'trial') kind = 't';
    } else if (kind === 's') {
      what = digits_(what).replace(/^#/, '').trim();
      if (!/^\d{1,10}$/.test(what)) throw new Fault('order_no');
      a = paise_(total);
      if (!a || a > 10000000) throw new Fault('amount');
    } else throw new Fault('no_product');
    return look_({id: id_(), k: kind, w: what, a, t: Math.floor(now_() / 1000)}, null);
  });
}

/** The state of one order, for whoever holds its sealed address. */
function payLook(token) {
  return safe_(() => {
    const o = open_seal_(token);
    return look_(o, get_('o:' + o.id));
  });
}

/** "I have paid": stores the order, or a corrected number, address, name or CV language. The last word of the buyer counts until the owner has pressed. */
function payClaim(token, ref, contact, name, lang, cv) {
  return safe_(() => {
    const t = open_seal_(token), r = ref_(ref);
    if (!r) throw new Fault('ref');
    const c = contact_(contact), p = t.k === 's' ? null : product_(t.w);
    if (p && p.ask && !LANGS.includes(cv)) throw new Fault('cvlang');
    return locked_(() => {
      const all = props_().getProperties(), orders = orders_(all), was = read_(all['o:' + t.id]), waits = !!was && was.st === 'wait', n = name_(name) || was && was.n || '';
      if (was && (was.st === 'paid' || was.st === 'back')) return look_(t, was);
      const o = Object.assign({}, t, {c, n, r, l: LANGS.includes(lang) ? lang : 'en', st: 'wait', tc: waits && was.r === r ? was.tc : now_()});
      if (p && p.ask) o.cl = cv;
      if (waits && was.r === r && was.c === c && was.n === n && was.cl === o.cl) return look_(t, was);  // pressed twice
      if (!was && now_() - t.t * 1000 > CLAIM) throw new Fault('too_old');
      if (!was && t.k === 't' && get_('mode') !== 'trial') throw new Fault('closed');  // no Rs 1 orders once the shop is open
      if (was) {
        const rs = [...new Set((was.rs || []).concat(was.r))].filter(x => x !== r), co = [...new Set((was.co || []).concat(was.c))].filter(x => x !== c).slice(-3);
        if (rs.length >= MAX_TRIES || (was.q || 1) >= MAX_SENDS) throw new Fault('tries');
        Object.assign(o, {q: (was.q || 1) + 1, nf: was.nf}, rs.length ? {rs} : {}, co.length ? {co} : {});
      }
      const wait = orders.filter(x => x.st === 'wait');
      if (!rate_() || !waits && wait.length >= MAX_WAIT || size_(all) > MAX_FULL) {
        notice_(0, true);
        throw new Fault('full');
      }
      if (used_(r, orders, all)) throw new Fault('used');
      if ((!waits || was.c !== c) && wait.filter(x => x.c === c).length >= 5) throw new Fault('wait_first');
      save_(o);
      notice_(waits && was.r === r ? 0 : 1);
      return look_(t, o);
    });
  });
}

/** One piece of the file. Every piece is asked for afresh: after a refund or the last day it stops at once. */
function payPiece(token, n) {
  return safe_(() => {
    const t = open_seal_(token), o = get_('o:' + t.id);
    if (!o || o.st !== 'paid') throw new Fault('not_paid');
    if (now_() > o.u) throw new Fault('ended');
    const p = product_(given_(o));
    if (!p || p.k !== 'file' || !p.f) throw new Fault('no_file');
    if (!Number.isInteger(n) || n < 0 || n * PIECE >= p.f.size) throw new Fault('no_file');
    if (n === 0) {
      locked_(() => {
        const now = get_('o:' + o.id);
        if (!now || now.st !== 'paid') throw new Fault('not_paid');
        if ((now.d || 0) >= MAX_LOADS) throw new Fault('loads');
        now.d = (now.d || 0) + 1;
        save_(now);
      });
    } else if (!o.d) throw new Fault('no_file');
    const end = Math.min(p.f.size, (n + 1) * PIECE) - 1;
    const a = call_('get', API + '/drive/v3/files/' + p.f.id + '?alt=media', {headers: {Range: 'bytes=' + n * PIECE + '-' + end}});
    if (a.s !== 206 && !(a.s === 200 && n === 0 && end === p.f.size - 1)) throw new Fault('later');
    const b = a.r.getBlob().getBytes();
    if (b.length !== end - n * PIECE + 1) throw new Fault('later');
    return {d: Utilities.base64Encode(b), more: end < p.f.size - 1, size: p.f.size, name: p.f.name, type: p.f.type};
  });
}

/** What the order page may know. Nothing about other orders, no file address, and the goods only when paid. */
function look_(t, o) {
  const s = get_('s') || {}, own = t.k !== 's', out = {token: seal_(t), id: t.id, kind: t.k, what: own ? '' : t.w, a: t.a, t: t.t * 1000, st: o ? o.st : 'new', hours: s.hours, contact: {email: s.email, phone: s.phone}};
  const p = product_(own ? t.w : o && o.g || '');
  if (p) Object.assign(out, {title: p.t, ask: !!p.ask});
  if (!o || o.st === 'none') {
    out.old = now_() - t.t * 1000 > SHOW_QR;
    if (!out.old && s.vpa) Object.assign(out, {upi: upi_(s, t), vpa: s.vpa, pn: s.pn});
  }
  if (o) Object.assign(out, {r: o.r, c: o.c, cl: o.cl});
  if (o && o.st === 'paid') {
    out.until = o.u;
    out.ended = now_() > o.u;
    if (p && !out.ended) {
      if (o.x) Object.assign(out, {code: o.x, url: link_(p, o)});
      else if (p.f) out.file = {name: p.f.name, size: p.f.size};
    }
  }
  return out;
}

/** Order number in tr and tn, so that the owner can find it beside the payment. */
function upi_(s, t) {
  const e = encodeURIComponent, q = ['pa=' + s.vpa, 'pn=' + e(s.pn)];
  if (s.mc) q.push('mc=' + s.mc);
  q.push('tr=' + t.id, 'tn=' + e('Order ' + t.id), 'am=' + rupees_(t.a), 'cu=INR');
  return 'upi://pay?' + q.join('&');
}

// ---- only the owner

function ownState() {
  owner_();
  const s = get_('s') || {};
  if (!s.url) {
    try {
      const u = ScriptApp.getService().getUrl();
      if (/^https:\/\/script\.google\.com\/macros\/s\/[\w-]+\/exec$/.test(u)) { s.url = u; put_('s', s); }
    } catch (e) { /* the owner types it */ }
  }
  const all = props_().getProperties(), orders = orders_(all), count = {}, tail = r => '…' + r.slice(-4);
  for (const o of orders) for (const r of new Set([o.r].concat(o.rs || []))) count[r] = (count[r] || 0) + 1;
  const shown = orders.filter(o => o.st === 'wait').concat(orders.filter(o => o.st !== 'wait').sort((a, b) => (b.tp || b.tc) - (a.tp || a.tc)).slice(0, 60));
  return {
    s, mode: get_('mode'), pause: !!get_('pause'), tried: !!get_('tried'), missing: missing_(s), now: now_(), mails: MailApp.getRemainingDailyQuota(),
    full: size_(all), most: MAX_FULL, low: LOW, keep: KEEP,
    products: products_(all), trial: s.url && all.key ? s.url + '?try=' + trial_() : '',
    // Until the press the owner sees only the last four digits, so that the number has to come from the bank and cannot be copied from here.
    orders: shown.map(o => { const done = o.st === 'paid' || o.st === 'back', see = r => done ? r : tail(r); return {id: o.id, k: o.k, w: o.w, a: o.a, tc: o.tc, tp: o.tp, st: o.st, r: see(o.r), rs: (o.rs || []).map(see), c: o.c, co: o.co, n: o.n, g: o.g, m: o.m, d: o.d, u: o.u, cl: o.cl, twice: [o.r].concat(o.rs || []).some(r => count[r] > 1), code: !!o.x, link: s.url ? s.url + '?o=' + seal_(o) : ''}; }),
    sums: sums_(orders), books: Object.keys(all).filter(k => k.startsWith('b:')).sort().reverse().map(k => ({m: k.slice(2), id: read_(all[k]).id}))
  };
}

/** "Money has come". bank is the 12-digit number that the owner reads in the bank app. It must be the one this order holds now: a buyer who swapped the number in between gets nothing. The order, its code and the last day are written in ONE step: a run that is lost before it changes nothing, one lost after it has given exactly one code. */
function ownConfirm(id, bank, total, give, cv) {
  owner_();
  return safe_(() => locked_(() => {
    const all = props_().getProperties(), orders = orders_(all), o = orders.find(x => x.id === id);
    if (!o) throw new Fault('no_order');
    if (o.st === 'paid') return {ok: 1, again: true};
    if (o.st === 'back') throw new Fault('was_back');
    if (!ref_(bank)) throw new Fault('bank');
    if (ref_(bank) !== o.r) throw new Fault('bank_differs');
    if (used_(o.r, orders, all)) throw new Fault('used');
    if (o.k === 's') {
      if (paise_(total) !== o.a) throw new Fault('differs');
      if (orders.some(x => x.k === 's' && x.w === o.w && (x.st === 'paid' || x.st === 'back'))) throw new Fault('shop_twice');
      if (give) o.g = text_(give, 40);
    }
    const pid = given_(o), p = pid ? read_(all['p:' + pid]) : null, s = get_('s') || {};
    if (pid && !p) throw new Fault('no_product');
    if (p && p.ask && !o.cl) {  // a Shopify order brings no language
      if (!LANGS.includes(cv)) throw new Fault('cvlang');
      o.cl = cv;
    }
    let slot;
    if (p && p.k === 'code') {  // only from the list of the product that was paid
      slot = slots_(pid, all)[0];
      if (!slot) throw new Fault('no_codes');
      o.x = read_(all[slot]);
    } else if (p && !p.f) throw new Fault('no_file');
    Object.assign(o, {st: 'paid', tp: now_(), u: now_() + (s.days || 7) * DAY, m: 'paid'});
    save_(o);  // <- the one step
    if (slot) props_().deleteProperty(slot);
    if (o.k === 't' || o.a === 100 && get_('mode') === 'trial') put_('tried', now_());
    post_(o);
    if (slot) low_(Object.assign(p, {free: free_(pid, props_().getProperties())}));
    return {ok: 1};
  }));
}

function ownMissing(id) {
  owner_();
  return safe_(() => locked_(() => {
    const o = get_('o:' + id);
    if (!o) throw new Fault('no_order');
    if (o.st !== 'wait') return {ok: 1, again: true};
    const told = o.nf;
    Object.assign(o, {st: 'none', nf: 1});
    if (!told) o.m = 'none';  // one such mail for an order, so that nobody can use us to fill a stranger's mailbox
    save_(o);
    if (!told) post_(o);
    return {ok: 1};
  }));
}

/** After a flood: everything that has waited longer than so many hours becomes "not found", 0 = all, without a mail. A true buyer among them can send the number again. The newest 300 that were cleared before stay, so that their buyers still see "do not pay again"; older ones make room. */
function ownClear(hours) {
  owner_();
  return safe_(() => locked_(() => {
    if (!Number.isInteger(hours) || hours < 0) throw new Fault('number');
    const to = {}, orders = orders_(props_().getProperties());
    for (const o of orders.filter(o => o.st === 'none' && o.z).reverse().slice(300)) props_().deleteProperty('o:' + o.id);
    for (const o of orders) if (o.st === 'wait' && now_() - o.tc >= hours * HOUR) to['o:' + o.id] = JSON.stringify(Object.assign(o, {st: 'none', z: 1}));
    props_().setProperties(to);
    props_().deleteProperty('rate');
    return {ok: 1, n: Object.keys(to).length};
  }));
}

/** A buyer asked for it: mail, phone and name go, from the copies in Drive too. Of a paid order the amount and the UPI number stay, for the accounts; an unpaid one goes whole. */
function ownForget(id) {
  owner_();
  return safe_(() => locked_(() => {
    const o = get_('o:' + id);
    if (!o) throw new Fault('no_order');
    if (o.st === 'paid' || o.st === 'back') {
      for (const k of ['co', 'm']) delete o[k];
      save_(Object.assign(o, {c: '', n: ''}));
    } else props_().deleteProperty('o:' + o.id);
    return {ok: 1, copies: backup_(true)};
  }));
}

/** The text of a copy, when a new project cannot see the files of the old one. */
function ownRestore(text) {
  owner_();
  return safe_(() => locked_(() => {
    let n = 0;
    try {
      n = take_(String(text));
    } catch (e) {
      throw new Fault('copy');
    }
    return {ok: 1, n};
  }));
}

/** The owner has sent the money back in the bank app. From now on the order page gives nothing. */
function ownRefund(id) {
  owner_();
  return safe_(() => locked_(() => {
    const o = get_('o:' + id);
    if (!o) throw new Fault('no_order');
    if (o.st === 'back') return {ok: 1, again: true};
    if (o.st !== 'paid') throw new Fault('not_paid');
    Object.assign(o, {st: 'back', tb: now_(), m: 'back'});
    save_(o);
    post_(o);
    return {ok: 1, code: !!o.x};
  }));
}

function ownExtend(id) {
  owner_();
  return safe_(() => locked_(() => {
    const o = get_('o:' + id), s = get_('s') || {};
    if (!o || o.st !== 'paid') throw new Fault('not_paid');
    Object.assign(o, {u: now_() + (s.days || 7) * DAY, d: 0, m: 'paid'});
    save_(o);
    post_(o);
    return {ok: 1};
  }));
}

function ownSettings(x) {
  owner_();
  return safe_(() => locked_(() => {
    x = x || {};
    const was = get_('s') || {}, s = {url: was.url};
    let pa = text_(x.vpa, 500), pn = text_(x.pn, 60), mc = was.mc && pa === was.vpa ? was.mc : '';
    if (/^upi:\/\/pay\?/i.test(pa)) {  // the writing inside the owner's own QR
      const q = {};
      pa.slice(pa.indexOf('?') + 1).split('&').forEach(y => { const i = y.indexOf('='); try { q[y.slice(0, i).toLowerCase()] = decodeURIComponent(y.slice(i + 1).replace(/\+/g, ' ')); } catch (e) { throw new Fault('vpa'); } });
      pa = text_(q.pa, 120);
      pn = pn || text_(q.pn, 60);
      mc = /^\d{4}$/.test(q.mc || '') && q.mc !== '0000' ? q.mc : '';
    }
    if (pa && !/^[A-Za-z0-9._-]{2,100}@[A-Za-z][A-Za-z0-9]{1,60}$/.test(pa)) throw new Fault('vpa');
    Object.assign(s, {vpa: pa, pn, mc});
    for (const k of ['shop', 'legal', 'care']) s[k] = text_(x[k], 80);
    s.address = text_(x.address, 200);
    s.email = text_(x.email, 120);
    if (s.email && !mail_ok_(s.email)) throw new Fault('email');
    s.phone = text_(x.phone, 20);
    if (s.phone && !/^\+?[\d ]{8,18}$/.test(s.phone)) throw new Fault('phone');
    const u = text_(x.url, 300);
    if (u && !/^https:\/\/script\.google\.com\/macros\/s\/[\w-]+\/exec$/.test(u)) throw new Fault('url');
    if (u) s.url = u;
    const n = (v, a, b) => { v = Number(digits_(String(v))); if (!Number.isInteger(v) || v < a || v > b) throw new Fault('number'); return v; };
    Object.assign(s, {days: n(x.days, 1, 60), hours: n(x.hours, 1, 72), refund: n(x.refund, 3, 60)});
    if (s.vpa !== was.vpa) {  // a new place for the money needs a new trial
      props_().deleteProperty('tried');
      if (get_('mode') === 'live') put_('mode', 'closed');
    }
    put_('s', s);
    return {ok: 1, missing: missing_(s)};
  }));
}

/** closed, trial (Rs 1, only with the secret trial address), live. */
function ownMode(m) {
  owner_();
  return safe_(() => {
    if (!['closed', 'trial', 'live'].includes(m)) throw new Fault('number');
    if (m !== 'closed' && missing_(get_('s') || {}).length) throw new Fault('settings');
    if (m === 'live' && !get_('tried')) throw new Fault('trial_first');
    put_('mode', m);
    return {ok: 1};
  });
}
function ownPause(on) {
  owner_();
  on ? put_('pause', now_()) : props_().deleteProperty('pause');
  return {ok: 1};
}

function ownProduct(x) {
  owner_();
  return safe_(() => locked_(() => {
    x = x || {};
    const id = text_(x.id, 40).toLowerCase();
    if (!/^[a-z0-9][a-z0-9-]{0,30}$/.test(id)) throw new Fault('id');
    const was = get_('p:' + id), p = {id, k: was ? was.k : x.k === 'code' ? 'code' : 'file', t: {}, d: {}, a: paise_(x.a), on: !!x.on, u: text_(x.u, 300), ask: !!x.ask};
    if (!p.a || p.a < 100 || p.a > 10000000) throw new Fault('amount');
    for (const l of LANGS) { p.t[l] = text_(x.t && x.t[l], 90); p.d[l] = text_(x.d && x.d[l], 500); }
    if (!p.t.en || !p.d.en) throw new Fault('english');
    if (p.u && !/^https:\/\/[^\s"'<>]+$/.test(p.u)) throw new Fault('url');
    if (was && was.f) p.f = was.f;
    if (was && was.low) p.low = was.low;
    if (p.on && p.k === 'file' && !p.f) throw new Fault('no_file');
    put_('p:' + id, p);
    return {ok: 1};
  }));
}

/** One code on each line. A code that is there already in any list, or was ever sold, is left out. */
function ownCodes(pid, lines) {
  owner_();
  return safe_(() => locked_(() => {
    const p = product_(pid), all = props_().getProperties(), orders = orders_(all);
    if (!p || p.k !== 'code') throw new Fault('no_product');
    const list = String(lines || '').split(/\r?\n/).map(x => x.trim()).filter(Boolean);
    if (list.some(c => !/^[\x21-\x7e]{6,500}$/.test(c))) throw new Fault('codes');
    if (list.some(c => (cv_(c) || {}).step !== CV_STEPS[pid])) throw new Fault('codes_other');
    if (slots_(pid, all).length + list.length > 300) throw new Fault('codes_many');
    const gone = archive_(all), there = new Set(Object.keys(all).filter(k => k.startsWith('k:')).map(k => k.split(':')[2]));
    let n = 0;
    for (const c of new Set(list)) {
      const h = hash_(c).slice(0, 16);
      if (there.has(h) || orders.some(o => o.x === c) || gone.has('c' + h)) continue;
      put_('k:' + pid + ':' + h, c);
      n++;
    }
    if (p.low && free_(pid, props_().getProperties()) >= LOW) { delete p.low; put_('p:' + pid, p); }
    return {ok: 1, n, left: list.length - n};
  }));
}

/** The owner's file goes into a folder that this script made; the script can see no other file of the owner's Drive. */
function ownFileStart(pid, name, size, type) {
  owner_();
  return safe_(() => {
    const p = product_(pid);
    if (!p || p.k !== 'file') throw new Fault('no_product');
    name = text_(name, 120).replace(/[\\/:*?"<>|]/g, '_');
    if (!name || !Number.isInteger(size) || size < 1 || size > MAX_FILE) throw new Fault('file_size');
    type = /^[\w.+-]+\/[\w.+-]+$/.test(type || '') ? type : 'application/octet-stream';
    const a = call_('post', API + '/upload/drive/v3/files?uploadType=resumable&fields=id,size', {json: {name, parents: [folder_()]}, headers: {'X-Upload-Content-Type': type, 'X-Upload-Content-Length': String(size)}});
    if (a.s !== 200 || !String(a.h.location || '').startsWith(API + '/upload/drive/')) throw new Fault('later');
    put_('up', {pid, name, size, type, pos: 0, url: a.h.location});
    return {ok: 1, piece: UP};
  });
}
function ownFilePiece(b64) {
  owner_();
  return safe_(() => {
    const up = get_('up');
    if (!up) throw new Fault('later');
    const b = Utilities.base64Decode(String(b64));
    if (b.length !== Math.min(UP, up.size - up.pos)) throw new Fault('later');
    const a = call_('put', up.url, {blob: Utilities.newBlob(b, 'application/octet-stream'), headers: {'Content-Range': 'bytes ' + up.pos + '-' + (up.pos + b.length - 1) + '/' + up.size}});
    up.pos += b.length;
    if (up.pos < up.size) {
      if (a.s !== 308) throw new Fault('later');
      put_('up', up);
      return {ok: 1, pos: up.pos};
    }
    const f = a.s === 200 || a.s === 201 ? JSON.parse(a.r.getContentText()) : {};
    if (!f.id || f.size && Number(f.size) !== up.size) throw new Fault('later');
    return locked_(() => {
      const p = product_(up.pid);
      p.f = {id: f.id, name: up.name, size: up.size, type: up.type};
      put_('p:' + p.id, p);
      props_().deleteProperty('up');
      return {ok: 1, done: true};
    });
  });
}

function ownBook() {
  owner_();
  return safe_(() => locked_(() => {
    const all = props_().getProperties();
    books_(orders_(all), all);
    return {ok: 1};
  }));
}

// ---- orders, codes, seals

/** A sealed address: what the buyer holds. Nobody can change the price in it or make one for another order number. */
function seal_(o) {
  const body = [o.id, o.k, o.w, o.a, o.t].join('.');
  return body + '.' + sign_(body);
}
function sign_(body) { return hex_(Utilities.computeHmacSha256Signature(body, props_().getProperty('key'))).slice(0, 40); }
function open_seal_(token) {
  const x = typeof token === 'string' && token.length < 200 ? token.split('.') : [];
  if (x.length !== 6 || !props_().getProperty('key')) throw new Fault('no_order');
  const good = sign_(x.slice(0, 5).join('.'));
  let diff = x[5].length ^ good.length;
  for (let i = 0; i < good.length; i++) diff |= good.charCodeAt(i) ^ (x[5].charCodeAt(i) || 0);
  if (diff) throw new Fault('no_order');
  return {id: x[0], k: x[1], w: x[2], a: Number(x[3]), t: Number(x[4])};
}
function id_() {
  const abc = '23456789ABCDEFGHJKMNPQRSTVWXYZ', h = random_();
  let s = '';
  for (let i = 0; i < 9; i++) s += abc[parseInt(h.slice(i * 4, i * 4 + 4), 16) % abc.length];
  return s;
}
function random_() { return hash_(Utilities.getUuid() + Utilities.getUuid() + now_()); }
function trial_() { return sign_('trial').slice(0, 20); }
function open_(key) {
  const m = get_('mode');
  if (m === 'live') return 'live';
  return m === 'trial' && typeof key === 'string' && key === trial_() ? 'trial' : '';
}
function orders_(all) { return Object.keys(all).filter(k => k.startsWith('o:')).map(k => read_(all[k])).sort((a, b) => a.tc - b.tc); }
function save_(o) { put_('o:' + o.id, o); }
function given_(o) { return o.k === 's' ? o.g || '' : o.w; }
function product_(id) { return typeof id === 'string' && /^[a-z0-9-]{1,40}$/.test(id) ? get_('p:' + id) : null; }
function products_(all) { return Object.keys(all).filter(k => k.startsWith('p:')).sort().map(k => read_(all[k])).map(p => Object.assign(p, {free: p.k === 'code' ? free_(p.id, all) : 0})); }

const CV_STEPS = {'cv-normal': 1, 'cv-premium': 2, 'cv-best': 3};
/** What a code of our CV maker says about itself: its step and the last day it can be started (both stand open in it, before the signature). null for any other code. */
function cv_(c) {
  if (!/^CV[1-9A-HJ-NP-Za-km-z]{103}$/.test(c)) return null;
  let n = BigInt(0);
  for (const x of c.slice(2)) n = n * BigInt(58) + BigInt('123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz'.indexOf(x));
  const h = n.toString(16).padStart(150, '0'), at = (i, k) => parseInt(h.slice(i * 2, (i + k) * 2), 16);
  return h.length === 150 && at(0, 1) === 2 ? {step: at(9, 1), last: at(7, 2)} : null;
}
/** A CV code that can no longer be started within ten days is not sold any more. */
function fresh_(c) { const v = cv_(c); return !v || v.last - Math.floor((now_() + 5.5 * HOUR) / DAY) >= 10; }

/** Codes still in the list. One that an order already holds does not count, even if the run that took it was lost before it could strike it out. */
function slots_(pid, all) {
  const taken = new Set(orders_(all).filter(o => o.x).map(o => o.x));
  return Object.keys(all).filter(k => k.startsWith('k:' + pid + ':') && !taken.has(read_(all[k])) && fresh_(read_(all[k]))).sort();
}
/** Waiting orders are not taken off: a dozen false ones would close the sale. Should the last code be paid for twice, the second order waits until the owner has put in new ones. */
function free_(pid, all) { return slots_(pid, all).length; }

/** One warning each time a list runs low; filling it up arms the warning again. */
function low_(p) {
  if (p.free >= LOW || p.low || MailApp.getRemainingDailyQuota() <= KEEP) return;
  try {
    MailApp.sendEmail({to: Session.getEffectiveUser().getEmail(), subject: 'কোড ফুরিয়ে আসছে: ' + p.id, body: p.id + '-এর তালিকায় আর ' + Math.max(0, p.free) + 'টা কোড আছে। শেষ হলে এই জিনিসটা আর কেনা যাবে না। নিজের পাতায় "জিনিস" খুলে নতুন কোড বসান।'});
  } catch (e) {
    return;
  }
  const now = get_('p:' + p.id);
  now.low = 1;
  put_('p:' + p.id, now);
}

/** A number that stood at any time on an order that was paid: it buys nothing more, also in the years that went into the sheets. On unpaid orders it only warns the owner, or a thief could lock out the true payer. */
function used_(r, orders, all) { return orders.some(o => (o.st === 'paid' || o.st === 'back') && (o.r === r || (o.rs || []).includes(r))) || archive_(all).has(r); }
function archive_(all) { return new Set([].concat(...Object.keys(all).filter(k => k.startsWith('u:')).map(k => read_(all[k])))); }

function rate_() {
  const m = Math.floor(now_() / MIN), h = Math.floor(now_() / HOUR), r = get_('rate') || {};
  const x = {m, n: r.m === m ? r.n + 1 : 1, h, k: r.h === h ? r.k + 1 : 1};
  if (x.n > 20 || x.k > 200) return false;
  put_('rate', x);
  return true;
}
function size_(all) { return Object.keys(all).reduce((n, k) => n + k.length + all[k].length, 0); }

// ---- mail. Every mail is plain text with our own subject; what a buyer typed never gets into a header.

/** Sends what the order still owes its buyer. If it cannot, the order keeps m and the clock tries again. */
function post_(o) {
  const done = () => { delete o.m; save_(o); };
  if (!o.c.includes('@')) return done();  // a phone number: the owner sends the address by hand
  const s = get_('s') || {}, l = o.l, M = MAIL[o.m], p = product_(given_(o));
  if (!M || MailApp.getRemainingDailyQuota() < (o.m === 'none' ? KEEP + 1 : 1)) return;
  const lines = [M[l][1].replace('{a}', rupees_(o.a)).replace('{id}', o.id)];
  if (p) lines.push(p.t[l] || p.t.en);
  if (o.m === 'paid' && o.cl) lines.push(MAIL.cv[l] + ' ' + CV_LANG[o.cl]);
  if (o.m === 'paid' && o.x) lines.push(MAIL.code[l] + ' ' + o.x + (p && p.u ? '\n' + link_(p, o) : ''));
  if (o.m === 'paid' && !p) lines.push(MAIL.shop[l]);
  else if (o.m !== 'back' && s.url) lines.push(MAIL.page[l] + (o.m === 'paid' ? ' ' + MAIL.until[l] + ' ' + day_(o.u) : '') + '\n' + s.url + '?o=' + seal_(o));
  lines.push(MAIL.help[l] + ' ' + [s.email, s.phone].filter(Boolean).join(', '), s.shop || '');
  try {
    MailApp.sendEmail({to: o.c, subject: M[l][0] + ' ' + o.id, body: lines.join('\n\n'), name: s.shop || 'Shop'});
  } catch (e) {
    return;
  }
  done();
}

/** To the owner: an order waits. At most one mail in ten minutes and 15 a day, and none of those that are kept for paid orders. full: buyers are being turned away. */
function notice_(more, full) {
  const d = Math.floor(now_() / DAY), x = get_('note') || {}, f = x.f || 0;
  if (full && now_() - f < 2 * HOUR) return;
  const n = {d, k: x.d === d ? x.k : 0, t: x.t || 0, f, open: (x.open || 0) + more};
  if ((full || n.open && now_() - n.t >= 10 * MIN) && n.k < (full ? 20 : 15) && MailApp.getRemainingDailyQuota() > KEEP) {
    const m = full ? ['অর্ডারের ভিড়: ক্রেতারা আটকে যাচ্ছেন', 'একসঙ্গে অনেক অর্ডার এসেছে, ভুয়ো হতে পারে। এখন নতুন ক্রেতা অর্ডার পাঠাতে পারছেন না। নিজের পাতায় আগে যাঁদের টাকা ব্যাংকে এসেছে তাঁদেরটা চাপুন, তারপর "বাকি সব সরিয়ে দিন"।']
      : ['নতুন অর্ডার: টাকা মিলিয়ে দেখুন', 'নতুন অর্ডার: ' + n.open + 'টা। নিজের ব্যাংক বা UPI অ্যাপে টাকা দেখুন, তারপর নিজের অর্ডারের পাতা খুলুন।'];
    try {
      MailApp.sendEmail({to: Session.getEffectiveUser().getEmail(), subject: m[0], body: m[1] + '\n\nএই মেলে কোনো বোতাম বা লিংক নেই। পাতাটা ফোনের হোম স্ক্রিন থেকে খুলুন।'});
      Object.assign(n, {k: n.k + 1}, full ? {f: now_()} : {open: 0, t: now_()});
    } catch (e) { /* the clock tries again */ }
  }
  put_('note', n);
}

const CV_LANG = {en: 'English', hi: 'हिन्दी', bn: 'বাংলা'};
const MAIL = {
  paid: {en: ['Payment received. Order', 'Thank you. Your payment of Rs {a} has arrived. Order {id}.'], hi: ['पेमेंट मिल गया। ऑर्डर', 'धन्यवाद। आपके Rs {a} मिल गए। ऑर्डर {id}।'], bn: ['টাকা পেয়েছি। অর্ডার', 'ধন্যবাদ। আপনার Rs {a} পেয়েছি। অর্ডার {id}।']},
  none: {en: ['Payment not found yet. Order', 'We looked for your payment of Rs {a} for order {id} and did not find it. Please check the 12-digit UPI number on your order page and send it again. If you did not order anything, ignore this mail.'], hi: ['पेमेंट अभी नहीं मिला। ऑर्डर', 'ऑर्डर {id} के Rs {a} हमें नहीं मिले। अपने ऑर्डर के पेज पर 12 अंकों का UPI नंबर जाँचकर फिर भेजें। अगर आपने ऑर्डर नहीं किया, तो इस मेल को छोड़ दें।'], bn: ['টাকা এখনও পাইনি। অর্ডার', 'অর্ডার {id}-এর Rs {a} আমরা পাইনি। অর্ডারের পাতায় ১২ সংখ্যার UPI নম্বরটা মিলিয়ে আবার পাঠান। আপনি কিছু অর্ডার না করে থাকলে এই মেলটা বাদ দিন।']},
  back: {en: ['Money returned. Order', 'We have sent back Rs {a} for order {id}. Your bank may need some days to show it. The download is closed.'], hi: ['पैसे लौटाए गए। ऑर्डर', 'ऑर्डर {id} के Rs {a} हमने लौटा दिए हैं। बैंक में दिखने में कुछ दिन लग सकते हैं। डाउनलोड अब बंद है।'], bn: ['টাকা ফেরত দেওয়া হয়েছে। অর্ডার', 'অর্ডার {id}-এর Rs {a} ফেরত পাঠানো হয়েছে। ব্যাংকে দেখাতে কয়েক দিন লাগতে পারে। ডাউনলোড এখন বন্ধ।']},
  cv: {en: 'Language of your CV:', hi: 'आपके CV की भाषा:', bn: 'আপনার সিভির ভাষা:'},
  code: {en: 'Your code:', hi: 'आपका कोड:', bn: 'আপনার কোড:'},
  page: {en: 'Your order page. Keep this address to yourself.', hi: 'आपके ऑर्डर का पेज। यह पता किसी को न दें।', bn: 'আপনার অর্ডারের পাতা। ঠিকানাটা কাউকে দেবেন না।'},
  until: {en: 'Open until', hi: 'इस तारीख तक खुला:', bn: 'খোলা থাকবে:'},
  shop: {en: 'Your file comes in a separate mail from our shop.', hi: 'आपकी फ़ाइल हमारी दुकान के अलग मेल में आएगी।', bn: 'আপনার ফাইল আমাদের দোকানের আলাদা মেলে আসবে।'},
  help: {en: 'Questions, or money back:', hi: 'सवाल हो या पैसे वापस चाहिए:', bn: 'প্রশ্ন থাকলে বা টাকা ফেরত চাইলে:'}
};

// ---- the book: one Google Sheet a month, for the accountant. No buyer's name, mail or phone in it.

function events_(orders) {
  const out = [];
  for (const o of orders) {
    const row = {o, no: o.id, shop: o.k === 's' ? '#' + o.w : o.k === 't' ? 'TRIAL' : '', what: given_(o) || 'Shopify', ref: 'UPI ' + o.r};
    if (o.tp) out.push(Object.assign({t: o.tp, a: o.a, kind: 'paid'}, row));
    if (o.tb) out.push(Object.assign({t: o.tb, a: -o.a, kind: 'refunded'}, row));
  }
  return out.sort((a, b) => a.t - b.t);
}
function sums_(orders) {
  const days = {}, months = {}, add = (to, k, a) => { to[k] = to[k] || {n: 0, in: 0, back: 0}; a > 0 ? (to[k].n++, to[k].in += a) : to[k].back -= a; };
  for (const e of events_(orders)) { add(days, day_(e.t), e.a); add(months, day_(e.t).slice(0, 7), e.a); }
  const last = (x, n) => Object.keys(x).sort().reverse().slice(0, n).map(k => Object.assign({k}, x[k]));
  return {days: last(days, 31), months: last(months, 12)};
}
function books_(orders, all) {
  const by = {}, list = events_(orders), line = a => a.map(cell_).join(',');
  for (const e of list) (by[day_(e.t).slice(0, 7)] = by[day_(e.t).slice(0, 7)] || []).push(e);
  const edge = day_(now_() - 120 * DAY).slice(0, 7), closed = new Set();
  for (const m of Object.keys(by)) {
    const b = read_(all['b:' + m]) || {};
    if (b.closed) { closed.add(m); continue; }
    const days = {};
    let sum = 0;
    for (const e of by[m]) { days[day_(e.t)] = (days[day_(e.t)] || 0) + e.a; sum += e.a; }
    const csv = [line(['Date', 'Order', 'Shop order', 'Product', 'Rupees', 'UPI reference', 'State'])]
      .concat(by[m].map(e => line([day_(e.t), e.no, e.shop, e.what, rupees_(e.a), e.ref, e.kind])), '', line(['Day', 'Rupees']), Object.keys(days).sort().map(d => line([d, rupees_(days[d])])), line(['Month', rupees_(sum)])).join('\n');
    const h = hash_(csv);
    if (b.h !== h) {
      const id = sheet_(b.id, 'Orders ' + m, csv);
      if (!id) continue;
      Object.assign(b, {id, h});
      put_('b:' + m, b);
    }
    if (m < edge) { b.closed = true; put_('b:' + m, b); closed.add(m); }
  }
  // Old orders leave the store, which holds only 500 KB. First their reference and code numbers are noted, so that none works a second time; then the order goes.
  const old = orders.filter(o => o.tp && !o.m && closed.has(day_(o.tp).slice(0, 7)) && (!o.tb || closed.has(day_(o.tb).slice(0, 7))));
  if (!old.length) return;
  const gone = archive_(all);
  const add = [].concat(...old.map(o => [o.r].concat(o.rs || [], o.x ? 'c' + hash_(o.x).slice(0, 16) : []))).filter(x => !gone.has(x));
  for (let i = 0; i < add.length; i += 400) put_('u:' + now_() + ':' + i, add.slice(i, i + 400));
  for (const o of old) {
    if (o.x) Object.keys(all).filter(k => k.startsWith('k:') && read_(all[k]) === o.x).forEach(k => props_().deleteProperty(k));
    props_().deleteProperty('o:' + o.id);
  }
}
function cell_(x) {
  x = String(x);
  if (/^[=+@\t\r]/.test(x) || /^-(?![\d.]+$)/.test(x)) x = "'" + x;
  return '"' + x.replace(/"/g, '""') + '"';
}

// ---- Drive

function folder_() {
  const id = get_('folder');
  if (id) {
    const a = call_('get', API + '/drive/v3/files/' + id + '?fields=id,trashed');
    if (a.s === 200 && !JSON.parse(a.r.getContentText()).trashed) return id;
    if (a.s !== 200 && a.s !== 404) throw new Fault('later');
  }
  const f = ask_(API + '/drive/v3/files?fields=id', {json: {name: 'Shop payments (private)', mimeType: 'application/vnd.google-apps.folder'}});
  put_('folder', f.id);
  return f.id;
}
/** Makes or refills a file. With sheet, Google turns the text into a spreadsheet. */
function write_(id, name, text, sheet) {
  const meta = id ? {} : {name, parents: [folder_()], mimeType: sheet ? 'application/vnd.google-apps.spreadsheet' : 'application/json'}, b = 'x' + random_();
  const body = '--' + b + '\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n' + JSON.stringify(meta) + '\r\n--' + b + '\r\nContent-Type: ' + (sheet ? 'text/csv' : 'application/json') + '; charset=UTF-8\r\n\r\n' + text + '\r\n--' + b + '--';
  const a = call_(id ? 'patch' : 'post', API + '/upload/drive/v3/files' + (id ? '/' + id : '') + '?uploadType=multipart&fields=id', {blob: Utilities.newBlob(body), type: 'multipart/related; boundary=' + b});
  if (a.s === 404 && id) return write_('', name, text, sheet);
  return a.s === 200 ? JSON.parse(a.r.getContentText()).id : '';
}
function sheet_(id, name, csv) {
  try {
    return write_(id, name, csv, true);
  } catch (e) {
    return '';  // the clock tries again in an hour
  }
}
/** A copy a day, seven in a ring. The seal is in it, or after a loss every buyer's link would be dead. all: write every copy anew, so that somebody who was forgotten is in none. Gives false if one could not be written. */
function backup_(all) {
  const b = get_('backup') || {ids: {}}, d = day_(now_()), today = String(new Date(now_()).getUTCDay());
  if (b.d === d && !all) return true;
  const what = props_().getProperties();
  for (const k of ['up', 'rate', 'backup', 'ticked', 'folder', 'note']) delete what[k];
  let ok = true;
  for (const w of all ? [...new Set(Object.keys(b.ids).concat(today))] : [today]) {
    try {
      const id = write_(b.ids[w], 'pay-backup-' + w + '.json', JSON.stringify(what), false);
      if (!id) { ok = false; continue; }
      b.ids[w] = id;
      if (w === today) Object.assign(b, {d, id});
    } catch (e) {
      ok = false;  // the next hour's run
    }
  }
  if (!ok) b.d = '';
  put_('backup', b);
  return ok;
}

/** One request to Google. Redirects are never followed and no other address gets the key. */
function call_(method, url, o) {
  o = o || {};
  if (!url.startsWith(API + '/')) throw new Fault('later');
  const q = {method, headers: Object.assign({Authorization: 'Bearer ' + ScriptApp.getOAuthToken()}, o.headers), muteHttpExceptions: true, followRedirects: false};
  if (o.json) Object.assign(q, {payload: JSON.stringify(o.json), contentType: 'application/json; charset=utf-8'});
  if (o.blob) Object.assign(q, {payload: o.blob, contentType: o.type || 'application/octet-stream'});
  let r;
  try {
    r = UrlFetchApp.fetch(url, q);
  } catch (e) {
    throw new Fault('later');  // the text of this error names the address, so it is not kept
  }
  const h = {}, was = r.getHeaders();
  for (const k in was) h[k.toLowerCase()] = was[k];
  return {s: r.getResponseCode(), h, r};
}
function ask_(url, o) {
  const a = call_(o && o.json ? 'post' : 'get', url, o);
  if (a.s !== 200) throw new Fault('later');
  return JSON.parse(a.r.getContentText());
}

// ---- small tools

function now_() { return Date.now(); }
function props_() { return PropertiesService.getScriptProperties(); }
function read_(text) { return text ? JSON.parse(text) : null; }
function get_(k) { return read_(props_().getProperty(k)); }
function put_(k, v) { props_().setProperty(k, JSON.stringify(v)); }
function hex_(b) { return b.map(x => (x & 255).toString(16).padStart(2, '0')).join(''); }
function hash_(v) { return hex_(Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, v, Utilities.Charset.UTF_8)); }
function day_(t) { return new Date(t + 5.5 * HOUR).toISOString().slice(0, 10); }  // Indian time

class Fault extends Error {
  constructor(c) { super(c); this.c = c; }
}
function safe_(f) {
  try {
    return f();
  } catch (e) {
    if (e instanceof Fault) return {bad: e.c};
    console.log('inside: ' + String(e && e.name));  // the text may hold an address or a number, so only the kind is logged
    return {bad: 'later'};
  }
}
/** One at a time. Google lets go of the lock when a run is lost. */
function locked_(f) {
  const k = LockService.getScriptLock();
  if (!k.tryLock(20000)) throw new Fault('later');
  try {
    return f();
  } finally {
    k.releaseLock();
  }
}
/** One line of plain text: no line breaks, control signs or invisible turning signs. */
function text_(x, max) { return (typeof x === 'string' || typeof x === 'number' ? String(x) : '').replace(/[\u0000-\u001f\u007f-\u009f\u2028\u2029\u202a-\u202e\u2066-\u2069\ufeff]+/g, ' ').trim().slice(0, max); }
/** A name is letters only, and short: no digits, signs or sentences that could look like a message from the tool. */
function name_(x) { return text_(x, 200).replace(/[^\p{L}\p{M}\u200c\u200d .'-]/gu, '').replace(/\s+/g, ' ').trim().slice(0, 30).trim(); }
/** Twelve digits, or ''. */
function ref_(x) { const r = digits_(text_(x, 40)).replace(/[\s-]/g, ''); return /^\d{12}$/.test(r) && !/^(\d)\1+$/.test(r) ? r : ''; }
/** Where the code is used. {lang} in the address becomes the language that the buyer chose. */
function link_(p, o) { return (p.u || '').replace('{lang}', o.cl || 'en'); }
/** Bengali and Hindi digits are as good as Latin ones. */
function digits_(x) { return x.replace(/[\u0966-\u096f\u09e6-\u09ef]/g, c => String((c.charCodeAt(0) - 0x66) & 15)); }
function paise_(x) {
  const m = /^(\d{1,7})(?:\.(\d{1,2}))?$/.exec(digits_(text_(x, 20)).replace(/^(?:₹|Rs\.?)\s*/i, '').replace(/,/g, ''));
  return m ? Number(m[1]) * 100 + Number((m[2] || '').padEnd(2, '0')) : 0;
}
function rupees_(p) { const q = Math.abs(p); return (p < 0 ? '-' : '') + Math.floor(q / 100) + '.' + String(q % 100).padStart(2, '0'); }
function mail_ok_(x) { return /^[A-Za-z0-9](?:[A-Za-z0-9._%+-]{0,62}[A-Za-z0-9_%+-])?@(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,24}$/.test(x) && !x.includes('..') && x.length <= 120; }
/** One mail address or one phone number. A line break, a comma or a second address is refused, not repaired. */
function contact_(x) {
  if (typeof x !== 'string' || x.length > 120) throw new Fault('contact');
  x = x.trim();
  if (mail_ok_(x)) return x.toLowerCase();
  const d = digits_(x).replace(/[ -]/g, '');
  if (/^(?:\+?91|0)?[6-9]\d{9}$/.test(d)) return '+91' + d.slice(-10);
  if (/^\+[1-9]\d{7,14}$/.test(d)) return d;
  throw new Fault('contact');
}
function missing_(s) { return ['vpa', 'pn', 'shop', 'legal', 'address', 'email', 'care', 'url'].filter(k => !s[k]); }

// ---- the pages. String.raw keeps the signs as they are; no backquote may stand in them.

const PAY_PAGE = String.raw`<!DOCTYPE html><html><head><meta charset="utf-8"><style>
*{box-sizing:border-box}
body{margin:0;background:#fff9ec;color:#1f2e6b;font:17px/1.5 "Hind","Hind Siliguri","Noto Sans Bengali","Noto Sans Devanagari",system-ui,sans-serif;overflow-wrap:anywhere}
main{max-width:560px;margin:0 auto;padding:14px 16px 48px}
header{background:#ffd04d;padding:10px 16px}
header div{max-width:560px;margin:0 auto;display:flex;gap:8px;align-items:center;justify-content:space-between;flex-wrap:wrap}
h1{font-size:20px;margin:0}h2{font-size:22px;line-height:1.3;margin:14px 0 8px}h3{font-size:17px;margin:0 0 6px}p{margin:0 0 10px}
.box{background:#fff;border:2px solid #1f2e6b;border-radius:14px;padding:14px;margin:0 0 14px}
.blue{background:#bfe0ff}.yellow{background:#ffd04d}
.big{font-size:34px;font-weight:700;line-height:1.2}
.small{font-size:15px}
button,.go{display:block;width:100%;min-height:50px;padding:11px 14px;margin:0 0 10px;border:2px solid #1f2e6b;border-radius:12px;background:#1f2e6b;color:#fff;font:inherit;font-weight:700;text-align:center;text-decoration:none;cursor:pointer}
button.two{background:#fff;color:#1f2e6b}button:disabled{opacity:.5}
:focus-visible{outline:4px solid #e07a00;outline-offset:2px}
label{display:block;font-weight:700;margin:0 0 12px}label span{display:block;font-weight:400;font-size:15px}
input,textarea,select{display:block;width:100%;min-height:48px;margin-top:4px;padding:9px 11px;border:2px solid #1f2e6b;border-radius:10px;background:#fff;color:#1f2e6b;font:inherit;font-size:17px}
.bad{background:#fff;border:3px solid #a3211b;color:#a3211b;border-radius:12px;padding:10px 12px;font-weight:700}
.row{display:flex;gap:8px}.row>*{flex:1;min-width:0}
</style></head><body><header><div id="top"></div></header><main id="app" aria-live="polite"></main><script>
// QR drawing, our own code after ISO 18004: byte mode, error level M, sizes 1 to 20 (up to 666 letters). Returns rows of true (dark) and false.
function qr(text){
var EC=[0,10,16,26,18,24,16,18,22,22,26,30,22,22,24,24,28,28,26,26,26],NB=[0,1,1,1,2,2,4,4,4,5,5,5,8,9,9,10,10,11,13,14,16],d=new TextEncoder().encode(text),v=0,cap,i,j,k;
function raw(v){var r=(16*v+128)*v+64;if(v>1){var a=Math.floor(v/7)+2;r-=(25*a-10)*a-55;if(v>6)r-=36}return Math.floor(r/8)}
for(i=1;i<21&&!v;i++){cap=raw(i)-EC[i]*NB[i];if(d.length+(i<10?2:3)<=cap)v=i}
if(!v)throw new Error('too long');
cap=raw(v)-EC[v]*NB[v];
var bits=[];function put(x,n){while(n--)bits.push(x>>>n&1)}
put(4,4);put(d.length,v<10?8:16);d.forEach(function(x){put(x,8)});put(0,Math.min(4,cap*8-bits.length));while(bits.length%8)bits.push(0);
for(i=0;bits.length<cap*8;i++)put(i%2?17:236,8);
var data=[];for(i=0;i<bits.length;i+=8)data.push(parseInt(bits.slice(i,i+8).join(''),2));
var EXP=[],LOG=[],x=1;for(i=0;i<255;i++){EXP[i]=x;LOG[x]=i;x<<=1;if(x>255)x^=285}
function mul(a,b){return a&&b?EXP[(LOG[a]+LOG[b])%255]:0}
var n=EC[v],gen=[1];for(i=0;i<n;i++){var g=gen.concat(0);for(j=0;j<gen.length;j++)g[j+1]^=mul(gen[j],EXP[i]);gen=g}
function rest(b){var r=b.concat(new Array(n).fill(0));for(var i=0;i<b.length;i++){var f=r[i];if(f)for(var j=0;j<=n;j++)r[i+j]^=mul(gen[j],f)}return r.slice(b.length)}
var nb=NB[v],all=raw(v),shortLen=Math.floor(all/nb)-n,longs=all%nb,blocks=[],at=0;
for(i=0;i<nb;i++){var len=shortLen+(i>=nb-longs?1:0),b=data.slice(at,at+len);at+=len;blocks.push([b,rest(b)])}
var out=[];for(i=0;i<=shortLen;i++)blocks.forEach(function(b){if(i<b[0].length)out.push(b[0][i])});for(i=0;i<n;i++)blocks.forEach(function(b){out.push(b[1][i])});
var s=v*4+17,m=[],fix=[];for(i=0;i<s;i++){m.push(new Array(s).fill(false));fix.push(new Array(s).fill(false))}
function set(r,c,on){if(r>=0&&c>=0&&r<s&&c<s){m[r][c]=!!on;fix[r][c]=true}}
for(i=0;i<s;i++){set(6,i,i%2==0);set(i,6,i%2==0)}
[[3,3],[3,s-4],[s-4,3]].forEach(function(p){for(var r=-4;r<5;r++)for(var c=-4;c<5;c++){var q=Math.max(Math.abs(r),Math.abs(c));set(p[0]+r,p[1]+c,q!=2&&q!=4)}});
if(v>1){var na=Math.floor(v/7)+2,step=Math.ceil((v*4+4)/(na*2-2))*2,pos=[6];for(i=0;i<na-1;i++)pos.splice(1,0,s-7-i*step);
pos.forEach(function(a,i){pos.forEach(function(b,j){if((i==0&&j==0)||(i==0&&j==na-1)||(i==na-1&&j==0))return;for(var r=-2;r<3;r++)for(var c=-2;c<3;c++)set(a+r,b+c,Math.max(Math.abs(r),Math.abs(c))!=1)})})}
function form(mask){var x=mask,r=x;for(var i=0;i<10;i++)r=r<<1^(r>>>9)*1335;var f=(x<<10|r)^21522;function bit(i){return f>>>i&1}
for(i=0;i<6;i++)set(i,8,bit(i));set(7,8,bit(6));set(8,8,bit(7));set(8,7,bit(8));for(i=9;i<15;i++)set(8,14-i,bit(i));
for(i=0;i<8;i++)set(8,s-1-i,bit(i));for(i=8;i<15;i++)set(s-15+i,8,bit(i));set(s-8,8,1)}
form(0);
if(v>6){var r=v;for(i=0;i<12;i++)r=r<<1^(r>>>11)*7973;r=v<<12|r;for(i=0;i<18;i++){var a=s-11+i%3,b=Math.floor(i/3);set(b,a,r>>>i&1);set(a,b,r>>>i&1)}}
var bit=0,up=true;for(var c=s-1;c>0;c-=2){if(c==6)c=5;for(i=0;i<s;i++)for(j=0;j<2;j++){var row=up?s-1-i:i;if(!fix[row][c-j]){m[row][c-j]=bit<out.length*8&&!!(out[bit>>3]>>>(7-(bit&7))&1);bit++}}up=!up}
var M=[function(r,c){return(r+c)%2==0},function(r){return r%2==0},function(r,c){return c%3==0},function(r,c){return(r+c)%3==0},function(r,c){return(Math.floor(r/2)+Math.floor(c/3))%2==0},function(r,c){return r*c%2+r*c%3==0},function(r,c){return(r*c%2+r*c%3)%2==0},function(r,c){return((r+c)%2+r*c%3)%2==0}];
function flip(k){for(var r=0;r<s;r++)for(var c=0;c<s;c++)if(!fix[r][c]&&M[k](r,c))m[r][c]=!m[r][c]}
function cost(){var t=0,dark=0,r,c,w;for(w=0;w<2;w++)for(r=0;r<s;r++){var run=0,was=null,line='';for(c=0;c<s;c++){var q=w?m[c][r]:m[r][c];line+=q?1:0;if(q===was){run++;if(run==5)t+=3;else if(run>5)t++}else{run=1;was=q}}
for(c=line.indexOf('1011101');c>=0;c=line.indexOf('1011101',c+1))if(line.slice(Math.max(0,c-4),c)=='0000'||line.slice(c+7,c+11)=='0000')t+=40}
for(r=0;r<s;r++)for(c=0;c<s;c++){if(m[r][c])dark++;if(r&&c&&m[r][c]==m[r-1][c]&&m[r][c]==m[r][c-1]&&m[r][c]==m[r-1][c-1])t+=3}
return t+Math.floor(Math.abs(dark*20-s*s*10)/(s*s))*10}
var best=0,low=1e9;for(k=0;k<8;k++){flip(k);form(k);var z=cost();if(z<low){low=z;best=k}flip(k)}
flip(best);form(best);return m}
var W={
 langname:['English','हिन्दी','বাংলা'],wait:['One moment…','एक पल…','একটু দাঁড়ান…'],
 pay:['Payment','पेमेंट','পেমেন্ট'],choose:['Choose','चुनें','বেছে নিন'],price:['Full price. Nothing is added.','पूरी कीमत। कुछ और नहीं जुड़ेगा।','পুরো দাম। আর কিছু যোগ হবে না।'],
 see:['See and buy','देखें और खरीदें','দেখুন ও কিনুন'],soldout:['Sold out for now','अभी खत्म','আপাতত শেষ'],
 get:['What you get','आपको क्या मिलेगा','কী পাবেন'],
 getfile:['A file to download from your order page.','आपके ऑर्डर के पेज से डाउनलोड करने की फ़ाइल।','অর্ডারের পাতা থেকে নামানোর ফাইল।'],
 getcode:['A code that opens it.','एक कोड, जिससे यह खुलेगा।','একটা কোড, যা দিয়ে এটা খোলে।'],
 when:['When','कब मिलेगा','কখন'],
 whent:['A person checks each payment by hand, so it does not come at once. You get it within {h} hours after you send us the UPI number. The link or code stays on your order page for {d} days.','हर पेमेंट हम खुद देखते हैं, इसलिए यह तुरंत नहीं मिलता। UPI नंबर भेजने के {h} घंटे के भीतर मिलेगा। लिंक या कोड ऑर्डर के पेज पर {d} दिन रहेगा।','প্রতিটা পেমেন্ট আমরা নিজেরা দেখি, তাই সঙ্গে সঙ্গে আসে না। UPI নম্বর পাঠানোর {h} ঘণ্টার মধ্যে পাবেন। লিংক বা কোড অর্ডারের পাতায় {d} দিন থাকবে।'],
 refund:['Money back','पैसे वापस','টাকা ফেরত'],
 refundt:['Write to us within {r} days and you get the full amount back, to the same UPI account that paid.','{r} दिन के भीतर लिखें, पूरी रकम उसी UPI खाते में लौटेगी जिससे पैसे आए थे।','{r} দিনের মধ্যে লিখুন, পুরো টাকা ফেরত যাবে, যে UPI অ্যাকাউন্ট থেকে এসেছিল সেখানেই।'],
 seller:['Seller','विक्रेता','বিক্রেতা'],care:['Complaints','शिकायत','অভিযোগ'],
 safe:['We never ask for your PIN, OTP, card number or CVV, and never send a "request to approve". You enter your PIN only inside your own UPI app, only to pay.','हम कभी PIN, OTP, कार्ड नंबर या CVV नहीं माँगते, और "request approve करें" भी नहीं भेजते। PIN सिर्फ़ अपने UPI ऐप में, सिर्फ़ पैसे देने के लिए डालें।','আমরা কখনও PIN, OTP, কার্ড নম্বর বা CVV চাই না, "request approve করুন"-ও পাঠাই না। PIN দেবেন শুধু নিজের UPI অ্যাপে, শুধু টাকা দেওয়ার সময়।'],
 data:['We keep your email or phone, your name if you give it, and the UPI number, only for this order. An order that nobody paid leaves our list after 30 days, a paid one about five months after the sale. The accounts keep only the order, the amount and the UPI number. Safety copies of the list are gone up to 30 days later. Want your details deleted sooner? Write to us with the order number and we delete them.','हम आपका ईमेल या फ़ोन, नाम (अगर दें) और UPI नंबर सिर्फ़ इस ऑर्डर के लिए रखते हैं। जिस ऑर्डर के पैसे नहीं आए, वह 30 दिन बाद हमारी सूची से हट जाता है; जिसके आए, वह बिक्री के लगभग पाँच महीने बाद। हिसाब में सिर्फ़ ऑर्डर, रकम और UPI नंबर रहता है। सूची की सुरक्षा-कॉपी उसके बाद 30 दिन के भीतर मिट जाती है। जानकारी पहले हटवानी है? ऑर्डर नंबर के साथ हमें लिखें, हम हटा देंगे।','আপনার ইমেল বা ফোন, নাম (দিলে) আর UPI নম্বর রাখি শুধু এই অর্ডারের জন্য। যে অর্ডারের টাকা আসেনি, সেটা ৩০ দিন পরে তালিকা থেকে মুছে যায়; টাকা এলে বিক্রির প্রায় পাঁচ মাস পরে। হিসাবে থাকে শুধু অর্ডার, টাকা আর UPI নম্বর। তালিকার সুরক্ষা-কপি তার পরে ৩০ দিনের মধ্যে মুছে যায়। আগে মোছাতে চান? অর্ডার নম্বর দিয়ে আমাদের লিখুন, মুছে দেব।'],
 datah:['Your details','आपकी जानकारी','আপনার তথ্য'],
 go:['Continue to pay','आगे बढ़ें और पैसे दें','এগিয়ে গিয়ে টাকা দিন'],back:['Back','वापस','ফিরে যান'],
 order:['Order','ऑर्डर','অর্ডার'],shoporder:['Shop order','दुकान का ऑर्डर','দোকানের অর্ডার'],
 s1:['1. Pay','1. पैसे दें','১. টাকা দিন'],s2:['2. Send us the UPI number','2. हमें UPI नंबर भेजें','২. UPI নম্বরটা পাঠান'],
 open:['Open my UPI app','मेरा UPI ऐप खोलें','আমার UPI অ্যাপ খুলুন'],
 samephone:['App does not open, or refuses? Save the QR picture, open your UPI app, choose "Scan", then the picture from your gallery. Or scan this QR with another phone.','ऐप नहीं खुला या मना किया? QR की तस्वीर सेव करें, UPI ऐप में "Scan" चुनें, फिर गैलरी से यह तस्वीर लें। या दूसरे फ़ोन से QR स्कैन करें।','অ্যাপ খুলছে না বা নিচ্ছে না? QR-এর ছবিটা সেভ করুন, UPI অ্যাপে "Scan" বেছে গ্যালারি থেকে ছবিটা নিন। বা অন্য ফোন দিয়ে QR স্ক্যান করুন।'],
 scan:['Scan with any UPI app.','किसी भी UPI ऐप से स्कैन करें।','যে কোনো UPI অ্যাপ দিয়ে স্ক্যান করুন।'],save:['Save QR picture','QR की तस्वीर सेव करें','QR-এর ছবি সেভ করুন'],
 check:['Before you enter your PIN, check in your app: name {n}, amount {a}.','PIN डालने से पहले अपने ऐप में देखें: नाम {n}, रकम {a}।','PIN দেওয়ার আগে অ্যাপে মিলিয়ে নিন: নাম {n}, টাকা {a}।'],
 ref:['12-digit UPI number','12 अंकों का UPI नंबर','১২ সংখ্যার UPI নম্বর'],
 refh:['In your UPI app, open this payment. It is called UPI transaction ID, UTR or UPI Ref No.','UPI ऐप में यह पेमेंट खोलें। नाम होगा UPI transaction ID, UTR या UPI Ref No.','UPI অ্যাপে এই পেমেন্টটা খুলুন। নাম থাকে UPI transaction ID, UTR বা UPI Ref No.'],
 contact:['Your email','आपका ईमेल','আপনার ইমেল'],contacth:['The link or code goes there. No email? Give your phone number and keep this page\'s address.','लिंक या कोड वहीं जाएगा। ईमेल नहीं है? फ़ोन नंबर दें और इस पेज का पता सँभालकर रखें।','লিংক বা কোড সেখানে যাবে। ইমেল নেই? ফোন নম্বর দিন, আর এই পাতার ঠিকানাটা রেখে দিন।'],
 name:['Your name','आपका नाम','আপনার নাম'],nameh:['You may leave it empty.','खाली छोड़ सकते हैं।','ফাঁকা রাখতে পারেন।'],
 send:['I have paid. Send the number','पैसे दे दिए। नंबर भेजें','টাকা দিয়েছি। নম্বর পাঠান'],
 waiting:['We are checking your payment','हम आपका पेमेंट देख रहे हैं','আপনার পেমেন্ট মিলিয়ে দেখা হচ্ছে'],
 waitingt:['We look for it in our bank by hand, within {h} hours. Do not pay again. You may close this page; the address stays yours.','हम अपने बैंक में खुद देखते हैं, {h} घंटे के भीतर। दोबारा पैसे न दें। पेज बंद कर सकते हैं; यह पता आपका रहेगा।','আমরা ব্যাংকে নিজেরা দেখি, {h} ঘণ্টার মধ্যে। আবার টাকা দেবেন না। পাতা বন্ধ করতে পারেন, ঠিকানাটা আপনারই থাকবে।'],
 yourref:['UPI number you sent','आपका भेजा UPI नंबर','আপনার পাঠানো UPI নম্বর'],fix:['Correct what I sent','भेजी हुई जानकारी ठीक करें','যা পাঠিয়েছি তা ঠিক করুন'],again:['Send the number again','नंबर फिर भेजें','নম্বরটা আবার পাঠান'],notyet:['Not paid yet? Pay here','अभी पैसे नहीं दिए? यहाँ दें','এখনও টাকা দেননি? এখানে দিন'],cv:['Language of your CV','आपके CV की भाषा','আপনার সিভির ভাষা'],cvh:['This one makes your CV in one language. Choose it here.','इसमें CV एक ही भाषा में बनता है। भाषा यहाँ चुनें।','এতে সিভি হয় একটা ভাষায়। ভাষাটা এখানে বেছে নিন।'],pick:['Choose','चुनें','বেছে নিন'],b_cvlang:['Choose the language of your CV.','अपने CV की भाषा चुनें।','আপনার সিভির ভাষা বেছে নিন।'],
 look:['Look again','फिर देखें','আবার দেখুন'],copyaddr:['Copy the address of my order','मेरे ऑर्डर का पता कॉपी करें','আমার অর্ডারের ঠিকানা কপি করুন'],copied:['Copied','कॉपी हो गया','কপি হয়েছে'],
 paid:['Payment received. Thank you.','पेमेंट मिल गया। धन्यवाद।','টাকা পেয়েছি। ধন্যবাদ।'],download:['Download','डाउनलोड करें','ডাউনলোড করুন'],
 yourcode:['Your code','आपका कोड','আপনার কোড'],copycode:['Copy the code','कोड कॉपी करें','কোড কপি করুন'],openit:['Open it with the code','कोड से खोलें','কোড দিয়ে খুলুন'],
 until:['Here until','यहाँ रहेगा:','এখানে থাকবে:'],ended:['The days are over. Write to us if you need it again.','समय पूरा हो गया। फिर चाहिए तो हमें लिखें।','সময় শেষ। আবার লাগলে আমাদের লিখুন।'],
 shopsends:['Your file comes from the shop by email.','आपकी फ़ाइल दुकान से ईमेल में आएगी।','আপনার ফাইল দোকান থেকে ইমেলে আসবে।'],
 none:['We have not found this payment yet','यह पेमेंट अभी नहीं मिला','টাকাটা এখনও পাইনি'],nonet:['Already paid? Do not pay again. Look at the 12-digit number in your UPI app and send it again below. If the app says "failed", nothing was taken; a "pending" payment may need some hours.','पैसे दे चुके हैं? दोबारा न दें। UPI ऐप में 12 अंकों का नंबर देखें और नीचे फिर भेजें। ऐप में "failed" है तो पैसे नहीं कटे; "pending" में कुछ घंटे लग सकते हैं।','টাকা দিয়ে ফেলেছেন? আবার দেবেন না। UPI অ্যাপে ১২ সংখ্যার নম্বরটা দেখে নিচে আবার পাঠান। অ্যাপে "failed" থাকলে টাকা কাটেনি; "pending" থাকলে কয়েক ঘণ্টা লাগতে পারে।'],
 backed:['Your money was sent back','आपके पैसे लौटा दिए गए','আপনার টাকা ফেরত পাঠানো হয়েছে'],backedt:['Your bank may need some days to show it. The download is closed.','बैंक में दिखने में कुछ दिन लग सकते हैं। डाउनलोड बंद है।','ব্যাংকে দেখাতে কয়েক দিন লাগতে পারে। ডাউনলোড বন্ধ।'],
 old:['This QR is over a day old, so we do not show it any more. Have you paid? Then send the number below. If not, start again.','यह QR एक दिन से पुराना है, इसलिए अब नहीं दिखता। पैसे दे दिए? तो नीचे नंबर भेजें। नहीं, तो फिर से शुरू करें।','QR-টা এক দিনের বেশি পুরনো, তাই আর দেখানো হচ্ছে না। টাকা দিয়েছেন? নিচে নম্বরটা পাঠান। না দিয়ে থাকলে আবার শুরু করুন।'],
 restart:['Start again','फिर से शुरू करें','আবার শুরু করুন'],
 shoph:['Pay for your shop order','दुकान के ऑर्डर का पेमेंट','দোকানের অর্ডারের টাকা দিন'],shopt:['Both stand in your order confirmation from the shop.','दोनों दुकान के ऑर्डर वाले पेज या मेल में हैं।','দুটোই দোকানের অর্ডারের পাতায় বা মেলে আছে।'],
 ono:['Order number','ऑर्डर नंबर','অর্ডার নম্বর'],ototal:['Total in rupees','कुल रकम, रुपये में','মোট কত টাকা'],ototalh:['Exactly as in the order, for example 99','ठीक वही जो ऑर्डर में है, जैसे 99','অর্ডারে যা লেখা ঠিক তা-ই, যেমন 99'],
 trial:['Trial. Real money, 1 rupee.','ट्रायल। असली पैसे, 1 रुपया।','পরীক্ষা। সত্যিকারের ১ টাকা।'],
 help:['Help','मदद','সাহায্য'],getting:['Getting your file…','फ़ाइल आ रही है…','ফাইল আসছে…'],done:['The file is in your downloads.','फ़ाइल आपके डाउनलोड में है।','ফাইলটা আপনার ডাউনলোডে আছে।'],
 b_closed:['This shop is not open.','यह दुकान अभी खुली नहीं है।','এই দোকান এখন খোলা নেই।'],b_paused:['No new orders just now. Orders already paid are safe.','अभी नए ऑर्डर बंद हैं। दिए गए पैसे सुरक्षित हैं।','এখন নতুন অর্ডার বন্ধ। যাঁরা টাকা দিয়েছেন, তাঁদের অর্ডার ঠিক আছে।'],
 b_no_product:['This is not for sale now.','यह अभी बिक्री में नहीं है।','এটা এখন বিক্রি হচ্ছে না।'],b_sold_out:['Sold out for now.','अभी खत्म है।','আপাতত শেষ।'],
 b_order_no:['Write the order number with digits only.','ऑर्डर नंबर सिर्फ़ अंकों में लिखें।','অর্ডার নম্বর শুধু সংখ্যায় লিখুন।'],b_amount:['Write the total like 99 or 99.50.','रकम ऐसे लिखें: 99 या 99.50।','টাকা লিখুন এভাবে: 99 বা 99.50।'],
 b_no_order:['We do not know this order. Open the address from your mail again.','यह ऑर्डर नहीं मिला। मेल वाला पता फिर खोलें।','এই অর্ডার পাওয়া যায়নি। মেলের ঠিকানাটা আবার খুলুন।'],
 b_ref:['The UPI number has exactly 12 digits. Please look again.','UPI नंबर में ठीक 12 अंक होते हैं। फिर देखें।','UPI নম্বরে ঠিক ১২টা সংখ্যা থাকে। আবার দেখুন।'],
 b_contact:['Write one email address or one phone number.','एक ईमेल या एक फ़ोन नंबर लिखें।','একটা ইমেল বা একটা ফোন নম্বর লিখুন।'],
 b_used:['This number was already used for another order. Look for the number of this payment, or write to us.','यह नंबर दूसरे ऑर्डर में लग चुका है। इसी पेमेंट का नंबर देखें, या हमें लिखें।','এই নম্বর অন্য অর্ডারে লেগে গেছে। এই পেমেন্টের নম্বরটা দেখুন, বা আমাদের লিখুন।'],
 b_tries:['Too many numbers for one order. Your money is not lost: write to us with the order number.','एक ऑर्डर में बहुत नंबर हो गए। पैसे सुरक्षित हैं: ऑर्डर नंबर के साथ हमें लिखें।','এক অর্ডারে অনেকবার নম্বর দেওয়া হয়েছে। টাকা হারায়নি: অর্ডার নম্বর দিয়ে আমাদের লিখুন।'],
 b_full:['Very many orders at this moment. Have you paid? Your money is not lost: try again in an hour, or write to us.','अभी बहुत ऑर्डर हैं। पैसे दे दिए? वे सुरक्षित हैं: एक घंटे बाद फिर भेजें या हमें लिखें।','এখন অনেক অর্ডার। টাকা দিয়েছেন? হারায়নি: এক ঘণ্টা পরে আবার পাঠান বা আমাদের লিখুন।'],
 b_wait_first:['Five of your orders are still being checked. Please wait for them.','आपके पाँच ऑर्डर अभी देखे जा रहे हैं। थोड़ा इंतज़ार करें।','আপনার পাঁচটা অর্ডার এখনও দেখা হচ্ছে। একটু অপেক্ষা করুন।'],
 b_too_old:['This order is over 7 days old. Have you paid? Write to us.','यह ऑर्डर 7 दिन से पुराना है। पैसे दिए हैं तो हमें लिखें।','অর্ডারটা ৭ দিনের বেশি পুরনো। টাকা দিয়ে থাকলে আমাদের লিখুন।'],
 b_not_paid:['This order is not open for download.','यह ऑर्डर डाउनलोड के लिए खुला नहीं है।','এই অর্ডারে ডাউনলোড খোলা নেই।'],b_ended:['The days are over. Write to us.','समय पूरा हो गया। हमें लिखें।','সময় শেষ। আমাদের লিখুন।'],b_loads:['Downloaded very often. Write to us.','बहुत बार डाउनलोड हो चुका है। हमें लिखें।','অনেকবার নামানো হয়েছে। আমাদের লিখুন।'],
 b_no_file:['The file is missing. Write to us.','फ़ाइल नहीं मिली। हमें लिखें।','ফাইলটা পাওয়া যায়নি। আমাদের লিখুন।'],b_later:['That did not work. Nothing is lost. Please try again in a minute.','यह नहीं हुआ। कुछ नहीं खोया। एक मिनट बाद फिर करें।','এটা হয়নি। কিছু হারায়নি। এক মিনিট পরে আবার করুন।']};
var L=0,Q={},I=null,O=null,draft={},view=null,app=document.getElementById('app'),top_=document.getElementById('top'),polls=0,fixing=false;
function w(k,x){var t=(W[k]||W.b_later)[L];for(var i in x||{})t=t.split('{'+i+'}').join(x[i]);return t}
function el(tag,text,cls){var e=document.createElement(tag);if(text!==undefined&&text!==null)e.textContent=text;if(cls)e.className=cls;return e}
function add(p){for(var i=1;i<arguments.length;i++)if(arguments[i])p.appendChild(arguments[i]);return p}
function box(cls){return add.apply(null,[el('div',null,'box '+(cls||''))].concat([].slice.call(arguments,1)))}
function money(p){return '₹'+Math.floor(p/100)+(p%100?'.'+('0'+p%100).slice(-2):'')}
function tr(x){return x?x[['en','hi','bn'][L]]||x.en||'':''}
function lang(k){return W.langname[['en','hi','bn'].indexOf(k)]}
function date(t){return new Date(t).toLocaleDateString(['en-IN','hi-IN','bn-IN'][L],{day:'numeric',month:'long',year:'numeric'})}
function btn(t,cls,f){var b=el('button',t,cls);b.type='button';b.onclick=function(){f(b)};return b}
function no(c,b){if(b){b.disabled=false;if(b.dataset.t)b.textContent=b.dataset.t}var old=document.getElementById('bad');if(old)old.remove();var m=el('p',w('b_'+c),'bad');m.id='bad';m.setAttribute('role','alert');if(b&&b.parentNode)b.parentNode.insertBefore(m,b);else app.prepend(m)}
function call(f,args,ok,b){if(b)b.disabled=true;var old=document.getElementById('bad');if(old)old.remove();
 var g=google.script.run.withSuccessHandler(function(r){if(!r||r.bad)return no(r?r.bad:'later',b);if(b)b.disabled=false;ok(r)}).withFailureHandler(function(){no('later',b)});g[f].apply(g,args)}
function field(k,help,type,val,attrs){var l=el('label',w(k)),i=el('input');i.type=type||'text';i.value=val||'';for(var a in attrs||{})i.setAttribute(a,attrs[a]);if(help)l.appendChild(el('span',w(help)));l.appendChild(i);l.input=i;return l}
function copy(text,b){function ok(){var t=b.textContent;b.textContent=w('copied');setTimeout(function(){b.textContent=t},2000)}function old(){var i=el('textarea',text);document.body.appendChild(i);i.select();try{if(document.execCommand('copy'))ok()}catch(e){}i.remove()}if(navigator.clipboard)navigator.clipboard.writeText(text).then(ok,old);else old()}
function show(f){view=f;draw()}
function draw(){document.documentElement.lang=['en','hi','bn'][L];app.textContent='';top_.textContent='';
 add(top_,el('h1',I&&I.seller.shop||w('pay')));var s=el('select');s.style.width='auto';s.style.margin='0';s.setAttribute('aria-label','Language');W.langname.forEach(function(n,i){var o=el('option',n);o.value=i;s.appendChild(o)});s.value=L;s.onchange=function(){L=+s.value;draw()};add(top_,s);if(view)view()}
function word(){return {h:I.hours,d:I.days,r:I.refund}}
function seller(){var s=I.seller,b=box('small',el('h3',w('seller')));[s.legal,s.address,[s.email,s.phone].filter(Boolean).join(', '),s.care?w('care')+': '+s.care:''].forEach(function(x){if(x)b.appendChild(el('p',x))});return b}
function safe(){return box('blue small',el('b',w('safe')))}
function terms(kind){return box('',el('h3',w('when')),el('p',w('whent',word())),el('h3',w('refund')),el('p',w('refundt',word())))}
function data(){var d=el('details',null,'box small');add(d,el('summary',w('datah')),el('p',w('data')));return d}
function list(){
 if(!I.open){add(app,el('h2',w('b_closed')),I.seller.legal?seller():null);return}
 if(I.paused)add(app,el('p',w('b_paused'),'bad'));
 if(I.open=='trial')add(app,box('yellow',el('b',w('trial'))));
 if('shop' in Q)return shop();
 add(app,el('h2',w('choose')));
 I.list.forEach(function(p){var b=box('',el('h3',tr(p.t)),el('p',money(p.a),'big'));if(!p.left)add(b,el('p',w('soldout')));else if(!I.paused)add(b,btn(w('see'),'',function(){show(function(){one(p)});scrollTo(0,0)}));app.appendChild(b)});
 if(!I.list.length)add(app,el('p',w('b_no_product')));add(app,safe(),seller())}
function one(p){
 add(app,el('h2',tr(p.t)),box('yellow',el('p',money(p.a),'big'),el('p',w('price'))),box('',el('h3',w('get')),el('p',tr(p.d)),el('p',w(p.k=='code'?'getcode':'getfile'))),terms());
 add(app,safe(),seller(),data());
 if(!p.left)add(app,el('p',w('b_sold_out'),'bad'));else if(I.paused)add(app,el('p',w('b_paused'),'bad'));else add(app,btn(w('go')+' '+money(p.a),'',function(b){call('payStart',['p',p.id,'',Q['try']||''],begun,b)}));
 if(I.list.length>1)add(app,btn(w('back'),'two',function(){show(list)}))}
function shop(){
 add(app,el('h2',w('shoph')),el('p',w('shopt')));var n=field('ono','','text',draft.n!==undefined?draft.n:Q.n,{inputmode:'numeric',maxlength:12}),t=field('ototal','ototalh','text',draft.t!==undefined?draft.t:Q.a,{inputmode:'decimal',maxlength:12});
 n.input.oninput=function(){draft.n=n.input.value};t.input.oninput=function(){draft.t=t.input.value};
 add(app,n,t,I.paused?null:btn(w('go'),'',function(b){call('payStart',['s',n.input.value,t.input.value,Q['try']||''],begun,b)}),terms(),safe(),seller(),data())}
function begun(o){O=o;fixing=false;try{google.script.history.replace(null,{o:o.token,l:['en','hi','bn'][L]},'')}catch(e){}show(order);scrollTo(0,0)}
function head(){var b=box('yellow',el('p',w('order')+' '+O.id));if(O.what)add(b,el('p',w('shoporder')+' #'+O.what));if(O.title)add(b,el('b',tr(O.title)));add(b,el('p',money(O.a),'big'));return b}
function help(){var c=[O.contact.email,O.contact.phone].filter(Boolean).join(', ');return c?box('small',el('b',w('help')+': '+c)):null}
function claim(again){
 var r=field('ref','refh','text',draft.r!==undefined?draft.r:again?O.r:'',{inputmode:'numeric',autocomplete:'off',maxlength:20}),c=field('contact','contacth','text',draft.c!==undefined?draft.c:O.c||'',{autocomplete:'email',maxlength:120}),n=field('name','nameh','text',draft.m||'',{autocomplete:'name',maxlength:30}),v,l;
 r.input.oninput=function(){draft.r=r.input.value};c.input.oninput=function(){draft.c=c.input.value};n.input.oninput=function(){draft.m=n.input.value};
 if(O.ask){v=el('select');l=add(el('label',w('cv')),el('span',w('cvh')),v);[''].concat(['en','hi','bn']).forEach(function(k,i){v.appendChild(el('option',i?W.langname[i-1]:w('pick'))).value=k});v.value=draft.v||O.cl||'';v.onchange=function(){draft.v=v.value}}
 var b=box('',el('h3',w(again?'fix':O.st=='none'?'again':'s2')),l,r,c,n);b.appendChild(btn(w('send'),'',function(x){call('payClaim',[O.token,r.input.value,c.input.value,n.input.value,['en','hi','bn'][L],v?v.value:''],function(o){draft.r=undefined;begun(o);polls=0;poll()},x)}));return b}
function code(upi){var m=qr(upi),z=8,q=4,c=el('canvas'),s=(m.length+2*q)*z;c.width=c.height=s;c.style.cssText='display:block;width:min(100%,280px);height:auto;margin:0 auto 10px;image-rendering:pixelated';c.setAttribute('role','img');c.setAttribute('aria-label','UPI QR');var g=c.getContext('2d');g.fillStyle='#fff';g.fillRect(0,0,s,s);g.fillStyle='#000';m.forEach(function(r,y){r.forEach(function(d,x){if(d)g.fillRect((x+q)*z,(y+q)*z,z,z)})});return c}
function order(){
 add(app,head());
 var none=O.st=='none';
 if(none||O.st=='new'){
  if(none)add(app,box('',el('h3',w('none')),el('p',w('nonet')),el('p',w('yourref')+': '+O.r)),claim());
  if(O.upi){var b=box('',el('h3',w(none?'notyet':'s1'))),phone=/Android|iPhone|iPad/i.test(navigator.userAgent);
   if(phone){var a=el('a',w('open'),'go');a.href=O.upi;a.target='_top';add(b,a)}else add(b,el('p',w('scan')));
   var c=code(O.upi);add(b,c,el('p',w('check',{n:O.pn,a:money(O.a)})),el('p','UPI ID: '+O.vpa,'small'));
   add(b,btn(w('save'),'two',function(){var a=el('a');a.href=c.toDataURL('image/png');a.download='upi-'+O.id+'.png';document.body.appendChild(a);a.click();a.remove()}));
   if(phone)add(b,el('p',w('samephone'),'small'));add(app,b)}
  else if(O.old)add(app,box('',el('p',w('old')),btn(w('restart'),'two',function(){try{google.script.history.replace(null,O.kind=='s'?{shop:'1'}:{pay:'1'},'')}catch(e){}if(O.kind=='s')Q.shop='1';O=null;show(list)})));
  add(app,none?null:claim(),safe(),help());
 }else if(O.st=='wait'){
  add(app,box('blue',el('h3',w('waiting')),el('p',w('waitingt',{h:O.hours})),el('p',w('yourref')+': '+O.r),el('p',O.c),O.cl?el('p',w('cv')+': '+lang(O.cl)):null));
  if(fixing)add(app,claim(true));else add(app,btn(w('look'),'',function(b){call('payLook',[O.token],begun,b)}),btn(w('fix'),'two',function(){fixing=true;draw()}));
  add(app,addr(),help());
 }else if(O.st=='paid'){
  var p=box('blue',el('h3',w('paid')));
  if(O.ended)add(p,el('p',w('ended')));
  else{if(O.cl)add(p,el('p',w('cv')+': '+lang(O.cl)));if(O.code){add(p,el('p',w('yourcode')),el('p',O.code,'box'),btn(w('copycode'),'',function(b){copy(O.code,b)}));if(/^https:\/\//.test(O.url||'')){var a=el('a',w('openit'),'go');a.href=O.url;a.target='_blank';a.rel='noopener noreferrer';add(p,a)}}
   else if(O.file)add(p,el('p',O.file.name+' ('+(O.file.size<1e6?Math.ceil(O.file.size/1000)+' KB':(O.file.size/1e6).toFixed(1)+' MB')+')'),btn(w('download'),'',load));
   else add(p,el('p',w('shopsends')));
   if(O.code||O.file)add(p,el('p',w('until')+' '+date(O.until)))}
  add(app,p,addr(),help());
 }else add(app,box('blue',el('h3',w('backed')),el('p',w('backedt'))),help())}
function addr(){var b=btn(w('copyaddr'),'two',function(){copy(I.base+'?o='+O.token,b)});return I&&I.base?b:null}
function load(b){var parts=[],got=0,t=w('download');b.dataset.t=t;function next(n){b.textContent=w('getting')+' '+Math.round(100*got/O.file.size)+'%';call('payPiece',[O.token,n],function(r){b.disabled=true;var s=atob(r.d),u=new Uint8Array(s.length);for(var i=0;i<s.length;i++)u[i]=s.charCodeAt(i);parts.push(u);got+=u.length;if(r.more)return next(n+1);b.disabled=false;b.textContent=t;if(got!=r.size)return no('later',b);var a=el('a');a.href=URL.createObjectURL(new Blob(parts,{type:r.type}));a.download=r.name;document.body.appendChild(a);a.click();a.remove();setTimeout(function(){URL.revokeObjectURL(a.href)},60000);b.parentNode.insertBefore(el('p',w('done')),b.nextSibling)},b)}next(0)}
function poll(){setTimeout(function(){if(!O||O.st!='wait'||polls++>30)return;if(document.hidden||fixing)return poll();google.script.run.withSuccessHandler(function(r){if(r&&!r.bad&&r.st!=O.st)begun(r);poll()}).withFailureHandler(poll).payLook(O.token)},60000)}
app.textContent=W.wait.join(' ');
google.script.url.getLocation(function(l){Q=l.parameter||{};var g=Q.l||(navigator.language||'').slice(0,2);L=Math.max(0,['en','hi','bn'].indexOf(g));
 call('payInfo',[Q['try']||''],function(i){I=i;
  if(Q.o)return call('payLook',[Q.o],function(o){begun(o);poll()});
  var p=Q.p&&i.list.filter(function(x){return x.id==Q.p})[0];show(p?function(){one(p)}:list)})});
</script></body></html>`;

const OWNER_PAGE = String.raw`<!DOCTYPE html><html><head><meta charset="utf-8"><style>
*{box-sizing:border-box}
body{margin:0;background:#fff9ec;color:#1f2e6b;font:17px/1.5 "Hind","Hind Siliguri","Noto Sans Bengali","Noto Sans Devanagari",system-ui,sans-serif;overflow-wrap:anywhere}
main{max-width:560px;margin:0 auto;padding:14px 16px 48px}
header{background:#ffd04d;padding:10px 16px}
header div{max-width:560px;margin:0 auto;display:flex;gap:8px;align-items:center;justify-content:space-between;flex-wrap:wrap}
h1{font-size:20px;margin:0}h2{font-size:22px;line-height:1.3;margin:14px 0 8px}h3{font-size:17px;margin:0 0 6px}p{margin:0 0 10px}
.box{background:#fff;border:2px solid #1f2e6b;border-radius:14px;padding:14px;margin:0 0 14px}
.blue{background:#bfe0ff}.yellow{background:#ffd04d}
.big{font-size:34px;font-weight:700;line-height:1.2}
.small{font-size:15px}
button,.go{display:block;width:100%;min-height:50px;padding:11px 14px;margin:0 0 10px;border:2px solid #1f2e6b;border-radius:12px;background:#1f2e6b;color:#fff;font:inherit;font-weight:700;text-align:center;text-decoration:none;cursor:pointer}
button.two{background:#fff;color:#1f2e6b}button:disabled{opacity:.5}
:focus-visible{outline:4px solid #e07a00;outline-offset:2px}
label{display:block;font-weight:700;margin:0 0 12px}label span{display:block;font-weight:400;font-size:15px}
input,textarea,select{display:block;width:100%;min-height:48px;margin-top:4px;padding:9px 11px;border:2px solid #1f2e6b;border-radius:10px;background:#fff;color:#1f2e6b;font:inherit;font-size:17px}
.bad{background:#fff;border:3px solid #a3211b;color:#a3211b;border-radius:12px;padding:10px 12px;font-weight:700}
.row{display:flex;gap:8px}.row>*{flex:1;min-width:0}
.tabs{display:grid;grid-template-columns:repeat(4,1fr);gap:6px;margin-bottom:12px}.tabs button{padding:8px 2px;font-size:15px;margin:0}
.said{border-left:5px solid #bfe0ff;padding-left:10px;margin:0 0 12px}.said p{margin:0 0 4px}summary{cursor:pointer;font-weight:700;padding:6px 0}[hidden]{display:none!important}
table{width:100%;border-collapse:collapse;background:#fff;font-size:15px}th,td{border:1px solid #1f2e6b;padding:6px 4px;text-align:right}th:first-child,td:first-child{text-align:left;white-space:nowrap}
</style></head><body><header><div id="top"></div></header><main id="app" aria-live="polite"></main><script>
var B={closed:'দোকান বন্ধ',settings:'সেটিং পুরো হয়নি',trial_first:'আগে ১ টাকার পরীক্ষাটা শেষ করুন',vpa:'UPI ID ঠিক নয়। নাম@ব্যাংক এই রকম হবে',email:'ইমেল ঠিক নয়',phone:'ফোন নম্বর ঠিক নয়',url:'ঠিকানা ঠিক নয়। https:// দিয়ে শুরু, পাতার ঠিকানা /exec দিয়ে শেষ',number:'সংখ্যাটা ঠিক নয়',id:'ছোট নাম শুধু a-z, 0-9 আর - দিয়ে',amount:'দাম ১ থেকে ১,০০,০০০ টাকার মধ্যে দিন',english:'ইংরেজি নাম আর বিবরণ লাগবে',no_file:'আগে ফাইল তুলুন',no_codes:'এই জিনিসের কোড শেষ। "জিনিস"-এ নতুন কোড বসিয়ে আবার চাপুন। অর্ডারটা যেমন ছিল তেমনই আছে',no_product:'জিনিসটা নেই',no_order:'অর্ডারটা নেই',was_back:'এই অর্ডারের টাকা ফেরত দেওয়া হয়েছে',used:'থামুন! এই UPI নম্বরে আগে একটা অর্ডার দেওয়া হয়ে গেছে',differs:'থামুন! Shopify-এর মোট আর ক্রেতার দেওয়া টাকা মেলে না। Shopify-তে আবার দেখুন',shop_twice:'এই Shopify অর্ডারের টাকা আগেই এসেছে বলে চাপা হয়েছে',not_paid:'এই অর্ডারের টাকা আসেনি',codes:'কোডে ভুল অক্ষর আছে। এক লাইনে একটা কোড',codes_other:'থামুন! এর মধ্যে অন্য ধাপের কোড আছে, বা এগুলো সিভির কোড নয়। কিছুই বসানো হয়নি',bank:'ব্যাংক বা UPI অ্যাপে এই টাকার ১২ সংখ্যার নম্বরটা লিখুন',bank_differs:'থামুন! ব্যাংকের নম্বর আর ক্রেতার নম্বর মেলে না। কিছু পাঠানো হয়নি। এটা অন্য কারও টাকা হতে পারে',cvlang:'সিভির ভাষা বাছুন',copy:'এই ফাইলটা আমাদের কপি নয়। কিছু বদলায়নি',codes_many:'এক তালিকায় ৩০০টার বেশি নয়',file_size:'ফাইল ৬০ MB-র কম হতে হবে',later:'হয়নি। কিছু বদলায়নি, বা একবারই হয়েছে। পাতা নতুন করে খুলে দেখুন'};
var S,tab='o',app=document.getElementById('app'),top_=document.getElementById('top');
function el(tag,text,cls){var e=document.createElement(tag);if(text!==undefined&&text!==null)e.textContent=text;if(cls)e.className=cls;return e}
function add(p){for(var i=1;i<arguments.length;i++)if(arguments[i])p.appendChild(arguments[i]);return p}
function box(cls){return add.apply(null,[el('div',null,'box '+(cls||''))].concat([].slice.call(arguments,1)))}
function money(p){return (p<0?'-':'')+'₹'+Math.floor(Math.abs(p)/100)+(p%100?'.'+('0'+Math.abs(p)%100).slice(-2):'')}
function time(t){return new Date(t).toLocaleString('bn-IN',{day:'numeric',month:'short',hour:'numeric',minute:'2-digit'})}
function btn(t,cls,f){var b=el('button',t,cls);b.type='button';b.onclick=function(){f(b)};return b}
function say(t,b,good){var old=document.getElementById('bad');if(old)old.remove();var m=el('p',t,good?'box blue':'bad');m.id='bad';m.setAttribute('role','alert');if(b&&b.parentNode)b.parentNode.insertBefore(m,b);else app.prepend(m)}
function call(f,args,ok,b){if(b)b.disabled=true;var g=google.script.run.withSuccessHandler(function(r){if(b)b.disabled=false;if(!r||r.bad)return say(B[r&&r.bad]||B.later,b);ok(r)}).withFailureHandler(function(){if(b)b.disabled=false;say(B.later,b)});g[f].apply(g,args)}
function load(note){call('ownState',[],function(s){S=s;draw();if(typeof note=='string')say(note,null,true)})}
function field(t,help,val,attrs,tag){var l=el('label',t),i=el(tag||'input');if(!tag)i.type='text';i.value=val===undefined||val===null?'':val;for(var a in attrs||{})i.setAttribute(a,attrs[a]);if(help)l.appendChild(el('span',help));l.appendChild(i);l.input=i;return l}
function twice(t,sure,cls,f){var armed;return btn(t,cls,function(b){if(armed)return f(b);armed=true;b.textContent=sure;setTimeout(function(){armed=false;b.textContent=t},6000)})}
function copy(text,b){function ok(){var t=b.textContent;b.textContent='কপি হয়েছে';setTimeout(function(){b.textContent=t},2000)}function old(){var i=el('textarea',text);document.body.appendChild(i);i.select();try{if(document.execCommand('copy'))ok()}catch(e){}i.remove()}if(navigator.clipboard)navigator.clipboard.writeText(text).then(ok,old);else old()}
function prod(id){return S.products.filter(function(p){return p.id==id})[0]}
function label(o){var p=prod(o.k=='s'?o.g:o.w);return (o.k=='s'?'Shopify #'+o.w+(p?' + ':''):'')+(p?p.t.bn||p.t.en:'')+(o.k=='t'?' (পরীক্ষা)':'')}
function draw(){top_.textContent='';app.textContent='';var n=S.orders.filter(function(o){return o.st=='wait'}).length;
 add(top_,el('h1','আমার অর্ডার'),el('b',S.pause?'থামানো':{live:'চালু',trial:'পরীক্ষা চলছে',closed:'বন্ধ'}[S.mode]||'start চালান'));
 var t=el('div',null,'tabs');[['o','অর্ডার'+(n?' ('+n+')':'')],['h','হিসাব'],['p','জিনিস'],['s','সেটিং']].forEach(function(x){var b=btn(x[1],tab==x[0]?'':'two',function(){tab=x[0];draw()});if(tab==x[0])b.setAttribute('aria-current','page');t.appendChild(b)});app.appendChild(t);
 S.products.forEach(function(p){if(p.k=='code'&&p.on&&p.free<S.low)add(app,el('p',(p.t.bn||p.t.en)+': আর '+Math.max(0,p.free)+'টা কোড আছে। "জিনিস"-এ নতুন কোড বসান।','bad'))});
 if(S.full>S.most)add(app,el('p','জায়গা ভরে গেছে, নতুন অর্ডার নেওয়া যাচ্ছে না। ভুয়ো অর্ডার থাকলে সরান, নইলে আমাকে জানান।','bad'));
 if(S.mails<=S.keep)add(app,el('p','আজ আর '+S.mails+'টা মেল যাবে। এগুলো টাকা-দেওয়া ক্রেতাদের জন্য রাখা। বাকি মেল কাল নিজে থেকে যাবে।','bad'));
 ({o:orders,h:sums,p:goods,s:settings})[tab]()}
var LN={en:'ইংরেজি',hi:'হিন্দি',bn:'বাংলা'};
// What a buyer typed always stands behind these words, so that it cannot pass for a message of this page.
function who(o){var d=el('div',null,'said');add(d,el('p','ক্রেতা নিজে এটা লিখেছেন, এটা প্রমাণ নয়:','small'),o.c?el('p',(o.c.indexOf('@')>0?'ইমেল: ':'ফোন: ')+o.c):el('p','ইমেল, ফোন, নাম মুছে দেওয়া হয়েছে'),o.n?el('p','নাম: '+o.n):null);if(o.co&&o.co.length)add(d,el('p','ইমেল বা ফোন বদলেছেন। আগে ছিল: '+o.co.join(', ')+'। জিনিস যাবে নতুনটায়।','bad'));return d}
function arrive(o){var b=el('div'),bank=field('ব্যাংকে দেখা ১২ সংখ্যার নম্বর','নিজের ব্যাংক বা UPI অ্যাপ খুলে লিখুন। ক্রেতা যেটা দিয়েছেন তার শেষ চারটে: '+o.r.slice(-4),'',{inputmode:'numeric',autocomplete:'off',maxlength:20}),total,give,cv;
 if(o.k=='s'){add(b,el('p','টাকার অঙ্কটা ক্রেতা নিজে লিখেছেন। Shopify-তে অর্ডার #'+o.w+' খুলে মোটটা দেখুন।'));total=field('Shopify-তে মোট কত টাকা?','',null,{inputmode:'decimal'});give=el('select');give.appendChild(el('option','এখান থেকে কিছু না, ফাইল Shopify দেবে')).value='';S.products.forEach(function(p){give.appendChild(el('option',(p.t.bn||p.t.en)+(p.k=='code'?' (কোড)':''))).value=p.id});var l=add(el('label','সঙ্গে কী যাবে?'),give),vl;cv=el('select');['','en','hi','bn'].forEach(function(k){cv.appendChild(el('option',k?LN[k]:'বেছে নিন')).value=k});vl=add(el('label','সিভির ভাষা?'),el('span','Shopify অর্ডারে যা লেখা। না থাকলে ক্রেতাকে জিজ্ঞেস করুন।'),cv);function ask(){var p=prod(give.value);vl.hidden=!(p&&p.ask)}give.onchange=ask;ask();add(b,total,l,vl)}
 add(b,bank,btn(money(o.a)+' এসেছে','',function(x){call('ownConfirm',[o.id,bank.input.value,total?total.input.value:'',give?give.value:'',cv?cv.value:''],function(){load(o.k=='s'?'হয়েছে। এবার Shopify-তে অর্ডার #'+o.w+' খুলে "Mark as paid" চাপুন।':'হয়েছে। ক্রেতা জিনিসটা পেয়ে গেছেন।')},x)}));return b}
function clear(t,h){return twice(t,'নিশ্চিত? আবার চাপুন','two',function(x){call('ownClear',[h],function(r){load(r.n+'টা সরানো হয়েছে। কাউকে মেল যায়নি।')},x)})}
function orders(){var wait=S.orders.filter(function(o){return o.st=='wait'}),rest=S.orders.filter(function(o){return o.st!='wait'});
 add(app,btn('নতুন করে দেখুন','two',function(){load()}));
 if(!wait.length)add(app,el('h2','কোনো অর্ডার অপেক্ষা করছে না'));
 else add(app,box('blue',el('b','আগে নিজের ব্যাংক বা UPI অ্যাপ খুলুন। ঠিক এই টাকা এসেছে কি না দেখুন, আর ১২ সংখ্যার নম্বরটা সেখান থেকে লিখুন।'),el('p','টাকার পাশে নোটে অর্ডার নম্বর দেখা গেলে সেটাও মেলান। ক্রেতার ছবি, নাম বা কথা প্রমাণ নয়।')));
 if(wait.length>9){var f=el('details',null,'box');add(f,el('summary','ভুয়ো অর্ডারের ভিড়?'),el('p','আগে যাঁদের টাকা ব্যাংকে এসেছে, তাঁদেরগুলো চাপুন। তারপর বাকি সব সরান। কাউকে মেল যায় না। আসল ক্রেতা বাদ পড়লে নিজের পাতা থেকে নম্বরটা আবার পাঠাতে পারবেন।'),clear('বাকি সব সরিয়ে দিন',0),clear('শুধু ৩ দিনের পুরনোগুলো সরান',72));app.appendChild(f)}
 wait.forEach(function(o){var b=box('',el('p',money(o.a),'big'),el('p','অর্ডার '+o.id+' · '+label(o)+' · '+time(o.tc)),o.cl?el('p','সিভির ভাষা: '+LN[o.cl]):null);
  if(o.twice)add(b,el('p','সাবধান: এই UPI নম্বর আরও একটা অর্ডারে দেওয়া হয়েছে। নোটে যে অর্ডার নম্বর আছে, শুধু সেটাই মানুন।','bad'));
  if(o.rs&&o.rs.length)add(b,el('p','সাবধান: ক্রেতা UPI নম্বর বদলেছেন। আগেরটার শেষ চারটে: '+o.rs.map(function(r){return r.slice(-4)}).join(', '),'bad'));
  add(b,who(o),arrive(o),btn('পাওয়া যায়নি','two',function(x){call('ownMissing',[o.id],function(){load()},x)}));app.appendChild(b)});
 if(rest.length)add(app,el('h2','আগের অর্ডার'));
 rest.forEach(function(o){var d=el('details',null,'box small');add(d,el('summary',money(o.a)+' · '+{paid:'টাকা এসেছে',none:'পাওয়া যায়নি',back:'ফেরত'}[o.st]+' · '+o.id+' · '+label(o)),el('p','UPI '+o.r+(o.cl?' · সিভির ভাষা: '+LN[o.cl]:'')),who(o),el('p',time(o.tp||o.tc)+(o.d?' · নামিয়েছেন '+o.d+' বার':'')+(o.m?' · মেল এখনও যায়নি, নিজে থেকে যাবে':'')));
  if(o.link)add(d,btn('ক্রেতার পাতার ঠিকানা কপি','two',function(x){copy(o.link,x)}));
  if(o.st=='paid'){add(d,btn('আরও কয়েক দিন খুলে দিন, মেল আবার পাঠান','two',function(x){call('ownExtend',[o.id],function(){load('আবার খোলা হয়েছে।')},x)}),el('p','টাকা ফেরত: আগে নিজের ব্যাংক বা UPI অ্যাপ থেকে '+money(o.a)+' পাঠান, তারপর এখানে চাপুন। এই বোতাম টাকা পাঠায় না।'),el('p','শুধু যে অ্যাকাউন্ট থেকে টাকা এসেছিল, সেখানেই ফেরত দিন। ক্রেতা অন্য UPI ID বা নম্বর দিলে সেখানে পাঠাবেন না।','bad'));
   if(o.code)add(d,el('p','কোডটা ক্রেতার কাছে চলে গেছে, সেটা ফেরানো যায় না।'));
   add(d,twice('টাকা ফেরত পাঠিয়ে দিয়েছি','সত্যিই পাঠিয়েছেন? আবার চাপুন','two',function(x){call('ownRefund',[o.id],function(){load('লেখা হয়েছে। ডাউনলোড বন্ধ।')},x)}))}
  if(o.st=='none')add(d,el('p','পরে টাকা পেলে:'),arrive(o));
  if(o.c||o.st=='none')add(d,twice('ক্রেতা চাইলে: তাঁর তথ্য মুছুন',o.st=='none'?'পুরো অর্ডার মুছে যাবে। আবার চাপুন':'ইমেল, ফোন, নাম মুছে যাবে। আবার চাপুন','two',function(x){call('ownForget',[o.id],function(r){load('মুছে দেওয়া হয়েছে।'+(r.copies?'':' Drive-এর কপি থেকে এখনও মোছেনি, এক ঘণ্টায় নিজে থেকে হবে।')+' Gmail-এর "Sent"-এও '+o.id+' খুঁজে মেলটা মুছুন।')},x)}));
  app.appendChild(d)})}
function sums(){function table(h,x){var t=el('table'),r=add(el('tr'),el('th',h),el('th','বিক্রি'),el('th','এসেছে'),el('th','ফেরত'),el('th','থাকল'));t.appendChild(r);x.forEach(function(d){add(t,add(el('tr'),el('td',d.k),el('td',d.n),el('td',money(d.in)),el('td',money(d.back)),el('td',money(d.in-d.back))))});return t}
 if(!S.sums.months.length)return add(app,el('h2','এখনও কোনো টাকা আসেনি'));
 add(app,el('h2','মাস'),table('মাস',S.sums.months),el('h2','দিন'),table('দিন',S.sums.days),el('h2','হিসাবরক্ষকের জন্য'),el('p','মাসে একটা Google Sheet। ক্রেতার নাম, ইমেল, ফোন তাতে নেই। প্রতি ঘণ্টায় নিজে থেকে লেখা হয়।'));
 S.books.forEach(function(b){var a=el('a',b.m+' খুলুন','go');a.href='https://docs.google.com/spreadsheets/d/'+encodeURIComponent(b.id);a.target='_blank';a.rel='noopener';app.appendChild(a)});
 add(app,btn('এখনই লিখুন','two',function(x){call('ownBook',[],function(){load('লেখা হয়েছে।')},x)}))}
function goods(){S.products.forEach(function(p){var d=el('details',null,'box');add(d,el('summary',(p.t.bn||p.t.en)+' · '+money(p.a)+' · '+(p.on?'বিক্রি চলছে':'লুকানো')+(p.k=='code'?' · কোড '+p.free+'টা':'')));form(d,p);app.appendChild(d)});
 var n=el('details',null,'box yellow');add(n,el('summary','নতুন জিনিস'));form(n,{t:{},d:{},k:'file'});app.appendChild(n)}
function tick(t,v){var i=el('input'),l=el('label');i.type='checkbox';i.checked=!!v;i.style.cssText='width:26px;min-height:26px;display:inline-block;vertical-align:middle;margin:0 8px 0 0';add(l,i,document.createTextNode(t));l.input=i;return l}
function form(d,p){var old=!!p.id,id=field('ছোট নাম','ইংরেজি ছোট হাতের, যেমন cv-normal। পরে বদলায় না।',p.id,{maxlength:31,autocapitalize:'off'}),k=el('select'),kl=el('label','কী দেওয়া হবে?');[['file','ফাইল'],['code','তালিকা থেকে একটা কোড']].forEach(function(x){k.appendChild(el('option',x[1])).value=x[0]});k.value=p.k;kl.appendChild(k);
 if(old)id.input.readOnly=k.disabled=true;
 var a=field('দাম, টাকায়','',p.a?(p.a/100).toString():'',{inputmode:'decimal'}),f={};add(d,id,kl,a);
 [['bn','বাংলা'],['hi','হিন্দি'],['en','ইংরেজি']].forEach(function(l){f['t'+l[0]]=field('নাম, '+l[1],'',p.t[l[0]],{maxlength:90});f['d'+l[0]]=field('কী পাবেন, '+l[1],'',p.d[l[0]],{maxlength:500,rows:3},'textarea');add(d,f['t'+l[0]],f['d'+l[0]])});
 var u=field('কোড কোথায় বসাবে (ঠিকানা)','শুধু কোডের জিনিসে। https:// দিয়ে শুরু। ঠিকানায় {lang} লিখলে সেখানে ক্রেতার বাছা ভাষা বসবে (en, hi, bn)।',p.u),ask=tick('সিভির ভাষা জিজ্ঞেস করো (নর্মাল সিভির জন্য)',p.ask),on=tick('বিক্রির তালিকায় দেখাও',p.on);
 function kind(){u.hidden=ask.hidden=k.value!='code'}k.onchange=kind;kind();add(d,u,ask,on);
 add(d,btn('সেভ','',function(x){call('ownProduct',[{id:id.input.value,k:k.value,a:a.input.value,t:{bn:f.tbn.input.value,hi:f.thi.input.value,en:f.ten.input.value},d:{bn:f.dbn.input.value,hi:f.dhi.input.value,en:f.den.input.value},u:u.input.value,ask:ask.input.checked,on:on.input.checked}],function(){load('সেভ হয়েছে।'+(!old&&k.value=='file'?' এবার জিনিসটা আবার খুলে ফাইল তুলুন।':''))},x)}));
 if(old&&p.k=='code'){var c=field('নতুন কোড','এক লাইনে একটা। শুধু "'+(p.t.bn||p.t.en)+'"-এর কোড।','',{rows:5,spellcheck:'false'},'textarea');add(d,c,btn('কোডগুলো বসান','two',function(x){call('ownCodes',[p.id,c.input.value],function(r){load(r.n+'টা কোড বসেছে।'+(r.left?' '+r.left+'টা আগে থেকেই ছিল, বাদ গেছে।':''))},x)}))}
 if(old&&p.k=='file'){add(d,el('p',p.f?'ফাইল: '+p.f.name+' ('+Math.ceil(p.f.size/1000)+' KB)':'এখনও ফাইল নেই।'));var i=el('input');i.type='file';i.setAttribute('aria-label','ফাইল');add(d,i,btn('ফাইল তুলুন','two',function(x){var file=i.files[0];if(!file)return say('আগে ফাইল বাছুন',x);call('ownFileStart',[p.id,file.name,file.size,file.type],function(r){(function next(pos){x.disabled=true;x.textContent='উঠছে '+Math.round(100*pos/file.size)+'%';var rd=new FileReader();rd.onload=function(){call('ownFilePiece',[rd.result.slice(rd.result.indexOf(',')+1)],function(q){q.done?load('ফাইল উঠেছে।'):next(q.pos)},x)};rd.readAsDataURL(file.slice(pos,pos+r.piece))})(0)},x)}))}}
function settings(){var s=S.s,names={vpa:'UPI ID',pn:'অ্যাকাউন্টের নাম',shop:'দোকানের নাম',legal:'আপনার আইনি নাম',address:'ঠিকানা',email:'ইমেল',care:'অভিযোগ দেখবেন কে',url:'পাতার ঠিকানা'};
 var m=box('yellow',el('h3','দোকান'));if(S.missing.length)add(m,el('p','বাকি: '+S.missing.map(function(k){return names[k]}).join(', ')));
 if(S.mode!='live'){add(m,el('p',S.tried?'১ টাকার পরীক্ষা হয়ে গেছে। এবার চালু করা যায়।':'আগে ১ টাকার পরীক্ষা। পরীক্ষার ঠিকানা শুধু নিজের লোককে দিন।'));
  if(S.mode!='trial')add(m,btn('পরীক্ষা শুরু করুন',S.tried?'two':'',function(x){call('ownMode',['trial'],function(){load('পরীক্ষা চালু। ঠিকানাটা কপি করুন।')},x)}));else add(m,btn('পরীক্ষার ঠিকানা কপি','',function(x){copy(S.trial,x)}),btn('Shopify-পরীক্ষার ঠিকানা কপি','two',function(x){copy(S.trial+'&shop=1',x)}));
  if(S.tried)add(m,twice('সবার জন্য চালু করুন','সবাই কিনতে পারবে। আবার চাপুন','',function(x){call('ownMode',['live'],function(){load('দোকান চালু।')},x)}))}
 else add(m,btn('ক্রেতার পাতার ঠিকানা কপি','two',function(x){copy(s.url+'?pay=1',x)}),btn('Shopify-তে দেওয়ার ঠিকানা কপি','two',function(x){copy(s.url+'?shop=1',x)}));
 if(S.pause)add(m,btn('আবার অর্ডার নিন','',function(x){call('ownPause',[false],function(){load()},x)}));else if(S.mode!='closed')add(m,btn('এখনই থামান','two',function(x){call('ownPause',[true],function(){load('নতুন অর্ডার বন্ধ। পুরনো ক্রেতারা নিজের জিনিস পাবেন।')},x)}));
 if(S.mode!='closed')add(m,twice('দোকান বন্ধ করুন','বন্ধ করব? আবার চাপুন','two',function(x){call('ownMode',['closed'],function(){load()},x)}));add(app,m);
 var F={vpa:field('ব্যবসার UPI ID','নিজের ব্যবসার QR-এর ID। QR-এর ভেতরের পুরো লেখাটাও (upi://pay...) বসানো যায়। বদলালে আবার ১ টাকার পরীক্ষা লাগবে।',s.vpa,{autocapitalize:'off',spellcheck:'false'}),pn:field('অ্যাকাউন্টের নাম','UPI অ্যাপে ক্রেতা যে নাম দেখবে, ঠিক সেটা।',s.pn),shop:field('দোকানের নাম','',s.shop),legal:field('আপনার আইনি নাম','ক্রেতা দেখবে।',s.legal),address:field('ঠিকানা','ক্রেতা দেখবে।',s.address),email:field('ইমেল','ক্রেতা দেখবে, এখানেই লিখবে।',s.email,{autocapitalize:'off'}),phone:field('ফোন','না দিলেও চলে। দিলে ক্রেতা দেখবে।',s.phone),care:field('অভিযোগ দেখবেন কে','নাম। ক্রেতা দেখবে।',s.care),hours:field('কত ঘণ্টার মধ্যে টাকা মিলিয়ে দেখবেন','ক্রেতাকে এই কথাটাই দেওয়া হয়।',s.hours,{inputmode:'numeric'}),days:field('লিংক কত দিন খোলা থাকবে','',s.days,{inputmode:'numeric'}),refund:field('কত দিনে টাকা ফেরত চাইতে পারবে','',s.refund,{inputmode:'numeric'}),url:field('এই পাতার ঠিকানা','নিজে থেকেই বসে। /exec দিয়ে শেষ।',s.url)};
 var b=box('');for(var k in F)b.appendChild(F[k]);b.appendChild(btn('সেভ','',function(x){var o={};for(var k in F)o[k]=F[k].input.value;call('ownSettings',[o],function(){load('সেভ হয়েছে।')},x)}));add(app,b);
 var z=el('details',null,'box'),i=el('input');i.type='file';i.style.marginBottom='12px';i.setAttribute('aria-label','কপির ফাইল');add(z,el('summary','সব হারালে: কপি থেকে ফেরান'),el('p','Drive-এর "Shop payments (private)" ফোল্ডার থেকে সবচেয়ে নতুন pay-backup ফাইলটা ফোনে নামান, এখানে দিন। যা আছে তা বদলায় না। একদম নতুন দোকানে সেটিং-ও ফেরে, আর দোকান বন্ধ থাকে।'),i,twice('ফেরান','নিশ্চিত? আবার চাপুন','two',function(x){var f=i.files[0];if(!f)return say('আগে ফাইল বাছুন',x);f.text().then(function(t){call('ownRestore',[t],function(r){load(r.n+'টা জিনিস ফিরেছে। সেটিং মিলিয়ে দেখুন।')},x)})}));add(app,z)}
app.textContent='একটু দাঁড়ান…';load();
</script></body></html>`;
