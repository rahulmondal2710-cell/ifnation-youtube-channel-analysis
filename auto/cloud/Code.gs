/**
 * Auto Upload, cloud version: runs in the owner's own Google account (Google Apps Script). Setup: SETUP_BN.md. Tests: node test_cloud.js
 *
 * Put a video in the Drive folder "Auto Upload" (made by start), with the details beside it as same-name.json and a cover as same-name.jpg.
 * Nothing is sent before the owner's yes on the page; a yes counts only for the text, film and cover that the page showed.
 * The code can delete nothing and holds no key: Google gives a fresh one for an hour at each run, and it goes only to www.googleapis.com.
 */

const API = 'https://www.googleapis.com';
const MB = 1024 * 1024;
const PIECE = 16 * MB;            // Apps Script moves at most 50 MB in one request; YouTube wants multiples of 256 KB
const WORK_MS = 150 * 1000;       // no new piece after this; a run is ended by Google after 6 minutes
const FETCH_S = 70;               // two requests of this length still fit in before that
const DAY_MS = 75 * 60 * 1000;    // of the 90 minutes that Google gives to timed runs in a day
const LATE_MS = 12 * 3600 * 1000; // a planned time that passed longer ago than this needs a new yes
const CATEGORIES = {film: 1, autos: 2, music: 10, pets: 15, sports: 17, travel: 19, gaming: 20, people: 22, comedy: 23, entertainment: 24, news: 25, howto: 26, education: 27, science: 28};

// ---- what the owner starts by hand, once

/** Press "Run" on this. Running it again does no harm. */
function start() {
  owner_();
  folder_(true);
  if (!ScriptApp.getProjectTriggers().some(t => t.getHandlerFunction() === 'tick')) ScriptApp.newTrigger('tick').timeBased().everyMinutes(10).create();
  const c = channel_();
  put_('channel', c);
  console.log('READY. Channel: ' + c.title + ' (' + c.id + '). Now open: Deploy > Test deployments > the web app link.');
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

/** Only the owner. Google keeps others out already; this holds even if the sharing of the page is set wrongly one day. */
function owner_() {
  const me = Session.getEffectiveUser().getEmail();
  if (!me || Session.getActiveUser().getEmail() !== me) throw new Error('Only for the owner.');
  return me;
}

function pageState() {
  owner_();
  const all = props_().getProperties(), out = {jobs: [], log: read_(all.log) || [], pause: read_(all.pause), mail: !!read_(all.mail), lang: read_(all.lang) || 'bn', channel: read_(all.channel), folder: read_(all.folder), faults: read_(all.faults) || [], now: now_()};
  if (!out.folder) return Object.assign(out, {faults: [{c: 'not_started'}]});
  let scan;
  try {
    scan = scan_(out.folder);
  } catch (e) {
    return Object.assign(out, {faults: [told_(e)]});
  }
  out.faults = out.faults.concat(scan.faults);
  let shown = 0;
  for (const f of scan.films) {
    const id = f.id + ':youtube', job = read_(all['j:' + id]) || {state: 'wait'}, act = read_(all['a:' + id]);
    const row = {id, name: f.name, state: job.state, fault: job.fault, note: job.note, done: job.pos ? Math.floor(100 * job.pos / f.size) : 0, link: job.mem && job.mem.id ? 'https://youtu.be/' + job.mem.id : '', stage: job.stage, next: job.next, act: act && act.do, film: f.webViewLink};
    if (job.state !== 'done' && shown++ < 30) {
      try {
        row.plan = plan_(f, scan, out.channel, job);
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
  if (!/^[\w-]{5,100}:youtube$/.test(id) || !['yes', 'no', 'again', 'skip', 'resend'].includes(what)) throw new Error('Unknown.');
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
  return String(text || '').replace(/https?:\/\/\S+/g, '[address]').replace(/ya29\.[\w.-]+/g, '[hidden]').replace(/(Bearer|OAuth)\s+\S+/gi, '[hidden]').replace(/(token|key|secret|upload_id|code)["']?\s*[=:]\s*["']?[^\s"'&]+/gi, '$1=[hidden]').slice(0, 300);
}

/** One request to Google. Redirects are never followed and no other address gets the key. */
function call_(method, url, o) {
  o = o || {};
  if (!url.startsWith(API + '/')) throw new Fault('stop', 'address');
  const q = {method, headers: Object.assign({Authorization: 'Bearer ' + ScriptApp.getOAuthToken()}, o.headers), muteHttpExceptions: true, followRedirects: false, timeoutSeconds: FETCH_S};
  if (o.json) Object.assign(q, {payload: JSON.stringify(o.json), contentType: 'application/json; charset=utf-8'});
  if (o.blob) Object.assign(q, {payload: o.blob, contentType: o.type || 'application/octet-stream'});
  let r;
  try {
    r = UrlFetchApp.fetch(url, q);
  } catch (e) {  // the text of this error names the address, so it is not kept
    if (/too many times/i.test(e.message)) throw new Fault('later', 'google_limit', '', 360);
    if (/permission|authori[sz]/i.test(e.message)) throw new Fault('stop', 'permission');
    throw new Fault('later', 'net');
  }
  const h = {}, was = r.getHeaders();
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

/** The films in the folder, each with the files beside it. */
function scan_(folder) {
  const files = [], faults = [];
  let page = '';
  do {
    const a = ask_(API + '/drive/v3/files?pageSize=1000&spaces=drive&orderBy=createdTime&q=' + encodeURIComponent("'" + folder + "' in parents and trashed = false") +
      '&fields=' + encodeURIComponent('nextPageToken,files(id,name,size,mimeType,md5Checksum,sha256Checksum,webViewLink)') + (page ? '&pageToken=' + encodeURIComponent(page) : ''));
    files.push(...(a.files || []));
    page = a.nextPageToken;
  } while (page);
  const beside = {}, films = [];
  for (const f of files) {
    const m = /^(.*?)\.(json|json\.txt|jpe?g|png|mp4|mov|m4v|webm)$/i.exec(f.name.normalize('NFC').trim());
    if (!m) {
      if (!/google-apps/.test(f.mimeType || '')) faults.push({c: 'strange_file', d: f.name.slice(0, 80)});
      continue;
    }
    f.stem = m[1].trim().toLowerCase();
    f.size = Number(f.size);
    f.sum = f.sha256Checksum || f.md5Checksum;
    const kind = /json/i.test(m[2]) ? 'json' : /jpe?g|png/i.test(m[2]) ? 'cover' : 'film';
    const b = beside[f.stem] = beside[f.stem] || {json: [], cover: [], film: []};
    b[kind].push(f);
    if (kind === 'film' && f.size && f.sum) films.push(f);
  }
  return {films, beside, faults};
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

/** Everything that goes out for one film, read afresh each time. hash is what a yes is tied to. */
function plan_(f, scan, channel, job) {
  const b = scan.beside[f.stem], bad = [], notes = [];
  let j = {};
  if (b.film.length > 1 || b.json.length > 1 || b.cover.length > 1) throw new Fault('stop', 'same_name');
  if (b.json.length) {
    if (b.json[0].size > 200000) throw new Fault('stop', 'bad_json');
    const a = call_('get', API + '/drive/v3/files/' + b.json[0].id + '?alt=media');
    if (a.s !== 200) refuse_(a);
    try {
      j = JSON.parse(a.r.getContentText('UTF-8').replace(/^\uFEFF/, ''));
    } catch (e) {
      throw new Fault('stop', 'bad_json');
    }
    if (!j || typeof j !== 'object' || Array.isArray(j)) throw new Fault('stop', 'bad_json');
  } else notes.push('no_json');
  const say = (k, test) => { if (!test) bad.push({c: 'field', d: k}); return test; };
  const to = j.to === undefined ? {youtube: true} : j.to, times = j.times || {};
  if (!say('to', to && typeof to === 'object' && !Array.isArray(to))) return {bad, notes, hash: ''};
  if (to.facebook || to.instagram) notes.push('others_off');
  if (!to.youtube) return {none: true, bad: [], notes, hash: ''};
  say('times', typeof times === 'object' && !Array.isArray(times));
  const text = (k, v) => say(k, typeof v === 'string' && !/[\u0000-\u0008\u000b\u000c\u000e-\u001f\ud800-\udfff]/u.test(v)) ? v.trim() : '';
  const p = {channel: typeof to.youtube === 'string' ? to.youtube : typeof j.channel === 'string' ? j.channel : channel ? channel.id : ''};
  if (!say('to.youtube', /^UC[\w-]{22}$/.test(p.channel))) p.channel = '';
  p.title = text('title', j.title === undefined ? f.name.replace(/\.[^.]*$/, '').slice(0, 100) : j.title);
  say('title', p.title && [...p.title].length <= 100 && !/[<>]/.test(p.title));
  p.description = text('description', j.description === undefined ? '' : j.description);
  if (j.ai_note !== undefined) {
    const n = text('ai_note', j.ai_note);
    if (n && !p.description.includes(n)) p.description = (p.description + '\n\n' + n).trim();
  }
  say('description', bytes_(p.description) <= 5000 && !/[<>]/.test(p.description));
  p.tags = j.tags === undefined ? [] : j.tags;
  if (!say('tags', Array.isArray(p.tags) && p.tags.every(t => typeof t === 'string' && t.trim() && !/[<>]/.test(t)) && p.tags.reduce((n, t) => n + t.length + (/\s/.test(t) ? 3 : 1), 0) <= 500)) p.tags = [];
  const cat = j.category === undefined ? 24 : j.category;
  p.category = String(CATEGORIES[String(cat).toLowerCase()] || cat);
  say('category', /^\d{1,2}$/.test(p.category));
  p.playlists = j.playlists === undefined ? [] : j.playlists;
  if (!say('playlists', Array.isArray(p.playlists) && p.playlists.length <= 10 && p.playlists.every(x => /^[\w-]{10,60}$/.test(x)))) p.playlists = [];
  p.language = j.language === undefined ? '' : j.language;
  if (!say('language', p.language === '' || /^[a-z]{2,3}(-[A-Za-z]{2,4})?$/.test(p.language))) p.language = '';
  p.privacy = j.privacy === undefined ? 'private' : j.privacy;
  if (!say('privacy', ['private', 'unlisted', 'public'].includes(p.privacy))) p.privacy = 'private';
  const at = times.youtube || j.publish_at || '';
  p.at = 0;
  if (at) {
    if (say('times.youtube', typeof at === 'string' && /^\d{4}-\d\d-\d\dT\d\d:\d\d(:\d\d)?(Z|[+-]\d\d:\d\d)$/.test(at) && Date.parse(at) > 0)) p.at = Date.parse(at);
    p.privacy = 'public';
    if (p.at && p.at < now_() - (job.state === 'go' ? LATE_MS : 0)) bad.push({c: 'time_over'});
  }
  for (const [k, name] of [['kids', 'made_for_kids'], ['ai', 'realistic_ai']]) {
    p[k] = j[name] === undefined ? null : j[name];
    say(name, typeof p[k] === 'boolean' || p[k] === null && p.privacy === 'private');  // these two are only guessed for nobody else's eyes
  }
  const c = b.cover[0];
  if (c) {
    p.cover = {id: c.id, name: c.name, sum: c.sum, type: /png$/i.test(c.name) ? 'image/png' : 'image/jpeg', size: c.size};
    say(c.name, c.size >= 4 && c.size <= 8 * MB && c.sum);
  } else notes.push('no_cover');
  p.film = f.sum;
  return Object.assign({bad, notes, size: f.size, channelName: channel && channel.id === p.channel ? channel.title : '', text: hash_([p.title, p.description, p.tags, p.category, p.language]), hash: hash_(p)}, p);
}

// ---- the work

/** One round over all films. Two rounds never run side by side. */
function run_() {
  const lock = LockService.getScriptLock(), from = now_();
  if (!lock.tryLock(300)) return {busy: true};
  const fresh = [];
  let more = false;
  try {
    if (get_('pause')) return {paused: true};
    const faults = [];
    try {
      const channel = get_('channel'), folder = get_('folder');
      if (!folder) throw new Fault('stop', 'not_started');
      folder_();
      const scan = scan_(folder), all = props_().getProperties(), there = {};
      for (const f of scan.films) {
        const id = f.id + ':youtube';
        there[id] = true;
        if (now_() - from > WORK_MS) { more = true; break; }
        if (get_('pause')) break;
        if (one_(id, f, scan, channel, all, from, fresh)) more = true;
      }
      if (!more) tidy_(all, there, fresh);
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
function one_(id, f, scan, channel, all, from, fresh) {
  const b = scan.beside[f.stem], sig = [f.sum, ...b.json.concat(b.cover, b.film).map(x => x.id + x.sum)].join();
  let job = read_(all['j:' + id]) || {state: 'wait', mem: {}, t: now_()};
  const keep = () => put_('j:' + id, job), press = props_().getProperty('a:' + id), act = read_(press);
  let taken = false;
  const gone = () => { if (press && props_().getProperty('a:' + id) === press) props_().deleteProperty('a:' + id); };
  if (job.state === 'done' && job.film === f.sum) return gone();
  if (job.state === 'done') job = {state: 'wait', mem: {}, t: now_()};  // another film under the same name and number
  if (!act && job.state !== 'go' && job.sig === sig) return;
  if (!act && job.state === 'go' && job.next > now_()) return;
  try {
    const plan = plan_(f, scan, channel, job);
    taken = true;
    if (act) {
      if (act.do === 'yes' && !plan.none && !plan.bad.length) {
        if (act.h === plan.hash) Object.assign(job, {state: 'go', h: plan.hash, tries: 0, next: 0, note: '', fault: null});
        else Object.assign(job, {state: 'wait', note: 'changed'});
      }
      if (act.do === 'no') Object.assign(job, {state: 'no', h: plan.hash, note: '', fault: null});
      if (act.do === 'again' && job.state === 'stop') Object.assign(job, {state: 'go', fault: null, tries: 0, next: 0, looks: 0});
      if (act.do === 'again' && job.state === 'no') Object.assign(job, {state: 'wait', h: ''});
      if (act.do === 'skip' && job.mem.id) Object.assign(job, {state: 'go', fault: null, tries: 0, next: 0, skip: true});
      if (act.do === 'resend' && job.fault && ['lost', 'same_title', 'sent_before'].includes(job.fault.c)) job = {state: 'wait', mem: {}, t: now_(), any: true};
    } else if (job.state === 'no' && job.h !== plan.hash || job.state === 'stop' && job.sig !== sig) Object.assign(job, {state: 'wait', note: 'changed', fault: null});
    job.sig = sig;
    if (job.state === 'go' && (plan.none || plan.bad.length || job.h !== plan.hash)) Object.assign(job, {state: 'wait', note: 'changed'});
    keep();
    gone();
    if (job.state !== 'go') return;
    const more = youtube_(f, plan, job, keep, id, from);
    if (!more) {
      Object.assign(job, {state: 'done', film: f.sum, fault: null, stage: '', next: 0, pos: 0, mem: {id: job.mem.id}});
      keep();
      log_({n: f.name, c: plan.privacy === 'private' ? 'done_private' : plan.at > now_() ? 'done_planned' : 'done_' + plan.privacy, l: job.mem.id});
    }
    return more;
  } catch (e) {
    if (e.kind === 'later') {
      if (!['processing', 'looking', 'held'].includes(e.c)) job.tries = (job.tries || 0) + 1;
      Object.assign(job, {stage: e.c, next: now_() + 60000 * (e.minutes || Math.min(60, Math.pow(2, job.tries || 0)))});
      if (job.tries > 30) Object.assign(job, {state: 'stop', fault: {c: 'tired', d: e.d}});
    } else Object.assign(job, {state: job.state === 'go' ? 'stop' : job.state, fault: told_(e), sig});
    keep();
    if (taken || e.kind !== 'later') gone();  // a yes is not lost because the line broke before it was read
    if (job.state === 'stop') {
      log_({n: f.name, c: job.fault.c});
      fresh.push(f.name + ': ' + job.fault.c);
    }
    if (e.kind === 'halt') throw e;
  }
}

/** Films that were taken out of the folder. */
function tidy_(all, there, fresh) {
  for (const k in all) {
    const id = k.slice(2);
    if (there[id] || !/^[ja]:/.test(k)) continue;
    const job = k[0] === 'j' ? read_(all[k]) : null;
    if (job && job.state === 'go' && (job.mem.id || job.mem.all)) {
      log_({n: id.slice(0, 8), c: 'gone', l: job.mem.id});
      fresh.push('gone');
    }
    props_().deleteProperty(k);  // what was sent stays written down under "s:"
  }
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
    MailApp.sendEmail(Session.getEffectiveUser().getEmail(), 'Auto Upload: needs a look', lines.join('\n') + '\n\nOpen your Auto Upload page.');
  } catch (e) { /* the page shows it all the same */ }
}

// ---- YouTube

/** The channel that this sign-in really reaches. */
function channel_() {
  const got = ask_(API + '/youtube/v3/channels?part=snippet&mine=true').items || [];
  if (!got.length) throw new Fault('stop', 'no_channel');
  if (got.length > 1) throw new Fault('halt', 'many_channels');
  return {id: got[0].id, title: got[0].snippet.title};
}

/** Before every change on YouTube: is it still the right channel, and has nobody pressed stop? */
function mine_(plan, id) {
  const c = channel_();
  if (c.id !== plan.channel) throw new Fault('halt', 'wrong_channel', c.title + ' (' + c.id + ')');
  held_(id);
}
function held_(id) {
  const a = get_('a:' + id);
  if (get_('pause') || a && a.do === 'no') throw new Fault('later', 'held', '', 0.01);
}

function video_(vid, plan) {
  const v = (ask_(API + '/youtube/v3/videos?part=snippet,status,processingDetails&id=' + encodeURIComponent(vid)).items || [])[0];
  if (!v) throw new Fault('later', 'processing', '', 5);
  if (v.snippet.channelId !== plan.channel) throw new Fault('halt', 'wrong_channel', v.snippet.channelId);
  return v;
}

/** The newest 50 films of the channel, private ones too. */
function newest_(plan) {
  const a = call_('get', API + '/youtube/v3/playlistItems?part=snippet&maxResults=50&playlistId=UU' + plan.channel.slice(2));
  if (a.s === 404) return [];  // a channel without films
  if (a.s !== 200) refuse_(a);
  return a.json().items || [];
}

/** True when the time is up and there is more to do. Private first; the cover next; public or planned only at the end. */
function youtube_(f, plan, job, keep, id, from) {
  const mem = job.mem, size = f.size, ledger = 's:' + plan.channel + ':' + f.sum.slice(0, 40);
  const stage = s => { if (job.stage !== s) { job.stage = s; keep(); } };
  if (mem.film && (mem.film !== f.sum || mem.channel !== plan.channel)) {
    if (mem.id || mem.all) throw new Fault('stop', 'film_changed');
    job.mem = {};
    keep();
    return true;
  }
  mine_(plan, id);
  if (!mem.id) {
    const before = get_(ledger);
    if (before && !job.any) throw new Fault('stop', 'sent_before', before.id);
    stage('sending');
    let pos = 0;
    const took = a => {
      const v = a.json();
      if (!v.id) throw new Fault('later', 'net');
      mem.id = v.id;
      job.pos = size;
      keep();
      put_(ledger, {id: v.id, t: now_()});
      if (!v.snippet || v.snippet.channelId !== plan.channel) video_(v.id, plan);
    };
    if (mem.url) {
      const a = call_('put', mem.url, {headers: {'Content-Range': 'bytes */' + size}});
      if (a.s === 200 || a.s === 201) took(a);
      else if (a.s === 308) {
        pos = a.h.range ? Number(a.h.range.split('-')[1]) + 1 : 0;
        if (pos >= size) throw new Fault('later', 'processing', '', 2);
        if (mem.text !== plan.text) delete mem.url;  // corrected meanwhile; half an upload never becomes a video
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
      const a = call_('post', API + '/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status', {json: {snippet: snippet_(plan), status}, headers: {'X-Upload-Content-Length': String(size), 'X-Upload-Content-Type': 'video/*'}});
      if (a.s !== 200) refuse_(a);
      if (!/^https:\/\/www\.googleapis\.com\/(resumable\/)?upload\/youtube\/v3\/videos\?/.test(a.h.location || '')) throw new Fault('stop', 'address');
      Object.assign(mem, {url: a.h.location, text: plan.text, film: f.sum, channel: plan.channel, t: now_(), all: false});
      keep();
    }
    while (!mem.id) {
      if (now_() - from > WORK_MS) return true;
      const end = Math.min(pos + PIECE, size) - 1, blob = bite_(f, pos, end);
      held_(id);
      if (end === size - 1) {  // with the last piece it becomes a video, so look once more whether the film is still the one of the yes
        const now = ask_(API + '/drive/v3/files/' + f.id + '?fields=size,md5Checksum,sha256Checksum,trashed');
        if (now.trashed || Number(now.size) !== size || (now.sha256Checksum || now.md5Checksum) !== f.sum) {
          job.mem = {};
          throw new Fault('stop', 'film_changed');
        }
        mem.all = true;
        keep();
      }
      const a = call_('put', mem.url, {blob, type: 'video/*', headers: {'Content-Range': 'bytes ' + pos + '-' + end + '/' + size}});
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
    const pic = bite_({id: plan.cover.id, size: plan.cover.size}, 0, plan.cover.size - 1);
    mine_(plan, id);
    const a = call_('post', API + '/upload/youtube/v3/thumbnails/set?uploadType=media&videoId=' + encodeURIComponent(mem.id), {blob: pic, type: plan.cover.type});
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
    const has = ask_(API + '/youtube/v3/playlistItems?part=id&playlistId=' + encodeURIComponent(list) + '&videoId=' + encodeURIComponent(mem.id)).items || [];
    if (!has.length) {
      mine_(plan, id);
      ask_(API + '/youtube/v3/playlistItems?part=snippet', {json: {snippet: {playlistId: list, resourceId: {kind: 'youtube#video', videoId: mem.id}}}});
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
    ask_(API + '/youtube/v3/videos?part=status' + (other ? ',snippet' : ''), {method: 'put', json: body});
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
no_json:['বিবরণের .json ফাইল নেই, তাই শিরোনাম ফাইলের নাম থেকে নেওয়া।','No .json file, so the title is the file name.','.json फ़ाइल नहीं है, इसलिए शीर्षक फ़ाइल का नाम है।'],no_cover:['কভার ছবি দেওয়া নেই।','No cover picture.','कवर तस्वीर नहीं है।'],others_off:['Facebook আর Instagram এখনও চালু হয়নি, শুধু YouTube যাবে।','Facebook and Instagram are not built in yet, only YouTube is sent.','Facebook और Instagram अभी चालू नहीं, सिर्फ़ YouTube जाएगा।'],changed:['আগের উত্তরের পরে লেখা, ভিডিও বা কভার বদলেছে। আবার দেখুন।','Text, film or cover changed after your answer. Please look again.','आपके जवाब के बाद कुछ बदला है। फिर देखें।'],refusedbyyou:['আপনি "না" বলেছেন','You said no','आपने "नहीं" कहा'],
waiting:['উত্তর নেওয়া হয়েছে','Answer taken','जवाब ले लिया'],soon:['একটু পরে নিজেই আবার চেষ্টা করবে','It tries again by itself','थोड़ी देर में खुद कोशिश करेगा'],sending:['পাঠানো হচ্ছে','Sending','भेजा जा रहा है'],playlist:['প্লেলিস্টে রাখা হচ্ছে','Adding to the playlist','प्लेलिस्ट में जोड़ रहा है'],opening:['প্রকাশের ব্যবস্থা হচ্ছে','Setting who sees it','दिखाने की तैयारी'],processing:['YouTube ভিডিওটা তৈরি করছে','YouTube is preparing the video','YouTube वीडियो तैयार कर रहा है'],looking:['ভিডিওটা পৌঁছেছে কি না দেখা হচ্ছে','Checking whether it arrived','पहुँचा या नहीं, देख रहा है'],held:['থামানো হচ্ছে','Stopping','रुक रहा है'],
done_private:['YouTube-এ গেছে, private','On YouTube, private','YouTube पर, private'],done_planned:['YouTube-এ গেছে, সময় ঠিক করা','On YouTube, planned','YouTube पर, समय तय'],done_public:['YouTube-এ সবাই দেখছে','On YouTube, public','YouTube पर, public'],done_unlisted:['YouTube-এ গেছে, unlisted','On YouTube, unlisted','YouTube पर, unlisted'],
net:['সংযোগ কেটে গেছে','The connection broke','कनेक्शन टूटा'],busy:['Google এখন ব্যস্ত','Google is busy','Google व्यस्त है'],limit:['YouTube-এর আজকের সীমা শেষ','YouTube\'s limit for today is used up','YouTube की आज की सीमा खत्म'],google_limit:['Google-এর আজকের সীমা শেষ','Google\'s limit for today is used up','Google की आज की सीमा खत्म'],permission:['অনুমতি নেই বা শেষ হয়েছে। Apps Script-এ start আবার চালিয়ে সব অনুমতি দিন।','Permission is missing. Run start again in Apps Script and allow everything.','अनुमति नहीं है। Apps Script में start फिर चलाएँ और सब अनुमति दें।'],
refused:['YouTube বা Drive রাজি হয়নি','YouTube or Drive refused','YouTube या Drive ने मना किया'],address:['অচেনা ঠিকানা, তাই থেমেছে','Unknown address, so it stopped','अनजान पता, इसलिए रुका'],no_folder:['Auto Upload ফোল্ডারটা নেই। start আবার চালান।','The Auto Upload folder is gone. Run start again.','Auto Upload फ़ोल्डर नहीं है। start फिर चलाएँ।'],not_started:['Apps Script-এ start এখনও চালানো হয়নি।','start was not run yet in Apps Script.','Apps Script में start अभी नहीं चला।'],strange_file:['এই ফাইলটা চিনি না','Unknown file','अनजान फ़ाइल'],film_changed:['ভিডিওটা মাঝপথে বদলে গেছে','The film was changed midway','वीडियो बीच में बदल गया'],same_name:['একই নামের একাধিক ফাইল আছে। একটা রাখুন।','Several files have the same name. Keep one.','एक ही नाम की कई फ़ाइलें हैं। एक रखें।'],bad_json:['.json ফাইলে ভুল আছে','The .json file has a mistake','.json फ़ाइल में गलती है'],field:['.json-এর এই ঘরটা ঠিক নয় বা বাকি','This entry is wrong or missing','यह जगह गलत या खाली है'],time_over:['দেওয়া সময় পেরিয়ে গেছে। নতুন সময় লিখুন।','The time has passed. Write a new one.','समय निकल गया। नया समय लिखें।'],tired:['৩০ বার চেষ্টা করেও হয়নি','It failed 30 times','30 बार कोशिश नाकाम'],gone:['কাজের মাঝে ভিডিওটা ফোল্ডার থেকে সরানো হয়েছে। YouTube-এ দেখুন।','The film was removed from the folder midway. Look on YouTube.','वीडियो बीच में हटा दिया गया। YouTube पर देखें।'],inside:['টুলের ভেতরের ভুল। আমাকে জানান।','A fault in the tool. Tell me.','टूल में गड़बड़ी। मुझे बताएँ।'],
no_channel:['এই Google অ্যাকাউন্টে YouTube চ্যানেল পাওয়া যায়নি','No YouTube channel on this Google account','इस Google खाते में YouTube चैनल नहीं मिला'],many_channels:['একাধিক চ্যানেল এসেছে, তাই সব থেমেছে','Several channels answered, so everything stopped','कई चैनल मिले, इसलिए सब रुका'],wrong_channel:['ভুল চ্যানেল! সব থামানো হয়েছে।','Wrong channel! Everything is stopped.','गलत चैनल! सब रोक दिया।'],yt_rejected:['YouTube ভিডিওটা নেয়নি','YouTube did not accept the video','YouTube ने वीडियो नहीं लिया'],yt_slow:['YouTube এক দিনেও ভিডিওটা তৈরি করেনি','YouTube did not finish it within a day','YouTube ने एक दिन में भी तैयार नहीं किया'],cover_refused:['ভিডিও গেছে, কভারটা YouTube নেয়নি','The video is there, the cover was refused','वीडियो गया, कवर नहीं लिया'],not_open:['YouTube বলা মতো প্রকাশ করেনি। ওখানে দেখুন।','YouTube did not set it as asked. Look there.','YouTube ने कहे मुताबिक नहीं किया। वहाँ देखें।'],not_private:['ভিডিওটা private নেই! YouTube-এ এখনই দেখুন।','The video is not private! Look on YouTube now.','वीडियो private नहीं है! अभी YouTube पर देखें।'],lost:['ভিডিওটা পৌঁছেছে কি না জানা যায়নি। YouTube Studio-তে দেখুন।','It is not known whether it arrived. Look in YouTube Studio.','पता नहीं पहुँचा या नहीं। YouTube Studio में देखें।'],sent_before:['এই একই ভিডিও আগেই এই চ্যানেলে গেছে','This same film already went to this channel','यही वीडियो पहले ही जा चुका है'],same_title:['এই নামের ভিডিও চ্যানেলে আগে থেকেই আছে','A video with this title is already there','इस नाम का वीडियो पहले से है'],you:['','','']};
var L=0,S,busy=false,pressed={},app=document.getElementById('app'),sel=document.getElementById('lang');
function w(k){var x=Object.prototype.hasOwnProperty.call(W,k)?W[k][L]:k;return x}
function el(tag,text,cls){var e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e}
function call(f,args,ok){var r=google.script.run.withSuccessHandler(ok).withFailureHandler(function(){busy=false;app.prepend(el('p',w('net')+'. '+w('soon'),'bad'))});r[f].apply(r,args||[])}
function link(t,u){var a=el('a',t);if(/^https:\/\/(youtu\.be|drive\.google\.com)\//.test(u)){a.href=u;a.rel='noopener'}return a}
function btn(t,cls,f){var b=el('button',t,cls);b.type='button';b.onclick=function(){b.disabled=true;f()};return b}
function time(t){return new Date(t).toLocaleString([ 'bn-IN','en-IN','hi-IN'][L],{dateStyle:'medium',timeStyle:'short'})}
function fault(x){return el('p',w(x.c)+(x.d?': '+x.d:''),'bad')}
function press(j,what){pressed[j.id]=1;call('act',[j.id,what,j.plan?j.plan.hash:''],function(){load();work()})}
function card(j){
 var c=el('div',undefined,'card'),p=j.plan,row=el('div',undefined,'row');c.append(el('b',j.name));
 if(j.note)c.append(el('p',w(j.note),'bad'));
 if(j.state=='go'){c.append(el('p',w(j.stage||'waiting')+(j.done&&j.stage=='sending'?' '+j.done+'%':'')+(j.next>S.now?'. '+w('soon'):''),'m'));if(j.stage=='sending'){var g=el('progress');g.max=100;g.value=j.done;c.append(g)}row.append(btn(w('stop'),'',function(){press(j,'no')}))}
 else if(j.state=='stop'){c.append(fault(j.fault));if(j.link)c.append(link('YouTube',j.link));row.append(btn(w('again'),'y',function(){press(j,'again')}));if(j.fault.c=='cover_refused'||j.fault.c=='yt_slow')row.append(btn(w('skip'),'',function(){press(j,'skip')}));if(/^(lost|same_title|sent_before)$/.test(j.fault.c))row.append(btn(w('resend'),'',function(){press(j,'resend')}))}
 else if(j.state=='no'){c.append(el('p',w('refusedbyyou'),'m'));row.append(btn(w('again'),'',function(){press(j,'again')}))}
 (j.bad||p&&p.bad||[]).forEach(function(x){c.append(fault(x))});
 if(j.state=='wait'&&p&&!p.none){
  p.notes.forEach(function(x){c.append(el('p',w(x),'m'))});
  var d=el('dl'),a=function(k,v){if(v!==''){d.append(el('dt',w(k)),el('dd',v))}},t=function(v){return w(v===null?'q':v?'y':'n')};
  a('channel',(p.channelName?p.channelName+' ':'')+'('+p.channel+')');a('title',p.title);a('who',w('p_'+p.privacy));if(p.privacy!='private')a('when',p.at?time(p.at):w('now'));a('desc',p.description);a('tags',p.tags.join(', '));a('cat',p.category);a('lists',p.playlists.join(', '));a('lang',p.language);a('cover',p.cover?p.cover.name:w('none'));a('kids',t(p.kids));a('ai',t(p.ai));
  d.append(el('dt',w('size')));var s=el('dd');s.append(link(j.name,j.film),' '+(p.size/1048576).toFixed(1)+' MB, '+p.film.slice(0,8));d.append(s);c.append(d);
  if(!p.bad.length)row.append(btn(w('yes_'+(p.at?'planned':p.privacy)),'y',function(){press(j,'yes')}));
  row.append(btn(w('no'),'',function(){press(j,'no')}));
 }else if(j.state=='wait'&&p&&p.none)p.notes.forEach(function(x){c.append(el('p',w(x),'m'))});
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
 app.append(el('h2',w('place')));var h=el('div',undefined,'card');h.append(el('b','YouTube'));h.append(el('span',s.channel?s.channel.title+' ('+s.channel.id+')':w('none'),'m'));app.append(h);
 part('refusedbyyou',of(['no']));
 if(s.log.length){app.append(el('h2',w('past')));var u=el('div',undefined,'card');s.log.forEach(function(x){var q=el('p',time(x.t)+' · '+x.n+' · '+w(x.c)+' ','m');if(x.l)q.append(link('YouTube','https://youtu.be/'+x.l));u.append(q)});app.append(u)}}
function load(){call('pageState',[],draw)}
function work(){if(busy)return;busy=true;call('go',[],function(r){busy=false;load();if(r&&(r.more||r.busy))setTimeout(work,r.busy?15000:500)})}
sel.onchange=function(){call('setLang',[sel.value],load)};
load();work();setInterval(function(){if(!document.hidden&&!app.contains(document.activeElement))load()},20000);
</script></body></html>`;
