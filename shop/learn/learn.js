// Runs the talks. All words are in lesson-bn.js and lesson-hi.js. Where the learner is stands in the address (#story/step/way),
// so back, reload and a missing memory all work. No address is called, nothing is recorded.
//   way: the turns met so far with the answer given, as in a0~b2~b20~c
'use strict';
(() => {
  const L = LESSON, U = L.ui, LANG = document.documentElement.lang, app = document.getElementById('learn');
  const el = (tag, more = {}, ...kids) => {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(more)) if (k === 'on') e.addEventListener('click', v); else if (v === true) e.setAttribute(k, ''); else if (v !== false && v != null) e.setAttribute(k, v);
    e.append(...kids.flat().filter(k => k || k === 0)); return e;
  };
  const en = (text, c) => el('span', { lang: 'en-IN', class: c }, text);
  const num = n => new Intl.NumberFormat(LANG, { numberingSystem: LANG === 'bn' ? 'beng' : 'latn' }).format(n);

  // ---- memory: on this device only, and the lesson does not need it
  const memory = { get() { try { return JSON.parse(localStorage.getItem(L.key)) || {}; } catch { return {}; } }, set(v) { try { localStorage.setItem(L.key, JSON.stringify(v)); return true; } catch { return false; } },
    works() { try { localStorage.setItem(L.key + '-try', '1'); localStorage.removeItem(L.key + '-try'); return true; } catch { return false; } }, clear() { try { localStorage.removeItem(L.key); } catch {} } };

  // ---- voice: only voices that live on the device, so that no word goes to another computer
  const voice = (() => {
    const S = window.speechSynthesis; let dead = !S || !window.SpeechSynthesisUtterance, turn = 0, timer;
    const list = () => { try { return S.getVoices(); } catch { return []; } };
    if (S) { list(); try { S.addEventListener('voiceschanged', list); } catch {} }
    const pick = () => { const own = list().filter(v => v.localService && /^en/i.test(v.lang)), is = l => own.find(v => v.lang.replace('_', '-').toLowerCase().startsWith(l)); return is('en-in') || is('en-gb') || is('en-us') || own[0]; };
    const stop = () => { turn++; clearTimeout(timer); if (S) try { S.cancel(); } catch {} };
    return { stop, get dead() { return dead; },
      speak(text, rate, change) {
        const busy = S && (S.speaking || S.pending); stop(); const me = turn, v = !(!S || !window.SpeechSynthesisUtterance) && pick();
        if (!v) { dead = true; return change('silent'); }
        const fail = () => { if (me !== turn) return; dead = true; stop(); change('silent'); };
        const go = () => { if (me !== turn) return;
          try { const u = new SpeechSynthesisUtterance(text); voice.now = u; u.voice = v; u.lang = v.lang.replace('_', '-'); u.rate = rate;
            u.onstart = () => { if (me === turn) { clearTimeout(timer); dead = false; change('on'); } };
            u.onend = () => { if (me === turn) { clearTimeout(timer); change('off'); } };
            u.onerror = e => { if (!/interrupted|canceled/.test(e.error)) fail(); };
            change('wait'); timer = setTimeout(fail, 4000); S.speak(u);
          } catch { fail(); } };
        if (busy) setTimeout(go, 80); else go();
      } };
  })();
  window.addEventListener('pagehide', voice.stop);

  // ---- where are we: reading and writing the address
  const parse = () => {
    const [n, step, way = '', extra] = location.hash.slice(1).split('/'), story = L.stories[n - 1];
    if (!/^[1-9]$/.test(n) || !story) return null;
    const at = { n: +n, story, step: step || 'intro', way: [], i: 0 };
    if (at.step === 'intro') return at;
    let want = story.first;
    for (const part of way.split('~')) { const m = /^([a-z]\d?)(?:\.(\d))?$/.exec(part); if (!m || m[1] !== want || !Object.hasOwn(story.turns, want)) return null;
      const t = story.turns[want], a = m[2] === undefined ? null : t.answers[m[2]]; if (a === undefined || (a === null && part !== way.split('~').at(-1))) return null;
      at.way.push({ id: want, t, a, k: m[2] }); want = a ? a.to || t.to : null; }
    const last = at.way.at(-1); at.turn = last.t; at.answer = last.a;
    if (at.step === 'say') return last.a && last.a.say ? at : null;
    if (at.step === 'again' || at.step === 'end') { if (want !== 'end') return null; at.i = Number(extra || 0); return at.step === 'end' || whole(at)[at.i] ? at : null; }
    return !last.a && (at.step === 'listen' || at.step === 'choose' || (at.step === 'guess' && last.t.guess) || (at.step === 'words' && last.t.words !== 0)) ? at : null;
  };
  const wayOf = (way, k) => way.map((w, i) => w.id + (i === way.length - 1 ? (k === undefined ? '' : '.' + k) : '.' + w.k)).join('~');
  const link = (n, step, way, i) => '#' + n + (step === 'intro' ? '' : '/' + step + '/' + way + (step === 'again' ? '/' + i : ''));
  // the whole talk again: each turn with the good answer that was found, also when it took two tries
  const whole = at => { const out = []; let line = null; for (const w of at.way) { line = line || w.t; if (w.a && w.a.mood !== 'weak') { out.push([line, w.a]); line = null; } } return out; };
  // every screen up to this one, for "previous page"
  const before = at => {
    const n = at.n, out = ['#', link(n, 'intro')];
    at.way.forEach((w, i) => { const way = at.way.slice(0, i + 1), open = wayOf(way);
      for (const s of ['listen', w.t.guess && 'guess', w.t.words !== 0 && 'words', 'choose']) if (s) out.push(link(n, s, open));
      if (w.a && w.a.mood !== 'weak') out.push(link(n, 'say', wayOf(way, w.k))); });
    if (at.step === 'again' || at.step === 'end') { const way = wayOf(at.way, at.way.at(-1).k); whole(at).forEach((_, i) => out.push(link(n, 'again', way, i))); out.push(link(n, 'end', way)); }
    return out[Math.max(0, out.indexOf(here(at)) - 1)];
  };
  const here = at => link(at.n, at.step, at.step === 'intro' ? '' : wayOf(at.way, at.way.at(-1).k), at.i);
  const go = hash => { if (location.hash === hash || (hash === '#' && !location.hash)) show(); else location.hash = hash; };

  // ---- parts of the screen
  let shownAt = 0, reading = false, deep = 0, swapped = false;
  const calm = f => e => { if (performance.now() - shownAt > 350) f(e); }; // a second quick press does not fall through to the next screen
  const btn = (text, f, c = '') => el('button', { type: 'button', class: 'l-btn ' + c, on: calm(f) }, text);
  const plain = lines => lines.map(x => x[0]).join(' ');
  const picture = (name, text, c = '') => el('img', { class: 'l-pic ' + c, src: `img/${name}.svg`, width: 640, height: 420, alt: text || L.pics[name] });
  const lines = (say, { sound = 1, means = 1 } = {}) => say.map(([a, b, c]) => el('div', { class: 'l-line' }, el('p', { class: 'l-en', lang: 'en-IN' }, a), sound && el('p', { class: 'l-sound' }, el('span', { class: 'l-sr' }, U.sound + ': '), b), means && el('p', { class: 'l-mean' }, el('span', { class: 'l-sr' }, U.means + ': '), c)));
  const bars = say => el('div', { class: 'l-bars', role: 'img', 'aria-label': U.hidden }, plain(say).split(' ').map(w => el('i', { class: 'w' + Math.min(4, Math.ceil(w.length / 2)) })));
  // two listening buttons; "after" runs on the first press, "silent" when there is no voice
  const player = (say, { fast, after, silent, first = '' } = {}) => {
    const line = el('p', { class: 'l-silent', role: 'status' }), box = el('div', { class: 'l-play' }); let used = false;
    const press = rate => calm(() => { voice.speak(plain(say), rate, s => { box.classList.toggle('on', s === 'on' || s === 'wait'); app.classList.toggle('speaking', s === 'on'); line.textContent = s === 'silent' ? U.silent : ''; if (s === 'silent') { reading = true; if (silent) silent(); } });
      if (!used) { used = true; if (after) { a.lastChild.textContent = U.again; a.classList.remove('main'); after(); } } });
    const a = el('button', { type: 'button', class: 'l-btn l-hear ' + first, on: press(fast ? 1 : .85) }, icon(), el('span', {}, U.hear)), b = el('button', { type: 'button', class: 'l-btn l-slow', on: press(.55) }, el('span', {}, U.slow));
    box.append(a, b); return el('div', {}, box, line);
  };
  const icon = () => { const N = 'http://www.w3.org/2000/svg', s = document.createElementNS(N, 'svg'); s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('aria-hidden', 'true');
    for (const d of ['M3 9v6h4l6 5V4L7 9z', 'M16 8q3 4 0 8', 'M19 5q5 7 0 14']) { const p = document.createElementNS(N, 'path'); p.setAttribute('d', d); s.append(p); } return s; };
  const screen = (pic, kids, c = '') => { app.replaceChildren(el('div', { class: 'l-screen ' + c }, pic && el('div', { class: 'l-side' }, pic), el('div', { class: 'l-talk' }, kids))); };
  const h1 = (text, c) => el('h1', { tabindex: -1, class: c }, text);

  // ---- the screens
  const SHOW = {
    intro({ n, story }) { screen(picture(story.pic), [h1(story.name), ...story.intro.map(t => el('p', {}, t)), btn(story.go, () => go(link(n, 'listen', story.first)), 'main')]); },
    listen(at) { const { n, turn } = at, way = wayOf(at.way), next = turn.guess ? 'guess' : turn.words === 0 ? 'choose' : 'words';
      const bubble = el('div', { class: 'l-bubble' }, bars(turn.say)), foot = el('div', { class: 'l-foot' });
      const open = () => { if (!bubble.querySelector('.l-line')) bubble.replaceChildren(...lines(turn.say, { means: 0 })); };
      const more = () => foot.replaceChildren(btn(next === 'guess' ? U.guess : U.next, () => go(link(n, next, way)), 'main'));
      foot.append(btn(U.cannot, () => { reading = true; voice.stop(); open(); more(); foot.querySelector('button').focus(); }, 'quiet'));
      if (reading) { open(); more(); }
      screen(picture(turn.pic), [h1(turn.before, 'l-told'), bubble, player(turn.say, { fast: turn.fast, first: reading ? '' : 'main', after: more, silent: () => { open(); more(); } }), foot]); },
    guess(at) { const { n, turn } = at, g = turn.guess, say = el('p', { class: 'l-answer', role: 'status' }), foot = el('div', { class: 'l-foot' });
      const list = g.options.map(([text, reply], i) => el('button', { type: 'button', class: 'l-btn l-pick', 'aria-pressed': 'false', on: calm(() => { const good = g.open || i === g.right;
        for (const b of list) { b.setAttribute('aria-pressed', String(b === list[i])); b.classList.toggle('good', b === list[i] && good); }
        say.textContent = reply; if (good && !foot.firstChild) foot.append(btn(turn.words === 0 ? U.mine : U.next, () => go(link(n, turn.words === 0 ? 'choose' : 'words', wayOf(at.way))), 'main')); (good ? foot : say).scrollIntoView({ block: 'nearest' }); }) }, text));
      screen(picture(turn.pic), [h1(g.ask), reading && el('div', { class: 'l-bubble small' }, lines(turn.say, { means: 0 })), ...list, say, foot]); },
    words(at) { screen(picture(at.turn.pic, '', 'short'), [h1(U.words, 'l-quiet'), el('div', { class: 'l-bubble' }, lines(at.turn.say)), player(at.turn.say), btn(U.mine, () => go(link(at.n, 'choose', wayOf(at.way))), 'main')]); },
    choose(at) { const { n, turn } = at;
      screen(picture(turn.pic, '', 'wide'), [h1(U.choose), el('p', { class: 'l-sub' }, U.chooseSub), ...turn.answers.map((a, k) => el('button', { type: 'button', class: 'l-btn l-mine', on: calm(() => { const way = wayOf(at.way, k); go(a.mood === 'weak' ? link(n, 'listen', way + '~' + a.to) : link(n, 'say', way)); }) },
        a.say ? [en(a.say[0], 'l-en'), el('span', { class: 'l-sound' }, a.say[1]), el('span', { class: 'l-mean' }, a.say[2])] : el('span', { class: 'l-mean' }, a.quiet)))]); },
    say(at) { const a = at.answer, to = a.to || at.turn.to, way = wayOf(at.way, at.way.at(-1).k);
      screen(picture(at.turn.pic, '', 'wide'), [h1(U.aloud), el('div', { class: 'l-bubble me' }, lines([a.say])), player([a.say]), el('p', { class: 'l-sub' }, U.aloudSub), btn(U.said, () => go(to === 'end' ? link(at.n, 'again', way, 0) : link(at.n, 'listen', way + '~' + to)), 'main')]); },
    again(at) { const all = whole(at), [turn, a] = all[at.i], way = wayOf(at.way, at.way.at(-1).k), theirs = el('div', { class: 'l-bubble' }, bars(turn.say)), mine = el('div', { class: 'l-bubble me' }, el('p', { class: 'l-label' }, U.yours), el('p', { class: 'l-mean' }, a.say[2])), foot = el('div', { class: 'l-foot' });
      const open = () => { if (!theirs.querySelector('.l-line')) theirs.replaceChildren(...lines(turn.say, { sound: 0, means: 0 })); };
      if (reading) open();
      foot.append(btn(U.check, () => { open(); mine.replaceChildren(...lines([a.say])); foot.replaceChildren(btn(U.next, () => go(at.i + 1 < all.length ? link(at.n, 'again', way, at.i + 1) : link(at.n, 'end', way)), 'main')); foot.querySelector('button').focus(); }, 'main'));
      screen(picture(turn.pic, '', 'short'), [h1(U.wholeTitle), at.i === 0 && el('p', { class: 'l-sub' }, U.whole), theirs, player(turn.say, { silent: open }), mine, foot]); },
    end(at) { const e = at.story.end, m = memory.get(), next = L.stories[at.n]; m.done = [...new Set([...(Array.isArray(m.done) ? m.done : []), at.n])]; delete m.at; memory.set(m);
      screen(picture(e.pic), [h1(e.title), el('p', {}, e.text), el('div', { class: 'l-today' }, el('h2', {}, U.today), el('div', { class: 'l-bubble me' }, lines([e.today])), player([e.today]), el('p', {}, e.use)),
        next ? btn(U.nextStory + ': ' + next.name, () => go(link(at.n + 1, 'intro')), 'main') : el('p', { class: 'l-last' }, U.allDone), btn(U.repeat, () => go(link(at.n, 'intro')), 'quiet'), !next && btn(U.home, () => go('#'), 'main')]); }
  };
  const home = () => { const m = memory.get(), done = Array.isArray(m.done) ? m.done : [], first = L.stories.findIndex((_, i) => !done.includes(i + 1)) + 1 || 1, old = typeof m.at === 'string' && /^#[1-9]\/[\w./~]+$/.test(m.at) ? m.at : '';
    const kept = el('p', { class: 'l-kept', role: 'status' }, memory.works() ? U.kept + ' ' : U.notKept);
    if ((old || done.length) && memory.works()) kept.append(el('button', { type: 'button', class: 'l-forget', on: calm(() => { memory.clear(); home(); document.querySelector('.l-kept').textContent = U.forgotten; document.querySelector('.l-kept').scrollIntoView({ block: 'nearest' }); }) }, U.forget));
    screen(picture(...L.cover), [h1(U.title), el('p', { class: 'l-lead' }, U.lead), btn(old ? U.resume : U.begin, () => go(old || link(first, 'intro')), 'main')], 'l-home');
    app.append(el('section', { class: 'l-list' }, el('h2', {}, U.stories), el('p', {}, U.free), el('ol', {}, L.stories.map((s, i) => el('li', {}, el('a', { href: '#' + (i + 1) }, el('img', { src: `img/${s.pic}.svg`, width: 640, height: 420, alt: '' }), el('span', {}, el('b', {}, s.name), el('span', {}, s.about), done.includes(i + 1) && el('em', {}, U.done)))))), el('div', { class: 'l-notes' }, U.notes.map(t => el('p', {}, t)), kept))); };

  const bar = document.getElementById('bar');
  const show = first => { voice.stop(); app.classList.remove('speaking'); const at = parse(); shownAt = performance.now();
    if (!at && location.hash.length > 1) { history.replaceState(null, '', location.pathname + location.search); deep = 0; }
    if (!at) { bar.replaceChildren(el('a', { href: LANG === 'bn' ? 'hi.html' : 'bn.html', lang: LANG === 'bn' ? 'hi' : 'bn', class: 'l-other' }, U.other)); home(); document.title = U.title; }
    else {
      const mains = Object.entries(at.story.turns).filter(([, t]) => !t.part).map(([id]) => id), cur = at.way.at(-1), part = cur && at.step !== 'end' ? (at.step === 'again' ? at.i + 1 : mains.indexOf(cur.t.part || cur.id) + 1) : 0, total = at.step === 'again' ? whole(at).length : mains.length;
      bar.replaceChildren(el('button', { type: 'button', class: 'l-back', on: calm(() => { if (deep > 0) history.back(); else { swapped = true; location.replace(before(at)); } }) }, '‹ ' + U.back), el('span', { class: 'l-part' }, part ? U.part.replace('{a}', num(part)).replace('{b}', num(total)) : ''), el('a', { href: '#' }, U.home));
      SHOW[at.step](at); document.title = at.story.name;
      if (at.step !== 'intro' && at.step !== 'end') { const m = memory.get(); m.at = location.hash; memory.set(m); }
    }
    if (first !== true) { window.scrollTo(0, 0); const h = app.querySelector('h1'); if (h) h.focus({ preventScroll: true }); }
  };
  // how many of our own screens lie behind this one, kept with each entry of the browser's history
  window.addEventListener('hashchange', () => { const s = history.state; if (s && Number.isInteger(s.deep)) deep = s.deep; else { deep = swapped ? 0 : deep + 1; try { history.replaceState({ deep }, ''); } catch {} } swapped = false; show(); });
  if (history.state && Number.isInteger(history.state.deep)) deep = history.state.deep; else try { history.replaceState({ deep: 0 }, ''); } catch {}
  show(true);
})();
