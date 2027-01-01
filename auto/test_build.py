#!/usr/bin/env python3
"""Tests for the builder page (build.py, build.html, catalog.json) against the stand-in servers of test_auto.py. Nothing real is reached.

  python3 auto/test_build.py [folder for pictures]     the browser part needs Node with Playwright and Chromium; without them it is skipped
"""
import copy, http.client, json, os, random, re, shutil, signal, subprocess, sys, threading, time, unittest
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
import test_auto as t
import auto, build

SHOTS = sys.argv.pop(1) if len(sys.argv) > 1 and os.path.isdir(sys.argv[1]) else ''
KEY = 'test-key-' + 'k' * 24
HOOK = 'https://hooks.slack.com/services/T0/B0/verysecretpart'


def serve(engine):
    """A small server with the same checks as auto.web."""
    class Web(BaseHTTPRequestHandler):
        def say(self, code, kind='text/plain', body=b'No'):
            self.send_response(code)
            for k, v in {'Content-Type': kind + '; charset=utf-8', 'Content-Length': str(len(body)), 'X-Frame-Options': 'DENY', 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer'}.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def go(self):
            hosts = {f'127.0.0.1:{self.server.server_port}'}
            if self.headers.get('Host') not in hosts or self.headers.get('Origin') not in (None, *('http://' + h for h in hosts)):
                return self.say(403)
            body = b''
            if self.command == 'POST':
                size = int(self.headers.get('Content-Length') or 0)
                if self.headers.get('X-Auto-Key') != KEY:
                    return self.say(403)
                if self.headers.get('Content-Type') != 'application/json' or size > build.LARGEST:
                    return self.say(400)
                body = self.rfile.read(size)
            self.say(*(build.handle(auto, engine, self.command, self.path, body, KEY) or (200, 'text/html', b'<p>first page')))
        do_GET = do_POST = go

        def log_message(self, *a):
            pass
    srv = ThreadingHTTPServer(('127.0.0.1', 0), Web)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


class Base(t.Base):
    def setUp(self):
        super().setUp()
        self.home = self.dir
        for p in (mock.patch.dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home), AUTO_FOLDERS=''), mock.patch.object(auto.meta, 'probe', lambda path: None)):
            p.start(), self.addCleanup(p.stop)
        t.world.owners['ig-secret'] = ('17841', 'my.insta')
        self.account('ig', kind='instagram', instagram='17841', token='ig-secret', title='@my.insta')
        self.account('ytA', kind='youtube', client_id='c', client_secret='client-secret-1', refresh_token='rt-A', base=None, channel='UC-A', title='আমার চ্যানেল')
        self.account('bot', kind='app', base='https://api.telegram.org/bot123:TELEGRAMSECRET/', headers={})
        self.account('shop', kind='app', base='https://a.myshopify.com/admin/api/', headers={'X-Shopify-Access-Token': 'SHOPSECRET99'})
        self.account('notes', kind='app', base='https://api.notion.com/v1/', headers={'Authorization': 'Bearer NOTIONSECRET'})

    def ask(self, job, **d):
        code, _, body = build.handle(auto, self.e, 'POST', '/build/' + job, json.dumps(d).encode(), KEY)
        self.code = code
        return json.loads(body) if code in (200, 409) else {'fault': body.decode()}

    def good(self, job, **d):
        r = self.ask(job, **d)
        self.assertNotIn('fault', r)
        return r

    def bad(self, job, word='', **d):
        before = self.snapshot()
        r = self.ask(job, **d)
        self.assertIn(word, r.get('fault', 'NO FAULT'), r)
        self.assertEqual(before, self.snapshot())
        return r

    def snapshot(self):
        """Every file, except the engine's own list."""
        return {str(p.relative_to(self.dir)): p.read_bytes() for p in self.dir.rglob('*') if p.is_file() and not p.name.startswith('auto.db')}

    def start(self, kind='folder', **v):
        base = {'folder': {'folder': str(self.drop), 'files': '*.mp4', 'details': False}, 'daily': {'time': '07:00', 'days': build.DAYS}, 'every': {'minutes': 60}, 'button': {}}.get(kind, {})
        return {'kind': kind, 'values': {**base, **v}}

    def step(self, kind, uid=None, together=False, ask=None, go_on=False, **v):
        name = [{'chip': 'name'}]
        base = {'youtube_upload': {'account': 'ytA', 'title': name, 'kids': False, 'ai': False, 'privacy': 'private'}, 'facebook_video': {'account': 'fb', 'title': name, 'description': name, 'published': True},
                'instagram_reel': {'account': 'ig', 'caption': name, 'ai': True}, 'telegram_text': {'account': 'bot', 'chat': '123', 'text': ['hello']}, 'message': {'url': HOOK, 'text': ['hello']},
                'move': {'to': {'beside': 'done'}}, 'voice': {}}.get(kind, {})
        self.n = getattr(self, 'n', 0) + 1
        e = next((e for e in build.CATALOG['steps'] if e['id'] == kind), {})
        return {'kind': kind, 'uid': uid or f'n{self.n}', 'values': {**base, **v}, 'ask': e.get('ask') if ask is None else ask, 'go_on': go_on, 'together': together}

    def draft(self, *steps, start=None, title='আমার কাজ', **more):
        return {'title': title, 'token': os.urandom(12).hex(), 'start': start or self.start(), 'steps': list(steps), **more}

    def three(self, **yt):
        return self.draft(self.step('youtube_upload', together=True, **yt), self.step('facebook_video', together=True), self.step('instagram_reel', together=True))

    def saved(self, *steps, **kw):
        r = self.good('save', draft=self.draft(*steps, **kw))
        return r['id'], self.file(r['id'])

    def file(self, ident):
        return json.loads((self.flows / f'{ident}.json').read_text('utf-8'))

    def hand(self, flow, name='hand'):
        (self.flows / f'{name}.json').write_text(json.dumps(flow, ensure_ascii=False), 'utf-8')
        return name

    def on(self, ident, **pick):
        rev = self.good('open', id=ident)['rev']
        p = self.good('plan', id=ident, rev=rev)
        return self.good('on', id=ident, rev=rev, mark=p['mark'], **pick)

    def video(self, name='one', data=t.FILM):
        (self.drop / f'{name}.mp4').write_bytes(data)


class Catalog(Base):
    def test_every_ready_entry_fits_the_engine(self):
        for e in build.CATALOG['steps']:
            self.assertTrue(e['title'] and isinstance(e['ready'], bool))
            if not e['ready']:
                self.assertIn(e['id'], ('filter', 'format', 'wait', 'table'))
                continue
            if e['template']['do'] not in auto.JOINED:  # those look at the values too; they are saved in full below
                self.assertEqual(auto.step_faults({k: 1 if k != 'do' else v for k, v in e['template'].items()}), [], e['id'])
            used = set(re.findall(r'\$(\w+)(?![\w.])', json.dumps(e['template'])))
            self.assertEqual(used - {'account'}, {f['id'] for f in e['fields']} - {'account'}, e['id'])
            self.assertLessEqual(set(e['absent']), set(e['template']) )
            self.assertEqual(set(e['results']) - set(e['sample']), set())
        for s in build.CATALOG['starts']:
            ctx = s['sample']
            for mark in (*s['chips'], *s.get('details', ())):
                self.assertIsNotNone(auto.fill('{' + mark + '}', ctx))

    def test_not_ready_is_neither_offered_nor_taken(self):
        for e in build.CATALOG['steps']:
            if e['id'] in ('filter', 'format', 'wait', 'table'):
                x = mock.patch.dict(e, ready=False)
                x.start(), self.addCleanup(x.stop)
        d = self.good('list')
        self.assertFalse({'filter', 'format', 'wait', 'table', 'program'} & {s['id'] for s in d['steps']})
        self.assertNotIn('কিছুক্ষণ অপেক্ষা', json.dumps(d, ensure_ascii=False))
        for kind in ('filter', 'wait', 'program', 'each', 'nothing', None, 5, ['move']):
            self.bad('save', draft=self.draft({**self.step('move'), 'kind': kind}))

    def test_every_step_and_start_can_be_saved_and_opened_again(self):
        code = {'chat': '123', 'to': '#kaj', 'sheet': 'a' * 44, 'base': 'a' * 32, 'table': 'tbl12345678', 'owner': 'me', 'repo': 'my.repo', 'url': HOOK}
        for name, base in (('slack', 'https://slack.com/api/'), ('sheets', 'https://sheets.googleapis.com/v4/'), ('air', 'https://api.airtable.com/v0/'), ('git', 'https://api.github.com/'), ('wp', 'https://x.example.com/wp-json/wp/v2/')):
            self.account(name, kind='app', base=base, headers={})
        people = {a: x['name'] for x in self.good('list')['accounts'] for a in x['apps']}

        def values(e):
            out = {}
            for f in e['fields']:
                out[f['id']] = (people[f['apps'][0]] if f['type'] == 'account' else ['a ', {'chip': 'today'}] if f['type'] in ('text', 'long') else copy.deepcopy(f['default']) if 'default' in f
                                else str(self.drop) if f['type'] == 'folder' else True if f['type'] == 'choice' else code.get(f['id']))
            if 'airtable' in e['id']:
                out['base'] = 'app12345678'
            if e['id'] == 'message_discord':
                out['url'] = 'https://discord.com/api/webhooks/1/abc'
            return out
        for e in build.CATALOG['steps']:
            if e['ready']:
                start = self.start(files='*.txt' if e.get('needs') == 'text' else '*.mp4')
                ident, f = self.saved({**self.step(e['id']), 'values': values(e)}, start=start)
                self.assertEqual(f['steps'][0]['do'], e['template']['do'])
                d = self.good('open', id=ident)['draft']
                self.assertEqual(d['steps'][0].get('kind'), e['id'])
                self.assertEqual(self.good('save', draft=d)['rev'], d['rev'])
                self.assertEqual(len(self.good('test', draft=d)['steps']), 1)
        for s in build.CATALOG['starts']:
            ident, f = self.saved(self.step('message'), start={'kind': s['id'], 'values': values(s)})
            self.assertEqual(auto.flow_faults(f), [])
            self.assertEqual(self.good('open', id=ident)['draft']['start'].get('kind'), s['id'])


class Joined(Base):
    """The four steps of logic.py, made on the page and carried out by the engine, each with an upload after it."""
    def run_it(self, *steps, minutes=0):
        ident, _ = self.saved(*steps, self.step('youtube_upload', ask=False))
        self.on(ident)
        self.video()
        self.look(), self.work()
        return [r['state'] for r in self.runs()], len(t.world.videos())

    def test_filter(self):
        self.assertEqual(self.run_it(self.step('filter', value=[{'chip': 'name'}], **{'is': 'contains', 'with': ['ONE']})), (['done'], 1))

    def test_filter_ends_it(self):
        self.assertEqual(self.run_it(self.step('filter', value=[{'chip': 'name'}], **{'is': 'equals', 'with': ['two']})), (['stopped'], 0))

    def test_format_table_and_wait(self):
        s = self.step('format_short', uid='s1', value=['অনেক লম্বা একটা শিরোনাম'], length=12)
        b = self.step('table', uid='s2', notebook='আমার খাতা', title=[{'chip': 'text', 'step': 's1'}], note=[])
        self.assertEqual(self.run_it(s, b), (['done'], 1))
        text = self.e.csv('আমার খাতা').decode('utf-8-sig')
        self.assertIn('অনেক', text)
        self.assertEqual(len(text.strip().splitlines()), 2)

    def test_wait(self):
        self.assertEqual(self.run_it(self.step('wait', count='2', unit='hours')), (['ready'], 0))
        now = [time.time()]
        with mock.patch.object(auto.time, 'time', lambda: now[0]):
            for _ in range(3):
                now[0] += 3600
                self.e.work(), self.e.work(), self.e.work()
        self.work()
        self.assertEqual(len(t.world.videos()), 1, self.runs()[0]['note'])

    def test_remove_and_copy(self):
        ident, f = self.saved(self.step('message'))
        rev = self.good('open', id=ident)['rev']
        new = self.good('copy', id=ident, rev=rev, token='c' * 20)['id']
        self.assertEqual(self.good('copy', id=ident, rev=rev, token='c' * 20)['id'], new)
        g = self.file(new)
        self.assertEqual((g['steps'], g['on'], g['title']), (f['steps'], False, 'আমার কাজ (কপি)'))
        self.bad('remove', id=ident, rev='x')
        self.bad('remove', id='../x', rev=rev)
        self.bad('copy', id=ident, rev=rev, token='../../x')
        self.good('remove', id=ident, rev=rev)
        self.assertEqual({x['id'] for x in self.good('list')['flows']}, {new})
        kept, = (self.data / 'removed-flows').glob('*.json')
        self.assertEqual(json.loads(kept.read_text('utf-8')), f)
        if os.name != 'nt':
            self.assertEqual(kept.stat().st_mode & 0o77, 0)
        self.on(new)
        self.bad('remove', 'আগে বন্ধ', id=new, rev=self.good('open', id=new)['rev'])

    def test_another_disk(self):
        d = Path(t.ROOT) / 'disk-d'
        for x in ('films', 'System Volume Information', '$RECYCLE.BIN'):
            (d / x).mkdir(parents=True, exist_ok=True)
        with mock.patch.object(build, 'disks', lambda: [str(d)]):
            self.bad('folders', path=str(d))
            self.assertEqual(self.good('folders')['disks'], [str(d)])
            for bad in ('/', str(d / 'films'), None, 5, ['x'], '/etc'):
                self.bad('allow', disk=bad)
            self.good('allow', disk=str(d))
            self.assertEqual([x['name'] for x in self.good('folders', path=str(d))['inside']], ['films'])
            self.assertEqual(self.good('folders')['others'], [str(d)])
            self.saved(self.step('message'), start=self.start(folder=str(d / 'films')))
            self.bad('save', draft=self.draft(self.step('message'), start=self.start(folder=str(d / '$RECYCLE.BIN'))))
        with mock.patch.dict(os.environ, SystemDrive='C:'), mock.patch.object(build.Path, 'is_dir', lambda p: True), mock.patch.object(build.Path, 'is_symlink', lambda p: False):
            w = build.disks(windows=True)
        self.assertTrue('D:\\' in w and not [x for x in w if x.startswith('C')], w)


class Saving(Base):
    def test_three_places_through_the_engine(self):
        r = self.good('save', draft=self.three())
        f = self.file(r['id'])
        self.assertIs(f['on'], False)
        self.assertEqual([x['do'] for x in f['steps'][0]['steps']], ['youtube_upload', 'facebook_video', 'instagram_reel'])
        self.assertEqual(f['steps'][0]['steps'][0]['privacy'], 'private')
        self.assertEqual(f['steps'][0]['steps'][0]['channel'], 'UC-A')
        self.video('old film')
        self.go()
        self.assertEqual(self.runs(), [])                     # switched off
        self.on(r['id'])
        self.go()
        self.assertEqual([x['state'] for x in self.runs()], ['stopped'])  # the old one is left alone
        self.video('new film', t.FILM + b'2')
        q = [x for x in self.go() if x['state'] == 'asking']
        self.assertEqual(len(q), 1)
        self.assertEqual((t.world.videos(), t.world.posts, t.world.media), ([], [], []))
        self.assertTrue(self.e.answer(q[0]['id'], 'yes', q[0]['note']))
        self.work()
        self.assertEqual(len(t.world.videos()), 1)
        self.assertEqual(t.world.videos()[0]['meta']['snippet']['title'], 'new film')
        self.assertEqual(t.world.videos()[0]['meta']['status']['privacyStatus'], 'private')
        self.assertEqual(len(t.world.posts), 1)

    def test_move_after_upload_through_the_engine(self):
        ident, f = self.saved(self.step('youtube_upload', ask=False), self.step('move'))
        self.on(ident)
        self.video('ভিডিও এক')
        self.assertEqual([r['state'] for r in self.go()], ['done'])
        self.assertTrue((self.drop / 'done' / 'ভিডিও এক.mp4').is_file())
        self.bad('save', 'সরিয়ে ফেলার পরে', draft=self.draft(self.step('move'), self.step('youtube_upload')))
        self.bad('save', 'টিকটা তুলে দিন', draft=self.draft(self.step('youtube_upload', go_on=True), self.step('move')))

    def test_saved_off_and_checked_by_the_engine(self):
        ident, f = self.saved(self.step('message'))
        self.on(ident)
        self.assertTrue(self.file(ident)['on'])
        d = self.good('open', id=ident)['draft']
        self.good('save', draft={**d, 'title': 'অন্য নাম', 'on': True})
        self.assertFalse(self.file(ident)['on'])
        self.assertEqual(self.file(ident)['title'], 'অন্য নাম')
        with mock.patch.object(auto, 'flow_faults', lambda f: ['something new']):
            self.bad('save', 'something new', draft=self.draft(self.step('message')))

    def test_two_tabs(self):
        ident, _ = self.saved(self.step('message'))
        a, b = self.good('open', id=ident)['draft'], self.good('open', id=ident)['draft']
        self.good('save', draft={**a, 'title': 'first'})
        self.bad('save', 'বদলে গেছে', draft={**b, 'title': 'second'})
        self.assertEqual(self.code, 409)
        for job in ('plan', 'on', 'undo', 'go'):
            self.bad(job, 'বদলে গেছে', id=ident, rev=b['rev'])
        # a step that the other tab took away
        ident, _ = self.saved(self.step('message'), self.step('telegram_text'))
        a, b = self.good('open', id=ident)['draft'], self.good('open', id=ident)['draft']
        self.good('save', draft={**a, 'steps': a['steps'][:1]})
        self.bad('save', 'বদলে গেছে', draft=b)

    def test_the_same_save_twice_is_one_flow(self):
        d = self.draft(self.step('message'))
        a, b = self.good('save', draft=d), self.good('save', draft=d)
        self.assertEqual(a, b)
        self.assertEqual(len(list(self.flows.iterdir())), 1)
        self.bad('save', 'একবার সেভ', draft={**d, 'title': 'x'})
        got, d = [], self.draft(self.step('message'))
        ts = [threading.Thread(target=lambda: got.append(build.handle(auto, self.e, 'POST', '/build/save', json.dumps({'draft': d}).encode(), KEY)[2])) for _ in range(8)]
        [x.start() for x in ts], [x.join() for x in ts]
        self.assertEqual(len(set(got)), 1)
        self.assertEqual(len(list(self.flows.iterdir())), 2)

    def test_versions_and_undo(self):
        ident, first = self.saved(self.step('message'), title='এক')
        for title in ('দুই', 'তিন'):
            self.good('save', draft={**self.good('open', id=ident)['draft'], 'title': title})
        self.on(ident)
        o = self.good('open', id=ident)
        self.assertEqual(len(o['versions']), 2)
        self.good('undo', id=ident, rev=o['rev'], version=o['versions'][0]['id'])
        self.assertEqual((self.file(ident)['title'], self.file(ident)['on']), ('দুই', False))
        o = self.good('open', id=ident)
        self.good('undo', id=ident, rev=o['rev'], version=o['versions'][-1]['id'])
        self.assertEqual(self.file(ident), first)
        o = self.good('open', id=ident)
        self.assertEqual(len(o['versions']), 4)
        for v in ('../000001', '999999', None, 1, '000001/../000002'):
            self.bad('undo', 'আর নেই', id=ident, rev=o['rev'], version=v)
        if os.name != 'nt':
            for p in (self.data / 'flow-versions').rglob('*'):
                self.assertEqual(p.stat().st_mode & 0o077, 0)

    def test_names(self):
        for title in ('con', 'a/b\\c:*?"<>|', '..', 'ভিডিও 🙂', 'x' * 300, 'nul.json', ' .', '<script>alert(1)</script>'):
            ident, f = self.saved(self.step('message'), title=title)
            self.assertRegex(ident, r'^kaj-[0-9a-f]{12}$')
            self.assertEqual(f['title'], title.strip()[:80])
        for title in ('', '  ', None, 5, ['x'], '\ud83d', '\u202e'):
            self.bad('save', 'নাম', draft=self.draft(self.step('message'), title=title))
        self.assertEqual(self.saved(self.step('message'), title='a\n\u202eb')[1]['title'], 'a b')

    def test_a_fault_at_any_point_leaves_old_or_new(self):
        ident, _ = self.saved(self.step('message'))
        path = self.flows / f'{ident}.json'
        for what in ('replace', 'fsync', 'open'):
            for at in range(8):
                d, old, n = self.good('open', id=ident)['draft'], path.read_bytes(), [0]
                real = getattr(os, what)

                def cut(*a, **k):
                    n[0] += 1
                    if n[0] == at + 1:
                        raise OSError(28, 'No space left on device')
                    return real(*a, **k)
                with mock.patch.object(os, what, cut):
                    r = self.ask('save', draft={**d, 'title': f'{what} {at}'})
                now = path.read_bytes()
                self.assertTrue(now == old or json.loads(now)['title'] == f'{what} {at}')
                self.assertEqual('fault' in r, n[0] > at)
                self.assertEqual([p.name for p in self.flows.iterdir()], [path.name])

    @unittest.skipIf(os.name == 'nt', 'SIGKILL')
    def test_killed_while_saving(self):
        ident, _ = self.saved(self.step('message'))
        path, rnd = self.flows / f'{ident}.json', random.Random(5)
        code = '''
import sys, json, itertools
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
import auto, build
print("go", flush=True)
for i in itertools.count():
    r = json.loads(build.handle(auto, 1, "POST", "/build/open", json.dumps({"id": sys.argv[2]}).encode(), "k")[2])
    r["draft"]["title"] = str(i) * 30
    build.handle(auto, 1, "POST", "/build/save", json.dumps({"draft": r["draft"]}).encode(), "k")
'''
        for _ in range(12):
            p = subprocess.Popen([sys.executable, '-c', code, str(build.HERE), ident], stdout=subprocess.PIPE, env={**os.environ, 'AUTO_DATA': str(self.data), 'AUTO_FLOWS': str(self.flows)})
            p.stdout.readline()
            time.sleep(rnd.random() / 8)
            p.send_signal(signal.SIGKILL), p.wait(), p.stdout.close()
            self.assertEqual(auto.flow_faults(json.loads(path.read_bytes())), [])
            self.assertEqual(list(auto.load_flows()), [ident])
            for v in build.versions(auto, ident):
                json.loads(v.read_bytes())
        self.assertGreater(len(build.versions(auto, ident)), 3)
        self.good('save', draft={**self.good('open', id=ident)['draft'], 'title': 'after'})
        self.assertEqual([p.name for p in self.flows.iterdir()], [path.name])


class ByHand(Base):
    program = {'do': 'program', 'name': 'p', 'args': ['ffmpeg', '-i', '{1.text}', 'KEEPSECRET'], 'minutes': 5}

    def test_program_can_neither_be_made_nor_changed(self):
        flow = {'on': True, 'when': {'folder': str(self.drop), 'needs_details': False}, 'steps': [{'do': 'message', 'url': HOOK, 'json': {'text': 'a'}}, self.program, {'do': 'message', 'url': HOOK, 'json': {'text': '{p.text}'}}, {'do': 'message', 'url': HOOK, 'json': {'text': 'end'}}]}
        d = self.good('open', id=self.hand(flow))['draft']
        self.assertNotIn('KEEPSECRET', json.dumps(d))
        self.assertEqual([bool(s.get('kept')) for s in d['steps']], [False, True, True, False])
        self.assertEqual([s['locked'] for s in d['steps']], [True, True, False, False])
        kept = d['steps'][1]
        new = self.step('message')
        for steps in ([new, *d['steps']], d['steps'][1:], [d['steps'][0], *d['steps'][2:]], [d['steps'][1], d['steps'][0], *d['steps'][2:]], [{**d['steps'][0], 'values': {**d['steps'][0]['values'], 'text': ['evil']}}, *d['steps'][1:]],
                      [d['steps'][0], {**kept, 'kept': False, 'kind': 'program', 'values': {'args': ['x']}}, *d['steps'][2:]], [*d['steps'], {**kept, 'uid': 'x', 'from': None}], [*d['steps'], {'kept': True, 'uid': 'x', 'do': 'program', 'args': ['x']}], [*d['steps'], kept]):
            self.bad('save', draft={**d, 'steps': steps})
        self.bad('save', 'প্রোগ্রাম', draft={**d, 'start': self.start('daily')})
        end = {**d['steps'][3], 'values': {**d['steps'][3]['values'], 'text': ['new end']}}
        self.good('save', draft={**d, 'title': 'named', 'steps': [*d['steps'][:3], end]})
        f = self.file('hand')
        self.assertEqual(f['steps'][:3], flow['steps'][:3])
        self.assertEqual(f['steps'][3], {**flow['steps'][3], 'json': {'text': 'new end'}})
        self.assertFalse(f['on'])

    def test_program_inside_each(self):
        flow = {'when': {'button': True}, 'steps': [{'do': 'message', 'url': HOOK, 'json': {'text': 'a'}}, {'do': 'each', 'steps': [self.program, {'do': 'message', 'url': HOOK, 'json': {'text': 'b'}}]}]}
        d = self.good('open', id=self.hand(flow))['draft']
        self.assertTrue(all(s['locked'] for s in d['steps']) and d['steps'][1]['kept'])
        self.bad('save', draft={**d, 'start': self.start('daily')})

    def test_what_is_not_understood_stays_letter_for_letter(self):
        odd = {'do': 'youtube_upload', 'name': 'yt', 'account': 'ytA', 'channel': 'UC-A', 'video': '{file}', 'title': 'x', 'made_for_kids': False, 'realistic_ai': False, 'publish_at': '2030-01-01T07:00:00+05:30'}
        flow = {'on': True, 'my note': {'a': [1]}, 'when': {'folder': str(self.drop), 'files': 'film-*.mkv', 'needs_details': False}, 'steps': [odd, {'do': 'message', 'url': HOOK, 'json': {'text': '{yt.link}', 'more': 1}}]}
        o = self.good('open', id=self.hand(flow))
        d = o['draft']
        self.assertTrue(d['start']['kept'] and all(s['kept'] for s in d['steps']))
        self.assertEqual(d['extra'], ['my note'])
        self.assertNotIn('verysecret', json.dumps(o))
        self.bad('save', draft={**d, 'start': self.start()})
        self.bad('save', 'মোছা যায় না', draft={**d, 'steps': d['steps'][1:]})
        self.bad('save', 'ক্রম', draft={**d, 'steps': d['steps'][::-1]})
        self.good('save', draft={**d, 'title': 'n', 'steps': [*d['steps'], self.step('message')]})
        f = self.file('hand')
        self.assertEqual((f['my note'], f['when'], f['steps'][:2]), (flow['my note'], flow['when'], flow['steps']))

    def test_number_marks_follow_their_step(self):
        flow = {'when': {'folder': str(self.drop), 'needs_details': False}, 'steps': [{'do': 'message', 'url': HOOK, 'json': {'text': 'x'}}, {'do': 'youtube_upload', 'account': 'ytA', 'channel': 'UC-A', 'video': '{file}', 'title': '{name}', 'made_for_kids': False, 'realistic_ai': False},
                                                                                     {'do': 'message', 'url': HOOK, 'json': {'text': 'see {2.link}'}}]}
        d = self.good('open', id=self.hand(flow))['draft']
        self.assertEqual(d['steps'][2]['values']['text'], ['see ', {'chip': 'link', 'step': '1'}])
        self.good('save', draft={**d, 'steps': d['steps'][1:]})
        self.assertEqual(self.file('hand')['steps'][1]['json']['text'], 'see {1.link}')
        d = self.good('open', id='hand')['draft']
        self.bad('save', 'আগে নেই', draft={**d, 'steps': d['steps'][::-1]})

    def test_examples_open_fully_and_come_back_the_same(self):
        for name, old in (('all-three', {'my-page': 'fb', 'PAGE-NUMBER': '99', 'my-insta': 'ig', 'INSTAGRAM-NUMBER': '17841'}), ('1-youtube', {}), ('2-facebook', {'my-page': 'fb', 'PAGE-NUMBER': '99'}), ('3-instagram', {'my-insta': 'ig', 'INSTAGRAM-NUMBER': '17841'})):
            text = (build.HERE / 'flows' / f'{name}.json.example').read_text('utf-8')
            for a, b in {'~/auto-upload': str(self.drop), 'my-channel': 'ytA', 'UCUNPr5iDQXM-JN-wlFpcvtg': 'UC-A', **old}.items():
                text = text.replace(a, b)
            self.hand(json.loads(text), name)
            d = self.good('open', id=name)['draft']
            self.assertFalse([s for s in [d['start'], *d['steps']] if s.get('kept')], name)
            self.good('save', draft=d)
            f = self.file(name)
            was = json.loads(text)  # saved is always switched off
            self.assertEqual({k: f[k] for k in was}, {**was, 'on': False})
            self.assertEqual(set(f) - set(was) - {'title'}, set())

    def test_random_flows_are_never_changed(self):
        rnd = random.Random(7)
        bits = ['{file}', '{name}', '{meta.title}', '{yt.link}', '{1.link}', '{nothing.here}', 'plain', '', 5, None, True, [], ['a'], {'a': 'b'}, '{', '{{name}}', HOOK, str(self.drop), 'ytA', 'UC-A', 'private', 'public', 24, '24', '{folder}/done/{name}.mp4', 'a\r\nb', '\u202e']
        opened = 0
        for i in range(1500):
            steps = []
            for _ in range(rnd.randint(1, 4)):
                do = rnd.choice(list(auto.STEPS))
                base = {'youtube_upload': {'account': 'ytA', 'channel': 'UC-A', 'video': '{file}', 'title': '{name}', 'made_for_kids': True, 'realistic_ai': False}, 'message': {'url': HOOK, 'json': {'text': 'x'}}, 'move': {'file': '{file}', 'to': '{folder}/done/{name}.mp4'}}.get(do, {})
                more = {k: rnd.choice(bits) for k in rnd.sample(list(auto.STEPS[do].fields), rnd.randint(0, 2)) if k in auto.STEPS[do].fields}
                flag = {k: rnd.choice([True, False, 'yes', 1]) for k in ('ask', 'go_on') if rnd.random() < .2}
                steps.append({'do': do, **base, **more, **flag, **({'name': rnd.choice(['yt', 'a.b', 'file', '1', 5])} if rnd.random() < .4 else {})})
            if rnd.random() < .3:
                steps[-1] = {'do': 'each', 'steps': [copy.deepcopy(steps[-1]), copy.deepcopy(steps[0])], **({'note': 1} if rnd.random() < .2 else {})}
            flow = {'on': True, 'when': rnd.choice([{'folder': str(self.drop)}, {'folder': str(self.drop), 'needs_details': False}, {'daily': '07:00'}, {'button': True}, {'every_minutes': 5}, {'button': 'x'}, {'folder': '/etc', 'files': '*'}]), 'steps': steps, 'x': i}
            o = self.good('open', id=self.hand(flow, 'rnd'))
            if not o['draft']:
                continue
            opened += 1
            r = self.ask('save', draft=o['draft'])
            f = self.file('rnd')
            self.assertEqual({k: f[k] for k in ('when', 'steps', 'x')}, {k: flow[k] for k in ('when', 'steps', 'x')}, r)
            self.assertNotIn('verysecret', json.dumps(o))
        self.assertGreater(opened, 100)

    def test_broken_files(self):
        for i, text in enumerate(('{', '[]', '[' * 100000, '{"when": 5, "steps": 5}', '{"when": {"days": 5, "daily": "x"}, "steps": [5]}', '{"when":{"button":true},"steps":[{"do":"each","steps":5}]}', b'\xff\xfe')):
            (self.flows / f'b{i}.json').write_bytes(text if isinstance(text, bytes) else text.encode())
            o = self.good('open', id=f'b{i}')
            self.assertIsNone(o['draft'])
            self.assertTrue(o['faults'])
            self.assertIn('fault', self.ask('save', draft={**self.draft(self.step('message')), 'id': f'b{i}', 'rev': o['rev']}))
        self.assertEqual(len(self.good('list')['flows']), 7)


class Attacks(Base):
    def test_no_secret_reaches_the_page(self):
        secrets = ('verysecretpart', 'TELEGRAMSECRET', 'SHOPSECRET99', 'NOTIONSECRET', 'client-secret-1', 'rt-A', 'fb-secret', 'ig-secret')
        ident, _ = self.saved(self.step('message'), self.step('telegram_text'), title='ok')
        d = self.good('open', id=ident)['draft']
        rev = d['rev']
        leak = self.hand({'when': {'button': True}, 'title': '123:TELEGRAMSECRET', 'steps': [{'do': 'message', 'url': HOOK, 'json': {'text': 'my SHOPSECRET99'}}]}, 'leak')
        seen = [self.ask(j, **a) for j, a in (('list', {}), ('open', {'id': ident}), ('open', {'id': leak}), ('test', {'draft': d}), ('test', {'draft': self.good('open', id=leak)['draft']}), ('plan', {'id': ident, 'rev': rev}), ('save', {'draft': {**d, 'title': 'z'}}), ('folders', {}))]
        for s in secrets:
            self.assertNotIn(s, json.dumps(seen, ensure_ascii=False))
        self.assertIn('hooks.slack.com', json.dumps(seen))
        self.assertEqual(self.file(ident)['steps'][0]['url'], HOOK)   # kept, though the page never had it
        d = self.good('open', id='leak')['draft']
        self.good('save', draft={**d, 'title': 'y'})
        self.assertEqual(self.file('leak')['steps'][0]['json']['text'], 'my SHOPSECRET99')  # and "[hidden]" is never written back
        self.bad('save', 'https', draft=self.draft(self.step('message', url={'kept': True})))

    def test_folders(self):
        outside = Path(t.ROOT) / 'outside'
        outside.mkdir(exist_ok=True)
        for p in (self.home / '.ssh', self.home / 'AppData' / 'x', self.home / 'ok' / 'in'):
            p.mkdir(parents=True)
        (self.home / 'link').symlink_to(outside)
        (self.home / 'flink').symlink_to(self.flows)
        (self.home / 'ok' / 'f.txt').write_text('x')
        wrong = ['', ' ', '/', '/etc', str(outside), str(self.home / 'link'), str(self.home / 'flink'), str(self.home / '.ssh'), str(self.home / 'AppData' / 'x'), str(self.data), str(self.data / 'accounts'), str(self.flows), str(self.flows / 'new'), str(build.HERE), str(build.HERE / 'flows'),
                 str(self.home / 'ok' / '..' / '.ssh'), str(self.home / 'ok' / 'f.txt'), 'relative', '~root', '{folder}', str(self.home) + '/{meta.x}', str(self.home / 'a\0b'), '\\\\server\\share', str(self.home) + '/*', None, 5, ['x'], {'a': 1}, 'x' * 5000, '\ud800']
        for w in wrong:
            self.bad('save', draft=self.draft(self.step('message'), start=self.start(folder=w)))
            self.bad('save', draft=self.draft(self.step('move', to={'folder': w})))
            if w not in ('', None):
                self.bad('folders', path=w)
        for n in ('..', '.', '../x', 'a/b', 'a\\b', '.hidden', 'con', 'NUL', '', '{name}', 'x' * 41, 'a:b', None, 5):
            self.bad('save', draft=self.draft(self.step('move', to={'beside': n})))
        (self.drop / 'done').symlink_to(outside)
        self.bad('save', 'বাইরে', draft=self.draft(self.step('move')))
        self.bad('save', 'ওই ফোল্ডারেই', draft=self.draft(self.step('move', to={'folder': str(self.drop)})))
        self.saved(self.step('move', to={'folder': str(self.home / 'ok')}))
        r = self.good('folders')
        self.assertEqual({x['name'] for x in r['inside']}, {'in', 'ok'})
        self.assertEqual(r['up'], '')
        with mock.patch.dict(os.environ, AUTO_FOLDERS=str(outside)):
            self.saved(self.step('message'), start=self.start(folder=str(outside)))

    def test_typed_braces_and_outside_text(self):
        for text in (['{file}'], ['{meta.title}'], ['a {x} b'], ['{', {'chip': 'name'}, 'x}{today}'], [{'chip': 'file'}], [{'chip': 'item.title'}], [{'chip': 'meta.title'}], [{'chip': 'link', 'step': 'nobody'}], [{'chip': 5}], [5], 'x', {}, ['a\x00b'], ['\ud800'], ['\u202ex'], ['x' * 5000], [], ['  ']):
            self.bad('save', draft=self.draft(self.step('message', text=text)))
        for text in (['{'], ['{ x }'], ['{', {'chip': 'name'}, '}'], ['<script>', {'chip': 'today'}]):
            self.saved(self.step('message', text=text))
        # marks are texts only: never an address, path, account or setting
        item = self.step('message')
        item['uid'] = 'a'
        chip = [{'chip': 'name'}]
        for kind, v in (('message', {'url': 'https://x.com/{name}'}), ('message', {'url': chip}), ('telegram_text', {'chat': '{name}'}), ('telegram_text', {'chat': chip}), ('telegram_text', {'account': '{name}'}), ('youtube_upload', {'privacy': '{meta.privacy}'}),
                        ('youtube_upload', {'kids': '{meta.made_for_kids}'}), ('youtube_upload', {'tags': '{meta.tags}'}), ('youtube_upload', {'tags': ['{name}']}), ('youtube_upload', {'category': '24'}), ('youtube_upload', {'kids': 0}), ('youtube_upload', {'kids': None}), ('youtube_upload', {'ai': 'false'})):
            self.bad('save', draft=self.draft(self.step(kind, **v)))

    def test_marks_are_the_same_as_in_the_engine(self):
        self.assertEqual(build.MARK.pattern, auto.MARK.pattern)
        self.bad('save', draft=self.draft(self.step('message', text=['{নাম}'])))

    def test_joined_to_the_real_page(self):
        srv = auto.web(self.e, port := t.free_port())
        threading.Thread(target=srv.serve_forever, daemon=True).start()

        def call(method, path, **heads):
            c = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
            c.request(method, path, b'{}' if method == 'POST' else None, {k.replace('_', '-'): v for k, v in heads.items()})
            r = c.getresponse()
            return r.status, r.read()
        try:
            ok = {'Cookie': srv.cookie, 'X_Auto_Key': srv.key, 'Content_Type': 'application/json'}
            self.assertEqual(call('POST', '/build/list', **ok)[0], 200)
            for k in ok:
                self.assertIn(call('POST', '/build/list', **{x: v for x, v in ok.items() if x != k})[0], (400, 403))
            self.assertEqual(call('POST', '/build/list', **ok, Origin='https://evil.example')[0], 403)
            self.assertEqual(call('GET', '/build')[0], 403)
            code, page = call('GET', '/build', Cookie=srv.cookie)
            self.assertEqual((code, srv.key.encode() in page), (200, True))
        finally:
            srv.shutdown(), srv.server_close()

    def test_addresses(self):
        for u in ('http://x.com/a', 'https://', 'ftp://x.com', 'https://user:pw@x.com/', 'https://localhost/', 'https://x.com/a b', 'javascript:alert(1)', 'https://x.com:99999/', 'https://[x', 'https://ভালো.com/', 'https://discord.com/api', 'https://x.com\\@evil.com/', 5, None, ['https://x.com']):
            self.bad('save', draft=self.draft(self.step('message', url=u)))
        self.bad('save', draft=self.draft({**self.step('message'), 'kind': 'message_discord'}))

    def test_account_and_channel_come_from_the_computer(self):
        d = self.draft(self.step('youtube_upload', channel='UC-EVIL', video='/etc/passwd', **{'account.channel': 'UC-EVIL'}))
        f = self.file(self.good('save', draft=d)['id'])
        self.assertNotIn('EVIL', json.dumps(f))
        self.assertNotIn('passwd', json.dumps(f))
        for a in ('fb', 'nobody', '../ytA', None, 5, ['ytA']):
            self.bad('save', 'অ্যাকাউন্ট', draft=self.draft(self.step('youtube_upload', account=a)))
        self.bad('save', draft=self.draft(self.step('telegram_text', account='shop')))

    def test_an_account_that_was_taken_away(self):
        ident, f = self.saved(self.step('youtube_upload'))
        (self.data / 'accounts' / 'ytA.json').unlink()
        d = self.good('open', id=ident)['draft']
        self.assertEqual(d['steps'][0]['kind'], 'youtube_upload')
        self.good('save', draft={**d, 'title': 'new'})
        self.assertEqual(self.file(ident)['steps'], f['steps'])
        rev = self.good('open', id=ident)['rev']
        p = self.good('plan', id=ident, rev=rev)
        self.assertTrue(p['stops'])
        self.bad('on', 'জোড়া নেই', id=ident, rev=rev, mark=p['mark'])

    def test_strange_questions(self):
        ident, _ = self.saved(self.step('message'))
        rnd = random.Random(3)
        junk = [None, 5, -1, 1e999, True, '', 'x', '../../etc/passwd', [], [[]], {}, {'a': 1}, '\ud800', 'x' * 9999, ident]
        good = {'id': ident, 'rev': self.good('open', id=ident)['rev'], 'draft': self.draft(self.step('youtube_upload'), self.step('move')), 'path': str(self.drop), 'mark': 'x', 'version': '1', 'token': 't' * 20}

        def spoil(x):
            if rnd.random() < .12:
                return copy.deepcopy(rnd.choice(junk))
            return {k: spoil(v) for k, v in x.items()} if isinstance(x, dict) else [spoil(v) for v in x] if isinstance(x, list) else x
        for _ in range(1500):
            job = rnd.choice(list(build.JOBS))
            code, _, body = build.handle(auto, self.e, 'POST', '/build/' + job, json.dumps(spoil(good) if rnd.random() < .97 else rnd.choice(junk)).encode(), KEY)
            self.assertIn(code, (200, 400, 409))
            self.assertNotIn(b'Traceback', body)
        for f in auto.load_flows().values():
            self.assertEqual((f['faults'], bool(f.get('on'))), ([], False))
        for ident in ('../data/accounts/ytA', '/etc/passwd', 'x/../' + ident, ident + '.json', '', None):
            self.bad('open', 'আর নেই', id=ident)
        for body in (b'', b'[' * 200000, b'\xff', b'{"a":', b'x' * (build.LARGEST + 1)):
            self.assertEqual(build.handle(auto, self.e, 'POST', '/build/save', body, KEY)[0], 400)
        for m, p in (('GET', '/build/list'), ('POST', '/build'), ('POST', '/build/nothing'), ('GET', '/build/../x'), ('DELETE', '/build/save')):
            self.assertEqual(build.handle(auto, self.e, m, p, b'{}', KEY)[0], 404)
        for p in ('/', '/list', '/builder', '/build?x'):
            self.assertIsNone(build.handle(auto, self.e, 'GET', p, b'', KEY))
        self.assertIn('fault', json.loads(build.handle(auto, None, 'POST', '/build/list', b'{}', KEY)[2]))

    def test_a_flow_that_is_a_link_is_left_alone(self):
        other = self.dir / 'else.json'
        other.write_text(json.dumps({'when': {'button': True}, 'steps': [{'do': 'message', 'url': HOOK, 'json': {'text': 'a'}}]}))
        (self.flows / 'l.json').symlink_to(other)
        for job in ('open', 'off'):
            self.bad(job, 'আর নেই', id='l')

    def test_other_websites_and_no_key(self):
        srv = serve(self.e)
        host = f'127.0.0.1:{srv.server_port}'

        def call(method, path, **heads):
            c = http.client.HTTPConnection('127.0.0.1', srv.server_port, timeout=5)
            c.request(method, path, b'{}' if method == 'POST' else None, {'Host': host, **{k.replace('_', '-'): v for k, v in heads.items()}})
            r = c.getresponse()
            return r.status, r.read()
        try:
            ok = {'X_Auto_Key': KEY, 'Content_Type': 'application/json'}
            self.assertEqual(call('POST', '/build/list', **ok)[0], 200)
            for heads in ({**ok, 'Origin': 'https://evil.example'}, {**ok, 'Origin': 'null'}, {**ok, 'Host': 'evil.example'}, {'Content_Type': 'application/json'}, {**ok, 'X_Auto_Key': 'x'}):
                self.assertEqual(call('POST', '/build/list', **heads)[0], 403)
            self.assertEqual(call('POST', '/build/list', X_Auto_Key=KEY, Content_Type='text/plain')[0], 400)
            code, page = call('GET', '/build')
            self.assertEqual((code, b'__KEY__' in page, b'__NONCE__' in page, KEY.encode() in page), (200, False, False, True))
            self.assertEqual(call('GET', '/build', Host='evil.example')[0], 403)
            self.assertNotEqual(page, call('GET', '/build')[1])  # a new nonce each time
        finally:
            srv.shutdown(), srv.server_close()

    def test_the_page_builds_no_html_from_text(self):
        page = build.PAGE.read_text('utf-8')
        for word in ('innerHTML', 'outerHTML', 'insertAdjacentHTML', 'document.write', 'eval(', 'new Function', 'style=', 'http://', 'https://'):
            self.assertNotIn(word, page.replace('https:// দিয়ে', ''))


class TestButton(Base):
    def test_it_sends_nothing_and_writes_nothing(self):
        self.video()
        ident, _ = self.saved(self.step('message'))
        before, log, runs = self.snapshot(), len(t.world.log), self.runs()
        with mock.patch.object(auto.places, 'call', side_effect=AssertionError('sent')), mock.patch.object(build, 'write', side_effect=AssertionError('written')):
            for d in (self.three(), self.draft(self.step('telegram_text'), start=self.start('daily')), self.good('open', id=ident)['draft'], self.draft(self.step('youtube_upload'), self.step('move'))):
                self.good('test', draft=d)
            o = self.good('open', id=ident)
            self.good('plan', id=ident, rev=o['rev'])
        self.assertEqual((before, log, runs), (self.snapshot(), len(t.world.log), self.runs()))

    def test_it_shows_what_the_engine_would_send(self):
        r = self.good('test', draft=self.three())
        self.assertEqual(r['real'], '')
        y, f, i = r['steps']
        text = json.dumps(r, ensure_ascii=False)
        self.assertEqual([s['faults'] for s in r['steps']], [[], [], []])
        self.assertIn(['চ্যানেল', 'আমার চ্যানেল · UC-A'], y['rows'])
        self.assertIn(['শিরোনাম', 'নমুনা ভিডিও'], y['rows'])
        self.assertEqual((y['public'], f['public'], i['public']), ('', 'সবাই দেখতে পাবে', 'সঙ্গে সঙ্গে সবাই দেখতে পাবে'))
        self.assertTrue(all(s['asks'] for s in r['steps']))
        self.assertNotIn('{', re.sub(r'[{}]\s*"|[{}],?|\[|\]', '', text))
        self.video('<img src=x>')
        r = self.good('test', draft=self.three())
        self.assertEqual(r['real'], '<img src=x>.mp4')
        self.assertIn('শিরোনাম ১০০', r['steps'][0]['faults'][0])
        r = self.good('test', draft=self.draft(self.step('instagram_reel', caption=['see www.x.com subscribe #a #b #c #d #e #f'])))
        self.assertEqual(len(r['steps'][0]['faults']), 3, r['steps'][0]['faults'])

    def test_asking_is_what_the_engine_does(self):
        for s, asks in ((self.step('youtube_upload', ask=False), False), (self.step('youtube_upload'), True), (self.step('youtube_upload', ask=False, privacy='public'), True), (self.step('youtube_upload', ask=False, privacy='unlisted'), True),
                        (self.step('facebook_video', ask=False), True), (self.step('facebook_video', ask=False, published=False), False), (self.step('instagram_reel', ask=False), True), (self.step('telegram_text', ask=False), False), (self.step('move'), False), (self.step('move', ask=True), True)):
            d = self.draft(s)
            self.assertEqual(self.good('test', draft=d)['steps'][0]['asks'], asks, s)
            f = self.file(self.good('save', draft=d)['id'])['steps'][0]
            p = auto.fill({k: v for k, v in f.items() if k not in ('do', 'ask', 'go_on', 'name')}, {'file': 'x', 'name': 'n', 'folder': 'f'})
            self.assertEqual(auto.must_ask(f, p), asks)


class SwitchingOn(Base):
    def test_old_videos(self):
        for choice, left in (('leave', True), ('send', False)):
            self.e.q('DELETE FROM runs')
            self.video('a'), self.video('b', t.FILM + b'b')
            ident, _ = self.saved(self.step('message'))
            rev = self.good('open', id=ident)['rev']
            p = self.good('plan', id=ident, rev=rev)
            self.assertEqual((p['count'], p['files']), (2, ['a.mp4', 'b.mp4']))
            self.video('c', t.FILM + b'c')  # one came in between
            self.bad('on', 'নতুন ফাইল', id=ident, rev=rev, mark=p['mark'], old=choice)
            (self.drop / 'c.mp4').unlink()
            self.good('on', id=ident, rev=rev, mark=p['mark'], old=choice)
            self.look()
            self.assertEqual({r['state'] for r in self.runs()}, {'stopped'} if left else {'ready'})
            self.good('off', id=ident)
            self.video('later', t.FILM + choice.encode())
            self.assertEqual(self.good('plan', id=ident, rev=self.good('open', id=ident)['rev'])['files'], ['later.mp4'])
            (self.drop / 'later.mp4').unlink()

    def test_without_a_choice_nothing_old_goes(self):
        self.video()
        ident, _ = self.saved(self.step('message'))
        self.on(ident)
        self.assertEqual([r['state'] for r in self.go()], ['stopped'])
        self.assertEqual(t.world.log, [])

    def test_time_already_past(self):
        ident, _ = self.saved(self.step('message'), start=self.start('daily', time='00:00'))
        rev = self.good('open', id=ident)['rev']
        p = self.good('plan', id=ident, rev=rev)
        self.assertTrue(p['today'])
        self.good('on', id=ident, rev=rev, mark=p['mark'])
        self.assertEqual([r['state'] for r in self.go()], ['stopped'])
        now = datetime.now().astimezone()
        self.e.look(now.replace(year=now.year + 1))
        self.assertEqual(len(self.runs()), 2)
        ident, _ = self.saved(self.step('message'), start=self.start('daily', time='00:00'))
        self.on(ident, today='today')
        self.assertEqual([r['state'] for r in self.go() if r['flow'] == ident], ['asking'])
        other = [d for d in build.DAYS if d != build.DAYS[now.weekday()]]
        ident, _ = self.saved(self.step('message'), start=self.start('daily', time='00:00', days=other))
        self.assertFalse(self.good('plan', id=ident, rev=self.good('open', id=ident)['rev'])['today'])

    def test_it_says_what_asks_and_what_is_public(self):
        ident, _ = self.saved(self.step('youtube_upload', ask=False), self.step('facebook_video', published=False), self.step('instagram_reel'))
        p = self.good('plan', id=ident, rev=self.good('open', id=ident)['rev'])
        self.assertEqual([(s['asks'], bool(s['public'])) for s in p['steps']], [(False, False), (True, False), (True, True)])

    def test_folder_is_made_and_bad_choices_are_refused(self):
        new = self.home / 'auto-upload'
        ident, _ = self.saved(self.step('message'), start=self.start(folder=str(new)))
        self.assertFalse(new.exists())
        rev = self.good('open', id=ident)['rev']
        p = self.good('plan', id=ident, rev=rev)
        self.assertEqual(p['new_folder'], str(new))
        for more in ({}, {'mark': 'x'}, {'mark': p['mark'], 'old': 'x'}, {'mark': p['mark'], 'today': 5}):
            self.bad('on', id=ident, rev=rev, **more)
        self.assertFalse(self.file(ident)['on'])
        self.good('on', id=ident, rev=rev, mark=p['mark'])
        self.assertTrue(new.is_dir())

    def test_things_that_came_while_it_was_off(self):
        self.account('wp', kind='app', base='https://x.example.com/wp-json/wp/v2/', headers={})
        ident, f = self.saved(self.step('message', text=[{'chip': 'item.link'}]), start={'kind': 'wordpress_new', 'values': {'account': 'wp', 'minutes': 5}})
        items = [{'id': 1, 'link': 'a'}]
        with mock.patch.object(auto.places, 'app_call', lambda *a, **k: {'answer': list(items)}):
            self.assertFalse(self.good('plan', id=ident, rev=self.good('open', id=ident)['rev'])['missed'])
            self.on(ident)
            self.e.app_items(ident, self.file(ident), {})
            self.good('off', id=ident)
            items.append({'id': 2, 'link': 'b'})
            self.assertTrue(self.good('plan', id=ident, rev=self.good('open', id=ident)['rev'])['missed'])
            self.on(ident)
            self.e.app_items(ident, self.file(ident), {})
            self.assertEqual(self.runs(), [])
            items.append({'id': 3, 'link': 'c'})
            self.e.app_items(ident, self.file(ident), {})
            self.assertEqual(len(self.runs()), 1)

    def test_button(self):
        ident, _ = self.saved(self.step('message'), start=self.start('button'))
        rev = self.good('open', id=ident)['rev']
        self.bad('go', 'চালু', id=ident, rev=rev, token='t' * 20)
        rev = self.on(ident)['rev']
        for _ in range(3):
            self.good('go', id=ident, rev=rev, token='t' * 20)
        self.assertEqual(len(self.runs()), 1)
        self.work()
        self.assertEqual(self.run1()['state'], 'asking')
        self.assertEqual(self.good('off', id=ident)['busy'], 1)


SCRIPT = r'''
const {chromium} = require('playwright'), assert = require('assert');
let last; const faults = [];
const light = s => { const [r, g, b] = s.map(v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; }); return .2126 * r + .7152 * g + .0722 * b; };
(async () => {
  const [url, shots, drop] = process.argv.slice(2), b = await chromium.launch();
  const shot = async (p, n) => shots !== '-' ? p.screenshot({path: `${shots}/${n}.png`, fullPage: true}) : 0;
  const look = async (p, where) => {
    const bad = await p.evaluate(() => {
      const out = [], num = s => (s.match(/[\d.]+/g) || []).map(Number), W = document.documentElement.scrollWidth;
      if (W > innerWidth) out.push('wider than the window: ' + W);
      for (const e of document.querySelectorAll('button,input:not([type=radio],[type=checkbox]),select,textarea,label.tick')) { const r = e.getBoundingClientRect(); if (r.width && r.height < 43.5) out.push('too low: ' + r.height + ' ' + e.outerHTML.slice(0, 80)); }
      for (const e of document.querySelectorAll('input,select,textarea')) if (!e.labels.length && !e.getAttribute('aria-label')) out.push('no label: ' + e.outerHTML.slice(0, 80));
      const ids = [...document.querySelectorAll('[id]')].map(e => e.id); if (new Set(ids).size !== ids.length) out.push('an id twice');
      const pairs = [];
      for (const e of document.querySelectorAll('body *')) { if (!e.getClientRects().length || ![...e.childNodes].some(n => n.nodeType === 3 && n.data.trim()) || e.closest('button:disabled.main')) continue;
        let q = e, bg; while (q) { bg = num(getComputedStyle(q).backgroundColor); if (bg.length === 3 || bg[3] > 0) break; q = q.parentElement; }
        let o = 1; for (let x = e; x; x = x.parentElement) o *= +getComputedStyle(x).opacity;
        pairs.push([num(getComputedStyle(e).color).slice(0, 3), bg.slice(0, 3), o, e.textContent.slice(0, 40)]); }
      return {out, pairs};
    });
    for (const [c, g, o, t] of bad.pairs) { if (o < 1) continue; const [x, y] = [light(c), light(g)].sort((a, b) => b - a); if ((x + .05) / (y + .05) < 4.5) bad.out.push('contrast ' + ((x + .05) / (y + .05)).toFixed(2) + ' ' + t); }
    assert.deepEqual(bad.out, [], where);
    const text = await p.evaluate(() => document.body.innerText + [...document.querySelectorAll('input,textarea')].map(e => e.value).join());
    assert(!/[{}]|"do"|undefined|null|NaN|\[object/.test(text), where + ': ' + (/.{30}([{}]|"do"|undefined|null|NaN|\[object).{30}/s.exec(text) || [])[0]);
  };
  const open = async (size, scheme) => { const c = await b.newContext({viewport: size, colorScheme: scheme}), p = last = await c.newPage(); p.setDefaultTimeout(8000); p.on('pageerror', e => faults.push(String(e))); p.on('console', m => { if (m.type() === 'error' && !/favicon|409/.test(m.text())) faults.push(m.text()); });
    p.on('request', r => { if (!r.url().startsWith(url)) faults.push('outside: ' + r.url()); }); await p.goto(url + '/build'); await p.getByText('একটা ভিডিও তিন জায়গায়').waitFor(); return p; };
  const press = (p, n) => p.getByRole('button', {name: n, exact: true}).click();
  const part = (p, n) => p.getByRole('region', {name: n});

  // a beginner, on a phone: the three-places job
  const p = await open({width: 390, height: 844}, 'light');
  await look(p, 'home'); await shot(p, 'm0-home');
  await p.getByRole('button', {name: /একটা ভিডিও তিন জায়গায়/}).click();
  await p.getByRole('heading', {name: 'কখন শুরু হবে?'}).waitFor();
  await p.getByLabel('কাজটার নাম').fill('আমার তিন জায়গার ভিডিও');
  await press(p, 'অন্য ফোল্ডার বাছুন'); await press(p, 'in'); await p.getByText('আর ফোল্ডার নেই').waitFor(); await look(p, 'picker'); await press(p, 'এই ফোল্ডারটাই নিন');
  await p.getByText(drop, {exact: true}).waitFor();
  await look(p, 'one'); await shot(p, 'm1-when'); await press(p, 'পরের ধাপ');
  await p.getByText('শেষের ৩টা একসঙ্গে পাঠান').waitFor(); assert(await p.locator('#together').isChecked());
  await look(p, 'two'); await shot(p, 'm2-steps'); await press(p, 'পরের ধাপ');
  const yt = part(p, 'YouTube-এ ভিডিও দাও'), fb = part(p, 'Facebook পেজে ভিডিও দাও'), ig = part(p, 'Instagram-এ রিল দাও');
  assert.equal(await yt.getByLabel('শিরোনাম', {exact: true}).inputValue(), '⟦ভিডিওর নাম⟧');
  await yt.getByLabel('শিরোনাম', {exact: true}).press('End'); await p.keyboard.press('Backspace'); assert.equal(await yt.getByLabel('শিরোনাম', {exact: true}).inputValue(), '');
  await yt.getByLabel('শিরোনাম', {exact: true}).fill('গল্প: '); await yt.getByRole('button', {name: '+ ভিডিওর নাম'}).first().click();
  assert.equal(await yt.getByLabel('শিরোনাম', {exact: true}).inputValue(), 'গল্প: ⟦ভিডিওর নাম⟧');
  await yt.getByLabel('কোন চ্যানেল').selectOption('ytA');
  await fb.getByLabel('সবাই').check();
  await ig.getByRole('group', {name: 'AI দিয়ে'}).getByLabel('হ্যাঁ').check();
  await look(p, 'three'); await shot(p, 'm3-fields'); await press(p, 'পরীক্ষা করুন');
  // one answer was forgotten: it is led there
  await p.locator('main .note.bad').getByText(/বাচ্চাদের/).waitFor(); await look(p, 'forgotten'); await press(p, 'ঠিক করতে যান');
  await p.locator('#wrong').waitFor(); assert(await p.evaluate(() => document.activeElement.type === 'radio'));
  await yt.getByRole('group', {name: /বাচ্চাদের/}).getByLabel('না').check(); await yt.getByRole('group', {name: /সত্যি বলে/}).getByLabel('না').check();
  await press(p, 'পরীক্ষা করুন'); await p.locator('.result').nth(2).waitFor();
  const text = await p.locator('main').innerText();
  for (const x of ['গল্প: old <img src=x onerror=harm=1>', 'সবাই দেখতে পাবে', 'শুধু আমি', 'আমার চ্যানেল · UC-A', 'এখন কিছুই পাঠানো বা লেখা হয়নি']) assert(text.includes(x), x);
  await look(p, 'four'); await shot(p, 'm4-test'); await press(p, 'সেভ করুন');
  await p.getByText('ফোল্ডারে এখনই ১টা ফাইল আছে').waitFor(); assert(await p.getByLabel('এগুলো থাক').isChecked());
  await look(p, 'five'); await shot(p, 'm5-on'); await press(p, 'চালু করুন');
  await p.getByText('কাজটা চালু হয়েছে').waitFor(); await look(p, 'home again'); await shot(p, 'm6-home');
  assert.equal(await p.evaluate(() => window.harm), undefined);

  // two tabs on a laptop, in the dark
  const q = await open({width: 1280, height: 800}, 'dark'), q2 = await open({width: 1280, height: 800}, 'light');
  for (const x of [q, q2]) { await x.getByRole('button', {name: /^খুলুন: আমার তিন/}).click(); await x.getByLabel('কাজটার নাম').waitFor(); }
  await q.getByText('কাজটা এখন চালু আছে').waitFor();
  await look(q, 'laptop one'); await q.getByLabel('কাজটার নাম').fill('নতুন নাম'); await press(q, 'পরের ধাপ'); await look(q, 'laptop two'); await shot(q, 'l2-steps-dark'); await press(q, 'পরের ধাপ'); await look(q, 'laptop three'); await shot(q, 'l3-fields-dark'); await press(q, 'পরীক্ষা করুন'); await q.locator('#save').waitFor(); await look(q, 'laptop four'); await shot(q, 'l4-test-dark'); await press(q, 'সেভ করুন'); await q.getByText('সেভ হয়েছে').waitFor(); await look(q, 'laptop five');
  await q2.getByLabel('কাজটার নাম').fill('পুরোনো ট্যাব'); await press(q2, 'পরের ধাপ'); await shot(q2, 'l2-steps'); await press(q2, 'পরের ধাপ'); await press(q2, 'পরীক্ষা করুন'); await press(q2, 'সেভ করুন'); await q2.getByText('বদলে গেছে').waitFor(); await look(q2, 'changed');

  // undo, by keyboard only; then an empty start with reorder and a chip from an earlier step
  q2.on('dialog', d => d.accept()); await press(q2, 'এখনকার লেখাটা খুলুন'); await q2.getByText('আগের লেখা ফিরিয়ে আনুন').focus(); await q2.keyboard.press('Enter'); await q2.keyboard.press('Tab'); await q2.keyboard.press('Enter');
  await q2.getByText('আগের লেখা ফিরে এসেছে').waitFor(); assert.equal(await q2.getByLabel('কাজটার নাম').inputValue(), 'আমার তিন জায়গার ভিডিও');
  const r = await open({width: 390, height: 844}, 'dark');
  await r.getByRole('button', {name: /খালি থেকে/}).click(); await r.getByLabel('কাজটার নাম').fill('খালি থেকে'); await press(r, 'পরের ধাপ'); await r.getByText('আগে বলুন').waitFor();
  await r.getByRole('button', {name: /রোজ একটা সময়ে/}).click(); await look(r, 'daily'); assert(await r.getByLabel('কটায়').isVisible()); await press(r, 'পরের ধাপ');
  assert(await r.getByRole('button', {name: /YouTube-এ ভিডিও দাও/}).isDisabled()); await press(r, 'পেছনে');
  await r.getByRole('button', {name: /ফোল্ডারে নতুন ভিডিও/}).click(); await press(r, 'পরের ধাপ');
  await r.getByRole('button', {name: /^Telegram-এ বার্তা/}).click(); await r.getByRole('button', {name: /^YouTube-এ ভিডিও/}).click();
  await r.getByRole('button', {name: 'উপরে তুলুন: YouTube-এ ভিডিও দাও'}).focus(); await r.keyboard.press('Enter');
  assert.equal(await r.locator('.step h3').first().textContent(), 'YouTube-এ ভিডিও দাও'); await look(r, 'own steps'); await press(r, 'পরের ধাপ');
  const tg = part(r, 'Telegram-এ বার্তা পাঠাও'); await tg.getByLabel(/কার কাছে/).fill('123'); await tg.getByRole('button', {name: '+ YouTube-এর লিঙ্ক (ধাপ ১)'}).click();
  await part(r, 'YouTube-এ ভিডিও দাও').getByLabel('কোন চ্যানেল').selectOption('ytA');
  await part(r, 'YouTube-এ ভিডিও দাও').getByRole('group', {name: /বাচ্চাদের/}).getByLabel('না').check(); await part(r, 'YouTube-এ ভিডিও দাও').getByRole('group', {name: /সত্যি বলে/}).getByLabel('হ্যাঁ').check();
  await look(r, 'own fields'); await shot(r, 'm7-own-dark'); await press(r, 'পরীক্ষা করুন'); await r.getByText('https://youtu.be/NAMUNA').waitFor(); await look(r, 'own test'); await press(r, 'সেভ করুন'); await r.getByText('কখন আপনার হ্যাঁ চাইবে').waitFor(); await look(r, 'own on');
  // every start and every step that is offered can be drawn
  const u = await open({width: 390, height: 844}, 'light');
  await u.getByRole('button', {name: /^খালি থেকে নিজে/}).click();
  for (let i = 0, n = await u.locator('.pick').count(); i < n; i++) { await u.locator('.pick').nth(i).click(); await look(u, 'start ' + i); }
  for (const files of ['ভিডিও (mp4)', 'লেখা (txt)']) {
    await u.getByRole('button', {name: /ফোল্ডারে নতুন ভিডিও/}).click(); await u.getByLabel(files).check(); await press(u, 'পরের ধাপ');
    while (await u.getByRole('button', {name: /^বাদ দিন/}).count()) await u.getByRole('button', {name: /^বাদ দিন/}).first().click();
    for (let i = 0, n = await u.locator('.pick').count(); i < n; i++) if (await u.locator('.pick').nth(i).isEnabled()) await u.locator('.pick').nth(i).click();
    await look(u, 'all steps'); await press(u, 'পরের ধাপ'); await u.locator('details').evaluateAll(l => l.forEach(d => { d.open = true; })); await look(u, 'all fields'); await press(u, 'পেছনে'); await press(u, 'পেছনে');
  }
  assert.deepEqual(faults, []);
  await b.close();
  console.log('page fine');
})().catch(async e => { console.error(e, faults, await last.locator('body').innerText().catch(() => '')); process.exit(1); });
'''


class InBrowser(Base):
    def test_a_beginner(self):
        modules = next((m for m in (os.environ.get('NODE_PATH', ''), subprocess.run(['npm', 'root', '-g'], capture_output=True, text=True).stdout.strip() if shutil.which('npm') else '') if m and os.path.isdir(m + '/playwright')), '')
        if not modules:
            self.skipTest('no Playwright here')
        self.video('old <img src=x onerror=harm=1>')
        self.account('fb', kind='facebook', page='99', token='fb-secret', title='আমার পেজ')
        srv = serve(self.e)
        try:
            # the name has < in it, so YouTube's check complains; the page must show that as text and nothing else
            r = subprocess.run(['node', '-', f'http://127.0.0.1:{srv.server_port}', SHOTS or '-', str(self.drop)], input=SCRIPT, capture_output=True, text=True, timeout=180, env={**os.environ, 'NODE_PATH': modules})
            self.assertIn('page fine', r.stdout, r.stderr)
        finally:
            srv.shutdown(), srv.server_close()
        flows = sorted((f['title'], f['on'], len(f['steps'])) for f in auto.load_flows().values())
        self.assertEqual(flows, [('আমার তিন জায়গার ভিডিও', False, 1), ('খালি থেকে', False, 2)])
        f = next(f for f in auto.load_flows().values() if f['title'] == 'খালি থেকে')
        self.assertEqual(f['steps'][1]['json']['text'], '{youtube.link}')
        self.assertEqual((t.world.log, [r['state'] for r in self.runs()]), ([], ['stopped']))


if __name__ == '__main__':
    unittest.main()
