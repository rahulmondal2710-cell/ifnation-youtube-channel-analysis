#!/usr/bin/env python3
"""My own automation tool: watches folders and the clock, and does the steps of each flow. Free, on your own computer.

  python3 auto.py run           start it; connect apps and answer questions at http://127.0.0.1:8770
  python3 auto.py check         look for mistakes in the flows
  python3 auto.py start FLOW    start a flow by hand
"""
import argparse, collections, contextlib, errno, hashlib, json, os, re, secrets, shutil, sqlite3, subprocess, sys, threading, time, webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import meta
import places
from places import Later, Stop

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get('AUTO_DATA', HERE / 'private'))
FLOWS = Path(os.environ.get('AUTO_FLOWS', HERE / 'flows'))
SETTLE = float(os.environ.get('AUTO_SETTLE', 60))   # a file must rest this long, so half-copied files are left alone
TRIES = 30                                          # with growing waits this is more than a day
LONGEST = 7 * 3600                                  # no wait is longer; a later time comes from a wrong clock
APPS = json.loads((HERE / 'apps.json').read_text('utf-8'))
DAYS = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']


def clean(text):
    """Half an emoji, or a file name that is not text, cannot be written to the list as it is."""
    return text.encode('utf-8', 'backslashreplace').decode()


def digest(path):
    with open(path, 'rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


# ---- steps. Each gets its settings, what an earlier try remembered, and keep() to write that down.

def run_program(p, mem, keep):
    """A program with its arguments as a list. No shell, so a strange file name cannot do harm."""
    if not isinstance(p.get('args'), list) or not p['args']:
        raise Stop('args must be a list, such as ["ffmpeg", "-i", "a.mp4", "b.mp4"]')
    args, seconds = [str(a) for a in p['args']], float(p.get('minutes', 60)) * 60
    if mem.get('sending') and p.get('may_repeat') is not True:
        raise Stop('The program was cut off midway. Look at what it has done before starting it afresh.')
    mem['sending'] = True
    keep(mem)
    try:
        r = subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors='replace', timeout=seconds, cwd=p.get('in') or None)
    except subprocess.TimeoutExpired:
        raise Stop('The program took too long and was ended.')
    except (OSError, ValueError) as e:
        mem.pop('sending')
        keep(mem)
        raise Stop(f'Not found: {e.filename}' if isinstance(e, FileNotFoundError) else f'The program could not start: {e}')
    if r.returncode:
        mem.pop('sending')
        keep(mem)
        raise Stop(f'The program ended with {r.returncode}: {r.stderr[-400:]}')
    return {'text': r.stdout[-2000:].strip()}


def make_voice(p, mem, keep):
    args = [sys.executable, str(HERE.parent / 'voice' / 'voice.py'), 'say', '-f', p['script'], '-o', p['to']]
    return {**run_program({'args': args + (['-v', p['voice']] if p.get('voice') else []), 'minutes': 600, 'may_repeat': True}, mem, keep), 'file': p['to']}


def move_file(p, mem, keep):
    """Never replaces a file, and can be cut off at any point. To another disk: copy, check, then remove."""
    a, b = Path(p['file']), Path(p['to'])
    b = b / a.name if b.is_dir() else b
    ours = mem.get('to') == str(b)  # an earlier try was cut off
    if not a.is_file():
        if ours and b.is_file() and b.stat().st_size == mem.get('size'):
            return {'file': str(b)}
        raise Stop(f'The file is not there: {a}')
    if b.exists():
        if ours and b.is_file() and digest(a) == digest(b):
            a.unlink()  # the copy was ready, only this was left
            return {'file': str(b)}
        if not ours or b.stat().st_size:
            raise Stop(f'There is already a file at {b}. Nothing was replaced.')
    else:
        mem.update(to=str(b), size=a.stat().st_size, part=mem.get('part') or f'.{secrets.token_hex(8)}.part')
        keep(mem)
        try:
            b.parent.mkdir(parents=True, exist_ok=True)
            if os.name != 'nt':
                hold_name(b)
        except OSError as e:
            raise Stop(f'The file was not moved: {e}')
    part = b.with_name(mem['part'])
    try:
        try:
            if os.name == 'nt' and b.exists():
                b.unlink()  # our own empty file
            os.rename(a, b)  # Windows refuses by itself when b exists; elsewhere b is now our own empty file
        except OSError as e:
            if e.errno != errno.EXDEV:
                raise
            shutil.copy2(a, part)
            with open(part, 'rb+') as f:
                os.fsync(f.fileno())
            if digest(a) != digest(part):
                raise OSError('The copy is not the same as the file.')
            if not b.exists():
                hold_name(b)
            os.replace(part, b)
            a.unlink()
    except OSError as e:
        part.unlink(missing_ok=True)
        if mem['size'] and b.is_file() and not b.stat().st_size:
            b.unlink()
        raise Stop(f'The file was not moved: {e}')
    return {'file': str(b)}


def hold_name(path):
    """Takes a free name with an empty file; an error when somebody else has it."""
    os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY))


def send_message(p, mem, keep):
    """JSON to any service that takes a webhook."""
    if not str(p.get('url', '')).startswith('https://'):
        raise Stop('url must begin with https://')
    d = places.send_once(mem, keep, 'POST', p['url'], json.dumps(p.get('json', {})).encode(), {'Content-Type': 'application/json'}, repeat=p.get('may_repeat') is True)
    return {'text': d[:2000].decode('utf-8', 'replace')}


def with_keys(do):
    return lambda p, mem, keep: do(p, mem, keep, DATA / 'accounts')


# The one place where a kind of step is registered. out: "public" a video for people to see, never twice to one place; "sends" something leaves
# this computer; "own" it stays here. check: mistakes that can be seen before the question. test: the class in test_auto.py.
Step = collections.namedtuple('Step', 'run fields out test check', defaults=[lambda p: None])
STEPS = {
    'youtube_upload': Step(with_keys(places.youtube_upload), 'account channel video title description tags category language thumbnail made_for_kids realistic_ai privacy publish_at'.split(), 'public', 'YouTube', places.check_video),
    'facebook_video': Step(with_keys(meta.facebook_video), 'account page video title description published'.split(), 'public', 'Facebook', meta.check_page_video),
    'instagram_reel': Step(with_keys(meta.instagram_reel), 'account instagram video caption ai_label share_to_feed cover_second'.split(), 'public', 'Insta', meta.check_reel),
    'app': Step(with_keys(places.app_call), 'account method path query json form file file_field reads'.split(), 'sends', 'Apps'),
    'message': Step(send_message, 'url json may_repeat'.split(), 'sends', 'Messages'),
    'program': Step(run_program, 'args minutes in may_repeat'.split(), 'own', 'Programs'),
    'voice': Step(make_voice, 'script to voice'.split(), 'own', 'Programs'),
    'move': Step(move_file, 'file to'.split(), 'own', 'Programs'),
}


def step_faults(s):
    if not isinstance(s, dict) or s.get('do') not in STEPS:
        return [f'"do" must be one of {", ".join(STEPS)}']
    odd = sorted(set(s) - {'do', 'name', 'ask', 'go_on'} - set(STEPS[s['do']].fields))
    return [f'not known: {", ".join(odd)}'] if odd else []


def must_ask(step, p):
    """What people will see always waits for the owner. A private upload may be set to go by itself."""
    wants = step.get('ask') is not False
    if step['do'] == 'instagram_reel':
        return True  # a reel is public at once
    if step['do'] == 'youtube_upload':
        return p.get('privacy', 'private') != 'private' or bool(p.get('publish_at')) or wants
    if step['do'] == 'facebook_video':
        return bool(p.get('published')) or wants
    if step['do'] == 'app':
        method, url = places.app_request(places.load(DATA / 'accounts', p['account']), p)
        if places.only_reads(method, url, p):
            return bool(step.get('ask'))
        return places.public_place(url) or wants  # channels and pages have no way round the question
    if step['do'] == 'message':
        return places.public_place(str(p.get('url', ''))) or wants
    return bool(step.get('ask'))


PATHS = ('video', 'thumbnail', 'file', 'script', 'to', 'in')


def guard(p):
    """No step may touch the tool's own folder. (What a program does by itself cannot be seen from here.)"""
    for v in [p.get(k) for k in PATHS] + [a for x in (p.get('args') if isinstance(p.get('args'), list) else []) for a in (x, str(x).partition('=')[2])]:
        if v:
            places.keep_out(str(v), DATA / 'accounts')


def from_outside(step, before, ctx):
    """Does a path in this step come from a message, an app or a program? Then the owner looks at it first."""
    own = {'file', 'folder', 'today', 'sum', 'meta'} | (set() if 'item' in ctx else {'name'})
    own |= {x for i, s in enumerate(before, 1) if s['do'] in ('move', 'voice') for x in (str(i), s.get('name'))}
    return any(m.split('.')[0] not in own for k in PATHS for m in re.findall(r'\{([\w.]+)\}', str(step.get(k) or '')))


def quote(text):
    """A line break in a title must not look like another line of the question, and letters that turn the writing round are shown as codes."""
    text = re.sub('[\u202a-\u202e\u2066-\u2069]', lambda m: f'<U+{ord(m[0]):04X}>', text)
    return re.sub('\r\n|[\n\r\v\f\x1c-\x1e\x85\u2028\u2029]', '\n    | ', text)


def describe(step, p):
    """What the owner says yes to, in full. Another address, text or file makes another description, and so a new question."""
    lines = [f'{k}: {v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)}' for k, v in p.items()]
    if step['do'] == 'app':
        lines.insert(0, 'to: ' + places.parts(places.load(DATA / 'accounts', p['account']).get('base') or '')[0])
    for k in ('video', 'file', 'thumbnail'):
        f = Path(str(p.get(k) or ''))
        if p.get(k) and f.is_file():
            lines.append(f'{k}: {f.stat().st_size} bytes, of {datetime.fromtimestamp(f.stat().st_mtime):%Y-%m-%d %H:%M:%S.%f}')
    if step['do'] in ('facebook_video', 'instagram_reel'):
        lines = meta.remarks(step['do'], p, places.load(DATA / 'accounts', p['account'])) + lines
    return places.hide(clean(step['do'] + '\n' + '\n'.join(map(quote, lines))))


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
        if 'folder' in w and not (isinstance(w['folder'], str) and w['folder'] and isinstance(w.get('files', '*.mp4'), str) and w.get('files', '*.mp4')):
            bad.append('folder and files must be text, such as "~/auto-upload" and "*.mp4"')
        if 'every_minutes' in w and not (isinstance(w['every_minutes'], int) and w['every_minutes'] > 0):
            bad.append('every_minutes must be a whole number above 0')
    if not isinstance(f.get('steps'), list) or not f['steps']:
        bad.append('there are no steps')
    steps = f.get('steps') or []
    for i, s in enumerate(steps, 1):
        if isinstance(s, dict) and s.get('do') == 'each':  # files must stay where they are while the parts are at work, so nothing follows
            if i != len(steps):
                bad.append(f'step {i}: "each" must be the last step')
            inside = s.get('steps') if isinstance(s.get('steps'), list) else []
            bad += [f'step {i}.{j}: {x}' for j, y in enumerate(inside, 1) for x in step_faults(y)] if inside else [f'step {i}: "each" needs steps of its own']
            continue
        bad += [f'step {i}: {x}' for x in step_faults(s)]
        if isinstance(s, dict) and s.get('go_on') and any(isinstance(x, dict) and x.get('do') == 'move' for x in steps[i:]):
            bad.append(f'step {i}: with "go_on" no "move" may follow, because the file may still be needed')
    return bad


def load_flows():
    out = {}
    for path in sorted(FLOWS.glob('*.json')):
        try:
            f = json.loads(path.read_text('utf-8'))
            f = f if isinstance(f, dict) else {}
            faults = flow_faults(f)
        except Exception as e:  # a value of a wrong kind somewhere
            f, faults = {}, [f'cannot be read: {e}']
        out[path.stem] = {**f, 'faults': faults}
    return out


def read_details(side):
    try:
        return json.loads(side.read_text('utf-8'))
    except ValueError as e:
        return {'_fault': f'{side.name} cannot be read: {e}'}


def only_one():
    """Holds the data folder for this program until it ends, however it ends. None when another copy has it."""
    DATA.mkdir(parents=True, exist_ok=True, mode=0o700)
    f = open(DATA / 'lock', 'a+b')
    try:
        if os.name == 'nt':
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    return f


def only_owner(folder, windows=os.name == 'nt', run=subprocess.run):
    """Closes the data folder to other users of this computer. Returns what went wrong, or nothing."""
    try:
        if windows:  # chmod does nothing there, so Windows' own tools do it; everything inside follows the folder
            tools = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32'
            me = re.search(r'S-1-[\d-]+', run([str(tools / 'whoami.exe'), '/user', '/fo', 'csv', '/nh'], capture_output=True, text=True, errors='replace', timeout=20).stdout)
            if not me or run([str(tools / 'icacls.exe'), str(folder), '/inheritance:r', '/grant:r', f'*{me[0]}:(OI)(CI)F'], capture_output=True, timeout=60).returncode:
                return 'The folder with the keys could not be closed to other users of this computer.'
            return ''
        for f in (folder, *folder.rglob('*')):
            with contextlib.suppress(FileNotFoundError):  # a passing file may be gone again
                if not f.is_symlink():
                    f.chmod(0o700 if f.is_dir() else 0o600)
    except (OSError, subprocess.SubprocessError) as e:
        return f'The folder with the keys could not be closed to other users of this computer: {e}'
    return ''


class Engine:
    def __init__(self, takes_over=True):
        DATA.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.db = sqlite3.connect(DATA / 'auto.db', check_same_thread=False, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        self.warning = only_owner(DATA) if takes_over else ''
        self.seen, self.sums, self.asking, self.slots, self.trouble, self.joining, self.stuck = {}, {}, {}, {}, {}, {}, {}
        self.q('PRAGMA journal_mode=WAL')
        self.q('PRAGMA synchronous=FULL')
        # ok holds the text that the owner said yes to
        self.q('''CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY, flow TEXT, key TEXT, steps TEXT, ctx TEXT, n INTEGER DEFAULT 0, state TEXT,
                  mem TEXT DEFAULT '{}', tries INTEGER DEFAULT 0, next REAL DEFAULT 0, ok TEXT DEFAULT '', note TEXT DEFAULT '', made REAL, changed REAL, UNIQUE(flow, key))''')
        # one row for each video in each place, whatever flow or file name it came with
        self.q('CREATE TABLE IF NOT EXISTS sent(place TEXT, sum TEXT, run INTEGER, step INTEGER, UNIQUE(place, sum))')
        if 'step' not in [c['name'] for c in self.q('PRAGMA table_info(sent)')]:  # an older list
            self.q('ALTER TABLE sent ADD COLUMN step INTEGER')
        self.q('CREATE TABLE IF NOT EXISTS known(flow TEXT, item TEXT, UNIQUE(flow, item))')  # things in apps that were seen before
        if takes_over:
            self.q("UPDATE runs SET state='ready' WHERE state='working'")  # the computer went off in the middle

    def q(self, sql, *a):
        with self.lock:
            return self.db.execute(sql, [clean(x) if isinstance(x, str) else x for x in a]).fetchall()

    @contextlib.contextmanager
    def together(self):
        """All of it is written down, or nothing."""
        with self.lock:
            self.db.execute('BEGIN IMMEDIATE')
            try:
                yield
            except BaseException:
                self.db.execute('ROLLBACK')
                raise
            self.db.execute('COMMIT')

    def note(self, run, **kw):
        kw['changed'] = time.time()
        if 'note' in kw:
            kw['note'] = places.hide(kw['note'])
        self.q(f'UPDATE runs SET {", ".join(k + "=?" for k in kw)} WHERE id=?', *kw.values(), run)

    def part(self, r, i, step, ctx, state, note='', mem=None, next=0, ok=''):
        """One step of a run, with a run of its own, so that it can wait, fail and be tried again alone. Only once, however often this is done."""
        step, key, now = {k: v for k, v in step.items() if k != 'go_on'}, f'{r["key"]} part {i}', time.time()
        self.q('INSERT OR IGNORE INTO runs(flow, key, steps, ctx, state, mem, next, ok, note, made, changed) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
               r['flow'], key, json.dumps([step]), json.dumps(ctx), state, json.dumps(mem or {}), next, ok, places.hide(note), now, now)
        return self.q('SELECT id FROM runs WHERE flow=? AND key=?', r['flow'], key)[0]['id']

    def add(self, name, flow, key, ctx):
        self.q("INSERT OR IGNORE INTO runs(flow, key, steps, ctx, state, made, changed) VALUES(?,?,?,?,'ready',?,?)",
               name, key, json.dumps(flow['steps']), json.dumps(ctx), time.time(), time.time())

    def sum(self, path):
        st = path.stat()
        mark = (str(path), st.st_size, st.st_mtime_ns)
        if mark not in self.sums:
            self.sums[mark] = digest(path)
        return self.sums[mark]

    def look(self, now=None):
        """Start whatever is due. One bad flow or file must not hold up the others."""
        now = now or datetime.now().astimezone()
        lists = []
        for name, f in load_flows().items():
            if f['faults'] or not f.get('on'):
                self.trouble.pop(name, None)
                continue
            w, base = f['when'], {'today': f'{now:%Y-%m-%d}'}
            if 'app' in w:  # an app may be slow to answer, so each has its own thread
                slot, t = int(now.timestamp() // (w.get('every_minutes', 5) * 60)), self.asking.get(name)
                if self.slots.get(name) != slot and not (t and t.is_alive()):
                    self.slots[name] = slot
                    self.asking[name] = t = threading.Thread(target=self.app_items, args=(name, f, base), daemon=True)
                    t.start()
                    lists.append(t)
                continue
            bad = []
            try:
                if 'daily' in w:
                    # also when the computer was off at that minute, as long as it is still that day
                    if f'{now:%H:%M}' >= w['daily'] and DAYS[now.weekday()] in w.get('days', DAYS):
                        self.add(name, f, base['today'], base)
                elif 'every_minutes' in w:
                    self.add(name, f, 'slot ' + str(int(now.timestamp() // (w['every_minutes'] * 60))), base)
                elif 'folder' in w:
                    for path in sorted(Path(w['folder']).expanduser().glob(w.get('files', '*.mp4'))):
                        try:
                            self.file(name, f, path, base)
                        except FileNotFoundError:
                            continue  # moved just now
                        except Exception as e:
                            bad.append(f'{path.name}: {e}')
            except Exception as e:
                bad.append(f'{type(e).__name__}: {e}')
            self.tell(name, '; '.join(bad))
        end = time.monotonic() + 2
        for t in lists:
            t.join(max(0, end - time.monotonic()))

    def tell(self, name, text, passing=False):
        """Trouble of a flow goes on the page, and once to the phone."""
        text = places.hide(text)
        if text and text != self.trouble.get(name) and not passing:
            self.alert(f'{name}: {text}')
        if text:
            self.trouble[name] = text
        else:
            self.trouble.pop(name, None)

    def app_items(self, name, f, base):
        """A run for each new thing in an app. What was there at the first look is left alone."""
        w = f['when']
        try:
            items = places.app_call(w['app'], {}, lambda m: None, DATA / 'accounts', must_read=True).get('answer')
            for k in filter(None, str(w.get('list', '')).split('.')):
                items = items[k]
            pairs = [(str(i[w.get('id', 'id')]), i) for i in items]
            where = places.app_request(places.load(DATA / 'accounts', w['app']['account']), w['app'])
            mark = hashlib.sha256(json.dumps([where, w['app'].get('json'), w.get('list'), w.get('id')], sort_keys=True).encode()).hexdigest()[:16]
            kept = f'{name} {mark}'  # another list in the same flow starts afresh
            first = not self.q("SELECT 1 FROM known WHERE flow=? AND item=''", kept)
            for ident, item in pairs:
                if not first and not self.q('SELECT 1 FROM known WHERE flow=? AND item=?', kept, ident):
                    self.add(name, f, f'item {mark} {ident}', {**base, 'name': ident, 'item': item})
                self.q('INSERT OR IGNORE INTO known VALUES(?,?)', kept, ident)
            if first:
                self.q("INSERT OR IGNORE INTO known VALUES(?,'')", kept)
            self.tell(name, '')
        except Later as e:
            self.tell(name, str(e), passing=True)
        except (KeyError, TypeError):
            self.tell(name, 'The answer of the app has no such list or id.')
        except Exception as e:
            self.tell(name, str(e))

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
            meta = read_details(side)
            if isinstance(meta, dict) and '_fault' in meta:
                key = f'bad details {key} {marks[-1][1]}'
        self.add(name, f, key, {**base, 'file': str(path), 'name': path.stem, 'folder': str(path.parent), 'meta': meta, 'sum': self.sum(path)})

    def work(self):
        """Do one step of every run that is ready."""
        for rid in list(self.stuck):
            self.unstick(rid)
        for (rid,) in self.q("SELECT id FROM runs WHERE state='ready' AND (next<=? OR next>?) ORDER BY id", time.time(), time.time() + LONGEST):
            with self.lock:  # several workers, and the list may be old: only one gets it, as it is now
                if not self.db.execute("UPDATE runs SET state='working' WHERE id=? AND state='ready' AND (next<=? OR next>?)", (rid, time.time(), time.time() + LONGEST)).rowcount:
                    continue
                r = self.q('SELECT * FROM runs WHERE id=?', rid)[0]
            try:
                self.step(r)
            except Exception as e:
                self.stuck[rid] = f'The result could not be written down: {type(e).__name__}: {e}'
                self.unstick(rid)

    def unstick(self, rid):
        """A run never stays in "working". With a full disk this is tried again at every look."""
        try:
            self.note(rid, state='failed', note=self.stuck[rid])
            self.stuck.pop(rid, None)
        except (sqlite3.Error, KeyError):
            pass

    def step(self, r):
        rid, n, steps, ctx, mem = r['id'], r['n'], json.loads(r['steps']), json.loads(r['ctx']), json.loads(r['mem'])
        step = steps[n]
        looking = step['do'] == 'instagram_reel' and mem.get('sending')  # it only looks now; the yes was for what went out then
        upload = STEPS.get(step['do'], STEPS['app']).out == 'public' and 'id' not in mem and not looking
        try:
            if isinstance(ctx.get('meta'), dict) and ctx['meta'].get('_fault'):
                raise Stop(ctx['meta']['_fault'])
            if step['do'] == 'each':
                return self.share(r, step, ctx)
            p = self.filled(step, ctx)
            if upload:
                if not mem.get('sent_all') and not mem.get('sending'):
                    STEPS[step['do']].check(p)
                video = Path(str(p.get('video')))
                if not video.is_file():
                    raise Stop(f'The video is not there: {video}')
                total = self.sum(video)
                if ctx.get('sum') and p['video'] == ctx.get('file') and total != ctx['sum']:
                    raise Stop('The video file was changed after it was found. Nothing was sent.')
                if mem.get('film', total) != total:
                    if mem.get('sent_all') or mem.get('sending'):
                        raise Stop('The video file was changed during the upload. Look there before sending it again.')
                    self.free(rid, n, mem)
                    mem.clear()  # never half of one film and half of another
                mem['film'] = total
            if (must_ask(step, p) or from_outside(step, steps[:n], ctx)) and not mem.get('thumb') and not looking:
                text = describe(step, p)
                if not str(r['ok']).endswith(text):
                    self.free(rid, n, mem)
                    up = ('The video itself was sent already, with its earlier title and text. Only the thumbnail is still to come.\n' if 'id' in mem else
                          'The last piece broke off. If the video did arrive, it stays as it was sent. If not, it goes afresh like this.\n' if mem.get('sent_all') else '')
                    self.note(rid, state='asking', note=up + text)
                    return self.alert(f'Waiting for your yes: {r["flow"]}')
            if upload:
                place = str(p.get('channel') or p.get('page') or p.get('instagram'))
                self.q('INSERT OR IGNORE INTO sent(place, sum, run, step) VALUES(?,?,?,?)', place, total, rid, n)
                old = self.q('SELECT run, step FROM sent WHERE place=? AND sum=?', place, total)[0]
                if old['run'] != rid or old['step'] not in (None, n):
                    raise Stop('This same video was already sent there. It was not sent twice.')
            self.note(rid, state='working', note=step['do'])
            out = STEPS[step['do']].run(p, mem, lambda m: self.note(rid, mem=json.dumps(m)))
        except Later as e:
            tries = r['tries'] + 1
            if tries > TRIES:
                return self.fail(r, mem, f'Gave up after {TRIES} tries. {e}')
            wait = e.minutes or min(60, 2 ** (tries - 1))
            if step.get('go_on') is True and (tries > 5 or wait >= 60):
                return self.leave(r, step, ctx, mem, 'ready', f'Trying again by itself. {e}', time.time() + wait * 60)
            return self.note(rid, state='ready', tries=tries, next=time.time() + wait * 60, note=f'Trying again in {wait} min. {e}')
        except Exception as e:
            text = str(e) if isinstance(e, Stop) else f'Unexpected: {type(e).__name__}: {e}'
            if step.get('go_on') is True:
                self.free(rid, n, mem)
                self.leave(r, step, ctx, mem, 'failed', text)
                return self.alert(f'Stopped: {r["flow"]}: {text}')
            return self.fail(r, mem, text)
        ctx[str(n + 1)] = out
        if step.get('name'):
            ctx[step['name']] = out
        self.note(rid, n=n + 1, ctx=json.dumps(ctx), mem='{}', tries=0, next=0, ok='', state='done' if n + 1 == len(steps) else 'ready', note=str(out.get('link') or out.get('id') or ''))

    def filled(self, step, ctx):
        p = fill({k: v for k, v in step.items() if k not in ('do', 'ask', 'go_on')}, ctx)
        guard(p)
        return p

    def leave(self, r, step, ctx, mem, state, text, next=0):
        """"go_on": this step is in trouble. It gets a run of its own with all that it remembers, and the others go on."""
        rid, n = r['id'], r['n']
        last = n + 1 == len(json.loads(r['steps']))
        with self.together():
            kid = self.part(r, n + 1, step, ctx, state, text, mem, next, r['ok'])
            self.q('UPDATE sent SET run=?, step=0 WHERE run=? AND step=?', kid, rid, n)
            for k in filter(None, (str(n + 1), step.get('name'))):
                ctx[k] = {'fault': text}
            self.note(rid, n=n + 1, ctx=json.dumps(ctx), mem='{}', tries=0, next=0, ok='', state='done' if last else 'ready', note='')

    def share(self, r, step, ctx):
        """"each": one question that shows every part in full. After the yes each part has a run of its own, so none stops or repeats another."""
        parts, shown = [], ['One yes for all of this:']
        for s in json.loads(r['steps'])[:r['n']]:
            out = ctx.get(s.get('name') or '')
            if isinstance(out, dict):
                shown.append(quote(f'{s["do"]}: ' + (f'not done yet, it is tried separately: {out["fault"]}' if 'fault' in out else f'done {out.get("link") or out.get("id") or ""}')))
        for i, s in enumerate(step['steps'], 1):
            text = fault = ''
            try:
                p = self.filled(s, ctx)
                STEPS[s['do']].check(p)
                text = describe(s, p)
            except Stop as e:
                fault = str(e)
            parts.append((i, s, text, fault))
            shown.append(f'\n{i}. ' + (text or f'{s["do"]}\n' + quote(f'CANNOT GO YET, correct it first or send it separately later: {fault}')))
        if all(x[3] for x in parts):
            raise Stop('; '.join(f'{s["do"]}: {fault}' for _, s, _, fault in parts))
        text = places.hide(clean('\n'.join(shown)))
        if r['ok'] != text:
            self.note(r['id'], state='asking', note=text)
            return self.alert(f'Waiting for your yes: {r["flow"]}')
        with self.together():
            for i, s, own, fault in parts:
                self.part(r, f'{r["n"] + 1}.{i}', s, ctx, 'failed' if fault else 'ready', fault, ok=own)
            self.note(r['id'], n=r['n'] + 1, ok='', tries=0, next=0, state='done', note='')

    def free(self, rid, n, mem):
        """When the video surely did not get there, it may go there another time."""
        if not any(mem.get(k) for k in ('sending', 'sent_all', 'id')):
            self.q('DELETE FROM sent WHERE run=? AND step=?', rid, n)

    def fail(self, r, mem, text):
        self.free(r['id'], r['n'], mem)
        self.note(r['id'], state='failed', note=text)
        self.alert(f'Stopped: {r["flow"]}: {text}')

    def alert(self, text):
        """Optional: private/settings.json with {"alert_url": "https://ntfy.sh/your-secret-word"} sends it to a phone."""
        def send():
            try:
                places.call('POST', url, clean(places.hide(text)).encode(), timeout=10)
            except Exception:
                pass
        try:
            url = json.loads((DATA / 'settings.json').read_text('utf-8'))['alert_url']
        except (OSError, ValueError, KeyError, TypeError):
            return
        threading.Thread(target=send, daemon=True).start()

    def same_film(self, ctx):
        """Is the file at this place still the one that the run is about?"""
        try:
            return bool(ctx.get('file')) and (not ctx.get('sum') or self.sum(Path(ctx['file'])) == ctx['sum'])
        except OSError:
            return False

    def answer(self, rid, what, shown=None):
        """The owner's buttons. Each works only in the state it belongs to, and only for the text that the page showed."""
        fits = {'yes': ['asking'], 'no': ['asking'], 'again': ['failed', 'ready'], 'resend': ['failed'], 'skip': ['failed']}[what]
        r = next(iter(self.q('SELECT ctx FROM runs WHERE id=?', rid)), None)
        same = bool(r) and self.same_film(json.loads(r['ctx']))  # a large file takes a while, so before the lock
        with self.lock:
            r = next(iter(self.q('SELECT * FROM runs WHERE id=?', rid)), None)
            if not r or r['state'] not in fits or (shown is not None and shown != r['note']):
                return False
            ctx, mem = json.loads(r['ctx']), json.loads(r['mem'])
            # resend: only after the owner has looked and seen that it is not there. skip: the video is there, go on without the thumbnail
            if (what == 'resend' and 'id' in mem) or (what == 'skip' and 'id' not in mem):
                return False
            if what == 'no':
                self.free(rid, r['n'], mem)
                self.note(rid, state='stopped', note='You said no')
                return True
            new = {'state': 'ready', 'next': 0, **({'ok': r['note']} if what == 'yes' else {'tries': 0})}
            if what in ('resend', 'skip'):
                new['mem'] = json.dumps({**mem, 'thumb': True} if what == 'skip' else {})
            side = Path(ctx['file']).with_suffix('.json') if same else None  # a newer film with the same name has other details
            if side and side.is_file() and what != 'skip':  # the owner may have corrected the details; what differs is asked again
                try:
                    ctx['meta'] = read_details(side)
                except OSError as e:
                    ctx['meta'] = {'_fault': f'{side.name} cannot be read: {e}'}
                new['ctx'] = json.dumps(ctx)
                if r['key'].startswith('bad details ') and not (isinstance(ctx['meta'], dict) and '_fault' in ctx['meta']):  # one run for each video
                    if self.q('SELECT 1 FROM runs WHERE flow=? AND key=?', r['flow'], ctx['sum']):
                        self.note(rid, state='stopped', note='The corrected details have a run of their own already.')
                        return True
                    new['key'] = ctx['sum']
            self.note(rid, **new)
            return True

    def listing(self):
        flows = {k: {'on': bool(f.get('on')), 'faults': f['faults'] + ([self.trouble[k]] if k in self.trouble else []), 'when': f.get('when')} for k, f in load_flows().items()}
        runs = []
        for r in self.q("SELECT * FROM runs WHERE state='asking' ORDER BY id DESC") + self.q("SELECT * FROM runs WHERE state!='asking' ORDER BY state='failed' DESC, id DESC LIMIT 100"):
            steps = json.loads(r['steps'])
            runs.append({**{k: r[k] for k in ('id', 'flow', 'n', 'state', 'note', 'changed')}, 'all': len(steps), 'do': steps[min(r['n'], len(steps) - 1)].get('do', ''),
                         'name': json.loads(r['ctx']).get('name', ''), 'up': json.loads(r['mem']).get('id', '')})
        apps = []
        for p in sorted((DATA / 'accounts').glob('*.json')):
            try:
                a = json.loads(p.read_text('utf-8'))
                # never the keys
                apps.append({'name': p.stem, 'kind': a['kind'], 'id': a.get('channel') or a.get('page') or a.get('instagram') or '', 'at': '' if 'api.telegram.org' in (a.get('base') or '') else a.get('base') or '', 'title': a.get('title', '')})
            except (ValueError, OSError, KeyError, TypeError, AttributeError):
                apps.append({'name': p.stem, 'kind': 'broken', 'id': '', 'at': '', 'title': ''})
        return {'flows': flows, 'runs': runs, 'beat': self.beat, 'warning': self.warning, 'accounts': apps, 'joining': self.joining,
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
                self.joining[name] = places.hide(str(e)) or type(e).__name__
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
                    print(datetime.now().isoformat(timespec='seconds'), 'Problem:', places.hide(repr(e)), flush=True)
                time.sleep(5)

        def watch():
            self.look()
            self.beat = time.time()
        for _ in range(3):  # so that one long upload does not hold up the rest
            threading.Thread(target=again, args=(self.work,), daemon=True).start()
        again(watch)


PAGE = HERE / 'page.html'


def web(engine, port):
    """The page. The engine may also come later, as server.engine."""
    key = secrets.token_urlsafe(32)  # new at each start, written only into the page; whoever presses a button must have read the page
    hosts = {f'127.0.0.1:{port}', f'localhost:{port}'}

    class Web(BaseHTTPRequestHandler):
        timeout = 30

        def reply(self, code, kind, body):
            self.send_response(code)
            self.send_header('Content-Type', kind + '; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('X-Frame-Options', 'DENY')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Referrer-Policy', 'no-referrer')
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
                    self.reply(200, 'text/html', PAGE.read_bytes().replace(b'__KEY__', key.encode()))
                elif self.path == '/list':
                    self.reply(200, 'application/json', json.dumps(self.server.engine.listing()).encode())
                else:
                    self.reply(404, 'text/plain', b'Not found')

        def do_POST(self):
            if not self.ours():
                return
            if not secrets.compare_digest(self.headers.get('X-Auto-Key', '').encode('utf-8', 'replace'), key.encode()):
                return self.reply(403, 'text/plain', b'No')
            size = self.headers.get('Content-Length', '0')  # a question comes back in full, so it may be longer than a sign-in
            if self.headers.get('Content-Type') != 'application/json' or not (size.isascii() and size.isdecimal() and len(size) < 9) or int(size) > (65536 if self.path == '/connect' else 1 << 20):
                return self.reply(400, 'text/plain', b'No')
            body = self.rfile.read(int(size))
            if self.path == '/connect':
                try:
                    d = json.loads(body)
                    out = {'open': self.server.engine.join(d if isinstance(d, dict) else {})}
                except Exception as e:
                    out = {'fault': places.hide(str(e))}
                return self.reply(200, 'application/json', json.dumps(out).encode())
            m = re.fullmatch(r'/(yes|no|again|resend|skip)/(\d+)', self.path)
            if not m:
                return self.reply(404, 'text/plain', b'Not found')
            try:
                shown = json.loads(body)['shown']
            except (ValueError, KeyError, TypeError):
                shown = None
            # the text that the owner saw must still be the text that is waiting
            self.reply(200 if isinstance(shown, str) and self.server.engine.answer(int(m[2]), m[1], shown) else 409, 'text/plain', b'')

        def log_message(self, *a):
            pass

    class Server(ThreadingHTTPServer):
        allow_reuse_address = os.name != 'nt'  # no second copy on the same port
        daemon_threads = True
    srv = Server(('127.0.0.1', port), Web)
    srv.engine, srv.key = engine, key
    return srv


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    run = sub.add_parser('run')
    run.add_argument('--port', type=int, default=8770)
    run.add_argument('--open', action='store_true', help='also open the page in the browser')
    sub.add_parser('check')
    sub.add_parser('start').add_argument('flow')
    a = ap.parse_args()
    if a.cmd == 'run':
        try:
            srv = web(None, a.port)  # first, so that a second copy stops before it touches anything
        except OSError:
            if a.open:
                webbrowser.open(f'http://127.0.0.1:{a.port}/')
            sys.exit('It is already running, or another program uses this port.')
        lock = only_one()  # noqa: F841  kept until the end
        if not lock:
            sys.exit(f'It is already running with the same list, in {DATA}.')
        engine = srv.engine = Engine()
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        print(f'Running. Page: http://127.0.0.1:{a.port}  (Ctrl+C stops it)', engine.warning, flush=True)
        if a.open:
            webbrowser.open(f'http://127.0.0.1:{a.port}/')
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
        now = datetime.now().astimezone()
        Engine(takes_over=False).add(a.flow, f, f'by hand {now.isoformat()}', {'today': f'{now:%Y-%m-%d}'})
        print('Started. It runs in the program that you opened with: auto.py run')


if __name__ == '__main__':
    main()
