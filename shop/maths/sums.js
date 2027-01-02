// Makes the sums. Each kind of sum forces one typical mistake to matter, so that a sheet practises exactly that.
// No page code here: test-maths.mjs loads this file alone and checks thousands of sums.
'use strict';
const SUMS = (() => {
  const digits = n => String(n).split('').reverse().map(Number);
  const carries = (a, b) => { const x = digits(a), y = digits(b); let c = 0, n = 0; for (let i = 0; i < Math.max(x.length, y.length); i++) { c = (x[i] || 0) + (y[i] || 0) + c > 9 ? 1 : 0; n += c; } return n; };
  const borrows = (a, b) => { const x = digits(a), y = digits(b); let c = 0, n = 0; for (let i = 0; i < x.length; i++) { c = x[i] - c < (y[i] || 0) ? 1 : 0; n += c; } return n; };
  const throughZero = (a, b) => { const x = digits(a), y = digits(b); let c = 0, n = 0; for (let i = 0; i < x.length; i++) { if (c && x[i] === 0) n++; c = x[i] - c < (y[i] || 0) ? 1 : 0; } return n; };
  const mulCarries = (a, d) => { let c = 0, n = 0; for (const x of digits(a)) { c = Math.floor((x * d + c) / 10); if (c) n++; } return n; };
  const random = seed => () => { seed = seed + 0x6D2B79F5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };

  // each: [smallest a, largest a, smallest b, largest b] for levels 1 to 3, and what must be true
  const KINDS = {
    carry: { op: '+', range: [[12, 79, 3, 48], [35, 489, 16, 398], [256, 4899, 178, 4899]], ok: (a, b, l) => l === 1 ? carries(a, b) === 1 && a + b < 100 : l === 2 ? carries(a, b) >= 1 && a + b < 1000 : carries(a, b) >= 2 && a + b < 10000 },
    borrow: { op: '-', range: [[21, 98, 3, 79], [121, 989, 14, 879], [312, 9899, 125, 8799]], ok: (a, b, l) => a - b > 1 && !String(a).includes('0') && (l === 1 ? borrows(a, b) === 1 : l === 2 ? borrows(a, b) === 1 : borrows(a, b) >= 2) },
    zero: { op: '-', range: [[20, 90, 3, 78], [101, 909, 12, 789], [1001, 9009, 123, 7899]], ok: (a, b, l) => a - b > 1 && (l === 1 ? a % 10 === 0 && b % 10 > 0 : l === 2 ? throughZero(a, b) === 1 && borrows(a, b) >= 2 : throughZero(a, b) >= 2) },
    tables: { op: '×', range: [[2, 5, 2, 9], [6, 9, 3, 9], [6, 12, 6, 12]], ok: () => true },
    mulcarry: { op: '×', range: [[13, 49, 2, 5], [124, 899, 3, 9], [13, 89, 12, 89]], ok: (a, b, l) => a % 10 > 0 && b % 10 > 0 && (l === 1 ? mulCarries(a, b) >= 1 && a * b < 200 : l === 2 ? mulCarries(a, b) >= 2 : mulCarries(a, b % 10) >= 1) },
    remainder: { op: '÷', range: [[7, 49, 2, 5], [25, 99, 2, 8], [125, 989, 3, 9]], ok: (a, b, l) => a % b > 0 && (l === 1 ? a / b < 10 : a / b >= 10) },
    quotzero: { op: '÷', range: [[20, 630, 2, 9], [202, 981, 2, 9], [203, 1999, 2, 9]], ok: (a, b, l) => { const q = Math.floor(a / b); return l === 1 ? a % b === 0 && q >= 10 && q < 100 && q % 10 === 0 : l === 2 ? a % b === 0 && q > 100 && Math.floor(q / 10) % 10 === 0 && q % 10 > 0 : a % b > 0 && q > 100 && Math.floor(q / 10) % 10 === 0; } },
  };
  const answer = (op, a, b) => op === '+' ? [a + b] : op === '-' ? [a - b] : op === '×' ? [a * b] : [Math.floor(a / b), a % b];

  function one(kind, level, rnd) {
    const k = KINDS[kind], [a0, a1, b0, b1] = k.range[level - 1], n = (x, y) => x + Math.floor(rnd() * (y - x + 1));
    for (let i = 0; i < 20000; i++) { const a = n(a0, a1), b = n(b0, b1); if (k.ok(a, b, level)) return { kind, op: k.op, a, b, ans: answer(k.op, a, b) }; }
    throw new Error(`no sum for ${kind} ${level}`);
  }
  // the same number, level and choice always give the same sheet
  function sheet(kinds, level, count, number) {
    const rnd = random(number * 31 + level * 7919), seen = new Set(), out = [];
    for (let i = 0; out.length < count; i++) { let s, t = 0; do s = one(kinds[i % kinds.length], level, rnd); while (seen.has(s.a + s.op + s.b) && ++t < 400); seen.add(s.a + s.op + s.b); out.push(s); }
    for (let i = out.length - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); [out[i], out[j]] = [out[j], out[i]]; }
    return out;
  }
  return { KINDS: Object.keys(KINDS), sheet, carries, borrows, throughZero };
})();
if (typeof module !== 'undefined') module.exports = SUMS;
