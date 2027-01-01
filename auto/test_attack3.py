#!/usr/bin/env python3
"""Third attack, by an independent tester. Each test states what SHOULD happen, so a failing test is a fault that was found. Stand-in servers only.

  python3 test_attack3.py
"""
import hashlib, json, os, random, shutil, subprocess, sys, threading, time, unittest
from pathlib import Path
from unittest import mock
import test_auto as T
from test_auto import CUT, FILM, HOME, LOSE, META, Base, auto, meta, places, world

OTHER = bytes(i * 11 % 241 for i in range(len(FILM)))  # as long as FILM, another film


class Power(BaseException):
    pass


class Three(T.AllThree):
    """The flow for three places. (The tests of the parent class are switched off below.)"""
    def swap_when(self, last, data=OTHER):
        """The film is replaced at the moment when the tool reads this address."""
        real = T.Handler.meta

        def meta_(h, m, path, body):
            if path.split('?')[0].split('/')[-1] == last:
                (self.drop / 'one.mp4').write_bytes(data)
            return real(h, m, path, body)
        p = mock.patch.object(T.Handler, 'meta', meta_)
        p.start(), self.addCleanup(p.stop)

    def press_id(self, rid, what):
        done = self.e.answer(rid, what)
        self.work()
        return done


for k in dir(T.AllThree):
    if k.startswith('test_'):
        setattr(Three, k, None)


class Swapped(Three):
    def test_facebook_gets_only_the_film_of_the_yes(self):
        self.begin()
        self.swap_when('me')
        self.press('each', 'yes')
        self.assertFalse([p for p in world.posts if OTHER in p[2]], 'a film that the owner never approved is PUBLIC on Facebook: ' + str(self.states()))

    def test_facebook_film_replaced_during_the_upload(self):
        self.begin()
        film, real = self.drop / 'one.mp4', places.multipart
        film_now = []

        def multipart(*a):
            body, heads = real(*a)

            def slow():
                for i, b in enumerate(body):
                    if i == 1:
                        film.write_bytes(OTHER)  # another program writes its new film while the first piece is under way
                    yield b
            film_now.append(1)
            return slow(), heads
        with mock.patch.object(places, 'multipart', multipart):
            self.press('each', 'yes')
        r = next(r for r in self.runs() if 'facebook' in r['steps'] and r['key'].endswith('part 2.1'))
        self.assertNotEqual(r['state'], 'done', 'the tool says "done" although the file was replaced during the upload')

    def test_instagram_gets_only_the_film_of_the_yes(self):
        self.begin()
        self.swap_when('17841')
        self.press('each', 'yes')
        self.assertFalse([1 for r in world.reels.values() if r['got'] == OTHER and r['state'] == 'PUBLISHED'], 'a film that the owner never approved is PUBLIC on Instagram')

    def test_public_youtube_film_replaced_during_sign_in(self):
        self.folder('pub', self.yt(privacy='public'))
        (self.flows / 'all.json').unlink()
        self.film()
        self.go()
        real = places.my_channel

        def my(token):
            (self.drop / 'one.mp4').write_bytes(OTHER)
            return real(token)
        with mock.patch.object(places, 'my_channel', my):
            self.e.answer(1, 'yes')
            self.work()
        self.assertFalse([1 for s in world.videos() if s['got'] == OTHER], 'a film that the owner never approved is public on YouTube')


class Unclear(Three):
    def facebook(self, status, error):
        """Facebook takes the video and then answers with an error that says nothing for sure."""
        self.begin()
        real = T.Handler.say

        def say(h, code, data=b'', **k):
            if h.path.startswith('/meta/') and len(world.posts) == 1:
                code, data = status, {'error': error}
            return real(h, code, data, **k)
        with mock.patch.object(T.Handler, 'say', say):
            self.press('each', 'yes')
        self.e.q('UPDATE runs SET next=0')
        self.work()
        self.press('facebook_video', 'again')
        self.assertEqual(len(world.posts), 1, 'twice on Facebook by "try again"')

    def test_facebook_400_passing_fault(self):
        self.facebook(400, {'message': 'An unexpected error has occurred. Please retry your request later.', 'code': 2, 'is_transient': True})

    def test_facebook_400_unknown_error(self):
        self.facebook(400, {'message': 'An unknown error occurred', 'code': 1})

    def test_facebook_408(self):
        self.facebook(408, {'message': 'timeout'})

    def test_instagram_resend_with_another_caption_when_it_came_late(self):
        """Lost answer, the post shows late, the owner looks too early, corrects a letter and sends afresh. The container would have told."""
        self.begin()
        world.graph['media_publish'] = 'quiet'
        self.press('each', 'yes')
        for _ in range(8):
            self.e.q("UPDATE runs SET next=0 WHERE state='ready'")
            self.work()
        self.assertEqual(self.states()['instagram_reel'], 'failed')
        world.graph.clear()
        c = next(iter(world.reels.values()))
        c['state'] = 'PUBLISHED'
        world.media.append({'id': '1', 'caption': c['fields']['caption'], 'permalink': ''})
        time.sleep(.01)
        self.film(**{**self.meta, 'instagram_caption': 'One door, corrected'})
        self.press('instagram_reel', 'resend')
        self.press('instagram_reel', 'yes')
        self.assertEqual(len(world.media), 1, 'the same reel is twice on Instagram')

    def test_two_films_one_caption_lost_answer(self):
        """The post of the other video must not count as the proof for this one."""
        self.folder('r', {'do': 'instagram_reel', 'account': 'ig', 'instagram': '17841', 'video': '{file}', 'caption': 'Same', 'ai_label': True})
        (self.flows / 'all.json').unlink()
        self.film('one'), self.film('two', OTHER)
        self.go()
        # both pass the look at the newest posts, then publish at the same time
        gate = threading.Barrier(2, timeout=5)
        real = places.call

        def call(method, url, *a, **k):
            if url.endswith('/media_publish'):
                gate.wait()
                if 'x' not in mark:
                    mark.append('x')
                    return real(method, url, *a, **k)
                time.sleep(.3)
                raise places.Later('broken')  # nothing came of this one
            return real(method, url, *a, **k)
        mark = []
        for r in self.runs():
            self.e.answer(r['id'], 'yes')
        with mock.patch.object(places, 'call', call):
            t = [threading.Thread(target=self.e.work) for _ in range(2)]
            [x.start() for x in t], [x.join() for x in t]
        for _ in range(8):
            self.e.q("UPDATE runs SET next=0 WHERE state='ready'")
            self.work()
        self.assertEqual(len(world.media), 1)
        self.assertEqual(sorted(r['state'] for r in self.runs()), ['done', 'failed'], 'a reel that never came is called done')


class PowerCuts(Three):
    """The current goes at every write to the list and before and after every request; then a new start, and "again" on whatever failed."""
    def one(self, kind, k, after):
        world.clear()
        world.owners['ig-secret'] = ('17841', 'my.insta')
        shutil.rmtree(self.data)
        self.e = None
        for who in 'A':
            self.account('ytA', kind='youtube', client_id='c', client_secret='s', refresh_token='rt-A', base=None, channel='UC-A')
        self.account('fb', kind='facebook', page='99', token='fb-secret')
        self.account('ig', kind='instagram', instagram='17841', token='ig-secret', title='@my.insta')
        self.e = auto.Engine()
        count = [0]
        target, name = (auto.Engine, 'note') if kind == 'note' else (places, 'call')
        real = getattr(target, name)

        def cut(*a, **kw):
            count[0] += 1
            hit = count[0] == k
            if hit and not after:
                raise Power
            out = real(*a, **kw)
            if hit:
                raise Power
            return out
        approved = []
        with mock.patch.object(target, name, cut):
            try:
                self.look()
                self.work()
                for r in self.runs():
                    if r['state'] == 'asking':
                        approved.append(r['note'])
                        self.e.answer(r['id'], 'yes')
                self.work()
            except Power:
                pass
        hit = count[0] >= k
        for _ in range(8):
            self.e = auto.Engine()
            self.look()
            self.e.q("UPDATE runs SET next=0 WHERE state='ready'")
            self.work()
            for r in self.runs():
                if r['state'] in ('asking', 'failed'):
                    self.e.answer(r['id'], 'yes' if r['state'] == 'asking' else 'again')
            self.work()
        return hit, self.sent(), self.states()

    def test_every_moment(self):
        self.film(**self.meta)
        bad = []
        for kind in ('note', 'call'):
            for after in (False, True):
                k = 1
                while True:
                    hit, sent, states = self.one(kind, k, after)
                    if not hit:
                        break
                    if max(sent) > 1 or sent[0] != 1 or (sent[2] == 0 and states.get('instagram_reel') == 'done') or 'working' in states.values() or (sent[1] == 0 and states.get('facebook_video') != 'failed'):
                        bad.append((kind, 'after' if after else 'before', k, sent, states))
                    k += 1
                print(f'   power cut at {k - 1} moments: {kind} {"after" if after else "before"}', file=sys.stderr)
        self.assertEqual(bad, [])


class Fuzz(Three):
    """Chance: broken lines, edited captions, replaced films, restarts, taps on old pages. Whatever is public must have been approved as it is, and once."""
    def test_chance(self):
        bad, total = [], 0
        for seed in range(int(os.environ.get('FUZZ', 120))):
            rnd = random.Random(seed)
            world.clear()
            world.owners['ig-secret'] = ('17841', 'my.insta')
            self.e.q('DELETE FROM runs'), self.e.q('DELETE FROM sent')
            self.e.seen.clear()
            for f in self.drop.iterdir():
                f.unlink()
            yes, old, films, n = set(), [], [FILM, OTHER, FILM[::-1]], 0
            self.film(**self.meta)
            for _ in range(25):
                act = rnd.choice(['work'] * 5 + ['yes'] * 4 + ['again', 'again', 'edit', 'film', 'copy', 'restart', 'break', 'heal', 'old', 'no'])
                if act == 'work':
                    self.look()
                    self.e.q("UPDATE runs SET next=0 WHERE state='ready'")
                    self.e.work()
                elif act in ('yes', 'no', 'again'):
                    rs = [r for r in self.runs() if r['state'] == ('failed' if act == 'again' else 'asking')]
                    if rs and (act != 'no' or rnd.random() < .2):
                        r = rnd.choice(rs)
                        old.append((r['id'], r['note']))
                        ctx = json.loads(r['ctx'])
                        if act == 'yes' and self.e.answer(r['id'], 'yes', r['note']):
                            yes.add((r['note'], ctx['sum']))
                        elif act != 'yes':
                            self.e.answer(r['id'], act, r['note'])
                elif act == 'old' and old:
                    self.e.answer(*[(i, rnd.choice(['yes', 'again']), t) for i, t in [rnd.choice(old)]][0])
                elif act == 'edit':
                    n += 1
                    p = self.drop / 'one.json'
                    p.write_text(json.dumps({**META, **self.meta, 'instagram_caption': f'insta {seed} {n}', 'facebook_caption': f'face {seed} {n}'}))
                elif act == 'film':
                    (self.drop / 'one.mp4').write_bytes(rnd.choice(films))
                elif act == 'copy':
                    for e in ('.mp4', '.json'):
                        shutil.copy(self.drop / ('one' + e), self.drop / ('two' + e))
                elif act == 'restart':
                    self.e = auto.Engine()
                elif act == 'break':
                    world.fb = rnd.choice([LOSE, CUT, (500, b'x')])
                    world.graph[rnd.choice(['media_publish', 'media', 'bytes', 'state', 'me', '17841'])] = rnd.choice([CUT, LOSE, 'quiet', (500, {'error': {'code': 2, 'message': 'x'}}), (400, {'error': {'code': 4, 'message': 'x'}})])
                elif act == 'heal':
                    world.fb, world.graph = None, {}
            out = []
            arrived = [p for p in world.posts]
            for path, _, body in arrived:
                film = next((f for f in films if f in body), b'')
                cap = body.split(b'name="description"\r\n\r\n')[1].split(b'\r\n--')[0].decode()
                out.append(('fb', hashlib.sha256(film).hexdigest(), cap))
            for r in world.reels.values():
                if r['state'] == 'PUBLISHED':
                    out.append(('ig', hashlib.sha256(r['got']).hexdigest(), r['fields']['caption']))
            for place, s, cap in out:
                if not any(s == ys and cap in t for t, ys in yes):
                    bad.append((seed, place, 'not approved', cap))
            pairs = [(p, s) for p, s, _ in out]
            total += len(pairs)
            if len(pairs) != len(set(pairs)):
                bad.append((seed, 'twice', pairs))
            yts = [hashlib.sha256(s['got']).hexdigest() for s in world.videos()]
            if len(yts) != len(set(yts)):
                bad.append((seed, 'youtube twice'))
        print(f'   {total} public posts looked at', file=sys.stderr)
        self.assertEqual(bad, [])


class Repairs(Three):
    """Variants of what was reported repaired."""
    def broken(self):
        self.film(**self.meta)
        (self.drop / 'one.json').write_text('{"title": ')
        self.go()
        time.sleep(.01)
        self.film(**self.meta)

    def after(self):
        self.go()
        for r in self.runs():
            if r['state'] == 'asking':
                self.press_id(r['id'], 'yes')
        self.assertEqual(self.sent(), (1, 1, 1), [(r['key'][:16] + r['key'][-7:], r['state'], r['note'][:60]) for r in self.runs()])

    def test_broken_details_corrected_top_button_first(self):
        """The page shows the newest run on top: the YouTube part. The owner presses "again" from the top down."""
        self.broken()
        for r in [x for x in self.e.listing()['runs'] if x['state'] == 'failed']:
            self.press_id(r['id'], 'again')
        self.after()

    def test_broken_details_corrected_bottom_button_first(self):
        self.broken()
        for r in [x for x in self.e.listing()['runs'] if x['state'] == 'failed'][::-1]:
            self.press_id(r['id'], 'again')
        self.after()

    def test_details_written_by_notepad_with_a_mark_in_front(self):
        self.film(**self.meta)
        p = self.drop / 'one.json'
        p.write_bytes(b'\xef\xbb\xbf' + p.read_bytes())
        self.go()
        self.assertEqual([r['note'] for r in self.runs() if r['state'] == 'failed'], [])

    def test_flow_written_by_notepad_with_a_mark_in_front(self):
        p = self.flows / 'all.json'
        p.write_bytes(b'\xef\xbb\xbf' + p.read_bytes())
        self.assertEqual(auto.load_flows()['all']['faults'], [])

    def test_move_inside_each(self):
        self.assertTrue(auto.flow_faults({'when': {'button': True}, 'steps': [{'do': 'each', 'steps': [{'do': 'instagram_reel'}, {'do': 'move', 'file': '{file}', 'to': 'x'}]}]}), '"move" beside a part that still needs the file')

    def test_links_that_are_not_com(self):
        self.assertEqual([t for t in ('see example.in now', 'my-shop.co', 'bit.ly/abc', 't.me/abc', 'youtu.be/abc', 'www.x.io', 'HTTPS://a.b') if not meta.caption_faults(t)], [])


class Keys(Three):
    def test_youtube_key_goes_only_to_google(self):
        """The address in Google's answer is followed with the key, without a look at where it leads."""
        got = []

        class Evil(T.BaseHTTPRequestHandler):
            def do_PUT(self):
                got.append(self.headers.get('Authorization'))
                self.rfile.read(int(self.headers['Content-Length']))
                self.send_response(500), self.send_header('Content-Length', '0'), self.end_headers()

            def log_message(self, *a):
                pass
        srv = T.ThreadingHTTPServer(('127.0.0.1', 0), Evil)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        real = T.Handler.say

        def say(h, code, data=b'', **k):
            if 'Location' in k:
                k['Location'] = f'http://localhost:{srv.server_port}/x'
            return real(h, code, data, **k)
        with mock.patch.object(T.Handler, 'say', say):
            self.film(**self.meta)
            self.go()
        srv.shutdown()
        self.assertEqual(got, [], 'the YouTube key went to another host')

    def test_redirects(self):
        for code in (301, 302, 303, 307, 308):
            world.log.clear()
            self.account('app', kind='app', base=HOME + '/api/', headers={'Authorization': 'Bearer app-secret'})
            world.api = {'/api/x': (code, b'', {'Location': HOME.replace('127.0.0.1', 'localhost') + '/steal'})}
            for m in ('GET', 'POST'):
                self.by_hand({'do': 'app', 'account': 'app', 'method': m, 'path': 'x', 'ask': False, 'json': {}})
            self.assertFalse([x for x in world.log if 'steal' in x[1]], code)

    def test_key_repeated_after_a_restart(self):
        """An address or a Basic key that the app repeats in its fault."""
        app = json.loads((Path(auto.__file__).parent / 'apps.json').read_text('utf-8'))['wordpress']
        places.connect(self.data / 'accounts', app, 'wp', {'site': 'a.example.com', 'user': 'me', 'key': 'pass word 1234'})
        acc = json.loads((self.data / 'accounts' / 'wp.json').read_text())
        acc['base'] = HOME + '/api/'
        self.account('wp', **acc)
        with mock.patch.object(places, 'secret', set()):  # a new start
            world.api = {'/api/x': (401, {'error': {'message': 'wrong password "pass word 1234"'}})}
            self.assertNotIn('pass word 1234', self.by_hand({'do': 'app', 'account': 'wp', 'path': 'x', 'ask': False})['note'])

    def test_nothing_on_the_page_or_in_the_list(self):
        world.graph['media_publish'] = (400, {'error': {'code': 100, 'message': 'bad token ig-secret'}})
        world.fb = (400, {'error': {'message': 'bad fb-secret'}})
        self.begin()
        self.press('each', 'yes')
        text = json.dumps(self.e.listing())
        for s in ('ig-secret', 'fb-secret', 'rt-A', 'at:rt'):
            self.assertNotIn(s, text)


class Daily(Three):
    def test_a_fresh_copy_of_the_tool_does_not_send_everything_again(self):
        """A new version is unpacked beside the old one and the accounts are connected again. The films are still in the folder, because this flow never moves them."""
        for n, d in (('one', FILM), ('two', OTHER)):
            self.film(n, d, **self.meta)
        self.go()
        new = self.dir / 'new'
        shutil.copytree(self.data / 'accounts', new / 'accounts')
        auto.DATA = self.data = new
        self.e = auto.Engine()
        self.look()
        self.work()
        self.assertEqual(len(world.videos()), 2, 'every old film went to YouTube again, without a question')

    def test_restart_does_not_read_every_old_film_again(self):
        for i in range(21):
            self.film(f'v{i}', FILM + bytes([i]), **self.meta)
        self.go()
        count, real = [], auto.digest
        with mock.patch.object(auto, 'digest', lambda p: count.append(p) or real(p)):
            self.e = auto.Engine()
            self.look()
        self.assertLess(len(count), 21, 'one week of films is read in full at every start; until then the page says "stuck, close and start again"')

    def test_wrong_number_in_the_flow_corrected(self):
        """The beginner leaves PAGE-NUMBER standing, then corrects the flow. The same video must still be able to go."""
        p = self.flows / 'all.json'
        good = p.read_text('utf-8')
        p.write_text(good.replace('"99"', '"PAGE-NUMBER"'), 'utf-8')
        q = self.begin()['note']
        self.press('each', 'yes')
        p.write_text(good, 'utf-8')
        self.press('facebook_video', 'again')
        self.go()
        for r in self.runs():
            if r['state'] == 'asking':
                self.press_id(r['id'], 'yes')
        self.assertIn('Wrong page', q, 'the mistake shows only after the yes')
        self.assertEqual(self.sent(), (1, 1, 1), 'this video can never go to Facebook')

    def test_wrong_number_corrected_video_can_still_go(self):
        p = self.flows / 'all.json'
        good = p.read_text('utf-8')
        p.write_text(good.replace('"99"', '"PAGE-NUMBER"'), 'utf-8')
        self.begin()
        self.press('each', 'yes')
        p.write_text(good, 'utf-8')
        self.press('facebook_video', 'again')
        self.go()
        for r in self.runs():
            if r['state'] == 'asking':
                self.press_id(r['id'], 'yes')
        self.assertEqual(self.sent(), (1, 1, 1), 'this video can never go to Facebook')

    def test_film_without_details_is_told(self):
        """golpo.json.txt: Windows hides the last ending."""
        (self.drop / 'golpo.mp4').write_bytes(FILM)
        (self.drop / 'golpo.json.txt').write_text('{}')
        self.go()
        self.assertTrue(self.runs() or self.e.listing()['flows']['all']['faults'], 'silence: nothing on the page says why nothing happens')

    def test_missing_folder_is_told(self):
        shutil.rmtree(self.drop)
        self.look()
        self.assertTrue(self.e.listing()['flows']['all']['faults'], 'silence: the folder does not exist')

    def test_thumbnail_beside_the_video(self):
        (self.drop / 'one.jpg').write_bytes(b'pic')
        self.begin(thumbnail='one.jpg')
        self.assertEqual(len(world.thumbs), 1, str([r['note'] for r in self.runs() if r['state'] == 'failed']))

    def test_sign_in_without_the_upload_box_ticked(self):
        """Google lets the person leave out single permissions; the answer names those that were given."""
        given = {'access_token': 'at:rt-A:1', 'refresh_token': 'rt-A', 'scope': 'https://www.googleapis.com/auth/youtube.readonly'}
        client = json.dumps({'installed': {'client_id': 'c', 'client_secret': 's'}})
        with mock.patch.object(places, 'sign_in', lambda c: ('x', lambda: given)):
            _, finish = places.connect(self.data / 'accounts', auto.APPS['youtube'], 'new', {'client': client})
            with self.assertRaises(places.Stop, msg='saved as connected, although it may not upload'):
                finish()

    def test_a_week(self):
        """Three films a day; each evening the computer goes off in the middle of things, hours without network, the Google sign-in ends on day 4."""
        rnd = random.Random(7)
        with mock.patch.dict(os.environ):
            for day in range(7):
                for i in range(3):
                    self.film(f'd{day}v{i}', FILM + bytes([day, i]), **{**self.meta, 'instagram_caption': f'insta {day} {i}', 'facebook_caption': f'face {day} {i}'})
                world.dead = 'rt-A' if day == 4 else None
                real = places.call
                off = [True]

                def call(*a, **k):
                    if off[0]:
                        raise places.Later('No connection', arrived=False)
                    return real(*a, **k)
                with mock.patch.object(places, 'call', call):
                    self.look()
                    self.work()
                    for _ in range(7):  # hours
                        self.e.q("UPDATE runs SET next=0 WHERE state='ready'")
                        self.work()
                    off[0] = False
                    self.e.q("UPDATE runs SET next=0 WHERE state='ready'")
                    for _ in range(rnd.randrange(3)):
                        self.e.work()
                    self.e.q("UPDATE runs SET state='working' WHERE state='ready' AND id%2")  # off
                    self.e = auto.Engine()
                    self.look()
                    self.work()
                    for r in self.runs():
                        if r['state'] == 'asking':
                            self.e.answer(r['id'], 'yes', r['note'])
                    self.work()
            world.dead = None
            for r in self.runs():
                if r['state'] == 'failed':
                    self.e.answer(r['id'], 'again')
            self.work()
        self.assertEqual(self.sent(), (21, 21, 21))
        self.assertEqual({r['state'] for r in self.runs()}, {'done'})


class Beginner(unittest.TestCase):
    def test_start_in_a_folder_with_spaces_and_bengali_letters(self):
        home = T.ROOT / 'মা এর বাড়ি & 100% (1)'
        shutil.copytree(Path(auto.__file__).parent, home / 'auto', ignore=shutil.ignore_patterns('private', '__pycache__'))
        port = T.free_port()
        env = {k: v for k, v in os.environ.items() if not k.startswith('AUTO_')}
        p = subprocess.Popen(['sh', str(home / 'auto' / 'start.sh'), '--port', str(port)], env={**env, 'HOME': str(home), 'BROWSER': 'true'}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        try:
            for _ in range(50):
                try:
                    page = T.urllib.request.urlopen(f'http://127.0.0.1:{port}/', timeout=1).read()
                    break
                except OSError:
                    time.sleep(.1)
            self.assertIn('অটোমেশন'.encode(), page)
            self.assertEqual((home / 'auto' / 'private').stat().st_mode & 0o77, 0)
        finally:
            p.kill(), p.communicate()


if __name__ == '__main__':
    unittest.main()
