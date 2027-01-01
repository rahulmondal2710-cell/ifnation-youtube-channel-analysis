#!/usr/bin/env python3
"""My own automation tool: watches folders and the clock, and does the steps of each flow. Free, on your own computer.

  python3 auto.py run           start it; connect apps and answer questions at http://127.0.0.1:8770
  python3 auto.py check         look for mistakes in the flows
  python3 auto.py start FLOW    start a flow by hand
"""
import argparse, collections, contextlib, errno, hashlib, importlib, json, os, re, secrets, shutil, sqlite3, subprocess, sys, threading, time, urllib.parse, webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import meta
import places
from bangla import CANNOT, bengali, question
from places import Later, Stop

HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get('AUTO_DATA', HERE / 'private'))
FLOWS = Path(os.environ.get('AUTO_FLOWS', HERE / 'flows'))
SETTLE = float(os.environ.get('AUTO_SETTLE', 60))   # a file must rest this long, so half-copied files are left alone
TRIES = 30                                          # with growing waits this is more than a day
FLOOR = datetime(2026, 12, 1, tzinfo=timezone.utc).timestamp()  # this tool was made later, so an earlier clock is wrong
REGISTER = Path(os.environ.get('AUTO_REGISTER') or os.path.expanduser('~/.auto-lists'))  # which copy of a list was used last; outside the folder, because that may be copied
FIRST = ('1-youtube', '2-facebook', '3-instagram')  # ready for the first trial; only the first of them is on
LONGEST = 7 * 3600                                  # no wait is longer; a later time comes from a wrong clock
APPS = json.loads((HERE / 'apps.json').read_text('utf-8'))
BUILT_IN = ('file', 'folder', 'name', 'today', 'sum', 'meta', 'item')  # what a start gives; no step may take these names
MARK = re.compile(r'\{([\w.\u0900-\u0dff\u200c\u200d]+)\}')  # {meta.title}, also with the vowel signs of Indian languages
DAYS = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']


def clean(text):
    """Half an emoji, or a file name that is not text, cannot be written to the list as it is."""
    return text.encode('utf-8', 'backslashreplace').decode()


reading = {}  # thread: [file, bytes read, bytes in all, moment], so that the page can show that a large file is being read


def digest(path):
    h, me = hashlib.sha256(), threading.get_ident()
    with open(path, 'rb') as f:
        try:
            size = os.fstat(f.fileno()).st_size
            while b := f.read(1 << 22):
                h.update(b)
                reading[me] = [Path(path).name, f.tell(), size, time.time()]
        finally:
            reading.pop(me, None)
    return h.hexdigest()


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


JOINED = {}  # name of a step: the module that it came from


def join_steps(module):
    """More kinds of steps, by the contract in PLAN.md: module.STEPS, and Stop, Later, Box and Wrong beside it."""
    for name, s in module.STEPS.items():
        if name == 'each' or STEPS.get(name, s) is not s:
            raise ValueError(f'there are two steps called {name}')
    STEPS.update(module.STEPS)
    JOINED.update(dict.fromkeys(module.STEPS, module))


def optional(name):
    """A part that may be missing. A broken one is told on the page, and the rest still works."""
    try:
        return importlib.import_module(name)
    except ModuleNotFoundError as e:
        if e.name != name:
            broken.append(f'{name}.py: {e}')
    except Exception as e:
        broken.append(f'{name}.py: {type(e).__name__}: {e}')


broken = []
build = optional('build')
for part in filter(None, map(optional, ['logic'])):
    try:
        join_steps(part)
    except Exception as e:
        broken.append(f'{part.__name__}.py: {e}')


def name_faults(steps):
    bad, used = [], set()
    for s in steps:
        name = s.get('name') if isinstance(s, dict) else None
        if name in (None, ''):
            continue
        if not isinstance(name, str) or '.' in name or not MARK.fullmatch('{' + name + '}') or name[0] == '_' or name.isdigit():
            bad.append(f'the name {name!r} must be one word that is no number and does not begin with _')
        elif name in BUILT_IN:
            bad.append(f'the name "{name}" is used by the tool itself, choose another')
        elif name in used:
            bad.append(f'the name "{name}" stands twice')
        else:
            used.add(name)
    return bad


def step_faults(s):
    if not isinstance(s, dict) or s.get('do') not in STEPS:
        return [f'"do" must be one of {", ".join(STEPS)}']
    if s['do'] in JOINED and hasattr(JOINED[s['do']], 'faults'):
        return JOINED[s['do']].faults(s)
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
    return bool(step.get('ask')) if STEPS[step['do']].out == 'own' else wants


PATHS = ('video', 'thumbnail', 'file', 'script', 'to', 'in')


def guard(p):
    """No step may touch the tool's own folder. (What a program does by itself cannot be seen from here.)"""
    for v in [p.get(k) for k in PATHS] + [a for x in (p.get('args') if isinstance(p.get('args'), list) else []) for a in (x, str(x).partition('=')[2])]:
        if v:
            places.keep_out(str(v), DATA / 'accounts')


def own_names(before, ctx):
    """What stands in the owner's own files, or was made here. All else is text from outside: a message, an app, a program, and whatever was made of it."""
    own = {'file', 'folder', 'today', 'sum', 'meta', *(ctx.get('_own') or ())} | (set() if 'item' in ctx else {'name'})
    for i, s in enumerate(before, 1):
        mine = {str(i), s.get('name') or str(i)} - set(BUILT_IN)
        own = own | mine if s.get('do') in ('move', 'voice') else own - mine
    return own


def outside_marks(value, own):
    return [m for m in MARK.finditer(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)) if m[1].split('.')[0] not in own]


def from_outside(step, before, ctx):
    """Does outside text stand in a path, a command or an address of this step? Then the owner looks at it first, whatever "ask" says."""
    return any(outside_marks(step.get(k) or '', own_names(before, ctx)) for k in PATHS + ('args', 'url', 'path', 'query'))


def address_faults(step, before, ctx):
    """Outside text may be looked at and sent, but never decide where to, by whom or what is started. Not even with a yes."""
    own, bad = own_names(before, ctx), []
    for k in ('account', 'channel', 'page', 'instagram', 'method'):
        if outside_marks(step.get(k) or '', own):
            bad.append(f'{k} must stand in the flow itself, not come from outside')
    url, args = step.get('url'), step.get('args')
    if isinstance(url, str) and (m := outside_marks(url, own)) and not re.match(r'https://[^/?#\\]+[/?#]', url[:m[0].start()]):
        bad.append('the address in url must stand in the flow itself, not come from outside')
    if isinstance(args, str) and outside_marks(args, own) or isinstance(args, list) and args and outside_marks(args[0], own):
        bad.append('the program in args must stand in the flow itself, not come from outside')
    return bad


def quote(text):
    """A line break in a title must not look like another line of the question, and letters that turn the writing round are shown as codes."""
    text = re.sub('[\u202a-\u202e\u2066-\u2069]', lambda m: f'<U+{ord(m[0]):04X}>', text)
    return re.sub('\r\n|[\n\r\v\f\x1c-\x1e\x85\u2028\u2029]', '\n    | ', text)


def describe(step, p, pins=None, warn=()):
    """What the owner says yes to, in full. Another address, text or file makes another description, and so a new question."""
    lines = [f'{k}: {v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, default=lambda x: "(missing)")}' for k, v in p.items()]
    if step['do'] == 'app':
        lines.insert(0, 'to: ' + places.parts(places.load(DATA / 'accounts', p['account']).get('base') or '')[0])
    for k in ('video', 'file', 'thumbnail'):
        f = Path(str(p.get(k) or ''))
        if p.get(k) and f.is_file():
            lines.append(f'{k}: {f.stat().st_size} bytes, of {datetime.fromtimestamp(f.stat().st_mtime):%Y-%m-%d %H:%M:%S.%f}' + (f', sum {pins[k][:16]}' if pins and k in pins else ''))
    if step['do'] in ('facebook_video', 'instagram_reel'):
        lines = meta.remarks(step['do'], p, places.load(DATA / 'accounts', p['account'])) + lines
    return places.hide(clean(step['do'] + '\n' + '\n'.join(map(quote, [*warn, *lines]))))


def fill(value, ctx, missing=None):
    """{file} or {meta.title}. A value that is only one such mark keeps its type. missing: stands for an unknown part of something known."""
    def look(path, alone=False):
        v = ctx
        for k in path.split('.'):
            if not isinstance(v, dict) or k not in v:
                if missing is not None and alone and path.split('.')[0] in ctx:
                    return missing
                raise Stop(f'Nothing is known as {{{path}}}')
            v = v[k]
        return v
    if isinstance(value, dict):
        return {k: fill(v, ctx, missing) for k, v in value.items()}
    if isinstance(value, list):
        return [fill(v, ctx, missing) for v in value]
    if not isinstance(value, str):
        return value
    only = MARK.fullmatch(value)
    return look(only[1], True) if only else MARK.sub(lambda m: str(look(m[1])), value)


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
    bad += name_faults([y for s in steps for y in (s, *(s['steps'] if isinstance(s, dict) and isinstance(s.get('steps'), list) else []))])
    ctx = {'item': {}} if isinstance(w, dict) and 'app' in w else {}
    for i, s in enumerate(steps, 1):
        if isinstance(s, dict) and s.get('do') == 'each':  # files must stay where they are while the parts are at work, so nothing follows
            if i != len(steps):
                bad.append(f'step {i}: "each" must be the last step')
            inside = s.get('steps') if isinstance(s.get('steps'), list) else []
            bad += [f'step {i}.{j}: {x}' for j, y in enumerate(inside, 1) for x in step_faults(y) or address_faults(y, steps[:i - 1], ctx) + (['"move" cannot stand inside "each", because the others still need the file'] if y['do'] == 'move' else [])] if inside else [f'step {i}: "each" needs steps of its own']
            continue
        bad += [f'step {i}: {x}' for x in step_faults(s) or address_faults(s, steps[:i - 1], ctx)]
        if isinstance(s, dict) and s.get('go_on') and any(isinstance(x, dict) and x.get('do') == 'move' for x in steps[i:]):
            bad.append(f'step {i}: with "go_on" no "move" may follow, because the file may still be needed')
    return bad


def load_flows():
    out = {}
    for path in sorted(FLOWS.glob('*.json')):
        try:
            f = json.loads(path.read_text('utf-8-sig'))  # Notepad may write a mark in front
            f = f if isinstance(f, dict) else {}
            faults = flow_faults(f)
        except Exception as e:  # a value of a wrong kind somewhere
            f, faults = {}, [f'cannot be read: {e}']
        out[path.stem] = {**f, 'faults': faults}
    return out


# a new list does not know what an earlier copy of the tool has sent
OLD = """{}
এই ভিডিওটা টুল চালু হওয়ার আগে থেকেই ফোল্ডারে ছিল। এটা আগে একবার পাঠানো হয়েছে কি না, টুল জানে না।
আগে পাঠানো হয়ে থাকলে, বা মনে না থাকলে, "না" চাপুন। নতুন ভিডিও হলে "হ্যাঁ"। "হ্যাঁ" দিলে কাজটা শুরু হবে; সবাই দেখতে পাবে এমন কিছুর আগে আবার জিজ্ঞেস করা হবে।"""


AHEAD = """{}
এই ভিডিওর তারিখ এই কম্পিউটারের ঘড়ির চেয়ে এগিয়ে, তাই ঘড়িটা ভুল হতে পারে। ভিডিওটা আগে একবার পাঠানো হয়েছে কি না, টুল বুঝতে পারছে না।
আগে ঘড়িটা ঠিক করুন। আগে পাঠানো হয়ে থাকলে, বা মনে না থাকলে, "না" চাপুন। নতুন ভিডিও হলে "হ্যাঁ"।"""
UNSURE = """টুলের অন্য একটা কপি হয়তো এই কাজটা আগেই করেছে।
আগে হয়ে থাকলে, বা মনে না থাকলে, "না" চাপুন। না হয়ে থাকলে "হ্যাঁ"।"""
CLOCK = 'এই কম্পিউটারের ঘড়িতে ভুল তারিখ ({}) দেখাচ্ছে। তাই টুল থেমে আছে, কিছু পাঠানো হচ্ছে না। তারিখটা ঠিক করুন, টুল নিজে থেকেই আবার চলবে।'
MOVED = """টুলের private ফোল্ডারটা সরানো বা কপি করা হয়েছে, অথবা এর অন্য একটা কপি পরে চালানো হয়েছে।{}
তাই টুল থেমে আছে, কিছু পাঠানো হচ্ছে না। অন্য কপিটা কোন ভিডিও পাঠিয়েছে, এটা তা জানে না।
পুরোনো কপি ভুল করে চালিয়ে থাকলে কিছু চাপবেন না, এই টুলটা বন্ধ করে ঠিক কপিটা চালান।
এখন থেকে এটাই চালাতে চাইলে আগে অন্য কপিটা বন্ধ করুন, তারপর নিচের বোতাম চাপুন। ফোল্ডারে থাকা ভিডিও আর বাকি কাজ পাঠানোর আগে টুল আবার জিজ্ঞেস করবে।"""
NO = 'আপনি না বলেছেন'
REFUSED = (NO, getattr(build, 'LEFT', NO))  # notes of runs that the owner may begin afresh
WARN_TRY = 'An earlier try with this same film ended unclear. It may be there already, or still come. Look there before you say yes.'
WARN_COPY = 'Another copy of this tool may have sent this already. Look there before you say yes.'


def first_flows():
    """For a quite new tool: the flows of the first trial. Returns what went wrong, or nothing."""
    try:
        if any(FLOWS.glob('*.json')):
            return ''
        FLOWS.mkdir(parents=True, exist_ok=True)
        for name in FIRST:
            text = (HERE / 'flows' / f'{name}.json.example').read_text('utf-8')
            Path(json.loads(text)['when']['folder']).expanduser().mkdir(exist_ok=True)
            with open(FLOWS / f'{name}.json', 'x', encoding='utf-8') as f:
                f.write(text)
        return ''
    except (OSError, ValueError) as e:
        return f'The ready flows could not be put in place: {e}'


def read_details(side):
    try:
        return json.loads(side.read_text('utf-8-sig'))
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
        self.warning = ' '.join(filter(None, [only_owner(DATA) if takes_over else '', *broken]))
        self.seen, self.sums, self.asking, self.slots, self.trouble, self.joining, self.stuck = {}, {}, {}, {}, {}, {}, {}
        self.q('PRAGMA journal_mode=WAL')
        self.q('PRAGMA synchronous=FULL')
        self.fresh = new = not self.q("SELECT 1 FROM sqlite_master WHERE name='runs'")
        # ok holds the text that the owner said yes to
        self.q('''CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY, flow TEXT, key TEXT, steps TEXT, ctx TEXT, n INTEGER DEFAULT 0, state TEXT,
                  mem TEXT DEFAULT '{}', tries INTEGER DEFAULT 0, next REAL DEFAULT 0, ok TEXT DEFAULT '', note TEXT DEFAULT '', made REAL, changed REAL, UNIQUE(flow, key))''')
        # one row for each video in each place, whatever flow or file name it came with
        self.q('CREATE TABLE IF NOT EXISTS sent(place TEXT, sum TEXT, run INTEGER, step INTEGER, UNIQUE(place, sum))')
        if 'step' not in [c['name'] for c in self.q('PRAGMA table_info(sent)')]:  # an older list
            self.q('ALTER TABLE sent ADD COLUMN step INTEGER')
        self.q('CREATE TABLE IF NOT EXISTS known(flow TEXT, item TEXT, UNIQUE(flow, item))')  # things in apps that were seen before
        self.q('CREATE TABLE IF NOT EXISTS missed(flow TEXT PRIMARY KEY, made REAL)')
        # what every file was when it was read, so that it is read only once; and when this list began
        self.q('CREATE TABLE IF NOT EXISTS films(path TEXT, size INTEGER, time INTEGER, sum TEXT, UNIQUE(path, size, time))')
        self.q('CREATE TABLE IF NOT EXISTS born(time INTEGER)')
        # tries whose end nobody knows, after which the owner sent the film afresh; and where this list lives, see seal()
        self.q('CREATE TABLE IF NOT EXISTS unclear(place TEXT, sum TEXT, run INTEGER, container TEXT, caption TEXT)')
        self.q("CREATE TABLE IF NOT EXISTS home(id TEXT, place TEXT, stamp TEXT DEFAULT '', next TEXT DEFAULT '', since REAL DEFAULT 0)")
        if new:
            self.reborn()
        self.born = max([r['time'] for r in self.q('SELECT time FROM born')], default=0)
        self.since = max([r['since'] for r in self.q('SELECT since FROM home')], default=0)
        self.where, self.moved, self.ignored = Path(DATA), '', {}
        if takes_over:
            self.seal()
        self.hints, self.resting = {}, {}
        for module in set(JOINED.values()):
            if hasattr(module, 'prepare'):
                try:
                    module.prepare(self.db)
                except Exception as e:  # its own steps will fail, the uploads must not
                    self.warning += f' {module.__name__}.py: {e}'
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

    def reborn(self):
        """What lies in the folders now is older than this list."""
        mark = DATA / f'born.{secrets.token_hex(4)}.tmp'  # the clock of the disk, because it is compared with files
        mark.touch()
        self.born = mark.stat().st_mtime_ns
        mark.unlink()
        self.q('DELETE FROM born')
        self.q('INSERT INTO born VALUES(?)', self.born)

    def seal(self):
        """Is this still the copy of the list that was used last? The list and a file outside its folder carry the same word, and it is a new one at every
        start and before everything that is sent. So a copy, a moved folder and an older state all show, and False is returned: nothing may be sent."""
        with self.lock:
            if self.moved:
                return False
            here, h = os.path.normcase(str(self.where.resolve())), next(iter(self.q('SELECT * FROM home')), None)
            if not h:
                ident = secrets.token_hex(16)
                self.q('INSERT INTO home(id, place) VALUES(?,?)', ident, clean(here))
            else:
                ident = h['id']
                try:
                    last = json.loads((REGISTER / f'{ident}.json').read_text('utf-8'))
                    last = last if isinstance(last, dict) else {}
                except (OSError, ValueError):
                    last = {}
                if h['place'] != clean(here) or h['stamp'] and last.get('stamp') not in (h['stamp'], h['next'] or h['stamp']):
                    other = str(last.get('place') or '')
                    self.moved = MOVED.format(f'\nশেষবার চলেছিল এখান থেকে: {quote(other)}' if other and other != clean(here) else '')
                    return False
            word = secrets.token_hex(16)
            self.q('UPDATE home SET next=?', word)  # first here, so that a power cut between the two is no alarm
            try:
                REGISTER.mkdir(parents=True, exist_ok=True, mode=0o700)
                tmp = REGISTER / f'{ident}.{secrets.token_hex(4)}.tmp'
                with open(tmp, 'w', encoding='utf-8') as f:
                    json.dump({'place': clean(here), 'stamp': word}, f)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(tmp, REGISTER / f'{ident}.json')
            except OSError:  # then only the address of the folder tells
                word = ''
                if 'may go unnoticed' not in self.warning:
                    self.warning = f'{self.warning} {REGISTER} could not be written, so a copy of the tool may go unnoticed.'.strip()
            self.q("UPDATE home SET stamp=?, next=''", word)
            return True

    def here(self, shown):
        """The owner says: this copy is the right one. Whatever another copy may have sent already is asked about."""
        with self.lock:
            if not self.moved or shown != self.moved:
                return False
            with self.together():
                self.since = time.time()
                self.q("UPDATE home SET place=?, stamp='', next='', since=?", os.path.normcase(str(self.where.resolve())), self.since)
                for r in self.q("SELECT id, ctx, state FROM runs WHERE state IN ('ready','asking','failed')"):
                    ctx = {**json.loads(r['ctx']), '_ask': 1 if r['state'] == 'asking' else 2, '_copy': True}
                    self.q("UPDATE runs SET ctx=?, ok='', state=? WHERE id=?", json.dumps(ctx), 'ready' if r['state'] == 'asking' else r['state'], r['id'])
                self.reborn()
            self.moved = ''
            return self.seal()

    def halted(self):
        """Why nothing at all may be done now, or nothing."""
        return self.moved or (CLOCK.format(f'{datetime.now():%Y-%m-%d}') if time.time() < FLOOR else '')

    def note(self, run, **kw):
        kw['changed'] = time.time()
        if 'note' in kw:
            kw['note'] = places.hide(kw['note'])
        self.q(f'UPDATE runs SET {", ".join(k + "=?" for k in kw)} WHERE id=?', *kw.values(), run)

    def part(self, r, i, step, ctx, state, note='', mem=None, next=0, ok=''):
        """One step of a run, with a run of its own, so that it can wait, fail and be tried again alone. Only once, however often this is done."""
        step, key, now = {k: v for k, v in step.items() if k != 'go_on'}, f'{r["key"]} part {i}', time.time()
        ctx = {**ctx, '_own': sorted(own_names(json.loads(r['steps'])[:r['n']], ctx))}  # the new run does not know the earlier steps
        self.q('INSERT OR IGNORE INTO runs(flow, key, steps, ctx, state, mem, next, ok, note, made, changed) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
               r['flow'], key, json.dumps([step]), json.dumps(ctx), state, json.dumps(mem or {}), next, ok, places.hide(note), now, now)
        return self.q('SELECT id FROM runs WHERE flow=? AND key=?', r['flow'], key)[0]['id']

    def add(self, name, flow, key, ctx, ask=''):
        """ask: a question before the first step."""
        self.q('INSERT OR IGNORE INTO runs(flow, key, steps, ctx, state, note, made, changed) VALUES(?,?,?,?,?,?,?,?)',
               name, key, json.dumps(flow['steps']), json.dumps(ctx), 'asking' if ask else 'ready', ask, time.time(), time.time())

    def sum(self, path):
        st = path.stat()
        mark = (str(path), st.st_size, st.st_mtime_ns)
        if mark not in self.sums:
            known = self.q('SELECT sum FROM films WHERE path=? AND size=? AND time=?', *mark)
            self.sums[mark] = known[0]['sum'] if known else digest(path)
            if not known and (path.stat().st_size, path.stat().st_mtime_ns) == mark[1:]:
                self.q('INSERT OR IGNORE INTO films VALUES(?,?,?,?)', *mark, self.sums[mark])
        return self.sums[mark]

    def known_film(self, path):
        """Was this file read before? Nothing is read for the answer."""
        st = path.stat()
        return next((r['sum'] for r in self.q('SELECT sum FROM films WHERE path=? AND size=? AND time=?', str(path), st.st_size, st.st_mtime_ns)), None)

    def look(self, now=None):
        """Start whatever is due. One bad flow or file must not hold up the others."""
        if self.halted():
            return
        if 0 < self.born < FLOOR * 1e9:  # this list began under a wrong clock, so it cannot tell which films are new
            self.reborn()
        now = now or datetime.now().astimezone()
        lists, taken, folders = [], {}, {}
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
            bad, lacking = [], []
            try:
                if 'daily' in w:
                    # also when the computer was off at that minute, as long as it is still that day
                    if f'{now:%H:%M}' >= w['daily'] and DAYS[now.weekday()] in w.get('days', DAYS):
                        due = now.replace(hour=int(w['daily'][:2]), minute=int(w['daily'][3:]), second=0).timestamp()
                        self.add(name, f, base['today'], base, UNSURE if due < self.since else '')
                elif 'every_minutes' in w:
                    slot = int(now.timestamp() // (w['every_minutes'] * 60))
                    self.add(name, f, f'slot {slot}', base, UNSURE if slot * w['every_minutes'] * 60 < self.since else '')
                elif 'folder' in w:
                    home, resting = Path(w['folder']).expanduser(), []
                    if not home.is_dir():
                        bad.append(f'the folder is not there: {home}')
                    films = places.matching(home, w.get('files', '*.mp4'))
                    folders[name] = home
                    taken.setdefault(home, set()).update(films)
                    for path in films:
                        try:
                            said = self.file(name, f, path, base)
                            if said == 'resting':
                                resting.append(path.name)
                            elif said:
                                lacking.append(said)
                        except FileNotFoundError:
                            continue  # moved just now
                        except Exception as e:
                            bad.append(f'{path.name}: {e}')
                    self.resting[name] = resting
            except Exception as e:
                bad.append(f'{type(e).__name__}: {e}')
            lacking.sort(key=lambda x: 'you said no' in x)
            self.tell(name, '; '.join(bad + lacking[:3]), passing=not bad)  # a film often comes before its details, so that is no alarm
        for name, home in folders.items():
            try:
                self.ignored[name] = places.passed_over(home, taken[home])
            except OSError:
                self.ignored[name] = []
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
            got = places.app_call(w['app'], {}, lambda m: None, DATA / 'accounts', must_read=True)
            items, more = got.get('answer'), got.get('more')
            for k in filter(None, str(w.get('list', '')).split('.')):
                items = items[k]
            pairs = [(str(i[w.get('id', 'id')]), i) for i in items]
            where = places.app_request(places.load(DATA / 'accounts', w['app']['account']), w['app'])
            mark = hashlib.sha256(json.dumps([where, w['app'].get('json'), w.get('list'), w.get('id')], sort_keys=True).encode()).hexdigest()[:16]
            kept = f'{name} {mark}'  # another list in the same flow starts afresh
            first = not self.q("SELECT 1 FROM known WHERE flow=? AND item=''", kept)
            seen = bool(self.q("SELECT 1 FROM known WHERE flow=? AND item!='' LIMIT 1", kept))
            old = any(self.q('SELECT 1 FROM known WHERE flow=? AND item=?', kept, ident) for ident, _ in pairs)
            if pairs and not first and not old and (more or more is None and seen):  # only the first page of results is read
                self.q('INSERT OR REPLACE INTO missed VALUES(?,?)', name, time.time())
                self.alert(f'{name}: more new things at once than one look can read. Some may have been missed.')
            self.hints[name] = bool(more)
            again = f'\nsince {self.since}'  # the first look after the list was moved
            unsure = UNSURE if self.since and not first and not self.q('SELECT 1 FROM known WHERE flow=? AND item=?', kept, again) else ''
            for ident, item in pairs:
                if not first and not self.q('SELECT 1 FROM known WHERE flow=? AND item=?', kept, ident):
                    self.add(name, f, f'item {mark} {ident}', {**base, 'name': ident, 'item': item}, unsure)
                self.q('INSERT OR IGNORE INTO known VALUES(?,?)', kept, ident)
            if first:
                self.q("INSERT OR IGNORE INTO known VALUES(?,'')", kept)
            if self.since:
                self.q('INSERT OR IGNORE INTO known VALUES(?,?)', kept, again)
            self.tell(name, '')
        except Later as e:
            self.tell(name, str(e), passing=True)
        except (KeyError, TypeError):
            self.tell(name, 'The answer of the app has no such list or id.')
        except Exception as e:
            self.tell(name, str(e))

    def file(self, name, f, path, base):
        """Starts a run for a film that has come to rest. Returns "resting", or what is missing."""
        side = places.details_of(path)
        if not path.is_file():
            return
        marks = tuple((p.stat().st_size, p.stat().st_mtime_ns) for p in (path, side) if p.is_file())
        old = self.seen.get((name, path))
        if not old or old[0] != marks:
            self.seen[(name, path)] = old = (marks, time.monotonic())
        if old[1] + SETTLE > time.monotonic():
            return None if self.known_film(path) else 'resting'
        if f['when'].get('needs_details', True) and not side.is_file():
            if (known := self.known_film(path)) and self.q('SELECT 1 FROM runs WHERE flow=? AND key=?', name, known):
                return
            near = [x.name for x in (path.with_suffix('.json.txt'), path.with_name(path.name + '.json'), path.with_suffix('.txt')) if x.is_file()]
            return f'{path.name}: {near[0]} must be renamed {side.name}' if near else f'{path.name}: the details are missing, {side.name}'
        key, meta = self.sum(path), {}
        if side.is_file():
            meta = read_details(side)
            if isinstance(meta, dict) and '_fault' in meta:
                key = f'bad details {key} {marks[-1][1]}'
        for r in self.q("SELECT ctx, changed FROM runs WHERE flow=? AND key=? AND state='stopped' AND note IN (?,?)", name, key, *REFUSED):
            was = Path(json.loads(r['ctx']).get('file') or path)
            if side.is_file() and side.stat().st_mtime > r['changed'] or was != path and not was.is_file():
                return f'{path.name}: you said no to this film, and it was changed since. Press "try again" beside it to begin afresh.'
            return
        st, ask = path.stat(), ''
        if not key.startswith('bad '):
            ask = OLD if max(st.st_mtime_ns, st.st_ctime_ns) < self.born else AHEAD if st.st_mtime > time.time() + 86400 else ''
        self.add(name, f, key, {**base, 'file': str(path), 'name': path.stem, 'folder': str(path.parent), 'meta': meta, 'sum': self.sum(path)},
                 ask=ask and ask.format(quote(path.name)))

    def work(self):
        """Do one step of every run that is ready."""
        for rid in list(self.stuck):
            self.unstick(rid)
        if self.halted():
            return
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
            p = self.filled(step, ctx, steps[:n])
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
            pins = {} if looking else self.pins(step, p)
            if step['do'] == 'app' and 'file' in pins:
                mem['film'] = ctx['sum'] if p['file'] == ctx.get('file') and ctx.get('sum') else pins['file']
            if 'thumbnail' in pins:
                mem['pic'] = pins['thumbnail']  # only these bytes may go
            warn = self.doubts(rid, step, p, ctx, pins) if upload else []
            own, forced = STEPS.get(step['do'], STEPS['app']).out == 'own', ctx.get('_ask')  # see answer() and here()
            forced = bool(warn) or forced and (not own or forced == 1 and step['do'] not in JOINED)
            if (forced or must_ask(step, p) or from_outside(step, steps[:n], ctx)) and not mem.get('thumb') and not looking:
                text = describe(step, p, pins, warn)
                if not str(r['ok']).endswith(text):
                    self.free(rid, n, mem)
                    up = ('The video itself was sent already, with its earlier title and text. Only the thumbnail is still to come.\n' if 'id' in mem else
                          'The last piece broke off. If the video did arrive, it stays as it was sent. If not, it goes afresh like this.\n' if mem.get('sent_all') else '')
                    self.note(rid, state='asking', note=(WARN_COPY + '\n' if ctx.get('_copy') else '') + up + text)
                    return self.alert(f'Waiting for your yes: {r["flow"]}')
            if not own and not self.seal():
                return self.note(rid, state='ready')
            if upload:
                place = self.place(p)
                if step['do'] == 'instagram_reel':
                    mem['tries'] = [list(x) for x in self.q('SELECT DISTINCT container, caption FROM unclear WHERE place=? AND sum=? AND (run!=? OR caption!=?)', place, total, rid, p['caption'])]
                self.q('INSERT OR IGNORE INTO sent(place, sum, run, step) VALUES(?,?,?,?)', place, total, rid, n)
                old = self.q('SELECT run, step FROM sent WHERE place=? AND sum=?', place, total)[0]
                if old['run'] != rid or old['step'] not in (None, n):
                    raise Stop('This same video was already sent there. It was not sent twice.')
            self.note(rid, state='working', note=step['do'])
            if step['do'] in JOINED:
                return self.joined(r, step, p, ctx, mem)
            out = STEPS[step['do']].run(p, mem, lambda m: self.note(rid, mem=json.dumps(m)))
        except places.Changed as e:  # it is looked at afresh, and so asked again when it needs a yes
            if r['tries'] >= TRIES:
                return self.fail(r, mem, str(e))
            return self.note(rid, state='ready', tries=r['tries'] + 1, next=0, note=str(e))
        except Later as e:
            tries = r['tries'] + 1
            if tries > TRIES:
                return self.fail(r, mem, f'Gave up after {TRIES} tries. {e}')
            wait = e.minutes or min(60, 2 ** (tries - 1))
            if step.get('go_on') is True and (tries > 5 or wait >= 60):
                return self.leave(r, step, ctx, mem, 'ready', f'Trying again by itself. {e}', time.time() + wait * 60)
            return self.note(rid, state='ready', tries=tries, next=time.time() + wait * 60, note=f'Trying again in {wait} min. {e}')
        except Exception as e:
            unread = isinstance(ctx.get('meta'), dict) and ctx['meta'].get('_fault')  # of the whole run, so it stays one run with one button
            clear = (Stop, getattr(JOINED.get(step['do']), 'Wrong', Stop))
            text = str(e) if isinstance(e, clear) else f'Unexpected: {type(e).__name__}: {e}'
            if step.get('go_on') is True and not unread:
                self.free(rid, n, mem)
                self.leave(r, step, ctx, mem, 'failed', text)
                return self.alert(f'Stopped: {r["flow"]}: {text}')
            return self.fail(r, mem, text)
        self.finish(r, step, ctx, out)

    def joined(self, r, step, p, ctx, mem):
        """A step of another module. run(p, ctx, box) gives a dict of results, or Stop(reason), or Later(until, note)."""
        s, module, rid = STEPS[step['do']], JOINED[step['do']], r['id']
        if not getattr(s, 'repeat', True):
            if mem.get('sending'):
                raise Stop('This step was cut off midway. Look at what it has done before starting it afresh.')
            self.note(rid, mem=json.dumps({**mem, 'sending': True}))
        # what a shared step does, and that it is done, are written down together or not at all
        with self.together() if getattr(s, 'shared', False) else contextlib.nullcontext():
            now = time.time()
            box = module.Box(mem, f'{rid}-{r["made"]}', r['n'], now, self.db if getattr(s, 'shared', False) else None)
            out = s.run(p, ctx, box)
            if isinstance(out, module.Stop):
                self.note(rid, state='stopped', note=out.reason)
            elif isinstance(out, module.Later):  # no try is counted. A far time is looked at on the way, so it never looks like a wrong clock
                self.note(rid, state='ready', mem=json.dumps(box.mem), next=min(max(float(out.until), now + 1), now + LONGEST - 60), note=out.note)
            else:
                self.finish(r, step, ctx, out)

    def finish(self, r, step, ctx, out):
        rid, n, steps = r['id'], r['n'], json.loads(r['steps'])
        ctx[str(n + 1)] = out
        if step.get('name') and step['name'] not in BUILT_IN and step['name'] != '_own':
            ctx[step['name']] = out
        self.note(rid, n=n + 1, ctx=json.dumps(ctx), mem='{}', tries=0, next=0, ok='', state='done' if n + 1 == len(steps) else 'ready', note=str(out.get('link') or out.get('id') or ''))

    def filled(self, step, ctx, before=()):
        if bad := address_faults(step, before, ctx):
            raise Stop('; '.join(bad))
        given, own = {k: v for k, v in step.items() if k not in ('do', 'ask', 'go_on')}, own_names(before, ctx)
        for k in ('url', 'path'):  # outside text stays one piece of the address; it cannot add a folder, a question mark or ".."
            if isinstance(given.get(k), str):
                for m in reversed(outside_marks(given[k], own)):
                    given[k] = given[k][:m.start()] + urllib.parse.quote(str(fill(m[0], ctx)), safe='') + given[k][m.end():]
        p = self.beside(fill(given, ctx, getattr(JOINED.get(step['do']), 'MISSING', None) if getattr(STEPS[step['do']], 'missing', False) else None), ctx)
        guard(p)
        return p

    @staticmethod
    def place(p):
        return str(p.get('channel') or p.get('page') or p.get('instagram'))

    def pins(self, step, p):
        """The sums of the files that go out. They stand in the question, and only these bytes are sent."""
        if STEPS.get(step['do'], STEPS['app']).out == 'own':
            return {}
        return {k: digest(p[k]) if k == 'thumbnail' else self.sum(Path(p[k])) for k in ('video', 'thumbnail', 'file') if p.get(k) and Path(str(p[k])).is_file()}

    def doubts(self, rid, step, p, ctx, pins):
        """Was this film tried there before, with an end that nobody knows? After "no" also by this same run."""
        if STEPS[step['do']].out == 'public' and self.q('SELECT 1 FROM unclear WHERE place=? AND sum=? AND (run!=? OR ?)', self.place(p), pins.get('video', ''), rid, int(ctx.get('_ask') or 0)):
            return [WARN_TRY]
        return []

    def beside(self, p, ctx):
        """A thumbnail may be named without its folder: then it lies beside the video."""
        if isinstance(p.get('thumbnail'), str) and p['thumbnail'].strip():
            pic = Path(p['thumbnail'].strip()).expanduser()
            p['thumbnail'] = str(pic if pic.is_absolute() or not ctx.get('folder') else Path(ctx['folder']) / pic)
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
                p = self.filled(s, ctx, json.loads(r['steps'])[:r['n']])
                STEPS[s['do']].check(p)
                if s['do'] in places.PLACES:
                    places.right_place(s['do'], p, DATA / 'accounts')
                pins = self.pins(s, p)
                text = describe(s, p, pins, self.doubts(r['id'], s, p, ctx, pins))
            except Stop as e:
                fault = str(e)
            parts.append((i, s, text, fault))
            shown.append(f'\n{i}. ' + (text or f'{s["do"]}\n' + quote(CANNOT + fault)))
        if all(x[3] for x in parts):
            raise Stop('; '.join(f'{s["do"]}: {fault}' for _, s, _, fault in parts))
        text = places.hide(clean('\n'.join(shown)))
        if not str(r['ok']).endswith(text):
            self.note(r['id'], state='asking', note=(WARN_COPY + '\n' if ctx.get('_copy') else '') + text)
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
            url = json.loads((DATA / 'settings.json').read_text('utf-8-sig'))['alert_url']
        except (OSError, ValueError, KeyError, TypeError):
            return
        threading.Thread(target=send, daemon=True).start()

    def same_film(self, ctx):
        """Is the file at this place still the one that the run is about?"""
        try:
            return bool(ctx.get('file')) and (not ctx.get('sum') or self.sum(Path(ctx['file'])) == ctx['sum'])
        except OSError:
            return False

    def found(self, ctx):
        """Where the film of a run lies now, when it was renamed since. If it lies there under two names, the one whose details were written last."""
        there, old = [], Path(ctx.get('file') or '')
        for f in self.q('SELECT path, size, time FROM films WHERE sum=?', ctx.get('sum') or ''):
            with contextlib.suppress(OSError):
                p = Path(f['path'])
                if (p.stat().st_size, p.stat().st_mtime_ns) == (f['size'], f['time']):
                    there.append(p)
        there = [p for p in there if p.parent == old.parent] or there
        written = {p: side.stat().st_mtime_ns if (side := places.details_of(p)).is_file() else 0 for p in there}
        return max(there, key=lambda p: (written[p], p == old), default=None)

    def corrected(self, r, mem, whole=False):
        """The steps of a run with the accounts and numbers that stand in the flow now. None when nothing was corrected, or when something was sent.
        whole: with everything that stands there now; only for a run in which every step is asked about."""
        flow = load_flows().get(r['flow'])
        if not flow or flow['faults'] or any(mem.get(k) for k in ('sending', 'sent_all', 'id')):
            return
        steps, now = json.loads(r['steps']), flow['steps']
        if m := re.search(r' part (\d+)(?:\.(\d+))?$', r['key']):  # a part of another run
            now = now[int(m[1]) - 1:int(m[1])]
            now = now[0].get('steps', [])[int(m[2]) - 1:int(m[2])] if m[2] and now else now
        if len(steps) != len(now):
            return

        def renew(old, new):
            if old['do'] != new['do']:
                return old
            if whole:
                return new
            if old['do'] == 'each':
                return {**old, 'steps': [renew(a, b) for a, b in zip(old['steps'], new['steps'])]} if len(old['steps']) == len(new['steps']) else old
            return {**old, **{k: new[k] for k in ('account', 'channel', 'page', 'instagram') if k in old and k in new}}
        out = steps[:r['n']] + [renew(a, b) for a, b in zip(steps[r['n']:], now[r['n']:])]
        return out if out != steps else None

    def answer(self, rid, what, shown=None):
        """The owner's buttons. Each works only in the state it belongs to, and only for the text that the page showed."""
        fits = {'yes': ['asking'], 'no': ['asking'], 'afresh': ['stopped'], 'again': ['failed', 'ready'], 'resend': ['failed'], 'skip': ['failed']}[what]
        r = next(iter(self.q('SELECT ctx FROM runs WHERE id=?', rid)), None)
        same, film = bool(r) and self.same_film(json.loads(r['ctx'])), None  # a large file takes a while, so before the lock
        if r and what == 'afresh' and json.loads(r['ctx']).get('file'):
            film = self.found(json.loads(r['ctx']))
            same = same or bool(film)
        with self.lock:
            r = next(iter(self.q('SELECT * FROM runs WHERE id=?', rid)), None)
            if not r or r['state'] not in fits or (shown is not None and shown != r['note']):
                return False
            ctx, mem = json.loads(r['ctx']), json.loads(r['mem'])
            # resend: only after the owner has looked and seen that it is not there. skip: the video is there, go on without the thumbnail
            if (what == 'resend' and 'id' in mem) or (what == 'skip' and 'id' not in mem):
                return False
            if what == 'afresh' and r['note'] not in REFUSED:
                return False
            if what == 'no':
                self.free(rid, r['n'], mem)
                self.note(rid, state='stopped', note=NO)
                return True
            if film:
                ctx.update(file=str(film), name=film.stem, folder=str(film.parent))
            new = {'state': 'ready', 'next': 0, **({'ok': r['note']} if what == 'yes' else {'tries': 0})}
            if what == 'afresh':  # after a no, nothing goes by itself any more: every step that sends something asks
                ctx['_ask'] = 1
                new.update(ok='', note='', ctx=json.dumps(ctx))
            elif what == 'yes' and ctx.get('_ask') == 1:
                ctx['_ask'] = 2
                new['ctx'] = json.dumps(ctx)
            if what == 'resend':  # what becomes of the earlier try is not known, whoever sends this film there later
                for s in self.q('SELECT place, sum FROM sent WHERE run=? AND step=?', rid, r['n']):
                    self.q('INSERT INTO unclear VALUES(?,?,?,?,?)', s['place'], s['sum'], rid, mem.get('container') or '', mem.get('caption') or '')
            if what in ('resend', 'skip'):
                tried = [*(mem.get('before') or []), *([mem['container']] if mem.get('container') else [])]  # Instagram is asked about these first
                new['mem'] = json.dumps({**mem, 'thumb': True} if what == 'skip' else {'before': tried, 'film': mem.get('film')} if tried else {})
            if (what == 'again' and r['state'] == 'failed' or what == 'afresh') and (steps := self.corrected(r, mem, what == 'afresh')):
                new['steps'] = json.dumps(steps)
            side = places.details_of(Path(ctx['file'])) if same else None  # a newer film with the same name has other details
            if side and side.is_file() and what != 'skip':  # the owner may have corrected the details; what differs is asked again
                try:
                    ctx['meta'] = read_details(side)
                except OSError as e:
                    ctx['meta'] = {'_fault': f'{side.name} cannot be read: {e}'}
                new['ctx'] = json.dumps(ctx)
                if r['key'].startswith('bad details ') and ' part ' not in r['key'] and not (isinstance(ctx['meta'], dict) and '_fault' in ctx['meta']):  # one run for each video
                    if self.q('SELECT 1 FROM runs WHERE flow=? AND key=?', r['flow'], ctx['sum']):
                        self.note(rid, state='stopped', note='The corrected details have a run of their own already.')
                        return True
                    new['key'] = ctx['sum']
            self.note(rid, **new)
            return True

    def listing(self):
        missed = {r['flow']: r['made'] for r in self.q('SELECT * FROM missed WHERE made>?', time.time() - 7 * 86400)}
        flows = {k: {'on': bool(f.get('on')), 'faults': f['faults'] + ([self.trouble[k]] if k in self.trouble else []), 'when': f.get('when'), 'title': str(f.get('title') or ''),
                     'missed': missed.get(k, 0), 'pages': self.hints.get(k, False), 'notes': self.notes(f), 'resting': self.resting.get(k, [])[:3], 'ignored': self.ignored.get(k, [])[:5] if f.get('on') else []} for k, f in load_flows().items()}
        for f in flows.values():
            f['say'] = [bengali(x) for x in f['faults']]
        runs = []
        for r in self.q("SELECT * FROM runs WHERE state='asking' ORDER BY id DESC") + self.q("SELECT * FROM runs WHERE state!='asking' ORDER BY state='failed' DESC, id DESC LIMIT 100"):
            steps = json.loads(r['steps'])
            runs.append({'say': bengali(r['note']) if r['state'] in ('failed', 'ready', 'stopped') else question(r['note']), **{k: r[k] for k in ('id', 'flow', 'n', 'state', 'note', 'changed')}, 'all': len(steps), 'fresh': r['state'] == 'stopped' and r['note'] in REFUSED, 'do': steps[min(r['n'], len(steps) - 1)].get('do', ''),
                         'name': json.loads(r['ctx']).get('name', ''), 'up': json.loads(r['mem']).get('id', '')})
        apps = []
        for p in sorted((DATA / 'accounts').glob('*.json')):
            try:
                a = json.loads(p.read_text('utf-8'))
                # never the keys
                apps.append({'name': p.stem, 'kind': a['kind'], 'id': a.get('channel') or a.get('page') or a.get('instagram') or '', 'at': '' if 'api.telegram.org' in (a.get('base') or '') else a.get('base') or '', 'title': a.get('title', '')})
            except (ValueError, OSError, KeyError, TypeError, AttributeError):
                apps.append({'name': p.stem, 'kind': 'broken', 'id': '', 'at': '', 'title': ''})
        busy = [list(x) for x in list(reading.values())]
        try:
            tables = self.tables()
        except sqlite3.Error:
            tables = []
        return {'moved': self.moved, 'halted': self.halted(), 'flows': flows, 'runs': runs, 'tables': tables, 'beat': max([self.beat, *(x[3] for x in busy)]), 'reading': [{'name': x[0], 'percent': int(100 * x[1] / max(x[2], 1))} for x in busy if x[2] > 1 << 26], 'warning': self.warning, 'warned': bengali(self.warning), 'builder': bool(build and Path(build.PAGE).is_file()), 'accounts': apps, 'joining': self.joining, 'joined': {k: v if v in ('done', 'waiting') else bengali(v) for k, v in list(self.joining.items())},
                'apps': {k: {'title': a['title'], 'ask': a['ask'], 'help': a.get('help', ''), 'tried': a.get('tried', False)} for k, a in APPS.items()}}

    def tables(self):
        """The owner's own tables, of the part that keeps them."""
        if not any(hasattr(m, 'csv_bytes') for m in JOINED.values()):
            return []
        return [dict(r) for r in self.q('SELECT n.name, count(r.id) AS rows FROM table_names n LEFT JOIN table_rows r ON r.name=n.name GROUP BY n.name ORDER BY n.name')]

    def csv(self, name):
        """A table for a spreadsheet, or None when there is no such table."""
        part = next((m for m in JOINED.values() if hasattr(m, 'csv_bytes')), None)
        with self.lock:
            try:
                return part and part.csv_bytes(self.db, name)
            except part.Wrong:
                return None

    def notes(self, f):
        """What is wrong with the numbers of a flow, before the first film comes."""
        out = []
        for s in (x for y in (f.get('steps') or [] if not f['faults'] else []) for x in (y.get('steps') or [y])):
            if s.get('do') in places.PLACES and not MARK.search(f'{s.get("account")}{s.get(places.PLACES[s["do"]][0])}'):
                try:
                    places.right_place(s['do'], s, DATA / 'accounts')
                except Stop as e:
                    out.append(bengali(str(e)))
        return list(dict.fromkeys(out))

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
CLOSED = '''<!doctype html><html lang="bn"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>আমার অটোমেশন</title>
<body style="max-width:620px;margin:40px auto;padding:0 16px;font:17px/1.6 system-ui,'Noto Sans Bengali',sans-serif"><h1>পাতাটা বন্ধ আছে</h1>
<p>নিরাপত্তার জন্য এই পাতা শুধু টুলের নিজের লিঙ্ক থেকে খোলে।</p><p>Windows-এ <b>start.bat</b>-এ আবার দুবার ক্লিক করুন। Mac বা Linux-এ টার্মিনালে <b>sh start.sh</b> লিখুন। টুল আগে থেকে চালু থাকলেও অসুবিধা নেই, শুধু পাতাটা খুলবে।</p></html>'''.encode()


def go_to(address):
    """A page that leads on without leaving an entry in the history."""
    return f'<!doctype html><meta charset="utf-8"><meta name="referrer" content="no-referrer"><title>...</title><script>location.replace({json.dumps(address)})</script>'


def web(engine, port):
    """The page. The engine may also come later, as server.engine. Only a browser with the cookie sees anything; see invite()."""
    key = secrets.token_urlsafe(32)  # new at each start, written only into the page; whoever presses a button must have read the page
    ticket, once, gate = secrets.token_urlsafe(32), [None], threading.Lock()
    cookie = f'auto{port}'  # cookies do not tell ports apart
    hosts = {f'127.0.0.1:{port}', f'localhost:{port}'}

    class Web(BaseHTTPRequestHandler):
        timeout = 30

        def reply(self, code, kind, body, more=()):
            self.send_response(code)
            self.send_header('Content-Type', kind + '; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('X-Frame-Options', 'DENY')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Referrer-Policy', 'no-referrer')
            for h in more:
                self.send_header(*h)
            self.end_headers()
            self.wfile.write(body)

        def ours(self):
            # refuses other websites that are open in the same browser
            if self.headers.get('Host') in hosts and self.headers.get('Origin') in (None, *('http://' + h for h in hosts)):
                return True
            self.reply(403, 'text/plain', b'No')

        def known(self):
            """Has this browser come in by a link of the tool?"""
            given = [c.partition('=')[2] for c in self.headers.get('Cookie', '').split('; ') if c.partition('=')[0] == cookie]
            return any([secrets.compare_digest(g.encode('utf-8', 'replace'), ticket.encode()) for g in given])

        def enter(self):
            """The one-time link. It is used up at once, and the file gets a new one."""
            given = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(self.path).query)).get('once', '')
            with gate:
                fits = bool(once[0]) and secrets.compare_digest(given.encode('utf-8', 'replace'), once[0].encode())
                if fits:
                    once[0] = None
            if not fits:
                return self.reply(403, 'text/html', CLOSED)
            try:
                self.server.invite()
            except OSError as e:
                print('The next link could not be written:', e, flush=True)
            self.reply(200, 'text/html', go_to('/').encode(), [('Set-Cookie', f'{cookie}={ticket}; HttpOnly; SameSite=Strict; Path=/')])

        def built(self, body=b''):
            """Whatever belongs to the builder page, when there is one."""
            path = self.path.split('?')[0]
            if not build or path != '/build' and not path.startswith('/build/'):
                return False
            try:
                out = build.handle(sys.modules[__name__], self.server.engine, self.command, path, body, key)
            except Exception as e:
                out = 500, 'text/plain', places.hide(f'{type(e).__name__}: {e}').encode()
            if out:
                self.reply(*out)
            return bool(out)

        def do_GET(self):
            if self.ours():
                if self.path.startswith('/open?'):
                    self.enter()
                elif not self.known():
                    self.reply(200 if self.path == '/' else 403, 'text/html', CLOSED)
                elif self.built():
                    pass
                elif self.path.startswith('/table/') and self.server.engine:
                    data = self.server.engine.csv(urllib.parse.unquote(self.path[7:]))
                    if data is None:
                        return self.reply(404, 'text/plain', b'Not found')
                    self.reply(200, 'text/csv', data, [('Content-Disposition', 'attachment; filename="table.csv"')])
                elif self.path == '/':
                    self.reply(200, 'text/html', PAGE.read_bytes().replace(b'__KEY__', key.encode()))
                elif self.path == '/list':
                    self.reply(200, 'application/json', json.dumps(self.server.engine.listing()).encode())
                else:
                    self.reply(404, 'text/plain', b'Not found')

        def do_POST(self):
            if not self.ours():
                return
            if not self.known() or not secrets.compare_digest(self.headers.get('X-Auto-Key', '').encode('utf-8', 'replace'), key.encode()):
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
                    out = {'fault': places.hide(str(e)), 'say': bengali(places.hide(str(e)))}
                return self.reply(200, 'application/json', json.dumps(out).encode())
            if self.built(body):
                return
            m = re.fullmatch(r'/(yes|no|again|afresh|resend|skip|here)/(\d+)', self.path)
            if not m:
                return self.reply(404, 'text/plain', b'Not found')
            try:
                shown = json.loads(body)['shown']
            except (ValueError, KeyError, TypeError):
                shown = None
            # the text that the owner saw must still be the text that is waiting
            e = self.server.engine
            self.reply(200 if isinstance(shown, str) and (e.here(shown) if m[1] == 'here' else e.answer(int(m[2]), m[1], shown)) else 409, 'text/plain', b'')

        def log_message(self, *a):
            pass

    class Server(ThreadingHTTPServer):
        allow_reuse_address = os.name != 'nt'  # no second copy on the same port
        daemon_threads = True
    srv = Server(('127.0.0.1', port), Web)

    def invite():
        """Writes private/open.html, which opens the page once. Only the owner can read that folder, and no address with a secret stands in a command line,
        a log or the history of the browser."""
        link = secrets.token_urlsafe(32)
        file = DATA / 'open.html'
        tmp = DATA / f'open.{secrets.token_hex(4)}.tmp'
        with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w', encoding='utf-8') as f:
            f.write(go_to(f'http://127.0.0.1:{srv.server_port}/open?once={link}'))
        with gate:
            once[0] = link
        os.replace(tmp, file)
        return file
    srv.engine, srv.key, srv.cookie, srv.invite = engine, key, f'{cookie}={ticket}', invite
    return srv


def who_has(port):
    """Why the port is not free, in true words, and whether it is this very list that is at work."""
    if (DATA / 'lock').is_file():
        lock = only_one()
        if not lock:
            return 'It is already running.', True
        lock.close()
    try:
        ours = '<title>আমার অটোমেশন</title>'.encode() in places.call('GET', f'http://127.0.0.1:{port}/', timeout=5)[2]
    except (Later, Stop):
        ours = False
    if ours:
        return 'Another copy of this tool is already running, from another folder. Close that one first. This copy has not started.', False
    return f'Port {port} is used by another program or closed by the system. The tool is NOT running. Close that program, or start with another port: --port {port + 1 if port < 65535 else 8771}', False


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
            why, mine = who_has(a.port)
            if mine and a.open and (DATA / 'open.html').is_file():
                webbrowser.open((DATA / 'open.html').as_uri())
                why += ' The page opens in the browser.'
            sys.exit(why)
        lock = only_one()  # noqa: F841  kept until the end
        if not lock:
            sys.exit(f'It is already running with the same list, in {DATA}.')
        engine = Engine()
        if engine.fresh:
            engine.warning = f'{engine.warning} {first_flows()}'.strip()
        srv.engine = engine
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        door = srv.invite()
        print(f'Running. To see the page, open this file: {door}  (Ctrl+C stops it)', engine.warning, flush=True)
        if a.open:
            webbrowser.open(door.as_uri())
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
