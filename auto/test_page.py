#!/usr/bin/env python3
"""The page in a real browser against the stand-in servers of test_auto.py. Needs Node with Playwright and Chromium; without them it is skipped.

  python3 auto/test_page.py [folder for pictures]
"""
import json, os, subprocess, sys, threading, time, unittest

sys.dont_write_bytecode = True
import test_auto as t
import auto

SHOTS = sys.argv.pop(1) if len(sys.argv) > 1 and os.path.isdir(sys.argv[1]) else ''
SCRIPT = r'''
const {chromium} = require('playwright'), assert = require('assert');
(async () => {
  const [url, door, shots] = process.argv.slice(2), b = await chromium.launch();
  const c = await b.newContext({viewport: {width: 390, height: 800}}), faults = [], opened = [];
  await c.route(u => !u.href.startsWith(url) && u.protocol !== 'file:', r => { opened.push(r.request().url()); return r.fulfill({body: 'sign-in page'}); });  // nothing real is opened
  const p = await c.newPage();
  p.on('pageerror', e => faults.push(String(e)));
  p.setDefaultTimeout(9000);
  const shot = n => shots ? p.screenshot({path: `${shots}/${n}.png`, fullPage: true}) : 0;
  const row = (flow, state) => p.locator('#runs .row', {has: p.locator('b', {hasText: new RegExp('^' + flow + ' ')})}).filter({hasText: state || ''});
  const button = (r, x) => r.getByRole('button', {name: x});
  const wide = async () => assert((await p.evaluate(() => document.documentElement.scrollWidth)) <= 390, 'wider than the phone');
  const fill = async (app, name, f) => { await p.selectOption('#app', app); await p.fill('#name', name); for (const k in f) await p.fill('#f-' + k, f[k]); await p.click('#form button'); };
  // without the link only the way in is shown; the link works, leaves nothing in the history, and no script can read the cookie
  await p.goto(url);
  assert((await p.textContent('body')).includes('start.bat'));
  await p.goto(door);
  await p.waitForURL(url);
  assert.equal(await p.evaluate(() => document.cookie), '');
  assert.equal((await c.cookies())[0].sameSite, 'Strict');
  await p.goBack();
  assert(!p.url().includes('once'), p.url());
  await p.goto(url);

  // another copy of the folder: everything stands still until the owner says that this is the right one
  await p.locator('#halt', {hasText: 'টুল থেমে আছে'}).waitFor();
  assert.equal((await p.textContent('#live')).includes('পাহারা দিচ্ছে'), false);
  await wide(); await shot('0-moved');
  p.once('dialog', d => d.accept());
  await p.locator('#halt button').click();
  await p.waitForFunction(() => !document.querySelector('#halt').textContent);
  await p.locator('#flows', {hasText: 'এই কাজ নেয় না: old.avi'}).waitFor();

  // asking: everything that will be sent is shown, and no other button
  const ask = row('ask', 'আপনার হ্যাঁ দরকার');
  await ask.waitFor();
  assert((await ask.textContent()).includes('privacy: public'));
  assert.deepEqual(await ask.getByRole('button').allTextContents(), ['হ্যাঁ, করো', 'না']);
  assert.equal(await p.evaluate(() => window.harm), undefined);
  // failed without an id: may be sent afresh; with an id: never, but the thumbnail may be left out
  assert.deepEqual(await row('fb').getByRole('button').allTextContents(), ['আবার চেষ্টা', 'ওখানে নেই, নতুন করে পাঠাও']);
  assert.deepEqual(await row('thumb').getByRole('button').allTextContents(), ['আবার চেষ্টা', 'ভিডিও আছে, থাম্বনেল ছাড়াই এগোও']);
  await wide(); await shot('1-list');

  p.once('dialog', d => d.dismiss());
  await button(row('fb'), 'ওখানে নেই').click();
  await p.waitForTimeout(300);
  assert((await row('fb').textContent()).includes('থেমে গেছে'));
  p.once('dialog', d => d.accept());
  await button(row('fb'), 'ওখানে নেই').click();
  await row('fb', 'আপনার হ্যাঁ দরকার').waitFor();  // the other copy may have sent it
  assert((await row('fb').textContent()).includes('সাবধান'));
  await button(row('fb'), 'হ্যাঁ').click();
  await row('fb', 'হয়ে গেছে').waitFor();
  await button(row('thumb'), 'থাম্বনেল ছাড়াই').click();
  await row('thumb', 'হয়ে গেছে').waitFor();
  await button(ask, 'হ্যাঁ').click();
  await row('ask', 'হয়ে গেছে').waitFor();
  await button(row('no'), 'না').click();
  await row('no', 'আপনি না বলেছেন').waitFor();
  assert.deepEqual(await row('no').getByRole('button').allTextContents(), ['আবার চেষ্টা']);
  await button(row('no'), 'আবার চেষ্টা').click();
  await row('no', 'আপনার হ্যাঁ দরকার').waitFor();
  await button(row('no'), 'না').click();
  await row('no', 'আপনি না বলেছেন').waitFor();

  // connecting
  await fill('telegram', 'bad name', {key: '1:SECRET'});
  assert.equal(await p.locator('#name').evaluate(e => e.checkValidity()), false);
  await fill('telegram', 'bot', {key: '1:SECRET'});
  await p.locator('#accounts .row', {hasText: 'bot'}).waitFor();
  assert.equal(await p.inputValue('#f-key'), '');
  await fill('other-key', 'plainhttp', {address: 'http://x.test', header: 'Authorization', key: 'k'});
  await p.locator('#said', {hasText: 'https'}).waitFor();
  await fill('youtube', 'tube', {client: '{}'});
  await p.locator('#said', {hasText: 'Desktop app'}).waitFor();
  await fill('youtube', 'tube', {client: '{"installed":{"client_id":"c","client_secret":"s"}}'});
  await p.locator('#joined', {hasText: 'tube: সাইন ইন শেষ করুন'}).waitFor();
  await p.waitForTimeout(300);
  assert(opened.some(u => u.startsWith('https://accounts.google.com/')), 'the sign-in page was not opened');
  const q = new URL(opened.find(u => u.startsWith('https://accounts.google.com/'))).searchParams;
  await fetch(q.get('redirect_uri') + '?state=' + q.get('state') + '&code=good');
  await p.locator('#accounts .row', {hasText: 'Channel A'}).waitFor();
  assert(!(await p.content()).includes('SECRET'));
  await wide(); await shot('2-after');
  for (const app of await p.locator('#app option').evaluateAll(o => o.map(x => x.value))) { await p.selectOption('#app', app); await wide(); }
  assert.deepEqual(faults, []);
  await b.close();
  console.log('page fine');
})().catch(e => { console.error(e); process.exit(1); });
'''


class InBrowser(t.Base):
    def test_page(self):
        modules = subprocess.run(['npm', 'root', '-g'], capture_output=True, text=True).stdout.strip() if auto.shutil.which('npm') else ''
        if not modules or not os.path.isdir(modules + '/playwright'):
            self.skipTest('no Playwright here')
        fb = {**t.Facebook.step}
        pic = self.drop / 't.jpg'
        pic.write_bytes(b'pic')
        t.world.fb, t.world.thumb_error = t.LOSE, (403, {'error': {'message': 'not allowed ' + 'x' * 200}})
        self.folder('thumb', self.yt(thumbnail=str(pic)))
        self.folder('fb', fb)
        self.folder('ask', self.yt(account='ytB', channel='UC-B', privacy='public'))
        self.folder('no', self.yt(account='ytB', channel='UC-B', privacy='unlisted'))
        self.film('<img src=x onerror=harm=1> a long name ' + 'ক' * 20)
        self.assertEqual({r['flow']: r['state'] for r in self.go()}, {'ask': 'asking', 'no': 'asking', 'fb': 'failed', 'thumb': 'failed'})
        t.world.fb = None
        (self.drop / 'old.avi').write_bytes(b'x')
        self.e.look()
        self.e.moved = auto.MOVED.format('')
        self.e.beat = time.time()
        srv, stop = auto.web(self.e, port := t.free_port()), threading.Event()
        threading.Thread(target=srv.serve_forever, daemon=True).start()

        def worker():
            while not stop.wait(0.1):
                self.e.work()
        threading.Thread(target=worker, daemon=True).start()
        try:
            r = subprocess.run(['node', '-', f'http://127.0.0.1:{port}/', srv.invite().as_uri(), SHOTS], input=SCRIPT, capture_output=True, text=True, timeout=90, env={**os.environ, 'NODE_PATH': modules})
            self.assertIn('page fine', r.stdout, r.stderr)
        finally:
            stop.set()
            srv.shutdown(), srv.server_close()
        self.assertEqual((len(t.world.videos()), len(t.world.posts), t.world.thumbs), (2, 2, []))


if __name__ == '__main__':
    unittest.main()
