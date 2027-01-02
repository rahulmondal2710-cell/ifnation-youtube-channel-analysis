/**
 * Auto Upload, cloud version: runs in the owner's own Google account (Google Apps Script). Setup: SETUP_BN.md. Tests: node test_cloud.js
 *
 * Put a video in the Drive folder "Auto Upload" (made by start), with the details beside it as same-name.json and a cover as same-name.jpg.
 * Nothing is sent before the owner's yes on the page; a yes counts only for the text, film and cover that the page showed.
 * The code can delete nothing. Keys of further channels and of Meta lie in the script properties (names beginning with "k:"); they never reach the page,
 * a log or a mail, and each goes only to the address it belongs to. One file may go to YouTube, Facebook and Instagram; each place works alone.
 */

const API = 'https://www.googleapis.com';
const MB = 1024 * 1024;
const PIECE = 16 * MB;            // Apps Script moves at most 50 MB in one request; YouTube wants multiples of 256 KB
const WORK_MS = 150 * 1000;       // no new piece after this; a run is ended by Google after 6 minutes
const FETCH_S = 70;               // two requests of this length still fit in before that
const DAY_MS = 75 * 60 * 1000;    // of the 90 minutes that Google gives to timed runs in a day
const EARLY_MS = 3 * 3600 * 1000; // a planned Facebook or Instagram film is prepared this long before its time
const LATE_MS = 12 * 3600 * 1000; // a planned time that passed longer ago than this needs a new yes
const V = '/v25.0/';
const GRAPH = 'https://graph.facebook.com' + V, GRAPH_VIDEO = 'https://graph-video.facebook.com' + V, RUPLOAD = 'https://rupload.facebook.com/ig-api-upload' + V;
const SIGN = 'https://oauth2.googleapis.com/token';
const DOORS = {google: [API + '/'], sign: [SIGN], meta: [GRAPH, GRAPH_VIDEO, RUPLOAD]};  // which key may go where
const META_NEEDS = ['pages_show_list', 'pages_read_engagement', 'pages_manage_posts', 'instagram_basic', 'instagram_content_publish'];
const NEVER = ['9c525b80fec761449751988c8f5197bddaadb0a3ccfb34c66fa46ece816f45aa'];  // SHA-256 of the numbers of pages that this tool must never touch, whoever connects them
const PLACES = ['youtube', 'facebook', 'instagram'];
const CATEGORIES = {film: 1, autos: 2, music: 10, pets: 15, sports: 17, travel: 19, gaming: 20, people: 22, comedy: 23, entertainment: 24, news: 25, howto: 26, education: 27, science: 28};

// ---- what the owner starts by hand, once

/** Press "Run" on this. Running it again does no harm. */
function start() {
  owner_(true);
  Object.keys(props_().getProperties()).filter(k => k.startsWith('k:p:') && never_(k.slice(4))).forEach(k => props_().deleteProperty(k));
  folder_(true);
  if (!ScriptApp.getProjectTriggers().some(t => t.getHandlerFunction() === 'tick')) ScriptApp.newTrigger('tick').timeBased().everyMinutes(10).create();
  let c;
  try {
    c = channel_();
  } catch (e) {
    if (e.c !== 'no_channel' || !Object.keys(conn_(props_().getProperties()).channels).length) throw e;
  }
  put_('channel', c || null);
  console.log('READY. Channel: ' + (c ? c.title + ' (' + c.id + ')' : 'the ones on the page') + '. Now open: Deploy > Test deployments > the web app link.');
}

/** Stops the clock. The page and the lists stay. */
function stopEverything() {
  owner_();
  put_('pause', {c: 'you', t: now_()});
  ScriptApp.getProjectTriggers().forEach(t => ScriptApp.deleteTrigger(t));
  console.log('STOPPED.');
}

/** Every ten minutes, by Google's clock. */
function tick() {
  if (Session.getEffectiveUser().getEmail() !== get_('owner')) return;
  const day = new Date(now_()).toISOString().slice(0, 10);
  let used = get_('used') || {};
  if (used.day !== day) used = {day, ms: 0};
  if (used.ms > DAY_MS) return;
  const from = now_(), before = used.ms;
  put_('used', {day, ms: before + 360000});  // counted in full if Google ends this run midway
  try {
    run_();
  } finally {
    put_('used', {day, ms: before + now_() - from});
  }
}

// ---- the page

function doGet() {
  owner_();
  return HtmlService.createHtmlOutput(PAGE).setTitle('Auto Upload').addMetaTag('viewport', 'width=device-width, initial-scale=1');
}

/** Only the owner, whose address start has written down. Google keeps others out already; this holds even if the page is deployed wrongly one day,
 * for everybody or "as the user who opens it". Before start nobody gets in, so nobody else can become the owner through the page. */
function owner_(first) {
  const me = Session.getEffectiveUser().getEmail(), saved = get_('owner');
  if (!me || Session.getActiveUser().getEmail() !== me || (saved ? saved !== me : !first)) throw new Error('Only for the owner. Is it you? Run start in Apps Script first.');
  if (!saved) put_('owner', me);
  return me;
}

function pageState() {
  owner_();
  const all = props_().getProperties(), out = {jobs: [], log: read_(all.log) || [], pause: read_(all.pause), mail: !!read_(all.mail), lang: read_(all.lang) || 'bn', conn: null, sb: read_(all.sb), folder: read_(all.folder), faults: read_(all.faults) || [], now: now_()};
  const conn = conn_(all);
  out.conn = {channels: Object.assign({}, conn.channels), pages: Object.assign({}, conn.pages), client: conn.client};
  if (!out.folder) return Object.assign(out, {faults: [{c: 'not_started'}]});
  let scan;
  try {
    NOW = {};
    scan = films_(all);
  } catch (e) {
    return Object.assign(out, {faults: [told_(e)]});
  }
  out.faults = out.faults.concat(scan.faults);
  let shown = 0;
  for (const f of scan.films) for (const place of wantedOr_(f, scan, all, e => { out.jobs.push({id: f.id + ':youtube', place: 'youtube', name: f.name, state: 'wait', done: 0, film: f.webViewLink, bad: [told_(e)]}); })) {
    const id = f.id + ':' + place, job = read_(all['j:' + id]) || {state: 'wait'}, act = read_(all['a:' + id]);
    const row = {id, place, name: f.name, state: job.state, fault: job.fault, note: job.note, done: job.pos ? Math.floor(100 * job.pos / f.size) : 0, link: link_(place, job.mem), stage: job.stage, next: job.next, act: act && act.do, film: f.webViewLink};
    if (job.state !== 'done' && shown++ < 40) {
      try {
        row.plan = plan_(f, scan, conn, place, job);
      } catch (e) {
        row.bad = [told_(e)];
      }
    }
    out.jobs.push(row);
  }
  return out;
}

/** A press on the page. It is only written down; the next run reads it, so that it also counts while a run is under way. */
function act(id, what, hash) {
  owner_();
  if (!/^[\w-]{5,100}:(youtube|facebook|instagram)$/.test(id) || !['yes', 'no', 'again', 'skip', 'resend'].includes(what)) throw new Error('Unknown.');
  put_('a:' + id, {do: what, h: String(hash || '').slice(0, 64), t: now_()});
}

function setPause(on) {
  owner_();
  on ? put_('pause', {c: 'you', t: now_()}) : props_().deleteProperty('pause');
}

function setMail(on) {
  owner_();
  put_('mail', on === true);
}

function setLang(l) {
  owner_();
  if (['bn', 'en', 'hi'].includes(l)) put_('lang', l);
}

/** Work at once while the page is open. */
function go() {
  owner_();
  return run_();
}

// ---- small tools

function now_() { return Date.now(); }
function props_() { return PropertiesService.getScriptProperties(); }
function read_(text) { return text ? JSON.parse(text) : null; }
function get_(k) { return read_(props_().getProperty(k)); }
function put_(k, v) { props_().setProperty(k, JSON.stringify(v)); }
function hash_(v) {
  return Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256, typeof v === 'string' ? v : JSON.stringify(v), Utilities.Charset.UTF_8).map(b => (b & 255).toString(16).padStart(2, '0')).join('');
}
function never_(id) { return NEVER.includes(hash_(String(id).trim())); }
function bytes_(text) { return Utilities.newBlob(text).getBytes().length; }
/** Bengali letters can be written in two ways that look the same. */
function same_(a, b) { return String(a || '').normalize('NFC').split(/\s+/).join(' ').trim() === String(b || '').normalize('NFC').split(/\s+/).join(' ').trim(); }

/** kind: later (passing), stop (this one video), halt (everything). c is a word that the page translates; d are details from outside. */
class Fault extends Error {
  constructor(kind, c, d, minutes) {
    super(c);
    Object.assign(this, {kind, c, d: scrub_(d), minutes});
  }
}
function told_(e) { return e instanceof Fault ? {c: e.c, d: e.d} : {c: 'inside', d: scrub_(e && e.message)}; }

/** No key and no upload address ever reaches the page, the list, a log or a mail. */
function scrub_(text) {
  return String(text || '').replace(/https?:\/\/\S+/g, '[address]').replace(/ya29\.[\w.-]+|1\/\/[\w-]+|GOCSPX-[\w-]+|EAA[A-Za-z0-9]{10,}/g, '[hidden]').replace(/(Bearer|OAuth)\s+\S+/gi, '[hidden]').replace(/(token|key|secret|upload_id|code)["']?\s*[=:]\s*["']?[^\s"'&]+/gi, '$1=[hidden]').slice(0, 300);
}

/** Things kept for one run only: fresh keys and details files already read. */
let NOW = {};

/** The key for one channel: its own sign-in if it has one, else the sign-in of this script. */
function key_(channel) {
  const own = channel && get_('k:c:' + channel);
  if (!own) return ScriptApp.getOAuthToken();
  if (!NOW[channel]) {
    const k = get_('k:client');
    NOW[channel] = sign_({client_id: k.id, client_secret: k.secret, refresh_token: own.refresh, grant_type: 'refresh_token'}).access_token;
  }
  return NOW[channel];
}
function sign_(form) {
  const a = call_('post', SIGN, {door: 'sign', form});
  if (a.s === 200) return a.json();
  if (a.s >= 500 || a.s === 429) throw new Fault('later', 'busy');
  throw new Fault('stop', 'sign_ended');  // the answer may repeat a key, so it is not kept
}

/** One request. Redirects are never followed, and a key goes only through its own door. */
function call_(method, url, o) {
  o = o || {};
  const door = o.door || 'google';
  if (!DOORS[door].some(d => url.startsWith(d))) throw new Fault('stop', 'address');
  const auth = door === 'google' ? {Authorization: 'Bearer ' + key_(o.as)} : o.key ? {Authorization: (o.scheme || 'Bearer') + ' ' + o.key} : {};
  const q = {method, headers: Object.assign(auth, o.headers), muteHttpExceptions: true, followRedirects: false, timeoutSeconds: FETCH_S};
  if (o.json) Object.assign(q, {payload: JSON.stringify(o.json), contentType: 'application/json; charset=utf-8'});
  if (o.form) q.payload = o.form;  // with a film or picture in it Apps Script makes it multipart
  if (o.blob) Object.assign(q, {payload: o.blob, contentType: o.type || 'application/octet-stream'});
  let r;
  try {
    r = UrlFetchApp.fetch(url, q);
  } catch (e) {  // the text of this error names the address, so it is not kept
    if (/too many times/i.test(e.message)) throw Object.assign(new Fault('later', 'google_limit', '', 360), {sure: true});
    if (/permission|authori[sz]/i.test(e.message)) throw Object.assign(new Fault('stop', 'permission'), {sure: true});
    throw new Fault('later', 'net');
  }
  const h = Object.create(null), was = r.getHeaders();
  for (const k in was) h[k.toLowerCase()] = was[k];
  return {s: r.getResponseCode(), h, r, json: () => {
    try {
      return JSON.parse(r.getContentText());
    } catch (e) {
      throw new Fault('later', 'net');
    }
  }};
}

function refuse_(a) {
  let err = {}, why = '';
  try {
    err = JSON.parse(a.r.getContentText()).error || {};
    why = String(((err.errors || [])[0] || {}).reason || '');
  } catch (e) { /* no JSON in the answer */ }
  const d = a.s + ' ' + why + ' ' + (err.message || '');
  if (/quotaExceeded|uploadLimitExceeded|dailyLimitExceeded/.test(why)) throw new Fault('later', 'limit', d, 360);
  if (a.s === 408 || a.s === 429 || a.s >= 500 || /ateLimitExceeded/.test(why)) throw new Fault('later', 'busy', d);
  if (a.s === 401 || /insufficientPermissions|authError/.test(why) || /insufficient.*scope/i.test(err.message || '')) throw new Fault('stop', 'permission', d);
  throw new Fault('stop', 'refused', d);
}
function ask_(url, o) {
  const a = call_(o && o.json ? o.method || 'post' : 'get', url, o);
  if (a.s !== 200) refuse_(a);
  return a.json();
}

// ---- Drive

/** Our folder. Only one that this script made itself is used, so a second copy of the script never works on the same films. */
function folder_(make) {
  const id = get_('folder');
  if (id) {
    const a = call_('get', API + '/drive/v3/files/' + id + '?fields=id,trashed');
    if (a.s === 200 && !a.json().trashed) return id;
    if (a.s !== 200 && a.s !== 404) refuse_(a);
    if (!make) throw new Fault('stop', 'no_folder');
  }
  const made = ask_(API + '/drive/v3/files?fields=id', {json: {name: 'Auto Upload', mimeType: 'application/vnd.google-apps.folder'}});
  put_('folder', made.id);
  return made.id;
}

/** Our folder and, when switched on, the SBPOST files. */
function films_(all) {
  const scan = scan_("'" + read_(all.folder) + "' in parents and trashed = false"), sb = read_(all.sb);
  if (!sb || !sb.on) return scan;
  const more = scan_("name contains 'SBPOST-' and 'me' in owners and trashed = false", true);
  const names = Object.create(null);
  for (const f of more.films) {
    f.sb = sbpost_(f, sb);
    if (f.sb && !scan.beside[f.stem]) {
      scan.films.push(f);
      names[f.stem] = more.beside[f.stem];
    }
  }
  Object.assign(scan.beside, names);
  return scan;
}

/** SBPOST-<date>-<s1|s2|long>.mp4: what to send stands in its Drive description. Null when it is none of ours or its time was before the switch. */
function sbpost_(f, sb) {
  const kind = /^SBPOST-\d{4}-?\d\d-?\d\d-(s1|s2|long)\.mp4$/i.exec(f.name), lines = String(f.description || '').split(/\r?\n/);
  const at = /^AT (\d{4}-\d\d-\d\d)[T ](\d\d:\d\d)(:\d\d)?(?:\.\d+)?(?: ?(?:Z|UTC))? YT [\w-]{11}\s*$/.exec(lines[0]), title = /^TITLE (.+)/.exec(lines[1] || '');
  if (!kind || !at || !title || (lines[2] || '').trim() !== '---') return null;
  const when = at[1] + 'T' + at[2] + (at[3] || ':00') + 'Z', t = Date.parse(when), text = lines.slice(3).filter(l => !/^\W*(FB|IG)-SENT/.test(l)).join('\n').trim();
  if (!(t > sb.from) || t < now_() - 3 * 86400000) return null;
  const to = {};
  if (!/FB-SENT/.test(f.description)) to.facebook = sb.page;
  if (!/IG-SENT/.test(f.description) && kind[1].toLowerCase() !== 'long') to.instagram = sb.page;
  return {to, title: title[1].trim(), facebook_caption: text, instagram_caption: text, ai_label: true, times: {facebook: when, instagram: when}};
}

/** The films of a search, each with the files beside it. */
function scan_(q, quiet) {
  const files = [], faults = [];
  let page = '';
  do {
    const a = ask_(API + '/drive/v3/files?pageSize=1000&spaces=drive&orderBy=createdTime&q=' + encodeURIComponent(q) +
      '&fields=' + encodeURIComponent('nextPageToken,files(id,name,size,mimeType,md5Checksum,sha256Checksum,webViewLink,ownedByMe,description,videoMediaMetadata(durationMillis,width,height))') + (page ? '&pageToken=' + encodeURIComponent(page) : ''));
    files.push(...(a.files || []));
    page = a.nextPageToken;
  } while (page);
  const beside = Object.create(null), films = [];
  for (const f of files) {
    const m = /^(.*?)\.(json|json\.txt|jpe?g|png|mp4|mov|m4v|webm)$/i.exec(f.name.normalize('NFC').trim());
    if (!m) {
      if (!quiet && !/google-apps/.test(f.mimeType || '')) faults.push({c: 'strange_file', d: f.name.slice(0, 80)});
      continue;
    }
    f.stem = m[1].trim().toLowerCase();
    f.size = Number(f.size);
    f.sum = f.sha256Checksum || f.md5Checksum;
    let kind = /json/i.test(m[2]) ? 'json' : /jpe?g|png/i.test(m[2]) ? 'cover' : 'film';
    const own = kind === 'cover' && /^(.+)\.(youtube|facebook|instagram)$/.exec(f.stem);  // a cover for one place only
    if (own) [, f.stem, kind] = own;
    const b = beside[f.stem] = beside[f.stem] || {json: [], cover: [], film: [], youtube: [], facebook: [], instagram: []};
    b[kind].push(f);
    if (kind === 'film' && f.size && f.sum) films.push(f);
  }
  return {films, beside, faults};
}

/** Is the film still the one of the yes? Asked right before the step that makes it a post. */
function still_(f) {
  const now = ask_(API + '/drive/v3/files/' + f.id + '?fields=size,md5Checksum,sha256Checksum,trashed,ownedByMe,description');
  if (now.trashed || now.ownedByMe !== true || Number(now.size) !== f.size || (now.sha256Checksum || now.md5Checksum) !== f.sum || f.sb && now.description !== f.description) throw new Fault('stop', 'film_changed');
}

/** A whole small file, and only if its bytes are exactly those that the owner saw. */
function whole_(c) {
  const blob = bite_(c, 0, c.size - 1);
  if (digest_(blob.getBytes(), c.sum) !== c.sum) throw new Fault('stop', 'film_changed');
  return blob;
}
function digest_(bytes, like) {
  return Utilities.computeDigest(Utilities.DigestAlgorithm[like.length === 64 ? 'SHA_256' : 'MD5'], bytes).map(b => (b & 255).toString(16).padStart(2, '0')).join('');
}

/** SHA-256 piece by piece, because a film does not fit in one request. s is what is kept between the pieces: [eight numbers, length, rest]. */
const SHA = (() => {
  const k = [], h = [], part = x => (x - Math.floor(x)) * 4294967296 | 0;
  for (let n = 2; k.length < 64; n++) {
    let prime = true;
    for (let i = 2; i * i <= n; i++) if (n % i === 0) prime = false;
    if (prime && h.length < 8) h.push(part(Math.sqrt(n)));
    if (prime) k.push(part(Math.cbrt(n)));
  }
  return {k: Int32Array.from(k), h};
})();
function sha_(s, bytes) {
  const [h0, n, rest] = s || [SHA.h, 0, []], h = Int32Array.from(h0), w = new Int32Array(64), k = SHA.k, m = rest.length ? rest.concat(Array.from(bytes)) : bytes, all = m.length, cut = all - all % 64;
  for (let p = 0; p < cut; p += 64) {
    for (let i = 0; i < 16; i++) { const q = p + 4 * i; w[i] = m[q] << 24 | (m[q + 1] & 255) << 16 | (m[q + 2] & 255) << 8 | m[q + 3] & 255; }
    for (let i = 16; i < 64; i++) {
      const x = w[i - 15], y = w[i - 2];
      w[i] = w[i - 16] + ((x >>> 7 | x << 25) ^ (x >>> 18 | x << 14) ^ x >>> 3) + w[i - 7] + ((y >>> 17 | y << 15) ^ (y >>> 19 | y << 13) ^ y >>> 10) | 0;
    }
    let a = h[0], b = h[1], c = h[2], d = h[3], e = h[4], f = h[5], g = h[6], z = h[7];
    for (let i = 0; i < 64; i++) {
      const t = z + ((e >>> 6 | e << 26) ^ (e >>> 11 | e << 21) ^ (e >>> 25 | e << 7)) + (e & f ^ ~e & g) + k[i] + w[i] | 0, u = ((a >>> 2 | a << 30) ^ (a >>> 13 | a << 19) ^ (a >>> 22 | a << 10)) + (a & b ^ a & c ^ b & c) | 0;
      z = g; g = f; f = e; e = d + t | 0; d = c; c = b; b = a; a = t + u | 0;
    }
    h[0] += a; h[1] += b; h[2] += c; h[3] += d; h[4] += e; h[5] += f; h[6] += g; h[7] += z;
  }
  const left = [];
  for (let i = cut; i < all; i++) left.push(m[i] & 255);
  return [Array.from(h), n + bytes.length, left];
}
/** The film is checked before its last piece goes out. Only Drive's older MD5 sums cannot be worked out in pieces; then still_ alone guards it. */
function proved_(f, s) {
  if (f.sum.length !== 64) return;
  const n = s[1], pad = new Array((119 - n % 64) % 64).fill(0), top = Math.floor(n / 536870912), low = n * 8 % 4294967296;
  const h = sha_(s, [128, ...pad, ...[24, 16, 8, 0].map(x => top >>> x & 255), ...[24, 16, 8, 0].map(x => low >>> x & 255)])[0];
  if (h.map(x => (x >>> 0).toString(16).padStart(8, '0')).join('') !== f.sum) throw new Fault('stop', 'film_changed');
}

/** The bytes of a file from a to b, both included. */
function bite_(f, a, b) {
  const got = call_('get', API + '/drive/v3/files/' + f.id + '?alt=media', {headers: {Range: 'bytes=' + a + '-' + b}});
  const whole = got.s === 200 && a === 0 && b === f.size - 1;
  if (got.s !== 206 && !whole) refuse_(got.s < 300 ? {s: 503, r: got.r} : got);
  if (!whole && String(got.h['content-range']) !== 'bytes ' + a + '-' + b + '/' + f.size) throw new Fault('stop', 'film_changed');
  return got.r.getBlob();
}

// ---- what is going to be sent

/** Letters that cannot be seen or that turn the text round. The two joiners are needed in Bengali, Hindi, Urdu and emoji, so they pass only after such a letter. */
const HIDDEN = /[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f-\u009f\u00ad\u034f\u061c\u115f\u1160\u180e\u200b\u200e\u200f\u2028-\u202e\u2060-\u206f\u3164\ufeff\uffa0\ud800-\udfff\u{e0000}-\u{e007f}]|(?<![\u0600-\u06ff\u0900-\u0dff\ufe0f\p{Extended_Pictographic}\p{Emoji_Modifier}])[\u200c\u200d]/u;

/** What stands in the details file, or null without one. */
function details_(f, scan) {
  const b = scan.beside[f.stem];
  if (Object.keys(b).some(k => b[k].some(x => x.ownedByMe !== true))) throw new Fault('stop', 'not_yours');
  if (b.film.length > 1 || b.json.length > 1 || ['cover', ...PLACES].some(k => b[k].length > 1)) throw new Fault('stop', 'same_name');
  if (f.sb) return f.sb;
  if (!b.json.length) return null;
  const at = b.json[0].id + b.json[0].sum;
  if (!NOW[at]) {
    if (b.json[0].size > 200000) throw new Fault('stop', 'bad_json');
    const a = call_('get', API + '/drive/v3/files/' + b.json[0].id + '?alt=media');
    if (a.s !== 200) refuse_(a);
    if (digest_(a.r.getBlob().getBytes(), b.json[0].sum) !== b.json[0].sum) throw new Fault('later', 'film_changed', '', 1);
    NOW[at] = a.r.getContentText('UTF-8').replace(/^\uFEFF/, '');
  }
  let j;
  try {
    j = JSON.parse(NOW[at]);
  } catch (e) {
    throw new Fault('stop', 'bad_json');
  }
  if (!j || typeof j !== 'object' || Array.isArray(j)) throw new Fault('stop', 'bad_json');
  return j;
}

/** What a saved decision belongs to: the film and every file beside it. */
function sig_(f, scan) {
  const b = scan.beside[f.stem];
  return hash_([f.sum, f.sb ? f.description : '', ...Object.keys(b).sort().map(k => b[k].map(x => x.id + x.sum + x.ownedByMe))]);
}

/** To which places a film goes. Remembered, so that not every details file is read at every run. */
function wanted_(f, scan, all) {
  const sig = sig_(f, scan), was = read_(all['w:' + f.id]);
  if (was && was.sig === sig) return was.places;
  let places = ['youtube'];
  try {
    const j = details_(f, scan);
    if (j && j.to && typeof j.to === 'object' && !Array.isArray(j.to)) places = PLACES.filter(p => j.to[p]);
  } catch (e) {
    if (e.kind === 'later') throw e;  // a faulty file: its fault is shown on the card for YouTube
  }
  put_('w:' + f.id, {sig, places});
  return places;
}

function wantedOr_(f, scan, all, failed) {
  try {
    return wanted_(f, scan, all);
  } catch (e) {
    failed(e);
    return [];
  }
}

/** Everything that goes out for one film to one place, read afresh each time. hash is what a yes is tied to. */
function plan_(f, scan, conn, place, job) {
  const bad = [], notes = [], found = details_(f, scan), j = found || {}, b = scan.beside[f.stem];
  if (!found) notes.push('no_json');
  const say = (k, test) => { if (!test) bad.push({c: 'field', d: k}); return test; };
  const to = j.to === undefined ? {youtube: true} : j.to, times = j.times || {};
  if (!say('to', to && typeof to === 'object' && !Array.isArray(to))) return {bad, notes, hash: ''};
  say('times', typeof times === 'object' && !Array.isArray(times));
  const time = () => {
    const at = times[place] || place === 'youtube' && j.publish_at || '';
    if (!at || !say('times.' + place, typeof at === 'string' && /^\d{4}-\d\d-\d\dT\d\d:\d\d(:\d\d)?(Z|[+-]\d\d:\d\d)$/.test(at) && Date.parse(at) > 0)) return 0;
    if (Date.parse(at) < now_() - (job.state === 'go' ? LATE_MS : 0)) bad.push({c: 'time_over'});
    return Date.parse(at);
  };
  const cover = () => {
    const c = b[place][0] || b.cover[0];
    if (!c) return notes.push('no_cover') && undefined;
    clean('cover', c.name);
    say(c.name, c.size >= 4 && c.size <= 8 * MB && c.sum && !(place === 'instagram' && /png$/i.test(c.name)));
    return {id: c.id, name: c.name, sum: c.sum, type: /png$/i.test(c.name) ? 'image/png' : 'image/jpeg', size: c.size};
  };
  const clean = (k, v) => !HIDDEN.test(v) || !bad.push({c: 'hidden_letters', d: k});
  const text = (k, v) => say(k, typeof v === 'string') && clean(k, v) ? v.trim() : '';
  clean('file', f.name);
  const noted = s => {
    if (j.ai_note === undefined) return s;
    const n = text('ai_note', j.ai_note);
    return n && !s.includes(n) ? (s + '\n\n' + n).trim() : s;
  };
  if (place !== 'youtube') return social_(f, j, place, conn, {bad, notes, say, text, time, cover, noted, to: to[place]});
  const mine = Object.keys(conn.channels), only = mine.length === 1 ? mine[0] : '';
  const p = {channel: typeof to.youtube === 'string' ? to.youtube : typeof j.channel === 'string' ? j.channel : only};
  if (!say('to.youtube', /^UC[\w-]{22}$/.test(p.channel))) p.channel = '';
  else if (!conn.channels[p.channel]) bad.push({c: 'not_connected', d: p.channel});
  p.title = text('title', j.title === undefined ? f.name.replace(/\.[^.]*$/, '').slice(0, 100) : j.title);
  say('title', p.title && [...p.title].length <= 100 && !/[<>]/.test(p.title));
  p.description = text('description', j.description === undefined ? '' : j.description);
  p.description = noted(p.description);
  say('description', bytes_(p.description) <= 5000 && !/[<>]/.test(p.description));
  p.tags = j.tags === undefined ? [] : j.tags;
  if (!say('tags', Array.isArray(p.tags) && p.tags.every(t => typeof t === 'string' && t.trim() && !/[<>]/.test(t)) && p.tags.reduce((n, t) => n + t.length + (/\s/.test(t) ? 3 : 1), 0) <= 500 && p.tags.every(t => clean('tags', t)))) p.tags = [];
  const cat = j.category === undefined ? 24 : j.category;
  p.category = String(Object.prototype.hasOwnProperty.call(CATEGORIES, String(cat).toLowerCase()) ? CATEGORIES[String(cat).toLowerCase()] : cat);
  say('category', /^\d{1,2}$/.test(p.category));
  p.playlists = j.playlists === undefined ? [] : j.playlists;
  if (!say('playlists', Array.isArray(p.playlists) && p.playlists.length <= 10 && p.playlists.every(x => /^[\w-]{10,60}$/.test(x)))) p.playlists = [];
  p.language = j.language === undefined ? '' : j.language;
  if (!say('language', p.language === '' || /^[a-z]{2,3}(-[A-Za-z]{2,4})?$/.test(p.language))) p.language = '';
  p.privacy = j.privacy === undefined ? 'private' : j.privacy;
  if (!say('privacy', ['private', 'unlisted', 'public'].includes(p.privacy))) p.privacy = 'private';
  p.at = time();
  if (times.youtube || j.publish_at) p.privacy = 'public';
  for (const [k, name] of [['kids', 'made_for_kids'], ['ai', 'realistic_ai']]) {
    p[k] = j[name] === undefined ? null : j[name];
    say(name, typeof p[k] === 'boolean' || p[k] === null && p.privacy === 'private');  // these two are only guessed for nobody else's eyes
  }
  p.cover = cover();
  p.film = f.sum;
  return Object.assign({bad, notes, size: f.size, channelName: (conn.channels[p.channel] || {}).title || '', text: hash_([p.title, p.description, p.tags, p.category, p.language]), hash: hash_(p)}, p);
}

// ---- the work

/** One round over all films. Two rounds never run side by side. */
function run_() {
  const lock = LockService.getScriptLock(), from = now_();
  if (!lock.tryLock(300)) return {busy: true};
  const fresh = [];
  let more = false;
  try {
    NOW = {};
    if (get_('pause')) return {paused: true};
    const faults = [];
    try {
      if (!get_('folder')) throw new Fault('stop', 'not_started');
      folder_();
      const all = props_().getProperties(), conn = conn_(all), scan = films_(all), there = Object.create(null);
      let unread = false;  // one film that cannot be read never holds up the others; only the tidying waits
      round: for (const f of scan.films) for (const place of wantedOr_(f, scan, all, e => { unread = true; if (e.kind !== 'later') faults.push(told_(e)); })) {
        const id = f.id + ':' + place;
        there[id] = there[f.id] = true;
        if (now_() - from > WORK_MS) { more = true; break round; }
        if (get_('pause')) { more = true; break round; }
        if (one_(id, place, f, scan, conn, all, from, fresh)) more = true;
      }
      if (!more && !unread) tidy_(all, there, fresh);
    } catch (e) {
      if (e.kind !== 'later') faults.push(told_(e));
      if (e.kind === 'halt') halt_(e, fresh);
    }
    put_('faults', faults);
  } finally {
    lock.releaseLock();
  }
  if (fresh.length) mail_(fresh);
  return {more};
}

/** One film. True when there is more to do at once. */
function one_(id, place, f, scan, conn, all, from, fresh) {
  const sig = sig_(f, scan);
  let job = read_(all['j:' + id]) || {state: 'wait', mem: {}, t: now_()};
  const keep = () => put_('j:' + id, job), press = props_().getProperty('a:' + id), act = read_(press);
  let taken = false;
  const gone = () => { if (press && props_().getProperty('a:' + id) === press) props_().deleteProperty('a:' + id); };
  if (job.state === 'done' && job.film === f.sum) return gone();
  if (job.state === 'done') job = {state: 'wait', mem: {}, t: now_()};  // another film under the same name and number
  if (!act && job.state !== 'go' && job.sig === sig) return;
  if (!act && job.state === 'go' && job.next > now_()) return;
  try {
    const plan = plan_(f, scan, conn, place, job);
    taken = true;
    if (act) {
      if (act.do === 'yes' && !plan.bad.length) {
        if (act.h === plan.hash) Object.assign(job, {state: 'go', h: plan.hash, tries: 0, next: 0, note: '', fault: null});
        else Object.assign(job, {state: 'wait', note: 'changed'});
      }
      if (act.do === 'no') Object.assign(job, {state: 'no', h: plan.hash, note: '', fault: null});
      if (act.do === 'again' && job.state === 'stop') Object.assign(job, {state: 'go', fault: null, tries: 0, next: 0, looks: 0});
      if (act.do === 'again' && job.state === 'no') Object.assign(job, {state: 'wait', h: ''});
      if (act.do === 'skip' && job.state === 'stop' && ['cover_refused', 'yt_slow', 'cover_or_film'].includes((job.fault || {}).c)) Object.assign(job, {state: 'go', fault: null, tries: 0, next: 0, skip: true});
      if (act.do === 'resend' && job.fault && ['lost', 'same_title', 'sent_before'].includes(job.fault.c)) job = {state: 'wait', mem: {}, t: now_(), any: true, before: (job.before || []).concat(job.mem.video || job.mem.box || []).slice(-5)};
    } else if (job.state === 'no' && job.h !== plan.hash || job.state === 'stop' && job.sig !== sig) Object.assign(job, {state: 'wait', note: 'changed', fault: null});
    job.sig = sig;
    const posted = place !== 'youtube' && job.mem.all;  // it may be public already: nothing to ask any more, only to look
    if (job.state === 'go' && !posted && (plan.bad.length || job.h !== plan.hash)) Object.assign(job, {state: 'wait', note: 'changed'});
    keep();
    gone();
    if (job.state !== 'go') return;
    const more = {youtube: youtube_, facebook: facebook_, instagram: instagram_}[place](f, plan, job, keep, id, from);
    if (!more) {
      Object.assign(job, {state: 'done', film: f.sum, fault: null, stage: '', next: 0, pos: 0, mem: {id: job.mem.id, link: job.mem.link, hidden: job.mem.hidden}});
      keep();
      log_({n: f.name, c: place !== 'youtube' ? 'done_' + place + (job.mem.hidden ? '_hidden' : '') : plan.privacy === 'private' ? 'done_private' : plan.at > now_() ? 'done_planned' : 'done_' + plan.privacy, l: link_(place, job.mem)});
    }
    return more;
  } catch (e) {
    if (e.kind === 'later') {
      if (!['processing', 'looking', 'held', 'planned'].includes(e.c)) job.tries = (job.tries || 0) + 1;
      Object.assign(job, {stage: e.c, next: now_() + 60000 * (e.minutes || Math.min(60, Math.pow(2, job.tries || 0)))});
      if (job.tries > 30) Object.assign(job, {state: 'stop', fault: {c: 'tired', d: e.d}});
    } else Object.assign(job, e.c === 'film_changed' && !job.mem.id && !job.mem.all ? {mem: {}} : {}, {state: job.state === 'go' ? 'stop' : job.state, fault: told_(e), sig});
    keep();
    if (taken || e.kind !== 'later') gone();  // a yes is not lost because the line broke before it was read
    if (job.state === 'stop') {
      log_({n: f.name, c: job.fault.c});
      fresh.push(place + ', ' + f.name + ': ' + job.fault.c);
    }
    if (e.kind === 'halt') throw e;
  }
}

/** Films that were taken out of the folder. */
function tidy_(all, there, fresh) {
  for (const k in all) {
    const id = k.slice(2);
    if (there[id] || !/^[jaw]:/.test(k)) continue;
    const job = k[0] === 'j' ? read_(all[k]) : null;
    if (job && job.state === 'go' && (job.mem.id || job.mem.all)) {
      log_({n: id.replace(/^[^:]+:/, ''), c: 'gone', l: link_(id.split(':')[1], job.mem)});
      fresh.push('gone');
    }
    props_().deleteProperty(k);  // what was sent stays written down under "s:"
  }
}

function link_(place, mem) {
  if (!mem || !mem.id) return '';
  return mem.link || (place === 'youtube' ? 'https://youtu.be/' + mem.id : place === 'facebook' ? 'https://www.facebook.com/' + mem.id : 'https://www.instagram.com/');
}

function halt_(e, fresh) {
  put_('pause', {c: e.c, d: e.d, t: now_()});
  log_({n: '', c: e.c});
  fresh.push(e.c);
}

function log_(line) {
  const log = [Object.assign({t: now_()}, line, {n: String(line.n).slice(0, 80)}), ...(get_('log') || [])].slice(0, 40);
  while (bytes_(JSON.stringify(log)) > 8000) log.pop();  // one saved value may have 9 KB
  put_('log', log);
}

function mail_(lines) {
  if (!get_('mail')) return;
  try {
    MailApp.sendEmail(get_('owner'), 'Auto Upload: needs a look', lines.join('\n') + '\n\nOpen your Auto Upload page.');
  } catch (e) { /* the page shows it all the same */ }
}

// ---- YouTube

/** The channel that this sign-in really reaches. */
function channel_(as) {
  const got = ask_(API + '/youtube/v3/channels?part=snippet&mine=true', {as}).items || [];
  if (!got.length) throw new Fault('stop', 'no_channel');
  if (got.length > 1) throw new Fault('halt', 'many_channels');
  return {id: got[0].id, title: got[0].snippet.title};
}

/** Before every change on YouTube: is it still the right channel, and has nobody pressed stop? */
function mine_(plan, id) {
  const c = channel_(plan.channel);
  if (c.id !== plan.channel) throw new Fault('halt', 'wrong_channel', c.title + ' (' + c.id + ')');
  held_(id);
}
function held_(id) {
  const a = get_('a:' + id);
  if (get_('pause') || a && a.do === 'no') throw new Fault('later', 'held', '', 0.01);
}

function video_(vid, plan) {
  const v = (ask_(API + '/youtube/v3/videos?part=snippet,status,processingDetails&id=' + encodeURIComponent(vid), {as: plan.channel}).items || [])[0];
  if (!v) throw new Fault('later', 'processing', '', 5);
  if (v.snippet.channelId !== plan.channel) throw new Fault('halt', 'wrong_channel', v.snippet.channelId);
  return v;
}

/** The newest 50 films of the channel, private ones too. */
function newest_(plan) {
  const a = call_('get', API + '/youtube/v3/playlistItems?part=snippet&maxResults=50&playlistId=UU' + plan.channel.slice(2), {as: plan.channel});
  if (a.s === 404) return [];  // a channel without films
  if (a.s !== 200) refuse_(a);
  return a.json().items || [];
}

/** Written down before the step that makes a post, so that a film is known as sent even when its answer never came. */
function ledger_(to, f) { return 's:' + to + ':' + f.sum.slice(0, 40); }
/** Asked before the first byte and again right before the last step: another copy of the film may have gone meanwhile. After "send again" too it goes only
 * when the earlier one is surely not there and cannot come any more. state(v) says there, open (may still come) or gone. */
function first_(ledger, job, id, state) {
  if (job.mem.all) return;
  const was = get_(ledger), ask = new Set(job.before || []);
  if (was && !job.any) throw new Fault('stop', 'sent_before', was.id);
  if (was && (was.v || was.id)) ask.add(was.v || was.id);
  else if (was && was.j && was.j !== id && get_('j:' + was.j)) throw new Fault('stop', 'still_there');
  for (const v of ask) {
    const how = state(v);
    if (how !== 'gone') throw new Fault('stop', how === 'there' ? 'sent_before' : 'still_there', /^\d+$/.test(v) ? v : '');
  }
}

/** True when the time is up and there is more to do. Private first; the cover next; public or planned only at the end. */
function youtube_(f, plan, job, keep, id, from) {
  const mem = job.mem, size = f.size, as = plan.channel, ledger = ledger_(plan.channel, f);
  const stage = s => { if (job.stage !== s) { job.stage = s; keep(); } };
  if (mem.film && (mem.film !== f.sum || mem.channel !== plan.channel)) {
    if (mem.id || mem.all) throw new Fault('stop', 'film_changed');
    job.mem = {};
    keep();
    return true;
  }
  mine_(plan, id);
  const seen = v => (ask_(API + '/youtube/v3/videos?part=id&id=' + encodeURIComponent(v), {as}).items || []).length ? 'there' : 'gone';
  if (!mem.id) {
    if (!mem.url) first_(ledger, job, id, seen);
    stage('sending');
    let pos = 0;
    const took = a => {
      const v = a.json();
      if (!v.id) throw new Fault('later', 'net');
      mem.id = v.id;
      job.pos = size;
      keep();
      put_(ledger, {id: v.id, t: now_(), j: id});
      if (!v.snippet || v.snippet.channelId !== plan.channel) video_(v.id, plan);
    };
    if (mem.url) {
      const a = call_('put', mem.url, {as, headers: {'Content-Range': 'bytes */' + size}});
      if (a.s === 200 || a.s === 201) took(a);
      else if (a.s === 308) {
        pos = a.h.range ? Number(a.h.range.split('-')[1]) + 1 : 0;
        if (pos >= size) throw new Fault('later', 'processing', '', 2);
        if (mem.text !== plan.text) props_().deleteProperty(ledger), delete mem.url;  // corrected meanwhile; half an upload never becomes a video
      } else if (a.s === 404 || a.s === 410) {
        if (mem.all) return lost_(plan, job, keep, took);
        delete mem.url;
      } else refuse_(a);
    }
    if (!mem.id && !mem.url) {
      pos = 0;
      if (!job.any && newest_(plan).some(x => same_(x.snippet.title, plan.title))) throw new Fault('stop', 'same_title');
      const status = {privacyStatus: 'private'};
      if (plan.kids !== null) status.selfDeclaredMadeForKids = plan.kids;
      if (plan.ai !== null) status.containsSyntheticMedia = plan.ai;
      const a = call_('post', API + '/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status', {as, json: {snippet: snippet_(plan), status}, headers: {'X-Upload-Content-Length': String(size), 'X-Upload-Content-Type': 'video/*'}});
      if (a.s !== 200) refuse_(a);
      if (!/^https:\/\/www\.googleapis\.com\/(resumable\/)?upload\/youtube\/v3\/videos\?/.test(a.h.location || '')) throw new Fault('stop', 'address');
      Object.assign(mem, {url: a.h.location, text: plan.text, film: f.sum, channel: plan.channel, t: now_(), all: false});
      keep();
    }
    while (!mem.id) {
      if (now_() - from > WORK_MS) return true;
      let had = (mem.sums || []).filter(s => s[1] <= pos).pop() || null;
      const known = had ? had[1] : 0;
      if (pos - known > PIECE) {  // begun by an older version of this tool, without a sum: from the start
        delete mem.url;
        throw new Fault('later', 'busy');
      }
      if (pos > known) had = sha_(had, bite_(f, known, pos - 1).getBytes());  // YouTube kept only a part of the last piece
      const end = Math.min(pos + PIECE, size) - 1, blob = bite_(f, pos, end), sum = sha_(had, blob.getBytes());
      held_(id);
      mem.sums = [...(had ? [had] : []), sum];  // both, for a run that ends between sending and writing down
      if (end === size - 1) {  // with the last piece it becomes a video, so look once more whether the film is still the one of the yes
        try {
          proved_(f, sum);
          still_(f);
        } catch (e) {
          if (e.c === 'film_changed') job.mem = {};
          throw e;
        }
        first_(ledger, job, id, seen);
        if (!mem.all) put_(ledger, {t: now_(), j: id});
        mem.all = true;
      }
      keep();
      const a = call_('put', mem.url, {as, blob, type: 'video/*', headers: {'Content-Range': 'bytes ' + pos + '-' + end + '/' + size}});
      if (a.s === 200 || a.s === 201) took(a);
      else if (a.s === 308) {
        const next = a.h.range ? Number(a.h.range.split('-')[1]) + 1 : 0;
        if (next <= pos) throw new Fault('later', 'busy');
        pos = next;
        Object.assign(job, {pos, tries: 0});
        keep();
      } else refuse_(a);  // after a fault the next round first asks YouTube how much it has
    }
  }
  const v = video_(mem.id, plan);
  if (['failed', 'rejected', 'deleted'].includes(v.status.uploadStatus)) throw new Fault('stop', 'yt_rejected', v.status.failureReason || v.status.rejectionReason);
  if (plan.cover && !job.skip && mem.thumb !== plan.cover.sum) {
    const how = (v.processingDetails || {}).processingStatus;
    if (how === 'processing' || v.status.uploadStatus === 'uploaded') {  // before that YouTube may not take the cover of a Short
      if (now_() - mem.t > 24 * 3600 * 1000) throw new Fault('stop', 'yt_slow');
      throw new Fault('later', 'processing', '', 5);
    }
    stage('cover');
    const pic = whole_(plan.cover);
    mine_(plan, id);
    const a = call_('post', API + '/upload/youtube/v3/thumbnails/set?uploadType=media&videoId=' + encodeURIComponent(mem.id), {as, blob: pic, type: plan.cover.type});
    if (a.s !== 200) {
      try {
        refuse_(a);
      } catch (e) {
        throw e.kind === 'stop' ? new Fault('stop', 'cover_refused', e.d) : e;
      }
    }
    mem.thumb = plan.cover.sum;
    keep();
  }
  for (const list of plan.playlists) {
    if ((mem.lists || []).includes(list)) continue;
    stage('playlist');
    const has = ask_(API + '/youtube/v3/playlistItems?part=id&playlistId=' + encodeURIComponent(list) + '&videoId=' + encodeURIComponent(mem.id), {as}).items || [];
    if (!has.length) {
      mine_(plan, id);
      ask_(API + '/youtube/v3/playlistItems?part=snippet', {as, json: {snippet: {playlistId: list, resourceId: {kind: 'youtube#video', videoId: mem.id}}}});
    }
    mem.lists = (mem.lists || []).concat(list);
    keep();
  }
  const planned = plan.at > now_() + 2 * 60000, want = planned ? 'private' : plan.privacy;
  const right = x => x.status.privacyStatus === want && (planned ? Date.parse(x.status.publishAt) === plan.at : !x.status.publishAt);
  const other = mem.text !== plan.text;
  if (!right(v) && (want !== 'private' || planned) || other) {
    stage('opening');
    const body = {id: mem.id, status: {privacyStatus: want, embeddable: v.status.embeddable !== false, license: v.status.license || 'youtube', publicStatsViewable: v.status.publicStatsViewable !== false}};
    if (plan.kids !== null) body.status.selfDeclaredMadeForKids = plan.kids;
    if (plan.ai !== null) body.status.containsSyntheticMedia = plan.ai;
    if (planned) body.status.publishAt = new Date(plan.at).toISOString();
    if (other) body.snippet = snippet_(plan);
    mine_(plan, id);
    ask_(API + '/youtube/v3/videos?part=status' + (other ? ',snippet' : ''), {as, method: 'put', json: body});
    mem.text = plan.text;
    keep();
    if (!right(video_(mem.id, plan))) throw new Fault('stop', 'not_open');
  } else if (!right(v)) throw new Fault('stop', 'not_private');
  return false;
}

function snippet_(p) {
  const s = {title: p.title, description: p.description, tags: p.tags, categoryId: p.category};
  if (p.language) s.defaultLanguage = s.defaultAudioLanguage = p.language;
  return s;
}

/** The last piece was sent, its answer was lost, and YouTube no longer knows the upload: look for the film, never send it again. */
function lost_(plan, job, keep, took) {
  const found = newest_(plan).filter(x => same_(x.snippet.title, plan.title) && Date.parse(x.snippet.publishedAt) > job.mem.t - 10 * 60000);
  if (found.length === 1) {
    took({json: () => ({id: found[0].snippet.resourceId.videoId})});
    return true;
  }
  job.looks = (job.looks || 0) + 1;
  keep();
  if (found.length || job.looks >= 4) throw new Fault('stop', 'lost');
  throw new Fault('later', 'looking', '', 5);
}

// ---- further YouTube channels: a sign-in of their own, in which Google asks for the channel

/** Names and numbers of what is connected. Never a key. */
function conn_(all) {
  const out = {channels: Object.create(null), pages: Object.create(null), client: !!all['k:client']}, built = read_(all.channel);
  if (built) out.channels[built.id] = {title: built.title, built: true};
  for (const k in all) {
    const v = /^k:[cp]:/.test(k) && read_(all[k]);
    if (v && !never_(k.slice(4))) out[k[2] === 'c' ? 'channels' : 'pages'][k.slice(4)] = k[2] === 'c' ? {title: v.title} : {title: v.title, ig: v.ig, igName: v.igName, ok: v.ok === true};
  }
  return out;
}

function backAddress_() { return 'https://script.google.com/macros/d/' + ScriptApp.getScriptId() + '/usercallback'; }

/** What the page needs for the next step: the address for Google Cloud, and with a saved client the sign-in link. */
function channelLink() {
  owner_();
  const k = get_('k:client');
  if (!k) return {back: backAddress_()};
  const once = Utilities.getUuid(), state = ScriptApp.newStateToken().withMethod('channelBack').withArgument('once', once).withTimeout(3600).createToken();
  put_('once', once);
  const q = {client_id: k.id, redirect_uri: backAddress_(), response_type: 'code', scope: API + '/auth/youtube', access_type: 'offline', prompt: 'consent select_account', state};
  return {back: backAddress_(), link: 'https://accounts.google.com/o/oauth2/v2/auth?' + Object.keys(q).map(x => x + '=' + encodeURIComponent(q[x])).join('&')};
}

/** The client file from Google Cloud. Returns a fault for the page, or nothing. */
function saveClient(text) {
  owner_();
  try {
    const c = JSON.parse(text).web;
    if (!/^[\w.-]+\.apps\.googleusercontent\.com$/.test(c.client_id) || !/^[\w-]{10,100}$/.test(c.client_secret)) throw 0;
    if (!(c.redirect_uris || []).includes(backAddress_())) return {c: 'client_address'};
    put_('k:client', {id: c.client_id, secret: c.client_secret});
  } catch (e) {
    return {c: 'client_file'};
  }
}

/** Google sends the owner back here. The word works once. */
function channelBack(e) {
  owner_();
  const q = e && e.parameter || {}, once = get_('once');
  const say = t => HtmlService.createHtmlOutput('<p style="font:20px/1.5 system-ui;padding:20px">' + String(t).replace(/[&<>"]/g, x => '&#' + x.charCodeAt(0) + ';') + '</p>').addMetaTag('viewport', 'width=device-width, initial-scale=1');
  props_().deleteProperty('once');
  if (!once || q.once !== once || !q.code) return say('হয়নি। পাতায় ফিরে আবার চেষ্টা করুন। / Not done. Go back and try again.');
  try {
    const k = get_('k:client'), got = sign_({client_id: k.id, client_secret: k.secret, code: q.code, redirect_uri: backAddress_(), grant_type: 'authorization_code'});
    if (!got.refresh_token || !String(got.scope || '').split(' ').includes(API + '/auth/youtube')) throw new Fault('stop', 'permission');
    NOW = {new: got.access_token};
    const a = call_('get', API + '/youtube/v3/channels?part=snippet&mine=true', {headers: {Authorization: 'Bearer ' + got.access_token}});
    if (a.s !== 200) refuse_(a);
    const mine = a.json().items || [];
    if (mine.length !== 1) throw new Fault('stop', mine.length ? 'many_channels' : 'no_channel');
    put_('k:c:' + mine[0].id, {title: mine[0].snippet.title, refresh: got.refresh_token});
    return say('জোড়া হয়েছে / Connected: ' + mine[0].snippet.title + ' (' + mine[0].id + ')। এই জানালা বন্ধ করুন।');
  } catch (x) {
    return say('হয়নি / Not done: ' + told_(x).c);
  }
}

/** Forgets the keys of one place here. At Google and Meta the access is taken back in the account itself. */
function disconnect(kind, id) {
  owner_();
  if (['c', 'p'].includes(kind) && /^[\w-]{3,40}$/.test(id)) props_().deleteProperty('k:' + kind + ':' + id);
}

// ---- Facebook and Instagram

/** From the short key of Meta's Graph API Explorer to the lasting key of each page. The app secret and the owner's own key are not kept. */
function connectMeta(app, secret, short) {
  owner_();
  try {
    if (!/^\d{5,25}$/.test(app) || !/^\w{16,80}$/.test(secret) || !/^\w{20,600}$/.test(short)) throw new Fault('stop', 'meta_fields');
    const long = graph_('oauth/access_token', '', {grant_type: 'fb_exchange_token', client_id: app, client_secret: secret, fb_exchange_token: short}).access_token;
    const has = (graph_('me/permissions', long).data || []).filter(p => p.status === 'granted').map(p => p.permission), miss = META_NEEDS.filter(p => !has.includes(p));
    if (miss.length) throw new Fault('stop', 'meta_rights', miss.join(', '));
    const pages = graph_('me/accounts?limit=100&fields=id,name,access_token,instagram_business_account%7Bid,username%7D', long).data || [];
    if (!pages.length) throw new Fault('stop', 'no_page');
    const mine = pages.filter(p => !never_(p.id));
    if (!mine.length) throw new Fault('stop', 'page_never', pages[0].name);
    for (const p of mine) {
      const ig = p.instagram_business_account || {}, was = get_('k:p:' + p.id) || {};
      if (/^\d+$/.test(p.id) && p.access_token) put_('k:p:' + p.id, {title: p.name, token: p.access_token, ig: ig.id || '', igName: ig.username || '', ok: was.ok === true && was.ig === (ig.id || '')});
    }
  } catch (e) {
    const t = told_(e);
    for (const s of [secret, short]) if (s && t.d) t.d = t.d.split(s).join('[hidden]');
    return t;
  }
}

/** The owner has read the name of this page and its Instagram account and wants them used. Without it nothing goes there. */
function confirmPage(id) {
  owner_();
  const p = /^\d+$/.test(id) && !never_(id) && get_('k:p:' + id);
  if (!p) throw new Error('Unknown.');
  put_('k:p:' + id, Object.assign(p, {ok: true}));
}

/** The saved page, or a stop when the owner has not confirmed it. */
function page_(id) {
  if (never_(id)) throw new Fault('halt', 'wrong_page', id);
  const p = get_('k:p:' + id);
  if (!p || p.ok !== true) throw new Fault('stop', 'not_connected');
  return p;
}

/** page: the number of the page whose films are taken. Only after the owner has said that the earlier posting job is off. */
function setSB(page, off) {
  owner_();
  if (!page) return put_('sb', {on: false});
  if (off !== true) throw new Error('Unknown.');
  page_(page);
  put_('sb', {on: true, page, from: now_()});
}

/** sure: Meta has certainly not done it. Otherwise it may have. */
function refuseMeta_(a) {
  let e = {};
  try {
    const d = JSON.parse(a.r.getContentText());
    e = d.error || {};
    if (d.debug_info) e = {code: d.debug_info.retriable === false ? 100 : 2, message: d.debug_info.message};  // the upload address answers like this
  } catch (x) { /* no JSON in the answer */ }
  const d = [a.s, e.code, e.error_subcode, e.error_user_msg || e.message].filter(Boolean).join(' ');
  const say = (kind, c, min, sure) => { throw Object.assign(new Fault(kind, c, d, min), {sure, code: e.code}); };
  if (e.code === 190) say('stop', 'meta_ended', 0, true);
  if (e.code === 9 || e.error_subcode === 2207042) say('later', 'limit', 360, true);
  if ([4, 17, 32, 613].includes(e.code)) say('later', 'busy', 60, true);
  if (e.code === 9007) say('later', 'processing', 2, true);
  if (!e.code || e.code === 1 || e.code === 2 || e.is_transient || a.s === 408 || a.s === 429 || a.s >= 500) say('later', 'busy', 0, false);
  say('stop', e.code === 10 || e.code >= 200 && e.code < 300 ? 'meta_rights' : 'refused', 0, true);
}
function graph_(path, key, form, base) {
  const a = call_(form ? 'post' : 'get', (base || GRAPH) + path, {door: 'meta', key, form});
  if (a.s !== 200) refuseMeta_(a);
  const d = a.json();
  if (d.error) refuseMeta_(a);
  return d;
}

/** Our rules 8 and 12 and Meta's limits for a text. */
const LINKS = [/https?:|www\.|[a-z0-9-]\.(com|org|net|info|biz|xyz|shop|store|online|site|website|live|link|page|club|blog|news|tech|app|dev|edu|gov|ভারত|भारत)(?![\p{L}\p{M}\d])|[a-z0-9-]\.[a-z]{2,}\/\S/iu,
  /[A-Za-z0-9-]\.(in|co|io|me|tv|be|ly|gl|gg|to|ai|bd|uk|IN|CO|IO)(?![\p{L}\p{M}\d])/u];
function caption_(s) {
  const bad = [], long = s.length;
  s = s.replace(/[\u200c\u200d]/g, '');
  if (!s) bad.push('caption_none');
  if (long > 2200) bad.push('caption_long');
  if ((s.match(/[#＃][\p{L}\p{M}\d_]/gu) || []).length > 5) bad.push('caption_tags');
  if (LINKS.some(l => l.test(s))) bad.push('caption_link');
  if (/\bsubscribe\b|সাবস্ক্রাইব|सब्सक्राइब/i.test(s)) bad.push('caption_subscribe');
  return bad.map(c => ({c}));
}

/** The plan for Facebook or Instagram. */
function social_(f, j, place, conn, t) {
  const fb = place === 'facebook', ids = Object.keys(conn.pages).filter(i => conn.pages[i].ok && (fb || conn.pages[i].ig)), p = {};
  const page = typeof t.to === 'string' ? ids.find(i => i === t.to || conn.pages[i].ig === t.to || '@' + conn.pages[i].igName === t.to) : ids.length === 1 ? ids[0] : '';
  if (!page) t.bad.push({c: ids.length ? 'not_connected' : 'no_' + place, d: typeof t.to === 'string' ? t.to : ''});
  const c = conn.pages[page] || {};
  p.page = page || '';
  p.to = fb ? p.page : c.ig || '';
  p.caption = t.noted(t.text(place + '_caption', j[place + '_caption'] === undefined ? '' : j[place + '_caption']));
  t.bad.push(...caption_(p.caption));
  p.title = fb && j.title !== undefined ? t.text('title', j.title) : '';
  p.at = t.time();
  p.cover = t.cover();
  p.ai = j.ai_label === undefined ? null : j.ai_label;
  t.say('ai_label', typeof p.ai === 'boolean');
  const hidden = fb && j.facebook_published === false;
  t.say('facebook_published', j.facebook_published === undefined || typeof j.facebook_published === 'boolean');
  p.privacy = hidden ? 'hidden' : 'public';
  if (hidden && p.at) t.bad.push({c: 'field', d: 'facebook_published'});
  const v = f.videoMediaMetadata || {}, sec = Number(v.durationMillis || 0) / 1000;
  if (fb) {
    t.say('video', f.size <= 1.5e9);
    if (p.ai) t.notes.push('fb_ai');
  } else {
    t.say('video', /\.(mp4|mov)$/i.test(f.name) && f.size <= 300e6);
    if (sec && (sec < 3 || sec > 900)) t.bad.push({c: 'ig_length'});
    if (!sec) t.notes.push('no_length');
    if (v.width && Math.abs(v.width / v.height - 9 / 16) > 0.02) t.notes.push('not_upright');
    if (f.size > 3 * PIECE) t.notes.push('ig_big');
    if (p.cover) t.notes.push('ig_cover');
  }
  p.film = f.sum;
  return Object.assign({bad: t.bad, notes: t.notes, size: f.size, sec, channel: p.to, channelName: fb ? c.title || '' : c.igName ? '@' + c.igName : '', hash: hash_(p)}, p);
}

/** Before every change there: does the key still belong to this page or account, and has nobody pressed stop? */
function who_(place, plan, id) {
  const p = page_(plan.page);
  const me = graph_(place === 'facebook' ? 'me?fields=id' : plan.to + '?fields=id', p.token);
  if (String(me.id) !== plan.to || !plan.to) throw new Fault('halt', 'wrong_page', me.id);
  held_(id);
  return p.token;
}

/** The one step that makes a post. The mark is written first and goes only when Meta has surely refused. */
function once_(ledger, job, keep, id, state, f) {
  first_(ledger, job, id, state);
  const was = props_().getProperty(ledger);
  put_(ledger, {t: now_(), j: id, v: job.mem.video || job.mem.box});
  job.mem.all = true;
  keep();
  try {
    return f();
  } catch (e) {
    if (!e.sure) throw new Fault('later', 'looking', '', 2);
    job.mem.all = false;
    was ? props_().setProperty(ledger, was) : props_().deleteProperty(ledger);
    throw e;
  }
}

function early_(plan, ahead) {
  if (plan.at - ahead > now_()) throw new Fault('later', 'planned', '', (plan.at - ahead - now_()) / 60000);
}

/** Before the first byte, and again right before the post: was this film or this text here already? */
function double_(place, plan, job, key) {
  if (job.any) return;
  const list = graph_(plan.to + (place === 'facebook' ? '/videos?fields=description' : '/media?fields=caption') + '&limit=25', key).data || [];
  if (list.some(x => same_(x.description || x.caption, plan.caption))) throw new Fault('stop', 'same_title');
}

/** A half upload of another film, text or cover is dropped: nothing of it can be seen there. True when that was done. */
function afresh_(plan, job, keep) {
  if (!job.mem.plan || job.mem.plan === plan.hash + !!job.skip || job.mem.all) return false;
  job.mem = {};
  keep();
  return true;
}

function facebook_(f, plan, job, keep, id, from) {
  afresh_(plan, job, keep);
  const mem = job.mem, ledger = ledger_(plan.to, f);
  const state = v => {
    try {
      const a = look(v), how = String((a.status || {}).video_status || '');
      return a.published || how === 'ready' ? 'there' : ['error', 'upload_failed', 'expired'].includes(how) ? 'gone' : 'open';
    } catch (e) {
      if (e.code === 100) return 'gone';  // deleted there
      throw e;
    }
  };
  const look = v => graph_(v + '?fields=published,status,permalink_url', page_(plan.page).token);
  if (!mem.all) {
    early_(plan, EARLY_MS);
    let key = who_('facebook', plan, id);
    if (!mem.session) {
      first_(ledger, job, id, state);
      double_('facebook', plan, job, key);
      const a = graph_(plan.to + '/videos', key, {upload_phase: 'start', file_size: String(f.size)}, GRAPH_VIDEO);
      if (!/^\d+$/.test(a.video_id) || !a.upload_session_id) throw new Fault('later', 'net');
      Object.assign(mem, {video: String(a.video_id), session: String(a.upload_session_id), pos: Number(a.start_offset), end: Number(a.end_offset), plan: plan.hash + !!job.skip});
    }
    job.stage = 'sending';
    keep();
    while (mem.pos < mem.end) {
      if (now_() - from > WORK_MS) return true;
      const blob = bite_(f, mem.pos, Math.min(mem.end, mem.pos + PIECE, f.size) - 1).setName('film.mp4'), bytes = blob.getBytes();
      held_(id);
      let a;
      try {
        a = graph_(plan.to + '/videos', key, {upload_phase: 'transfer', upload_session_id: mem.session, start_offset: String(mem.pos), video_file_chunk: blob}, GRAPH_VIDEO);
      } catch (e) {
        if (e.kind !== 'stop' || e.c === 'meta_ended') throw e;
        job.mem = {};  // not finished, so nothing is there yet: from the start, three times at most
        job.again = (job.again || 0) + 1;
        throw job.again > 3 ? e : new Fault('later', 'busy', e.d, 2);
      }
      if (!(Number(a.start_offset) > mem.pos) || !(Number(a.end_offset) >= Number(a.start_offset))) throw new Fault('later', 'busy');
      const got = Number(a.start_offset) - mem.pos;
      if (got > bytes.length) throw new Fault('stop', 'film_changed');
      Object.assign(mem, {pos: mem.pos + got, end: Number(a.end_offset), sum: sha_(mem.sum, got < bytes.length ? bytes.slice(0, got) : bytes)});
      Object.assign(job, {pos: mem.pos, tries: 0});
      keep();
    }
    if (mem.pos !== f.size) throw new Fault('stop', 'film_changed');
    proved_(f, mem.sum);
    early_(plan, 0);
    const form = {upload_phase: 'finish', upload_session_id: mem.session, title: plan.title, description: plan.caption, published: String(plan.privacy !== 'hidden')};
    if (plan.cover && !job.skip) form.thumb = whole_(plan.cover).setName('cover.jpg').setContentType(plan.cover.type);
    still_(f);
    double_('facebook', plan, job, key);
    key = who_('facebook', plan, id);
    mem.hidden = plan.privacy === 'hidden';
    try {
      const a = once_(ledger, job, keep, id, state, () => graph_(plan.to + '/videos', key, form, GRAPH_VIDEO));
      mem.clear = a.success !== false;
    } catch (e) {
      throw e.kind === 'stop' && e.c === 'refused' && form.thumb ? new Fault('stop', 'cover_or_film', e.d) : e;
    }
    keep();
  }
  const v = look(mem.video), how = String((v.status || {}).video_status || '');
  if (['error', 'upload_failed', 'expired'].includes(how)) throw new Fault('stop', 'meta_rejected', how);
  if (mem.hidden && v.published) throw new Fault('stop', 'not_private');
  if (mem.hidden ? how === 'ready' : v.published === true) {
    mem.id = mem.video;
    if (/^\/[\w\/.-]+$/.test(v.permalink_url || '')) mem.link = 'https://www.facebook.com' + v.permalink_url;
    put_(ledger, {id: mem.id, v: mem.id, t: now_(), j: id});
    return false;
  }
  return wait_(job, mem.clear);
}

/** Sent, but not seen yet. It is looked for, never sent again. */
function wait_(job, clear) {
  job.looks = (job.looks || 0) + 1;
  if (job.looks >= (clear ? 36 : 8)) throw new Fault('stop', clear ? 'meta_slow' : 'lost');
  throw new Fault('later', clear ? 'processing' : 'looking', '', clear ? 5 : 3);
}

/** Box (Meta: container), film, wait, publish once. Until the last step nothing can be seen, so everything before it may be done afresh. */
function instagram_(f, plan, job, keep, id, from) {
  afresh_(plan, job, keep);
  if (job.mem.half) job.mem = {};  // a run was ended while a piece was on its way: nobody knows what Instagram has, and nothing of it can be seen
  const mem = job.mem, ledger = ledger_(plan.to, f);
  const state = (box, key) => graph_(box + '?fields=status_code,status', key);
  const earlier = v => {  // a box of an earlier try, or "m:" and the number of a post
    if (v === 'm:there') return 'there';
    try {
      if (v.startsWith('m:')) return graph_(v.slice(2) + '?fields=id', page_(plan.page).token).id ? 'there' : 'open';
      const how = state(v, page_(plan.page).token).status_code;
      return how === 'PUBLISHED' ? 'there' : ['EXPIRED', 'ERROR'].includes(how) ? 'gone' : 'open';
    } catch (e) {
      if (e.code === 100) return 'gone';
      throw e;
    }
  };
  const again = (c, d, min) => {
    job.mem = {};
    job.again = (job.again || 0) + 1;
    throw job.again > 2 ? new Fault('stop', c, d) : new Fault('later', 'busy', d, min || 2);
  };
  const posted = (key, ident) => {
    const list = ident ? [] : (graph_(plan.to + '/media?fields=caption,permalink&limit=25', key).data || []).filter(x => same_(x.caption, mem.caption));
    mem.id = ident || (list.length === 1 ? String(list[0].id) : 'there');
    try {
      const l = list.length === 1 ? list[0].permalink : ident ? graph_(ident + '?fields=permalink', key).permalink : '';
      if (/^https:\/\/www\.instagram\.com\/[\w\/.-]+$/.test(l || '')) mem.link = l;
    } catch (e) { /* it is public; only its address is missing */ }
    put_(ledger, {id: mem.id, v: 'm:' + mem.id, t: now_(), j: id});
    return false;
  };
  if (mem.all) {  // the line broke at the last step: only the box itself tells whether it became a post
    const key = page_(plan.page).token;
    if (mem.id) return posted(key, mem.id);
    if (state(mem.box, key).status_code === 'PUBLISHED') return posted(key);
    return wait_(job, false);
  }
  early_(plan, EARLY_MS);
  let key = who_('instagram', plan, id);
  if (!mem.box) {
    first_(ledger, job, id, earlier);
    double_('instagram', plan, job, key);
    const q = (graph_(plan.to + '/content_publishing_limit?fields=quota_usage,config', key).data || [])[0] || {};
    if (q.config && q.quota_usage >= q.config.quota_total) throw new Fault('later', 'limit', '', 360);
    const form = {media_type: 'REELS', upload_type: 'resumable', caption: plan.caption, share_to_feed: 'true'};
    if (plan.ai) form.is_ai_generated = 'true';
    if (plan.cover && !job.skip) {  // Instagram fetches the cover from an address, so it lies for a day as an unseen picture of the owner's own page
      job.stage = 'cover';
      const pic = graph_(plan.page + '/photos', key, {published: 'false', temporary: 'true', source: whole_(plan.cover).setName('cover.jpg').setContentType('image/jpeg')});
      const best = (graph_(pic.id + '?fields=images', key).images || []).sort((a, b) => b.width - a.width)[0] || {};
      if (!/^https:\/\/[\w.-]+\.fbcdn\.net\//.test(best.source || '')) throw new Fault('stop', 'cover_or_film');
      form.cover_url = best.source;
    }
    const box = String(graph_(plan.to + '/media', key, form).id);
    if (!/^\d+$/.test(box)) throw new Fault('later', 'net');
    Object.assign(mem, {box, pos: 0, caption: plan.caption, plan: plan.hash + !!job.skip, t: now_()});
  }
  job.stage = 'sending';
  keep();
  while (mem.pos < f.size) {
    if (now_() - from > WORK_MS) return true;
    const end = (f.size <= 3 * PIECE ? f.size : Math.min(mem.pos + PIECE, f.size)) - 1, blob = bite_(f, mem.pos, end), sum = sha_(mem.sum, blob.getBytes());
    held_(id);
    if (end === f.size - 1) {
      proved_(f, sum);
      still_(f);
    }
    mem.half = true;
    keep();
    try {
      const a = call_('post', RUPLOAD + mem.box, {door: 'meta', key, scheme: 'OAuth', blob, headers: {offset: String(mem.pos), file_size: String(f.size)}});
      if (a.s !== 200) refuseMeta_(a);
      if (a.json().success === false) throw new Fault('later', 'busy');
    } catch (e) {
      if (e.c === 'meta_ended') throw e;
      if (e.kind === 'later' && f.size <= 3 * PIECE) {
        job.mem = {};
        throw e;
      }
      again(f.size > 3 * PIECE ? 'ig_big' : 'meta_rejected', e.d);
    }
    Object.assign(mem, {pos: end + 1, half: false, sum});
    job.pos = mem.pos;
    keep();
  }
  const s = state(mem.box, key);
  if (s.status_code === 'EXPIRED') again('meta_rejected', '', 1);
  if (s.status_code === 'ERROR') {
    job.mem = {};
    throw new Fault('stop', plan.cover && !job.skip ? 'cover_or_film' : 'meta_rejected', s.status);
  }
  if (s.status_code !== 'FINISHED') throw now_() - mem.t > 20 * 3600000 ? new Fault('stop', 'meta_slow') : new Fault('later', 'processing', '', 2);
  early_(plan, 0);
  double_('instagram', plan, job, key);
  still_(f);
  key = who_('instagram', plan, id);
  const a = once_(ledger, job, keep, id, earlier, () => graph_(plan.to + '/media_publish', key, {creation_id: mem.box}));
  if (!/^\d+$/.test(a.id)) throw new Fault('later', 'looking', '', 2);
  mem.id = String(a.id);
  keep();
  return posted(key, mem.id);
}

// ---- the page itself. Text from files is only ever put in as text, never as HTML.

const PAGE = String.raw`<!DOCTYPE html><html><head><meta charset="utf-8"><base target="_blank"><style>
:root{--b:#f4f5f2;--c:#fff;--t:#1d2521;--m:#5d6862;--l:#d9ded9;--g:#17693f;--r:#a8321f}
@media(prefers-color-scheme:dark){:root{--b:#141816;--c:#1e2421;--t:#e9eeea;--m:#a2ada6;--l:#35403a;--g:#2e9a61;--r:#e07a66}}
*{box-sizing:border-box}body{margin:0;background:var(--b);color:var(--t);font:16px/1.5 system-ui,sans-serif}
main{max-width:640px;margin:auto;padding:16px;padding-bottom:60px}h1{font-size:22px;margin:0}h2{font-size:17px;margin:26px 0 8px}
header{display:flex;justify-content:space-between;align-items:center;gap:12px}
.card{background:var(--c);border:1px solid var(--l);border-radius:12px;padding:14px;margin:10px 0;overflow-wrap:anywhere}
.card b{display:block;font-size:17px}.m{color:var(--m);font-size:14px}.bad{color:var(--r)}
dl{display:grid;grid-template-columns:auto 1fr;gap:4px 12px;margin:10px 0;font-size:15px}dt{color:var(--m)}dd{margin:0;white-space:pre-wrap}
button,select{font:inherit;min-height:46px;padding:8px 16px;border-radius:10px;border:1px solid var(--l);background:var(--c);color:var(--t);cursor:pointer}
button.y{background:var(--g);border-color:var(--g);color:#fff;font-weight:600}button:disabled{opacity:.5}button:focus-visible,select:focus-visible,a:focus-visible{outline:3px solid var(--g);outline-offset:2px}
.row{display:flex;flex-wrap:wrap;gap:10px;margin-top:12px}a{color:var(--g)}progress{width:100%;height:10px}
summary{cursor:pointer;min-height:32px}label{display:block;margin:12px 0}input,textarea{display:block;width:100%;font:inherit;padding:10px;border-radius:10px;border:1px solid var(--l);background:var(--b);color:var(--t)}textarea{min-height:90px}code{font-size:14px;user-select:all}
</style></head><body><main><header><h1>Auto Upload</h1><select id="lang" aria-label="Language"><option value="bn">বাংলা</option><option value="en">English</option><option value="hi">हिन्दी</option></select></header>
<div id="app" aria-live="polite" class="m">...</div></main><script>
var W={
place:['সংযোগ','Connected','जुड़ा हुआ'],ask:['আপনার উত্তর চাই','Waiting for you','आपका जवाब चाहिए'],work:['চলছে','Working','चल रहा है'],look:['দেখা দরকার','Needs a look','देखना ज़रूरी है'],past:['আগের কাজ','History','पिछला काम'],nothing:['এখন কোনো ভিডিও অপেক্ষায় নেই। ফোল্ডারে ভিডিও রাখুন।','No video is waiting. Put one in the folder.','कोई वीडियो बाकी नहीं। फ़ोल्डर में वीडियो रखें।'],
folder:['Drive-এর ফোল্ডার খুলুন','Open the Drive folder','Drive फ़ोल्डर खोलें'],pause:['সব থামান','Pause all','सब रोकें'],resume:['আবার চালু করুন','Start again','फिर चालू करें'],paused:['সব থামানো আছে। কিছু যাচ্ছে না।','Everything is paused. Nothing is sent.','सब रुका है। कुछ नहीं जा रहा।'],
mailon:['ইমেল চালু: শুধু সমস্যা হলে','Email on: only for faults','ईमेल चालू: सिर्फ़ गड़बड़ी पर'],mailoff:['ইমেল বন্ধ','Email off','ईमेल बंद'],
yes_private:['হ্যাঁ, private হিসেবে তুলুন','Yes, upload as private','हाँ, private अपलोड करें'],yes_public:['হ্যাঁ, সবাই দেখবে','Yes, everyone will see it','हाँ, सब देखेंगे'],yes_unlisted:['হ্যাঁ, লিংক থাকলে দেখা যাবে','Yes, anyone with the link','हाँ, लिंक वाले देखेंगे'],yes_planned:['হ্যাঁ, ওই সময়ে সবাই দেখবে','Yes, public at that time','हाँ, उस समय सब देखेंगे'],
no:['না','No','नहीं'],stop:['এটা থামান','Stop this one','इसे रोकें'],again:['আবার চেষ্টা','Try again','फिर कोशिश'],skip:['কভার ছাড়াই শেষ করুন','Finish without the cover','बिना कवर पूरा करें'],resend:['ওখানে নেই, নতুন করে জিজ্ঞেস করুন','It is not there, ask me afresh','वहाँ नहीं है, नए सिरे से पूछें'],
channel:['চ্যানেল','Channel','चैनल'],title:['শিরোনাম','Title','शीर्षक'],desc:['বিবরণ','Description','विवरण'],tags:['ট্যাগ','Tags','टैग'],cat:['বিভাগ','Category','श्रेणी'],lists:['প্লেলিস্ট','Playlists','प्लेलिस्ट'],who:['কে দেখবে','Who sees it','कौन देखेगा'],when:['কখন','When','कब'],cover:['কভার','Cover','कवर'],kids:['বাচ্চাদের জন্য','Made for kids','बच्चों के लिए'],ai:['আসলের মতো AI দৃশ্য','Realistic AI content','असली जैसा AI'],size:['ভিডিও','Video','वीडियो'],lang:['ভাষা','Language','भाषा'],
p_private:['শুধু আপনি (private)','Only you (private)','सिर्फ़ आप (private)'],p_public:['সবাই (public)','Everyone (public)','सब (public)'],p_unlisted:['লিংক থাকলে (unlisted)','Anyone with the link (unlisted)','लिंक वाले (unlisted)'],y:['হ্যাঁ','Yes','हाँ'],n:['না','No','नहीं'],q:['বলা হয়নি','Not stated','नहीं बताया'],none:['নেই','None','नहीं'],now:['তোলা শেষ হলেই','As soon as it is ready','अपलोड होते ही'],
no_json:['বিবরণের .json ফাইল নেই, তাই শিরোনাম ফাইলের নাম থেকে নেওয়া।','No .json file, so the title is the file name.','.json फ़ाइल नहीं है, इसलिए शीर्षक फ़ाइल का नाम है।'],no_cover:['কভার ছবি দেওয়া নেই।','No cover picture.','कवर तस्वीर नहीं है।'],changed:['আগের উত্তরের পরে লেখা, ভিডিও বা কভার বদলেছে। আবার দেখুন।','Text, film or cover changed after your answer. Please look again.','आपके जवाब के बाद कुछ बदला है। फिर देखें।'],refusedbyyou:['আপনি "না" বলেছেন','You said no','आपने "नहीं" कहा'],
waiting:['উত্তর নেওয়া হয়েছে','Answer taken','जवाब ले लिया'],soon:['একটু পরে নিজেই আবার চেষ্টা করবে','It tries again by itself','थोड़ी देर में खुद कोशिश करेगा'],sending:['পাঠানো হচ্ছে','Sending','भेजा जा रहा है'],playlist:['প্লেলিস্টে রাখা হচ্ছে','Adding to the playlist','प्लेलिस्ट में जोड़ रहा है'],opening:['প্রকাশের ব্যবস্থা হচ্ছে','Setting who sees it','दिखाने की तैयारी'],processing:['YouTube ভিডিওটা তৈরি করছে','YouTube is preparing the video','YouTube वीडियो तैयार कर रहा है'],looking:['ভিডিওটা পৌঁছেছে কি না দেখা হচ্ছে','Checking whether it arrived','पहुँचा या नहीं, देख रहा है'],held:['থামানো হচ্ছে','Stopping','रुक रहा है'],
done_private:['YouTube-এ গেছে, private','On YouTube, private','YouTube पर, private'],done_planned:['YouTube-এ গেছে, সময় ঠিক করা','On YouTube, planned','YouTube पर, समय तय'],done_public:['YouTube-এ সবাই দেখছে','On YouTube, public','YouTube पर, public'],done_unlisted:['YouTube-এ গেছে, unlisted','On YouTube, unlisted','YouTube पर, unlisted'],
net:['সংযোগ কেটে গেছে','The connection broke','कनेक्शन टूटा'],busy:['Google এখন ব্যস্ত','Google is busy','Google व्यस्त है'],limit:['YouTube-এর আজকের সীমা শেষ','YouTube\'s limit for today is used up','YouTube की आज की सीमा खत्म'],google_limit:['Google-এর আজকের সীমা শেষ','Google\'s limit for today is used up','Google की आज की सीमा खत्म'],permission:['অনুমতি নেই বা শেষ হয়েছে। Apps Script-এ start আবার চালিয়ে সব অনুমতি দিন।','Permission is missing. Run start again in Apps Script and allow everything.','अनुमति नहीं है। Apps Script में start फिर चलाएँ और सब अनुमति दें।'],
refused:['YouTube বা Drive রাজি হয়নি','YouTube or Drive refused','YouTube या Drive ने मना किया'],address:['অচেনা ঠিকানা, তাই থেমেছে','Unknown address, so it stopped','अनजान पता, इसलिए रुका'],no_folder:['Auto Upload ফোল্ডারটা নেই। start আবার চালান।','The Auto Upload folder is gone. Run start again.','Auto Upload फ़ोल्डर नहीं है। start फिर चलाएँ।'],not_started:['Apps Script-এ start এখনও চালানো হয়নি।','start was not run yet in Apps Script.','Apps Script में start अभी नहीं चला।'],strange_file:['এই ফাইলটা চিনি না','Unknown file','अनजान फ़ाइल'],film_changed:['ভিডিওটা মাঝপথে বদলে গেছে','The film was changed midway','वीडियो बीच में बदल गया'],same_name:['একই নামের একাধিক ফাইল আছে। একটা রাখুন।','Several files have the same name. Keep one.','एक ही नाम की कई फ़ाइलें हैं। एक रखें।'],bad_json:['.json ফাইলে ভুল আছে','The .json file has a mistake','.json फ़ाइल में गलती है'],field:['.json-এর এই ঘরটা ঠিক নয় বা বাকি','This entry is wrong or missing','यह जगह गलत या खाली है'],time_over:['দেওয়া সময় পেরিয়ে গেছে। নতুন সময় লিখুন।','The time has passed. Write a new one.','समय निकल गया। नया समय लिखें।'],tired:['৩০ বার চেষ্টা করেও হয়নি','It failed 30 times','30 बार कोशिश नाकाम'],gone:['কাজের মাঝে ভিডিওটা ফোল্ডার থেকে সরানো হয়েছে। YouTube-এ দেখুন।','The film was removed from the folder midway. Look on YouTube.','वीडियो बीच में हटा दिया गया। YouTube पर देखें।'],inside:['টুলের ভেতরের ভুল। আমাকে জানান।','A fault in the tool. Tell me.','टूल में गड़बड़ी। मुझे बताएँ।'],
no_channel:['এই Google অ্যাকাউন্টে YouTube চ্যানেল পাওয়া যায়নি','No YouTube channel on this Google account','इस Google खाते में YouTube चैनल नहीं मिला'],many_channels:['একাধিক চ্যানেল এসেছে, তাই সব থেমেছে','Several channels answered, so everything stopped','कई चैनल मिले, इसलिए सब रुका'],wrong_channel:['ভুল চ্যানেল! সব থামানো হয়েছে।','Wrong channel! Everything is stopped.','गलत चैनल! सब रोक दिया।'],yt_rejected:['YouTube ভিডিওটা নেয়নি','YouTube did not accept the video','YouTube ने वीडियो नहीं लिया'],yt_slow:['YouTube এক দিনেও ভিডিওটা তৈরি করেনি','YouTube did not finish it within a day','YouTube ने एक दिन में भी तैयार नहीं किया'],cover_refused:['ভিডিও গেছে, কভারটা YouTube নেয়নি','The video is there, the cover was refused','वीडियो गया, कवर नहीं लिया'],not_open:['YouTube বলা মতো প্রকাশ করেনি। ওখানে দেখুন।','YouTube did not set it as asked. Look there.','YouTube ने कहे मुताबिक नहीं किया। वहाँ देखें।'],not_private:['ভিডিওটা private নেই! YouTube-এ এখনই দেখুন।','The video is not private! Look on YouTube now.','वीडियो private नहीं है! अभी YouTube पर देखें।'],lost:['ভিডিওটা পৌঁছেছে কি না জানা যায়নি। YouTube Studio-তে দেখুন।','It is not known whether it arrived. Look in YouTube Studio.','पता नहीं पहुँचा या नहीं। YouTube Studio में देखें।'],sent_before:['এই একই ভিডিও আগেই এই চ্যানেলে গেছে','This same film already went to this channel','यही वीडियो पहले ही जा चुका है'],same_title:['এই নামের ভিডিও চ্যানেলে আগে থেকেই আছে','A video with this title is already there','इस नाम का वीडियो पहले से है'],you:['','',''],
page:['পেজ','Page','पेज'],account:['অ্যাকাউন্ট','Account','खाता'],caption:['ক্যাপশন','Caption','कैप्शन'],ailabel:['AI লেবেল','AI label','AI लेबल'],p_hidden:['শুধু পেজের লোকেরা (অপ্রকাশিত)','Only people of the page (unpublished)','सिर्फ़ पेज के लोग (अप्रकाशित)'],yes_hidden:['হ্যাঁ, অপ্রকাশিত রেখে তুলুন','Yes, upload unpublished','हाँ, अप्रकाशित अपलोड करें'],planned:['সময়ের অপেক্ষায়','Waiting for its time','समय का इंतज़ार'],
done_facebook:['Facebook-এ সবাই দেখছে','On Facebook, public','Facebook पर, public'],done_facebook_hidden:['Facebook-এ গেছে, অপ্রকাশিত','On Facebook, unpublished','Facebook पर, अप्रकाशित'],done_instagram:['Instagram-এ সবাই দেখছে','On Instagram, public','Instagram पर, public'],
not_connected:['এই চ্যানেল, পেজ বা অ্যাকাউন্ট জোড়া নেই','This channel, page or account is not connected','यह चैनल, पेज या खाता जुड़ा नहीं है'],no_facebook:['Facebook পেজ এখনও জোড়া হয়নি, বা একাধিক আছে','No Facebook page is connected, or there are several','Facebook पेज जुड़ा नहीं, या कई हैं'],no_instagram:['Instagram এখনও জোড়া হয়নি, বা একাধিক আছে','No Instagram account is connected, or there are several','Instagram जुड़ा नहीं, या कई हैं'],
caption_none:['ক্যাপশন নেই','The caption is missing','कैप्शन नहीं है'],caption_long:['ক্যাপশন ২২০০ অক্ষরের বেশি','The caption is over 2200 letters','कैप्शन 2200 अक्षर से लंबा'],caption_tags:['পাঁচটার বেশি হ্যাশট্যাগ','More than five hashtags','पाँच से ज़्यादा हैशटैग'],caption_link:['ক্যাপশনে বাইরের লিংক আছে','The caption has an outside link','कैप्शन में बाहरी लिंक है'],caption_subscribe:['ক্যাপশনে "subscribe" আছে। এখানে "follow" লিখুন।','The caption says subscribe. Here it is follow.','कैप्शन में "subscribe" है। यहाँ "follow" लिखें।'],
fb_ai:['Facebook-এ AI লেবেল এখান থেকে বসে না। ওখানে নিজে বসান।','The AI label cannot be set on Facebook from here. Set it there by hand.','Facebook पर AI लेबल यहाँ से नहीं लगता। वहाँ खुद लगाएँ।'],no_length:['ভিডিওর দৈর্ঘ্য মাপা যায়নি (৩ সেকেন্ড থেকে ১৫ মিনিট হতে হবে)।','The length is not known (it must be 3 seconds to 15 minutes).','लंबाई पता नहीं (3 सेकंड से 15 मिनट चाहिए)।'],not_upright:['ভিডিওটা খাড়া ৯:১৬ নয়।','The video is not upright 9:16.','वीडियो खड़ा 9:16 नहीं है।'],ig_length:['Reel ৩ সেকেন্ড থেকে ১৫ মিনিটের হতে হবে','A reel must be 3 seconds to 15 minutes','Reel 3 सेकंड से 15 मिनट का हो'],ig_big:['৪৮ MB-র বড়। Instagram টুকরো করে নেয় কি না পরীক্ষা হয়নি; না নিলে ছোট করুন।','Over 48 MB. Whether Instagram takes it in pieces is untested; if not, make it smaller.','48 MB से बड़ा। टुकड़ों में लेगा या नहीं, जाँचा नहीं; न ले तो छोटा करें।'],
wrong_page:['ভুল পেজ বা অ্যাকাউন্ট! সব থামানো হয়েছে।','Wrong page or account! Everything is stopped.','गलत पेज या खाता! सब रोक दिया।'],meta_ended:['Meta-র চাবি শেষ হয়েছে। আবার জুড়ুন।','The key of Meta has ended. Connect again.','Meta की चाबी खत्म। फिर जोड़ें।'],meta_rights:['Meta-র এই অনুমতি বাকি','Permission of Meta is missing','Meta की अनुमति बाकी'],meta_rejected:['Meta ভিডিওটা নেয়নি','Meta did not accept the video','Meta ने वीडियो नहीं लिया'],meta_slow:['পাঠানো হয়েছে, কিন্তু Meta এখনও দেখায়নি। ওখানে দেখুন।','Sent, but Meta does not show it yet. Look there.','भेजा गया, पर Meta अभी नहीं दिखा रहा। वहाँ देखें।'],cover_or_film:['Meta কভার বা ভিডিও নেয়নি','Meta refused the cover or the video','Meta ने कवर या वीडियो नहीं लिया'],sign_ended:['এই চ্যানেলের সাইন-ইন শেষ হয়েছে। আবার জুড়ুন।','The sign-in of this channel has ended. Connect it again.','इस चैनल का साइन-इन खत्म। फिर जोड़ें।'],
addyt:['আরেকটা YouTube চ্যানেল জুড়ুন','Add another YouTube channel','एक और YouTube चैनल जोड़ें'],addmeta:['Facebook আর Instagram জুড়ুন','Connect Facebook and Instagram','Facebook और Instagram जोड़ें'],addsb:['SBPOST ফাইল পাঠানো','Send the SBPOST files','SBPOST फ़ाइलें भेजना'],save:['সেভ করুন','Save','सेव करें'],remove:['সরান','Remove','हटाएँ'],back:['এই ঠিকানাটা Google Cloud-এ বসান:','Put this address into Google Cloud:','यह पता Google Cloud में डालें:'],json:['নামানো JSON ফাইলের পুরো লেখা এখানে বসান','Paste the whole downloaded JSON file here','डाउनलोड की JSON फ़ाइल का पूरा पाठ यहाँ डालें'],signin:['Google খুলে চ্যানেল বাছুন','Open Google and choose the channel','Google खोलकर चैनल चुनें'],appid:['App ID','App ID','App ID'],secret:['App secret','App secret','App secret'],token:['Access token','Access token','Access token'],
client_file:['এটা "Web application"-এর JSON ফাইল নয়','This is not the JSON file of a "Web application"','यह "Web application" की JSON फ़ाइल नहीं है'],client_address:['Google Cloud-এ ওপরের ঠিকানাটা বসানো নেই','The address above is not in Google Cloud yet','ऊपर का पता Google Cloud में नहीं है'],meta_fields:['তিনটে ঘর ঠিক করে ভরুন','Fill in the three fields','तीनों जगह ठीक से भरें'],no_page:['কোনো পেজ পাওয়া যায়নি','No page was found','कोई पेज नहीं मिला'],done:['হয়েছে','Done','हो गया'],
sbwarn:['আগে পুরোনো পোস্ট করার কাজটা বন্ধ করুন, নইলে দুবার যেতে পারে। এখনকার পরের সময়ের ফাইলই শুধু নেওয়া হবে, প্রতিটায় আপনার উত্তর লাগবে।','First switch off the old posting job, or posts may go twice. Only files timed after now are taken, each after your answer.','पहले पुराना पोस्ट करने वाला काम बंद करें, वरना दो बार जा सकता है। सिर्फ़ अब के बाद के समय वाली फ़ाइलें ली जाएँगी, हर एक पर आपका जवाब चाहिए।'],sbon:['পুরোনোটা বন্ধ করেছি, চালু করুন','The old one is off, switch on','पुराना बंद है, चालू करें'],sboff:['বন্ধ করুন','Switch off','बंद करें'],
page_never:['এই পেজে টুল কিছু পাঠাবে না, তাই জোড়া হয়নি','The tool never posts to this page, so it was not connected','इस पेज पर टूल कुछ नहीं भेजेगा, इसलिए नहीं जोड़ा'],still_there:['আগেরটা এখনও আসতে পারে, তাই আবার পাঠানো হয়নি। আগে ওখান থেকে মুছুন, বা একদিন পরে "আবার চেষ্টা" চাপুন।','The earlier one may still appear, so it was not sent again. Delete it there first, or press "Try again" after a day.','पिछला अब भी आ सकता है, इसलिए दोबारा नहीं भेजा। पहले वहाँ से हटाएँ, या एक दिन बाद "फिर कोशिश" दबाएँ।'],hidden_letters:['এখানে লুকোনো বা লেখা উল্টে দেওয়া অক্ষর আছে। মুছে আবার লিখুন','There are hidden letters or letters that turn the text round. Delete and retype','यहाँ छिपे या पाठ उलटने वाले अक्षर हैं। मिटाकर फिर लिखें'],not_yours:['এই ফাইল বা পাশের ফাইলটা অন্য কারও। নিজের ফাইল রাখুন।','This file or one beside it belongs to somebody else. Use your own.','यह फ़ाइल या साथ की फ़ाइल किसी और की है। अपनी फ़ाइल रखें।'],ig_cover:['কভারটা কিছু সময় (প্রায় একদিন) ঠিকানা জানলে যে কেউ খুলতে পারে, কারণ Instagram ওখান থেকেই নেয়।','For a short time (about a day) anyone with its address can open the cover, because Instagram fetches it from there.','कवर कुछ समय (करीब एक दिन) पता जानने वाला कोई भी खोल सकता है, क्योंकि Instagram वहीं से लेता है।'],confirm:['হ্যাঁ, এটাই আমার পেজ','Yes, this is my page','हाँ, यही मेरा पेज है'],unconfirmed:['নাম মিলিয়ে দেখুন। "হ্যাঁ" না বলা পর্যন্ত এখানে কিছু যাবে না।','Check the name. Nothing goes here until you say yes.','नाम मिलाएँ। "हाँ" कहने तक यहाँ कुछ नहीं जाएगा।']};
var P={youtube:'YouTube',facebook:'Facebook',instagram:'Instagram'};
var L=0,S,busy=false,pressed={},app=document.getElementById('app'),sel=document.getElementById('lang');
function w(k){var x=Object.prototype.hasOwnProperty.call(W,k)?W[k][L]:k;return x}
function el(tag,text,cls){var e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e}
function call(f,args,ok){var r=google.script.run.withSuccessHandler(ok).withFailureHandler(function(){busy=false;app.prepend(el('p',w('net')+'. '+w('soon'),'bad'))});r[f].apply(r,args||[])}
function link(t,u){var a=el('a',t);if(/^https:\/\/(youtu\.be|drive\.google\.com|accounts\.google\.com|www\.facebook\.com|www\.instagram\.com)\//.test(u)){a.href=u;a.rel='noopener'}return a}
function btn(t,cls,f){var b=el('button',t,cls);b.type='button';b.onclick=function(){b.disabled=true;f()};return b}
function time(t){return new Date(t).toLocaleString([ 'bn-IN','en-IN','hi-IN'][L],{dateStyle:'medium',timeStyle:'short'})}
function fault(x){return el('p',w(x.c)+(x.d?': '+x.d:''),'bad')}
function press(j,what){pressed[j.id]=1;call('act',[j.id,what,j.plan?j.plan.hash:''],function(){load();work()})}
function card(j){
 var c=el('div',undefined,'card'),p=j.plan,row=el('div',undefined,'row');c.append(el('span',P[j.place],'m'),el('b',j.name));
 if(j.note)c.append(el('p',w(j.note),'bad'));
 if(j.state=='go'){c.append(el('p',w(j.stage||'waiting')+(j.done&&j.stage=='sending'?' '+j.done+'%':'')+(j.next>S.now?'. '+w('soon'):''),'m'));if(j.stage=='sending'){var g=el('progress');g.max=100;g.value=j.done;c.append(g)}row.append(btn(w('stop'),'',function(){press(j,'no')}))}
 else if(j.state=='stop'){c.append(fault(j.fault));if(j.link)c.append(link(P[j.place],j.link));row.append(btn(w('again'),'y',function(){press(j,'again')}));if(/^(cover_refused|yt_slow|cover_or_film)$/.test(j.fault.c))row.append(btn(w('skip'),'',function(){press(j,'skip')}));if(/^(lost|same_title|sent_before)$/.test(j.fault.c))row.append(btn(w('resend'),'',function(){press(j,'resend')}))}
 else if(j.state=='no'){c.append(el('p',w('refusedbyyou'),'m'));row.append(btn(w('again'),'',function(){press(j,'again')}))}
 (j.bad||p&&p.bad||[]).forEach(function(x){c.append(fault(x))});
 if(j.state=='wait'&&p){
  p.notes.forEach(function(x){c.append(el('p',w(x),'m'))});
  var d=el('dl'),a=function(k,v){if(v!==''){d.append(el('dt',w(k)),el('dd',v))}},t=function(v){return w(v===null?'q':v?'y':'n')};
  a({youtube:'channel',facebook:'page',instagram:'account'}[j.place],(p.channelName?p.channelName+' ':'')+(p.channel?'('+p.channel+')':w('none')));a('title',p.title||'');a('who',w('p_'+p.privacy));if(p.privacy!='private')a('when',p.at?time(p.at):w('now'));if(j.place=='youtube'){a('desc',p.description);a('tags',p.tags.join(', '));a('cat',p.category);a('lists',p.playlists.join(', '));a('lang',p.language);a('kids',t(p.kids));a('ai',t(p.ai))}else{a('caption',p.caption);a('ailabel',t(p.ai))}a('cover',p.cover?p.cover.name:w('none'));
  d.append(el('dt',w('size')));var s=el('dd');s.append(link(j.name,j.film),' '+(p.size/1048576).toFixed(1)+' MB, '+p.film.slice(0,8));d.append(s);c.append(d);
  if(!p.bad.length)row.append(btn(w('yes_'+(p.at?'planned':p.privacy)),'y',function(){press(j,'yes')}));
  row.append(btn(w('no'),'',function(){press(j,'no')}));
 }
 if(j.act||pressed[j.id]){row.textContent='';row.append(el('span',w('waiting'),'m'))}
 c.append(row);return c}
function draw(s){S=s;pressed={};L=['bn','en','hi'].indexOf(s.lang);sel.value=s.lang;document.documentElement.lang=s.lang;app.textContent='';app.className='';
 if(s.pause){var z=el('div',undefined,'card');z.append(el('b',w('paused')));if(s.pause.c!='you')z.append(fault(s.pause));app.append(z)}
 s.faults.forEach(function(x){app.append(fault(x))});
 var r=el('div',undefined,'row');r.append(btn(w(s.pause?'resume':'pause'),s.pause?'y':'',function(){call('setPause',[!s.pause],function(){load();if(s.pause)work()})}));
 r.append(btn(w(s.mail?'mailon':'mailoff'),'',function(){call('setMail',[!s.mail],load)}));app.append(r);
 var part=function(k,a){if(a.length){app.append(el('h2',w(k)));a.forEach(function(j){app.append(card(j))})}},of=function(x){return s.jobs.filter(function(j){return x.indexOf(j.state)>=0})};
 part('look',of(['stop']));part('ask',of(['wait']));part('work',of(['go']));
 if(!of(['stop','wait','go']).length)app.append(el('p',w('nothing'),'m'));
 if(s.folder)app.append(link(w('folder'),'https://drive.google.com/drive/folders/'+encodeURIComponent(s.folder)));
 app.append(el('h2',w('place')));var h=el('div',undefined,'card'),put=function(t,kind,id){var q=el('p',t+' ');if(kind)q.append(btn(w('remove'),'',function(){call('disconnect',[kind,id],load)}));h.append(q)};
 Object.keys(s.conn.channels).forEach(function(i){var x=s.conn.channels[i];put('YouTube: '+x.title+' ('+i+')',x.built?'':'c',i)});
 Object.keys(s.conn.pages).forEach(function(i){var x=s.conn.pages[i];put('Facebook: '+x.title+' ('+i+')'+(x.ig?', Instagram: @'+x.igName:''),'p',i);if(!x.ok)h.append(el('p',w('unconfirmed'),'bad'),btn(w('confirm'),'y',function(){call('confirmPage',[i],load)}))});
 if(!h.firstChild)h.append(el('span',w('none'),'m'));app.append(h);more(s);
 part('refusedbyyou',of(['no']));
 if(s.log.length){app.append(el('h2',w('past')));var u=el('div',undefined,'card');s.log.forEach(function(x){var q=el('p',time(x.t)+' · '+x.n+' · '+w(x.c)+' ','m');if(x.l)q.append(link('↗',/^https/.test(x.l)?x.l:'https://youtu.be/'+x.l));u.append(q)});app.append(u)}}
function box(k,fill){var d=el('details',undefined,'card');d.append(el('summary',w(k)));d.ontoggle=function(){if(d.open&&!d.full){d.full=1;fill(d)}};app.append(d)}
function field(d,k,area,hid){var l=el('label',w(k)),i=el(area?'textarea':'input');if(hid)i.type='password';i.autocomplete='off';i.spellcheck=false;l.append(i);d.append(l);return i}
function result(d,f){return function(x){if(x){d.append(fault(x));d.querySelectorAll('button').forEach(function(b){b.disabled=false})}else{document.activeElement.blur();f()}}}
function more(s){
 box('addyt',function(d){call('channelLink',[],function(x){
  if(x.link){var p=el('p');p.append(link(w('signin'),x.link));d.append(p);return}
  d.append(el('p',w('back')),el('code',x.back));var i=field(d,'json',1);d.append(btn(w('save'),'y',function(){var v=i.value;i.value='';call('saveClient',[v],result(d,load))}))})});
 box('addmeta',function(d){var a=field(d,'appid'),b=field(d,'secret',0,1),c=field(d,'token',0,1);d.append(btn(w('save'),'y',function(){var v=[a.value.trim(),b.value.trim(),c.value.trim()];b.value=c.value='';call('connectMeta',v,result(d,load))}))});
 var n=Object.keys(s.conn.pages).filter(function(i){return s.conn.pages[i].ok});if(n.length)box('addsb',function(d){if(s.sb&&s.sb.on){d.append(btn(w('sboff'),'',function(){call('setSB',[''],load)}));return}d.append(el('p',w('sbwarn'),'bad'));n.forEach(function(i){d.append(btn(w('sbon')+': '+s.conn.pages[i].title,'',function(){call('setSB',[i,true],load)}))})})}
function load(){call('pageState',[],draw)}
function work(){if(busy)return;busy=true;call('go',[],function(r){busy=false;load();if(r&&(r.more||r.busy))setTimeout(work,r.busy?15000:500)})}
sel.onchange=function(){call('setLang',[sel.value],load)};
load();work();setInterval(function(){if(!document.hidden&&!app.contains(document.activeElement)&&!app.querySelector('details[open]'))load()},20000);
</script></body></html>`;
