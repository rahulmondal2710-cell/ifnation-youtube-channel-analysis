'use strict';
(() => {
  const $ = id => document.getElementById(id), KEY = 'maths-sheet-1', W = 1240, H = 1754;
  const S = { lang: 'bn', kinds: ['carry'], level: 2, count: 20, digits: 'bn', name: '', number: 1 + Math.floor(Math.random() * 9999) };
  try { const o = JSON.parse(localStorage.getItem(KEY)) || {};
    if (WORDS[o.lang]) S.lang = o.lang; if (['bn', 'hi', 'en'].includes(o.digits)) S.digits = o.digits;
    const k = (Array.isArray(o.kinds) ? o.kinds : []).filter(x => SUMS.KINDS.includes(x)); if (k.length) S.kinds = k;
    if ([1, 2, 3, 4].includes(o.level)) S.level = o.level; if ([12, 20].includes(o.count)) S.count = o.count; if (typeof o.name === 'string') S.name = o.name.slice(0, 40); } catch {}
  if (WORDS[location.hash.slice(1)]) { const l = location.hash.slice(1); if (l !== S.lang) S.digits = l === 'bn' ? 'bn' : 'en'; S.lang = l; }
  const keep = () => { try { localStorage.setItem(KEY, JSON.stringify({ ...S, number: undefined })); } catch {} };
  const ZERO = { bn: 0x9E6, hi: 0x966, en: 48 }, num = (n, d = S.digits) => String(n).replace(/\d/g, c => String.fromCharCode(ZERO[d] + +c));
  const plain = s => s.replace(/[০-৯]/g, c => c.charCodeAt(0) - 0x9E6).replace(/[०-९]/g, c => c.charCodeAt(0) - 0x966);
  const FONT = "'Hind Siliguri','Hind',system-ui,sans-serif";
  let downloads = null, pages = [];

  // ---- one A4 page, drawn as a picture: looks the same on every phone and on paper
  function page(sums, level, answers) {
    const T = WORDS[S.lang], c = document.createElement('canvas'), x = c.getContext('2d'); c.width = W; c.height = H;
    const text = (s, px, py, size, align = 'left', weight = 400, max) => { x.font = `${weight} ${size}px ${FONT}`; x.textAlign = align; x.fillText(s, px, py, max); };
    x.fillStyle = '#fff'; x.fillRect(0, 0, W, H); x.fillStyle = x.strokeStyle = '#111'; x.lineWidth = 3;
    text(S.name || T.title, 80, 120, 46, 'left', 600, 720);
    text(`${T.no} ${num(S.number)} · ${T.levels[level - 1]}${answers ? ' · ' + T.answers : ''}`, W - 80, 120, 34, 'right', 600, 380);
    if (!answers) { text(`${T.date}: ____________`, 80, 185, 32); text(`${T.right}: ______ / ${num(sums.length)}`, W - 80, 185, 32, 'right'); }
    x.beginPath(); x.moveTo(80, 215); x.lineTo(W - 80, 215); x.stroke();
    const cols = 4, rows = Math.ceil(sums.length / cols), cw = (W - 160) / cols, ch = (H - 300) / rows, big = 54;
    sums.forEach((s, i) => {
      const left = 80 + (i % cols) * cw, top = 235 + Math.floor(i / cols) * ch, sign = s.op === '-' ? '−' : s.op, right = left + cw - 50;
      text(num(i + 1) + ')', left, top + 44, 26);
      if (answers) { text(`${num(s.a)} ${sign} ${num(s.b)}`, left + 46, top + 44, 32, 'left', 400, cw - 60); text('= ' + num(s.ans[0]), left + 46, top + 96, 42, 'left', 600, cw - 60); if (s.ans.length > 1 && s.ans[1]) text(`${T.rem} ${num(s.ans[1])}`, left + 46, top + 142, 32, 'left', 600, cw - 60); return; }
      if (s.op === '÷') { // the usual written form: divisor ) number (
        x.font = `400 ${big}px ${FONT}`; const d = num(s.b), a = num(s.a), dw = x.measureText(d).width, aw = x.measureText(a).width, sx = left + 40, y = top + 92;
        text(d, sx, y, big); text(a, sx + dw + 34, y, big);
        x.beginPath(); x.moveTo(sx + dw + 10, y - 52); x.quadraticCurveTo(sx + dw + 32, y - 18, sx + dw + 10, y + 16); x.stroke();
        x.beginPath(); x.moveTo(sx + dw + aw + 58, y - 52); x.quadraticCurveTo(sx + dw + aw + 36, y - 18, sx + dw + aw + 58, y + 16); x.stroke(); return;
      }
      if (s.kind === 'tables') { text(`${num(s.a)} ${sign} ${num(s.b)} =`, left + 40, top + 92, big - 6); x.lineWidth = 2; x.beginPath(); x.moveTo(left + 40, top + 180); x.lineTo(right, top + 180); x.stroke(); x.lineWidth = 3; return; }
      // digits stand in columns, units under units
      const A = num(s.a), B = num(s.b), step = 38, put = (v, y) => [...v].reverse().forEach((g, k) => text(g, right - 20 - k * step, y, big, 'center'));
      put(A, top + 84); put(B, top + 144); text(sign, right - 20 - Math.max(A.length, B.length) * step - 8, top + 144, big, 'center');
      x.beginPath(); x.moveTo(right - 20 - Math.max(A.length, B.length) * step - 36, top + 164); x.lineTo(right + 6, top + 164); x.stroke();
    });
    if (answers) text(T.again, 80, H - 40, 26);
    return c;
  }

  function make() {
    const T = WORDS[S.lang], out = $('out'); keep();
    if (!S.kinds.length) { $('msg').textContent = T.need; out.replaceChildren(); pages = []; return; }
    $('msg').textContent = ''; $('number').value = num(S.number);
    pages = (S.level === 4 ? [1, 2, 3] : [S.level]).flatMap(l => { const s = SUMS.sheet(S.kinds, l, S.count, S.number); return [{ l, a: false, c: page(s, l, false) }, { l, a: true, c: page(s, l, true) }]; });
    out.replaceChildren(...pages.map(p => {
      const f = document.createElement('figure'), h = document.createElement('figcaption'), i = new Image(), b = document.createElement('button');
      h.textContent = `${p.a ? T.ans : T.sheet} · ${T.levels[p.l - 1]}`; i.src = p.c.toDataURL('image/png'); i.alt = `${h.textContent}, ${T.no} ${num(S.number)}`; i.width = W; i.height = H;
      b.type = 'button'; b.textContent = T.save; b.className = 'save'; b.hidden = !canSave(); b.onclick = () => save(p); f.className = p.a ? 'ans' : ''; f.append(h, i, b); return f; }));
    $('hold').hidden = canSave();
  }
  const framed = (() => { try { return self !== top; } catch { return true; } })(), canSave = () => !framed || !!downloads;
  const save = p => p.c.toBlob(async data => {
    const filename = `maths-${S.number}-${p.l}${p.a ? '-answers' : ''}.png`, T = WORDS[S.lang];
    try { if (downloads) await downloads.save({ filename, data }); else { const a = document.createElement('a'); a.href = URL.createObjectURL(data); a.download = filename; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 30000); } $('msg').textContent = T.saved; }
    catch { $('msg').textContent = T.nosave; } });

  // ---- the questions
  const choice = (type, name, value, on, label, small) => { const l = document.createElement('label'), i = document.createElement('input'), s = document.createElement('span'), b = document.createElement('b'); i.type = type; i.name = name; i.value = value; i.checked = on; i.id = `${name}-${value}`; b.textContent = label; s.append(b); if (small) { const e = document.createElement('small'); e.textContent = small; s.append(e); } l.append(i, s); return l; };
  function draw() {
    const T = WORDS[S.lang]; document.documentElement.lang = S.lang; document.title = T.title;
    for (const k of ['title', 'lead', 'home', 'q1', 'q2', 'q3', 'q4', 'q5', 'hint', 'make', 'hold', 'foot', 'other', 'print', 'no']) $('t-' + k) ? $('t-' + k).textContent = T[k] : $(k).textContent = T[k];
    $('name').placeholder = T.ph; $('name').value = S.name; $('home').href = `index.html#${S.lang}`;
    $('kinds').replaceChildren(...SUMS.KINDS.map(k => choice('checkbox', 'kind', k, S.kinds.includes(k), T.kinds[k][0], num(plain(T.kinds[k][1])))));
    $('levels').replaceChildren(...[1, 2, 3, 4].map(l => choice('radio', 'level', l, S.level === l, T.levels[l - 1])));
    $('counts').replaceChildren(...[12, 20].map(n => choice('radio', 'count', n, S.count === n, num(n))));
    $('digits').replaceChildren(...['bn', 'hi', 'en'].map(d => choice('radio', 'digit', d, S.digits === d, T.digits[d])));
    make();
  }
  document.addEventListener('change', e => { const t = e.target;
    if (t.name === 'kind') S.kinds = [...document.querySelectorAll('[name=kind]:checked')].map(i => i.value);
    else if (t.name === 'level') S.level = +t.value; else if (t.name === 'count') S.count = +t.value;
    else if (t.name === 'digit') { S.digits = t.value; draw(); $('digit-' + t.value).focus(); return; }
    else if (t.id === 'number') { const n = parseInt(plain(t.value), 10); if (n > 0 && n < 100000) S.number = n; }
    else if (t.id === 'name') S.name = t.value.trim().slice(0, 40);
    make(); });
  $('make').onclick = () => { S.number = 1 + Math.floor(Math.random() * 9999); make(); $('out').scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion:reduce)').matches ? 'auto' : 'smooth' }); };
  $('other').onclick = () => { S.lang = S.lang === 'bn' ? 'hi' : 'bn'; S.digits = S.lang === 'bn' ? 'bn' : 'en'; draw(); };
  $('print').hidden = framed; $('print').onclick = () => print();
  const ready = Promise.all([document.fonts.load(`400 54px 'Hind Siliguri'`, '০১অ1'), document.fonts.load(`600 54px 'Hind Siliguri'`, '০১অ1'), document.fonts.load(`400 54px 'Hind'`, '०१अ1'), document.fonts.load(`600 54px 'Hind'`, '०१अ1')]).catch(() => {});
  Promise.race([ready, new Promise(r => setTimeout(r, 4000))]).then(draw);
  if (self.claude && claude.use) claude.use('downloads').then(d => { if (d) { downloads = d; if (pages.length) make(); } }).catch(() => {});
})();
