// Makes img/ from the finished files in out/ (covers, marked samples, share pictures, icon). Run only when a cover or page changes:
//   NODE_PATH=$(npm root -g) node shop/make-img.mjs      needs Playwright, pdftoppm and ImageMagick
import { createRequire } from 'node:module';
import { execFileSync as run } from 'node:child_process';
import fs from 'node:fs'; import os from 'node:os'; import path from 'node:path'; import { fileURLToPath, pathToFileURL } from 'node:url';
const { chromium } = createRequire(path.join(process.env.NODE_PATH || '.', 'x.js'))('playwright');
const HERE = path.dirname(fileURLToPath(import.meta.url)), OUT = path.join(HERE, 'out'), IMG = path.join(HERE, 'img'), T = fs.mkdtempSync(path.join(os.tmpdir(), 'img-'));
const jpg = (from, name, w, q = 80) => { for (const [s, x] of [['', w], ['-s', Math.round(w / 2)]]) run('convert', [from, '-background', 'white', '-flatten', '-resize', `${x}x`, '-strip', '-interlace', 'Plane', '-quality', String(q), path.join(IMG, `${name}${s}.jpg`)]); };
const url = f => pathToFileURL(f).href, L = { bn: '', hi: 'hi/', en: 'en/' }, WORD = { bn: 'নমুনা', hi: 'नमूना', en: 'SAMPLE' };
const text = l => JSON.parse(fs.readFileSync(path.join(HERE, `lang/${l}.json`)));
const css = fs.readFileSync(path.join(HERE, 'style.css'), 'utf8').match(/@font-face\{.*\}/g).join('').replaceAll('url(fonts/', `url(${url(HERE)}/fonts/`);
const FISH = fs.readFileSync(path.join(HERE, 'build.mjs'), 'utf8').match(/const FISH = `([^`]+)`/)[1];
const b = await chromium.launch(), page = await b.newPage();
const shot = async (html, w, h, to) => { const f = path.join(T, 'x.html'); fs.writeFileSync(f, `<!DOCTYPE html><meta charset=utf-8><style>${css}*{margin:0;box-sizing:border-box}</style>${html}`); await page.setViewportSize({ width: w, height: h }); await page.goto(url(f)); await page.evaluate(() => document.fonts.ready); await page.screenshot({ path: to }); };
const pdf = { bn: 'tunir-khelar-khata', hi: 'hi/thumku-ki-khel-copy', en: 'en/pindles-trail-book' };
const act = { bn: ['sample-1_vowels', 'sample-2_odd-one-out'], hi: ['sample-1_vowels', 'sample-2_patterns'], en: ['sample-1_letters', 'sample-2_two-the-same'] };
for (const l of Object.keys(L)) {
  const head = l === 'hi' ? 'Tiro Devanagari Hindi' : 'Tiro Bangla', body = l === 'bn' ? 'Hind Siliguri' : 'Hind';
  jpg(path.join(OUT, 'book', L[l], 'cover.png'), `storybook-cover-${l}`, 800);
  run('pdftoppm', ['-r', '110', '-f', '1', '-l', '1', '-singlefile', '-png', path.join(OUT, 'printable', pdf[l] + '_A4.pdf'), path.join(T, 'c')]);
  jpg(path.join(T, 'c.png'), `activity-cover-${l}`, 800, 82);
  for (const n of [1, 2]) {
    jpg(path.join(OUT, 'printable', L[l], act[l][n - 1] + '.png'), `activity-${n}-${l}`, 900, 78);
    await shot(`<img src="${url(path.join(OUT, 'book', L[l], `sample-${n}.png`))}" width=900 height=1276 style="display:block"><p style="position:absolute;left:0;right:0;top:330px;text-align:center;font:600 150px '${body}';color:#fff8;rotate:-24deg;letter-spacing:.04em">${WORD[l]}</p><p style="position:absolute;left:0;right:0;top:960px;text-align:center;font:600 130px '${body}';color:#d8321f2e;rotate:-24deg">${WORD[l]}</p>`, 900, 1276, path.join(T, 's.png'));
    jpg(path.join(T, 's.png'), `storybook-${n}-${l}`, 900, 76);
  }
  jpg(path.join(OUT, 'templates', { bn: 'cover_bangla', hi: 'cover_hindi', en: 'cover_english' }[l] + '.png'), `templates-cover-${l}`, 800, 78);
  const t = text(l), pic = n => url(path.join(IMG, n));
  const share = async (name, h, p, pics) => { await shot(`<body style="background:linear-gradient(#cfe8ec,#fff0c4);width:1200px;height:630px;overflow:hidden;border-bottom:22px solid #b4694a;color:#20302f"><div style="position:absolute;left:60px;top:80px;width:${pics.length > 1 ? 560 : 640}px"><h1 style="font:400 ${h.length > 34 ? 56 : 74}px/1.25 '${head}';text-wrap:balance">${h}</h1><p style="font:400 30px/1.45 '${body}';margin-top:24px">${p}</p></div><div style="position:absolute;right:50px;bottom:22px;display:flex;gap:18px;align-items:flex-end">${pics.map(x => `<img src="${pic(x)}" style="height:${pics.length > 1 ? 340 : 520}px;box-shadow:0 4px 18px #0004;border-radius:4px 4px 0 0">`).join('')}</div>${pics.length > 1 ? `<div style="position:absolute;right:250px;top:0;width:130px"><style>.thread{stroke:#7c5a3c;stroke-width:2}</style>${FISH}</div>` : ''}`, 1200, 630, path.join(T, 'h.png'));
    run('convert', [path.join(T, 'h.png'), '-strip', '-quality', '84', path.join(IMG, `${name}.jpg`)]); };
  await share(`share-${l}`, t.homeTitle, "", [`storybook-cover-${l}.jpg`, `activity-cover-${l}.jpg`]);
  for (const id of ['storybook', 'activity']) await share(`share-${id}-${l}`, t.product[id].name, t.product[id].facts, [`${id}-cover-${l}.jpg`]);
}
jpg(path.join(OUT, 'sheets/cover.png'), 'sheets-cover', 800, 78);
const d = path.join(OUT, 'designs/borders/svg/festive');
await shot(`<body style="background:#fff;width:800px;height:800px"><img src="${url(d)}/03_fish_frame.svg" style="position:absolute;inset:0;width:800px"><img src="${url(d)}/01_marigold-vine_frame.svg" style="position:absolute;left:150px;top:150px;width:500px"><img src="${url(d)}/02_lotus-arches_frame.svg" style="position:absolute;left:255px;top:255px;width:290px">`, 800, 800, path.join(T, 'd.png'));
jpg(path.join(T, 'd.png'), 'designs-cover', 800, 78);
await b.close();
const icon = FISH.match(/<path d="M104[\s\S]*<\/g>/)[0].replace(/<\/g>$/, '');
fs.writeFileSync(path.join(IMG, 'icon.svg'), `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 48 154 154"><rect y="48" width="154" height="154" rx="30" fill="#fff0c4"/>${icon}</svg>\n`);
fs.rmSync(T, { recursive: true });
