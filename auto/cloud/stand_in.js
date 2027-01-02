// Stand-in Google and Meta servers, with the limits of Apps Script (50 MB a request, 9 KB a saved value). No network. Used by the test_*.js files.
'use strict';
const fs = require('fs'), vm = require('vm'), crypto = require('crypto'), path = require('path'), assert = require('assert');
// The real blocked page stands in Code.gs only as a hash; the tests block an invented number in its place.
const BLOCKED = '900000000000001', MB = 1 << 20, BLOCKED_HASH = require('crypto').createHash('sha256').update(BLOCKED).digest('hex');
const CODE = fs.readFileSync(path.join(__dirname, 'Code.gs'), 'utf8').replace(/const NEVER = \['[0-9a-f]{64}'\]/, `const NEVER = ['${BLOCKED_HASH}']`);
if (!CODE.includes(BLOCKED_HASH)) throw new Error('blocked page not found in Code.gs');
const ME = 'UC' + 'a'.repeat(22), OTHER = 'UC' + 'b'.repeat(22), KEY = 'ya29.very-secret-key', sum = b => crypto.createHash('sha256').update(b).digest('hex');

class Killed extends Error {}
function world(files = {}, piece = 0) {  // piece: smaller pieces than the real 16 MB, for the long tests
  const W = {props: {}, files: [], videos: [], sessions: {}, lists: [], calls: [], mails: [], logs: [], triggers: [], time: Date.parse('2027-01-02T06:00:00Z'), channel: ME, me: 'owner', visitor: 'owner', fail: null, processing: 'succeeded', lock: false, n: 0};
  const dead = () => { if (W.dead) throw new Killed('killed'); };
  const blob = (data, type) => ({getBytes: () => new Int8Array(Buffer.from(data)), data: Buffer.from(data), type, setName() { return this; }, setContentType() { return this; }});
  const reply = (s, body, h = {}) => ({getResponseCode: () => s, getHeaders: () => h, getContentText: () => Buffer.isBuffer(body) ? body.toString() : typeof body === 'string' ? body : JSON.stringify(body || {}), getBlob: () => blob(body)});
  W.add = (name, data, more = {}) => {
    data = Buffer.isBuffer(data) ? data : Buffer.from(typeof data === 'string' ? data : JSON.stringify(data));
    const f = {id: 'file-' + ++W.n + '-abcdef', name, data, size: String(data.length), mimeType: 'x/y', sha256Checksum: sum(data), ownedByMe: true, webViewLink: 'https://drive.google.com/file/d/x', parent: 'folder1', ...more};
    W.files.push(f);
    return f;
  };
  W.change = (f, data) => { f.data = Buffer.from(typeof data === 'string' ? data : JSON.stringify(data)); f.size = String(f.data.length); f.sha256Checksum = sum(f.data); };
  const show = v => ({id: v.id, snippet: {title: v.title, description: v.description, channelId: v.channel, publishedAt: new Date(v.t).toISOString(), resourceId: {videoId: v.id}}, status: {privacyStatus: v.privacy, publishAt: v.publishAt, uploadStatus: W.processing === 'succeeded' ? 'processed' : 'uploaded'}, processingDetails: {processingStatus: W.processing}});
  const own = q => { const t = (q.headers.Authorization || '').replace('Bearer ', ''); return t === KEY ? W.channel : t.startsWith('ya29.own-') ? t.slice(9) : null; };
  const google = (m, url, q) => {
    const u = new URL(url), p = u.pathname, g = k => u.searchParams.get(k), body = typeof q.payload === 'string' ? JSON.parse(q.payload) : null, H = q.headers;
    if (p === '/drive/v3/files' && m === 'post') { W.folder = 'folder1'; return reply(200, {id: 'folder1'}); }
    if (p === '/drive/v3/files') return reply(200, {files: W.files.filter(f => !f.trashed && (g('q').includes('SBPOST') ? f.parent !== 'folder1' && f.name.includes('SBPOST-') : f.parent === 'folder1')).map(({data, parent, ...f}) => f)});
    if (p.startsWith('/drive/v3/files/')) {
      const id = p.split('/').pop(), f = W.files.find(x => x.id === id);
      if (id === 'folder1') return reply(200, {id, trashed: false});
      if (!f) return reply(404, {error: {message: 'File not found'}});
      if (g('alt') !== 'media') return reply(200, {...f, data: 0});
      if (!H.Range) return reply(200, f.data);
      const [, a, b] = /bytes=(\d+)-(\d+)/.exec(H.Range).map(Number), part = f.data.subarray(a, b + 1);
      return reply(206, part, {'Content-Range': `bytes ${a}-${a + part.length - 1}/${f.data.length}`});
    }
    if (p === '/youtube/v3/channels') return reply(200, {items: [].concat(own(q)).filter(Boolean).map(id => ({id, snippet: {title: id === ME ? 'আমার চ্যানেল' : 'Other'}}))});
    if (p === '/upload/youtube/v3/videos' && m === 'post') {
      const id = 's' + ++W.n;
      W.sessions[id] = {size: +H['X-Upload-Content-Length'], got: 0, sum: crypto.createHash('sha256'), about: body};
      return reply(200, '', {Location: W.location || `https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&upload_id=${id}`});
    }
    if (p === '/upload/youtube/v3/videos') {
      const s = W.sessions[g('upload_id')], [, a, b, size] = /bytes (?:(\d+)-(\d+)|\*)\/(\d+)/.exec(H['Content-Range']) || [];
      if (!s || s.gone) return reply(404, {error: {message: 'gone'}});
      assert.equal(+size, s.size);
      if (a !== undefined && !s.id) {
        assert.equal(+a, s.got, 'the next piece follows the last one');
        let d = q.payload.data;
        assert.equal(d.length, b - a + 1);
        if (W.part) { d = d.subarray(0, W.part); W.part = 0; s.sum.update(d); s.got += d.length; return reply(503, {}); }  // only a part arrived
        if (+b !== s.size - 1) assert.equal(d.length % (256 * 1024), 0);
        s.sum.update(d); s.got += d.length;
        if (s.got === s.size) {
          s.id = 'video' + ++W.n;
          W.videos.push({id: s.id, title: s.about.snippet.title, description: s.about.snippet.description, channel: own(q), privacy: s.about.status.privacyStatus, sum: s.sum.digest('hex'), t: W.time});
        }
      }
      if (s.id) return reply(200, show(W.videos.find(v => v.id === s.id)));
      return reply(308, '', s.got ? {Range: 'bytes=0-' + (s.got - 1)} : {});
    }
    if (p === '/upload/youtube/v3/thumbnails/set') { W.videos.find(v => v.id === g('videoId')).thumb = sum(q.payload.data); return reply(200, {}); }
    if (p === '/youtube/v3/videos' && m === 'get') return reply(200, {items: W.videos.filter(v => v.id === g('id')).map(show)});
    if (p === '/youtube/v3/videos') {
      const v = W.videos.find(x => x.id === body.id);
      v.privacy = body.status.privacyStatus; v.publishAt = body.status.publishAt;
      if (body.snippet) v.title = body.snippet.title;
      return reply(200, show(v));
    }
    if (p === '/youtube/v3/playlistItems' && m === 'get') return reply(200, {items: g('playlistId').startsWith('UU') ? W.videos.filter(v => v.channel.slice(2) === g('playlistId').slice(2)).map(show) : W.lists.filter(x => x === g('playlistId') + g('videoId')).map(id => ({id}))});
    if (p === '/youtube/v3/playlistItems') { W.lists.push(body.snippet.playlistId + body.snippet.resourceId.videoId); return reply(200, {}); }
    if (url === 'https://oauth2.googleapis.com/token') {
      const f = q.payload;
      if (W.ended || f.client_secret !== 'GOCSPX-hidden-secret') return reply(400, {error: 'invalid_grant', error_description: f.refresh_token});
      return reply(200, f.grant_type === 'refresh_token' ? {access_token: 'ya29.own-' + f.refresh_token.slice(3)} : {access_token: 'ya29.own-' + f.code, refresh_token: '1//' + f.code, scope: W.scope || 'https://www.googleapis.com/auth/youtube'});
    }
    throw new Error('not in the stand-in: ' + m + ' ' + url);
  };
  // ---- Meta
  const PAGE = '100200300', IG = '17840001', PT = 'EAApageTokenSecret123';
  W.meta = {videos: {}, boxes: {}, photos: {}, posts: [], token: PT, page: PAGE, ig: IG, rights: ['pages_show_list', 'pages_read_engagement', 'pages_manage_posts', 'instagram_basic', 'instagram_content_publish'], ready: true, step: 20 * MB};
  const M = W.meta, no = (code, more) => reply(400, {error: {code, message: 'refused', ...more}});
  const meta = (m, url, q) => {
    const u = new URL(url), p = u.pathname.replace('/v25.0/', '/').slice(1), g = k => u.searchParams.get(k), key = (q.headers.Authorization || '').replace(/^(Bearer|OAuth) /, ''), F = q.payload || {};
    if (p === 'oauth/access_token') return m === 'post' && F.client_secret === 'a1b2c3d4e5f6a7b8c9d0' ? reply(200, {access_token: 'EAAlongUserToken12345'}) : no(1, {message: 'bad ' + F.client_secret});
    if (key === 'EAAlongUserToken12345') {
      if (p === 'me/permissions') return reply(200, {data: M.rights.map(x => ({permission: x, status: 'granted'}))});
      if (p === 'me/accounts') return reply(200, {data: M.list || [{id: PAGE, name: 'আমার পেজ', access_token: PT, instagram_business_account: {id: IG, username: 'my.insta'}}]});
    }
    if (key !== M.token) return no(190);
    if (u.hostname === 'rupload.facebook.com') {
      assert(q.headers.Authorization.startsWith('OAuth '));
      const b = M.boxes[p.split('/').pop()], d = q.payload.data;
      assert.equal(+q.headers.offset, b.got);
      b.sum.update(d); b.got += d.length; b.size = +q.headers.file_size;
      if (b.got === b.size) { b.status = M.ready ? 'FINISHED' : 'IN_PROGRESS'; b.film = b.sum.digest('hex'); }
      return reply(200, {success: true});
    }
    if (p === 'me') return reply(200, {id: M.page});
    if (p === IG) return reply(200, {id: M.ig});
    if (p === PAGE + '/photos') { const id = String(++W.n); assert.deepEqual([F.published, F.temporary], ['false', 'true']); M.photos[id] = sum(F.source.data); return reply(200, {id}); }
    if (M.photos[p]) return reply(200, {images: [{width: 10, source: 'https://x.fbcdn.net/small'}, {width: 1080, source: 'https://x.fbcdn.net/' + p}]});
    if (p === IG + '/content_publishing_limit') return reply(200, {data: [{quota_usage: M.used || 0, config: {quota_total: 50}}]});
    if (p === IG + '/media' && m === 'get') return reply(200, {data: M.posts.filter(x => x.ig).map(x => ({id: x.id, caption: x.caption, permalink: 'https://www.instagram.com/reel/' + x.id + '/'}))});
    if (p === IG + '/media') { const id = String(++W.n); M.boxes[id] = {t: W.time, got: 0, sum: crypto.createHash('sha256'), status: 'IN_PROGRESS', ...F}; return reply(200, {id}); }
    if (p === IG + '/media_publish') {
      const b = M.boxes[F.creation_id];
      if (b.status !== 'FINISHED') return no(9007);
      b.status = 'PUBLISHED';
      const id = String(++W.n);
      M.posts.push({ig: true, id, caption: b.caption, film: b.film, cover: M.photos[(b.cover_url || '').split('/').pop()], ai: b.is_ai_generated});
      return reply(200, {id});
    }
    if (M.boxes[p]) return reply(200, {status_code: M.boxes[p].status !== 'PUBLISHED' && W.time - M.boxes[p].t > 86400000 ? 'EXPIRED' : M.boxes[p].status});
    if (M.posts.some(x => x.ig && x.id === p)) return reply(200, {id: p, permalink: 'https://www.instagram.com/reel/' + p + '/'});
    if (p === PAGE + '/videos' && m === 'get') return reply(200, {data: M.posts.filter(x => !x.ig).map(x => ({id: x.id, description: x.caption}))});
    if (p === PAGE + '/videos') {
      assert.equal(u.hostname, 'graph-video.facebook.com');
      if (F.upload_phase === 'start') { const id = String(++W.n); M.videos[id] = {t: W.time, id, size: +F.file_size, got: 0, sum: crypto.createHash('sha256'), status: 'uploading'}; return reply(200, {video_id: id, upload_session_id: 's' + id, start_offset: '0', end_offset: String(Math.min(M.step, +F.file_size))}); }
      const v = M.videos[F.upload_session_id.slice(1)];
      if (F.upload_phase === 'transfer') {
        if (+F.start_offset !== v.got) return no(6000, {error_subcode: 1363037});
        v.sum.update(F.video_file_chunk.data); v.got += F.video_file_chunk.data.length;
        return reply(200, {start_offset: String(v.got), end_offset: String(Math.min(v.got + M.step, v.size))});
      }
      assert.equal(v.got, v.size);
      if (!v.sent) { v.sent = true; v.status = M.ready ? 'ready' : 'processing'; v.published = F.published === 'true'; M.posts.push({id: v.id, caption: F.description, title: F.title, film: v.sum.digest('hex'), cover: F.thumb && sum(F.thumb.data), published: v.published}); }
      return reply(200, {success: true});
    }
    if (M.videos[p]) return reply(200, {published: !!M.videos[p].published, status: {video_status: !M.videos[p].sent && W.time - M.videos[p].t > 86400000 ? 'expired' : M.videos[p].status}, permalink_url: '/' + PAGE + '/videos/' + p + '/'});
    throw new Error('not in the stand-in: ' + m + ' ' + url);
  };
  W.connect = () => { assert.equal(ctx.connectMeta('123456789', 'a1b2c3d4e5f6a7b8c9d0', 'EAAshortUserToken123456'), undefined); if (!W.unsure) ctx.confirmPage(M.list ? M.list[0].id : PAGE); };
  W.join = id => {  // a further channel, chosen in Google's own window
    ctx.saveClient(JSON.stringify({web: {client_id: 'x-1.apps.googleusercontent.com', client_secret: 'GOCSPX-hidden-secret', redirect_uris: [ctx.channelLink().back]}}));
    ctx.channelLink();
    return ctx.channelBack({parameter: {code: id, once: JSON.parse(W.props.once)}}).html;
  };
  const ctx = {
    console: {log: x => W.logs.push(String(x))}, URL,
    UrlFetchApp: {fetch(url, q) {
      dead();
      const auth = String(q.headers.Authorization || ''), host = new URL(url).hostname;
      assert(/ya29/.test(auth) ? host === 'www.googleapis.com' : /EAA/.test(auth) ? /^(graph|graph-video|rupload)\.facebook\.com$/.test(host) : !auth, 'a key went to ' + url);
      assert.equal(q.followRedirects, false);
      if (q.payload && q.payload.data) assert(q.payload.data.length <= 50 * MB, 'over 50 MB');
      const call = {m: q.method, url, q}, n = W.calls.push(call);
      assert(!/EAA|a1b2c3|ya29|GOCSPX|1%2F%2F|1\/\//.test(url), 'a key in an address: ' + url);
      W.time += 1000 + (q.payload && q.payload.data ? 3000 : 0);
      const how = W.fail && W.fail(call, n);
      if (how === 'cut') throw new Error('Address unavailable: ' + url + ' ' + KEY);
      if (how && how.s) return reply(how.s, how.body || {error: {message: 'no ' + KEY}});
      let a;
      try {
        a = (/facebook/.test(url) ? meta : google)(q.method, url, q);
        for (const x of Object.values(typeof q.payload === 'object' && q.payload || {})) assert(!x || !x.data || x.data.length <= 50 * MB, 'over 50 MB');
      } catch (e) {  // a fault in the test itself, or a promise broken towards Google: never to be taken for a broken line
        console.error(e);
        process.exit(1);
      }
      if (a.getResponseCode() === 206 && a.getBlob().data.length > 50 * MB) throw new Error('over 50 MB');
      if (how === 'lost') throw new Error('Timeout: ' + url);  // it arrived, the answer did not
      if (how === 'kill') { W.dead = true; throw new Killed('killed'); }
      if (how === 'hook') W.hook();
      return a;
    }},
    PropertiesService: {getScriptProperties: () => ({
      getProperty: k => (dead(), k in W.props ? W.props[k] : null), getProperties: () => (dead(), {...W.props}), deleteProperty: k => { dead(); delete W.props[k]; },
      setProperty: (k, v) => { dead(); assert(Buffer.byteLength(v) <= 9216, 'a saved value is over 9 KB: ' + k); W.props[k] = v; }})},
    LockService: {getScriptLock: () => ({tryLock: () => W.lock ? false : (W.lock = true), releaseLock: () => { W.lock = false; }})},
    ScriptApp: {getScriptId: () => 'SCRIPT', newStateToken: () => { const t = {createToken: () => 'state'}; for (const k of ['withMethod', 'withArgument', 'withTimeout']) t[k] = () => t; return t; }, getOAuthToken: () => KEY, getProjectTriggers: () => W.triggers, newTrigger: f => ({timeBased: () => ({everyMinutes: () => ({create: () => W.triggers.push({getHandlerFunction: () => f})})})}), deleteTrigger: t => { W.triggers = W.triggers.filter(x => x !== t); }},
    Session: {getEffectiveUser: () => ({getEmail: () => W.me}), getActiveUser: () => ({getEmail: () => W.visitor})},
    HtmlService: {createHtmlOutput: h => ({setTitle() { return this; }, addMetaTag() { return this; }, html: h})},
    MailApp: {sendEmail: (...a) => W.mails.push(a)},
    Utilities: {getUuid: () => 'uuid-' + ++W.n,DigestAlgorithm: {SHA_256: 1}, Charset: {UTF_8: 1}, computeDigest: (a, t) => [...crypto.createHash('sha256').update(typeof t === 'string' ? t : Buffer.from(t.buffer ? new Uint8Array(t.buffer, t.byteOffset, t.byteLength) : t)).digest()].map(b => b > 127 ? b - 256 : b), newBlob: t => ({getBytes: () => [...Buffer.from(t)]})},
  };
  vm.createContext(ctx);
  vm.runInContext(piece ? CODE.replace('const PIECE = 16 * MB;', 'const PIECE = ' + piece + ';') : CODE, ctx);
  ctx.now_ = () => W.time;
  W.g = ctx;
  W.start = () => ctx.start();
  W.state = () => JSON.parse(JSON.stringify(ctx.pageState()));
  W.job = () => W.state().jobs[0];
  W.press = (what, j = W.job()) => ctx.act(j.id, what, j.plan && j.plan.hash);
  W.run = () => { const was = W.dead; W.dead = false; if (was) W.lock = false; try { return ctx.run_(); } catch (e) { if (!(e.message === 'killed')) throw e; W.lock = false; } };
  W.rounds = (n = 12, min = 11) => { for (let i = 0; i < n; i++) { W.run(); W.time += min * 60000; } };
  for (const k in files) W.add(k, files[k]);
  W.start();
  return W;
}

const film = Buffer.alloc(3 * MB, 7), isLast = c => c.m === 'put' && /upload/.test(c.url) && /bytes (\d+)-(\d+)\/(\d+)/.test(c.q.headers['Content-Range']) && +RegExp.$2 === RegExp.$3 - 1;
const once = (test, how) => { let did = false; return c => !did && test(c) ? (did = true, how) : null; };

module.exports = {BLOCKED, world, film, isLast, once, sum, CODE, MB, ME, OTHER, KEY};
