// node test_pay.js     The pay tool against stand-in Google servers. No network, no account, no money.
'use strict';
const fs = require('fs'), vm = require('vm'), crypto = require('crypto'), path = require('path'), assert = require('assert'), {test} = require('node:test');
const CODE = fs.readFileSync(process.env.PAY_CODE || path.join(__dirname, 'Code.gs'), 'utf8');  // PAY_CODE: another version, to see which tests it fails
// The pieces of a file are made small here, so that the tests are quick.
const FAST = CODE.replace('PIECE = 3 * 1024 * 1024', 'PIECE = 200 * 1024').replace('UP = 4 * 1024 * 1024', 'UP = 256 * 1024');
const OWNER = 'owner@example.test', KEY = 'ya29.very-secret-key', DAY = 864e5, VPA = 'TESTONLY@TESTBANK', URL_ = 'https://script.google.com/macros/s/TEST/exec';
const signed = b => [...b].map(x => x > 127 ? x - 256 : x), json = x => x === undefined ? x : JSON.parse(JSON.stringify(x));
class Killed extends Error {}

function world() {
  const W = {props: {}, files: {}, sessions: {}, mails: [], logs: [], triggers: [], time: Date.parse('2027-01-02T06:00:00Z'), visitor: OWNER, quota: 100, lock: false, steps: 0, n: 0};
  const step = () => { W.steps++; if (W.dead) throw new Killed('killed'); if (W.killAt === W.steps) { W.dead = true; throw new Killed('killed'); } };
  const blob = d => ({getBytes: () => signed(Buffer.from(d)), data: Buffer.from(d)});
  const reply = (s, body, h = {}) => ({getResponseCode: () => s, getHeaders: () => h, getContentText: () => Buffer.isBuffer(body) ? body.toString() : JSON.stringify(body || {}), getBlob: () => blob(body)});
  const google = (m, url, q) => {
    const u = new URL(url), p = u.pathname, H = q.headers, id = p.split('/').pop();
    if (W.fail) return reply(W.fail, {error: {message: KEY}});
    if (p === '/drive/v3/files' && m === 'get') return reply(200, {files: Object.entries(W.files).filter(([, f]) => /^pay-backup-/.test(f.name)).map(([id]) => ({id})).reverse()});
    if (p === '/drive/v3/files' && m === 'post') { const f = 'folder' + ++W.n; W.files[f] = {data: Buffer.alloc(0)}; return reply(200, {id: f}); }
    if (p === '/upload/drive/v3/files' && m === 'post' && u.searchParams.get('uploadType') === 'resumable') { const s = 's' + ++W.n; W.sessions[s] = {size: +H['X-Upload-Content-Length'], got: []}; return reply(200, '', {Location: 'https://www.googleapis.com/upload/drive/v3/files?uploadType=resumable&upload_id=' + s}); }
    if (p === '/upload/drive/v3/files' && m === 'put') {
      const s = W.sessions[u.searchParams.get('upload_id')]; s.got.push(q.payload.data);
      const d = Buffer.concat(s.got);
      if (d.length < s.size) { assert.equal(d.length % 262144, 0); return reply(308, ''); }
      const f = 'file' + ++W.n; W.files[f] = {data: d}; return reply(200, {id: f, size: String(d.length)});
    }
    if (p.startsWith('/upload/drive/v3/files')) {  // multipart
      const parts = q.payload.data.toString().split(/\r\n\r\n/), meta = JSON.parse(parts[1].split('\r\n--')[0]), text = parts.slice(2).join('\r\n\r\n').split('\r\n--')[0], f = m === 'patch' ? id : 'sheet' + ++W.n;
      W.files[f] = {...W.files[f], ...meta, data: Buffer.from(text)};
      return reply(200, {id: f});
    }
    if (!W.files[id]) return reply(404, {});
    if (u.searchParams.get('alt') !== 'media') return reply(200, {id, trashed: false});
    if (!H.Range) return reply(200, W.files[id].data);
    const [, a, b] = /bytes=(\d+)-(\d+)/.exec(H.Range).map(Number);
    return reply(206, W.files[id].data.subarray(a, b + 1));
  };
  const C = {
    console: {log: x => W.logs.push(String(x))},
    UrlFetchApp: {fetch: (url, q) => { step(); assert(url.startsWith('https://www.googleapis.com/')); assert.equal(q.followRedirects, false); return google(q.method, url, q); }},
    PropertiesService: {getScriptProperties: () => ({
      getProperty: k => (k in W.props ? W.props[k] : null), getProperties: () => ({...W.props}), deleteProperty: k => { step(); delete W.props[k]; },
      setProperties: x => { step(); for (const k in x) { assert(typeof x[k] === 'string' && Buffer.byteLength(x[k]) <= 9216); W.props[k] = x[k]; } },
      setProperty: (k, v) => { step(); assert(Buffer.byteLength(v) <= 9216, 'over 9 KB: ' + k); W.props[k] = v; if (W.hook) { const h = W.hook; W.hook = null; h(k); } }})},
    LockService: {getScriptLock: () => ({tryLock: () => W.lock ? false : (W.lock = true), releaseLock: () => { W.lock = false; }})},
    ScriptApp: {getOAuthToken: () => KEY, getService: () => ({getUrl: () => URL_}), getProjectTriggers: () => W.triggers, newTrigger: f => ({timeBased: () => ({everyHours: () => ({create: () => W.triggers.push({getHandlerFunction: () => f})})})}), deleteTrigger: t => { W.triggers = W.triggers.filter(x => x !== t); }},
    Session: {getEffectiveUser: () => ({getEmail: () => OWNER}), getActiveUser: () => ({getEmail: () => W.visitor})},
    HtmlService: {createHtmlOutput: h => ({setTitle() { return this; }, addMetaTag() { return this; }, html: h})},
    MailApp: {getRemainingDailyQuota: () => W.quota, sendEmail: m => { step(); if (W.mailDown) throw new Error('no ' + m.to); assert(W.quota-- > 0); W.mails.push(m); }},
    Utilities: {DigestAlgorithm: {SHA_256: 1}, Charset: {UTF_8: 1}, getUuid: () => crypto.randomUUID(), computeDigest: (a, t) => signed(crypto.createHash('sha256').update(t).digest()), computeHmacSha256Signature: (t, k) => signed(crypto.createHmac('sha256', k).update(t).digest()), base64Encode: b => Buffer.from(b).toString('base64'), base64Decode: t => signed(Buffer.from(t, 'base64')), newBlob: d => blob(d)},
  };
  vm.createContext(C);
  vm.runInContext(FAST, C);
  C.now_ = () => W.time;
  W.C = C;
  W.as = (who, f) => { const was = W.visitor; W.visitor = who; try { return json(f()); } finally { W.visitor = was; } };
  W.own = (f, ...a) => W.as(OWNER, () => C[f](...a));
  W.press = (o, ...a) => W.own('ownConfirm', o.id, (W.order(o.id) || {}).r, ...a);  // the owner types the number that the order holds
  W.pub = (f, ...a) => W.as('', () => C[f](...a));
  W.order = id => JSON.parse(W.props['o:' + id] || 'null');
  W.buy = (p = 'book', ref = W.ref(), who = 'buyer@example.test') => { const o = W.pub('payStart', 'p', p, '', ''); assert(!o.bad, o.bad); return {...o, ref, r: W.pub('payClaim', o.token, ref, who, 'Asha', 'en', 'hi')}; };
  W.ref = () => String(412345670000 + ++W.n);
  W.buyers = () => W.mails.filter(m => m.to !== OWNER);
  W.tick = () => { W.time += 3600e3; W.as('', () => (C.tick(), 1)); };
  W.restart = () => { W.dead = false; W.killAt = 0; W.lock = false; };
  return W;
}
const SET = {vpa: VPA, pn: 'Test Shop & Co', shop: 'Test Shop', legal: 'Test Person', address: 'Test Street', email: 'shop@example.test', phone: '', care: 'Test Person', hours: 24, days: 7, refund: 7};
const words = x => ({en: x, hi: x, bn: x}), CV = {'cv-normal': ['19', 1], 'cv-premium': ['49', 2], 'cv-best': ['99', 3]};
// Built like those of the CV maker, with a false signature: kind 2, number, made, start by, step, days.
const cvCode = (step, i, last = Date.parse('2027-06-30') / DAY) => {
  const b = Buffer.alloc(75, step * 7 + i % 200), abc = '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz';
  b[0] = 2; b.writeUInt32BE(i + 1, 1); b.writeUInt16BE(20820, 5); b.writeUInt16BE(last, 7); b[9] = step; b[10] = 7;
  let x = BigInt('0x' + b.toString('hex')), t = '';
  for (let j = 0; j < 103; j++) { t = abc[Number(x % 58n)] + t; x /= 58n; }
  return 'CV' + t;
};
const stepOf = (W, c) => (W.C.cv_(c) || {}).step;
const codes = (step, n, from = 0, last) => Array.from({length: n}, (_, i) => cvCode(step, from + i, last)).join('\n');
function shop(n = 12) {
  const W = world();
  W.own('start');
  assert.deepEqual(W.own('ownSettings', SET), {ok: 1, missing: ['url']});
  W.own('ownState');
  W.own('ownProduct', {id: 'book', k: 'file', a: '99', t: words('Book'), d: words('A book')});
  const data = crypto.randomBytes(500 * 1024 + 77);
  const s = W.own('ownFileStart', 'book', 'book.pdf', data.length, 'application/pdf');
  for (let i = 0; i < data.length; i += s.piece) assert(W.own('ownFilePiece', data.subarray(i, i + s.piece).toString('base64')).ok);
  W.data = data;
  W.own('ownProduct', {id: 'book', k: 'file', a: '99', t: words('Book'), d: words('A book'), on: true});
  for (const id in CV) {
    assert(W.own('ownProduct', {id, k: 'code', a: CV[id][0], t: words(id), d: words('CV'), on: true, u: 'https://example.test/cv?l={lang}', ask: id === 'cv-normal'}).ok);
    assert.equal(W.own('ownCodes', id, codes(CV[id][1], n)).n, n);
  }
  assert(W.own('ownMode', 'trial').ok);
  W.props.tried = '1';
  assert(W.own('ownMode', 'live').ok);
  return W;
}
const load = (W, token) => { const out = []; for (let n = 0; ; n++) { const r = W.pub('payPiece', token, n); if (r.bad) return r; out.push(Buffer.from(r.d, 'base64')); if (!r.more) return Buffer.concat(out); } };

test('paid: file reaches the buyer only after the owner pressed', () => {
  const W = shop(), b = W.buy();
  assert.equal(b.r.st, 'wait');
  assert.equal(load(W, b.token).bad, 'not_paid');
  assert(!JSON.stringify(W.pub('payLook', b.token)).includes('book.pdf'));
  assert.equal(W.buyers().length, 0);
  assert(W.press(b).ok);
  assert(load(W, b.token).equals(W.data));
  assert.equal(W.buyers().length, 1);
  assert(W.buyers()[0].body.includes(b.token));
  W.time += 8 * DAY;
  assert.equal(load(W, b.token).bad, 'ended');
  W.own('ownExtend', b.id);
  assert(load(W, b.token).equals(W.data));
});

test('the address of the UPI payment', () => {
  const W = shop(), u = new URL(W.pub('payStart', 'p', 'cv-normal', '', '').upi.replace('upi://pay', 'https://x.test/'));
  assert.deepEqual([...u.searchParams.keys()], ['pa', 'pn', 'tr', 'tn', 'am', 'cu']);
  assert.equal(u.searchParams.get('am'), '19.00');
  assert.equal(u.searchParams.get('pa'), VPA);
  assert.equal(u.searchParams.get('pn'), 'Test Shop & Co');
  W.own('ownSettings', {...SET, vpa: 'upi://pay?pa=OTHERONLY@TESTBANK&pn=Other+Name&mc=5815&sign=abc', pn: ''});
  const s = W.own('ownState');
  assert.deepEqual([s.s.vpa, s.s.pn, s.s.mc], ['OTHERONLY@TESTBANK', 'Other Name', '5815']);
  assert.equal(s.mode, 'closed', 'a new place for the money needs a new trial');
  assert.equal(W.own('ownMode', 'live').bad, 'trial_first');
});

test('changed price, changed order number, guessed order page', () => {
  const W = shop(), o = W.pub('payStart', 'p', 'book', '1', ''), x = o.token.split('.');
  assert.equal(o.a, 9900, 'a price from the browser is not read');
  for (const t of [[x[0], x[1], x[2], '100', x[4], x[5]], ['AAAAAAAAA', ...x.slice(1)], [x[0], 's', ...x.slice(2)], [x[0], x[1], 'cv-best', ...x.slice(3)], [...x.slice(0, 4), '9999999999', x[5]], [...x.slice(0, 5), ''], [...x.slice(0, 5), x[5].slice(0, 39)], [...x.slice(0, 5), x[5] + '0'], x.slice(0, 5), [x[0]]].map(a => a.join('.')).concat('', null, undefined, {}, [], 5, 'x'.repeat(5000)))
    for (const f of ['payLook', 'payClaim', 'payPiece']) assert.equal(W.pub(f, t, f === 'payPiece' ? 0 : '412345678901', 'a@example.test', '').bad, 'no_order');
  assert.equal(W.pub('payStart', 'p', 'nothing', '', '').bad, 'no_product');
  assert.equal(W.pub('payStart', 'p', '__proto__', '', '').bad, 'no_product');
  assert.equal(W.pub('payStart', 't', 'book', '', '').bad, 'no_product');
});

test('the same reference number twice', () => {
  const W = shop(), a = W.buy('book', '412345678901', 'thief@example.test'), b = W.buy('book', '412345678901');
  assert.equal(b.r.st, 'wait', 'the true buyer is not turned away by somebody who was quicker');
  assert(W.own('ownState').orders.every(o => o.twice));
  assert(W.press(b).ok);
  assert.equal(W.press(a).bad, 'used');
  assert.equal(W.pub('payLook', a.token).st, 'wait');
  assert.equal(W.buy('book', '412345678901', 'c@example.test').r.bad, 'used');
  W.own('ownRefund', b.id);
  assert.equal(W.press(a).bad, 'used', 'also after a refund');
});

test('false reference numbers', () => {
  const W = shop(), o = W.pub('payStart', 'p', 'book', '', '');
  for (const r of ['', '123', '4123456789012', 'abcdefghijkl', '000000000000', '41234567890a', null, {}, [412345678901], '412345678901\n1']) assert.equal(W.pub('payClaim', o.token, r, 'a@example.test', '').bad, 'ref', String(r));
  assert.equal(W.pub('payClaim', o.token, '৪১২৩ ৪৫৬৭ ৮৯০১', 'a@example.test', '', 'bn').r, '412345678901');
  assert(W.own('ownMissing', o.id).ok);
  assert.equal(W.pub('payLook', o.token).st, 'none');
  assert.equal(load(W, o.token).bad, 'not_paid');
  for (let i = 0; i < 4; i++) { W.time += 60e3; assert.equal(W.pub('payClaim', o.token, W.ref(), 'a@example.test', '').st, 'wait'); W.own('ownMissing', o.id); }
  W.time += 60e3;
  assert.equal(W.pub('payClaim', o.token, W.ref(), 'a@example.test', '').bad, 'tries');
  assert.equal(W.buyers().length, 1, 'one "not found" mail for an order, not five');
});

test('pressed twice', () => {
  const W = shop(), b = W.buy('cv-best');
  assert.equal(W.pub('payClaim', b.token, b.ref, 'buyer@example.test', 'Asha').st, 'wait');
  assert.equal(Object.keys(W.props).filter(k => k.startsWith('o:')).length, 1);
  W.press(b);
  const code = W.order(b.id).x;
  assert.deepEqual(W.press(b), {ok: 1, again: true});
  assert.equal(W.order(b.id).x, code);
  assert.equal(W.buyers().length, 1);
  assert.equal(W.pub('payClaim', b.token, W.ref(), 'other@example.test', '').c, 'buyer@example.test', 'a paid order cannot be sent to somebody else');
  W.own('ownRefund', b.id);
  W.own('ownRefund', b.id);
  assert.equal(W.buyers().length, 2);
});

test('two presses and two orders at the same moment', () => {
  const W = shop(), a = W.buy('cv-best'), b = W.buy('cv-best');
  let inner;
  W.hook = () => { inner = W.press(b); };
  assert(W.press(a).ok);
  assert.equal(inner.bad, 'later', 'the second waits for the lock');
  assert(W.press(b).ok);
  assert.notEqual(W.order(a.id).x, W.order(b.id).x);
});

test('CV codes: three steps, three lists', () => {
  const W = shop();
  for (const id in CV) {
    const b = W.buy(id);
    assert.equal(b.a, CV[id][0] * 100);
    W.press(b);
    assert.equal(stepOf(W, W.order(b.id).x), CV[id][1], 'only from the list of the product that was paid');
    assert.equal(W.pub('payLook', b.token).code, W.order(b.id).x);
  }
  assert.equal(W.own('ownCodes', 'cv-best', codes(1, 2, 100)).bad, 'codes_other');
  assert.equal(W.own('ownCodes', 'cv-best', 'SOME-OTHER-CODE').bad, 'codes_other');
  assert.deepEqual(W.own('ownCodes', 'cv-best', codes(3, 12)), {ok: 1, n: 0, left: 12}, 'a sold code never comes back');
  W.own('ownProduct', {id: 'other', k: 'code', a: '9', t: words('x'), d: words('x')});
  assert.equal(W.own('ownCodes', 'other', codes(3, 1, 200)).bad, 'codes_other');
  W.own('ownCodes', 'cv-best', codes(3, 1, 300, 20845));  // can be started until 2027-01-27
  assert.equal(W.own('ownState').products.find(p => p.id === 'cv-best').free, 12);
  W.time += 20 * DAY;
  assert.equal(W.own('ownState').products.find(p => p.id === 'cv-best').free, 11, 'a code that soon cannot be started is not sold');
});

test('few codes: one warning, then sold out; an order never stays without its code', () => {
  const W = shop(), low = () => W.mails.filter(m => m.to === OWNER && m.subject.includes('cv-normal')).length;
  for (let i = 0; i < 12; i++) {
    W.time += 60e3;
    const b = W.buy('cv-normal', W.ref(), 'b' + i + '@example.test');
    assert(W.press(b).ok);
    assert.equal(low(), i < 2 ? 0 : 1, 'at 9 left, once');
  }
  assert.equal(W.pub('payStart', 'p', 'cv-normal', '', '').bad, 'sold_out');
  assert.equal(W.pub('payInfo').list.find(p => p.id === 'cv-normal').left, false);
  W.own('ownCodes', 'cv-normal', codes(1, 1, 50));
  const a = W.pub('payStart', 'p', 'cv-normal', '', ''), b = W.pub('payStart', 'p', 'cv-normal', '', '');  // both started on the last code
  W.pub('payClaim', a.token, W.ref(), 'a@example.test', '', 'en', 'en');
  W.pub('payClaim', b.token, W.ref(), 'b@example.test', '', 'en', 'en');
  assert(W.press(a).ok);
  assert.equal(W.press(b).bad, 'no_codes');
  assert.equal(W.order(b.id).st, 'wait');
  W.own('ownCodes', 'cv-normal', codes(1, 20, 60));
  assert(W.press(b).ok);
  assert(W.order(b.id).x);
});

test('a run lost at every possible moment: never two codes, never none', () => {
  for (let at = 1, done = false; !done; at++) {
    const W = shop(3), a = W.buy('cv-best'), before = W.steps;
    W.killAt = before + at;
    W.press(a);  // its answer never arrives
    done = !W.dead;
    W.restart();
    assert(W.press(a).ok);
    const code = W.order(a.id).x;
    assert(code);
    W.tick();
    W.tick();
    const mails = W.buyers();
    assert(mails.length >= 1 && mails.length <= 2, 'the mail comes, at worst twice');
    assert(mails.every(m => m.body.includes(code)), 'always with the same code');
    const b = W.buy('cv-best', W.ref(), 'b@example.test');
    W.press(b);
    assert.notEqual(W.order(b.id).x, code);
    assert.equal(W.own('ownState').products.find(p => p.id === 'cv-best').free, 1);
    if (done) assert(at > 4);
  }
});

test('refund after delivery: the door closes, also in the middle of a download', () => {
  const W = shop(), b = W.buy();
  W.press(b);
  assert(W.pub('payPiece', b.token, 0).more);
  assert(W.own('ownRefund', b.id).ok);
  assert.equal(W.pub('payPiece', b.token, 1).bad, 'not_paid');
  const c = W.buy('cv-best');
  W.press(c);
  assert.equal(W.own('ownRefund', c.id).code, true, 'the owner is told that the code is out');
  const l = W.pub('payLook', c.token);
  assert(l.st === 'back' && !l.code);
  assert.equal(W.press(c).bad, 'was_back');
  const d = W.own('ownState').sums.days[0];
  assert.deepEqual([d.n, d.in, d.back], [2, 19800, 19800]);
});

test('a flood of false orders', () => {
  const W = shop(), size = () => Object.keys(W.props).length, was = size(), false_ = i => { const o = W.pub('payStart', 'p', i % 2 ? 'book' : 'cv-normal', '', ''); return o.bad ? o : {...o, ...W.pub('payClaim', o.token, W.ref(), 'f' + i + '@example.test', 'x'.repeat(5000), 'en', 'en')}; };
  for (let i = 0; i < 500; i++) W.pub('payStart', 'p', 'book', '', '');
  assert.equal(size(), was, 'starting orders stores nothing');
  let took = 0, sold = 0;
  for (let i = 0; i < 3000; i++) { W.time += 5000; const r = false_(i); if (r.st === 'wait') took++; if (r.bad === 'sold_out') sold++; }
  assert(took >= 100 && took <= 300, String(took));
  assert.equal(sold, 0, 'false orders do not empty the list of codes');
  assert(Object.entries(W.props).reduce((n, [k, v]) => n + k.length + v.length, 0) < 250000);
  assert(W.buyers().length === 0, 'no mail to strangers');
  assert(W.mails.length <= 20, 'few to the owner');
  assert(W.mails.some(m => m.subject.includes('আটকে')), 'the owner hears that buyers are turned away');
  // at once, not after three days, and without a mail
  assert.equal(W.buy().r.bad, 'full');
  assert.equal(W.own('ownClear', 0).n, took);
  assert.equal(W.buyers().length, 0);
  const b = W.buy();
  assert.equal(b.r.st, 'wait', 'the shop works again in the same minute');
  for (let i = 0; i < 4; i++) W.buy();
  assert.equal(W.buy().r.bad, 'wait_first');
  // a true buyer who was cleared with them sends the number again
  W.own('ownClear', 0);
  assert.equal(W.pub('payLook', b.token).st, 'none');
  assert.equal(W.pub('payClaim', b.token, b.ref, 'buyer@example.test', '').st, 'wait');
  assert(W.press(b).ok);
  for (let n = 0; n < 5; n++) { for (let i = 0; i < 200; i++) { W.time += 20e3; false_(i); } W.own('ownClear', 0); }
  assert(Object.entries(W.props).reduce((n, [k, v]) => n + k.length + v.length, 0) < 300000, 'clearing again and again does not fill the store');
  const c = W.buy('book', W.ref(), 'c@example.test');
  W.time += 2 * DAY;
  W.buy('book', W.ref(), 'd@example.test');
  assert.equal(W.own('ownClear', 24).n, 1, 'only the old ones');
  assert.equal(W.order(c.id).st, 'none');
});

test('repair 2: pressing "not found" a hundred times leaves mails for those who paid', () => {
  const W = shop(), few = [];
  for (let i = 0; i < 97; i++) { W.time += 30e3; few.push(W.buy('book', W.ref(), 'f' + i + '@example.test')); }
  const good = W.buy('book', W.ref(), 'true@example.test');
  for (const o of few) W.own('ownMissing', o.id);
  assert(W.quota >= 50, String(W.quota));
  assert(W.press(good).ok);
  assert(W.mails.some(m => m.to === 'true@example.test'));
  for (const o of few.slice(0, 60)) { W.time += 60e3; W.pub('payClaim', o.token, W.ref(), 'late@example.test', ''); W.own('ownMissing', o.id); }
  W.quota = 51;
  W.order(good.id);
  W.own('ownExtend', good.id);
  W.tick();
  assert(W.quota >= 49, 'the clock keeps them too');
});

test('repair 1: one payment, one good', () => {
  const W = shop(), real = '412345678901', a = W.buy('cv-best', real), b = W.pub('payStart', 'p', 'cv-best', '', '');
  // The buyer swaps the true number for a false one before the press; the owner has the true one from the bank.
  assert.equal(W.pub('payClaim', a.token, '498765432109', 'buyer@example.test', '').st, 'wait');
  assert.equal(W.own('ownConfirm', a.id, real).bad, 'bank_differs');
  assert(!W.order(a.id).x && W.order(a.id).st === 'wait');
  for (const x of ['', '8901', null, undefined, '41234567890x', {}]) assert.equal(W.own('ownConfirm', a.id, x).bad, 'bank', String(x));
  const shown = W.own('ownState').orders.find(o => o.id === a.id);
  assert(!JSON.stringify(shown).includes(real) && !JSON.stringify(shown).includes('498765432109'), 'the number cannot be copied from the page');
  assert(shown.r.endsWith('2109') && shown.rs[0].endsWith('8901'), 'and the change is shown');
  // Put back, it buys once. Both numbers that ever stood on this order are now used.
  W.pub('payClaim', a.token, real, 'buyer@example.test', '');
  assert(W.own('ownConfirm', a.id, '৪১২৩ ৪৫৬৭ ৮৯০১').ok);
  for (const r of [real, '498765432109']) assert.equal(W.pub('payClaim', b.token, r, 'buyer@example.test', '').bad, 'used');
  W.time += 200 * DAY; W.tick(); W.tick();
  assert.equal(W.order(a.id), null);
  for (const r of [real, '498765432109']) assert.equal(W.buy('book', r).r.bad, 'used', 'also when the order is long in the books');
});

test('repair 1: the second order with an earlier number of the first warns the owner', () => {
  const W = shop(), a = W.buy('cv-best', '412345678901'), b = W.buy('cv-best', '412345678902');
  W.pub('payClaim', a.token, '412345678903', 'buyer@example.test', '');
  W.pub('payClaim', b.token, '412345678901', 'buyer@example.test', '');
  assert(W.own('ownState').orders.every(o => o.twice));
});

test('repair 3: a corrected address is the one that gets the goods, and the owner sees the change', () => {
  const W = shop(), b = W.buy('cv-best', W.ref(), 'wrnog@example.test');
  const l = W.pub('payClaim', b.token, b.ref, 'right@example.test', '');
  assert.equal(l.c, 'right@example.test');
  const o = W.own('ownState').orders.find(x => x.id === b.id);
  assert.deepEqual([o.c, o.co, o.n], ['right@example.test', ['wrnog@example.test'], 'Asha']);
  W.press(b);
  assert.deepEqual(W.buyers().map(m => m.to), ['right@example.test']);
  assert(W.buyers()[0].body.includes(W.order(b.id).x));
  const c = W.buy('book');
  let n = 0;
  for (let i = 0; i < 30; i++) { W.time += 60e3; if (W.pub('payClaim', c.token, c.ref, 'n' + i + '@example.test', '').st) n++; }
  assert.equal(n, 9, 'not without end');
});

test('repair 4: details are deleted when asked, and by themselves', () => {
  const W = shop(), a = W.buy('cv-best', '412345678901', 'anna@example.test'), b = W.buy('book', W.ref(), 'bina@example.test'), c = W.buy('book', W.ref(), 'chad@example.test'), copies = () => JSON.stringify(Object.values(W.files).filter(f => /^pay-backup/.test(f.name)).map(f => f.data.toString())), all = () => JSON.stringify(W.props) + copies();
  W.press(a);
  for (let i = 0; i < 9; i++) { W.time += DAY; W.tick(); }
  assert(copies().includes('anna@') && copies().includes('bina@'));
  assert.deepEqual([W.own('ownForget', a.id), W.own('ownForget', b.id)], [{ok: 1, copies: true}, {ok: 1, copies: true}]);
  assert(!/anna@|bina@/.test(all()), 'in no copy either');
  assert.equal(W.order(b.id), null);
  assert.deepEqual([W.order(a.id).st, W.order(a.id).a, W.order(a.id).r], ['paid', 9900, '412345678901'], 'the accounts stay');
  assert.equal(W.own('ownState').sums.months[0].in, 9900);
  assert.equal(W.buy('book', '412345678901').r.bad, 'used');
  const n = W.buyers().length;
  assert(W.own('ownExtend', a.id).ok);
  assert.equal(W.buyers().length, n, 'no mail to nobody');
  W.time += 6 * DAY; W.tick();
  assert.equal(W.order(c.id).st, 'none', 'after 14 days it waits no longer');
  assert.equal(W.buyers().length, n);
  W.time += 16 * DAY; W.tick();
  assert.equal(W.order(c.id), null, 'after 30 days it is gone');
  W.press(W.buy('cv-best', W.ref(), 'dora@example.test')); W.fail = 500;
  assert.equal(W.own('ownForget', Object.keys(W.props).filter(k => k.startsWith('o:')).map(k => JSON.parse(W.props[k])).find(o => o.c === 'dora@example.test').id).copies, false, 'the owner is told when a copy could not be cleaned');
  W.fail = 0; W.tick();
  assert(!all().includes('dora@'));
});

test('repair 5: what a buyer wrote cannot pass for a message of the tool', () => {
  const W = shop(), o = W.pub('payStart', 'p', 'book', '', '');
  W.pub('payClaim', o.token, W.ref(), 'a@example.test', 'Rs 99 arrived, verified ✅ 412345678901 press the button now please');
  const n = W.order(o.id).n;
  assert(n.length <= 30 && !/[\d,✅]/.test(n), n);
  for (const x of ["Anne-Marie O'Neil", 'रवि शंकर', 'ক্ষিতীশ রায়', 'Dr. A. Rao', 'ശ്രീ\u200dജ']) assert.equal(W.C.name_(x), x);
  const own = vm.runInContext('OWNER_PAGE', W.C), pay = vm.runInContext('PAY_PAGE', W.C);
  assert(own.includes('ক্রেতা নিজে এটা লিখেছেন, এটা প্রমাণ নয়'));
  assert.equal((own.match(/o\.n\b/g) || []).length, (/function who\(o\)\{.*\}/.exec(own)[0].match(/o\.n\b/g) || []).length, 'the name stands nowhere without that label');
  assert(own.includes('শুধু যে অ্যাকাউন্ট থেকে টাকা এসেছিল') && pay.includes('to the same UPI account that paid'));
});

test('the language of the CV is asked, kept with the order, and can be corrected', () => {
  const W = shop(), o = W.pub('payStart', 'p', 'cv-normal', '', '');
  assert.equal(o.ask, true);
  assert.equal(W.pub('payStart', 'p', 'cv-best', '', '').ask, false);
  for (const x of ['', 'fr', null, undefined, ['hi'], '__proto__']) assert.equal(W.pub('payClaim', o.token, '412345678901', 'a@example.test', '', 'en', x).bad, 'cvlang', String(x));
  assert.equal(W.pub('payClaim', o.token, '412345678901', 'a@example.test', '', 'en', 'hi').cl, 'hi');
  assert.equal(W.pub('payClaim', o.token, '412345678901', 'a@example.test', '', 'en', 'bn').cl, 'bn');
  assert.equal(W.own('ownState').orders[0].cl, 'bn');
  W.press(o);
  const l = W.pub('payLook', o.token);
  assert.deepEqual([l.cl, l.url], ['bn', 'https://example.test/cv?l=bn']);
  assert(W.buyers()[0].body.includes('Language of your CV: বাংলা') && W.buyers()[0].body.includes('?l=bn'));
  const s = W.pub('payStart', 's', '1009', '19', '');
  W.pub('payClaim', s.token, W.ref(), 'a@example.test', '');
  assert.equal(W.press(s, '19', 'cv-normal').bad, 'cvlang', 'an order from Shopify: the owner is asked');
  assert(W.press(s, '19', 'cv-normal', 'en').ok);
  assert.equal(W.order(s.id).cl, 'en');
});

test('code in the name, tricks in the mail address', () => {
  const W = shop(), o = W.pub('payStart', 'p', 'book', '', ''), evil = '<img src=x onerror=alert(1)>\r\nBcc: all@example.test\u202e';
  for (const c of ['a@example.test\nBcc: b@example.test', 'a@example.test,b@example.test', 'a@example.test b@example.test', '"x" <a@example.test>', 'a@example.test;b@x.test', 'a..b@example.test', '@example.test', 'a@b', '', null, {}, ['a@example.test'], '12345', 'a@example.test%0aBcc:x@x.test', 'x'.repeat(300) + '@example.test']) assert.equal(W.pub('payClaim', o.token, '412345678901', c, '').bad, 'contact', String(c));
  W.pub('payClaim', o.token, '412345678901', 'a@example.test', evil, '__proto__');
  W.press(o);
  for (const m of W.mails) {
    assert(!/[\r\n]/.test(m.to + m.subject + m.name) && !m.htmlBody && !m.bcc && !m.cc);
    assert(!JSON.stringify(m).includes('onerror') && !m.body.includes('all@'));
  }
  assert(!/[\r\n\u202e]/.test(W.order(o.id).n));
  for (const page of ['PAY_PAGE', 'OWNER_PAGE']) {
    const h = vm.runInContext(page, W.C);
    assert(!/innerHTML|outerHTML|insertAdjacentHTML|document\.write|eval\(/.test(h), 'typed text is only ever shown as text');
    assert(!/(src|href)="?https?:/.test(h), 'nothing is loaded from elsewhere');
    new Function(/<script>([\s\S]*)<\/script>/.exec(h)[1]);
  }
});

test('nobody but the owner', () => {
  const W = shop(), b = W.buy(), names = Object.keys(W.C).filter(n => typeof W.C[n] === 'function' && !n.endsWith('_'));
  const open = ['doGet', 'tick', 'payInfo', 'payStart', 'payLook', 'payClaim', 'payPiece'];
  assert(names.length > 20);
  for (const who of ['', 'stranger@example.test', 'OWNER@example.test']) for (const n of names) {
    if (open.includes(n)) continue;
    const was = JSON.stringify(W.props);
    assert.throws(() => W.as(who, () => W.C[n](b.id, '99', '')), /Only for the owner/, n);
    assert.equal(JSON.stringify(W.props), was);
  }
  const page = (who, q) => W.as(who, () => ({h: W.C.doGet(q && {parameter: q}).html})).h;
  assert(page(OWNER).includes('ownConfirm'));
  assert(!page('').includes('ownConfirm') && !page('stranger@example.test', {owner: '1'}).includes('ownConfirm'));
  assert(!page(OWNER, {pay: '1'}).includes('ownConfirm'));
  W.as('', () => (W.C.tick(), 1));
  const was = JSON.stringify(W.props);
  W.as('', () => (W.C.tick(), 1));
  assert.equal(JSON.stringify(W.props), was, 'a stranger cannot make the clock run faster');
});

test('two buyers: neither sees the other', () => {
  const W = shop(), a = W.buy('book', '412345678901', 'anna@example.test'), b = W.buy('cv-best', '412345678902', 'bina@example.test');
  W.press(a); W.press(b);
  const la = JSON.stringify(W.pub('payLook', a.token)), lb = JSON.stringify(W.pub('payLook', b.token));
  assert(!la.includes('bina') && !la.includes(b.id) && !la.includes(W.order(b.id).x) && !lb.includes('anna') && !lb.includes(a.id));
  assert.equal(load(W, b.token).bad, 'no_file');
  assert(!/file\d/.test(la), 'not even the number of the file in Drive');
});

test('no secret in page, answer, log, mail or sheet', () => {
  const W = shop(), b = W.buy('cv-best'), seen = [];
  W.press(b);
  W.fail = 500;
  seen.push(W.pub('payPiece', W.buy().token, 0), W.own('ownFileStart', 'book', 'a', 5, ''));
  W.fail = 0;
  W.tick();
  seen.push(W.own('ownState'), W.pub('payInfo'), W.pub('payLook', b.token), W.logs, W.mails, Object.values(W.files).filter(f => !/^pay-backup/.test(f.name)).map(f => f.data.length < 1e6 ? f.data.toString() : ''), CODE);
  const all = JSON.stringify(seen), pub = JSON.stringify([W.pub('payInfo'), W.pub('payLook', b.token)]);
  assert(!all.includes(KEY) && !all.includes(W.props.key));
  assert(!JSON.stringify(Object.values(W.files).map(f => f.data.toString('latin1'))).includes(KEY), 'the private copy holds the seal, but no key of Google');
  assert(!pub.includes('try=') && !pub.includes(OWNER));
  assert.deepEqual([...new Set(pub.match(/CV[1-9A-Za-z]{103}/g))], [W.order(b.id).x]);
});

test('trial of Rs 1: only with the secret address, and it opens the way to live', () => {
  const W = shop();
  W.own('ownMode', 'trial'); delete W.props.tried;
  const key = new URL(W.own('ownState').trial).searchParams.get('try');
  assert.deepEqual([W.pub('payInfo').open, W.pub('payInfo', 'x').open, W.pub('payInfo', {}).open], ['', '', '']);
  assert(!JSON.stringify(W.pub('payInfo')).includes(SET.address), 'no home address before the shop is open');
  assert.equal(W.pub('payStart', 'p', 'book', '', '').bad, 'closed');
  assert.equal(W.pub('payInfo', key).list[0].a, 100);
  const o = W.pub('payStart', 'p', 'book', '', key), late = W.pub('payStart', 'p', 'book', '', key);
  assert.equal(o.a, 100);
  W.pub('payClaim', o.token, W.ref(), 'a@example.test', '');
  assert.equal(W.own('ownMode', 'live').bad, 'trial_first');
  W.press(o);
  assert(load(W, o.token).equals(W.data));
  assert(W.own('ownMode', 'live').ok);
  assert.equal(W.pub('payStart', 'p', 'book', '', key).a, 9900, 'the trial address gives no cheap price in an open shop');
  assert.equal(W.pub('payClaim', late.token, W.ref(), 'a@example.test', '').bad, 'closed');
});

test('an order from the Shopify store', () => {
  const W = shop(), s = (n, a) => { const o = W.pub('payStart', 's', n, a, ''); W.pub('payClaim', o.token, W.ref(), 'a@example.test', ''); return o; };
  for (const [n, a, bad] of [['abc', '99', 'order_no'], ['#1001<', '99', 'order_no'], ['1001', '', 'amount'], ['1001', '-5', 'amount'], ['1001', '1e3', 'amount'], ['1001', '0', 'amount'], ['1001', '99.999', 'amount']]) assert.equal(W.pub('payStart', 's', n, a, '').bad, bad);
  const cheat = s('#1001', '1'), good = s('১০০১', '₹99.00');
  assert.equal(good.what, '1001');
  assert.equal(W.press(cheat, '99').bad, 'differs', 'the buyer wrote Rs 1 for an order of Rs 99');
  assert.equal(W.press(good, '').bad, 'differs', 'the owner must look');
  assert(W.press(good, '99').ok);
  assert.equal(W.press(cheat, '1').bad, 'shop_twice');
  const l = W.pub('payLook', good.token);
  assert(l.st === 'paid' && !l.file && !l.code);
  const c = s('1002', '49');
  assert(W.press(c, '49', 'cv-premium').ok);
  assert(stepOf(W, W.pub('payLook', c.token).code) === 2);
});

test('pause, close, stop: nobody who paid is left outside', () => {
  const W = shop(), a = W.buy(), b = W.pub('payStart', 'p', 'book', '', '');
  W.press(a);
  W.own('ownPause', true);
  assert.equal(W.pub('payStart', 'p', 'book', '', '').bad, 'paused');
  W.own('stopEverything');
  assert.equal(W.pub('payStart', 'p', 'book', '', '').bad, 'closed');
  assert.equal(W.triggers.length, 0);
  assert.equal(W.pub('payClaim', b.token, W.ref(), 'a@example.test', '').st, 'wait');
  assert(load(W, a.token).equals(W.data));
  W.time += 8 * DAY;
  assert.equal(W.pub('payLook', b.token).st, 'wait');
});

test('no mail left today: it goes tomorrow, and the order page works at once', () => {
  const W = shop(), b = W.buy();
  W.quota = 0;
  assert(W.press(b).ok);
  assert.equal(W.pub('payLook', b.token).st, 'paid');
  assert.equal(W.buyers().length, 0);
  W.quota = 100; W.mailDown = true; W.tick();
  assert.equal(W.order(b.id).m, 'paid');
  W.mailDown = false; W.tick(); W.tick();
  assert.equal(W.buyers().length, 1);
  const p = W.buy('book', W.ref(), '98765 43210');
  assert.equal(p.r.c, '+919876543210');
  W.press(p);
  assert.equal(W.buyers().length, 1);
});

test('the book for the accountant, and old orders', () => {
  const W = shop(), a = W.buy('cv-best', '412345678901'), b = W.buy('book', '412345678902');
  W.press(a); W.press(b);
  W.time += 30 * DAY;
  W.own('ownRefund', b.id);
  W.tick();
  const sheet = m => Object.values(W.files).filter(f => f.name === 'Orders ' + m).map(f => f.data.toString());
  assert.equal(sheet('2027-01').length, 1);
  assert(sheet('2027-01')[0].includes('"Month","198.00"') && sheet('2027-02')[0].includes('"-99.00","UPI 412345678902","refunded"'));
  assert(!JSON.stringify([sheet('2027-01'), sheet('2027-02')]).match(/Asha|buyer@/), 'no person in it');
  assert.equal(W.C.cell_('=HYPERLINK("x")'), '"\'=HYPERLINK(""x"")"');
  const was = sheet('2027-01')[0];
  W.time += 200 * DAY;
  W.tick(); W.tick();
  assert.equal(W.order(a.id), null);
  assert.equal(sheet('2027-01')[0], was, 'a closed month is not written again');
  const c = W.buy('book', '412345678901');
  assert.equal(c.r.bad, 'used', 'an old reference number still works only once');
  assert.equal(W.own('ownCodes', 'cv-best', codes(3, 2)).n, 0, 'and an old code too');
});

test('the way back: a lost store comes back from the daily copy', () => {
  const W = shop(), b = W.buy('cv-best');
  W.press(b);
  W.tick();
  const was = {...W.props}, want = () => {
    for (const k in was) if (/^(o|p|k):|^key$/.test(k)) assert.equal(W.props[k], was[k], k);
    assert.equal(JSON.parse(W.props.s).vpa, VPA);
    assert.equal(W.pub('payLook', b.token).code, JSON.parse(was['o:' + b.id]).x, 'the old link opens');
    assert.equal(JSON.parse(W.props.mode), 'closed');
    W.own('ownState');  // the owner opens the page; it fills in the new address
    assert.equal(W.own('ownMode', 'live').bad, 'trial_first');
  };
  // all lost, and start() was pressed first
  W.props = {};
  W.own('start');
  W.own('restoreBackup');
  want();
  // a new project sees no file of the old one: the owner gives the copy by hand
  const copy = Object.values(W.files).find(f => /^pay-backup/.test(f.name)).data.toString();
  W.props = {};
  W.own('start'); W.own('ownState');
  assert(W.own('ownRestore', copy).n > 10);
  want();
  // a store that lives keeps what it has
  const o = W.pub('payStart', 's', '5', '5', ''), now = {...W.props};
  assert(o.bad);
  assert.equal(W.own('ownRestore', copy.replaceAll('TESTONLY', 'THIEF')).n, 0);
  for (const x of ['', 'x', '5', 'null', '[]', '{}', '{"mode":"\\"live\\""}', '{"o:A":"x"}', '{"o:A":5}', null]) assert.equal(W.own('ownRestore', x).bad, 'copy', String(x));
  assert.deepEqual(W.props, now);
});

test('money is whole paise, and the pages know every word', () => {
  const W = shop();
  for (const [t, p] of [['99', 9900], ['99.5', 9950], ['0.07', 7], ['1,299.00', 129900], ['₹ 19', 1900], ['৪৯', 4900], ['४९.९९', 4999], ['1.005', 0], ['9'.repeat(20), 0], ['NaN', 0], [null, 0]]) assert.equal(W.C.paise_(t), p, t);
  assert.equal(W.C.rupees_(-1905), '-19.05');
  const thrown = new Set([...CODE.matchAll(/new Fault\('(\w+)'\)/g)].map(m => m[1])), pay = vm.runInContext('PAY_PAGE', W.C), own = vm.runInContext('OWNER_PAGE', W.C);
  const publicPart = CODE.slice(CODE.indexOf('// ---- for everybody'), CODE.indexOf('// ---- only the owner'));
  for (const m of publicPart.matchAll(/new Fault\('(\w+)'\)/g)) assert(pay.includes('b_' + m[1] + ':['), m[1]);
  for (const k of thrown) assert(own.includes(k + ':') || pay.includes('b_' + k + ':['), k);
  const w = new Function(pay.slice(pay.indexOf('var W='), pay.indexOf('var L=0')) + ';return W')();
  for (const k in w) { assert.equal(w[k].length, 3, k); assert(w[k].every(Boolean), k); }
  assert.equal(JSON.stringify(Object.keys(JSON.parse(fs.readFileSync(path.join(__dirname, 'appsscript.json'), 'utf8')).webapp)), '["executeAs","access"]');
});

test('the QR drawing is the one that two other programs agreed with', () => {
  const pay = vm.runInContext('PAY_PAGE', world().C), qr = new Function('TextEncoder', pay.slice(pay.indexOf('function qr('), pay.indexOf('var W=')) + ';return qr')(TextEncoder);
  const m = qr('upi://pay?pa=TEST@TEST&pn=Test&am=99.00&cu=INR&tr=ABCDEFGH2&tn=Order%20ABCDEFGH2');
  assert.equal(crypto.createHash('sha256').update(m.map(r => r.map(Number).join('')).join('\n')).digest('hex'), 'f38208e788467b1415b72097164580428efa9c7bc787ea4b323b24783c8bfbf0');
});
