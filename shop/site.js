// Remembers the chosen language on this device and shows sample pages large. The shop works without it.
'use strict';
const KEY = 'shop-lang';
const links = [...document.querySelectorAll('a[data-lang]')];
for (const a of links) a.addEventListener('click', () => { try { localStorage.setItem(KEY, a.dataset.lang); } catch {} });

// First page: go on to the chosen language, or to the browser's. Only links already on the page are used.
if (document.body.classList.contains('pick') && links.length) {
  let saved = ''; try { saved = localStorage.getItem(KEY) || ''; } catch {}
  const want = [saved, ...(navigator.languages || [navigator.language])].map(x => String(x).toLowerCase().split('-')[0]);
  const go = want.map(w => links.find(a => a.dataset.lang === w)).find(Boolean);
  if (go) location.replace(go.href);
}

const big = document.getElementById('big');
if (big && big.showModal) {
  const pic = big.querySelector('img'), pages = [...document.querySelectorAll('a[data-big]')];
  let at = 0;
  const show = i => { at = (i + pages.length) % pages.length; pic.src = pages[at].href; pic.alt = pages[at].querySelector('img').alt; big.scrollTop = 0; };
  pages.forEach((a, i) => a.addEventListener('click', e => { if (e.ctrlKey || e.metaKey || e.shiftKey) return; e.preventDefault(); show(i); big.showModal(); }));
  big.querySelector('button').addEventListener('click', () => big.close());
  big.addEventListener('click', e => { if (e.target === big) big.close(); });
  big.addEventListener('keydown', e => { if (e.key === 'ArrowRight') show(at + 1); if (e.key === 'ArrowLeft') show(at - 1); });
  big.addEventListener('close', () => pages[at].focus());
}
