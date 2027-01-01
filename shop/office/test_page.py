#!/usr/bin/env python3
"""The page in a real browser, on a temporary book. Needs Node with Playwright and Chromium; without them it is skipped.

  python3 shop/office/test_page.py [folder for pictures]
"""
import os, shutil, subprocess, sys, threading, unittest

sys.dont_write_bytecode = True
import test_office as t
import office, store

SHOTS = sys.argv.pop(1) if len(sys.argv) > 1 and os.path.isdir(sys.argv[1]) else ''
SCRIPT = r'''
const {chromium} = require('playwright'), assert = require('assert'), fs = require('fs');
(async () => {
  const [url, door, tmp, shots] = process.argv.slice(2), b = await chromium.launch();
  const c = await b.newContext({viewport: {width: 390, height: 800}, acceptDownloads: true, locale: 'bn-IN', permissions: ['clipboard-read', 'clipboard-write']}), faults = [], outside = [];
  await c.route(u => !u.href.startsWith(url) && !['file:', 'blob:', 'data:'].includes(u.protocol), r => { outside.push(r.request().url()); return r.abort(); });
  const watch = p => { p.on('pageerror', e => faults.push(String(e))); p.on('console', m => { if (m.type() === 'error' && !/status of 4(00|09|03)/.test(m.text())) faults.push(m.text()); }); p.setDefaultTimeout(9000); return p; };
  const p = watch(await c.newPage());
  const shot = (n, q = p) => shots ? q.screenshot({path: `${shots}/${n}.png`, fullPage: !n.includes('form')}) : 0;
  const wide = async (q = p) => { const [a, w] = await q.evaluate(() => [document.documentElement.scrollWidth, innerWidth]); assert(a <= w, `${q.url()} is ${a} wide in ${w}`);
    const d = await q.evaluate(() => { const x = document.querySelector('dialog[open]'); return x ? x.scrollWidth - x.clientWidth : 0; }); assert(d <= 0, 'the form is too wide'); };
  const tab = async (n, q = p) => { await q.click(`nav a[href="#${n}"]`); await q.locator('nav a[aria-current]', {hasText: ''}).first().waitFor(); await q.waitForTimeout(150); await wide(q); };
  const press = (x, q = p) => q.getByRole('button', {name: x, exact: true}).first().click();
  const fill = async (f, q = p) => { for (const k in f) { const i = q.locator('#f-' + k); if (await i.evaluate(e => e.tagName === 'SELECT')) await i.selectOption(f[k]); else await i.fill(f[k]); } };
  const save = async (q = p) => { await wide(q); await q.locator('#box button.main').last().click(); await q.locator('#box').waitFor({state: 'hidden'}); await q.waitForTimeout(150); };
  const day = n => { const d = new Date(); d.setDate(d.getDate() + n); return [d.getFullYear(), d.getMonth() + 1, d.getDate()].map(x => String(x).padStart(2, '0')).join('-'); };
  const evil = '<img src=x onerror=window.harm=1><script>window.harm=1</scr' + 'ipt>';

  await p.goto(url);
  assert((await p.textContent('body')).includes('start.bat'));
  await p.goto(door); await p.waitForURL(url);
  assert.equal(await p.evaluate(() => document.cookie), '');
  await p.getByText('আজ আর কোনো কাজ বাকি নেই').waitFor();

  await tab('settings');
  await fill({name: 'রঙিন স্টুডিও', contact: 'studio@example.test', pay: 'UPI: studio@upi'}); await press('সেভ করুন');
  await p.locator('#said', {hasText: 'সেভ হয়েছে'}).waitFor();

  // money, with a picture of the bill and a wrong amount first
  await tab('money'); await press('টাকা গেল');
  await fill({amount: '12,50', category: 'সফটওয়্যার', source: evil}); await p.locator('#box button.main').click();
  await p.locator('#box .bad', {hasText: 'বোঝা গেল না'}).waitFor();
  await fill({amount: '1,250.50'});
  await p.setInputFiles('#f-file', {name: 'bill.png', mimeType: 'image/png', buffer: Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==', 'base64')});
  await shot('form-money'); await save();
  assert((await p.textContent('#entries')).includes('₹1,250.50'));
  const [pic] = await Promise.all([c.waitForEvent('page'), p.getByRole('link', {name: 'বিলের ফাইল'}).click()]);
  await pic.waitForLoadState(); assert(await pic.evaluate(() => document.images[0].naturalWidth === 1)); await pic.close();

  // the shop's file: look, take in, and the same one again
  const csv = 'Purchase ID,Item Name,Purchase Email,Purchase Date,Sale Price ($),Fees ($),Fully Refunded?\n' + [1, 2, 3].map(i => `g${i},Activity book,b${i}@x.test,${day(-i)},5.00,1.15,${i === 3}`).join('\n') + '\nbad,Book,x,nonsense,5,1,false\n';
  for (const again of [0, 1]) {
    await press('দোকানের বিক্রির ফাইল তুলুন');
    await p.setInputFiles('#f-csv', {name: 's.csv', mimeType: 'text/csv', buffer: Buffer.from(csv)});
    await p.selectOption('#f-source', 'Gumroad');
    await p.fill('#f-rate', '85.5'); await p.locator('#f-rate').blur();
    await p.locator('#found', {hasText: again ? 'আগেই খাতায় আছে 3টা' : 'নতুন বিক্রি 3টা, ₹1,282.50'}).waitFor();
    assert((await p.textContent('#found')).includes('লাইন 5'));
    if (!again) { await shot('form-sales'); await save(); }
    else { await p.locator('#box button.main').click(); await p.locator('#box p[role=alert]', {hasText: 'নতুন'}).waitFor(); p.once('dialog', d => d.accept()); await press('থাক'); }
  }
  await p.selectOption('#period', 'all'); await p.locator('#sums', {hasText: '₹1,282.50'}).waitFor();
  const [dl] = await Promise.all([p.waitForEvent('download'), p.getByRole('link', {name: 'CSV নামান'}).click()]);
  assert(fs.readFileSync(await dl.path(), 'utf8').includes('1250.50'));

  // an order with a script in the buyer's name, due in two days, then its bill with an advance
  await tab('orders'); await press('নতুন অর্ডার');
  await fill({what: 'বিয়ের ভিডিও এডিটিং', new_name: 'রবি ' + evil, new_contact: '98xxxxxx10', price: '8,000', due: day(2), stage: 'working', files: 'Videos/wedding'}); await save();
  assert((await p.textContent('#orders')).includes('আর 2 দিন বাকি'));
  await press('বিল বানান');
  await p.selectOption('#f-lang', 'hi'); await p.fill('#q1', '1'); await press('আরেকটা লাইন');
  await p.fill('#w2', 'सबटाइटल बनाना'); await p.fill('#q2', '12.5'); await p.fill('#p2', '80');
  await p.selectOption('#f-lang', 'en'); assert.equal(await p.inputValue('#w2'), 'Subtitles');
  await fill({advance: '3000', due: day(0), date: day(-3)}); await shot('form-bill'); await save();
  await p.locator('#bills', {hasText: '₹9,000.00'}).waitFor(); await wide();
  await press('টাকা এলো'); assert.equal(await p.inputValue('#f-amount'), '3000.00'); await fill({amount: '9000.01'}); await p.locator('#box button.main').click();
  await p.locator('#box p[role=alert]', {hasText: 'বেশি'}).waitFor(); await fill({amount: '3000'}); await save();
  await p.locator('#bills', {hasText: 'বাকি ₹6,000.00'}).waitFor(); await shot('bills-390');
  const [paper] = await Promise.all([c.waitForEvent('page'), p.getByRole('link', {name: 'দেখুন ও ছাপুন'}).click()]);
  watch(paper); await paper.waitForLoadState(); await wide(paper);
  const text = await paper.textContent('main');
  for (const x of ['This is not a tax invoice.', '₹6,000.00', 'Balance due', '<img src=x']) assert(text.includes(x), x);
  assert.equal(await paper.evaluate(() => window.harm), undefined);
  await shot('paper-390', paper); await paper.setViewportSize({width: 1280, height: 900}); await shot('paper-1280', paper);
  const pdf = await paper.pdf({preferCSSPageSize: true}); assert.equal((pdf.toString('latin1').match(/\/Type\s*\/Page\b/g) || []).length, 1); if (shots) fs.writeFileSync(shots + '/paper.pdf', pdf);
  await paper.close();

  // two tabs: the slower one is told, and nothing is lost
  const q = watch(await c.newPage()); await q.goto(url + '#orders'); await q.locator('#orders .row').waitFor();
  await tab('orders'); await press('বদলান'); await press('পরের ধাপ', q); await q.locator('#orders', {hasText: 'ক্রেতা দেখছে'}).waitFor();
  await fill({price: '1'}); await p.locator('#box button.main').click(); await p.locator('#box p[role=alert]', {hasText: 'অন্য ট্যাবে'}).waitFor();
  p.once('dialog', d => d.dismiss()); await press('থাক'); assert(await p.locator('#box').isVisible());
  p.once('dialog', d => d.accept()); await p.keyboard.press('Escape'); await p.locator('#box').waitFor({state: 'hidden'});

  // ready answers: nothing can be copied with an empty place
  await tab('answers');
  assert(await p.getByRole('button', {name: 'কপি করুন'}).isDisabled());
  for (const i of await p.locator('input[id^=slot]').all()) await i.fill('Ravi $& x'); await press('কপি করুন');
  await p.locator('#said', {hasText: 'কপি হয়েছে'}).waitFor();
  const copied = await p.evaluate(() => navigator.clipboard.readText()); assert(copied.includes('Ravi $& x') && !/[{}]/.test(copied));
  for (const l of ['हिन्दी', 'English']) { await press(l); await wide(); } await shot('answers-390');

  // today
  await tab('today'); await press('কাজ লিখে রাখুন'); await fill({what: 'প্রুফ দেখার লোক খুঁজুন'}); await save();
  await p.locator('#todo .row').nth(3).waitFor(); assert.equal(await p.evaluate(() => window.harm), undefined); await shot('today-390');

  // backup: locked file, wrong password, damaged file, then back again
  await tab('backup'); await p.fill('#f-pass', 'short'); await p.fill('#f-pass2', 'short'); await press('ব্যাকআপ নামান'); await p.getByText('অন্তত 10টা অক্ষর দিন').waitFor();
  const word = 'লম্বা পাসওয়ার্ড ১২৩'; await p.fill('#f-pass', word); await p.fill('#f-pass2', word);
  const [bk] = await Promise.all([p.waitForEvent('download'), press('ব্যাকআপ নামান')]); const file = tmp + '/b.backup'; await bk.saveAs(file);
  await p.getByText('Downloads ফোল্ডারে').waitFor(); const raw = fs.readFileSync(file);
  assert(raw.subarray(0, 15).toString() === 'OFFICE-BACKUP-1' && !raw.includes('SQLite') && !raw.includes('Subtitles')); await shot('backup-390');
  await tab('people'); p.once('dialog', d => d.accept()); await press('তথ্য মুছুন'); await p.getByText('এখনও কোনো ক্রেতা নেই').waitFor();
  const hurt = Buffer.from(raw); hurt[hurt.length >> 1] ^= 1;
  const back = async (buf, w, want) => { await tab('backup'); await p.setInputFiles('#f-old', {name: 'b.backup', mimeType: 'application/octet-stream', buffer: buf}); await p.fill('#f-oldpass', w); await press('এই ব্যাকআপ ফেরান'); if (want) await p.getByText(want).waitFor(); };
  await back(raw, 'wrong password', 'পাসওয়ার্ড ভুল'); await back(hurt, word, 'ফাইলটা নষ্ট'); await back(raw.subarray(0, 5000), word, 'ফাইলটা নষ্ট'); await back(Buffer.from('hello'), word, 'ব্যাকআপ ফাইল নয়');
  await tab('people'); await p.getByText('এখনও কোনো ক্রেতা নেই').waitFor();
  p.on('dialog', d => d.accept()); await back(raw, word); await p.waitForURL(u => u.hash === '#today'); await p.locator('#todo').waitFor();
  await tab('people'); await p.locator('#people', {hasText: 'রবি'}).waitFor();
  const told = q.waitForEvent('dialog'); press('পরের ধাপ', q); const told2 = await told; assert(told2.message().includes('নতুন করে খুলুন')); await told2.accept();  // the other tab belonged to the old book

  // every page at laptop size, and in the dark
  await p.setViewportSize({width: 1280, height: 860});
  for (const n of ['today', 'money', 'bills', 'orders', 'answers', 'people', 'backup', 'settings']) { await tab(n); await shot(n + '-1280'); }
  await p.emulateMedia({colorScheme: 'dark'}); await tab('money'); await shot('money-dark-1280');
  await p.setViewportSize({width: 390, height: 800}); await tab('money'); await p.selectOption('#period', 'all'); await p.emulateMedia({colorScheme: 'light'}); await shot('money-390');
  assert.equal(await p.evaluate(() => window.harm), undefined);
  assert.deepEqual([faults, outside], [[], []]);
  await b.close(); console.log('page fine');
})().catch(e => { console.error(e); process.exit(1); });
'''


class InBrowser(t.Base):
    def test_page(self):
        modules = subprocess.run(['npm', 'root', '-g'], capture_output=True, text=True).stdout.strip() if shutil.which('npm') else ''
        if not os.path.isdir(modules + '/playwright'):
            self.skipTest('no Playwright here')
        srv = office.web(self.b, 0)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            r = subprocess.run(['node', '-', f'http://127.0.0.1:{srv.server_port}/', srv.invite().as_uri(), str(self.dir), SHOTS], input=SCRIPT, capture_output=True, text=True, timeout=180, env={**os.environ, 'NODE_PATH': modules})
            self.assertIn('page fine', r.stdout, r.stderr)
        finally:
            srv.shutdown(), srv.server_close()
        self.assertEqual(self.b.examine(self.b.db), '')
        self.assertEqual(self.sums()['in'], 128250 + 300000)


if __name__ == '__main__':
    unittest.main()
