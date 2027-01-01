// Draws the pictures of both editions into img/. Own drawings, no outside source.
//   node shop/learn/make-pictures.mjs
// Colours stand in attributes only: the site's security rule allows no style inside a file.
import fs from 'node:fs'; import path from 'node:path'; import { fileURLToPath } from 'node:url';
const OUT = path.join(path.dirname(fileURLToPath(import.meta.url)), 'img');
const W = 640, H = 420, DARK = '#3a2622';
const p = (d, fill, more = '') => `<path d="${d}" fill="${fill}" ${more}/>`;
const line = (d, c, w = 4, more = '') => `<path d="${d}" fill="none" stroke="${c}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round" ${more}/>`;
const box = (x, y, w, h, c, r = 0, more = '') => `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${r}" fill="${c}" ${more}/>`;
const dot = (x, y, r, c, ry = r) => `<ellipse cx="${x}" cy="${y}" rx="${r}" ry="${ry}" fill="${c}"/>`;
const at = (x, y, s, body, turn = 0) => `<g transform="translate(${x} ${y})${turn ? ` rotate(${turn})` : ''} scale(${s})">${body}</g>`;
const many = (n, f) => Array.from({ length: n }, (_, i) => f(i)).join('');

// ---------- people: head at 0,0, shoulders at 90, drawn down to 330
const LOOK = {
  nisha: { skin: '#a9693f', shade: '#8d5330', cloth: '#e0a021', cloth2: '#c98a12' },
  haru: { skin: '#b67a4b', shade: '#98602f', cloth: '#f4efe2', cloth2: '#d8cfba' },
  arun: { skin: '#7c4a2d', shade: '#643a21', cloth: '#8fb9d8', cloth2: '#6f9dc0' },
  apa: { skin: '#c48a5c', shade: '#a66d42', cloth: '#2f7d5b', cloth2: '#225f45' }
};
const arm = (L, a, side) => { if (!a) return ''; const [ex, ey, hx, hy, torn] = a, sx = side * 66;
  const mx = ex + (hx - ex) * .35, my = ey + (hy - ey) * .35;
  return line(`M${ex} ${ey}L${hx} ${hy}`, L.skin, 22) + dot(hx, hy, 16, L.skin, 17) + line(`M${sx} 112L${ex} ${ey}L${mx} ${my}`, L.cloth2, 36)
    + (torn ? p(`M${ex - 12} ${ey - 42}l15 7 11-12 4 18 15 5-14 9 3 16-15-8-12 9-1-16-14-8z`, L.skin) + line(`M${ex - 20} ${ey - 52}l6 7M${ex + 20} ${ey - 50}l-4 8`, '#fff', 2.5) : ''); };
const mouths = { talk: p('M-13 25q13-7 26 0q-3 17-13 17t-13-17z', '#6e1f1c') + p('M-9 25q9-4 18 0l-1 4h-16z', '#fff'), smile: line('M-17 24q17 17 34 0', '#6e1f1c', 4),
  big: p('M-19 21q19 5 38 0q-4 21-19 21t-19-21z', '#6e1f1c') + p('M-16 22q16 4 32 0l-2 6h-28z', '#fff'), ask: dot(0, 31, 7, '#6e1f1c', 8), flat: line('M-11 30q11-3 22 0', '#6e1f1c', 4), pins: line('M-13 29q13 4 26 0', '#6e1f1c', 4) + line('M-9 29l-9 20M0 31l-1 22M9 29l8 21', '#d8dde0', 2.5) + dot(-18, 50, 3.5, '#d8321f') + dot(-1, 54, 3.5, '#1f8a8a') + dot(17, 51, 3.5, '#e9a52a') };
function person(who, { mouth = 'smile', look = 0, left, right, worry = 0, wet = 0, front = '', noBody = 0 } = {}) {
  const L = LOOK[who], eye = s => dot(s * 19, -3, 8.5, '#fff', 7.5) + dot(s * 19 + look * 3.5, -2, 4.8, '#241512', 5.4);
  const brow = s => line(`M${s * 9} ${-19 - worry * 4}Q${s * 20} ${-25 + worry * 2} ${s * 31} ${-17 + worry * 3}`, who === 'haru' ? '#e8e4dc' : who === 'arun' ? '#5b5552' : '#2a1916', 4.5);
  let back = '', hair = '', dress = '', top = '';
  if (who === 'nisha') { back = p('M-50-10C-56-66-24-76 2-75 36-75 56-50 50-2L46 46Q0 66-46 46z', '#2a1916') + p('M44 20Q72 60 60 118q-4 22-15 30-8-36-4-60z', '#2a1916') + box(45, 138, 18, 9, '#c23a2a', 4);
    hair = p('M-49 2C-54-50-24-66 0-66 30-66 54-46 49 4 42-22 24-36-2-44-22-36-42-24-49 2z', '#2a1916'); top = dot(-48, 20, 4.5, '#ffc46b') + dot(48, 20, 4.5, '#ffc46b');
    dress = line('M-34 84Q-40 150-4 168T34 84', '#47545a', 5) + line('M-4 168V186', '#47545a', 5) + dot(-4, 194, 11, '#b9c5c9') + dot(-4, 194, 6, '#7e8d92'); }
  if (who === 'haru') { back = p('M-50 0q-10-30 8-44l84 0q18 14 8 44l-6 24h-88z', '#e8e4dc'); hair = '';
    top = `<g fill="none" stroke="${DARK}" stroke-width="3"><circle cx="-19" cy="-3" r="14"/><circle cx="19" cy="-3" r="14"/><path d="M-5-4q5-4 10 0"/></g>` + p('M0 13C-10 10-30 14-36 30-22 32-8 28 0 22 8 28 22 32 36 30 30 14 10 10 0 13z', '#f3f0ea');
    dress = p('M-46 84L-24 78-14 240-50 240zM46 84L24 78 30 190-4 196z', '#c9412f') + line('M-42 110l24-3M-42 140l26-3M-44 170l28-3M-45 200l30-3M28 110l16 2M28 140l14 2M20 165l12 2', '#f6d9b0', 4); }
  if (who === 'arun') { back = p('M-50 2C-58-60-26-78 0-78S58-60 50 2z', '#77706c'); hair = p('M-49-4C-50-52-24-64 0-64S50-52 49-4C44-24 36-36 22-40 6-34-18-36-28-42-38-34-45-20-49-4z', '#77706c') + many(6, i => dot(-38 + i * 15, -60 - (i % 5 ? 7 : 0), 11, '#77706c'));
    top = `<g fill="none" stroke="#1f2b33" stroke-width="3.5"><rect x="-35" y="-15" width="29" height="24" rx="7"/><rect x="6" y="-15" width="29" height="24" rx="7"/><path d="M-6-5h12"/></g>` + p('M-20 18Q0 8 20 18 10 22 0 20-10 22-20 18z', '#77706c');
    dress = p('M-24 78L0 104 24 78 34 94 14 120 0 104-14 120-34 94z', '#a9cce5') + line('M0 106V320', '#6f9dc0', 3) + many(4, i => dot(0, 140 + i * 42, 4, '#fff')) + box(24, 146, 38, 42, '#7fabcc', 4) + line('M34 146v-16M46 146v-20', '#e0a021', 5); }
  if (who === 'apa') { back = p('M-58 14C-66-62-30-84 0-84S66-62 58 14L74 96H-74z', '#8f2f4f'); hair = p('M-47 2C-50-44-24-60 0-60S50-44 47 2C42-22 26-38 0-42-26-38-42-22-47 2z', '#5b4a46') + p('M-58 14C-66-62-30-84 0-84S66-62 58 14C52-40 30-58 0-58S-52-40-58 14z', '#a83a5e');
    top = `<g fill="none" stroke="#b98a2c" stroke-width="3"><circle cx="-19" cy="-2" r="13"/><circle cx="19" cy="-2" r="13"/><path d="M-6-3h12"/></g>`;
    dress = p('M-74 92Q-40 70-24 74L8 330H-90z', '#a83a5e') + line('M-28 82Q-34 170-26 230M28 82Q36 170 30 250', '#ffd75a', 11) + many(8, i => line(`M${28 + (i < 5 ? i * 1.3 : 9 - i)} ${100 + i * 20}h7`, '#5b3a12', 2)); }
  const body = noBody ? '' : p('M-28 62h56v24Q82 88 88 128L98 330H-98L-88 128Q-82 88-28 86z', L.cloth) + p('M-20 40h40v38Q0 104-20 78z', L.shade) + dress;
  const drops = wet ? line('M-62-30l-6 14M64-34l6 14M-74 70l-5 14M84 78l5 14M-60 20l-5 12M66 24l5 12', '#5fa9c4', 5) : '';
  return back + body + dot(-48, 2, 9, L.shade, 12) + dot(48, 2, 9, L.shade, 12) + p('M-48-14C-48-52-28-64 0-64S48-52 48-14C48 30 26 58 0 58S-48 30-48-14z', L.skin) + hair
    + dot(-31, 17, 8, '#d8604022', 5) + dot(31, 17, 8, '#d8604022', 5) + eye(-1) + eye(1) + brow(-1) + brow(1) + line('M1 0q7 11-3 12', L.shade, 3.5) + (who === 'haru' ? at(0, 9, .8, mouths[mouth]) : mouths[mouth]) + top + front + arm(L, left, -1) + arm(L, right, 1) + drops;
}

// ---------- things
const umbrella = (c, c2, x, y, s = 1, turn = 0) => at(x, y, s, line('M0-70V74q0 16-13 16t-13-14', '#5a3a26', 7) + p('M-112 0C-108-62-54-96 0-96S108-62 112 0Q92-14 74 0 56-14 37 0 18-14 0 0-18-14-37 0-56-14-74 0-92-14-112 0z', c) + p('M-37 0Q-30-62 0-96 30-62 37 0 18-14 0 0-18-14-37 0z', c2) + line('M0-96v-12', '#5a3a26', 7), turn);
const shut = (c, x, y, turn = 0, stripe = '') => at(x, y, 1, line('M0-20V-66q0-14 13-14t13 12', '#5a3a26', 7) + p('M-15-22h30L5 92h-10z', c) + (stripe ? line('M-12 0l22 8M-10 24l18 7M-7 50l13 5', stripe, 6) : ''), turn);
const bucket = (x, y, inside) => inside + p(`M${x - 46} ${y}h92l-12 96h-68z`, '#7d98a1') + box(x - 50, y - 6, 100, 13, '#9fb6bd', 6) + line(`M${x - 38} ${y + 38}h76`, '#66818a', 4);
const jar = (x, y, c, n = 5) => box(x, y, 46, 58, '#ffffff66', 8) + box(x + 4, y + 20, 38, 35, c, 6) + many(n, i => dot(x + 11 + (i % 3) * 12, y + 26 + Math.floor(i / 3) * 14, 5, '#ffffff55')) + box(x + 3, y - 9, 40, 12, '#c23a2a', 4);
const kettle = (x, y) => at(x, y, 1, p('M-44 0Q-48-52 0-54 48-52 44 0z', '#b9c5c9') + p('M38-20Q62-26 66-50l10 4Q72-10 40-4z', '#a3b1b6') + line('M-28-48Q-30-84 0-84T28-48', DARK, 7) + dot(0, -56, 7, DARK) + line('M84-62q10-12 0-24t4-24', '#ffffffaa', 5));
const glass = (x, y) => p(`M${x} ${y}h28l-4 38h-20z`, '#e9f3f2cc') + p(`M${x + 2} ${y + 9}h24l-3 27h-18z`, '#c67b3a');
const rain = (n = 46) => `<g stroke="#ffffff" stroke-opacity=".6" stroke-width="2.5" stroke-linecap="round">` + many(n, i => { const x = (i * 97) % 470 + 82, y = (i * 61) % 250 + 46; return `<path d="M${x} ${y}l-5 20"/>`; }) + '</g>';
const boat = (x, y, s = 1) => at(x, y, s, p('M-90 0Q0 34 96-6 74 40 0 40T-90 0z', '#6d3f2a') + p('M-38 8Q-34-34 6-34T52 6Q8 22-38 8z', '#c99a55') + line('M-14 12Q-12-28-4-32M22 13Q24-22 16-32', '#9b6f33', 3));
const phone = (x, y, ring, s = 1, turn = 0) => at(x, y, s, box(-40, -74, 80, 148, '#22303a', 14) + box(-33, -60, 66, 116, '#d9f1ec', 5) + dot(0, -30, 15, '#0d5c5d') + dot(0, 8, 27, '#0d5c5d', 15) + box(-26, 8, 52, 20, '#d9f1ec') + dot(0, 36, 13, '#2f9a57') + (ring ? line('M-58-46q-18 46 0 92M-76-62q-28 62 0 124M58-46q18 46 0 92M76-62q28 62 0 124', '#e9692a', 7) : ''), turn);
const note = (x, y, s = 1, turn = 0) => at(x, y, s, box(-58, -28, 116, 56, '#b9b3a2', 4) + box(-51, -21, 102, 42, '#d6d0bd', 3) + `<text x="0" y="11" text-anchor="middle" font-family="sans-serif" font-weight="bold" font-size="30" fill="#4c4a40">500</text>`, turn);
const papers = (x, y, wet = 1) => at(x, y, 1, box(-50, -58, 100, 124, '#fff', 3, 'transform="rotate(7)"') + box(-52, -60, 100, 124, '#fdfaf0', 3, 'transform="rotate(-4)"') + line('M-38-34l70-5M-37-14l72-5M-35 6l72-5M-34 26l44-3', '#8ca0a0', 4) + (wet ? dot(20, 34, 18, '#9fd0e0', 15) + dot(-26, 48, 11, '#9fd0e0', 9) + line('M14 72v12M-26 74v14M36 66v10', '#5fa9c4', 5) : ''));
const folder = (x, y, s, c) => at(x, y, s, p('M-60-38h44l10 12h66v70h-120z', c) + p('M-60-14h120v58h-120z', '#ffffff33') + line('M-60-14h120', '#ffffff99', 3));
const key = (x, y, s = 1, turn = 0) => at(x, y, s, `<circle cx="-62" cy="0" r="24" fill="none" stroke="#4c5357" stroke-width="13"/>` + line('M-36 0H76', '#4c5357', 13) + p('M50 0h13v34h-13zM71 0h12v26h-12z', '#4c5357') + line('M-34-3H74', '#8b9599', 3), turn);
const bubbleOf = (x, y, w, h, tx, ty) => p(`M${x - 16} ${y}L${tx} ${ty}L${x + 16} ${y}z`, '#fff') + `<rect x="${x - w / 2}" y="${y - h}" width="${w}" height="${h + 4}" rx="22" fill="#fff"/>`;
const wrap = body => `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W} ${H}" width="${W}" height="${H}">${body}</svg>\n`;
const made = []; const save = (name, body) => { fs.writeFileSync(path.join(OUT, name + '.svg'), wrap(body)); made.push(name); };
fs.mkdirSync(OUT, { recursive: true });

// ---------- Bengali edition: the tea shop at the ferry landing, seen from behind the counter
const river = (wet = 1) => box(0, 0, W, H, wet ? '#a9c6cf' : '#cfe8ec') + (wet ? dot(190, 62, 90, '#8eafba', 30) + dot(330, 50, 120, '#9bbac4', 34) + dot(480, 66, 90, '#8eafba', 28) : dot(500, 84, 30, '#ffd35c') + dot(210, 70, 54, '#fff', 15))
  + p('M0 168Q60 138 130 156T270 146 400 158 520 144 640 160V200H0z', '#5f8f63') + line('M150 160V126M468 156V112', '#5a3a26', 6) + p('M150 130q-36-8-44 12 24-12 44-6 20-10 46 4-12-24-46-10zM468 114q-38-10-48 12 26-14 48-6 20-12 50 6-14-26-50-12z', '#4a7a50')
  + box(0, 184, W, 110, wet ? '#7ba5b4' : '#8cc3cf') + line('M90 214h60M220 232h80M400 212h70M320 262h56M470 250h60', '#ffffff66', 4) + p('M0 300Q320 270 640 300V420H0z', '#b4694a');
const stall = () => box(0, 0, 76, H, '#8a5436') + box(64, 0, 14, H, '#6d3f2a') + box(566, 0, 74, H, '#8a5436') + box(564, 0, 13, H, '#6d3f2a') + box(0, 0, W, 30, '#6d3f2a') + many(16, i => p(`M${i * 40} 24h40v14q-20 20-40 0z`, i % 2 ? '#f6ead0' : '#d8492f'))
  + box(0, 132, 70, 9, '#5b3422') + box(0, 232, 70, 9, '#5b3422') + jar(12, 74, '#e0a021') + jar(12, 174, '#b5651d') + box(578, 128, 62, 9, '#5b3422') + jar(588, 70, '#2f9a8a');
const counter = (things = '') => box(0, 352, W, 68, '#9c6039') + box(0, 344, W, 15, '#c48452', 3) + line('M30 388h150M240 400h190M470 384h130', '#87502d', 4) + things;
const umbrellas = () => bucket(524, 268, shut('#2c3540', 508, 216, -9) + shut('#3f6fa8', 542, 220, 9, '#f6ead0'));
const landing = (who, things = '', more = '') => river() + rain() + more + stall() + who + counter(things);
const tea = () => kettle(112, 348) + glass(196, 312);
const haruGoes = at(438, 214, .36, p('M-34 60q34-22 68 0l12 120h-92z', '#f4efe2') + box(-26, 178, 20, 62, '#e6dcc4') + box(8, 178, 20, 54, '#e6dcc4') + dot(0, 20, 40, '#b67a4b', 46) + p('M-41 22q0 40 41 42t41-42q-12 14-41 14t-41-14z', '#e8e4dc') + p('M-30 66l14-6 6 90-22 0z', '#c9412f'));

save('bn-1a', landing(at(300, 152, .98, person('nisha', { mouth: 'talk', look: 1, wet: 1, worry: 1, left: [-96, 190, -50, 226], right: [112, 150, 168, 92] })), tea(), boat(482, 262, .7) + haruGoes) + umbrellas().replace(/^/, ''));
save('bn-1b', landing(at(310, 188, .92, person('nisha', { mouth: 'talk', wet: 1, left: [-104, 128, -78, 20], right: [104, 128, 78, 20] })), tea(), boat(490, 250, .6)) + at(310, 118, 1.02, `<path d="M-112 8C-108-44-54-70 0-70S108-44 112 8" fill="#d8321f44" stroke="#d8321f" stroke-width="6" stroke-dasharray="13 10" stroke-linecap="round"/>`) + umbrellas());
save('bn-1c', landing(at(330, 158, .96, person('nisha', { mouth: 'ask', look: -1, worry: 1, wet: 1, left: [-96, 190, -44, 210], right: [96, 190, 44, 212] })), '', boat(490, 250, .6)) + shut('#2c3540', 150, 322, 74) + shut('#3f6fa8', 330, 388, 80, '#f6ead0') + bucket(524, 268, ''));
const secret = shut('#d8321f', 0, 0);
save('bn-1d', river() + rain() + boat(480, 250, .7) + stall() + at(366, 250, 1, secret, 32) + at(320, 156, .98, person('haru', { mouth: 'smile', look: -1, left: [-100, 190, -44, 224], right: [106, 180, 70, 236] })) + counter(tea()) + umbrellas());
save('bn-2a', landing(at(318, 156, .98, person('nisha', { mouth: 'talk', wet: 1, worry: 1, front: papers(0, 170), left: [-100, 190, -46, 206], right: [100, 190, 48, 186] })), tea(), boat(486, 250, .6)) + umbrellas());
save('bn-2b', landing(at(330, 150, .96, person('nisha', { mouth: 'talk', look: 1, left: [-100, 190, -58, 226], right: [102, 176, 128, 218] })), folder(216, 342, .62, '#e9a52a') + folder(440, 330, 1.05, '#2f8f9a'), boat(150, 250, .6)) + umbrellas());
save('bn-2c', landing(at(300, 152, .98, person('nisha', { mouth: 'talk', worry: 1, left: [-100, 190, -52, 214], right: [104, 170, 112, 122] })), tea() + folder(250, 330, .85, '#2f8f9a'), boat(486, 250, .6)) + note(430, 262, 1, -8) + at(0, 0, 1, dot(392, 268, 9, '#a9693f', 15)) + umbrellas());
save('bn-2d', landing(at(300, 152, .98, person('nisha', { mouth: 'big', front: folder(0, 180, .9, '#2f8f9a'), left: [-100, 190, -46, 206], right: [110, 130, 104, 40] })), tea(), boat(486, 250, .6)) + umbrellas());
save('bn-3a', landing('', kettle(112, 348) + at(330, 300, 1, phone(0, 0, 1, .95)), boat(330, 240, 1) ) + umbrellas());
const within = (id, x, y, w, h, body) => `<clipPath id="${id}"><rect x="${x}" y="${y}" width="${w}" height="${h}"/></clipPath><g clip-path="url(#${id})">${body}</g>`;
const clinic = (who, c = '#dff0ec') => bubbleOf(410, 312, 420, 292, 232, 342) + box(212, 32, 396, 268, c, 12) + box(238, 56, 92, 74, '#fff', 4) + p('M276 68h16v16h16v16h-16v16h-16v-16h-16v-16h16z', '#2f9a57') + within('in', 212, 32, 396, 254, who) + box(212, 284, 396, 16, '#8fb9b2');
const held = dot(150, 410, 62, '#a06a42', 42) + phone(146, 316, 0, .95, -8) + line('M108 348q-16 16-12 44M190 340q20 16 16 50', '#a06a42', 24);
const ear = (x, y) => box(x, y, 20, 58, '#22303a', 7);
save('bn-3b', box(0, 0, W, H, '#c48452') + box(0, 0, W, 30, '#6d3f2a') + clinic(at(440, 134, .72, person('nisha', { mouth: 'talk', worry: 1, left: [-98, 180, -40, 206], right: [96, 104, 58, 26], front: ear(48, -24) }))) + held);
save('bn-3c', landing(umbrella('#d8321f', '#e8553c', 396, 168, 1.25) + at(318, 200, .9, person('haru', { mouth: 'smile', left: [-100, 150, -16, 190], right: [108, 150, 87, 64] })), kettle(112, 348), boat(490, 250, .6)) + bucket(524, 268, shut('#2c3540', 508, 216, -9) + shut('#3f6fa8', 542, 220, 9, '#f6ead0')));
const five = h => dot(290, 196, 44, '#fff') + `<circle cx="290" cy="196" r="44" fill="none" stroke="#0d5c5d" stroke-width="6"/>` + line('M290 196V166', DARK, 5) + line(`M290 196l${(22 * Math.sin(h / 6 * Math.PI)).toFixed(1)} ${(-22 * Math.cos(h / 6 * Math.PI)).toFixed(1)}`, DARK, 7);
save('bn-3d', box(0, 0, W, H, '#c48452') + box(0, 0, W, 30, '#6d3f2a') + clinic(at(462, 134, .72, person('nisha', { mouth: 'big', left: [-98, 180, -84, 90], right: [96, 104, 58, 26], front: ear(48, -24) })) + five(5)) + held);
save('bn-3e', river(0) + boat(320, 232, .7) + stall() + umbrella('#d8321f', '#e8553c', 208, 150, .95, -8) + umbrella('#2f6fb0', '#4b8ac8', 440, 150, .95, 8) + at(216, 206, .8, person('nisha', { mouth: 'big', look: 1, left: [-94, 180, -8, 150], right: [96, 190, 60, 230] })) + at(432, 208, .8, person('haru', { mouth: 'smile', look: -1, left: [-96, 190, -60, 230], right: [100, 180, 20, 150] })) + counter(kettle(80, 348) + glass(300, 312) + glass(344, 312)));

// ---------- Hindi edition: the tailor's shop opposite the clock tower
const clock = (x, y, r, h, m) => dot(x, y, r, '#fff8e6') + `<circle cx="${x}" cy="${y}" r="${r}" fill="none" stroke="#7a3d20" stroke-width="${r / 7}"/>` + many(12, i => { const a = i * Math.PI / 6; return dot((x + Math.sin(a) * r * .78).toFixed(1), (y - Math.cos(a) * r * .78).toFixed(1), r / 18, DARK); })
  + [[(h + m / 60) * 30, .45, 8], [m * 6, .68, 11]].map(([d, l, w]) => line(`M${x} ${y}l${(Math.sin(d * Math.PI / 180) * r * l).toFixed(1)} ${(-Math.cos(d * Math.PI / 180) * r * l).toFixed(1)}`, DARK, r / w)).join('');
const tower = (x, h = 10, m = 10, man = '') => box(x - 48, 40, 96, 270, '#d98b52') + box(x - 56, 126, 112, 11, '#b0643a') + box(x - 56, 212, 112, 11, '#b0643a') + p(`M${x - 62} 44L${x} -14L${x + 62} 44z`, '#a8472f') + clock(x, 84, 33, h, m) + p(`M${x - 20} 206v-32a20 20 0 0 1 40 0v32z`, '#5b3422') + man + p(`M${x - 20} 310v-46a20 20 0 0 1 40 0v46z`, '#5b3422');
const square = (h, m, man) => box(0, 0, W, H, '#ffe9bd') + dot(120, 70, 50, '#fff6dd', 14) + dot(300, 46, 60, '#fff6dd', 14) + box(70, 158, 130, 150, '#e9c6a0') + box(196, 186, 120, 122, '#cfd9c2') + box(560, 170, 90, 140, '#e9c6a0') + many(3, i => box(88 + i * 36, 184, 20, 32, '#8c6a55', 3)) + many(3, i => box(212 + i * 34, 210, 18, 28, '#6f7d68', 3)) + tower(478, h, m, man) + p('M0 306Q320 290 640 306V420H0z', '#d9b384');
const cloths = ['#1f8a8a', '#e9a52a', '#a83a5e', '#4b6fb0', '#7aa35a'];
const tailor = () => box(0, 0, 70, H, '#3f6a6b') + box(584, 0, 56, H, '#3f6a6b') + box(0, 0, W, 22, '#2f5253') + many(5, i => box(6, 56 + i * 30, 58, 26, cloths[i], 6) + line(`M12 ${69 + i * 30}h40`, '#ffffff55', 3)) + many(4, i => box(590, 70 + i * 46, 44, 40, cloths[(i + 2) % 5], 6)) + line('M70 24Q320 62 584 24', '#8c6a55', 3) + many(7, i => p(`M${118 + i * 66} ${36 + 10 * Math.sin((i + 1) / 8 * Math.PI)}h26l-13 24z`, cloths[i % 5]));
const table = (things = '') => box(0, 352, W, 68, '#7d5a3c') + box(0, 342, W, 16, '#b98a5c', 3) + things;
const machine = (x, y) => at(x, y, 1, box(-62, -10, 124, 12, '#3a3f45', 4) + p('M-54-10V-26h72V-58h-64q-14 0-14-16t14-14h78q20 0 20 20v58z', '#23282d') + line('M-50-60V-22', '#b9c5c9', 5) + dot(58, -48, 17, '#4b5359') + dot(58, -48, 7, '#b9c5c9') + box(-16, -98, 12, 14, '#d8321f', 2) + line('M-30-72h46', '#e9a52a', 3));
const press = (x, y) => p(`M${x - 84} ${y}h170v-18q-90-12-170 0z`, '#a83a5e') + line(`M${x - 84} ${y - 9}q84-10 168 0`, '#c75a80', 3) + key(x, y - 27, .78);
const toolbox = (x, y) => box(x - 50, y - 48, 100, 50, '#d8492f', 5) + box(x - 50, y - 32, 100, 5, '#a8301c') + line(`M${x - 20} ${y - 48}v-14h40v14`, DARK, 7) + box(x - 8, y - 36, 16, 12, '#ffc46b', 2);
const shop = (who, things, h = 10, m = 10, man = '') => square(h, m, man) + tailor() + who + table(things);
const apaSide = (mouth, more = {}) => at(150, 214, .72, person('apa', { mouth, look: 1, ...more }));

save('hi-1a', shop(apaSide('pins') + at(338, 154, .96, person('arun', { mouth: 'talk', left: [-98, 190, -60, 230], right: [112, 140, 146, 52] })), machine(70, 346) + toolbox(310, 348) + press(510, 344)));
const sheet = (x, y) => box(x - 62, y - 42, 124, 84, '#fffdf4', 4, 'stroke="#c9bfa4" stroke-width="2"') + key(x, y - 6, .58);
save('hi-1b', shop(apaSide('pins') + at(330, 154, .96, person('arun', { mouth: 'talk', front: sheet(0, 166), left: [-102, 190, -60, 186], right: [102, 190, 60, 186] })), machine(70, 346) + press(510, 344)));
save('hi-1c', shop(at(208, 176, .9, person('apa', { mouth: 'pins', look: 1, worry: 1, left: [-104, 140, -118, 96], right: [106, 140, 120, 96] })) + at(414, 164, .92, person('arun', { mouth: 'ask', look: -1, left: [-96, 190, -44, 214], right: [96, 190, 44, 216] })), press(510, 344)));
save('hi-1d', shop(at(300, 160, .96, person('apa', { mouth: 'smile', look: 1, left: [-100, 190, -66, 216], right: [110, 180, 152, 190] })), machine(70, 346) + press(480, 344)));
save('hi-2a', shop(apaSide('pins') + at(350, 154, .96, person('arun', { mouth: 'talk', worry: 1, look: 1, left: [-98, 180, 66, 140], right: [116, 108, 146, 26, 1] })), machine(70, 346) + press(510, 344)));
save('hi-2b', shop(at(350, 154, .96, person('arun', { mouth: 'ask', look: -1, left: [-102, 168, -2, 150], right: [100, 190, 34, 166] })) + at(322, 300, .9, dot(0, 0, 16, '#fff') + `<circle cx="0" cy="0" r="16" fill="none" stroke="#1f2b33" stroke-width="6"/>` + line('M0 0V-9M0 0h6', DARK, 3)), machine(110, 346) + press(510, 344)));
save('hi-2c', shop(apaSide('smile') + at(350, 154, .96, person('arun', { mouth: 'big', left: [-98, 190, -50, 206], right: [112, 140, 128, 56] })), machine(70, 346) + press(510, 344) + at(300, 326, 1, box(-50, -20, 84, 40, '#5b3422', 5) + box(-40, -30, 62, 16, '#d6d0bd', 2) + line('M-50 0h84', '#7a4c33', 3))));
save('hi-2d', shop(at(160, 200, .78, person('apa', { mouth: 'ask', look: 1, worry: 1, left: [-96, 150, -44, 60], right: [96, 150, 44, 60] })) + at(390, 176, .9, person('arun', { mouth: 'big', look: -1, left: [-104, 130, -92, 0], right: [104, 130, 92, 0] })) + key(390, 98, 1.18), machine(70, 346)));
save('hi-3a', shop('', machine(120, 346) + phone(330, 300, 1, .95)));
const wave = (x, y, s = .24) => at(x, y, s, person('arun', { mouth: 'big', worry: 1, left: [-96, 80, -110, -50], right: [96, 80, 110, -50] }));
const inTower = (mouth, more, extra = '') => bubbleOf(410, 312, 420, 292, 232, 342) + box(212, 32, 396, 268, '#c98a5c', 12) + many(5, i => line(`M214 ${74 + i * 46}h392`, '#b0703f', 3)) + within('in', 212, 32, 396, 254, at(430, 134, .72, person('arun', { mouth, right: [96, 104, 58, 26], front: ear(48, -24), ...more })) + extra) + box(212, 284, 396, 16, '#8a5436');
const shutDoor = box(238, 92, 92, 192, '#5b3422', 4) + line('M268 94V282M300 94V282', '#452616', 3) + dot(316, 194, 7, '#e9a52a');
save('hi-3b', box(0, 0, W, H, '#3f6a6b') + box(0, 0, W, 22, '#2f5253') + inTower('talk', { worry: 1, left: [-98, 130, -126, 90] }, shutDoor) + held);
const window_ = `<path d="M222 218V112a66 66 0 0 1 132 0v106z" fill="#5b3422"/>`;
save('hi-3c', box(0, 0, W, H, '#ffe9bd') + dot(540, 70, 60, '#fff6dd', 16) + at(-40, 24, 1, box(170, -40, 236, 440, '#d98b52') + box(156, 224, 264, 20, '#b0643a') + window_ + within('win', 196, 20, 210, 200, at(288, 128, .6, person('arun', { mouth: 'big', worry: 1, left: [-100, 70, -84, -40], right: [100, 70, 150, -44] }))) + box(222, 212, 132, 14, '#b0643a') + p('M238 400V318a50 50 0 0 1 100 0v82z', '#5b3422')) + at(270, 356, .7, key(0, 0, 1, 90)) + p('M0 402H640V420H0z', '#d9b384') + at(500, 360, .9, line('M0 0H-90M-62-26L-92 0l30 26', '#d8321f', 13)));
save('hi-3d', box(0, 0, W, H, '#3f6a6b') + box(0, 0, W, 22, '#2f5253') + inTower('ask', { left: [-98, 130, -110, 60] }, clock(292, 142, 62, 10, 10)) + held);
save('hi-3e', shop(at(150, 208, .78, person('apa', { mouth: 'big', look: 1, left: [-94, 190, -40, 214], right: [104, 130, 120, 40] })) + at(338, 196, .84, person('arun', { mouth: 'big', left: [-96, 190, -44, 214], right: [108, 120, 108, 10] })), machine(540, 346), 4, 0) + line('M424 46l-16-10M420 84h-18M532 46l16-10M536 84h18', '#d8321f', 6));
console.log(made.length + ' pictures in ' + OUT);
