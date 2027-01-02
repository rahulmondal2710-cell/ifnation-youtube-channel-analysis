// Further channels, Facebook, Instagram and the SBPOST files.
'use strict';
const assert = require('assert'), {test} = require('node:test'), {world, film, once, sum, MB, ME, OTHER} = require('./stand_in.js');

const TEXT = {title: 'দরজা', facebook_caption: 'দরজার ওপারে কী ছিল? #গল্প', instagram_caption: 'আপনি হলে কোথায় যেতেন? #গল্প', ai_label: true};
const make = (to, more = {}, data = film) => {
  const W = world({'গল্প.mp4': data, 'গল্প.json': {...TEXT, to, ...more}, 'গল্প.jpg': 'any cover', 'গল্প.instagram.jpg': 'upright cover'});
  W.connect();
  return W;
};
const yes = W => W.state().jobs.forEach(j => j.state === 'wait' && W.press('yes', j));
const publish = c => /media_publish|videos$/.test(c.url) && (!c.q.payload.upload_phase || c.q.payload.upload_phase === 'finish');

test('one film to three places, each with its own yes, text and cover', () => {
  const W = make({youtube: true, facebook: true, instagram: '@my.insta'});
  W.rounds(2);
  assert.deepEqual([W.videos.length, W.meta.posts.length], [0, 0]);
  assert(!W.calls.some(c => /facebook/.test(c.url) && c.m === 'post' && !/oauth/.test(c.url)), 'something went to Meta without a yes');
  assert.deepEqual(W.state().jobs.map(j => j.plan.channelName), ['আমার চ্যানেল', 'আমার পেজ', '@my.insta']);
  W.press('yes', W.state().jobs[2]); W.rounds(3);
  assert.deepEqual([W.videos.length, W.meta.posts.length], [0, 1]);
  yes(W); W.rounds(3);
  const [ig, fb] = W.meta.posts;
  assert.deepEqual([ig.caption, ig.film, ig.cover, ig.ai], [TEXT.instagram_caption, sum(film), sum(Buffer.from('upright cover')), 'true']);
  assert.deepEqual([fb.caption, fb.film, fb.cover, fb.published], [TEXT.facebook_caption, sum(film), sum(Buffer.from('any cover')), true]);
  assert.equal(W.videos.length, 1);
  assert(W.state().jobs.every(j => j.state === 'done' && /^https:/.test(j.link)));
  W.rounds(5);
  assert.equal(W.meta.posts.length, 2);
});

test('cut, lost or killed at every request to Facebook and Instagram: never two posts, never a public one without its cover', () => {
  for (const place of ['facebook', 'instagram']) {
    const go = () => { const W = make({[place]: true}); W.meta.step = MB; yes(W); return W; };
    const plain = go(), from = plain.calls.length;
    plain.rounds(3);
    const many = plain.calls.length - from;
    assert(many > 15 && plain.meta.posts.length === 1);
    for (const how of ['cut', 'lost', 'kill', {s: 500}, {s: 400, body: {error: {code: 2, is_transient: true}}}]) for (let i = 1; i <= many; i++) {
      const W = go(), base = W.calls.length;
      let hit;
      W.fail = (c, n) => n !== base + i ? null : (hit = c, how.body && !/facebook/.test(c.url) ? null : how);
      W.rounds(25);
      const at = place + ' ' + JSON.stringify(how) + ' ' + i + ' ' + hit.url.slice(0, 90) + JSON.stringify(W.job());
      if (publish(hit) && how !== 'lost' && how !== 'kill') {  // it did not arrive, but nobody can know: it stops and asks
        assert.deepEqual([W.meta.posts.length, W.job().state, W.job().fault && W.job().fault.c], [0, 'stop', 'lost'], at);
        W.press('resend'); W.rounds(2);
        assert.equal(W.meta.posts.length, 0);
        W.press('yes'); W.rounds(4);
        assert.deepEqual([W.meta.posts.length, W.job().fault.c], [0, 'still_there'], at);  // not before the earlier one has surely ended
        W.time += 25 * 3600000; W.press('again'); W.rounds(4);
      }
      assert(W.meta.posts.length, at);
      assert.deepEqual([W.meta.posts.length, W.meta.posts[0].film, W.job().state], [1, sum(film), 'done'], at);
      assert(W.meta.posts[0].cover, at);
    }
  }
});

test('"send again" after all, though the earlier try did arrive late: it is found and not repeated', () => {
  for (const place of ['facebook', 'instagram']) {
    const W = make({[place]: true});
    yes(W);
    W.fail = c => publish(c) ? 'cut' : null;
    W.rounds(20);
    assert.equal(W.job().fault.c, 'lost');
    W.fail = null;
    Object.values(W.meta.boxes).forEach(b => { b.status = 'PUBLISHED'; });
    Object.values(W.meta.videos).forEach(v => { v.published = true; });
    W.press('resend'); W.rounds(1); W.press('yes'); W.rounds(3);
    assert.deepEqual([W.meta.posts.length, W.job().fault.c], [0, 'sent_before']);
  }
});

test('one place fails, the others go on', () => {
  const W = make({youtube: true, facebook: true, instagram: true});
  yes(W);
  W.fail = c => /graph-video/.test(c.url) ? {s: 400, body: {error: {code: 100, message: 'bad'}}} : null;
  W.rounds(8);
  assert.deepEqual(W.state().jobs.map(j => j.state), ['done', 'stop', 'done']);
});

test('a wrong page or account stops everything', () => {
  for (const [place, k] of [['facebook', 'page'], ['instagram', 'ig']]) for (const late of [false, true]) {
    const W = make({[place]: true});
    yes(W);
    if (late) W.fail = once(c => /rupload|graph-video/.test(c.url), 'hook'), W.hook = () => { W.meta[k] = '999'; };
    else W.meta[k] = '999';
    W.rounds(3);
    assert.deepEqual([W.meta.posts.length, W.state().pause.c], [0, 'wrong_page']);
  }
});

test('the text, film or cover changes after the yes, also in the middle', () => {
  for (const place of ['facebook', 'instagram']) for (const what of ['text', 'film', 'cover']) for (const late of [false, true]) {
    const W = make({[place]: true}), change = () => {
      if (what === 'text') W.change(W.files[1], {...TEXT, to: {[place]: true}, [place + '_caption']: 'নতুন লেখা'});
      if (what === 'film') W.change(W.files[0], 'another film');
      if (what === 'cover') W.change(W.files[place === 'facebook' ? 2 : 3], 'another cover');
    };
    W.meta.ready = !late;
    yes(W);
    if (late && place === 'instagram') { W.rounds(1); change(); W.meta.ready = true; Object.values(W.meta.boxes).forEach(b => { b.status = 'FINISHED'; }); } else if (late && what === 'film') { W.meta.ready = true; W.fail = once(c => /graph-video/.test(c.url), 'hook'); W.hook = change; } else change();
    W.rounds(3);
    assert.deepEqual([W.meta.posts.length, W.job().state], [0, 'wait'], [place, what, late].join());
    W.meta.ready = true;
    W.press('yes'); W.rounds(4);
    assert.equal(W.meta.posts.length, 1);
    assert.equal(W.meta.posts[0].film, W.files[0].sha256Checksum);
  }
});

test('a planned time: prepared before, public only then; much too late asks again', () => {
  for (const place of ['facebook', 'instagram']) {
    const at = '2027-01-02T18:00:00Z', W = make({[place]: true}, {times: {[place]: at}});
    yes(W);
    for (let i = 0; i < 60 && W.time < Date.parse(at); i++) { W.run(); assert.equal(W.meta.posts.length, 0); if (W.time < Date.parse(at) - 3 * 3600000) assert(!W.calls.some(c => /facebook/.test(c.url) && c.m === 'post' && !/oauth/.test(c.url))); W.time += 15 * 60000; }
    assert(W.calls.some(c => /rupload|graph-video/.test(c.url)));
    W.rounds(2);
    assert.equal(W.meta.posts.length, 1);
    const X = make({[place]: true}, {times: {[place]: at}});
    yes(X); X.g.setPause(true); X.time += 40 * 3600000; X.g.setPause(false); X.rounds(3);
    assert.deepEqual([X.meta.posts.length, X.job().state, X.job().plan.bad[0].c], [0, 'wait', 'time_over']);
  }
});

test('the same text or film is not posted twice; a first Facebook trial can stay unpublished', () => {
  for (const place of ['facebook', 'instagram']) {
    const W = make({[place]: true});
    W.meta.posts.push({ig: place === 'instagram', id: '5', caption: TEXT[place + '_caption'] + ' '});
    yes(W); W.rounds(2);
    assert.deepEqual([W.meta.posts.length, W.job().fault.c], [1, 'same_title']);
    const X = make({[place]: true});
    yes(X); X.rounds(3);
    X.add('b.mp4', film); X.add('b.json', {...TEXT, to: {[place]: true}, [place + '_caption']: 'আরেকটা লেখা'});
    yes(X); X.rounds(3);
    assert.deepEqual([X.meta.posts.length, X.state().jobs[1].fault.c], [1, 'sent_before']);
  }
  const H = make({facebook: true}, {facebook_published: false});
  assert.equal(H.job().plan.privacy, 'hidden');
  yes(H); H.rounds(3);
  assert.deepEqual([H.meta.posts[0].published, H.job().state, H.state().log[0].c], [false, 'done', 'done_facebook_hidden']);
});

test('pause and no right before the last step', () => {
  for (const place of ['facebook', 'instagram']) for (const how of ['pause', 'no']) {
    const W = make({[place]: true}), id = W.job().id;
    yes(W);
    W.hook = () => how === 'pause' ? W.g.setPause(true) : W.g.act(id, 'no', '');
    W.fail = once(c => /rupload|graph-video/.test(c.url), 'hook');
    W.rounds(4);
    assert.equal(W.meta.posts.length, 0);
  }
});

test('captions: our rules', () => {
  const bad = c => make({instagram: true}, {instagram_caption: c}).job().plan.bad.map(b => b.c);
  for (const [c, want] of [['', 'caption_none'], ['ক'.repeat(2201), 'caption_long'], ['#ক #খ #গ #ঘ #ঙ #চ', 'caption_tags'], ['দেখুন https://x.y', 'caption_link'], ['see site.com', 'caption_link'], ['bit.ly/a', 'caption_link'], ['Subscribe now', 'caption_subscribe'], ['সাবস্ক্রাইব করুন', 'caption_subscribe']]) assert(bad(c).includes(want), c);
  for (const c of ['What now? Follow for more. #a #b #c #d #e', 'শেষ।তারপর', 'The end.In the night', 'মা বলল: <b>"$&"</b>']) assert.deepEqual(bad(c), [], c);
  assert(make({instagram: true}, {ai_label: 'true'}).job().plan.bad.length);
});

test('a limit that is used up, an ended key, a refused cover', () => {
  const W = make({instagram: true});
  W.meta.used = 50; yes(W); W.rounds(2);
  assert.equal(W.job().stage, 'limit');
  W.meta.used = 0; W.meta.token = 'EAAnewTokenOfThePage1'; W.time += 7 * 3600000; W.rounds(2);
  assert.equal(W.job().fault.c, 'meta_ended');
  W.meta.token = 'EAApageTokenSecret123'; W.connect(); W.press('again'); W.rounds(3);
  assert.equal(W.meta.posts.length, 1);
  const X = make({facebook: true});
  X.fail = c => publish(c) && c.q.payload.thumb ? {s: 400, body: {error: {code: 100, message: 'thumb'}}} : null;
  yes(X); X.rounds(3);
  assert.deepEqual([X.job().fault.c, X.meta.posts.length], ['cover_or_film', 0]);
  X.press('skip'); X.rounds(4);
  assert.deepEqual([X.meta.posts.length, X.job().state], [1, 'done']);
});

test('a reel over 48 MB goes in pieces; if Instagram refuses pieces, it stops with that reason', () => {
  const big = Buffer.alloc(70 * MB, 3), W = make({instagram: true}, {}, big);
  assert(W.job().plan.notes.includes('ig_big'));
  yes(W); W.rounds(3);
  assert.equal(W.meta.posts[0].film, sum(big));
  const X = make({instagram: true}, {}, big);
  X.fail = c => /rupload/.test(c.url) ? {s: 400, body: {debug_info: {retriable: false, type: 'PartialRequestError', message: 'x'}}} : null;
  yes(X); X.rounds(8);
  assert.deepEqual([X.meta.posts.length, X.job().fault.c], [0, 'ig_big']);
});

test('several channels: each film to its own, with its own key; an ended sign-in stops only that one', () => {
  const W = world({'a.mp4': film, 'a.json': {to: {youtube: OTHER}}, 'b.mp4': 'film b', 'b.json': {to: {youtube: ME}}, 'c.mp4': 'film c'});
  assert.equal(W.job().plan.bad[0].c, 'not_connected');
  assert(W.join(OTHER).includes(OTHER));
  const s = W.state();
  assert(s.jobs[2].plan.bad.some(b => b.d === 'to.youtube'), 'with two channels a film must name one');
  yes(W); W.rounds(3);
  assert.deepEqual(W.videos.map(v => [v.channel, v.sum]), [[OTHER, sum(film)], [ME, sum(Buffer.from('film b'))]]);
  W.add('d.mp4', 'film d'); W.add('d.json', {to: {youtube: OTHER}}); W.add('e.mp4', 'film e'); W.add('e.json', {to: {youtube: ME}});
  W.ended = true; yes(W); W.rounds(3);
  const by = n => W.state().jobs.find(j => j.name === n);
  assert.deepEqual([by('d.mp4').fault.c, by('e.mp4').state], ['sign_ended', 'done']);
});

test('the sign-in: only the own word once, only with every permission, only the own client file', () => {
  const W = world({});
  const file = (o, back = W.g.channelLink().back) => W.g.saveClient(JSON.stringify(o || {web: {client_id: 'x.apps.googleusercontent.com', client_secret: 'GOCSPX-hidden-secret', redirect_uris: [back]}}));
  assert.equal(file({installed: {}}).c, 'client_file');
  assert.equal(file(null, 'https://evil.example').c, 'client_address');
  assert.equal(file(), undefined);
  const link = new URL(W.g.channelLink().link), word = JSON.parse(W.props.once);
  assert.equal(link.host, 'accounts.google.com');
  assert(!link.href.includes('GOCSPX'));
  W.g.channelBack({parameter: {code: OTHER, once: 'wrong'}}); W.g.channelBack({parameter: {code: OTHER, once: word}});
  assert(!('k:c:' + OTHER in W.props));
  W.scope = 'openid'; W.join(OTHER);
  assert(!('k:c:' + OTHER in W.props));
  W.scope = ''; W.join(OTHER);
  assert('k:c:' + OTHER in W.props);
  W.g.disconnect('c', OTHER);
  assert(!('k:c:' + OTHER in W.props));
});

test('no key reaches the page, a log or a mail; missing rights are named', () => {
  const W = make({youtube: true, facebook: true, instagram: true});
  W.join(OTHER); W.g.setMail(true); yes(W);
  W.fail = c => /upload|photos|videos/.test(c.url) && c.m === 'post' ? {s: 400, body: {error: {code: 100, message: 'x EAApageTokenSecret123 1//abc GOCSPX-hidden-secret ya29.own-x a token=EAApageTokenSecret123'}}} : null;
  W.rounds(8);
  const seen = JSON.stringify([W.state(), W.logs, W.mails, W.g.channelLink(), Object.entries(W.props).filter(([k]) => !/^k:/.test(k))]);
  assert(W.mails.length && !/EAA\w|GOCSPX|1\/\/|ya29|a1b2c3/.test(seen), seen);
  assert(!/a1b2c3|EAAlong|EAAshort/.test(JSON.stringify(W.props)), 'the app secret and the own key of the owner are not kept');
  W.meta.rights.pop();
  assert.deepEqual({...W.g.connectMeta('123456789', 'a1b2c3d4e5f6a7b8c9d0', 'EAAshortUserToken123456')}, {c: 'meta_rights', d: 'instagram_content_publish'});
  assert(!/a1b2/.test(JSON.stringify(W.g.connectMeta('123456789', 'a1b2c3d4e5f6a7b8c9ff', 'EAAshortUserToken123456'))));
});

test('SBPOST files: off at first; later only new ones, without what is marked as sent, and never beside a mark that appears', () => {
  const W = world({}), say = (at, more = '') => `AT ${at} YT abcdefghijk\nTITLE শিরোনাম\n---\nগল্পটা কেমন লাগল?${more}`;
  const sb = (n, d, data = n) => W.add(n, data, {parent: 'else', description: d});
  W.connect();
  sb('SBPOST-2027-01-02-s1.mp4', say('2027-01-02T09:00:00Z'));
  sb('SBPOST-2027-01-02-s2.mp4', say('2027-01-02 10:00 UTC', '\nFB-SENT'));
  sb('SBPOST-2027-01-02-long.mp4', say('2027-01-02T11:00Z'));
  sb('SBPOST-2027-01-01-s1.mp4', say('2027-01-01T09:00:00Z'));
  sb('SBPOST-2027-01-03-s1.mp4', 'AT soon'); sb('SBPOST-x.mp4', say('2027-01-02T09:00:00Z'));
  assert.equal(W.state().jobs.length, 0);
  assert.throws(() => W.g.setSB('100200300'));
  W.g.setSB('100200300', true);
  const s = W.state();
  assert.deepEqual(s.jobs.map(j => j.name.slice(18) + j.place), ['s1.mp4facebook', 's1.mp4instagram', 's2.mp4instagram', 'long.mp4facebook']);
  assert(s.jobs.every(j => j.plan.caption === 'গল্পটা কেমন লাগল?' && !j.plan.bad.length), JSON.stringify(s.jobs.map(j => j.plan.bad)));
  yes(W);
  W.rounds(2);
  assert.equal(W.meta.posts.length, 0, 'not before its time');
  W.files[0].description += '\nIG-SENT\nFB-SENT';  // the old job was not off after all
  W.rounds(30);
  assert.equal(W.meta.posts.filter(p => p.film === W.files[0].sha256Checksum).length, 0);
  assert(W.meta.posts.length >= 1);
  W.g.setSB('');
  assert.equal(W.state().jobs.length, 0);
});

test('pausing in the middle of a round forgets nothing', () => {
  const W = world({'a.mp4': film, 'b.mp4': 'b', 'c.mp4': 'c'});
  W.state().jobs.forEach(j => W.press('yes', j));
  W.processing = 'processing'; W.add('a.jpg', 'pppp'); W.press('yes'); W.rounds(1);
  const n = Object.keys(W.props).filter(k => k[0] === 'j').length;
  W.time += 3600000; W.hook = () => W.g.setPause(true); W.fail = once(c => /channels/.test(c.url), 'hook');
  W.rounds(1);
  assert.equal(Object.keys(W.props).filter(k => k[0] === 'j').length, n);
});
