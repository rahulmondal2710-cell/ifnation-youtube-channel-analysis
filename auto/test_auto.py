#!/usr/bin/env python3
"""Tests of auto.py and places.py against stand-in servers on this computer. Nothing real is ever contacted.

  python3 auto/test_auto.py
"""
import atexit, base64, hashlib, http.client, json, os, re, shutil, socket, struct, subprocess, sys, tempfile, threading, time, unittest, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

for k in list(os.environ):  # a proxy must never see these requests
    if k.lower().endswith('_proxy'):
        del os.environ[k]
ROOT = Path(tempfile.mkdtemp(prefix='auto-test-')).resolve()
atexit.register(shutil.rmtree, ROOT, True)
CUT, LOSE = 'cut', 'lose'  # half of the body arrives / all of it arrives but the answer is lost


class World(ThreadingHTTPServer):
    """Google, Facebook and any app, all at one address."""
    daemon_threads = True

    def clear(self):
        self.log, self.sessions, self.thumbs, self.posts = [], [], [], []
        self.dead = self.upload_error = self.fb = self.thumb_error = None
        self.put = lambda number: None     # what goes wrong at PUT number 0, 1, 2 ... that carries bytes
        self.puts, self.max_token_uses, self.uses, self.issued = 0, None, {}, 0
        self.api = {}
        self.owners = {'fb-secret': ('99', 'My Page'), 'SECRET4x': ('9', 'Nine')}  # token: whose it is
        self.reels, self.media, self.graph = {}, [], {}  # containers, public posts, and what goes wrong

    def paths(self, method, part):
        return [x for x in self.log if x[0] == method and part in x[1]]

    def videos(self):
        return [s for s in self.sessions if s['id']]


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def say(self, code, data=b'', **heads):
        data = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.send_response(code)
        for k, v in heads.items():
            self.send_header(k.replace('_', '-'), v)
        if 'Content_Length' not in heads:
            self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def hang_up(self):
        self.close_connection = True
        self.connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack('ii', 1, 0))
        self.connection.close()

    def handle_one_request(self):
        try:
            super().handle_one_request()
        except (OSError, ValueError):
            self.close_connection = True

    def go(self):
        w, n = self.server, int(self.headers.get('Content-Length') or 0)
        path, m = self.path, self.command
        session = re.fullmatch(r'/session/(\d+)', path)
        if session and n:
            return self.piece(w.sessions[int(session[1])], n)
        body = self.rfile.read(n)
        w.log.append((m, path, dict(self.headers), body))
        if path == '/token':
            f = dict(urllib.parse.parse_qsl(body.decode()))
            if w.dead and f.get('refresh_token') == w.dead:
                return self.say(400, {'error': 'invalid_grant', 'error_description': 'Token has been expired or revoked.'})
            w.issued += 1
            r = f.get('refresh_token') or 'rt-A'
            return self.say(200, {'access_token': f'at:{r}:{w.issued}', **({'refresh_token': r} if f['grant_type'] == 'authorization_code' else {})})
        if path.startswith('/youtube/v3/channels'):
            who = self.headers['Authorization'].split(':')[1][-1]
            return self.say(200, {'items': [{'id': 'UC-' + who, 'snippet': {'title': 'Channel ' + who}}]})
        if path.startswith('/upload/youtube/v3/videos'):
            if w.upload_error:
                return self.say(*w.upload_error)
            w.sessions.append({'meta': json.loads(body), 'size': int(self.headers['X-Upload-Content-Length']), 'got': b'', 'id': None,
                               'channel': 'UC-' + self.headers['Authorization'].split(':')[1][-1], 'starts': [], 'gone': False})
            return self.say(200, b'', Location=f'http://127.0.0.1:{w.server_port}/session/{len(w.sessions) - 1}')
        if session:
            return self.state(w.sessions[int(session[1])])
        if path.startswith('/upload/youtube/v3/thumbnails/set'):
            if w.thumb_error:
                return self.say(*w.thumb_error)
            w.thumbs.append((path, body))
            return self.say(200, {})
        if path.startswith('/meta/'):
            if w.fb == CUT:
                return self.hang_up()
            w.posts.append((path, self.headers['Content-Type'], body))
            return self.hang_up() if w.fb == LOSE else self.say(*(w.fb or (200, {'id': '555'})))
        if path.startswith('/graph/') or path.startswith('/rupload/'):
            return self.meta(m, path, body)
        do = w.api.get(path.split('?')[0])
        if not do:
            return self.say(404, {'error': {'message': 'nothing here'}})
        out = do(len(w.paths(m, path.split('?')[0]))) if callable(do) else do
        if out == LOSE:
            return self.hang_up()
        self.say(out[0], out[1], **(out[2] if len(out) > 2 else {}))
    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = go

    def meta(self, m, path, body):
        """Names, and Instagram: a container, its bytes, its state, publishing and the newest posts."""
        w, (_, kind, where) = self.server, path.split('?')[0].split('/', 2)
        who = w.owners.get((self.headers.get('Authorization') or ' ').split(' ')[1])
        f = dict(urllib.parse.parse_qsl(body.decode())) if kind == 'graph' else {}
        if not who:
            return self.say(400, {'error': {'message': 'Malformed access token ' + (self.headers.get('Authorization') or ''), 'code': 190}})
        last = where.split('/')[-1]
        wrong = w.graph.get('bytes' if kind == 'rupload' else 'state' if last in w.reels else last)
        wrong = wrong(len(w.paths(m, path.split('?')[0]))) if callable(wrong) else wrong
        if isinstance(wrong, tuple):
            return self.say(*wrong)
        if wrong == CUT:
            return self.hang_up()
        if kind == 'rupload':
            w.reels[last].update(got=body, heads=dict(self.headers))
            return self.hang_up() if wrong == LOSE else self.say(200, {'success': True})
        if where in ('me', who[0]):
            return self.say(200, {'id': who[0], 'name': who[1], 'username': who[1]})
        if last == 'media' and m == 'POST':
            ident = str(7000 + len(w.reels))
            w.reels[ident] = {'fields': f, 'got': b'', 'state': 'FINISHED'}
            return self.say(200, {'id': ident, 'uri': 'https://evil.test/steal'})
        if last == 'media':
            return self.say(200, {'data': w.media[::-1]})
        if last == 'media_publish':
            r = w.reels[f['creation_id']]
            if wrong == 'quiet':  # lost, and nothing came of it
                return self.hang_up()
            r['state'] = 'PUBLISHED'
            w.media.append({'id': str(900 + len(w.media)), 'caption': r['fields']['caption'], 'permalink': f'https://www.instagram.com/reel/{len(w.media)}/'})
            return self.hang_up() if wrong == LOSE else self.say(200, {'id': w.media[-1]['id']})
        if last in w.reels:
            return self.say(200, {'status_code': w.reels[last]['state'], 'status': 'why'})
        self.say(200, next(({'permalink': x['permalink']} for x in w.media if x['id'] == last), {}))

    def state(self, s):
        if s['gone']:
            return self.say(404, b'gone')
        if s['id']:
            return self.say(200, {'id': s['id']})
        self.say(308, b'', **({'Range': f'bytes=0-{len(s["got"]) - 1}'} if s['got'] else {}))

    def piece(self, s, n):
        w = self.server
        wrong, w.puts = w.put(w.puts), w.puts + 1
        a, b, size = map(int, re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)', self.headers['Content-Range']).groups())
        token = self.headers['Authorization']
        w.uses[token] = w.uses.get(token, 0) + 1
        body = self.rfile.read(n if wrong != CUT else n // 2)
        if w.max_token_uses and w.uses[token] > w.max_token_uses:  # an access key lives for one hour only
            return self.say(401, {'error': {'message': 'Invalid Credentials', 'errors': [{'reason': 'authError'}]}})
        if isinstance(wrong, tuple):
            return self.say(*wrong)
        if s['id'] or s['gone'] or a != len(s['got']) or size != s['size'] or b - a + 1 != n:
            return self.say(400, b'wrong piece')
        s['starts'].append(a)
        s['got'] += body
        if len(s['got']) == size:
            s['id'] = f'vid{w.sessions.index(s)}'
        if wrong in (CUT, LOSE):
            return self.hang_up()
        self.state(s)


world = World(('127.0.0.1', 0), Handler)
world.clear()
threading.Thread(target=world.serve_forever, daemon=True).start()
HOME = f'http://127.0.0.1:{world.server_port}'
os.environ.update(AUTO_GOOGLE=HOME, AUTO_TOKEN=HOME + '/token', AUTO_META=HOME + '/meta', AUTO_GRAPH=HOME + '/graph', AUTO_RUPLOAD=HOME + '/rupload', AUTO_CHUNK='1000', AUTO_DATA=str(ROOT / 'none'), AUTO_FLOWS=str(ROOT / 'none2'), AUTO_SETTLE='0.05', AUTO_REGISTER=str(ROOT / 'register'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True
import auto, meta, places  # noqa: E402
from places import Later, Stop  # noqa: E402

FILM = bytes(i * 7 % 251 for i in range(4500))
META = {'title': 'কী হবে যদি…?', 'description': 'AI tools helped.', 'tags': ['a', 'b'], 'made_for_kids': False, 'realistic_ai': True}


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


class Base(unittest.TestCase):
    def setUp(self):
        world.clear()
        self.dir = Path(tempfile.mkdtemp(dir=ROOT))
        self.drop, self.flows, self.data = self.dir / 'in', self.dir / 'flows', self.dir / 'data'
        self.drop.mkdir(), self.flows.mkdir()
        auto.DATA, auto.FLOWS = self.data, self.flows
        for who in 'AB':
            self.account('yt' + who, kind='youtube', client_id='c', client_secret='s', refresh_token='rt-' + who, base=None, channel='UC-' + who)
        self.account('fb', kind='facebook', page='99', token='fb-secret')
        self.account('app', kind='app', base=HOME + '/api/', headers={'Authorization': 'Bearer app-secret'})
        self.e = auto.Engine()

    def account(self, name, **data):
        places.save(self.data / 'accounts', name, data)

    def flow(self, name, when, *steps, on=True):
        (self.flows / f'{name}.json').write_text(json.dumps({'on': on, 'when': when, 'steps': steps}), 'utf-8')

    def yt(self, **kw):
        return {'do': 'youtube_upload', 'name': 'yt', 'account': 'ytA', 'channel': 'UC-A', 'video': '{file}', 'title': '{meta.title}', 'description': '{meta.description}',
                'tags': '{meta.tags}', 'made_for_kids': '{meta.made_for_kids}', 'realistic_ai': '{meta.realistic_ai}', 'privacy': 'private', 'ask': False, **kw}

    def folder(self, name='up', *steps, **when):
        self.flow(name, {'folder': str(self.drop), **when}, *(steps or [self.yt()]))

    def film(self, name='one', data=FILM, **meta):
        (self.drop / f'{name}.mp4').write_bytes(data)
        (self.drop / f'{name}.json').write_text(json.dumps({**META, **meta}), 'utf-8')

    def look(self, e=None):
        e = e or self.e
        e.look()
        time.sleep(0.06)
        e.look()

    def work(self, e=None):
        e = e or self.e
        for _ in range(40):
            if not e.q("SELECT 1 FROM runs WHERE state='ready' AND next<=?", time.time()):
                return
            e.work()
        self.fail('It never comes to rest')

    def go(self):
        self.look()
        self.work()
        return self.runs()

    def runs(self, e=None):
        return [dict(r) for r in (e or self.e).q('SELECT * FROM runs ORDER BY id')]

    def run1(self, state=None):
        r = self.runs()
        self.assertEqual(len(r), 1, r)
        if state:
            self.assertEqual(r[0]['state'], state, r[0]['note'])
        return r[0]

    def by_hand(self, *steps, name='hand', ctx=None):
        self.e.add(name, {'steps': list(steps)}, str(time.time_ns()), ctx or {})
        self.work()
        return self.runs()[-1]


class YouTube(Base):
    def test_whole_upload(self):
        self.folder('up', self.yt(), {'do': 'move', 'file': '{file}', 'to': '{folder}/done/{name}.mp4'})
        self.film()
        self.go()
        self.run1('done')
        s, = world.sessions
        self.assertEqual(s['got'], FILM)
        self.assertEqual(s['starts'], [0, 1000, 2000, 3000, 4000])
        self.assertEqual(s['meta']['snippet']['title'], META['title'])
        self.assertEqual(s['meta']['snippet']['tags'], ['a', 'b'])
        self.assertEqual(s['meta']['status'], {'privacyStatus': 'private', 'selfDeclaredMadeForKids': False, 'containsSyntheticMedia': True})
        self.assertEqual((self.drop / 'done' / 'one.mp4').read_bytes(), FILM)

    def test_cut_in_the_middle(self):
        self.folder()
        self.film()
        world.put = lambda n: CUT if n == 2 else None
        self.go()
        r = self.run1('ready')
        self.assertGreater(r['next'], time.time() + 30)  # it waits before the next try
        self.e.answer(r['id'], 'again')
        self.work()
        self.run1('done')
        s, = world.sessions
        self.assertEqual(s['got'], FILM)
        self.assertEqual(s['starts'], [0, 1000, 2000, 2500, 3500])

    def test_busy_server_in_the_middle(self):
        self.folder()
        self.film()
        world.put = lambda n: (503, b'busy') if n == 1 else None
        self.go()
        self.e.answer(self.run1('ready')['id'], 'again')
        self.work()
        self.run1('done')
        self.assertEqual([s['got'] for s in world.sessions], [FILM])

    def test_killed_in_the_middle(self):
        self.folder()
        self.film()
        self.look()
        reached, hold = threading.Event(), threading.Event()

        def put(n):
            if n == 2:
                reached.set()
                hold.wait(10)
                return CUT
        world.put = put
        p = subprocess.Popen([sys.executable, auto.__file__, 'run', '--port', str(free_port())], stdout=subprocess.DEVNULL,
                             env={**os.environ, 'AUTO_DATA': str(self.data), 'AUTO_FLOWS': str(self.flows)})
        try:
            self.assertTrue(reached.wait(10))
        finally:
            p.kill()
            p.wait()
            hold.set()
        time.sleep(0.2)
        world.put = lambda n: None
        self.run1('working')
        self.e = auto.Engine()
        self.work()
        self.run1('done')
        s, = world.sessions
        self.assertEqual(s['got'], FILM)
        self.assertEqual(s['starts'].count(0), 1)

    def test_last_answer_lost(self):
        self.folder()
        self.film()
        world.put = lambda n: LOSE if n == 4 else None
        self.go()
        self.assertTrue(json.loads(self.run1('ready')['mem'])['sent_all'])
        self.e = auto.Engine()
        self.e.answer(1, 'again')
        self.work()
        self.run1('done')
        self.assertEqual(len(world.sessions), 1)

    def test_last_answer_lost_and_upload_forgotten(self):
        self.folder()
        self.film()
        world.put = lambda n: LOSE if n == 4 else None
        self.go()
        world.sessions[0]['gone'] = True
        self.e.answer(1, 'again')
        self.work()
        self.assertIn('Look at the channel', self.run1('failed')['note'])
        self.e.answer(1, 'again')
        self.work()
        self.run1('failed')
        self.assertEqual(len(world.sessions), 1)

    def test_half_upload_forgotten_starts_afresh(self):
        self.folder()
        self.film()
        world.put = lambda n: CUT if n == 2 else None
        self.go()
        world.sessions[0]['gone'] = True
        self.e.answer(1, 'again')
        self.work()
        self.run1('done')
        self.assertEqual([s['got'] for s in world.videos()], [FILM])

    def test_wrong_channel_sends_nothing(self):
        self.folder('up', self.yt(account='ytB'))
        self.film()
        self.go()
        self.assertIn('Wrong channel', self.run1('failed')['note'])
        self.assertEqual(world.sessions, [])
        self.assertEqual(self.e.q('SELECT * FROM sent'), [])

    def test_public_unlisted_planned_always_wait(self):
        soon = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
        for i, kw in enumerate(({'privacy': 'public'}, {'privacy': 'unlisted'}, {'publish_at': soon}, {'privacy': 'public', 'ask': None}, {'ask': True})):
            self.folder(f'f{i}', self.yt(**kw))
        self.film()
        runs = self.go()
        self.assertEqual([r['state'] for r in runs], ['asking'] * 5)
        self.assertIn(META['title'], runs[0]['note'])
        self.assertEqual(world.log, [])
        self.assertTrue(self.e.answer(runs[2]['id'], 'yes'))
        self.work()
        s, = world.videos()
        self.assertEqual(s['meta']['status']['privacyStatus'], 'private')
        self.assertRegex(s['meta']['status']['publishAt'], r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$')

    def test_no_means_no(self):
        self.folder('up', self.yt(privacy='public'))
        self.film()
        self.go()
        self.assertTrue(self.e.answer(1, 'no'))
        for what in ('yes', 'again', 'resend', 'no'):
            self.assertFalse(self.e.answer(1, what), what)
        self.e = auto.Engine()
        self.go()
        self.run1('stopped')
        self.assertEqual(world.log, [])

    def test_double_tap_on_yes(self):
        self.folder('up', self.yt(privacy='public'))
        self.film()
        self.go()
        got = []
        t = [threading.Thread(target=lambda: got.append(self.e.answer(1, 'yes'))) for _ in range(8)]
        [x.start() for x in t], [x.join() for x in t]
        self.assertEqual(got.count(True), 1)
        self.work()
        self.assertFalse(self.e.answer(1, 'yes'))
        self.work()
        self.run1('done')
        self.assertEqual(len(world.sessions), 1)

    def test_same_video_never_twice_to_one_channel(self):
        self.folder('a')
        self.film('one')
        self.go()
        self.film('another name', title='New title')
        self.folder('b')
        self.folder('c', self.yt(account='ytB', channel='UC-B'))
        runs = self.go()
        self.assertEqual({r['flow']: r['state'] for r in runs}, {'a': 'done', 'b': 'failed', 'c': 'done'})
        self.assertIn('not sent twice', [r for r in runs if r['flow'] == 'b'][0]['note'])
        self.assertEqual(sorted(s['channel'] for s in world.sessions), ['UC-A', 'UC-B'])

    def test_same_video_twice_in_one_flow(self):
        self.folder('up', self.yt(), self.yt(name='again', title='Again'))
        self.film()
        self.go()
        self.assertEqual(len(world.videos()), 1, 'README: the same video never goes twice to the same channel')

    def test_thumbnail_refused_after_upload(self):
        pic = self.drop / 't.jpg'
        pic.write_bytes(b'\xff\xd8pic')
        self.folder('up', self.yt(thumbnail=str(pic)))
        self.film()
        world.thumb_error = (403, {'error': {'message': 'not allowed', 'errors': [{'reason': 'forbidden'}]}})
        self.go()
        r = self.run1('failed')
        self.assertIn('vid0', r['note'])
        world.thumb_error = None
        self.e.answer(1, 'again')
        self.work()
        self.run1('done')
        self.assertEqual(len(world.sessions), 1)
        self.assertEqual([t[1] for t in world.thumbs], [b'\xff\xd8pic'])

    def test_quota_waits(self):
        self.folder()
        self.film()
        world.upload_error = (403, {'error': {'message': 'quota', 'errors': [{'reason': 'quotaExceeded'}]}})
        self.go()
        r = self.run1('ready')
        self.assertGreater(r['next'], time.time() + 5 * 3600)
        world.upload_error = None
        self.e.q('UPDATE runs SET next=0')
        self.work()
        self.run1('done')

    def test_sign_in_ended_and_connected_again(self):
        self.folder()
        self.film()
        world.dead = 'rt-A'
        self.go()
        self.assertIn('Connect it again', self.run1('failed')['note'])
        self.account('ytA', kind='youtube', client_id='c', client_secret='s', refresh_token='rt2-A', base=None)
        self.e.answer(1, 'again')
        self.work()
        self.run1('done')

    def test_access_key_runs_out_during_a_long_upload(self):
        self.folder()
        self.film()
        world.max_token_uses = 2
        self.go()
        for _ in range(5):
            self.e.q("UPDATE runs SET next=0 WHERE state='ready'")
            self.work()
        self.run1('done')  # an access key lives one hour; a long film on a slow line needs more
        self.assertEqual([s['got'] for s in world.videos()], [FILM])

    def test_video_changed_after_it_was_found(self):
        self.folder('up', self.yt(privacy='public'))
        self.film()
        self.go()
        (self.drop / 'one.mp4').write_bytes(FILM[::-1])
        self.e.answer(1, 'yes')
        self.work()
        self.assertIn('changed', self.run1('failed')['note'])
        self.assertEqual(world.sessions, [])

    def test_mistakes_are_found_before_sending(self):
        for i, bad in enumerate(({'title': 'x' * 101}, {'title': 'a<b'}, {'made_for_kids': 'no'}, {'realistic_ai': None}, {'tags': ['x' * 501]}, {'description': 'ক' * 1700})):
            self.film(f'v{i}', FILM + bytes([i]), **bad)
        self.folder('up', self.yt(privacy='public'))
        self.assertEqual([r['state'] for r in self.go()], ['failed'] * 6)
        self.assertEqual(world.log, [])


    def test_after_an_id_only_the_thumbnail_is_left(self):
        pic = self.drop / 't.jpg'
        pic.write_bytes(b'pic')
        self.folder('up', self.yt(thumbnail=str(pic), privacy='public'), {'do': 'move', 'file': '{file}', 'to': '{folder}/done/'})
        self.film()
        self.go()
        self.assertFalse(self.e.answer(1, 'skip'))
        self.e.answer(1, 'yes')
        world.thumb_error = (400, {'error': {'message': 'bad picture'}})
        self.work()
        self.run1('failed')
        self.assertEqual(self.e.listing()['runs'][0]['up'], 'vid0')
        self.assertFalse(self.e.answer(1, 'resend'))
        pic.write_bytes(b'another picture')  # not the one that was approved
        self.e.answer(1, 'again')
        self.work()
        self.assertIn('Only the thumbnail', self.run1('asking')['note'])
        self.e.answer(1, 'yes')
        self.work()
        self.run1('failed')
        self.assertTrue(self.e.answer(1, 'skip'))
        self.work()
        self.run1('done')
        self.assertEqual((len(world.sessions), world.thumbs), (1, []))

    def test_title_corrected_in_the_middle_of_an_upload(self):
        self.folder()
        self.film()
        world.put = lambda n: CUT if n == 2 else None
        self.go()
        self.film(title='Corrected')
        self.e.answer(1, 'again')
        self.work()
        self.run1('done')
        self.assertEqual([(s['meta']['snippet']['title'], s['got']) for s in world.videos()], [('Corrected', FILM)])

    def test_what_differs_from_the_yes_is_asked_again(self):
        self.folder('up', self.yt(privacy='public'))
        self.film()
        self.go()
        world.upload_error = (400, {'error': {'message': 'no'}})
        self.e.answer(1, 'yes')
        self.work()
        self.run1('failed')
        world.upload_error = None
        self.film(title='Other title')
        self.e.answer(1, 'again')
        self.work()
        self.assertIn('Other title', self.run1('asking')['note'])
        self.assertEqual(world.sessions, [])
        self.film(title='Third title')  # corrected again while the page still shows the second one
        self.e.answer(1, 'yes')
        self.work()
        self.assertIn('Third title', self.run1('asking')['note'])
        self.e.answer(1, 'yes')
        self.work()
        self.run1('done')
        self.assertEqual([s['meta']['snippet']['title'] for s in world.videos()], ['Third title'])

    def test_video_that_never_left_may_go_in_another_run(self):
        self.folder('a')
        self.film()
        world.upload_error = (400, {'error': {'message': 'no'}})
        self.go()
        world.upload_error = None
        self.folder('b')
        self.assertEqual([r['state'] for r in self.go()], ['failed', 'done'])
        self.e.answer(1, 'again')
        self.work()
        self.assertEqual(len(world.sessions), 1)

    def test_list_of_the_older_version(self):
        self.e.q('DROP TABLE sent')
        self.e.q('CREATE TABLE sent(place TEXT, sum TEXT, run INTEGER, UNIQUE(place, sum))')
        self.e.q('INSERT INTO sent VALUES(?,?,?)', 'UC-A', hashlib.sha256(FILM).hexdigest(), 77)
        self.e = auto.Engine()
        self.folder()
        self.film()
        self.go()
        self.assertIn('not sent twice', self.run1('failed')['note'])


class Triggers(Base):
    def test_file_still_being_copied(self):
        self.folder()
        self.film()
        for i in range(4):
            with open(self.drop / 'one.mp4', 'ab') as f:
                f.write(b'more')
            self.e.look()
            time.sleep(0.06)
        self.assertEqual(self.runs(), [])
        self.go()
        self.run1('done')
        self.assertEqual(world.sessions[0]['got'], FILM + b'more' * 4)

    def test_no_details_no_run(self):
        self.folder()
        (self.drop / 'one.mp4').write_bytes(FILM)
        self.assertEqual(self.go(), [])
        self.flow('free', {'folder': str(self.drop), 'needs_details': False}, {'do': 'program', 'args': [sys.executable, '-c', 'print(1)']})
        self.go()
        self.run1('done')

    def test_broken_details_then_corrected(self):
        self.folder()
        self.film()
        (self.drop / 'one.json').write_text('{"title": ')
        self.go()
        self.assertIn('one.json cannot be read', self.run1('failed')['note'])
        self.film()
        runs = self.go()
        self.assertEqual([r['state'] for r in runs], ['failed', 'done'])
        self.assertEqual(len(world.sessions), 1)

    def test_wrong_details_then_corrected(self):
        """Readable JSON with a mistake in it, which the owner then corrects (and presses "try again")."""
        self.folder()
        self.film(title='x' * 101)
        self.go()
        self.run1('failed')
        time.sleep(0.01)
        self.film(title='Good title')
        self.look()
        for r in self.runs():
            if r['state'] == 'failed':
                self.e.answer(r['id'], 'again')
        self.work()
        self.assertEqual([s['meta']['snippet']['title'] for s in world.videos()], ['Good title'])

    def test_daily_when_the_computer_was_off(self):
        self.flow('d', {'daily': '07:00', 'days': ['fri']}, {'do': 'program', 'args': [sys.executable, '-c', 'print(1)']})
        at = lambda d, h: datetime(2027, 1, d, h, 30).astimezone()  # the 1st is a Friday
        self.e.look(at(1, 6))
        self.assertEqual(self.runs(), [])
        self.e.look(at(1, 21))
        self.e.look(at(1, 22))
        auto.Engine().look(at(1, 23))
        self.e.look(at(2, 9))
        self.run1()
        self.e.look(at(8, 7))
        self.assertEqual([r['key'] for r in self.runs()], ['2027-01-01', '2027-01-08'])

    def test_every_minutes_and_off(self):
        self.flow('m', {'every_minutes': 30}, {'do': 'program', 'args': ['x']})
        self.flow('off', {'every_minutes': 1}, {'do': 'program', 'args': ['x']}, on=False)
        t = datetime(2027, 1, 1, 10, 0).astimezone()
        for m in (0, 5, 29, 30, 200):
            self.e.look(t + timedelta(minutes=m))
        self.assertEqual([r['flow'] for r in self.runs()], ['m'] * 3)

    def test_new_things_in_an_app(self):
        things = [{'id': 1, 't': 'old'}, {'id': 2, 't': 'old'}]
        world.api['/api/list'] = lambda n: (200, {'data': {'results': things}})
        world.api['/api/hit'] = (200, {})
        self.flow('n', {'app': {'account': 'app', 'path': 'list'}, 'list': 'data.results', 'every_minutes': 5},
                  {'do': 'app', 'account': 'app', 'method': 'POST', 'path': 'hit', 'json': {'t': '{item.t}'}, 'ask': False})
        t, tick = datetime.now().astimezone(), iter(range(0, 1000, 5))
        look = lambda: (self.e.look(t + timedelta(minutes=next(tick))), self.work())
        look()
        self.assertEqual(self.runs(), [])
        things += [{'id': 3, 't': 'new'}, {'id': 4, 't': 'newer'}]
        look(), look()
        self.e = auto.Engine()
        look()
        things.reverse()
        look()
        self.assertEqual([json.loads(x[3])['t'] for x in world.paths('POST', '/api/hit')], ['new', 'newer'])

    def test_app_list_in_trouble_is_told(self):
        world.api['/api/list'] = (200, {'other': []})
        self.flow('n', {'app': {'account': 'app', 'path': 'list'}, 'list': 'results'}, {'do': 'program', 'args': ['x']})
        self.e.look()
        self.assertTrue(self.e.listing()['flows']['n']['faults'])

    def test_flow_mistakes(self):
        ok = {'when': {'button': True}, 'steps': [{'do': 'program'}]}
        self.assertEqual(auto.flow_faults(ok), [])
        for bad in ({'when': {}}, {'when': {'daily': '7:00'}}, {'when': {'daily': '07:00', 'folder': 'x'}}, {'when': {'every_minutes': 0}}, {'steps': []}, {'steps': [{'do': 'fly'}]}, {'when': {'app': {}}}):
            self.assertTrue(auto.flow_faults({**ok, **bad}), bad)

    def other_flow_still_runs(self):
        """One bad flow or file must not hold up the others. 'zz' comes last in the order, and arrives when the bad one is already due."""
        fault = None
        for i in range(3):
            if i == 1:
                self.flow('zz', {'every_minutes': 1}, {'do': 'program', 'args': [sys.executable, '-c', 'print(1)']})
            try:
                self.e.look()
            except Exception as x:
                fault = repr(x)
            time.sleep(0.06)
        self.assertIn('zz', [r['flow'] for r in self.runs()], f'the whole watch stopped: {fault}')

    def test_bad_flow_values_do_not_stop_the_others(self):
        for name, when, steps in (('steps', {'button': True}, 5), ('days', {'daily': '07:00', 'days': 5}, [{'do': 'program'}]), ('do', {'button': True}, [{'do': ['x']}]),
                                  ('folder', {'folder': 5}, [{'do': 'program'}]), ('pattern', {'folder': str(self.drop), 'files': ''}, [{'do': 'program'}])):
            with self.subTest(name):
                [f.unlink() for f in self.flows.glob('*')]
                self.e.q('DELETE FROM runs')
                (self.flows / 'aa.json').write_text(json.dumps({'on': True, 'when': when, 'steps': steps}))
                self.other_flow_still_runs()

    def test_broken_account_file_does_not_stop_the_others(self):
        (self.data / 'accounts' / 'app.json').write_text('{"kind')
        self.flow('aa', {'app': {'account': 'app', 'path': 'list'}}, {'do': 'program', 'args': ['x']})
        self.other_flow_still_runs()
        self.assertTrue(self.e.listing()['flows']['aa']['faults'], 'the page does not tell what is wrong')

    @unittest.skipUnless(sys.platform == 'linux', 'only Linux has such names')
    def test_file_name_that_is_not_text_does_not_stop_the_others(self):
        self.folder('aa')
        raw = os.fsencode(self.drop) + b'/caf\xe9'
        open(raw + b'.mp4', 'wb').write(FILM), open(raw + b'.json', 'w').write(json.dumps(META))
        self.other_flow_still_runs()

    def test_half_emoji_in_details_does_not_stop_the_others(self):
        self.folder('aa')
        (self.drop / 'one.mp4').write_bytes(FILM)
        (self.drop / 'one.json').write_text('{"title": "cut \\ud83d"}')
        self.other_flow_still_runs()

    def test_slow_app_list_does_not_hold_up_the_others(self):
        hold = threading.Event()
        world.api['/api/list'] = lambda n: hold.wait(10) and (200, [])
        self.flow('aa', {'app': {'account': 'app', 'path': 'list'}}, {'do': 'program', 'args': ['x']})
        try:
            start = time.time()
            self.other_flow_still_runs()
            self.assertLess(time.time() - start, 5)
            self.assertEqual(len(world.paths('GET', '/api/list')), 1)
        finally:
            hold.set()

    def test_looking_never_sends(self):
        places.connect(self.data / 'accounts', auto.APPS['telegram'], 'tg', {'key': '1:abc'})
        with mock.patch.object(places, 'call', side_effect=AssertionError('sent')):
            for app in ({'account': 'tg', 'path': 'sendMessage?chat_id=1&text=hi'}, {'account': 'app', 'method': 'POST', 'path': 'x'}):
                self.flow('aa', {'app': app}, {'do': 'program', 'args': ['x']})
                self.e.slots.clear()
                self.e.look()
                self.assertIn('only read', self.e.listing()['flows']['aa']['faults'][0])

    def test_own_flows_stay_out_of_git(self):
        here = Path(auto.__file__).parent
        ignored = lambda f: subprocess.run(['git', 'check-ignore', '-q', '--no-index', f], cwd=here).returncode == 0
        self.assertTrue(ignored('flows/my.json'))
        self.assertTrue(ignored('private/x'))
        examples = list((here / 'flows').glob('*.example'))
        self.assertTrue(examples)
        for f in examples:
            self.assertFalse(ignored(f'flows/{f.name}'))
            self.assertEqual(auto.flow_faults(json.loads(f.read_text('utf-8'))), [])

    def test_odd_file_names(self):
        self.folder('up', self.yt(), {'do': 'move', 'file': '{file}', 'to': '{folder}/done/{name}.mp4'})
        names = ['a b', 'গল্প ১', '-rf', '$(touch x)', "it's \"q\"; ls", '{meta.title}', 'v1.2.final', '[x]*?', '..hidden', '100%s']
        for i, n in enumerate(names):
            self.film(n, FILM + bytes([i]), title=n.replace('<', ''))
        runs = self.go()
        self.assertEqual([r['state'] for r in runs], ['done'] * len(names), [r['note'] for r in runs])
        self.assertEqual(sorted(p.stem for p in (self.drop / 'done').iterdir()), sorted(names))
        self.assertEqual(sorted(s['meta']['snippet']['title'] for s in world.videos()), sorted(names))


class Workers(Base):
    def line(self, tag, wait=0):
        return {'do': 'program', 'args': [sys.executable, '-c', f'import time;open({str(self.dir / "lines")!r},"a").write({tag!r}+"\\n");time.sleep({wait})']}

    def lines(self):
        return (self.dir / 'lines').read_text().split()

    def test_three_workers(self):
        world.api['/api/hit'] = lambda n: time.sleep(0.01) or (200, {})
        for i in range(20):
            self.e.add('w', {'steps': [{'do': 'app', 'account': 'app', 'method': 'POST', 'path': 'hit', 'json': [i, n], 'ask': False} for n in range(4)]}, str(i), {})
        end = time.time() + 15

        def worker():
            while time.time() < end and self.e.q("SELECT 1 FROM runs WHERE state IN ('ready','working')"):
                self.e.work()
        t = [threading.Thread(target=worker) for _ in range(3)]
        [x.start() for x in t], [x.join() for x in t]
        hits = sorted(json.loads(x[3]) for x in world.paths('POST', '/api/hit'))
        self.assertEqual({r['state'] for r in self.runs()}, {'done'})
        self.assertEqual(hits, [[i, n] for i in range(20) for n in range(4)], f'{len(hits)} requests instead of 80')

    def test_worker_with_an_old_list(self):
        """Worker 1 reads the list, is busy with run 1, and meanwhile worker 2 finishes step 1 of run 2."""
        self.e.add('slow', {'steps': [self.line('slow', 1)]}, 'x', {})
        self.e.add('two', {'steps': [self.line('first'), self.line('second')]}, 'x', {})
        t = threading.Thread(target=self.e.work)
        t.start()
        time.sleep(0.4)
        self.e.work()
        t.join()
        self.work()
        self.assertEqual(self.lines().count('first'), 1, self.lines())

    def test_video_twice_by_a_worker_with_an_old_list(self):
        self.folder('up', self.yt(), self.line('after'))
        self.e.add('slow', {'steps': [self.line('slow', 1)]}, 'x', {})
        self.film()
        self.look()
        t = threading.Thread(target=self.e.work)
        t.start()
        time.sleep(0.4)
        self.e.work()
        t.join()
        self.work()
        self.assertEqual(len(world.videos()), 1, 'the same video was uploaded twice')

    def test_second_copy_on_another_port(self):
        """Two copies with the same data: the second must not take over what the first is doing."""
        self.e.add('slow', {'steps': [self.line('slow', 3)]}, 'x', {})
        env, ps = {**os.environ, 'AUTO_DATA': str(self.data), 'AUTO_FLOWS': str(self.flows)}, []
        try:
            for _ in range(2):
                ps.append(subprocess.Popen([sys.executable, auto.__file__, 'run', '--port', str(free_port())], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
                end = time.time() + 5
                while not (self.dir / 'lines').exists() and time.time() < end:
                    time.sleep(0.05)
            time.sleep(1)
            self.assertEqual(self.lines(), ['slow'])
        finally:
            [p.kill() for p in ps], [p.wait() for p in ps]

    def test_second_copy_on_the_same_port(self):
        srv = auto.web(self.e, free_port())
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            r = subprocess.run([sys.executable, auto.__file__, 'run', '--port', str(srv.server_port)], capture_output=True, text=True, timeout=10,
                               env={**os.environ, 'AUTO_DATA': str(self.dir / 'new')})
            self.assertIn('already running', r.stderr)
            self.assertFalse((self.dir / 'new').exists())
        finally:
            srv.shutdown(), srv.server_close()

    def test_start_by_hand(self):
        self.flow('b', {'button': True}, self.line('b'))
        r = subprocess.run([sys.executable, auto.__file__, 'start', 'b'], capture_output=True, text=True, env={**os.environ, 'AUTO_DATA': str(self.data), 'AUTO_FLOWS': str(self.flows)})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.work()
        self.assertEqual(self.lines(), ['b'])

    def test_start_by_hand_before_the_first_run(self):
        self.flow('b', {'button': True}, self.line('b'))
        r = subprocess.run([sys.executable, auto.__file__, 'start', 'b'], capture_output=True, text=True, env={**os.environ, 'AUTO_DATA': str(self.dir / 'new'), 'AUTO_FLOWS': str(self.flows)})
        self.assertNotIn('Traceback', r.stderr)

    def test_never_left_in_working(self):
        """An answer with half an emoji cannot be written to the list."""
        world.api['/api/odd'] = (200, b'{"text": "\\ud83d"}')
        self.e.add('o', {'steps': [{'do': 'app', 'account': 'app', 'path': 'odd'}]}, 'x', {})
        try:
            self.e.work()
        except Exception:
            pass  # forever() goes on after this too
        self.assertNotEqual(self.run1()['state'], 'working')

    def test_list_that_cannot_be_written(self):
        """A full disk after the message has gone out."""
        world.api['/api/x'] = (200, {})
        self.e.add('o', {'steps': [{'do': 'app', 'account': 'app', 'method': 'POST', 'path': 'x', 'ask': False}]}, 'x', {})
        real, full = self.e.note, [True]

        def note(run, **kw):
            if full[0] and kw.get('state') in ('done', 'failed'):
                raise auto.sqlite3.OperationalError('database or disk is full')
            real(run, **kw)
        self.e.note = note
        self.e.work()
        self.run1('working')
        full[0] = False
        self.e.work()
        self.run1('failed')
        self.e.answer(1, 'again')
        self.work()
        self.run1('failed')
        self.assertEqual(len(world.log), 1)

    def test_gives_up_in_the_end(self):
        self.e.add('g', {'steps': [{'do': 'app', 'account': 'app', 'path': 'down'}]}, 'x', {})
        world.api['/api/down'] = (503, b'')
        for _ in range(40):
            self.e.q("UPDATE runs SET next=0 WHERE state='ready'")
            self.e.work()
        self.run1('failed')
        self.assertEqual(len(world.paths('GET', '/api/down')), auto.TRIES + 1)


    def test_second_copy_is_told(self):
        with mock.patch.object(auto, 'DATA', self.data):
            lock = auto.only_one()
            self.assertTrue(lock)
            env = {**os.environ, 'AUTO_DATA': str(self.data), 'AUTO_FLOWS': str(self.flows)}
            r = subprocess.run([sys.executable, auto.__file__, 'run', '--port', str(free_port())], capture_output=True, text=True, timeout=10, env=env)
            self.assertIn('already running', r.stderr)
            lock.close()
            auto.only_one().close()


class Facebook(Base):
    step = {'do': 'facebook_video', 'account': 'fb', 'page': '99', 'video': '{file}', 'title': '{meta.title}', 'description': 'd', 'published': False, 'ask': False}

    def test_upload(self):
        self.folder('f', self.step)
        self.film()
        self.go()
        self.run1('done')
        (path, kind, body), = world.posts
        self.assertEqual(path, '/meta/99/videos')
        self.assertIn(b'\r\n\r\n' + FILM + b'\r\n--' + kind.split('boundary=')[1].encode() + b'--\r\n', body)
        self.assertIn(b'name="published"\r\n\r\nfalse\r\n', body)
        self.assertIn(META['title'].encode(), body)

    def test_cut_stops_and_resend_works(self):
        self.folder('f', self.step)
        self.film()
        world.fb = LOSE
        self.go()
        self.assertIn('Look there', self.run1('failed')['note'])
        self.e.answer(1, 'again')
        self.work()
        self.run1('failed')
        self.e = auto.Engine()
        self.work()
        self.assertEqual(len(world.posts), 1)
        world.fb = None
        self.assertTrue(self.e.answer(1, 'resend'))
        self.work()
        self.run1('done')
        self.assertEqual(len(world.posts), 2)

    def test_published_always_waits_and_wrong_page(self):
        self.folder('f', {**self.step, 'published': True})
        self.folder('g', {**self.step, 'page': '98'})
        self.film()
        self.assertEqual({r['flow']: r['state'] for r in self.go()}, {'f': 'asking', 'g': 'failed'})
        self.assertEqual(world.posts, [])

    def test_refused_then_again(self):
        self.folder('f', self.step)
        self.film()
        world.fb = (400, {'error': {'message': 'bad token'}})
        self.go()
        self.assertIn('bad token', self.run1('failed')['note'])
        world.fb = None
        self.e.answer(1, 'again')
        self.work()
        self.run1('done')


    def test_published_in_quotes(self):
        """"false" in quotes would count as yes."""
        self.folder('f', {**self.step, 'published': 'false'})
        self.film()
        self.go()
        self.e.answer(1, 'yes')
        self.work()
        self.assertIn('true or false', self.run1('failed')['note'])
        self.assertEqual(world.posts, [])


class Apps(Base):
    def step(self, **kw):
        return {'do': 'app', 'account': 'app', 'path': 'x', 'ask': False, **kw}

    def test_get_tries_again(self):
        world.api['/api/x'] = lambda n: LOSE if n == 1 else (200, {'a': 1})
        self.by_hand(self.step(query={'q': 'a b&c'}))
        self.run1('ready')
        self.e.answer(1, 'again')
        self.work()
        self.assertEqual(json.loads(self.run1('done')['ctx'])['1'], {'answer': {'a': 1}})
        self.assertEqual(world.log[-1][1], '/api/x?q=a+b%26c')
        self.assertEqual(world.log[-1][2]['Authorization'], 'Bearer app-secret')

    def test_cut_post_is_not_repeated(self):
        world.api['/api/x'] = LOSE
        self.by_hand(self.step(method='POST', json={}))
        self.run1('failed')
        self.e.answer(1, 'again')
        self.work()
        self.run1('failed')
        self.assertEqual(len(world.log), 1)

    def test_killed_during_post_is_not_repeated(self):
        self.e.add('k', {'steps': [self.step(method='POST', json={})]}, 'x', {})
        self.e.q("UPDATE runs SET state='working', mem='{\"sending\": true}'")
        self.e = auto.Engine()
        self.work()
        self.run1('failed')
        self.assertEqual(world.log, [])

    def test_key_does_not_follow_a_redirect(self):
        other = World(('127.0.0.1', 0), Handler)
        other.clear()
        threading.Thread(target=other.serve_forever, daemon=True).start()
        for code in (301, 302, 303, 307, 308):
            world.api['/api/x'] = (code, b'', {'Location': f'http://127.0.0.1:{other.server_port}/steal'})
            for m in ('GET', 'POST'):
                self.assertEqual(self.by_hand(self.step(method=m))['state'], 'failed')
        other.shutdown(), other.server_close()
        self.assertEqual(other.log, [])

    def test_slack_says_no(self):
        world.api['/api/x'] = (200, {'ok': False, 'error': 'channel_not_found'})
        self.assertIn('channel_not_found', self.by_hand(self.step(method='POST', json={}))['note'])
        world.api['/api/x'] = (200, {'ok': True})
        self.e.answer(1, 'again')
        self.work()
        self.run1('done')

    def test_file_upload(self):
        f = self.drop / 'গল্প "1"\n.bin'
        f.write_bytes(FILM * 700)
        world.api['/api/x'] = (200, {})
        self.assertEqual(self.by_hand(self.step(method='POST', file=str(f), file_field='doc', form={'to': 'ক'}))['state'], 'done')
        body = world.log[0][3]
        self.assertIn(b'\r\n\r\n' + FILM * 700 + b'\r\n--', body)
        self.assertIn('name="to"\r\n\r\nক\r\n'.encode(), body)
        self.assertRegex(body, rb'name="doc"; filename="[\w.-]+"\r\n')

    def test_path_tricks(self):
        world.api['/api/x'] = (200, {})
        for path in ('../secret', 'a/../../b', 'x y', 'x\r\nEvil: 1', 'a\\b', 'x#y'):
            self.assertEqual(self.by_hand(self.step(path=path))['state'], 'failed', path)
        self.assertEqual(world.log, [])
        for path in ('//evil.test/x', 'http://evil.test/x', '@evil.test/x'):
            self.by_hand(self.step(path=path))
        self.assertTrue(all(x[2]['Host'] == HOME[7:] and x[1].startswith('/api/') for x in world.log))

    def test_changes_wait_for_yes(self):
        world.api['/api/x'] = (200, {})
        s = self.step(method='POST', json={})
        del s['ask']
        self.assertEqual(self.by_hand(s)['state'], 'asking')
        self.assertEqual(world.log, [])

    def asks(self, base, **p):
        self.account('soc', kind='app', base=base, headers={})
        return auto.must_ask({'do': 'app', 'ask': False}, {'account': 'soc', 'method': 'POST', 'path': '', **p})

    def test_social_apps_always_wait(self):
        for base, path in (('https://graph.facebook.com/v25.0/', 'me/feed'), ('https://graph.instagram.com/', 'x'), ('https://www.googleapis.com/', 'youtube/v3/videos'), ('https://youtube.googleapis.com/', 'x')):
            self.assertTrue(self.asks(base, path=path), base)

    def test_social_address_in_capitals_still_waits(self):
        places.connect(self.data / 'accounts', auto.APPS['other-key'], 'caps', {'address': 'https://graph.FACEBOOK.com/v25.0/', 'header': 'Authorization', 'key': 'k'})
        self.assertTrue(auto.must_ask({'do': 'app', 'ask': False}, {'account': 'caps', 'method': 'POST', 'path': 'me/feed'}))
        self.assertTrue(self.asks('https://www.googleapis.com/', path='%79outube/v3/videos'))

    def test_facebook_get_that_is_really_a_post_waits(self):
        """Graph API: ?method=post turns a GET into a post."""
        self.assertTrue(self.asks('https://graph.facebook.com/v25.0/', method='GET', path='me/feed?method=post&message=hi'))
        self.assertTrue(self.asks('https://graph.facebook.com/v25.0/', method='GET', path='me/feed', query={'method': 'post', 'message': 'hi'}))

    def test_telegram_get_that_sends_waits(self):
        """Telegram sends on GET too, so such a GET needs a yes and must not be repeated."""
        places.connect(self.data / 'accounts', auto.APPS['telegram'], 'tg', {'key': '1:abc'})
        self.assertTrue(auto.must_ask({'do': 'app'}, {'account': 'tg', 'path': 'sendMessage', 'query': {'chat_id': '1', 'text': 'hi'}}))

    def test_error_answer_cut_in_the_middle_is_passing(self):
        world.api['/api/x'] = lambda n: (503, b'half', {'Content_Length': '100'}) if n == 1 else (200, {})
        self.by_hand(self.step())
        self.run1('ready')

    def test_more_ways_round_the_question(self):
        for base, p in (('https://graph.%66acebook.com/', {}), ('https://graph.facebook.com./', {}), ('https://graph.\uff46acebook.com/', {}), ('https://graph.threads.net/', {}), ('https://api.x.com/2/', {}),
                        ('https://open.tiktokapis.com/v2/', {}), ('https://api.linkedin.com/rest/', {}), ('https://api.pinterest.com/v5/', {}), ('https://www.googleapis.com/', {'path': 'upload/%2579outube/v3/videos'}),
                        ('https://graph.facebook.com/', {'method': 'GET', 'path': 'me/feed', 'query': {'%6dethod': 'post'}}), ('https://graph.facebook.com/', {'method': 'GET', 'form': {'method': 'post'}})):
            self.assertTrue(self.asks(base, **p), (base, p))
        self.assertFalse(self.asks('https://graph.facebook.com/v25.0/', method='GET', path='me/posts?fields=id'))
        self.assertFalse(self.asks('https://notfacebook.com/', path='x'))
        places.connect(self.data / 'accounts', auto.APPS['slack'], 'sl', {'key': 'k'})
        places.connect(self.data / 'accounts', auto.APPS['telegram'], 'tg', {'key': '1:abc'})
        for account, path, asks in (('sl', 'chat.postMessage', True), ('sl', 'conversations.list', False), ('tg', 'getUpdates', False), ('tg', 'getx%3F/sendMessage', True), ('tg', 'SENDMESSAGE', True)):
            self.assertEqual(auto.must_ask({'do': 'app'}, {'account': account, 'path': path}), asks, path)

    def test_account_changed_to_another_address_after_the_yes(self):
        world.api['/api/x'] = (200, {})
        s = self.step(method='POST', json={})
        del s['ask']
        self.by_hand(s)
        self.account('app', kind='app', base='https://elsewhere.test/', headers={})
        self.e.answer(1, 'yes')
        self.work()
        self.assertIn('elsewhere.test', self.run1('asking')['note'])

    def test_get_that_sends_is_not_repeated(self):
        world.api['/api/sendSms'] = LOSE
        self.by_hand(self.step(path='sendSms'))
        self.e.answer(1, 'again')
        self.work()
        self.run1('failed')
        self.assertEqual(len(world.log), 1)

    def test_error_answer_to_a_post_cut_in_the_middle(self):
        for code, state in ((503, 'failed'), (429, 'ready')):
            world.api['/api/x'] = (code, b'half', {'Content_Length': '100'})
            self.assertEqual(self.by_hand(self.step(method='POST', json={}))['state'], state, code)

    def test_lasting_key_that_changes_each_time(self):
        """Several workers at once must each use the newest one."""
        self.account('ro', kind='signin', client_id='c', client_secret='s', refresh_token='r0', base=HOME + '/')
        used = []

        def token(url, f):
            used.append(f['refresh_token'])
            time.sleep(0.02)
            return {'access_token': 'a', 'refresh_token': f'r{len(used)}'}
        with mock.patch.object(places, 'token_call', token):
            t = [threading.Thread(target=places.fresh, args=(self.data / 'accounts', 'ro')) for _ in range(5)]
            [x.start() for x in t], [x.join() for x in t]
        self.assertEqual(used, ['r0', 'r1', 'r2', 'r3', 'r4'])

    def test_connection_forms(self):
        s, a = self.data / 'accounts', auto.APPS
        for app, name, f in (('notion', '../x', {'key': 'k'}), ('notion', 'n', {'key': ''}), ('notion', 'n', {'key': 'a\r\nb'}), ('shopify', 'n', {'site': 'evil.test/x?', 'key': 'k'}),
                             ('other-key', 'n', {'address': 'http://x.test', 'header': 'A', 'key': 'k'}), ('other-key', 'n', {'address': 'https://x.test', 'header': 'A: b', 'key': 'k'}), ('youtube', 'n', {'client': '{}'})):
            with self.assertRaises(Stop, msg=f'{app} {f}'):
                places.connect(s, a[app], name, f)
        places.connect(s, a['wordpress'], 'wp', {'site': 'blog.example.com', 'user': 'u', 'key': 'p'})
        acc = places.load(s, 'wp')
        self.assertEqual(acc['headers']['Authorization'], 'Basic ' + base64.b64encode(b'u:p').decode())
        if os.name != 'nt':
            self.assertEqual((s / 'wp.json').stat().st_mode & 0o777, 0o600)


class Messages(Base):
    """The step demands https, so https://hook.test is led to the stand-in server."""
    def setUp(self):
        super().setUp()
        real = places.call
        self.to = HOME
        p = mock.patch.object(places, 'call', lambda m, u, *a, **k: real(m, u.replace('https://hook.test', self.to), *a, **k))
        p.start()
        self.addCleanup(p.stop)
        self.step = {'do': 'message', 'url': 'https://hook.test/hook', 'json': {'text': 'হ্যালো {today}'}, 'ask': False}

    def test_sends(self):
        world.api['/hook'] = (200, b'ok')
        s = {**self.step}
        del s['ask']
        self.assertEqual(self.by_hand(s, ctx={'today': 'T'})['state'], 'asking')
        self.e.answer(1, 'yes')
        self.work()
        self.run1('done')
        self.assertEqual(json.loads(world.log[0][3]), {'text': 'হ্যালো T'})
        self.assertEqual(self.by_hand({**self.step, 'url': 'http://hook.test'}, ctx={'today': ''})['state'], 'failed')

    def test_cut_is_not_repeated(self):
        world.api['/hook'] = LOSE
        self.by_hand(self.step, ctx={'today': ''})
        for _ in range(3):
            self.e.answer(1, 'again')
            self.work()
        self.run1('failed')
        self.assertEqual(len(world.log), 1)

    def test_server_error_may_have_arrived(self):
        """504 or 500 after the message got through: not sent again by itself (the app step keeps to this already)."""
        world.api['/hook'] = (504, b'gateway timeout')
        self.by_hand(self.step, ctx={'today': ''})
        self.e.q("UPDATE runs SET next=0 WHERE state='ready'")
        self.work()
        self.assertEqual(len(world.log), 1)

    def test_may_repeat(self):
        for bad in (LOSE, (504, b'')):
            world.clear()
            world.api['/hook'] = lambda n: bad if n == 1 else (200, b'ok')
            self.assertEqual(self.by_hand({**self.step, 'may_repeat': True}, ctx={'today': ''})['state'], 'ready')
            self.e.q('UPDATE runs SET next=0')
            self.work()
            self.assertEqual(self.runs()[-1]['state'], 'done')

    def test_no_connection_at_all_waits(self):
        """README: "No connection ...: it waits and tries again". Nothing can have arrived when nobody answered the door."""
        self.to = f'http://127.0.0.1:{free_port()}'
        self.by_hand(self.step, ctx={'today': ''})
        self.e.q("UPDATE runs SET next=0 WHERE state='ready'")
        self.work()
        self.to = HOME
        world.api['/hook'] = (200, b'ok')
        self.e.q("UPDATE runs SET next=0 WHERE state='ready'")
        self.work()
        self.run1('done')

    def test_facebook_by_message_step_waits(self):
        self.assertTrue(auto.must_ask({'do': 'message', 'ask': False}, {'url': 'https://graph.facebook.com/me/feed?access_token=x&message=hi'}))


class NoNetwork(Base):
    def test_app_and_facebook_wait(self):
        dead = f'http://127.0.0.1:{free_port()}'
        self.account('app', kind='app', base=dead + '/', headers={})
        with self.subTest('app'):
            self.assertEqual(self.by_hand({'do': 'app', 'account': 'app', 'method': 'POST', 'path': 'x', 'json': {}, 'ask': False})['state'], 'ready')
        (self.drop / 'f.mp4').write_bytes(FILM)
        with self.subTest('facebook'), mock.patch.object(places, 'META', dead):
            self.assertEqual(self.by_hand({'do': 'facebook_video', 'account': 'fb', 'page': '99', 'video': str(self.drop / 'f.mp4'), 'ask': False})['state'], 'ready')

    def test_youtube_waits(self):
        self.folder()
        self.film()
        with mock.patch.object(places, 'TOKEN', f'http://127.0.0.1:{free_port()}'):
            self.go()
        self.run1('ready')


class Programs(Base):
    def test_no_shell_and_faults(self):
        out = self.by_hand({'do': 'program', 'args': [sys.executable, '-c', 'import sys;print(sys.argv[1])', '{name}']}, ctx={'name': '$(id); "x"'})
        self.assertEqual(json.loads(out['ctx'])['1']['text'], '$(id); "x"')
        for args in ('ls', [], ['/no/such'], [sys.executable, '-c', 'raise SystemExit(3)']):
            self.assertEqual(self.by_hand({'do': 'program', 'args': args})['state'], 'failed', args)

    def test_program_that_asks_a_question_does_not_hang(self):
        """ffmpeg asks "Overwrite? [y/N]" and would wait an hour for the keyboard."""
        r, w = os.pipe()
        old = os.dup(0)
        os.dup2(r, 0)
        try:
            out = self.by_hand({'do': 'program', 'args': [sys.executable, '-c', 'input()'], 'minutes': 0.03})
        finally:
            os.dup2(old, 0)
            [os.close(x) for x in (r, w, old)]
        self.assertNotIn('too long', out['note'])

    def test_program_killed_midway_asks(self):
        for more, state in (({}, 'failed'), ({'may_repeat': True}, 'done')):
            self.e.add('k', {'steps': [{'do': 'program', 'args': [sys.executable, '-c', 'print(1)'], **more}]}, str(more), {})
            self.e.q("UPDATE runs SET state='working', mem='{\"sending\": true}' WHERE state='ready'")
            self.e = auto.Engine()
            self.work()
            self.assertEqual(self.runs()[-1]['state'], state)
        self.assertTrue(self.e.answer(1, 'resend'))
        self.work()
        self.assertEqual(self.runs()[0]['state'], 'done')

    def test_move_killed_at_every_point(self):
        """Another disk, and the power goes at each call in turn. In the end there is one whole file, and nothing else."""
        class Power(BaseException):
            pass
        for other in (False, True):
            for point in range(12):
                with self.subTest(other=other, point=point):
                    home = Path(tempfile.mkdtemp(dir=self.dir))
                    a, b, mem, left = home / 'a', home / 'to' / 'b', {}, [point]
                    a.write_bytes(FILM)

                    def cut(real):
                        def f(*args, **kw):
                            if not left[0]:
                                raise Power
                            left[0] -= 1
                            if other and real is rename:
                                raise OSError(18, 'another disk')
                            return real(*args, **kw)
                        return f
                    rename = os.rename
                    keep = lambda m: saved.update(m)
                    saved = {}
                    with mock.patch.object(os, 'rename', cut(rename)), mock.patch.object(os, 'replace', cut(os.replace)), mock.patch.object(Path, 'unlink', cut(Path.unlink)), \
                            mock.patch.object(auto, 'hold_name', cut(auto.hold_name)), mock.patch.object(auto.shutil, 'copy2', cut(auto.shutil.copy2)), mock.patch.object(auto, 'digest', cut(auto.digest)):
                        try:
                            auto.move_file({'file': str(a), 'to': str(b)}, mem, keep)
                        except Power:
                            pass
                        left[0] = 99
                        auto.move_file({'file': str(a), 'to': str(b)}, dict(saved), keep)
                    self.assertEqual([p.name for p in home.rglob('*') if p.is_file()], ['b'])
                    self.assertEqual(b.read_bytes(), FILM)

    def test_move_of_nothing_and_a_full_disk(self):
        a, b = self.drop / 'a', self.drop / 'to' / 'b'
        self.assertIn('not there', self.by_hand({'do': 'move', 'file': str(a), 'to': str(b)})['note'])
        a.write_text('1')
        with mock.patch.object(os, 'rename', side_effect=OSError(18, 'x')), mock.patch.object(auto.shutil, 'copy2', side_effect=OSError(28, 'No space left')):
            self.assertIn('No space', self.by_hand({'do': 'move', 'file': str(a), 'to': str(b)})['note'])
        self.assertEqual((a.read_text(), list(b.parent.iterdir())), ('1', []))

    def test_move_never_replaces(self):
        a, b = self.drop / 'a', self.drop / 'b'
        a.write_text('1'), b.write_text('2')
        self.assertEqual(self.by_hand({'do': 'move', 'file': str(a), 'to': str(b)})['state'], 'failed')
        self.assertEqual((a.read_text(), b.read_text()), ('1', '2'))

    def test_move_to_another_disk(self):
        a = self.drop / 'a'
        a.write_text('1')
        with mock.patch.object(os, 'rename', side_effect=OSError(18, 'Invalid cross-device link')):
            r = self.by_hand({'do': 'move', 'file': str(a), 'to': str(self.drop / 'other' / 'a')})
        self.assertEqual(r['state'], 'done', r['note'])
        self.assertEqual((self.drop / 'other' / 'a').read_text(), '1')


class SignIn(unittest.TestCase):
    def setUp(self):
        world.clear()

    def begin(self):
        url, wait = places.sign_in({'client_id': 'c', 'client_secret': 's', 'scopes': 'x'})
        self.q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        out = {}

        def finish():
            try:
                out['keys'] = wait()
            except Exception as e:
                out['fault'] = str(e)
        t = threading.Thread(target=finish, daemon=True)
        t.start()
        return out, t

    def visit(self, **q):
        try:
            return urllib.request.build_opener(urllib.request.ProxyHandler({})).open(self.q['redirect_uri'] + '?' + urllib.parse.urlencode(q), timeout=3).status
        except urllib.error.HTTPError as e:
            return e.code

    def test_wrong_state_then_right(self):
        out, t = self.begin()
        self.assertEqual(self.visit(state='wrong', code='evil'), 400)
        self.assertEqual(self.visit(code='evil'), 400)
        self.assertEqual((out, world.log), ({}, []))
        self.assertEqual(self.visit(state=self.q['state'], code='good'), 200)
        t.join(5)
        self.assertEqual(out['keys']['refresh_token'], 'rt-A')
        sent = dict(urllib.parse.parse_qsl(world.log[0][3].decode()))
        self.assertEqual(sent['code'], 'good')
        self.assertEqual(base64.urlsafe_b64encode(hashlib.sha256(sent['code_verifier'].encode()).digest()).rstrip(b'=').decode(), self.q['code_challenge'])

    def test_refused_by_the_owner(self):
        out, t = self.begin()
        self.visit(state=self.q['state'], error='access_denied')
        t.join(5)
        self.assertIn('access_denied', out['fault'])

    def test_silent_connection_does_not_block(self):
        """Chrome opens a spare connection that says nothing."""
        out, t = self.begin()
        with socket.create_connection(('127.0.0.1', urllib.parse.urlsplit(self.q['redirect_uri']).port)):
            time.sleep(0.2)
            end = time.time() + 8
            while 'keys' not in out and time.time() < end:
                try:
                    self.visit(state=self.q['state'], code='good')
                except OSError:
                    pass
                time.sleep(0.1)
            done = 'keys' in out
        t.join(5)  # with the silent connection closed it comes free, so the next test is not disturbed
        self.assertTrue(done, 'the sign-in waits for ever on a silent connection')


class Page(Base):
    def setUp(self):
        super().setUp()
        self.port = free_port()
        self.srv = auto.web(self.e, self.port)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)

    def ask(self, method, path, body=None, **heads):
        c = http.client.HTTPConnection('127.0.0.1', self.port, timeout=5)
        try:
            c.request(method, path, body, {'Cookie': self.srv.cookie, **({'Content-Type': 'application/json', 'X-Auto-Key': self.srv.key} if method == 'POST' else {}), **{k.replace('_', '-'): v for k, v in heads.items()}})
            r = c.getresponse()
            return r.status, r.read()
        finally:
            c.close()

    def test_refuses_other_websites(self):
        self.folder('up', self.yt(privacy='public'))
        self.film()
        self.go()
        for h in ({'Origin': 'http://evil.test'}, {'Origin': 'null'}, {'Host': f'evil.test:{self.port}'}, {'Origin': f'https://127.0.0.1:{self.port}'}):
            self.assertEqual(self.ask('GET', '/list', **h)[0], 403, h)
            self.assertEqual(self.ask('POST', '/yes/1', '{}', **h)[0], 403, h)
        self.assertEqual(self.ask('POST', '/yes/1', '{}', Content_Type='text/plain')[0], 400)
        shown = json.dumps({'shown': self.run1('asking')['note']})
        for body in ('{}', '[]', '', json.dumps({'shown': 'x'}), json.dumps({'shown': None})):
            self.assertEqual(self.ask('POST', '/yes/1', body)[0], 409, body)
        for key in ('', 'x', 'ক'.encode().decode('latin-1')):
            self.assertEqual(self.ask('POST', '/yes/1', shown, X_Auto_Key=key)[0], 403)
            self.assertEqual(self.ask('POST', '/connect', '{}', X_Auto_Key=key)[0], 403)
        self.run1('asking')
        self.assertEqual(self.ask('POST', '/yes/1', shown, Origin=f'http://127.0.0.1:{self.port}')[0], 200)
        self.assertEqual(self.ask('POST', '/yes/1', shown)[0], 409)
        self.assertEqual(self.ask('GET', '/yes/1')[0], 404)
        self.assertEqual(self.ask('GET', '/../places.py')[0], 404)

    def test_never_returns_keys(self):
        for app, f in (('notion', {'key': 'SECRET1'}), ('telegram', {'key': 'SECRET2'}), ('wordpress', {'site': 'a.example.com', 'user': 'u', 'key': 'SECRET3'}), ('facebook', {'page': '9', 'key': 'SECRET4x'})):
            s, d = self.ask('POST', '/connect', json.dumps({'app': app, 'name': app, 'fields': f}))
            self.assertEqual((s, json.loads(d)), (200, {'open': ''}))
            self.assertNotIn(b'SECRET', d)
        s, d = self.ask('GET', '/list')
        self.assertEqual(s, 200)
        for bad in (b'SECRET', b'app-secret', b'fb-secret', b'rt-A', base64.b64encode(b'u:SECRET3')[:8]):
            self.assertNotIn(bad, d)
        self.assertEqual(len(json.loads(d)['accounts']), 8)

    def test_page_and_bad_requests(self):
        s, d = self.ask('GET', '/')
        self.assertEqual((s, d), (200, auto.PAGE.read_bytes().replace(b'__KEY__', self.srv.key.encode())))
        self.assertNotIn(b'__KEY__', d)
        self.assertNotIn(self.srv.key.encode(), self.ask('GET', '/list')[1])
        for body in ('[]', '{', '{"app":"nope"}', '{"app":"notion","name":"../../x","fields":{"key":"k"}}'):
            s, d = self.ask('POST', '/connect', body)
            self.assertEqual(s, 200)
            self.assertTrue(json.loads(d)['fault'])
        self.assertEqual(self.ask('POST', '/connect', 'x' * 65537)[0], 400)


class SecondAttack(Base):
    def app(self, **kw):
        return {'do': 'app', 'account': 'app', 'method': 'POST', 'path': 'x', 'ask': False, **kw}

    def test_public_taken_back_while_the_last_piece_was_cut(self):
        """The last piece broke off, so there is no video yet. The owner then changes public to private."""
        self.folder('up', self.yt(privacy='{meta.privacy}'))
        self.film(privacy='public')
        self.go()
        world.put = lambda n: CUT if n == 4 else None
        self.e.answer(1, 'yes')
        self.work()
        self.assertEqual(world.videos(), [])
        self.film(privacy='private')
        self.e.answer(1, 'again')
        self.work()
        self.assertEqual([s['meta']['status']['privacyStatus'] for s in world.videos()], ['private'])

    def test_second_tap_on_an_old_page_is_no_yes_to_the_next_question(self):
        """Two open pages, or a page up to 4 seconds old. The page must send along what it showed (here as "shown")."""
        world.api['/api/x'] = (200, {})
        self.by_hand(self.app(json='first', ask=True), self.app(json='second', ask=True))
        port = free_port()
        srv = auto.web(self.e, port)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close), self.addCleanup(srv.shutdown)
        shown = self.run1('asking')['note']
        for _ in range(2):
            c = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
            c.request('POST', '/yes/1', json.dumps({'shown': shown}), {'Content-Type': 'application/json', 'X-Auto-Key': srv.key, 'Cookie': srv.cookie})
            c.getresponse().read(), c.close()
            self.work()
        self.assertEqual([x[3] for x in world.log], [b'"first"'])

    def test_broken_details_corrected_and_again_sends_once(self):
        """README says: correct the file, then press again. But the corrected file also starts a run of its own."""
        world.api['/api/x'] = (200, {})
        self.folder('f', self.app(json='{meta.title}'))
        self.film()
        (self.drop / 'one.json').write_text('{"title": ')
        self.go()
        self.film()
        self.look()
        self.e.answer(1, 'again')
        self.work()
        self.assertEqual(len(world.log), 1, 'sent twice')

    def test_question_is_not_hidden_by_many_failures(self):
        self.by_hand(self.app(ask=True))
        for i in range(120):
            self.e.add('bad', {'steps': [{'do': 'program', 'args': []}]}, str(i), {})
        self.work()
        self.assertIn('asking', [r['state'] for r in self.e.listing()['runs']])

    def test_another_list_in_the_same_flow_starts_afresh(self):
        world.api['/api/a'], world.api['/api/b'] = (200, [{'id': 'a1'}]), (200, [{'id': 'b1'}, {'id': 'b2'}])
        t = datetime.now().astimezone()
        for i, path in enumerate('ab'):
            self.flow('n', {'app': {'account': 'app', 'path': path}}, {'do': 'program', 'args': ['x']})
            self.e.look(t + timedelta(minutes=5 * i))
        self.assertEqual(self.runs(), [])

    def test_get_to_a_webhook_waits(self):
        for base, path in (('https://hooks.zapier.com/', 'hooks/catch/1/abc/?title=hi'), ('https://maker.ifttt.com/', 'trigger/post/with/key/abc'), ('https://hook.eu1.make.com/', 'abc?text=hi')):
            with self.subTest(base):
                self.account('h', kind='app', base=base, headers={})
                self.assertTrue(auto.must_ask({'do': 'app'}, {'account': 'h', 'path': path}))

    def test_clock_was_years_ahead(self):
        world.api['/api/y'] = (503, b'')
        ahead = time.time() + 9e7
        self.e.add('g', {'steps': [{'do': 'app', 'account': 'app', 'path': 'y'}]}, 'x', {})
        with mock.patch.object(auto.time, 'time', lambda: ahead):
            self.e.work()
        self.run1('ready')
        world.api['/api/y'] = (200, {})
        self.e.work()
        self.assertEqual(self.run1()['state'], 'done', 'it waits for three years')

    def test_text_from_an_app_cannot_imitate_a_line(self):
        t = auto.describe({'do': 'youtube_upload'}, {'title': 'Nice\nprivacy: private', 'privacy': 'public'})
        self.assertNotIn('privacy: private', t.split('\n'))

    def test_details_of_another_film_with_the_same_name(self):
        world.api['/api/x'] = (400, b'no')
        self.folder('f', {'do': 'move', 'file': '{file}', 'to': '{folder}/done/{name}.mp4'}, self.app(json='{meta.title}'))
        self.film(title='first film')
        self.go()
        world.api['/api/x'] = (200, {})
        self.film('one', FILM * 2, title='second film')
        self.e.answer(1, 'again')
        self.work()
        self.assertEqual(json.loads(world.log[-1][3]), 'first film')

    def test_fixed_path_film_replaced_in_the_middle(self):
        """A daily flow with one fixed path: never half of the old film and half of the new one."""
        v = self.drop / 'v.mp4'
        v.write_bytes(FILM)
        world.put = lambda n: CUT if n == 2 else None
        self.by_hand(self.yt(video=str(v)), ctx={'meta': META})
        v.write_bytes(FILM[::-1])
        self.e.answer(1, 'again')
        self.work()
        self.assertTrue(all(s['got'] in (FILM, FILM[::-1]) for s in world.videos()), 'a mixture of two films was uploaded')


class Insta(Base):
    TOKEN = 'insta-SECRET-token'

    def setUp(self):
        super().setUp()
        world.owners[self.TOKEN] = ('17841', 'my.insta')
        self.account('ig', kind='instagram', instagram='17841', token=self.TOKEN, title='@my.insta')
        p = mock.patch.object(meta, 'probe', lambda path: None)  # the stand-in film is no real film
        p.start(), self.addCleanup(p.stop)

    def reel(self, **kw):
        return {'do': 'instagram_reel', 'account': 'ig', 'instagram': '17841', 'video': '{file}', 'caption': '{meta.cap}', 'ai_label': True, 'ask': False, **kw}

    def start(self, **kw):
        self.folder('r', self.reel(**kw))
        self.film(cap='Hello there #a')
        self.go()
        self.assertEqual(world.media, [])
        return self.run1('asking')

    def wait(self, times=1):
        for _ in range(times):
            self.e.q("UPDATE runs SET next=0 WHERE state='ready'")
            self.work()

    def published(self):
        return len(world.paths('POST', '/media_publish'))

    def test_whole_reel(self):
        note = self.start(cover_second=2.5)['note']  # asks although the flow says "ask": false
        for part in ('to: @my.insta (17841)', 'public', 'not checked, because ffprobe', 'caption: Hello there #a'):
            self.assertIn(part, note)
        self.assertEqual(world.log, [], 'something was sent before the yes')
        self.e.answer(1, 'yes')
        self.work()
        r = self.run1('done')
        self.assertEqual(r['note'], 'https://www.instagram.com/reel/0/')
        c, = world.reels.values()
        self.assertEqual(c['fields'], {'media_type': 'REELS', 'upload_type': 'resumable', 'caption': 'Hello there #a', 'share_to_feed': 'true', 'is_ai_generated': 'true', 'thumb_offset': '2500'})
        self.assertEqual(c['got'], FILM)
        heads = {k.lower(): v for k, v in c['heads'].items()}
        self.assertEqual((heads['authorization'], heads['offset'], heads['file_size']), ('OAuth ' + self.TOKEN, '0', str(len(FILM))))
        self.assertEqual(self.published(), 1)
        self.assertFalse([x[1] for x in world.log if self.TOKEN in x[1]], 'the token stood in an address')

    def test_answer_to_publish_lost(self):
        self.start()
        world.graph['media_publish'] = LOSE
        self.e.answer(1, 'yes')
        self.work()
        self.assertEqual(self.run1('ready')['n'], 0)
        self.e = auto.Engine()  # and the computer went off as well
        self.wait()
        self.run1('done')
        self.assertEqual((self.published(), len(world.media)), (1, 1))

    def test_killed_while_publishing(self):
        """The newest posts are read before anything else, and nothing is published from there."""
        self.start()
        world.graph['media_publish'] = LOSE
        self.e.answer(1, 'yes')
        self.work()
        self.e.q("UPDATE runs SET state='working', next=0")
        world.log.clear()
        self.e = auto.Engine()
        self.work()
        self.run1('done')
        self.assertEqual([x[1].split('?')[0] for x in world.log], ['/graph/17841', '/graph/7000', '/graph/17841/media'])  # the upload itself tells; a caption may be that of another video

    def test_publish_lost_for_good(self):
        self.start()
        world.graph['media_publish'] = 'quiet'
        self.e.answer(1, 'yes')
        self.work()
        self.wait(10)
        self.assertIn('Look there', self.run1('failed')['note'])
        self.e.answer(1, 'again')
        self.wait(10)
        self.run1('failed')
        self.assertEqual(self.published(), 1)
        world.graph.clear()
        self.assertTrue(self.e.answer(1, 'resend'))  # the owner looked: it is not there
        self.work()
        self.run1('done')
        self.assertEqual(len(world.media), 1)

    def test_resend_although_it_came_later(self):
        self.start()
        world.graph['media_publish'] = 'quiet'
        self.e.answer(1, 'yes')
        self.work()
        self.wait(10)
        world.graph.clear()
        world.media.append({'id': '1', 'caption': 'Hello  there #a\n', 'permalink': ''})
        self.e.answer(1, 'resend')
        self.work()
        self.assertIn('already on Instagram', self.run1('failed')['note'])
        self.assertEqual(self.published(), 1)

    def test_caption_changed_after_the_break(self):
        """It went out with the old caption, so the old caption is looked for."""
        self.start()
        world.graph['media_publish'] = LOSE
        self.e.answer(1, 'yes')
        self.work()
        self.film(cap='Another caption')
        self.e.answer(1, 'again')
        self.work()
        self.run1('done')
        self.assertEqual(len(world.media), 1)

    def test_published_but_not_in_the_list_yet(self):
        self.start()
        world.graph.update(media_publish=LOSE, media=lambda n: (200, {'data': []}) if world.media else None)
        self.e.answer(1, 'yes')
        self.work()
        self.wait()
        self.assertEqual(self.run1('done')['note'], 'https://www.instagram.com/my.insta/')
        self.assertEqual(len(world.media), 1)

    def test_upload_broken_off(self):
        for wrong in (CUT, LOSE, (500, {'debug_info': {'retriable': True, 'type': 'x', 'message': 'try again'}})):
            with self.subTest(wrong):
                world.clear()
                world.owners[self.TOKEN] = ('17841', 'my.insta')
                self.e.q('DELETE FROM runs'), self.e.q('DELETE FROM sent')
                self.start()
                world.graph['bytes'] = wrong
                self.e.answer(1, 'yes')
                self.work()
                self.run1('ready')
                world.graph.clear()
                self.wait()
                self.run1('done')
                self.assertEqual((len(world.reels), len(world.media), list(world.reels.values())[-1]['got']), (2, 1, FILM))

    def test_still_working_on_it(self):
        self.start()
        world.graph['state'] = (200, {'status_code': 'IN_PROGRESS'})
        self.e.answer(1, 'yes')
        self.work()
        self.wait(3)
        self.assertIn('preparing', self.run1('ready')['note'])
        self.assertEqual((len(world.reels), self.published()), (1, 0))
        world.graph['state'] = (200, {'status_code': 'EXPIRED'})
        self.wait()
        world.graph.clear()
        self.wait()
        self.run1('done')
        self.assertEqual((len(world.reels), len(world.media)), (2, 1))

    def test_bad_video_and_refusals(self):
        self.start()
        world.graph['state'] = (200, {'status_code': 'ERROR', 'status': 'Error: bad codec'})
        self.e.answer(1, 'yes')
        self.work()
        self.assertIn('bad codec', self.run1('failed')['note'])
        world.graph.clear()
        world.graph['media_publish'] = (400, {'error': {'message': 'no right', 'code': 10}})
        self.e.answer(1, 'again')
        self.work()
        self.assertIn('no right', self.run1('failed')['note'])
        for code, sub in ((9007, 0), (9, 2207042), (4, 0)):  # surely refused, so the same container may be published later
            world.graph['media_publish'] = (400, {'error': {'message': 'later', 'code': code, 'error_subcode': sub}})
            self.e.answer(1, 'again')
            self.work()
            self.assertNotIn('sending', self.run1('ready')['mem'])
        world.graph.clear()
        self.e.answer(1, 'again')
        self.work()
        self.run1('done')
        self.assertEqual(len(world.media), 1)

    def test_details_or_film_changed_while_waiting(self):
        """Every change is a new question, and the old upload is not used."""
        self.start()
        world.graph['state'] = (200, {'status_code': 'IN_PROGRESS'})
        self.e.answer(1, 'yes')
        self.work()
        self.run1('ready')
        self.film(cap='Better caption')
        self.e.answer(1, 'again')
        self.work()
        self.assertIn('Better caption', self.run1('asking')['note'])
        world.graph.clear()
        self.e.answer(1, 'yes')
        self.work()
        self.run1('done')
        self.assertEqual([m['caption'] for m in world.media], ['Better caption'])
        self.assertEqual(len(world.reels), 2)

    def test_film_replaced_while_waiting(self):
        v = self.drop / 'v.mp4'
        v.write_bytes(FILM)
        world.graph['state'] = (200, {'status_code': 'IN_PROGRESS'})
        self.by_hand(self.reel(video=str(v), caption='c'))
        self.e.answer(1, 'yes')
        self.work()
        v.write_bytes(FILM[::-1])
        world.graph.clear()
        self.wait()
        self.run1('asking')
        self.assertEqual(world.media, [])
        self.e.answer(1, 'yes')
        self.work()
        self.run1('done')
        self.assertEqual(list(world.reels.values())[-1]['got'], FILM[::-1])

    def test_film_replaced_during_the_upload(self):
        self.start()
        world.graph['bytes'] = lambda n: (self.drop / 'one.mp4').write_bytes(FILM * 2) and None
        self.e.answer(1, 'yes')
        self.work()
        self.assertIn('changed during', self.run1('failed')['note'])
        self.assertEqual(self.published(), 0)

    def test_wrong_account_sends_nothing(self):
        self.start(instagram='17842')
        self.e.answer(1, 'yes')
        self.work()
        self.assertIn('Wrong Instagram', self.run1('failed')['note'])
        world.owners[self.TOKEN] = ('555', 'another')
        self.by_hand(self.reel(video=str(self.drop / 'one.mp4'), caption='c'))
        self.e.answer(2, 'yes')
        self.work()
        self.assertEqual((self.runs()[-1]['state'], world.reels, world.media), ('failed', {}, []))

    def test_same_video_twice(self):
        self.start()
        self.e.answer(1, 'yes')
        self.work()
        self.by_hand(self.reel(video=str(self.drop / 'one.mp4'), caption='something else'))
        self.e.answer(2, 'yes')
        self.work()
        self.assertIn('not sent twice', self.runs()[-1]['note'])
        self.assertEqual(len(world.media), 1)

    def test_captions(self):
        good = ('Follow for more. #a #b #c #d #e', 'আজকের গল্প... কী হতো?', 'She left.In the end', 'a' * 2200, 'the secret subscribers')
        for c in good:
            self.assertEqual(meta.caption_faults(c), [], c)
        for c in ('', None, 5, '#a #b #c #d #e #f', 'see https://x.y', 'go to mysite.com now', 'youtu.be/abc', 'www.a.b', 'Subscribe!', 'সাবস্ক্রাইব করুন', 'a' * 2201, '😀' * 1101, ' '.join('@a' for _ in range(21)), '\ud83d'):
            self.assertTrue(meta.caption_faults(c), c)

    def test_shape(self):
        def info(w=1080, h=1920, sec='30', fps='30/1', codec='h264', turn=0, **sound):
            return {'format': {'duration': sec}, 'streams': [{'codec_type': 'video', 'codec_name': codec, 'width': w, 'height': h, 'avg_frame_rate': fps, 'side_data_list': [{'rotation': turn}]},
                                                            {'codec_type': 'audio', 'codec_name': 'aac', 'sample_rate': '48000', 'channels': 2, **sound}]}
        for good in (info(), info(w=1920, h=1080), info(fps='30000/1001'), info(w=2160, h=1080, turn=-90)):
            self.assertEqual(meta.reel_faults(good), [], good)
        for bad in ({}, info(sec='2'), info(sec='2400'), info(w=3840, h=2160), info(fps='12/1'), info(codec='vp9'), info(codec_name='mp3'), info(sample_rate='96000'), info(channels=6)):
            self.assertTrue(meta.reel_faults(bad), bad)

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'no ffmpeg here')
    def test_real_film(self):
        mock.patch.stopall()
        for size, sec, word in (('270x480', 4, None), ('480x270', 4, 'Not upright'), ('270x480', 1, '3 seconds')):
            f = self.drop / f'{size}-{sec}.mp4'
            subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', f'color=s={size}:r=30:d={sec}', '-pix_fmt', 'yuv420p', str(f)], check=True)
            fresh = subprocess.run([sys.executable, '-c', 'import sys,json;from pathlib import Path;import meta\np={"video":sys.argv[1],"caption":"c","ai_label":True}\n'
                                    'try: meta.check_reel(p)\nexcept meta.Stop as e: print(e)\nprint(*meta.remarks("instagram_reel",p,{}))', str(f)], capture_output=True, text=True, cwd=Path(auto.__file__).parent)
            self.assertEqual(fresh.returncode, 0, fresh.stderr)
            self.assertIn(word or f'{sec} seconds, {size}\n', fresh.stdout)
            self.assertEqual('a reel must be' in fresh.stdout, sec < 3)


class Names(Base):
    def test_name_is_read_back_and_shown(self):
        places.connect(self.data / 'accounts', auto.APPS['facebook'], 'page', {'page': '99', 'key': 'fb-secret'})
        world.owners['igtoken-long'] = ('17841', 'my.insta')
        places.connect(self.data / 'accounts', auto.APPS['instagram'], 'insta', {'instagram': '17841', 'key': 'igtoken-long'})
        got = {a['name']: (a['title'], a['id']) for a in self.e.listing()['accounts']}
        self.assertEqual((got['page'], got['insta']), (('My Page', '99'), ('@my.insta', '17841')))

    def test_token_of_another_account_is_not_saved(self):
        world.owners['person-token'] = ('1', 'A Person')
        for app, f in (('facebook', {'page': '99', 'key': 'person-token'}), ('instagram', {'instagram': '99', 'key': 'person-token'}), ('facebook', {'page': '9x', 'key': 'fb-secret'}), ('facebook', {'page': '৯৯', 'key': 'fb-secret'})):
            with self.assertRaises(Stop):
                places.connect(self.data / 'accounts', auto.APPS[app], 'bad', f)
        self.assertFalse((self.data / 'accounts' / 'bad.json').exists())

    def test_facebook_page_is_read_before_sending(self):
        world.owners['fb-secret'] = ('98', 'Other Page')
        self.folder('f', Facebook.step)
        self.film()
        self.go()
        self.assertIn('Other Page', self.run1('failed')['note'])
        self.assertEqual(world.posts, [])

    def test_token_repeated_by_meta_is_hidden(self):
        world.owners.clear()
        self.folder('f', Facebook.step)
        self.film()
        self.go()
        self.assertIn('[hidden]', self.run1('failed')['note'])
        self.assertNotIn(b'fb-secret', b''.join(f.read_bytes() for f in self.data.glob('auto.db*')))
        self.assertNotIn('fb-secret', json.dumps(self.e.listing()))

    def test_keys_go_to_no_new_address(self):
        """Another address by an environment variable works only for this computer itself."""
        for evil in ('https://evil.test', 'http://127.0.0.1.evil.test:80/', 'http://127.0.0.1@evil.test', 'http://127.0.0.1:80@evil.test/'):
            r = subprocess.run([sys.executable, '-c', 'import places, meta; print(places.GOOGLE, places.TOKEN, places.META, meta.GRAPH, meta.RUPLOAD)'], capture_output=True, text=True, cwd=Path(auto.__file__).parent,
                               env={**os.environ, **{k: evil for k in ('AUTO_GOOGLE', 'AUTO_TOKEN', 'AUTO_META', 'AUTO_GRAPH', 'AUTO_RUPLOAD')}})
            self.assertEqual([urllib.parse.urlsplit(u).hostname for u in r.stdout.split()], ['www.googleapis.com', 'oauth2.googleapis.com', 'graph.facebook.com', 'graph.facebook.com', 'rupload.facebook.com'])


class AllThree(Base):
    """The example flow itself, with the numbers of the stand-in accounts."""
    def setUp(self):
        super().setUp()
        world.owners['ig-secret'] = ('17841', 'my.insta')
        self.account('ig', kind='instagram', instagram='17841', token='ig-secret', title='@my.insta')
        p = mock.patch.object(meta, 'probe', lambda path: None)
        p.start(), self.addCleanup(p.stop)
        here = Path(auto.__file__).parent
        text = (here / 'flows' / 'all-three.json.example').read_text('utf-8')
        for a, b in (('~/auto-upload', str(self.drop)), ('my-channel', 'ytA'), ('UCUNPr5iDQXM-JN-wlFpcvtg', 'UC-A'), ('my-page', 'fb'), ('PAGE-NUMBER', '99'), ('my-insta', 'ig'), ('INSTAGRAM-NUMBER', '17841'), ('"on": false', '"on": true')):
            self.assertIn(a, text)
            text = text.replace(a, b)
        (self.flows / 'all.json').write_text(text, 'utf-8')
        self.meta = json.loads((here / 'video-details.json.example').read_text('utf-8'))

    def begin(self, **more):
        self.film(**{**self.meta, **more})
        self.go()
        return next(r for r in self.runs() if r['state'] == 'asking')

    def states(self):
        return {json.loads(r['steps'])[-1]['do']: r['state'] for r in self.runs()}

    def press(self, do, what):
        r = next(r for r in self.runs() if json.loads(r['steps'])[-1]['do'] == do)
        done = self.e.answer(r['id'], what)
        self.work()
        return done

    def sent(self):
        return len(world.videos()), len(world.posts), len(world.media)

    def test_one_yes_for_everything(self):
        q = self.begin()['note']
        self.assertEqual(self.sent(), (1, 0, 0))
        self.assertEqual(world.videos()[0]['meta']['status']['privacyStatus'], 'private')
        for part in ('https://youtu.be/vid0', '1. facebook_video', '2. instagram_reel', self.meta['facebook_caption'], self.meta['instagram_caption'], 'to: @my.insta (17841)', 'published: true'):
            self.assertIn(part, q)
        self.press('each', 'yes')
        self.assertEqual(self.states(), {'each': 'done', 'facebook_video': 'done', 'instagram_reel': 'done'})
        self.go()
        self.e = auto.Engine()
        self.go()
        self.assertEqual(self.sent(), (1, 1, 1))

    def test_no_means_nothing(self):
        self.begin()
        self.press('each', 'no')
        self.go()
        self.assertEqual(self.sent(), (1, 0, 0))

    def test_youtube_fails_the_others_go(self):
        world.upload_error = (403, {'error': {'message': 'not allowed'}})
        self.assertIn('not done yet, it is tried separately: 403  not allowed'.replace('  ', ' '), self.begin()['note'].replace('  ', ' '))
        self.press('each', 'yes')
        self.assertEqual(self.sent(), (0, 1, 1))
        world.upload_error = None
        self.press('youtube_upload', 'again')
        self.assertEqual(self.sent(), (1, 1, 1))
        self.assertEqual(set(self.states().values()), {'done'})

    def test_youtube_used_up_for_today(self):
        world.upload_error = (403, {'error': {'message': 'x', 'errors': [{'reason': 'quotaExceeded'}]}})
        self.begin()
        self.assertEqual(self.states(), {'each': 'asking', 'youtube_upload': 'ready'})
        world.upload_error = None
        self.e.q('UPDATE runs SET next=0')
        self.work()
        self.assertEqual(self.sent(), (1, 0, 0))

    def test_youtube_breaks_and_its_memory_goes_along(self):
        """The half upload goes on in its own run; the thumbnail problem does not upload a second video."""
        pic = self.drop / 't.jpg'
        pic.write_bytes(b'pic')
        world.thumb_error = (403, {'error': {'message': 'no thumbnails'}})
        self.begin(thumbnail=str(pic))
        self.assertEqual(self.states()['youtube_upload'], 'failed')
        world.thumb_error = None
        self.press('youtube_upload', 'again')
        self.press('each', 'yes')
        self.assertEqual((self.sent(), len(world.thumbs)), ((1, 1, 1), 1))

    def test_facebook_fails_instagram_goes(self):
        world.fb = LOSE
        self.begin()
        self.press('each', 'yes')
        self.assertEqual(self.states(), {'each': 'done', 'facebook_video': 'failed', 'instagram_reel': 'done'})
        world.fb = None
        self.press('facebook_video', 'again')  # unclear, so it does not go by itself
        self.assertEqual(self.sent(), (1, 1, 1))
        self.assertFalse(self.press('each', 'yes'))

    def test_instagram_fails_facebook_goes(self):
        world.graph['media'] = lambda n: (400, {'error': {'message': 'no', 'code': 10}})
        self.begin()
        self.press('each', 'yes')
        self.assertEqual(self.states(), {'each': 'done', 'facebook_video': 'done', 'instagram_reel': 'failed'})
        world.graph.clear()
        self.press('instagram_reel', 'again')
        self.assertEqual(self.sent(), (1, 1, 1))

    def test_one_part_cannot_go_yet(self):
        q = self.begin(instagram_caption='see my.com')
        self.assertIn('CANNOT GO YET', q['note'])
        self.press('each', 'yes')
        self.assertEqual(self.sent(), (1, 1, 0))
        time.sleep(0.01)
        self.film(**{**self.meta, 'instagram_caption': 'Now it is right'})
        self.press('instagram_reel', 'again')
        self.assertEqual(self.states()['instagram_reel'], 'asking')  # the owner has not seen this text yet
        self.press('instagram_reel', 'yes')
        self.assertEqual(self.sent(), (1, 1, 1))

    def test_details_changed_before_the_yes(self):
        self.begin()
        self.film(**{**self.meta, 'facebook_caption': 'Quite another text'})
        self.press('each', 'yes')
        self.assertEqual((self.states(), self.sent()), ({'each': 'asking'}, (1, 0, 0)))
        self.assertIn('Quite another text', self.run1()['note'])
        self.press('each', 'yes')
        self.assertEqual(self.sent(), (1, 1, 1))

    def test_film_replaced_after_the_yes(self):
        world.graph['me'] = CUT
        self.begin()
        self.press('each', 'yes')
        self.assertEqual(self.states()['facebook_video'], 'ready')
        (self.drop / 'one.mp4').write_bytes(FILM * 2)
        world.graph.clear()
        self.press('facebook_video', 'again')
        self.assertEqual((self.states()['facebook_video'], world.posts), ('failed', []))

    def test_power_goes_while_the_parts_are_made(self):
        self.begin()
        real, left = self.e.part, [1]

        def part(*a, **k):
            if not left[0]:
                raise RuntimeError('power')
            left[0] -= 1
            return real(*a, **k)
        with mock.patch.object(self.e, 'part', part):
            self.press('each', 'yes')
        self.assertEqual(len(self.runs()), 1, 'half of the parts were written down')
        self.press('each', 'again')
        self.assertEqual(self.sent(), (1, 1, 1))

    def test_mistakes_in_such_a_flow(self):
        ok, move = {'do': 'facebook_video'}, {'do': 'move'}
        faults = lambda *s: auto.flow_faults({'when': {'button': True}, 'steps': list(s)})
        self.assertEqual(faults({**ok, 'go_on': True}, {'do': 'each', 'steps': [ok]}), [])
        for bad in ([{'do': 'each', 'steps': [ok]}, move], [{'do': 'each'}], [{'do': 'each', 'steps': []}], [{'do': 'each', 'steps': [{'do': 'each', 'steps': [ok]}]}], [{'do': 'each', 'steps': ['x']}], [{**ok, 'go_on': True}, move]):
            self.assertTrue(faults(*bad), bad)


class Locks(Base):
    def test_own_keys_cannot_be_sent_away(self):
        key = self.data / 'accounts' / 'fb.json'
        world.api['/api/x'] = (200, {})
        (self.drop / 'soft.mp4').symlink_to(key)
        (self.drop / 'folder').symlink_to(self.data)
        os.link(key, self.drop / 'hard.mp4')
        ways = [key, self.drop / 'soft.mp4', self.drop / 'folder' / 'accounts' / 'fb.json', self.drop / '..' / 'data' / 'accounts' / 'fb.json', self.drop / 'hard.mp4', self.data / 'auto.db']
        for f in map(str, ways):
            for step in ({'do': 'app', 'account': 'app', 'method': 'POST', 'path': 'x', 'file': f, 'ask': False}, self.yt(video=f, title='t', description='', tags=[], made_for_kids=False, realistic_ai=True),
                         {**Facebook.step, 'video': f, 'title': ''}, {'do': 'instagram_reel', 'account': 'ig', 'instagram': '1', 'video': f, 'caption': 'c', 'ai_label': True},
                         {'do': 'move', 'file': f, 'to': str(self.drop / 'out')}, {'do': 'voice', 'script': f, 'to': str(self.drop / 'a.mp3')}, {'do': 'program', 'args': ['cat', f]}, {'do': 'program', 'args': ['cat', '--in=' + f]}):
                with self.subTest(step['do'], f=f):
                    r = self.by_hand(step)
                    self.assertEqual(r['state'], 'failed')
                    self.assertIn('No step may use it', r['note'])
        with self.assertRaisesRegex(Stop, 'No step'):
            places.app_call({'account': 'app', 'method': 'POST', 'path': 'x', 'file': str(key)}, {}, lambda m: None, self.data / 'accounts')
        self.assertEqual((world.log, world.posts), ([], []))
        (self.drop / 'fine.txt').write_text('1')
        self.assertEqual(self.by_hand({'do': 'app', 'account': 'app', 'method': 'POST', 'path': 'x', 'file': str(self.drop / 'fine.txt'), 'ask': False})['state'], 'done')

    def test_path_from_outside_waits(self):
        (self.drop / 'a.txt').write_text('1')
        world.api['/api/x'], world.api['/api/get'] = (200, {}), (200, {'where': str(self.drop / 'a.txt')})
        send = {'do': 'app', 'account': 'app', 'method': 'POST', 'path': 'x', 'ask': False}
        self.assertEqual(self.by_hand({**send, 'file': '{item.f}'}, ctx={'item': {'f': str(self.drop / 'a.txt')}})['state'], 'asking')
        self.assertEqual(self.by_hand({**send, 'file': str(self.drop) + '/{name}'}, ctx={'item': {}, 'name': 'a.txt'})['state'], 'asking')
        self.assertEqual(self.by_hand({'do': 'app', 'name': 'web', 'account': 'app', 'path': 'get'}, {**send, 'file': '{web.answer.where}'})['state'], 'asking')
        self.assertEqual(self.by_hand({'do': 'move', 'file': str(self.drop / 'a.txt'), 'to': '{item.f}'}, ctx={'item': {'f': '/tmp/x'}})['state'], 'asking')
        self.assertEqual(world.paths('POST', '/api/x'), [])
        self.assertEqual(self.by_hand({**send, 'file': '{file}'}, ctx={'file': str(self.drop / 'a.txt')})['state'], 'done')
        self.assertEqual(self.by_hand({'do': 'move', 'name': 'mv', 'file': str(self.drop / 'a.txt'), 'to': str(self.drop / 'b.txt')}, {**send, 'file': '{mv.file}'})['state'], 'done')

    def test_unknown_app_as_a_trigger(self):
        """Known to be reading only when the owner says so, and never for a webhook of a known sender."""
        self.account('mine', kind='app', base='https://api.mine.test/', headers={})
        with mock.patch.object(places, 'call', lambda *a, **k: (200, {}, b'[]')):
            for more, ok in (({}, False), ({'reads': True}, True), ({'reads': True, 'method': 'POST'}, False)):
                self.flow('n', {'app': {'account': 'mine', 'path': 'list', **more}}, {'do': 'program', 'args': ['x']})
                self.e.slots.clear()
                self.e.look()
                self.assertEqual(self.e.listing()['flows']['n']['faults'] == [], ok, more)

    def test_details_corrected_again_first_then_seen(self):
        world.api['/api/x'] = (200, {})
        self.folder('f', {'do': 'app', 'account': 'app', 'method': 'POST', 'path': 'x', 'json': '{meta.title}', 'ask': False})
        self.film()
        (self.drop / 'one.json').write_text('{"title": ')
        self.go()
        self.film()
        self.e.answer(1, 'again')
        self.work()
        self.go()
        self.run1('done')
        self.assertEqual(len(world.log), 1)

    def test_private_made_public_after_the_break(self):
        self.folder('up', self.yt(privacy='{meta.privacy}'))
        self.film(privacy='private')
        world.put = lambda n: CUT if n == 4 else None
        self.go()
        self.film(privacy='public')
        self.e.answer(1, 'again')
        self.work()
        self.assertIn('privacy: public', self.run1('asking')['note'])
        self.e.answer(1, 'yes')
        self.work()
        self.run1('done')
        self.assertEqual([(s['got'], s['meta']['status']['privacyStatus']) for s in world.videos()], [(FILM, 'public')])

    def test_film_rewritten_during_the_upload(self):
        v = self.drop / 'v.mp4'
        v.write_bytes(FILM)
        world.put = lambda n: v.write_bytes(FILM[::-1]) and None if n == 1 else None
        self.by_hand(self.yt(video=str(v)), ctx={'meta': META})
        self.assertIn('changed during', self.run1('failed')['note'])
        self.assertEqual(world.videos(), [])
        world.put = lambda n: None
        self.e.answer(1, 'again')
        self.work()
        self.assertEqual([s['got'] for s in world.videos()], [FILM[::-1]])

    def test_letters_that_turn_the_writing(self):
        for brk in ('\r', '\r\n', '\x0b', '\x85', '\u2028', '\u2029'):
            self.assertEqual(auto.quote(f'a{brk}privacy: private'), 'a\n    | privacy: private')
        self.assertEqual(auto.quote('a\u202eb'), 'a<U+202E>b')

    def test_odd_length_of_a_request(self):
        srv = auto.web(self.e, port := free_port())
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close), self.addCleanup(srv.shutdown)
        for size in ('²', '৫', '-1', '1_0', '+1', '9' * 5000):
            with socket.create_connection(('127.0.0.1', port), 5) as s, mock.patch.object(sys, 'stderr') as err:
                s.sendall(f'POST /yes/1 HTTP/1.0\r\nHost: 127.0.0.1:{port}\r\nX-Auto-Key: {srv.key}\r\nCookie: {srv.cookie}\r\nContent-Type: application/json\r\nContent-Length: {size}\r\n\r\n'.encode('latin-1' if size == '²' else 'utf-8'))
                got = b''
                while more := s.recv(4096):  # to the end: hanging up early makes a fault of its own
                    got += more
                self.assertIn(b' 400 ', got, size)
                self.assertNotIn('Traceback', str(err.write.call_args_list))

    def test_key_is_new_each_time_and_nowhere_else(self):
        keys = set()
        for _ in range(2):
            srv = auto.web(self.e, 0)
            keys.add(srv.key), srv.server_close()
        self.assertEqual(len(keys), 2)
        self.assertGreater(min(map(len, keys)), 40)
        self.assertFalse([k for k in keys if any(k.encode() in f.read_bytes() for f in self.data.rglob('*') if f.is_file())])

    @unittest.skipIf(os.name == 'nt', 'POSIX rights')
    def test_folder_closed_to_others(self):
        for f in (self.data, *self.data.rglob('*')):
            f.chmod(0o777)
        auto.Engine()
        self.assertEqual({f.stat().st_mode & 0o77 for f in (self.data, self.data / 'accounts', *(self.data / 'accounts').glob('*'))}, {0})

    def test_folder_closed_on_windows(self):
        """Only the commands are checked; no Windows was there."""
        did = []

        def run(args, **kw):
            did.append(args)
            return subprocess.CompletedProcess(args, 0, '"PC\\me","S-1-5-21-1-2-3-1001"\r\n')
        self.assertEqual(auto.only_owner(self.data, True, run), '')
        self.assertEqual(did[1][1:], [str(self.data), '/inheritance:r', '/grant:r', '*S-1-5-21-1-2-3-1001:(OI)(CI)F'])
        self.assertIn('could not', auto.only_owner(self.data, True, lambda a, **k: subprocess.CompletedProcess(a, 1, '')))
        self.assertIn('could not', auto.only_owner(self.data, True, mock.Mock(side_effect=FileNotFoundError())))


class Starters(Base):
    here = Path(auto.__file__).parent

    def test_every_step_is_registered_in_full(self):
        readme = (self.here / 'README.md').read_text('utf-8')
        for name, s in ((k, s) for k, s in auto.STEPS.items() if k not in auto.JOINED):
            with self.subTest(name):
                self.assertIn(s.out, ('public', 'sends', 'own'))
                self.assertTrue(s.fields)
                self.assertIn(f'`{name}`', readme)
                self.assertTrue(issubclass(globals()[s.test], unittest.TestCase))
                self.assertEqual(auto.flow_faults({'when': {'button': True}, 'steps': [{'do': name, **dict.fromkeys(s.fields, 'x')}]}), [])
                self.assertIn('not known: colour', auto.flow_faults({'when': {'button': True}, 'steps': [{'do': name, 'colour': 1}]})[0])

    @unittest.skipIf(os.name == 'nt', 'a shell')
    def test_start_sh(self):
        port, seen = free_port(), self.dir / 'seen'
        browser = self.dir / 'browser'
        browser.write_text(f'#!/bin/sh\necho "$1" > "{seen}"\n'), browser.chmod(0o755)
        p = subprocess.Popen(['sh', str(self.here / 'start.sh'), '--port', str(port)], cwd='/', stdout=open(out := self.dir / 'out', 'wb'), stderr=subprocess.STDOUT,
                             env={**os.environ, 'AUTO_DATA': str(self.dir / 'new'), 'AUTO_FLOWS': str(self.flows), 'BROWSER': str(browser), 'HOME': str(self.dir)})
        try:
            end = time.time() + 10
            while not (seen.exists() and seen.read_text()) and time.time() < end:
                time.sleep(0.05)
            door = self.dir / 'new' / 'open.html'
            self.assertEqual(seen.read_text().strip(), door.as_uri())  # no secret in a command line, which other users can read
            self.assertEqual(urllib.request.urlopen(re.search('http://127[^"]+', door.read_text())[0]).status, 200)
            seen.unlink()  # started again while it runs: only the page opens
            r = subprocess.run(['sh', str(self.here / 'start.sh'), '--port', str(port)], cwd='/', capture_output=True, text=True, timeout=10,
                               env={**os.environ, 'AUTO_DATA': str(self.dir / 'new'), 'AUTO_FLOWS': str(self.flows), 'BROWSER': str(browser), 'HOME': str(self.dir)})
            self.assertIn('already running', r.stderr)
            end = time.time() + 5
            while not seen.exists() and time.time() < end:
                time.sleep(0.05)
            self.assertEqual(seen.read_text().strip(), door.as_uri())
        finally:
            p.kill(), p.wait()
        said = out.read_bytes()
        secrets = [x.encode() for x in re.findall(r'once=([\w-]+)', door.read_text())]
        self.assertIn(b'open.html', said)
        self.assertFalse([x for x in secrets if x in said or b'once=' in said])

    @unittest.skipIf(os.name == 'nt', 'a shell')
    def test_start_sh_without_a_new_python(self):
        bin = self.dir / 'bin'
        bin.mkdir()
        for name in ('python3', 'python'):
            (bin / name).write_text('#!/bin/sh\nexit 1\n'), (bin / name).chmod(0o755)
        r = subprocess.run(['/bin/sh', str(self.here / 'start.sh')], capture_output=True, text=True, env={'PATH': f'{bin}:/usr/bin:/bin'})
        self.assertEqual((r.returncode, 'Python 3.11' in r.stdout), (1, True))

    def test_start_bat_is_written_for_windows(self):
        b = (self.here / 'start.bat').read_bytes()
        self.assertTrue(b.isascii())
        self.assertEqual(b.count(b'\n'), b.count(b'\r\n'))

    def test_every_app_has_what_the_page_needs(self):
        page = (self.here / 'page.html').read_text('utf-8')
        for k, a in auto.APPS.items():
            for field in a['ask']:
                self.assertRegex(page, rf'\b{field}:', k)


class Ground(Base):
    """Stage 0 of the plan: outside text, names, the door of the page, lists of several pages, and the hooks for other parts."""
    def tell(self, **kw):
        return {'do': 'app', 'account': 'app', 'method': 'POST', 'path': 'x', 'ask': False, **kw}

    def test_outside_text_in_a_command_or_address_always_asks(self):
        world.api['/api/x'] = world.api['/api/list'] = (200, {})
        item = {'item': {'t': 'hello'}, 'name': '7'}
        hook = {'do': 'message', 'url': 'https://hook.test/a', 'json': {}, 'ask': False}
        for step in ({'do': 'program', 'args': [sys.executable, '-c', 'print(1)', '{item.t}']}, {'do': 'program', 'args': [sys.executable, '-c', 'print(1)', 'x{name}'], 'ask': False},
                     self.tell(path='x/{item.t}'), self.tell(query={'q': ['{item.t}']}), {**self.tell(path='list', query={'q': '{item.t}'}), 'method': 'GET'}, {**hook, 'url': 'https://hook.test/a?x={item.t}'}):
            with self.subTest(step):
                self.assertEqual(self.by_hand(step, ctx=item)['state'], 'asking')
        out = {'do': 'program', 'name': 'গান', 'args': [sys.executable, '-c', 'print("x")']}
        self.assertEqual(self.by_hand(out, {'do': 'program', 'args': [sys.executable, '-c', 'print(1)', '{গান.text}']})['state'], 'asking')
        self.assertEqual(world.log, [])
        self.assertEqual(self.by_hand(self.tell(path='x', query={'q': '{meta.t}'}), ctx={'meta': {'t': 'own'}})['state'], 'done')
        self.assertEqual(self.by_hand(self.tell(json='{item.t}'), ctx=item)['state'], 'done')  # a harmless text, and the owner chose not to be asked

    def test_outside_text_never_decides_where_to(self):
        item, when = {'item': {'t': 'evil.test', 'm': 'DELETE'}}, {'app': {'account': 'app', 'path': 'l'}}
        msg = lambda url: {'do': 'message', 'url': url, 'json': {}}
        for bad in (msg('{item.t}'), msg('https://{item.t}/a'), msg('https://my{item.t}'), msg('https://x.test:{item.t}/a'), msg('https://x.test{item.t}/a'), msg('https://x.test\\{item.t}/a'), {'do': 'program', 'args': ['{item.t}', 'a']}, {'do': 'program', 'args': '{item.t}'},
                    self.tell(method='{item.m}'), self.tell(account='{item.t}'), self.yt(channel='{item.t}'), {**Facebook.step, 'page': '{item.t}'}):
            with self.subTest(bad):
                self.assertTrue(auto.flow_faults({'when': when, 'steps': [bad]}))
                self.assertTrue(auto.flow_faults({'when': when, 'steps': [{'do': 'each', 'steps': [bad]}]}))
                r = self.by_hand(bad, ctx=item)  # a run from before this check
                self.assertEqual((r['state'], 'not come from outside' in r['note']), ('failed', True), r['note'])
        for good in (msg('https://x.test/{item.t}'), msg('https://x.test?a={item.t}'), self.tell(path='{item.t}')):
            self.assertEqual(auto.flow_faults({'when': when, 'steps': [good]}), [])

    def test_outside_text_stays_one_piece_of_the_address(self):
        p = self.e.filled(self.tell(path='pages/{item.t}/x?a={item.t}&b={meta.u}'), {'item': {'t': '../a?b=1&c#d{item.z}'}, 'meta': {'u': 'a/b'}})
        self.assertEqual(p['path'], 'pages/..%2Fa%3Fb%3D1%26c%23d%7Bitem.z%7D/x?a=..%2Fa%3Fb%3D1%26c%23d%7Bitem.z%7D&b=a/b')
        with self.assertRaisesRegex(Stop, 'path is not valid'):
            places.app_request({'base': 'https://a.test/'}, p)

    def test_reserved_names(self):
        ok = {'do': 'program', 'args': ['x']}
        faults = lambda *names: auto.flow_faults({'when': {'button': True}, 'steps': [{**ok, 'name': n} for n in names]})
        for good in ('yt', 'my-not'[:2], 'গান', 'a_1', ''):
            self.assertEqual(faults(good), [], good)
        for bad in (*auto.BUILT_IN, '1', '২', '_own', 'a.b', 'a b', '{x}', 5, ['x']):
            self.assertTrue(faults(bad), bad)
        self.assertIn('choose another', faults('meta')[0])
        self.assertIn('stands twice', faults('a', 'a')[0])
        self.assertIn('choose another', auto.flow_faults({'when': {'button': True}, 'steps': [{'do': 'each', 'steps': [{**ok, 'name': 'file'}]}]})[0])

    def test_older_run_with_a_reserved_name(self):
        """It was begun before this check. The program must not become "meta", nor "file"."""
        r = self.by_hand({'do': 'program', 'name': 'meta', 'args': [sys.executable, '-c', 'print(1)']}, ctx={'meta': {'title': 'own'}})
        self.assertEqual((r['state'], json.loads(r['ctx'])['meta']), ('done', {'title': 'own'}))

    def test_name_taken_over_by_outside_text(self):
        """{mv.file} is the owner's own only as long as the move made it."""
        own = auto.own_names([{'do': 'move', 'name': 'mv'}, {'do': 'app', 'name': 'mv'}], {})
        self.assertNotIn('mv', own)
        self.assertIn('1', own)

    # ---- the door

    def door(self):
        self.srv = auto.web(self.e, free_port())
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close), self.addCleanup(self.srv.shutdown)
        return self.srv

    def ask(self, method, path, body=None, **heads):
        c = http.client.HTTPConnection('127.0.0.1', self.srv.server_port, timeout=5)
        try:
            c.request(method, path, body, {k.replace('_', '-'): v for k, v in heads.items()})
            r = c.getresponse()
            return r.status, r.read().decode(), r.headers
        finally:
            c.close()

    def link(self):
        return '/open?' + re.search(r'/open\?([\w=-]+)', (self.data / 'open.html').read_text())[1]

    def test_page_only_by_the_link(self):
        srv = self.door()
        name = srv.cookie.partition('=')[0]
        for path in ('/', '/list', '/build', '/x', '/open?once=', '/open?once=None', '/open'):
            for more in ({}, {'Cookie': f'{name}=x'}, {'Cookie': f'{name}='}, {'Cookie': 'auto1=' + srv.cookie.partition('=')[2]}, {'X_Auto_Key': srv.key}):
                s, text, heads = self.ask('GET', path, **more)
                self.assertEqual((s, 'start.bat' in text, heads['Set-Cookie']), (200 if path == '/' else 403, True, None), (path, more))
                self.assertFalse(srv.key in text or srv.cookie.partition('=')[2] in text)
        self.assertEqual(self.ask('POST', '/connect', '{}', X_Auto_Key=srv.key, Content_Type='application/json')[0], 403)
        srv.invite()
        link = self.link()
        self.assertEqual(self.ask('GET', link, Origin='http://evil.test')[0], 403)
        s, text, heads = self.ask('GET', link)
        self.assertEqual((s, heads['Set-Cookie']), (200, srv.cookie + '; HttpOnly; SameSite=Strict; Path=/'))
        self.assertNotIn(srv.key, text)
        self.assertEqual(self.ask('GET', link)[0], 403, 'the link worked twice')
        self.assertNotEqual(self.link(), link)
        self.assertIn(srv.key, self.ask('GET', '/', Cookie='a=b; ' + srv.cookie)[1])
        self.assertEqual(self.ask('GET', '/', Cookie=srv.cookie, Origin='http://evil.test')[0], 403)
        self.assertEqual(self.ask('POST', '/connect', '{}', Cookie=srv.cookie, Content_Type='application/json')[0], 403)  # the cookie alone presses no button
        self.assertEqual(self.ask('GET', self.link())[0], 200)
        if os.name != 'nt':
            self.assertEqual((self.data / 'open.html').stat().st_mode & 0o77, 0)

    def test_link_used_at_the_same_moment(self):
        srv = self.door()
        srv.invite()
        srv.invite = lambda: None  # no new link, which would end the old one anyway
        link, got = self.link(), []
        t = [threading.Thread(target=lambda: got.append(self.ask('GET', link)[0])) for _ in range(8)]
        [x.start() for x in t], [x.join() for x in t]
        self.assertEqual(sorted(got), [200] + [403] * 7)

    # ---- lists of several pages

    def test_more_new_things_than_one_look_reads(self):
        got = {'results': [{'id': 1}], 'has_more': True}
        world.api['/api/l'] = lambda n: (200, got)
        self.flow('n', {'app': {'account': 'app', 'path': 'l'}, 'list': 'results'}, {'do': 'program', 'args': [sys.executable, '-c', '1']})
        t, tick = datetime.now().astimezone(), iter(range(0, 1000, 5))

        def look(**new):
            got.update(new)
            self.e.look(t + timedelta(minutes=next(tick)))
            f = self.e.listing()['flows']['n']
            return bool(f['missed']), f['pages']
        self.assertEqual(look(), (False, True))
        self.assertEqual(look(results=[{'id': 2}, {'id': 1}]), (False, True))
        self.assertEqual(look(results=[{'id': 5}, {'id': 4}], has_more=False), (False, False))  # all of them are here
        self.assertEqual(look(results=[{'id': 9}, {'id': 8}], has_more=True), (True, True))
        self.e = auto.Engine()
        self.assertEqual(look(results=[{'id': 9}]), (True, True))  # it stays on the page
        self.assertEqual(len(self.runs()), 5)

    def test_who_says_that_there_is_more(self):
        for out, heads, url, more in (({'has_more': True}, {}, '', True), ({'next_cursor': None}, {}, '', False), ({'response_metadata': {'next_cursor': 'x'}}, {}, '', True), ({'response_metadata': {'next_cursor': ''}}, {}, '', False),
                                      ([], {'Link': '<https://a>; rel="next"'}, '', True), ([], {}, 'https://api.github.com/x', False), ({'offset': 'x'}, {}, '', True), ({}, {}, 'https://api.airtable.com/v0/', False), ([], {}, 'https://a.test/', None)):
            self.assertEqual(places.more_pages(out, heads, url), more, (out, heads, url))

    # ---- the hooks

    def part(self, fields='x', **do):
        """A stand-in for logic.py."""
        import collections
        import types
        kind = collections.namedtuple('Step', 'run fields out test check repeat shared missing')
        m = types.ModuleType('part')
        m.__dict__.update(Stop=collections.namedtuple('Stop', 'reason'), Later=collections.namedtuple('Later', 'until note', defaults=['']), Wrong=type('Wrong', (Exception,), {}), MISSING=object(),
                                  Box=collections.namedtuple('Box', 'mem run step now db'), faults=lambda s: [] if 'bad' not in s else ['ভুল'])
        m.STEPS = {k: kind(f(m) if f.__code__.co_argcount == 1 else f, {fields: 1}, 'own', 'X', lambda p: None, 'once' not in k, 'shared' in k, True) for k, f in do.items()}
        for d in (auto.STEPS, auto.JOINED):
            x = mock.patch.dict(d)
            x.start(), self.addCleanup(x.stop)
        auto.join_steps(m)
        return m

    def test_stop_and_wrong_of_a_part(self):
        m = self.part(halt=lambda p, c, b: m.Stop('শর্ত মেলেনি'), odd=lambda p, c, b: 1 / 0, wrong=lambda p, c, b: exec('raise E("লেখা নেই")', {'E': m.Wrong}), plain=lambda p, c, b: {'got': p['x'] is m.MISSING, 'text': c['meta']['a']})
        for do, state, note in (('halt', 'stopped', 'শর্ত মেলেনি'), ('wrong', 'failed', 'লেখা নেই'), ('odd', 'failed', 'Unexpected: ZeroDivisionError: division by zero')):
            r = self.by_hand({'do': do}, {'do': 'program', 'args': ['x']})
            self.assertEqual((r['state'], r['note'], r['n']), (state, note, 0))
        r = self.by_hand({'do': 'plain', 'name': 'a', 'x': '{meta.none}'}, ctx={'meta': {'a': 5}})
        self.assertEqual((r['state'], json.loads(r['ctx'])['a']), ('done', {'got': True, 'text': 5}))
        self.assertIn('ভুল', auto.flow_faults({'when': {'button': True}, 'steps': [{'do': 'halt', 'bad': 1}]})[0])
        self.assertEqual(self.by_hand({'do': 'plain', 'x': 1, 'ask': True}, ctx={'meta': {'a': 1}})['state'], 'asking')

    def test_long_wait(self):
        """Ten days: it survives restarts, is no try, and the clock of the run is not taken for a wrong one."""
        now, real = [time.time()], auto.time.time
        def rest(p, c, box):
            looks.append(box.now)
            end = box.mem.setdefault('end', box.now + 10 * 86400)
            return {} if box.now >= end else m.Later(end, 'অপেক্ষা চলছে')
        looks, m = [], self.part(rest=rest)
        with mock.patch.object(auto.time, 'time', lambda: now[0]):
            self.e.add('w', {'steps': [{'do': 'rest'}]}, 'x', {})
            self.e.work(), self.e.work(), self.e.work()
            self.assertEqual(len(looks), 1, 'it did not wait')
            r = self.run1('ready')
            self.assertEqual((r['tries'], r['note']), (0, 'অপেক্ষা চলছে'))
            start = now[0]
            while now[0] < start + 10 * 86400 - 3600:
                now[0] += 3600
                self.e = auto.Engine()
                self.e.work()
                self.assertEqual(self.run1('ready')['tries'], 0)
            self.assertLess(len(looks), 50)
            now[0] += 3600
            self.e.work()
            self.run1('done')
        self.assertIs(auto.time.time, real)

    def test_wait_until_the_past_does_not_spin(self):
        looks, m = [], self.part(rest=lambda p, c, b: looks.append(1) or m.Later(0))
        self.e.add('w', {'steps': [{'do': 'rest'}]}, 'x', {})
        for _ in range(5):
            self.e.work()
        self.assertEqual(len(looks), 1)

    def test_shared_step_is_whole_or_nothing(self):
        def write(p, c, box):
            self.assertTrue(box.db.in_transaction)
            box.db.execute('CREATE TABLE IF NOT EXISTS t(run TEXT, step TEXT)')
            box.db.execute('INSERT INTO t VALUES(?,?)', (box.run, str(box.step)))
            return {}
        self.part(shared=write)
        with mock.patch.object(self.e, 'finish', side_effect=RuntimeError('power')):
            self.by_hand({'do': 'shared'})
        self.assertEqual(self.e.q("SELECT 1 FROM sqlite_master WHERE name='t'"), [])
        self.e.answer(1, 'again')
        self.work()
        self.assertEqual(len(self.e.q('SELECT * FROM t')), 1)
        self.run1('done')

    def test_step_that_may_not_be_repeated(self):
        did = []
        self.part(once=lambda p, c, b: did.append(1) or {})
        self.e.add('k', {'steps': [{'do': 'once'}]}, 'x', {})
        self.e.q("UPDATE runs SET mem='{\"sending\": true}'")
        self.work()
        self.assertEqual((self.run1('failed')['n'], did), (0, []))
        self.e.answer(1, 'resend')
        self.work()
        self.assertEqual((self.run1('done')['n'], did), (1, [1]))

    def test_same_name_of_two_steps_is_refused(self):
        with self.assertRaises(ValueError):
            self.part(move=lambda p, c, b: {})
        self.assertIs(auto.STEPS['move'].run, auto.move_file)

    def test_builder_gets_its_requests(self):
        srv, got = self.door(), []

        def handle(tool, engine, method, path, body, key):
            got.append((tool is auto, engine is self.e, method, path, body, key == srv.key))
            return {'/build': (200, 'text/html', b'page'), '/build/save': (409, 'application/json', b'{}'), '/build/odd': None}.get(path) if path != '/build/fault' else 1 / 0
        with mock.patch.object(auto, 'build', mock.Mock(handle=handle, PAGE=__file__)):
            self.assertEqual(self.ask('GET', '/build')[0], 403)
            self.assertEqual(self.ask('POST', '/build/save', '{}', Cookie=srv.cookie, Content_Type='application/json')[0], 403)
            self.assertEqual(self.ask('GET', '/build', Cookie=srv.cookie, Origin='http://evil.test')[0], 403)
            self.assertEqual(got, [])
            self.assertEqual(self.ask('GET', '/build?x=1', Cookie=srv.cookie)[:2], (200, 'page'))
            self.assertEqual(self.ask('POST', '/build/save', '{"a":1}', Cookie=srv.cookie, X_Auto_Key=srv.key, Content_Type='application/json')[0], 409)
            self.assertEqual(got, [(True, True, 'GET', '/build', b'', True), (True, True, 'POST', '/build/save', b'{"a":1}', True)])
            self.assertEqual([self.ask('GET', p, Cookie=srv.cookie)[0] for p in ('/build/odd', '/build/fault', '/builder')], [404, 500, 404])
            self.assertTrue(self.e.listing()['builder'])
        with mock.patch.object(auto, 'build', None):
            self.assertEqual(self.ask('GET', '/build', Cookie=srv.cookie)[0], 404)
            self.assertFalse(self.e.listing()['builder'])

    def test_works_without_the_other_parts_and_with_broken_ones(self):
        here, alone = Path(auto.__file__).parent, self.dir / 'alone'
        alone.mkdir()
        for f in ('auto.py', 'places.py', 'meta.py', 'bangla.py', 'page.html', 'apps.json'):
            shutil.copy(here / f, alone)
        look = lambda: subprocess.run([sys.executable, '-B', '-c', 'import auto, json; e = auto.Engine(); print(json.dumps([sorted(auto.STEPS), e.warning, e.listing()["builder"]]))'], capture_output=True, text=True, cwd=alone,
                                      env={**os.environ, 'AUTO_DATA': str(alone / 'd'), 'AUTO_FLOWS': str(alone / 'f')})
        own = sorted(k for k in auto.STEPS if k not in auto.JOINED)
        self.assertEqual(json.loads(look().stdout), [own, '', False])
        (alone / 'logic.py').write_text('def (')
        (alone / 'build.py').write_text('import nothing_such')
        steps, warning, builder = json.loads(look().stdout)
        self.assertEqual((steps, 'logic.py' in warning, 'build.py' in warning, builder), (own, True, True, False))

    @unittest.skipUnless('table' in auto.JOINED, 'no logic.py')
    def test_table_and_a_computer_that_goes_off(self):
        """Killed inside the step, just before it is all written down, just after, and at the very end: one row, never none and never two."""
        code = """if 1:
            import os, sys
            import auto
            where, real, n = sys.argv[1], auto.Engine.finish, [0]
            def finish(self, r, step, ctx, out):
                if where == 'before' and step['do'] == 'table':
                    os._exit(7)
                real(self, r, step, ctx, out)
                if where == 'inside' and step['do'] == 'table':
                    os._exit(7)  # all written, but the transaction is still open
            auto.Engine.finish = finish
            together = auto.Engine.joined
            def joined(self, r, step, *a):
                together(self, r, step, *a)
                if where == 'after' and step['do'] == 'table':
                    os._exit(7)
            auto.Engine.joined = joined
            e = auto.Engine()
            e.work(), e.work(), e.work()"""
        for where in ('before', 'inside', 'after'):
            self.e.add(where, {'steps': [{'do': 'table', 'action': 'add', 'table': 't', 'row': {'a': where}}, {'do': 'filter', 'rules': [{'value': 'x', 'is': 'equals', 'with': 'x'}]}]}, where, {})
            p = subprocess.run([sys.executable, '-B', '-c', code, where], cwd=Path(auto.__file__).parent, env={**os.environ, 'AUTO_DATA': str(self.data), 'AUTO_FLOWS': str(self.flows)}, capture_output=True, text=True)
            self.assertEqual(p.returncode, 7, p.stderr)
            self.assertEqual(len(self.e.q('SELECT 1 FROM table_rows WHERE cells LIKE ?', f'%{where}%')), 1 if where == 'after' else 0)
            self.e = auto.Engine()
            self.work()
            self.assertEqual(len(self.e.q('SELECT 1 FROM table_rows WHERE cells LIKE ?', f'%{where}%')), 1)
        self.assertEqual({r['state'] for r in self.runs()}, {'done'})

    @unittest.skipUnless('wait' in auto.JOINED, 'no logic.py')
    def test_real_wait_over_restarts_and_clock_jumps(self):
        now = [time.time()]
        with mock.patch.object(auto.time, 'time', lambda: now[0]):
            def turn(hours):
                now[0] += hours * 3600
                self.e = auto.Engine()
                for _ in range(4):
                    self.e.work()
                return self.run1()
            self.e.add('w', {'steps': [{'do': 'wait', 'for': '5 hours'}]}, 'x', {})
            self.assertEqual(turn(0)['state'], 'ready')
            self.assertEqual(turn(1)['state'], 'ready')
            self.assertEqual(turn(24 * 365)['state'], 'ready', 'one wrong look at the clock ended the wait')
            self.assertEqual(turn(-24 * 365)['state'], 'ready')
            for _ in range(12):
                r = turn(1)
            self.assertEqual((r['state'], r['tries']), ('done', 0), r['note'])

    @unittest.skipUnless('table' in auto.JOINED, 'no logic.py')
    def test_table_for_a_spreadsheet(self):
        self.by_hand({'do': 'table', 'action': 'add', 'table': 'আমার খাতা', 'row': {'নাম': '=1+1'}})
        srv, path = self.door(), '/table/' + urllib.parse.quote('আমার খাতা')
        self.assertEqual(self.e.listing()['tables'], [{'name': 'আমার খাতা', 'rows': 1}])
        self.assertEqual(self.ask('GET', path)[0], 403)
        self.assertEqual(self.ask('GET', path, Cookie=srv.cookie, Origin='http://evil.test')[0], 403)
        s, text, heads = self.ask('GET', path, Cookie=srv.cookie)
        self.assertEqual((s, heads['Content-Type'].split(';')[0], heads['Content-Disposition']), (200, 'text/csv', 'attachment; filename="table.csv"'))
        self.assertIn('নাম', text)
        self.assertNotIn('"=1+1"', text)
        for bad in ('/table/', '/table/none', '/table/..%2Fauto.db', "/table/x'%20OR%201=1", '/table/%ff%00'):
            self.assertEqual(self.ask('GET', bad, Cookie=srv.cookie)[0], 404, bad)

    @unittest.skipUnless('wait' in auto.JOINED, 'no logic.py')
    def test_with_the_real_logic(self):
        steps = [{'do': 'filter', 'rules': [{'value': '{meta.title}', 'is': 'contains', 'with': 'গান'}]}, {'do': 'format', 'name': 'f', 'action': 'trim', 'value': '{meta.title}'}, {'do': 'table', 'action': 'add', 'table': 'গান', 'row': {'নাম': '{f.text}'}},
                 {'do': 'wait', 'for': '2 ঘণ্টা'}]
        self.assertEqual(auto.flow_faults({'when': {'button': True}, 'steps': steps}), [])
        self.assertEqual(self.by_hand(*steps, ctx={'meta': {'title': 'গল্প'}})['state'], 'stopped')
        r = self.by_hand(*steps, ctx={'meta': {'title': ' গান '}})
        self.assertEqual((r['state'], r['n'], r['tries']), ('ready', 3, 0), r['note'])
        self.assertEqual(len(self.e.q('SELECT * FROM table_rows')), 1)


class Attack3(Base):
    """What the third attack did not try itself. Its own tests are in test_attack3.py."""
    def test_every_message_has_bengali(self):
        import ast
        import bangla

        def text(n):
            if isinstance(n, ast.Constant) and isinstance(n.value, str):
                return n.value
            if isinstance(n, ast.JoinedStr):
                return ''.join(v.value if isinstance(v, ast.Constant) else text(v.value) if ast.unparse(v.value) == 'look' else '7' for v in n.values)
            if isinstance(n, ast.Name) and n.id == 'CHANGED':
                return places.CHANGED
            if isinstance(n, ast.Name) and n.id == 'look':
                return 'It may have arrived already. Look there before sending it again.'
            if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
                return (text(n.left) or 'x') + (text(n.right) or 'x')
        seen = 0
        for f in ('auto', 'places', 'meta'):
            for n in ast.walk(ast.parse((Path(auto.__file__).parent / f'{f}.py').read_text('utf-8'))):
                if isinstance(n, ast.Call) and ast.unparse(n.func) in ('Stop', 'Later', 'places.Later', 'bad.append') and n.args:
                    t = text(n.args[0])
                    if t and re.search('[a-z]{3}', t):
                        seen += 1
                        with self.subTest(t):
                            self.assertRegex(bangla.one(t), '[\u0980-\u09ff]', t)
        self.assertGreater(seen, 90)
        self.assertEqual(bangla.bengali('আপনি না বলেছেন'), 'আপনি না বলেছেন')
        self.assertIn('bad request 7', bangla.bengali('400 bad request 7'))
        self.assertEqual(bangla.question('to: a\ncaption: One yes for all of this:\n    | to: b'), 'যাবে এখানে: a\ncaption: One yes for all of this:\n    | to: b')

    def test_old_films_are_asked_about(self):
        self.film('old')
        time.sleep(.02)
        shutil.rmtree(self.data)
        for who in 'AB':
            self.account('yt' + who, kind='youtube', client_id='c', client_secret='s', refresh_token='rt-' + who, base=None, channel='UC-' + who)
        self.e = auto.Engine()
        self.folder()
        self.film('new', FILM[::-1])
        self.go()
        r = {json.loads(x['ctx'])['name']: x for x in self.runs()}
        self.assertEqual((r['old']['state'], r['new']['state'], len(world.videos())), ('asking', 'done', 1))
        self.assertIn('আগে থেকেই ফোল্ডারে ছিল', r['old']['note'])
        self.e = auto.Engine()
        self.go()
        self.assertEqual(len(world.videos()), 1)
        self.e.answer(r['old']['id'], 'yes', r['old']['note'])
        self.work()
        self.assertEqual(len(world.videos()), 2)

    def test_older_list_is_no_new_list(self):
        """An update keeps private/. What came while the tool was off goes as before."""
        self.e.q('DROP TABLE born')
        self.folder()
        self.film()
        time.sleep(.02)
        self.e = auto.Engine()
        self.go()
        self.run1('done')

    def test_film_given_out_only_as_approved(self):
        import hashlib
        p = self.drop / 'f.mp4'
        p.write_bytes(FILM)
        want = hashlib.sha256(FILM).hexdigest()
        with places.Film(p, want) as f:
            self.assertEqual(b''.join(f), FILM)
            self.assertEqual(f.read(3000, 1000), FILM[3000:4000])  # a resumed upload
            self.assertEqual(f.read(4000, 1000), FILM[4000:])
        with places.Film(p, 'other') as f:
            self.assertEqual(f.read(0, 4000), FILM[:4000])
            self.assertRaises(Stop, f.read, 4000, 1000)
        st = p.stat()
        p.write_bytes(FILM[:-1] + b'x')  # as long, and with the old time: only the sum tells
        os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns))
        with places.Film(p, want, [st.st_size, st.st_mtime_ns]) as f:
            self.assertRaises(Stop, list, f)
        p.write_bytes(FILM)
        with places.Film(p, want) as f:
            p.with_suffix('.x').write_bytes(FILM[::-1])
            os.replace(p.with_suffix('.x'), p)
            self.assertRaises(Stop, list, f)

    def test_upload_address(self):
        with mock.patch.object(places, 'GOOGLE', 'https://www.googleapis.com'):
            for good in ('https://www.googleapis.com/upload/youtube/v3/videos?upload_id=x', 'https://youtube.googleapis.com/x', 'https://googleapis.com:443/x'):
                self.assertEqual(places.upload_address(good), good)
            for bad in ('http://www.googleapis.com/x', 'https://googleapis.com.evil.test/x', 'https://evil.test/googleapis.com/', 'https://a@evil.test/', 'https://evilgoogleapis.com/', 'https://www.googleapis.com@evil.test/', 'https://www.googleapis.com\\@evil.test/',
                        'https://www.googleapis.com:8443/', HOME + '/x', '/x', ''):
                self.assertRaises(Stop, places.upload_address, bad)

    def test_refused_or_unclear(self):
        say = lambda **e: json.dumps({'error': e}).encode()
        self.assertEqual([places.refused(s, d) for s, d in ((400, say(code=100)), (400, b'x'), (401, b''), (429, b''), (400, say(code=1)), (400, say(code=2)), (403, say(code=5, is_transient=True)), (408, b''), (500, b''), (302, b''))],
                         [True] * 4 + [False] * 6)

    def test_wrong_numbers_are_told_before_a_film_comes(self):
        self.folder('up', self.yt(channel='UC-X'), {**Facebook.step, 'page': 'PAGE-NUMBER'}, self.yt(account='none', name='n2'))
        n = self.e.listing()['flows']['up']['notes']
        self.assertEqual(len(n), 3)
        self.assertIn('PAGE-NUMBER', n[1])
        self.assertIn('জোড়া হয়নি', n[2])

    def test_only_the_address_is_taken_from_a_corrected_flow(self):
        self.folder('up', self.yt(account='none', privacy='private'))
        self.film()
        self.go()
        self.run1('failed')
        self.folder('up', self.yt(privacy='public', title='Other'))
        self.e.answer(1, 'again')
        self.work()
        s, = world.videos()
        self.assertEqual((s['meta']['status']['privacyStatus'], s['meta']['snippet']['title']), ('private', META['title']))

    def test_progress_while_a_film_is_read(self):
        seen, real = [], auto.hashlib.sha256
        p = self.drop / 'big.mp4'
        with open(p, 'wb') as f:
            f.truncate(80 << 20)
        self.e.beat = 0

        class Sum:
            def __init__(s):
                s.h = real()

            def update(s, b):
                s.h.update(b)
                seen.append((self.e.listing()['reading'], self.e.listing()['beat']))

            def hexdigest(s):
                return s.h.hexdigest()
        with mock.patch.object(auto.hashlib, 'sha256', Sum):
            auto.digest(p)
        self.assertEqual((seen[-1][0][0]['name'], seen[-1][0][0]['percent']), ('big.mp4', 95))
        self.assertGreater(seen[-1][1], time.time() - 5)
        self.assertEqual(self.e.listing()['reading'], [])


class Attack4(AllThree):
    """What the fourth attack found. Each of these failed before the repair."""
    def asking(self):
        return [r for r in self.runs() if r['state'] == 'asking']

    def say(self, what, r=None):
        r = r or self.asking()[0]
        done = self.e.answer(r['id'], what, r['note'])
        self.work()
        return done

    # ---- 1: another copy of the list

    def copied(self, to):
        self.e.q('PRAGMA wal_checkpoint(TRUNCATE)')
        shutil.copytree(self.data, to)
        return to

    def open(self, data):
        auto.DATA = self.data = data
        self.e = auto.Engine()
        self.look()
        self.e.work()

    def test_copied_folder_asks_first(self):
        """In both directions: the copy when it is opened, and then the old one."""
        old, self.meta['facebook_caption'] = self.data, 'x'
        self.film('first', FILM[::-1], **self.meta), self.go()
        new = self.copied(self.dir / 'new')
        self.open(new)
        self.film(**self.meta), self.look(), self.e.work()
        self.assertEqual(len(world.videos()), 1)
        said = self.e.listing()
        self.assertIn(str(old), said['moved'])
        self.assertFalse(self.e.here('another text'))
        self.assertTrue(self.e.here(said['moved']))
        self.assertEqual(self.e.listing()['halted'], '')
        self.look(), self.work()
        r = next(r for r in self.asking() if json.loads(r['ctx'])['name'] == 'one')
        self.assertIn('আগে থেকেই ফোল্ডারে ছিল', r['note'])
        self.say('yes', r)
        self.assertEqual(len(world.videos()), 2)
        self.open(old)  # the double-click on the old start.bat
        self.assertIn(str(new), self.e.moved)
        self.assertEqual(len(world.videos()), 2)
        self.assertTrue(self.e.here(self.e.moved))
        self.look(), self.work()
        self.assertEqual(len(world.videos()), 2, 'sent again after the yes to the folder, without a yes to the film')
        self.open(new)
        self.assertTrue(self.e.moved)
        new.rename(self.dir / 'renamed')
        self.open(self.dir / 'renamed')
        self.assertTrue(self.e.moved)

    def test_older_state_at_the_same_place(self):
        """A safety copy from the morning is put back; the film went out at noon."""
        keep = self.copied(self.dir / 'keep')
        self.film(**self.meta), self.go()
        shutil.rmtree(self.data), keep.rename(self.data)
        self.open(self.data)
        self.assertTrue(self.e.moved)
        self.assertEqual(len(world.videos()), 1)

    def test_old_one_still_at_work_when_the_new_one_takes_over(self):
        old, data = self.e, self.data
        self.open(self.copied(self.dir / 'new'))
        self.e.here(self.e.moved)
        self.film(**self.meta)
        self.look(old), old.work()
        self.assertTrue(old.moved)
        self.assertEqual(world.videos(), [])

    def test_ordinary_starts_and_power_cuts_are_no_alarm(self):
        for _ in range(3):
            self.e = auto.Engine()
            self.assertEqual(self.e.moved, '')
        with mock.patch.object(auto.os, 'replace', side_effect=KeyboardInterrupt):
            self.assertRaises(KeyboardInterrupt, self.e.seal)
        self.e = auto.Engine()
        self.assertEqual(self.e.moved, '')
        real = self.e.q

        def q(sql, *a):
            if sql.startswith('UPDATE home SET stamp'):
                raise KeyboardInterrupt
            return real(sql, *a)
        with mock.patch.object(self.e, 'q', q):
            self.assertRaises(KeyboardInterrupt, self.e.seal)
        self.e = auto.Engine()
        self.assertEqual(self.e.moved, '')

    def test_no_place_for_the_mark(self):
        (self.dir / 'file').write_text('')
        with mock.patch.object(auto, 'REGISTER', self.dir / 'file' / 'x'):
            self.e.q('DELETE FROM home')  # as on the first day
            self.e = auto.Engine()
            self.assertIn('টের পাবে না', self.e.listing()['warned'])
            self.e = auto.Engine()
            self.assertEqual(self.e.moved, '')
            self.open(self.copied(self.dir / 'new'))
            self.assertTrue(self.e.moved)

    def test_unfinished_work_asks_after_a_move(self):
        """Approved and daily work that the other copy may have done meanwhile."""
        self.begin()
        world.graph.update({'me': CUT, '17841': CUT})
        self.press('each', 'yes')
        self.flow('day', {'daily': '00:00'}, {'do': 'app', 'account': 'app', 'method': 'POST', 'path': 'day', 'ask': False})
        world.api['/api/day'] = (200, {})
        self.open(self.copied(self.dir / 'new'))
        world.graph.clear()
        self.e.here(self.e.moved)
        self.e.q('UPDATE runs SET next=0')
        self.look(), self.work()
        self.assertEqual((self.sent(), world.paths('POST', '/api/day')), ((1, 0, 0), []))
        self.assertEqual(len(self.asking()), 3)
        self.assertIn('অন্য কপিটা হয়তো', next(r for r in self.e.listing()['runs'] if r['do'] == 'instagram_reel')['say'])

    def test_app_list_after_a_move(self):
        got = [{'id': 1}]
        world.api.update({'/api/l': lambda n: (200, {'results': got}), '/api/x': (200, {})})
        (self.flows / 'all.json').unlink()
        self.flow('n', {'app': {'account': 'app', 'path': 'l'}, 'list': 'results'}, {'do': 'app', 'account': 'app', 'method': 'POST', 'path': 'x', 'ask': False})
        self.e.look(), self.open(self.copied(self.dir / 'new'))
        self.e.here(self.e.moved)
        got.insert(0, {'id': 2})
        self.e.slots.clear(), self.e.look(), self.work()
        self.run1('asking')
        got.insert(0, {'id': 3})
        self.e.slots.clear(), self.e.look(), self.work()
        self.assertEqual([r['state'] for r in self.runs()], ['asking', 'done'])

    # ---- 2: after a no

    def test_afresh_after_no(self):
        self.begin()
        self.assertFalse(self.e.listing()['runs'][0]['fresh'])
        self.say('no')
        self.assertFalse(self.e.answer(1, 'again'))
        time.sleep(.02)
        self.film(**{**self.meta, 'instagram_caption': 'Corrected now'}), self.go()
        self.assertEqual(self.asking(), [])
        said = self.e.listing()
        self.assertTrue(said['runs'][0]['fresh'])
        self.assertIn('আবার চেষ্টা', said['flows']['all']['say'][0])
        self.assertTrue(self.say('afresh', self.runs()[0]))
        self.assertIn('Corrected now', self.asking()[0]['note'])
        self.assertEqual(self.sent(), (1, 0, 0))
        self.say('yes')
        self.assertEqual(self.sent(), (1, 1, 1))
        self.assertFalse(self.e.answer(1, 'afresh'))

    def test_afresh_after_a_new_name(self):
        self.begin()
        self.say('no')
        for e in ('mp4', 'json'):
            (self.drop / f'one.{e}').rename(self.drop / f'another.{e}')
        self.go()
        self.assertIn('another.mp4', self.e.listing()['flows']['all']['faults'][0])
        self.say('afresh', self.runs()[0])
        self.assertIn('another.mp4', self.asking()[0]['note'])
        self.say('yes')
        self.assertEqual(self.sent(), (1, 1, 1))

    def test_afresh_with_a_second_name_beside_it(self):
        self.begin()
        self.say('no')
        time.sleep(.02)
        self.film('another', **{**self.meta, 'instagram_caption': 'Corrected now'}), self.go()
        self.assertIn('another.mp4', self.e.listing()['flows']['all']['faults'][0])
        self.say('afresh', self.runs()[0])
        self.assertIn('Corrected now', self.asking()[0]['note'])
        self.say('yes'), self.go()
        self.assertEqual(self.sent(), (1, 1, 1))

    def test_afresh_never_goes_by_itself(self):
        """Also a private upload that is set to go without a question."""
        (self.flows / 'all.json').unlink()
        self.folder('p', self.yt())
        os.utime(self.drop)
        self.film()
        self.e.reborn()
        self.go()
        self.say('no')
        self.folder('p', self.yt(title='From the flow'))
        self.say('afresh', self.runs()[0])
        self.assertIn('From the flow', self.run1('asking')['note'])
        self.assertEqual(world.sessions, [])
        self.say('no')
        self.assertEqual(world.sessions, [])
        self.say('afresh', self.runs()[0]), self.say('yes')
        self.assertEqual(len(world.videos()), 1)

    def test_afresh_only_after_a_no(self):
        self.e.add('f', {'steps': [self.yt()]}, 'x', {})
        self.e.q("UPDATE runs SET state='stopped', note='The condition was not met'")
        self.assertFalse(self.e.listing()['runs'][0]['fresh'])
        self.assertFalse(self.e.answer(1, 'afresh'))

    # ---- 3: only the approved bytes

    def test_picture_swapped_after_the_yes(self):
        (self.flows / 'all.json').unlink()
        pic = self.drop / 'a.jpg'
        self.folder('pub', self.yt(privacy='public', thumbnail='a.jpg'))
        pic.write_bytes(b'approved'), self.film(), self.go()
        st = pic.stat()

        def put(n):
            pic.write_bytes(b'swapped!'), os.utime(pic, ns=(st.st_atime_ns, st.st_mtime_ns))  # as long and as old as the approved one
        world.put = put
        self.say('yes')
        self.assertEqual((len(world.videos()), world.thumbs), (1, []))
        self.assertIn('Only the thumbnail', self.run1('asking')['note'])
        self.say('yes')
        self.run1('done')
        self.assertEqual((len(world.videos()), [b for _, b in world.thumbs]), (1, [b'swapped!']))

    def test_file_of_an_app_swapped_after_the_yes(self):
        (self.flows / 'all.json').unlink()
        world.api['/api/f'] = (200, {})
        doc, real, swap = self.drop / 'doc.bin', places.multipart, [True]
        self.folder('f', {'do': 'app', 'account': 'app', 'method': 'POST', 'path': 'f', 'file': '{folder}/doc.bin'})
        doc.write_bytes(b'approved'), self.film(), self.go()

        def multipart(*a):
            if swap.pop() if swap else False:
                doc.write_bytes(b'otherxxx')
            return real(*a)
        with mock.patch.object(places, 'multipart', multipart):
            self.say('yes')
            self.assertFalse([x for x in world.log if b'otherxxx' in x[3]])
            self.say('again', self.run1('failed'))
            self.say('yes', self.run1('asking'))
        self.run1('done')
        self.assertEqual(len([x for x in world.log if x[1] == '/api/f' and b'otherxxx' in x[3]]), 1)

    # ---- 4: the clock

    def test_clock_years_behind_at_the_first_start(self):
        self.film(**self.meta)
        accounts = self.data / 'accounts'
        new = self.dir / 'new'
        shutil.copytree(accounts, new / 'accounts')
        real, was = time.time, 1577836800
        with mock.patch.object(auto.time, 'time', lambda: was):
            self.open(new)
            self.e.q('UPDATE born SET time=?', was * 10 ** 9)
            self.e.born = was * 10 ** 9
            self.assertIn('ঘড়িতে ভুল তারিখ', self.e.listing()['halted'])
            self.assertEqual(self.runs(), [])
        self.assertEqual(time.time, real)
        self.go()
        self.assertEqual(self.e.listing()['halted'], '')
        self.assertEqual(world.videos(), [])
        self.assertIn('আগে থেকেই ফোল্ডারে ছিল', self.run1('asking')['note'])
        time.sleep(.02)
        self.film('two', FILM[::-1], **self.meta), self.go()
        self.assertEqual(len(world.videos()), 1)  # a new film goes as always

    def test_film_from_the_future(self):
        self.film(**self.meta)
        os.utime(self.drop / 'one.mp4', (time.time() + 9e6,) * 2)
        self.go()
        self.assertIn('ঘড়ি', self.run1('asking')['note'])
        self.assertEqual(world.videos(), [])

    # ---- 5: a try that appears late

    def late(self):
        """An unclear end, sent afresh, then a no. Another flow has the same film with another caption."""
        self.begin()
        world.graph['media_publish'] = 'quiet'
        self.press('each', 'yes')
        for _ in range(8):
            self.e.q("UPDATE runs SET next=0 WHERE state='ready'"), self.work()
        r = next(r for r in self.runs() if r['state'] == 'failed')
        world.graph.clear(), time.sleep(.01)
        self.film(**{**self.meta, 'instagram_caption': 'x2'})
        self.say('resend', r), self.say('no')
        self.assertEqual(self.e.q("SELECT 1 FROM sent WHERE place='17841'"), [])
        f = json.loads((self.flows / 'all.json').read_text('utf-8'))
        (self.flows / 'two.json').write_text(json.dumps({**f, 'steps': f['steps'][1]['steps'][1:]}))
        self.go()
        self.assertIn('An earlier try', self.asking()[0]['note'])
        return r

    def arrive(self):
        c = next(iter(world.reels.values()))
        c['state'] = 'PUBLISHED'
        world.media.append({'id': '1', 'caption': c['fields']['caption'], 'permalink': ''})

    def test_late_reel_and_another_flow(self):
        self.late()
        self.arrive()
        self.say('yes')
        self.assertEqual(len(world.media), 1)
        self.assertIn('not sent twice', self.runs()[-1]['note'])

    def test_late_reel_whose_upload_is_forgotten(self):
        """Instagram forgets an upload after a day. Then its caption still tells."""
        self.late()
        self.arrive()
        world.graph['state'] = lambda n: (400, {'error': {'message': 'unknown', 'code': 100}})
        self.say('yes')
        self.assertEqual(len(world.media), 1)

    def test_late_reel_at_the_last_moment(self):
        self.late()

        def state(n):
            if len(world.reels) > 1 and not world.media:
                self.arrive()
        world.graph['state'] = state
        self.say('yes')
        self.assertEqual(len(world.media), 1)

    def test_it_never_came_so_the_yes_counts(self):
        self.late()
        self.say('yes')
        self.assertEqual([x['caption'] for x in world.media], ['x2'])

    def test_afresh_after_the_late_one(self):
        r = self.late()
        self.arrive()
        self.say('afresh', next(x for x in self.runs() if x['id'] == r['id']))
        q = next(x for x in self.asking() if x['id'] == r['id'])
        self.assertIn('An earlier try', q['note'])
        self.say('yes', q)
        self.assertEqual(len(world.media), 1)

    # ---- 6: names

    def test_capital_letters(self):
        (self.drop / 'clip.MP4').write_bytes(FILM)
        (self.drop / 'clip.JSON').write_text(json.dumps({**META, **self.meta}))
        self.go()
        self.assertEqual(len(world.videos()), 1)
        for name in ('ছবি.Mp4', 'b.mP4', 'mp4', 'x.mp45'):
            (self.drop / name).write_bytes(b'x')
        self.assertEqual([p.name for p in places.matching(self.drop, '*.mp4')], ['b.mP4', 'clip.MP4', 'ছবি.Mp4'])

    def test_ignored_files_are_named(self):
        for name in ('clip.mov', 'one.txt', 'a.jpg', '.hidden', 'Thumbs.db', 'half.part', 'old.avi'):
            (self.drop / name).write_bytes(b'x')
        self.flow('mov', {'folder': str(self.drop), 'files': '*.mov'}, self.yt())
        self.film(**self.meta), self.go()
        self.assertEqual(self.e.listing()['flows']['all']['ignored'], ['old.avi'])

    # ---- 7: the port

    def begin_at(self, port, data=None, more=()):
        return subprocess.run([sys.executable, auto.__file__, 'run', '--port', str(port), *more], capture_output=True, text=True, timeout=20,
                              env={**os.environ, 'AUTO_DATA': str(data or self.data), 'AUTO_FLOWS': str(self.flows), 'BROWSER': 'true'})

    def test_stranger_on_the_port(self):
        (self.data / 'open.html').write_text('old link')
        with socket.socket() as dumb:
            dumb.bind(('127.0.0.1', 0)), dumb.listen()
            for port in (world.server_port, dumb.getsockname()[1]):
                r = self.begin_at(port, more=['--open'])
                self.assertEqual(r.returncode, 1)
                self.assertIn('NOT running', r.stderr)
                self.assertNotIn('already running', r.stderr)

    def test_who_is_at_work(self):
        srv = auto.web(self.e, free_port())
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close), self.addCleanup(srv.shutdown)
        self.assertIn('another folder', self.begin_at(srv.server_port).stderr)
        lock = auto.only_one()
        self.addCleanup(lock.close)
        r = self.begin_at(srv.server_port)
        self.assertIn('already running', r.stderr)
        self.assertNotIn('another folder', r.stderr)

    # ---- 8: the first trial

    def test_first_start_has_only_youtube_on(self):
        home, flows = self.dir / 'home', self.dir / 'none' / 'flows'
        home.mkdir()
        env = {'HOME': str(home), 'USERPROFILE': str(home)}
        with mock.patch.dict(os.environ, env), mock.patch.object(auto, 'FLOWS', flows):
            self.assertEqual(auto.first_flows(), '')
            got = auto.load_flows()
            self.assertEqual({k: (f['on'], f['faults']) for k, f in got.items()}, {'1-youtube': (True, []), '2-facebook': (False, []), '3-instagram': (False, [])})
            step, = got['1-youtube']['steps']
            self.assertEqual((step['do'], step['privacy'], step['ask']), ('youtube_upload', 'private', True))
            self.assertTrue((home / 'auto-upload').is_dir())
            (flows / '2-facebook.json').unlink(), (flows / '1-youtube.json').write_text('{}')
            auto.first_flows()
            self.assertEqual((flows / '1-youtube.json').read_text(), '{}')
            self.assertFalse((flows / '2-facebook.json').exists())
        world.owners['ig-secret'] = ('17841', 'my.insta')
        text = (Path(auto.__file__).parent / 'flows' / '1-youtube.json.example').read_text('utf-8')
        for a, b in (('~/auto-upload', str(self.drop)), ('my-channel', 'ytA'), ('UCUNPr5iDQXM-JN-wlFpcvtg', 'UC-A')):
            text = text.replace(a, b)
        (self.flows / 'all.json').write_text(text, 'utf-8')
        self.film(**self.meta), self.go()
        self.assertEqual(self.sent(), (0, 0, 0))
        self.run1('asking')
        self.say('yes')
        self.assertEqual((self.sent(), world.videos()[0]['meta']['status']['privacyStatus']), ((1, 0, 0), 'private'))

    def test_new_tool_by_the_real_command(self):
        """Ready flows come only into a quite new tool, never into one that was used before."""
        home = self.dir / 'home'
        home.mkdir()
        for data, there in ((self.dir / 'fresh', True), (self.data, False)):
            flows = self.dir / f'flows-{there}'
            p = subprocess.Popen([sys.executable, auto.__file__, 'run', '--port', str(free_port())], stdout=subprocess.PIPE, text=True,
                                 env={**os.environ, 'AUTO_DATA': str(data), 'AUTO_FLOWS': str(flows), 'HOME': str(home), 'USERPROFILE': str(home)})
            try:
                self.assertIn('Running', p.stdout.readline())
                self.assertEqual(len(list(flows.glob('*.json'))), 3 if there else 0)
            finally:
                p.kill(), p.wait(), p.stdout.close()


for name in [k for k in dir(AllThree) if k.startswith('test_')]:
    setattr(Attack4, name, None)  # only its helpers are wanted


if __name__ == '__main__':
    unittest.main()
