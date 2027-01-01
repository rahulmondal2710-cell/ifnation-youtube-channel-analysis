#!/usr/bin/env python3
"""My own automation tool: watches folders and the clock, and does the steps of each flow. Free, on your own computer.

  python3 auto.py run           start it; connect apps and answer questions at http://127.0.0.1:8770
  python3 auto.py check         look for mistakes in the flows
  python3 auto.py start FLOW    start a flow by hand
"""
import argparse, hashlib, json, os, re, sqlite3, subprocess, sys, threading, time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import places
from places import Later, Stop

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get('AUTO_DATA', HERE / 'private'))
FLOWS = Path(os.environ.get('AUTO_FLOWS', HERE / 'flows'))
SETTLE = float(os.environ.get('AUTO_SETTLE', 60))   # a file must rest this long, so half-copied files are left alone
TRIES = 30                                          # with growing waits this is more than a day
APPS = json.loads((HERE / 'apps.json').read_text('utf-8'))
DAYS = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']


# ---- steps. Each gets its settings, what an earlier try remembered, and keep() to write that down.

def run_program(p, mem, keep):
    """A program with its arguments as a list. No shell, so a strange file name cannot do harm."""
    if not isinstance(p.get('args'), list) or not p['args']:
        raise Stop('args must be a list, such as ["ffmpeg", "-i", "a.mp4", "b.mp4"]')
    try:
        r = subprocess.run([str(a) for a in p['args']], capture_output=True, text=True, errors='replace', timeout=p.get('minutes', 60) * 60, cwd=p.get('in') or None)
    except FileNotFoundError as e:
        raise Stop(f'Not found: {e.filename}')
    except subprocess.TimeoutExpired:
        raise Stop('The program took too long.')
    if r.returncode:
        raise Stop(f'The program ended with {r.returncode}: {r.stderr[-400:]}')
    return {'text': r.stdout[-2000:].strip()}


def make_voice(p, mem, keep):
    args = [sys.executable, str(HERE.parent / 'voice' / 'voice.py'), 'say', '-f', p['script'], '-o', p['to']]
    return {**run_program({'args': args + (['-v', p['voice']] if p.get('voice') else []), 'minutes': 600}, mem, keep), 'file': p['to']}


def move_file(p, mem, keep):
    a, b = Path(p['file']), Path(p['to'])
    b = b / a.name if b.is_dir() else b
    if not a.exists() and mem.get('to') == str(b) and b.exists():
        return {'file': str(b)}
    if b.exists():
        raise Stop(f'There is already a file at {b}. Nothing was replaced.')
    mem['to'] = str(b)
    keep(mem)
    b.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.rename(a, b)
    except OSError as e:
        raise Stop(str(e))
    return {'file': str(b)}


def send_message(p, mem, keep):
    """JSON to any service that takes a webhook."""
    if not p.get('url', '').startswith('https://'):
        raise Stop('url must begin with https://')
    if mem.get('sending') and not p.get('may_repeat'):
        raise Stop('The connection broke, so the message may have arrived. It was not sent twice.')
    mem['sending'] = True
    keep(mem)
    s, _, d = places.call('POST', p['url'], json.dumps(p.get('json', {}), ensure_ascii=False).encode(), {'Content-Type': 'application/json'})
    if s >= 300:
        mem.pop('sending')
        keep(mem)
        places.explain(s, d)
    return {'text': d[:2000].decode('utf-8', 'replace')}


STEPS = {
    'youtube_upload': lambda p, m, k: places.youtube_upload(p, m, k, DATA / 'accounts'),
    'facebook_video': lambda p, m, k: places.facebook_video(p, m, k, DATA / 'accounts'),
    'app': lambda p, m, k: places.app_call(p, m, k, DATA / 'accounts'),
    'program': run_program, 'voice': make_voice, 'move': move_file, 'message': send_message,
}


def must_ask(step, p):
    """What people will see always waits for the owner. A private upload may be set to go by itself."""
    if step['do'] == 'youtube_upload':
        return p.get('privacy', 'private') != 'private' or bool(p.get('publish_at')) or step.get('ask', True)
    if step['do'] == 'facebook_video':
        return bool(p.get('published')) or step.get('ask', True)
    if step['do'] == 'app':
        if str(p.get('method', 'GET')).upper() == 'GET':
            return step.get('ask', False)
        try:  # channels and pages have no way round the question
            base = places.load(DATA / 'accounts', p['account']).get('base') or ''
        except Stop:
            base = ''
        social = any(h in base for h in ('facebook.', 'instagram.', 'youtube.')) or ('googleapis.' in base and 'youtube' in base + str(p.get('path')))
        return social or step.get('ask', True)
    return step.get('ask', step['do'] == 'message')


def describe(step, p):
    """What the owner says yes to, in full."""
    return step['do'] + '\n' + '\n'.join(f'{k}: {v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)}' for k, v in p.items())


def fill(value, ctx):
    """{file} or {meta.title}. A value that is only one such mark keeps its type."""
    def look(path):
        v = ctx
        for k in path.split('.'):
            if not isinstance(v, dict) or k not in v:
                raise Stop(f'Nothing is known as {{{path}}}')
            v = v[k]
        return v
    if isinstance(value, dict):
        return {k: fill(v, ctx) for k, v in value.items()}
    if isinstance(value, list):
        return [fill(v, ctx) for v in value]
    if not isinstance(value, str):
        return value
    only = re.fullmatch(r'\{([\w.]+)\}', value)
    return look(only[1]) if only else re.sub(r'\{([\w.]+)\}', lambda m: str(look(m[1])), value)


def flow_faults(f):
    bad = []
    w = f.get('when')
    if not isinstance(w, dict) or len([k for k in ('folder', 'daily', 'every_minutes', 'button', 'app') if k in w and not (k == 'every_minutes' and 'app' in w)]) != 1:
        bad.append('"when" needs exactly one of: folder, daily, every_minutes, button, app')
    else:
        if 'daily' in w and not re.fullmatch(r'([01]\d|2[0-3]):[0-5]\d', str(w['daily'])):
            bad.append('daily must look like "07:00"')
        if set(w.get('days', [])) - set(DAYS):
            bad.append('days must be from ' + ', '.join(DAYS))
        if 'app' in w and not (isinstance(w['app'], dict) and w['app'].get('account')):
            bad.append('app needs an account and a path')
        if 'every_minutes' in w and not (isinstance(w['every_minutes'], int) and w['every_minutes'] > 0):
            bad.append('every_minutes must be a whole number above 0')
    if not isinstance(f.get('steps'), list) or not f['steps']:
        bad.append('there are no steps')
    for i, s in enumerate(f.get('steps') or [], 1):
        if not isinstance(s, dict) or s.get('do') not in STEPS:
            bad.append(f'step {i}: "do" must be one of {", ".join(STEPS)}')
    return bad


def load_flows():
    out = {}
    for path in sorted(FLOWS.glob('*.json')):
        try:
            f = json.loads(path.read_text('utf-8'))
            f = f if isinstance(f, dict) else {}
            faults = flow_faults(f)
        except (ValueError, OSError) as e:
            f, faults = {}, [f'cannot be read: {e}']
        out[path.stem] = {**f, 'faults': faults}
    return out


class Engine:
    def __init__(self):
        DATA.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.db = sqlite3.connect(DATA / 'auto.db', check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        self.seen, self.sums, self.slots, self.trouble, self.joining = {}, {}, {}, {}, {}
        self.q('PRAGMA journal_mode=WAL')
        self.q('PRAGMA synchronous=FULL')
        self.q('''CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY, flow TEXT, key TEXT, steps TEXT, ctx TEXT, n INTEGER DEFAULT 0, state TEXT,
                  mem TEXT DEFAULT '{}', tries INTEGER DEFAULT 0, next REAL DEFAULT 0, ok INTEGER DEFAULT 0, note TEXT DEFAULT '', made REAL, changed REAL, UNIQUE(flow, key))''')
        # one row for each video in each place, whatever flow or file name it came with
        self.q('CREATE TABLE IF NOT EXISTS sent(place TEXT, sum TEXT, run INTEGER, UNIQUE(place, sum))')
        self.q('CREATE TABLE IF NOT EXISTS known(flow TEXT, item TEXT, UNIQUE(flow, item))')  # things in apps that were seen before
        self.q("UPDATE runs SET state='ready' WHERE state='working'")  # the computer went off in the middle

    def q(self, sql, *a):
        with self.lock:
            return self.db.execute(sql, a).fetchall()

    def note(self, run, **kw):
        kw['changed'] = time.time()
        self.q(f'UPDATE runs SET {", ".join(k + "=?" for k in kw)} WHERE id=?', *kw.values(), run)

    def add(self, name, flow, key, ctx):
        self.q("INSERT OR IGNORE INTO runs(flow, key, steps, ctx, state, made, changed) VALUES(?,?,?,?,'ready',?,?)",
               name, key, json.dumps(flow['steps']), json.dumps(ctx, ensure_ascii=False), time.time(), time.time())

    def sum(self, path):
        st = path.stat()
        mark = (str(path), st.st_size, st.st_mtime_ns)
        if mark not in self.sums:
            with open(path, 'rb') as f:
                self.sums[mark] = hashlib.file_digest(f, 'sha256').hexdigest()
        return self.sums[mark]

    def look(self, now=None):
        """Start whatever is due."""
        now = now or datetime.now().astimezone()
        for name, f in load_flows().items():
            if f['faults'] or not f.get('on'):
                continue
            w, base = f['when'], {'today': f'{now:%Y-%m-%d}'}
            if 'app' in w:
                self.app_items(name, f, base, int(now.timestamp() // (w.get('every_minutes', 5) * 60)))
            elif 'daily' in w:
                # also when the computer was off at that minute, as long as it is still that day
                if f'{now:%H:%M}' >= w['daily'] and DAYS[now.weekday()] in w.get('days', DAYS):
                    self.add(name, f, base['today'], base)
            elif 'every_minutes' in w:
                self.add(name, f, 'slot ' + str(int(now.timestamp() // (w['every_minutes'] * 60))), base)
            elif 'folder' in w:
                folder = Path(w['folder']).expanduser()
                for path in sorted(folder.glob(w.get('files', '*.mp4'))):
                    try:
                        self.file(name, f, path, base)
                    except OSError:
                        continue  # moved or locked just now; the next look sees it again

    def app_items(self, name, f, base, slot):
        """A run for each new thing in an app. What was there at the first look is left alone."""
        if self.slots.get(name) == slot:
            return
        self.slots[name] = slot
        w = f['when']
        try:
            items = places.app_call(w['app'], {}, lambda m: None, DATA / 'accounts').get('answer')
            for k in filter(None, str(w.get('list', '')).split('.')):
                items = items[k]
            pairs = [(str(i[w.get('id', 'id')]), i) for i in items]
        except Later as e:
            self.trouble[name] = str(e)
            return
        except (Stop, KeyError, TypeError) as e:
            text = str(e) if isinstance(e, Stop) else 'The answer of the app has no such list or id.'
            if self.trouble.get(name) != text:
                self.alert(f'{name}: {text}')
            self.trouble[name] = text
            return
        self.trouble.pop(name, None)
        first = not self.q("SELECT 1 FROM known WHERE flow=? AND item=''", name)
        for ident, item in pairs:
            if not first and not self.q('SELECT 1 FROM known WHERE flow=? AND item=?', name, ident):
                self.add(name, f, 'item ' + ident, {**base, 'name': ident, 'item': item})
            self.q('INSERT OR IGNORE INTO known VALUES(?,?)', name, ident)
        if first:
            self.q("INSERT OR IGNORE INTO known VALUES(?,'')", name)

    def file(self, name, f, path, base):
        side = path.with_suffix('.json')
        if not path.is_file() or (f['when'].get('needs_details', True) and not side.is_file()):
            return
        marks = tuple((p.stat().st_size, p.stat().st_mtime_ns) for p in (path, side) if p.is_file())
        old = self.seen.get((name, path))
        if not old or old[0] != marks:
            self.seen[(name, path)] = (marks, time.monotonic())
            return
        if time.monotonic() - old[1] < SETTLE:
            return
        key, meta = self.sum(path), {}
        if side.is_file():
            try:
                meta = json.loads(side.read_text('utf-8'))
            except ValueError as e:
                key = f'bad details {key} {marks[-1][1]}'
                meta = {'_fault': f'{side.name} cannot be read: {e}'}
        self.add(name, f, key, {**base, 'file': str(path), 'name': path.stem, 'folder': str(path.parent), 'meta': meta, 'sum': key})

    def work(self):
        """Do one step of every run that is ready."""
        for r in self.q("SELECT * FROM runs WHERE state='ready' AND next<=? ORDER BY id", time.time()):
            with self.lock:  # several workers: only one gets it
                mine = self.db.execute("UPDATE runs SET state='working' WHERE id=? AND state='ready'", (r['id'],)).rowcount
            if mine:
                self.step(r)

    def step(self, r):
        rid, steps, ctx, mem = r['id'], json.loads(r['steps']), json.loads(r['ctx']), json.loads(r['mem'])
        step = steps[r['n']]
        place = None
        try:
            if isinstance(ctx.get('meta'), dict) and ctx['meta'].get('_fault'):
                raise Stop(ctx['meta']['_fault'])
            p = fill({k: v for k, v in step.items() if k not in ('do', 'ask')}, ctx)
            if step['do'] == 'youtube_upload' and not mem:
                places.check_video(p)
            if must_ask(step, p) and not r['ok']:
                self.note(rid, state='asking', note=describe(step, p))
                self.alert(f'Waiting for your yes: {r["flow"]}')
                return
            if step['do'] in ('youtube_upload', 'facebook_video'):
                place, total = str(p.get('channel') or p.get('page')), self.sum(Path(p['video']))
                if ctx.get('sum') and p['video'] == ctx.get('file') and total != ctx['sum']:
                    place = None
                    raise Stop('The video file was changed after it was found. Nothing was sent.')
                self.q('INSERT OR IGNORE INTO sent VALUES(?,?,?)', place, total, rid)
                if self.q('SELECT run FROM sent WHERE place=? AND sum=?', place, total)[0]['run'] != rid:
                    place = None
                    raise Stop('This same video was already sent there. It was not sent twice.')
            self.note(rid, state='working', note=step['do'])
            out = STEPS[step['do']](p, mem, lambda m: self.note(rid, mem=json.dumps(m)))
        except Later as e:
            tries = r['tries'] + 1
            if tries > TRIES:
                return self.fail(r, f'Gave up after {TRIES} tries. {e}')
            wait = e.minutes or min(60, 2 ** (tries - 1))
            return self.note(rid, state='ready', tries=tries, next=time.time() + wait * 60, note=f'Trying again in {wait} min. {e}')
        except Stop as e:
            # nothing left this computer, so the video may be sent there another time
            if place and not json.loads(self.q('SELECT mem FROM runs WHERE id=?', rid)[0]['mem']):
                self.q('DELETE FROM sent WHERE place=? AND run=?', place, rid)
            return self.fail(r, str(e))
        except Exception as e:
            return self.fail(r, f'Unexpected: {type(e).__name__}: {e}')
        ctx[str(r['n'] + 1)] = out
        if step.get('name'):
            ctx[step['name']] = out
        end = r['n'] + 1 == len(steps)
        self.note(rid, n=r['n'] + 1, ctx=json.dumps(ctx, ensure_ascii=False), mem='{}', tries=0, next=0, ok=0, state='done' if end else 'ready', note=out.get('link') or out.get('id') or '')

    def fail(self, r, text):
        self.note(r['id'], state='failed', note=text)
        self.alert(f'Stopped: {r["flow"]}: {text}')

    def alert(self, text):
        """Optional: private/settings.json with {"alert_url": "https://ntfy.sh/your-secret-word"} sends it to a phone."""
        try:
            url = json.loads((DATA / 'settings.json').read_text('utf-8'))['alert_url']
            places.call('POST', url, text.encode(), timeout=10)
        except (OSError, ValueError, KeyError, TypeError, Later):
            pass

    def answer(self, rid, what):
        """The owner's buttons. Each works only in the state it belongs to, so a double tap does nothing."""
        now = time.time()
        sql = {'yes': "UPDATE runs SET state='ready', ok=1, next=0, changed=? WHERE id=? AND state='asking'",
               'no': "UPDATE runs SET state='stopped', note='You said no', changed=? WHERE id=? AND state='asking'",
               'again': "UPDATE runs SET state='ready', tries=0, next=0, changed=? WHERE id=? AND state IN ('failed','ready')",
               # only after the owner has looked and seen that it is not there
               'resend': "UPDATE runs SET state='ready', mem='{}', tries=0, next=0, changed=? WHERE id=? AND state='failed'"}[what]
        with self.lock:
            return self.db.execute(sql, (now, rid)).rowcount == 1

    def listing(self):
        flows = {k: {'on': bool(f.get('on')), 'faults': f['faults'] + ([self.trouble[k]] if k in self.trouble else []), 'when': f.get('when')} for k, f in load_flows().items()}
        runs = [{**{k: r[k] for k in ('id', 'flow', 'n', 'state', 'note', 'changed')}, 'all': len(json.loads(r['steps'])), 'name': json.loads(r['ctx']).get('name', '')}
                for r in self.q("SELECT * FROM runs ORDER BY state IN ('asking','failed') DESC, id DESC LIMIT 100")]
        apps = []
        for p in sorted((DATA / 'accounts').glob('*.json')):
            try:
                a = json.loads(p.read_text('utf-8'))
                # never the keys
                apps.append({'name': p.stem, 'kind': a['kind'], 'id': a.get('channel') or a.get('page') or '', 'at': '' if 'api.telegram.org' in (a.get('base') or '') else a.get('base') or '', 'title': a.get('title', '')})
            except (ValueError, OSError, KeyError):
                apps.append({'name': p.stem, 'kind': 'broken', 'id': '', 'at': '', 'title': ''})
        return {'flows': flows, 'runs': runs, 'beat': self.beat, 'accounts': apps, 'joining': self.joining,
                'apps': {k: {'title': a['title'], 'ask': a['ask'], 'help': a.get('help', '')} for k, a in APPS.items()}}

    def join(self, d):
        """Connect an app from the page. Returns the sign-in page to open, or nothing."""
        name, app = str(d.get('name', '')), APPS.get(d.get('app'))
        if not app or not isinstance(d.get('fields'), dict):
            raise Stop('Choose an app.')
        todo = places.connect(DATA / 'accounts', app, name, d['fields'])
        if not todo:
            self.joining[name] = 'done'
            return ''

        def finish():
            try:
                todo[1]()
                self.joining[name] = 'done'
            except Exception as e:
                self.joining[name] = str(e) or type(e).__name__
        self.joining[name] = 'waiting'
        threading.Thread(target=finish, daemon=True).start()
        return todo[0]

    beat = 0

    def forever(self):
        def again(job):
            while True:
                try:
                    job()
                except Exception as e:  # one bad moment must not end the watch
                    print(datetime.now().isoformat(timespec='seconds'), 'Problem:', repr(e), flush=True)
                time.sleep(5)

        def watch():
            self.look()
            self.beat = time.time()
        for _ in range(3):  # so that one long upload does not hold up the rest
            threading.Thread(target=again, args=(self.work,), daemon=True).start()
        again(watch)


PAGE = HERE / 'page.html'


def web(engine, port):
    hosts = {f'127.0.0.1:{port}', f'localhost:{port}'}

    class Web(BaseHTTPRequestHandler):
        def reply(self, code, kind, body):
            self.send_response(code)
            self.send_header('Content-Type', kind + '; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('X-Frame-Options', 'DENY')
            self.end_headers()
            self.wfile.write(body)

        def ours(self):
            # refuses other websites that are open in the same browser
            if self.headers.get('Host') in hosts and self.headers.get('Origin') in (None, *('http://' + h for h in hosts)):
                return True
            self.reply(403, 'text/plain', b'No')

        def do_GET(self):
            if self.ours():
                if self.path == '/':
                    self.reply(200, 'text/html', PAGE.read_bytes())
                elif self.path == '/list':
                    self.reply(200, 'application/json', json.dumps(engine.listing(), ensure_ascii=False).encode())
                else:
                    self.reply(404, 'text/plain', b'Not found')

        def do_POST(self):
            if not self.ours():
                return
            size = self.headers.get('Content-Length', '0')
            if self.headers.get('Content-Type') != 'application/json' or not size.isdigit() or int(size) > 65536:
                return self.reply(400, 'text/plain', b'No')
            body = self.rfile.read(int(size))
            if self.path == '/connect':
                try:
                    d = json.loads(body)
                    out = {'open': engine.join(d if isinstance(d, dict) else {})}
                except (Stop, Later, ValueError) as e:
                    out = {'fault': str(e)}
                return self.reply(200, 'application/json', json.dumps(out, ensure_ascii=False).encode())
            m = re.fullmatch(r'/(yes|no|again|resend)/(\d+)', self.path)
            if not m:
                return self.reply(404, 'text/plain', b'Not found')
            self.reply(200 if engine.answer(int(m[2]), m[1]) else 409, 'text/plain', b'')

        def log_message(self, *a):
            pass

    class Server(ThreadingHTTPServer):
        allow_reuse_address = os.name != 'nt'  # the port is also the lock against starting twice
        daemon_threads = True
    return Server(('127.0.0.1', port), Web)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('run').add_argument('--port', type=int, default=8770)
    sub.add_parser('check')
    sub.add_parser('start').add_argument('flow')
    a = ap.parse_args()
    if a.cmd == 'run':
        try:
            lock = web(None, a.port)  # bind first: a second copy must stop before it touches the list
            lock.server_close()
            engine = Engine()
            srv = web(engine, a.port)
        except OSError:
            sys.exit('It is already running, or another program uses this port.')
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        print(f'Running. Page: http://127.0.0.1:{a.port}  (Ctrl+C stops it)', flush=True)
        try:
            engine.forever()
        except KeyboardInterrupt:
            pass
    elif a.cmd == 'check':
        bad = 0
        for name, f in load_flows().items():
            bad += bool(f['faults'])
            print(f'{name}: ' + ('; '.join(f['faults']) or ('on' if f.get('on') else 'fine, but switched off')))
        sys.exit(bool(bad))
    elif a.cmd == 'start':
        f = load_flows().get(a.flow)
        if not f or f['faults']:
            sys.exit('No such flow, or it has mistakes. Try: python3 auto.py check')
        if 'folder' in f['when']:
            sys.exit('This flow starts by itself when a file arrives.')
        db = sqlite3.connect(DATA / 'auto.db')
        now = datetime.now().astimezone()
        with db:
            db.execute("INSERT INTO runs(flow, key, steps, ctx, state, made, changed) VALUES(?,?,?,?,'ready',?,?)",
                       (a.flow, f'by hand {now.isoformat()}', json.dumps(f['steps']), json.dumps({'today': f'{now:%Y-%m-%d}'}), time.time(), time.time()))
        print('Started. It runs in the program that you opened with: auto.py run')


if __name__ == '__main__':
    main()
