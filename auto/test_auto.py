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
        do = w.api.get(path.split('?')[0])
        if not do:
            return self.say(404, {'error': {'message': 'nothing here'}})
        out = do(len(w.paths(m, path.split('?')[0]))) if callable(do) else do
        if out == LOSE:
            return self.hang_up()
        self.say(out[0], out[1], **(out[2] if len(out) > 2 else {}))
    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = go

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
os.environ.update(AUTO_GOOGLE=HOME, AUTO_TOKEN=HOME + '/token', AUTO_META=HOME + '/meta', AUTO_CHUNK='1000', AUTO_DATA=str(ROOT / 'none'), AUTO_FLOWS=str(ROOT / 'none2'), AUTO_SETTLE='0.05')
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True
import auto, places  # noqa: E402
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
        srv = auto.web(self.e, 0)
        try:
            r = subprocess.run([sys.executable, auto.__file__, 'run', '--port', str(srv.server_port)], capture_output=True, text=True, timeout=10,
                               env={**os.environ, 'AUTO_DATA': str(self.dir / 'new')})
            self.assertIn('already running', r.stderr)
            self.assertFalse((self.dir / 'new').exists())
        finally:
            srv.server_close()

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
            c.request(method, path, body, {**({'Content-Type': 'application/json'} if method == 'POST' else {}), **{k.replace('_', '-'): v for k, v in heads.items()}})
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
        self.run1('asking')
        self.assertEqual(self.ask('POST', '/yes/1', '{}', Origin=f'http://127.0.0.1:{self.port}')[0], 200)
        self.assertEqual(self.ask('POST', '/yes/1', '{}')[0], 409)
        self.assertEqual(self.ask('GET', '/yes/1')[0], 404)
        self.assertEqual(self.ask('GET', '/../places.py')[0], 404)

    def test_never_returns_keys(self):
        for app, f in (('notion', {'key': 'SECRET1'}), ('telegram', {'key': 'SECRET2'}), ('wordpress', {'site': 'a.example.com', 'user': 'u', 'key': 'SECRET3'}), ('facebook', {'page': '9', 'key': 'SECRET4'})):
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
        self.assertEqual((s, d), (200, auto.PAGE.read_bytes()))
        for body in ('[]', '{', '{"app":"nope"}', '{"app":"notion","name":"../../x","fields":{"key":"k"}}'):
            s, d = self.ask('POST', '/connect', body)
            self.assertEqual(s, 200)
            self.assertTrue(json.loads(d)['fault'])
        self.assertEqual(self.ask('POST', '/connect', 'x' * 65537)[0], 400)


if __name__ == '__main__':
    unittest.main()
