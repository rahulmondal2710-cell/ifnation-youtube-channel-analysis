// node shop/maths/test-maths.mjs : checks 42,000 sums for the right answer, the right difficulty and no repeats.
import { createRequire } from 'node:module'; import fs from 'node:fs'; import vm from 'node:vm';
const src = fs.readFileSync(new URL('./sums.js', import.meta.url), 'utf8'), m = { exports: {} }; vm.runInNewContext(src, { module: m }); const S = m.exports;
let n = 0, bad = 0, rep = 0; const no = (...x) => { bad++; if (bad < 20) console.log('BAD', ...x); };
// second way to count, written apart from the program: column by column as a child does it
const col = (a, b) => { let c = 0, k = 0; while (a || b) { c = a % 10 + b % 10 + c >= 10 ? 1 : 0; k += c; a = Math.floor(a / 10); b = Math.floor(b / 10); } return k; };
for (const k of S.KINDS) for (const l of [1, 2, 3]) { let ex = new Set();
  for (let i = 1; i <= 100; i++) { const s = S.sheet([k], l, 20, i * 37); if (JSON.stringify(s) !== JSON.stringify(S.sheet([k], l, 20, i * 37))) no('not the same again');
    rep += s.length - new Set(s.map(q => q.a + q.op + q.b)).size;
    for (const q of s) { n++; ex.add(`${q.a}${q.op}${q.b}`); const [r, rem = 0] = q.ans;
      const back = q.op === '+' ? r - q.b === q.a : q.op === '-' ? r + q.b === q.a : q.op === '×' ? r / q.b === q.a : r * q.b + rem === q.a && rem >= 0 && rem < q.b;
      if (!back || r <= 0) no(k, l, q);
      if (k === 'carry' && col(q.a, q.b) < (l === 3 ? 2 : 1)) no('no carry', q);
      if (k === 'borrow' && col(r, q.b) < 1) no('no borrow', q); if (k === 'zero' && (!String(q.a).includes('0') || col(r, q.b) < l)) no('zero', l, q);
      if (k === 'remainder' && !rem) no('no remainder', q); if (k === 'quotzero' && !String(r).includes('0')) no('no zero', q); } }
  console.log(k, l, 'different:', ex.size, [...ex].slice(0, 5).join('  ')); }
console.log(`${n} sums, ${bad} wrong, ${rep} repeated inside a sheet`); process.exit(bad ? 1 : 0);
