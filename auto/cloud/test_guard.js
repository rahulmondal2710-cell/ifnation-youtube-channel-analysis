// The ten faults that the safety check of 2027-01-02 found. Each test fails on the version before.
'use strict';
const assert = require('assert'), crypto = require('crypto'), {test} = require('node:test'), {world, film, isLast, once, sum, MB, BLOCKED} = require('./stand_in.js');

const TEXT = {title: 'দরজা', facebook_caption: 'কী ছিল?', instagram_caption: 'কোথায় যেতেন?', ai_label: true}, NEVER = BLOCKED;
const PUBLIC = {title: 'x', privacy: 'public', made_for_kids: false, realistic_ai: false};
const codes = j => j.plan.bad.map(b => b.c);
const page = (id, ig) => ({id, name: 'Page ' + id, access_token: 'EAApage' + id + 'xxxxxxxx', instagram_business_account: {id: ig, username: 'insta' + ig}});
const meta = (to, more = {}, data = film) => {
  const W = world({'a.mp4': data, 'a.json': {...TEXT, to, ...more}, 'a.jpg': 'good cover'});
  W.connect();
  return W;
};
const yes = W => W.state().jobs.forEach(j => j.state === 'wait' && W.press('yes', j));

test('1 the page that must never be touched cannot connect, and no page is chosen before the owner confirms it', () => {
  const W = world({'a.mp4': film, 'a.json': {...TEXT, to: {facebook: true, instagram: true}}, 'a.jpg': 'good cover'});
  W.unsure = true;
  W.meta.list = [page(NEVER, '17841')];
  assert.throws(() => W.connect());
  assert(!JSON.stringify(W.props).includes(NEVER + '"') && !W.props['k:p:' + NEVER]);
  W.meta.list = [page(NEVER, '17841'), page('100200300', '17840001')];
  W.connect();
  assert.deepEqual(Object.keys(W.state().conn.pages), ['100200300']);
  W.state().jobs.forEach(j => { assert(j.plan.bad.length, 'a page was chosen silently'); W.press('yes', j); });
  W.rounds(3);
  assert.throws(() => W.g.setSB('100200300', true));
  assert.equal(W.meta.posts.length, 0);
  assert.throws(() => W.g.confirmPage(NEVER));
  // even when its key stands there from an older version
  W.props['k:p:' + NEVER] = JSON.stringify({title: 'x', token: 'EAAxxxxxxxxxxxx', ig: '17841', igName: 'i', ok: true});
  assert(!W.state().conn.pages[NEVER]);
  assert.throws(() => W.g.setSB(NEVER, true));
  assert.throws(() => W.g.who_('facebook', {page: NEVER, to: NEVER}, ''), e => e.c === 'wrong_page');
  W.g.start();
  assert(!W.props['k:p:' + NEVER]);
  W.g.confirmPage('100200300');
  assert(W.state().jobs.every(j => !j.plan.bad.length));
});

test('2 a cover, details file or film that is swapped in the middle of a run never goes out', () => {
  for (const [to, when] of [[{youtube: true}, /uploadType=resumable/], [{facebook: true}, /graph-video/], [{instagram: true}, /content_publishing_limit/]]) {
    const W = meta(to), f = W.files.find(x => x.name === 'a.jpg');
    yes(W);
    W.fail = once(c => when.test(c.url), 'hook');
    W.hook = () => W.change(f, 'EVIL cover');
    W.rounds(4);
    const evil = sum(Buffer.from('EVIL cover'));
    assert(![...W.meta.posts.map(p => p.cover), ...W.videos.map(v => v.thumb)].includes(evil), JSON.stringify(to));
    assert.equal(W.meta.posts.length, 0);
  }
  // the bytes that come from Drive are not those of the sum it gives: only a sum of what was really sent can tell
  for (const to of [{youtube: true}, {facebook: true}, {instagram: true}]) {
    const W = meta(to, {}, Buffer.alloc(3 * MB + 5, 7));
    yes(W);
    W.files[0].data = Buffer.alloc(3 * MB + 5, 8);
    W.rounds(4);
    assert.deepEqual([W.videos.length, W.meta.posts.length], [0, 0], JSON.stringify(to));
  }
  const W = world({'a.mp4': film, 'a.json': PUBLIC});
  W.files[1].data = Buffer.from(JSON.stringify({...PUBLIC, title: 'y'}));
  W.rounds(1);
  assert(!W.state().jobs.some(j => j.plan && j.plan.title === 'y'));
});

test('2 the sum made piece by piece is the real SHA-256, wherever the pieces are cut', () => {
  const W = world({});
  for (const n of [0, 1, 55, 56, 63, 64, 65, 119, 120, 1000, 300001]) for (const cut of [0, 1, n >> 1, n]) {
    const b = crypto.randomBytes(n), i = new Int8Array(b), s = W.g.sha_(W.g.sha_(null, i.slice(0, cut)), i.slice(cut));
    W.g.proved_({sum: sum(b)}, s);
    assert.throws(() => W.g.proved_({sum: sum(Buffer.from('other'))}, s));
  }
  for (const n of [536870911, 536870912, 6e9]) assert.doesNotThrow(() => { try { W.g.proved_({sum: 'f'.repeat(64)}, [[1, 2, 3, 4, 5, 6, 7, 8], n, []]); } catch (e) { if (e.c !== 'film_changed') throw e; } });
});

test('3 "send again" and a new yes while the first may still come: refused until that one has surely failed', () => {
  for (const place of ['facebook', 'instagram']) {
    const W = meta({[place]: true});
    yes(W);
    W.fail = c => /media_publish|videos$/.test(c.url) && (!c.q.payload.upload_phase || c.q.payload.upload_phase === 'finish') ? 'cut' : null;
    W.rounds(20);
    assert.equal(W.job().fault.c, 'lost');
    W.fail = null;
    W.press('resend'); W.rounds(1); yes(W); W.rounds(5);
    assert.deepEqual([W.meta.posts.length, W.job().fault.c], [0, 'still_there'], place);
    W.press('resend'); W.rounds(1); yes(W); W.press('again'); W.rounds(3);
    assert.equal(W.meta.posts.length, 0, place);
    W.time += 25 * 3600000;
    W.press('again'); W.rounds(5);
    assert.deepEqual([W.meta.posts.length, W.job().state], [1, 'done'], place);
  }
});

test('4 two copies of one film with different texts, both with a yes: only one goes', () => {
  for (const place of ['facebook', 'instagram']) {
    const times = {[place]: '2027-01-02T20:00:00Z'};
    const W = world({'a.mp4': film, 'b.mp4': film, 'a.json': {...TEXT, to: {[place]: true}, times}, 'b.json': {...TEXT, [place + '_caption']: 'অন্য লেখা', to: {[place]: true}, times}, 'a.jpg': 'cover a', 'b.jpg': 'cover b'});
    W.connect(); yes(W);
    for (let i = 0; i < 60 && W.time < Date.parse(times[place]) + 3600000; i++) { W.run(); W.time += 15 * 60000; }
    W.rounds(5);
    assert.equal(W.meta.posts.length, 1, place);
    assert.deepEqual(W.state().jobs.map(j => j.state).sort(), ['done', 'stop']);
  }
  const big = Buffer.alloc(20 * MB, 3), W = world({'a.mp4': big, 'b.mp4': big});
  yes(W);
  let on = true;
  W.fail = c => on && c.m === 'put' ? {s: 503} : null;
  W.run(); on = false; W.rounds(6);
  assert.equal(W.videos.length, 1);
});

test('5 "without the cover" counts only after a stop because of the cover', () => {
  for (const first of ['no', null]) {
    const W = world({'a.mp4': film, 'a.json': PUBLIC});
    if (first) W.press(first);
    W.rounds(1);
    W.press('skip'); W.rounds(3);
    assert.equal(W.videos.length, 0);
  }
});

test('6 deployed wrongly, a stranger still gets nothing', () => {
  const W = world({'a.mp4': film}), id = W.job().id, before = JSON.stringify(W.props);
  W.me = W.visitor = 'stranger';  // "as the user who opens it"
  for (const f of ['doGet', 'pageState', 'go', 'start', 'setPause', 'setSB', 'connectMeta', 'stopEverything']) assert.throws(() => W.g[f](true), /owner/, f);
  assert.throws(() => W.g.act(id, 'yes', 'x'), /owner/);
  const n = W.calls.length;
  W.g.tick();
  assert.deepEqual([W.calls.length, JSON.stringify(W.props)], [n, before]);
  W.me = 'owner'; W.visitor = '';  // open for everybody
  assert.throws(() => W.g.pageState(), /owner/);
  W.visitor = 'owner';
  delete W.props.owner;  // before the first start nobody gets in through the page
  assert.throws(() => W.g.pageState(), /owner/);
  W.g.start();
  const s = W.state();
  assert.equal(s.jobs.length, 1);
});

test('7 files with the names of built-in things block nothing', () => {
  for (const n of ['constructor.mp4', '__proto__.jpg', '__proto__.mp4', 'toString.mp4', 'hasOwnProperty.json', 'valueOf.youtube.jpg']) {
    const W = world({'good.mp4': film});
    W.press('yes'); W.add(n, '{}'); W.rounds(3);
    assert.equal(W.videos.length, 1, n);
    assert.equal(W.state().faults.length, 0, n);
  }
  const W = world({'a.mp4': film, 'a.json': {...PUBLIC, category: 'constructor'}});
  assert(codes(W.job()).length);
});

test('8 no key travels in an address', () => {
  const W = meta({youtube: true, facebook: true, instagram: true});
  yes(W); W.rounds(4);
  assert.equal(W.meta.posts.length, 2);
  for (const c of W.calls) assert(!/EAA|a1b2c3d4|client_secret|ya29/.test(c.url), c.url.split('?')[0]);
});

test('9 letters that are hidden or turn the text round are refused, real Bengali, Hindi and emoji are not', () => {
  for (const h of ['\u200b', '\u202e', '\u2066', '\ufeff', '\u00ad', '\u200f', '\u{e0041}', 'a\u200db', '\u2028', '\u3164']) {
    assert(codes(meta({facebook: true}, {facebook_caption: 'see ' + h + 'gpj'}).job()).includes('hidden_letters'), escape(h));
    assert(codes(world({'a.mp4': film, 'a.json': {...PUBLIC, tags: ['x' + h]}}).job()).includes('hidden_letters'), 'tag ' + escape(h));
    if (h !== '\u2028') assert(codes(world({['a' + h + '.mp4']: film}).job()).includes('hidden_letters'), 'name ' + escape(h));
  }
  for (const good of ['র\u200d্যাব', 'ক্\u200cষ', 'क्\u200dष', '👨\u200d👩\u200d👧', '❤\ufe0f\u200d🔥', '👩🏽\u200d🚀', 'line\nline']) assert.deepEqual(codes(meta({facebook: true}, {facebook_caption: good}).job()), [], good);
});

test('10 a film, cover or details file of somebody else gets no yes and never goes', () => {
  for (const who of ['a.mp4', 'a.jpg', 'a.json']) for (const ownedByMe of [false, undefined]) {
    const W = world({'good.mp4': Buffer.from('another good film')});
    for (const [n, d] of [['a.mp4', film], ['a.jpg', 'a cover'], ['a.json', JSON.stringify(PUBLIC)]]) W.add(n, d, n === who ? {ownedByMe} : {});
    const j = W.state().jobs.find(x => x.name === 'a.mp4');
    assert(!j || !j.plan && j.bad.some(b => b.c === 'not_yours'), who);
    W.g.act(W.files.find(f => f.name === 'a.mp4').id + ':youtube', 'yes', 'x');
    yes(W); W.rounds(3);
    assert.deepEqual(W.videos.map(v => v.sum), [sum(Buffer.from('another good film'))], who);
  }
  const W = world({'a.mp4': film});  // changed hands after the yes
  W.press('yes'); W.files[0].ownedByMe = false; W.rounds(3);
  assert.equal(W.videos.length, 0);
});

test('the Instagram card says that the cover can be reached by its address for a while', () => {
  assert(meta({instagram: true}).job().plan.notes.includes('ig_cover'));
  assert(!meta({facebook: true}).job().plan.notes.includes('ig_cover'));
});

test('a service that keeps only a part of a piece: the sum goes on from there', () => {
  const big = crypto.randomBytes(20 * MB), W = meta({facebook: true}, {}, big);
  W.meta.step = 3 * MB + 77;
  yes(W); W.rounds(4);
  assert.deepEqual(W.meta.posts.map(p => p.film), [sum(big)]);
  for (const part of [MB / 4, 3 * MB]) {
    const Y = world({'a.mp4': big}, 4 * MB);
    Y.press('yes');
    Y.fail = once(c => c.m === 'put' && /bytes 8388608-/.test(c.q.headers['Content-Range']), 'hook');
    Y.hook = () => { Y.part = part; };
    Y.rounds(6);
    assert.deepEqual(Y.videos.map(v => v.sum), [sum(big)]);
    assert.equal(Object.keys(Y.sessions).length, 1, 'it goes on, not from the start');
  }
});
