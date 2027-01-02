// The YouTube part, the page and the rules. All tests: node --test test_*.js
'use strict';
const assert = require('assert'), vm = require('vm'), {test} = require('node:test'), {world, film, isLast, once, sum, CODE, MB, ME, OTHER, KEY} = require('./stand_in.js');

test('one private film with its cover; nothing before the yes', () => {
  const W = world({'গল্প.mp4': film, 'গল্প.json': {title: 'দরজার ওপারে', description: 'AI দিয়ে বানানো।', tags: ['গল্প'], category: 'education', language: 'bn'}, 'গল্প.jpg': 'picture'});
  W.rounds(3);
  assert(!W.calls.some(c => c.m !== 'get' && !/drive\/v3\/files\?fields=id$/.test(c.url)), 'something was sent without a yes');
  assert.equal(W.job().plan.channelName, 'আমার চ্যানেল');
  W.press('yes');
  W.rounds(3);
  assert.equal(W.videos.length, 1);
  const v = W.videos[0];
  assert.deepEqual([v.title, v.privacy, v.sum, v.thumb, v.channel], ['দরজার ওপারে', 'private', sum(film), sum(Buffer.from('picture')), ME]);
  assert.equal(W.job().state, 'done');
  W.rounds(5);
  assert.equal(W.videos.length, 1);
  // the channel was read back before the upload began and again before the cover
  const at = r => W.calls.findIndex(c => r.test(c.m + c.url)), chan = i => W.calls.slice(0, i).map(c => /v3\/channels/.test(c.url)).lastIndexOf(true);
  assert(chan(at(/^post.*videos\?uploadType/)) > 0 && chan(at(/thumbnails\/set/)) > at(/^put/));
});

test('without a details file: the file name, private, and the page says so', () => {
  const W = world({'golpo.mp4': film}), j = W.job();
  assert.deepEqual([j.plan.title, j.plan.privacy, j.plan.ai], ['golpo', 'private', null]);
  assert(j.plan.notes.includes('no_json'));
});

test('a film over 50 MB goes in pieces, over several rounds', () => {
  const big = Buffer.alloc(130 * MB + 12345);
  for (let i = 0; i < big.length; i += 4096) big.writeUInt32LE(i, i);
  const W = world({'long.mp4': big});
  W.press('yes');
  const slow = W.fail = () => { W.time += 20000; };
  assert(W.run().more);
  assert.equal(W.videos.length, 0);
  W.rounds(6);
  assert.deepEqual([W.videos.length, W.videos[0].sum], [1, sum(big)]);
  assert(Object.keys(W.sessions).length === 1);
});

test('the last answer is lost and YouTube forgets the upload: it looks, and never sends again', () => {
  for (const arrived of [true, false]) {
    const W = world({'a.mp4': film});
    W.press('yes');
    W.fail = once(isLast, arrived ? 'lost' : 'cut');
    W.run();
    Object.values(W.sessions).forEach(s => { s.gone = true; });
    W.rounds(12);
    assert.equal(W.videos.length, arrived ? 1 : 0);
    assert.equal(W.calls.filter(c => c.m === 'post' && /videos\?uploadType/.test(c.url)).length, 1);
    assert.equal(W.job().state, arrived ? 'done' : 'stop');
    if (!arrived) {  // only the owner's word sends it again, and then it asks afresh
      assert.equal(W.job().fault.c, 'lost');
      W.press('resend'); W.rounds(2);
      assert.deepEqual([W.videos.length, W.job().state], [0, 'wait']);
      W.press('yes'); W.rounds(2);
      assert.equal(W.videos.length, 1);
    }
  }
});

test('two clocks at once: the second leaves', () => {
  const W = world({'a.mp4': film});
  W.press('yes');
  let second;
  W.hook = () => { second = W.g.run_(); };
  W.fail = once(isLast, 'hook');
  W.rounds(3);
  assert.deepEqual([second.busy, W.videos.length], [true, 1]);
  W.start(); W.start();
  assert.equal(W.triggers.length, 1);
});

test('a wrong channel stops everything, at every moment', () => {
  const W = world({'a.mp4': film, 'b.mp4': Buffer.alloc(MB, 9)});
  for (const j of W.state().jobs) W.press('yes', j);
  W.channel = OTHER;
  W.rounds(4);
  assert.equal(W.videos.length + Object.keys(W.sessions).length, 0);
  assert.equal(W.state().pause.c, 'wrong_channel');
  W.channel = [ME, OTHER]; W.g.setPause(false); W.state().jobs.forEach(j => W.press('again', j)); W.rounds(3);
  assert.equal(W.videos.length, 0);
  const X = world({'a.mp4': film, 'a.jpg': 'pppp'});  // it changes between the film and the cover
  X.press('yes');
  X.fail = once(isLast, 'hook'); X.hook = () => { X.channel = OTHER; };
  X.rounds(3);
  assert(!X.videos[0].thumb && X.state().pause.c === 'wrong_channel');
  const Y = world({'a.mp4': film, 'a.json': {to: {youtube: OTHER}}});
  Y.press('yes'); Y.rounds(2);
  assert.equal(Y.videos.length, 0);
});

test('a yes counts only for what was shown: text, film or cover changed', () => {
  for (const what of ['json', 'film', 'cover', 'new json']) {
    const W = world({'a.mp4': film, 'a.jpg': 'pppp', ...(what === 'new json' ? {} : {'a.json': {title: 'Old'}})});
    W.press('yes');
    if (what === 'json') W.change(W.files[2], {title: 'New'});
    if (what === 'film') W.change(W.files[0], 'another film');
    if (what === 'cover') W.change(W.files[1], 'another picture');
    if (what === 'new json') W.add('a.json', {title: 'New'});
    W.rounds(3);
    assert.deepEqual([W.videos.length, W.job().state, W.job().note], [0, 'wait', 'changed'], what);
    W.press('yes'); W.rounds(3);
    assert.equal(W.videos.length, 1);
  }
});

test('the film is replaced during the upload: it never becomes a video', () => {
  const W = world({'a.mp4': Buffer.alloc(20 * MB, 1)});
  W.press('yes');
  W.hook = () => W.change(W.files[0], Buffer.alloc(20 * MB, 2).toString());
  W.fail = once(c => c.m === 'put', 'hook');
  W.rounds(3);
  assert.deepEqual([W.videos.length, W.job().state], [0, 'wait']);
});

test('public and planned: private first, opened only at the end, and only after the yes', () => {
  const ok = {title: 'P', made_for_kids: false, realistic_ai: true}, at = '2027-01-05T18:30:00+05:30';
  let W = world({'a.mp4': film, 'a.jpg': 'pppp', 'a.json': {...ok, times: {youtube: at}}});
  W.press('yes'); W.rounds(4);
  assert.deepEqual([W.videos[0].privacy, W.videos[0].publishAt], ['private', new Date(at).toISOString()]);
  W = world({'a.mp4': film, 'a.jpg': 'pppp', 'a.json': {...ok, privacy: 'public'}});
  W.press('yes');
  W.processing = 'processing';
  W.rounds(4);
  assert.equal(W.videos[0].privacy, 'private');
  W.processing = 'succeeded'; W.rounds(2);
  assert.equal(W.videos[0].privacy, 'public');
  W = world({'a.mp4': film, 'a.json': {title: 'P', privacy: 'public'}});  // kids and AI not answered
  W.press('yes'); W.rounds(3);
  assert.equal(W.videos.length, 0);
  assert.deepEqual(W.job().plan.bad.map(b => b.d), ['made_for_kids', 'realistic_ai']);
  W = world({'a.mp4': film, 'a.json': {...ok, times: {youtube: '2027-01-02T07:00:00Z'}}});  // paused for a day after the yes
  W.press('yes'); W.g.setPause(true); W.rounds(3, 600); W.g.setPause(false); W.rounds(3);
  assert.deepEqual([W.videos.length, W.job().state], [0, 'wait']);
});

test('text corrected after the film had gone: asks again, then corrects it there, without a second film', () => {
  const W = world({'a.mp4': film, 'a.jpg': 'pppp', 'a.json': {title: 'Old'}});
  W.processing = 'processing';
  W.press('yes'); W.rounds(2);
  W.change(W.files[2], {title: 'New'});
  W.processing = 'succeeded'; W.rounds(2);
  assert.deepEqual([W.videos[0].title, W.job().state], ['Old', 'wait']);
  W.press('yes'); W.rounds(2);
  assert.deepEqual([W.videos.length, W.videos[0].title, W.job().state], [1, 'New', 'done']);
});

test('pause and no take effect in the middle of an upload', () => {
  for (const how of ['pause', 'no']) {
    const W = world({'a.mp4': Buffer.alloc(40 * MB, 1)});
    W.press('yes');
    const id = W.job().id;
    W.hook = () => how === 'pause' ? W.g.setPause(true) : W.g.act(id, 'no', '');
    W.fail = once(c => c.m === 'put', 'hook');
    W.rounds(5);
    assert.equal(W.videos.length, 0);
    if (how === 'no') { assert.equal(W.job().state, 'no'); W.press('again'); W.rounds(1); assert.equal(W.job().state, 'wait'); W.press('yes'); } else W.g.setPause(false);
    W.rounds(3);
    assert.deepEqual([W.videos.length, W.videos[0].sum], [1, sum(W.files[0].data)]);
  }
});

test('the same film twice, the same title, two files of one name', () => {
  const W = world({'a.mp4': film});
  W.press('yes'); W.rounds(2);
  W.add('b.mp4', film);
  W.press('yes', W.state().jobs[1]); W.rounds(2);
  assert.equal(W.state().jobs[1].fault.c, 'sent_before');
  W.add('c.mp4', 'other film'); W.add('c.json', {title: 'a'});
  W.press('yes', W.state().jobs[2]); W.rounds(2);
  assert.equal(W.state().jobs[2].fault.c, 'same_title');
  W.add('d.mp4', 'x'); W.add('D.mov', 'y');
  assert.equal(W.state().jobs[3].bad[0].c, 'same_name');
  W.press('yes', {...W.state().jobs[3], plan: {hash: 'x'}}); W.rounds(2);
  assert.equal(W.videos.length, 1);
});

test('Bengali names written in two ways belong together', () => {
  const W = world({'সময়.mp4': film, 'সময\u09BC.json': {title: 'সময়'}});
  assert.equal(W.job().plan.title, 'সময়');
});

test('one bad film does not stop another', () => {
  const W = world({'bad.mp4': 'x', 'bad.json': '{"title": ', 'good.mp4': film});
  const [b, g] = W.state().jobs;
  assert.equal(b.bad[0].c, 'bad_json');
  W.g.act(b.id, 'yes', ''); W.press('yes', g); W.rounds(3);
  assert.deepEqual(W.videos.map(v => v.title), ['good']);
});

test('malicious details are refused or stay plain text', () => {
  const bad = o => { const p = world({'a.mp4': film, 'a.json': o}).job(); return (p.plan ? p.plan.bad : p.bad).length; };
  for (const o of [[], null, {title: '<script>'}, {title: {}}, {title: 'x'.repeat(101)}, {description: '<img src=x>'}, {description: 'ক'.repeat(2000)}, {tags: 'a'}, {tags: [1]}, {category: '../x'}, {playlists: ['x&videoId=1']}, {privacy: 'PUBLIC '}, {privacy: ['public']}, {times: {youtube: 'tomorrow'}}, {times: {youtube: '2027-02-02T10:00'}}, {to: {youtube: 'UC&x'}}, {to: 'youtube'}, {language: 'bn"}'}, {realistic_ai: 'true', privacy: 'public', made_for_kids: false}]) assert(bad(o) > 0, JSON.stringify(o));
  assert.equal(bad({title: 'মা বলল: "$& `x` ${1}"', description: "'); DROP TABLE"}), 0);
  const W = world({'a.mp4': film, 'a.json': '{"__proto__": {"privacy": "public"}, "title": "t"}'});
  assert.equal(W.job().plan.privacy, 'private');
});

test('no key and no upload address in the list, the page, the logs or a mail', () => {
  const W = world({'a.mp4': film, 'a.jpg': 'pppp'});
  W.g.setMail(true);
  W.press('yes');
  W.fail = c => /thumbnails/.test(c.url) ? {s: 400, body: {error: {message: 'bad token=' + KEY + ' Bearer ' + KEY + ' https://x/?upload_id=secret'}}} : null;
  W.rounds(3);
  assert.equal(W.job().fault.c, 'cover_refused');
  assert.equal(W.mails.length, 1);
  const seen = JSON.stringify([W.state(), W.logs, W.mails, Object.entries(W.props).filter(([k]) => k !== 'j:' + W.job().id)]);
  assert(!/ya29|very-secret|upload_id=s/.test(seen), seen);
  assert(!/ya29|very-secret/.test(JSON.stringify(W.props)));
  W.press('skip'); W.rounds(2);
  assert.equal(W.job().state, 'done');
  const X = world({'a.mp4': film});  // an upload address elsewhere never gets the key
  X.location = 'https://evil.example/upload/youtube/v3/videos?x'; X.press('yes'); X.rounds(2);
  assert.equal(X.job().fault.c, 'address');
});

test('ended permission and used-up limit', () => {
  const W = world({'a.mp4': film});
  W.press('yes');
  W.fail = c => /channels/.test(c.url) ? {s: 401} : null;
  W.rounds(2);
  assert.equal(W.job().fault.c, 'permission');
  W.fail = c => c.m === 'post' ? {s: 403, body: {error: {message: 'x', errors: [{reason: 'uploadLimitExceeded'}]}}} : null;
  W.press('again'); W.rounds(3);
  assert.equal(W.job().stage, 'limit');
  assert(W.calls.filter(c => c.m === 'post' && /upload/.test(c.url)).length === 1, 'it waits for hours');
  W.fail = null; W.rounds(2, 400);
  assert.equal(W.videos.length, 1);
});

test('only the owner', () => {
  const W = world({'a.mp4': film}), id = W.job().id;
  for (const who of ['', 'stranger']) {
    W.visitor = who;
    for (const f of ['doGet', 'pageState', 'go', 'start', 'setPause', 'setMail', 'setLang', 'stopEverything', 'channelBack', 'channelLink', 'confirmPage', 'connectMeta', 'disconnect', 'saveClient', 'setSB']) assert.throws(() => W.g[f](true), /owner/, f);
    assert.throws(() => W.g.act(id, 'yes', 'x'), /owner/);
  }
  W.visitor = 'owner';
  const open = [...CODE.split('const PAGE')[0].matchAll(/^function (\w+)\(/gm)].map(m => m[1]).filter(n => !n.endsWith('_'));
  assert.deepEqual(open.sort(), ['act', 'channelBack', 'channelLink', 'confirmPage', 'connectMeta', 'disconnect', 'doGet', 'go', 'pageState', 'saveClient', 'setLang', 'setMail', 'setPause', 'setSB', 'start', 'stopEverything', 'tick'], 'the page can call every function whose name has no _ at its end');
  W.g.stopEverything();
  assert.equal(W.triggers.length, 0);
});

test('timed runs stay within the day; hundreds of films stay within the saved space', () => {
  const W = world({});
  W.props.used = JSON.stringify({day: '2027-01-02', ms: 76 * 60000});
  const n = W.calls.length;
  W.g.tick();
  assert.equal(W.calls.length, n);
  W.time += 86400000; W.g.tick();
  assert(W.calls.length > n && JSON.parse(W.props.used).ms < 60000);
  for (let i = 0; i < 120; i++) W.add('ভিডিও নম্বর ' + i + '.mp4', 'film ' + i);
  for (let i = 0; i < 5; i++) { for (const j of W.state().jobs) if (j.plan && j.state === 'wait') W.press('yes', j); W.rounds(30); }
  assert.equal(new Set(W.videos.map(v => v.title)).size, W.videos.length);
  assert.equal(W.videos.length, 120);
  assert(Object.entries(W.props).reduce((s, [k, v]) => s + Buffer.byteLength(k + v), 0) < 120000);
});

test('the page: text from outside never becomes HTML, and every word is there in three languages', () => {
  const page = world({}).g.doGet().html, js = /<script>([\s\S]*)<\/script>/.exec(page)[1];
  new vm.Script(js);
  assert(!/innerHTML|insertAdjacent|document\.write|eval\(/.test(page) && !/src=|@import/.test(page));
  const words = vm.runInNewContext(/var W=(\{[\s\S]*?\n[\s\S]*?\});\nvar P/.exec(js)[1].replace(/^/, '(') + ')');
  for (const k in words) assert.equal(words[k].length, 3, k);
  const codes = [...CODE.matchAll(/new Fault\('\w+', '(\w+)'/g), ...CODE.matchAll(/stage\('(\w+)'\)/g), ...CODE.matchAll(/notes\.push\('(\w+)'\)/g), ...CODE.matchAll(/c: '(\w+)'/g)].map(m => m[1]);
  for (const c of codes) assert(c in words, 'no words for ' + c);
});
