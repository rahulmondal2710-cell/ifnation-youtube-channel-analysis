// One language in one HTML file, for a private trial: opens with a press, without internet.
//   node shop/learn/make-single.mjs bn /path/to/file.html
import fs from 'node:fs'; import path from 'node:path'; import { createHash } from 'node:crypto'; import { fileURLToPath } from 'node:url';
const HERE = path.dirname(fileURLToPath(import.meta.url)), [lang, out] = process.argv.slice(2), read = f => fs.readFileSync(path.join(HERE, f), 'utf8');
if (!['bn', 'hi'].includes(lang) || !out || !out.endsWith('.html') || path.resolve(out) === path.join(HERE, lang + '.html')) { console.error('Use: node make-single.mjs bn|hi /path/to/file.html'); process.exit(2); }
const b64 = f => fs.readFileSync(path.join(HERE, f)).toString('base64');
const fonts = lang === 'bn' ? ['Tiro Bangla', 'Hind Siliguri'] : ['Tiro Devanagari Hindi', 'Hind'];
const css = (read('../style.css').replace(/@font-face\{[^}]*\}\n?/g, f => fonts.includes(/font-family:'([^']+)'/.exec(f)[1]) ? f : '') + read('learn.css')).replace(/url\((fonts\/[\w-]+\.woff2)\)/g, (_, f) => `url(data:font/woff2;base64,${b64('../' + f)})`);
const pictures = Object.fromEntries(fs.readdirSync(path.join(HERE, 'img')).filter(f => f.startsWith(lang + '-') && f.endsWith('.svg')).map(f => [f.slice(0, -4), 'data:image/svg+xml;base64,' + b64('img/' + f)]));
const js = ['window.PICTURES = ' + JSON.stringify(pictures) + ';', read(`lesson-${lang}.js`), read('learn.js')];
const all = js.join('\n'); if (/<\/(script|style)/i.test(all + css) || /url\((?!data:)/.test(css)) throw new Error('something cannot go into one file');
const hash = t => `'sha256-${createHash('sha256').update(t).digest('base64')}'`;
const rule = `default-src 'none'; img-src data:; font-src data:; style-src ${hash(css)}; script-src ${hash(all)}; connect-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'; require-trusted-types-for 'script'`;
const page = read(lang + '.html').replace(/(http-equiv="Content-Security-Policy" content=")[^"]*/, (_, a) => a + rule).replace(/<link rel="stylesheet"[^>]*>\n/g, '').replace(/<script src[^>]*><\/script>\n/g, '')
  .replace('</head>', () => `<style>${css}</style>\n</head>`).replace('</body>', () => `<script>${all}</script>\n</body>`);
fs.mkdirSync(path.dirname(path.resolve(out)), { recursive: true }); fs.writeFileSync(out, page); console.log(`${out}: ${Math.round(Buffer.byteLength(page) / 1024)} KB`);
