"""The page on which a job is made without code: what the page may ask, and how its answers become a flow file. Standard library only.

auto.py joins it with build.handle(). The page never sends a flow. It sends a draft: a start and steps from catalog.json with their fields. The flow is
made here, checked by the engine's own check, and always saved switched off. What the page does not understand stays as it is in the file.
"""
import contextlib, hashlib, json, os, re, secrets, threading, time, urllib.parse
from datetime import datetime
from pathlib import Path

from bangla import bengali
from places import details_of, matching

HERE = Path(__file__).resolve().parent
PAGE = HERE / 'build.html'
CATALOG = json.loads((HERE / 'catalog.json').read_text('utf-8'))
LARGEST = 1 << 18        # bytes of one question from the page
MOST_STEPS = 30
VIDEOS = ('.mp4', '.mov', '.m4v', '.mkv', '.webm')
MARK = re.compile(r'\{([\w.\u0900-\u0dff\u200c\u200d]+)\}')  # as in auto.py; a test compares them
DAYS = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']
KEPT_KEYS = ('title', 'on', 'when', 'steps')
TURNING = re.compile('[\x00-\x08\x0b-\x1f\x7f\u202a-\u202e\u2066-\u2069]')
LEFT = 'চালু করার সময় এটা আগে থেকেই ছিল, তাই বাদ রাখা হয়েছে।'
turn = threading.RLock()  # one change at a time


class No(Exception):
    """Something the owner can put right. at: the step and field that it is about."""
    def __init__(self, text, step=None, field=None):
        super().__init__(text)
        self.step, self.field = step, field


class Changed(No):
    """The flow is no longer the one that the page was showing."""


class Foreign(Exception):
    """Written by hand in a way that this page does not know."""


# ---- faults of the engine, in Bengali

FAULTS = [
    (r'"go_on" no "move"', 'যে ধাপ আটকালেও বাকিরা এগোয়, তার পরে ফাইল সরানো যায় না, কারণ ফাইলটা তখনও লাগতে পারে। ওই টিকটা তুলে দিন।'),
    (r'"each" must be the last', 'একসঙ্গে পাঠানো ধাপগুলো সবার শেষে থাকতে হবে।'),
    (r'must stand in the flow itself', 'বাইরে থেকে আসা লেখা দিয়ে ঠিকানা, অ্যাকাউন্ট বা প্রোগ্রাম ঠিক করা যায় না।'),
    (r'^(step \d+: )?the name ', 'হাতে লেখা একটা ধাপের নাম চলে না, বা দুবার আছে। ফাইলে সেটা বদলান।'),
    (r'there are no steps', 'অন্তত একটা ধাপ লাগবে।'),
    (r'"when" needs|daily must|days must|app needs|folder and files|every_minutes must', 'শুরুটা ঠিক নেই।'),
    (r'title is missing', 'শিরোনাম নেই।'),
    (r'title is over 100', 'শিরোনাম ১০০ অক্ষরের বেশি, বা তাতে < বা > আছে।'),
    (r'description is over 5000', 'বর্ণনা বেশি লম্বা, বা তাতে < বা > আছে।'),
    (r'half an emoji', 'লেখায় একটা ভাঙা অক্ষর আছে।'),
    (r'tags are over 500', 'ট্যাগ বেশি হয়ে গেছে, কিছু কমান।'),
    (r'(made_for_kids|realistic_ai|ai_label.*) must be answered', 'হ্যাঁ বা না, একটা উত্তর বাকি আছে।'),
    (r'the thumbnail must be', 'থাম্বনেলের ছবিটা নেই, বা ২ MB-র বেশি।'),
    (r'the video is not there', 'ভিডিওটা পাওয়া গেল না।'),
    (r'caption is missing', 'সঙ্গের লেখাটা নেই।'),
    (r'over 2200 letters', 'লেখাটা ২২০০ অক্ষরের বেশি।'),
    (r'more than five hashtags', 'পাঁচটার বেশি হ্যাশট্যাগ আছে।'),
    (r'more than 20 people', '২০ জনের বেশি মানুষের নাম আছে।'),
    (r'outside link', 'লেখায় বাইরের লিঙ্ক আছে। Facebook আর Instagram-এ লিঙ্ক দেবেন না।'),
    (r'says subscribe', 'Facebook আর Instagram-এ "সাবস্ক্রাইব" নয়, "ফলো" লিখুন।'),
    (r'at most 300 MB', 'রিলের ভিডিও mp4 বা mov, বেশি হলে ৩০০ MB।'),
    (r'3 seconds to 15 minutes', 'রিল ৩ সেকেন্ড থেকে ১৫ মিনিটের মধ্যে হতে হবে।'),
    (r'at most 1920 wide|pictures a second|H264 or HEVC|sound must be AAC|cannot be read$', 'Instagram এই ভিডিওটা এভাবে নেবে না: মাপ, গতি বা ধরন মিলছে না।'),
    (r'is not connected', 'অ্যাকাউন্টটা এখন জোড়া নেই।'),
    (r'sign-in .* is broken', 'অ্যাকাউন্টের সংযোগটা নষ্ট। আবার জুড়ুন।'),
    (r'folder of the tool.s own keys|tool.s own files', 'এই জায়গাটা টুলের নিজের চাবির ফোল্ডার, ব্যবহার করা যায় না।'),
    (r'Nothing is known as \{(?P<what>[\w.]+)\}', 'এই তথ্যটা পাওয়া গেল না: {what}'),
    (r'(?P<what>\S+\.json) cannot be read', 'তথ্যের ফাইলটা পড়া গেল না: {what}'),
]


def in_bengali(text):
    for pattern, ours in FAULTS:
        if m := re.search(pattern, text):
            return ours.format(**m.groupdict())
    return bengali(text)


# ---- places on the disk

def disks(windows=os.name == 'nt'):
    """Other disks of this computer. Never the one that the system runs from."""
    if windows:
        system = os.environ.get('SystemDrive', 'C:').upper()
        found = [Path(f'{c}:\\') for c in 'DEFGHIJKLMNOPQRSTUVWXYZAB' if f'{c}:' != system]
    else:
        found = [p for top in ('/Volumes', '/mnt', '/media', f'/media/{Path.home().name}', f'/run/media/{Path.home().name}') if Path(top).is_dir() for p in sorted(Path(top).iterdir())]
    out = []
    for p in found:
        with contextlib.suppress(OSError):
            if p.is_dir() and not p.is_symlink() and (windows or os.path.ismount(p)):
                out.append(str(p))
    return out


def allowed(tool):
    """The disks that the owner has opened for jobs, by a press on the page."""
    try:
        d = json.loads((Path(tool.DATA) / 'disks.json').read_text('utf-8'))
        return [x for x in d if isinstance(x, str)] if isinstance(d, list) else []
    except (OSError, ValueError):
        return []


def allow(tool, d):
    """Only a whole disk, and only one that this computer has just now. Nothing is written on it."""
    if d.get('disk') not in disks():
        raise No('এই ডিস্কটা এখন পাওয়া যাচ্ছে না।')
    have = allowed(tool)
    if d['disk'] not in have:
        write(Path(tool.DATA) / 'disks.json', json.dumps(have + [d['disk']]).encode())
    return {'path': d['disk']}


def roots(tool):
    """Jobs may watch, and move to, folders inside these: the owner's own, and the disks that the owner has opened."""
    out = []
    for r in [str(Path.home())] + allowed(tool) + os.environ.get('AUTO_FOLDERS', '').split(os.pathsep):
        if r and os.path.isabs(r) and Path(r).is_dir() and Path(r).resolve() not in out:
            out.append(Path(r).resolve())
    return out


def safe_folder(tool, text):
    """The real folder, or No. Never the tool itself, a hidden folder, or anything outside the allowed ones, also not through a link."""
    if not isinstance(text, str) or not text.strip() or len(text) > 1000 or re.search(r'[\x00-\x1f{}*?\[\]]', text):
        raise No('একটা ফোল্ডার বেছে নিন।')
    try:
        given = Path(text).expanduser()
        if not given.is_absolute() or '..' in given.parts:
            raise No('একটা ফোল্ডার বেছে নিন।')
        real = given.resolve()
    except (OSError, RuntimeError, ValueError):
        raise No('এই ফোল্ডারটা খোলা গেল না।')
    home = next((r for r in roots(tool) if real.is_relative_to(r)), None)
    if not home:
        raise No('এই ফোল্ডারটা অনুমতি পাওয়া জায়গার বাইরে। নিজের ব্যক্তিগত ফোল্ডারের ভেতরে একটা বেছে নিন।')
    for own in (HERE, Path(tool.DATA).resolve(), Path(tool.FLOWS).resolve()):
        if real.is_relative_to(own) or own.exists() and any(p.exists() and os.path.samefile(p, own) for p in (real, *real.parents)):
            raise No('এটা টুলের নিজের ফোল্ডার। অন্য একটা বেছে নিন।')
    if any(part.startswith(('.', '$')) or part.casefold() in ('appdata', 'library', 'application data', 'system volume information', 'windows', 'program files', 'program files (x86)', 'programdata') for part in real.relative_to(home).parts):
        raise No('এটা কম্পিউটারের নিজের লুকোনো ফোল্ডার। অন্য একটা বেছে নিন।')
    if real.exists() and not real.is_dir():
        raise No('এটা ফোল্ডার নয়, একটা ফাইল।')
    return real


def folders(tool, d):
    """One level of folders, so that nobody has to type a path."""
    homes = roots(tool)
    if not homes:
        raise No('ব্যক্তিগত ফোল্ডারটা পাওয়া গেল না।')
    here = safe_folder(tool, d['path']) if d.get('path') else homes[0]
    while not here.is_dir() and here not in homes:
        here = here.parent
    inside = []
    with contextlib.suppress(OSError):
        for p in sorted(here.iterdir(), key=lambda p: p.name.casefold()):
            with contextlib.suppress(No, OSError):
                if p.is_dir() and not p.is_symlink():
                    inside.append({'name': p.name, 'path': str(safe_folder(tool, str(p)))})
    return {'path': str(here), 'up': '' if here in homes else str(here.parent), 'inside': inside[:300], 'others': [str(r) for r in homes if not here.is_relative_to(r)],
            'disks': [x for x in disks() if Path(x).resolve() not in homes]}


# ---- connected accounts, never their keys

def app_of(tool, acc):
    """The name in apps.json of the app that this account belongs to."""
    if acc.get('kind') in ('youtube', 'facebook', 'instagram'):
        return [acc['kind']]
    out = []
    for name, a in tool.APPS.items():
        if a.get('base'):
            like = re.escape(a['base']).replace(r'\{site\}', r'[a-z0-9.-]+').replace(r'\{key\}', r'[^/]+')
            if re.fullmatch(like, str(acc.get('base') or '')):
                out.append(name)
    return out


def accounts(tool):
    out = {}
    for f in sorted((Path(tool.DATA) / 'accounts').glob('*.json')):
        try:
            acc = tool.places.load(Path(tool.DATA) / 'accounts', f.stem)  # this also makes its keys known to hide()
            out[f.stem] = {'apps': app_of(tool, acc), 'title': str(acc.get('title') or ''), **{k: str(acc.get(k) or '') for k in ('channel', 'page', 'instagram')}}
        except (tool.places.Stop, OSError, TypeError, AttributeError):
            continue
    return out


# ---- a template such as {"chat_id": "$chat"} against what stands in the file, and back

def same(a, b):
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def unify(template, value, got):
    """Finds the fields of a template in a value. Foreign when it has another form."""
    if isinstance(template, str) and re.fullmatch(r'\$[\w.]+', template):
        if template[1:] in got and not same(got[template[1:]], value):
            raise Foreign
        got[template[1:]] = value
    elif isinstance(template, str) and '$' in template:
        names = re.findall(r'\$(\w+)', template)
        m = re.fullmatch(re.sub(r'\\\$(\w+)', r'([^/?&#]+)', re.escape(template)), value) if isinstance(value, str) else None
        if not m:
            raise Foreign
        got.update(zip(names, m.groups()))
    elif isinstance(template, dict):
        if not isinstance(value, dict) or set(template) != set(value):
            raise Foreign
        for k in template:
            unify(template[k], value[k], got)
    elif isinstance(template, list):
        if not isinstance(value, list) or len(value) != len(template):
            raise Foreign
        for t, v in zip(template, value):
            unify(t, v, got)
    elif not same(template, value):
        raise Foreign
    return got


def put(template, got):
    if isinstance(template, str) and re.fullmatch(r'\$[\w.]+', template):
        return got[template[1:]]
    if isinstance(template, str):
        return re.sub(r'\$(\w+)', lambda m: str(got[m[1]]), template)
    if isinstance(template, dict):
        return {k: put(v, got) for k, v in template.items()}
    if isinstance(template, list):
        return [put(v, got) for v in template]
    return template


# ---- what may be used where

def entry(kind, ident):
    found = next((e for e in CATALOG[kind] if e['id'] == ident and e['ready']), None)
    if not found:
        raise No('এই ধরনের ধাপ এখানে নেই।')
    return found


def offered(tool):
    """Only what is ready, and what this engine really has."""
    voice = (HERE.parent / 'voice' / 'voice.py').is_file()
    return [e for e in CATALOG['steps'] if e['ready'] and e['template']['do'] in tool.STEPS and (e['id'] != 'voice' or voice)]


class Context:
    """What is known when a step begins: marks for texts, and the kind of file."""
    def __init__(self, when):
        self.folder = when.get('folder')
        self.files = str(when.get('files', '*.mp4')) if 'folder' in when else ''
        self.details = bool(self.files) and when.get('needs_details', True) is not False
        self.app = 'app' in when
        self.marks = set(CATALOG['chips'])
        for s in CATALOG['starts']:
            if s['ready'] and s['context'] == ('folder' if self.files else 'app' if self.app else '') and (not self.app or self.fits(s, when)):
                self.marks |= set(s['chips']) | (set(s.get('details', ())) if self.details else set())
        self.steps = {}      # uid: how it is written, its results
        self.moved = False

    @staticmethod
    def fits(s, when):
        try:
            unify(s['template'], {**s['absent'], **when}, {})
            return True
        except Foreign:
            return False

    def fault(self, e):
        needs = e.get('needs')
        if not needs:
            return ''
        if self.moved:
            return 'ফাইল সরিয়ে ফেলার পরে আর কোনো ধাপ ওই ফাইল পায় না। সরানোর ধাপটা সবার শেষে রাখুন।'
        ends = Path(self.files).suffix.lower()
        if needs == 'video' and ends not in VIDEOS:
            return 'এই ধাপের জন্য শুরুতে "ফোল্ডারে নতুন ভিডিও" বেছে নিন।'
        if needs == 'text' and ends != '.txt':
            return 'এই ধাপের জন্য শুরুতে ফোল্ডারে নতুন লেখার ফাইল (txt) বেছে নিন।'
        if needs == 'file' and not re.fullmatch(r'\.\w+', ends):
            return 'এই ধাপের জন্য শুরুতে একটা ফোল্ডার বেছে নিন।'
        return ''


def clean_line(text, most):
    return re.sub(r'\s+', ' ', TURNING.sub('', text)).strip()[:most]


def store_text(f, v, ctx):
    """A list of texts and marks becomes one text. A brace that was typed never becomes a mark."""
    if not isinstance(v, list) or len(v) > 200:
        raise No('লেখাটা পড়া গেল না।')
    out, marks = '', []
    for part in v:
        if isinstance(part, str):
            out += part
            continue
        if not isinstance(part, dict) or not isinstance(part.get('chip'), str):
            raise No('লেখাটা পড়া গেল না।')
        chip, step = part['chip'], part.get('step')
        if step is not None:
            known = ctx.steps.get(step) if isinstance(step, str) else None
            if not known or chip not in known['results']:
                raise No('এই লেখায় এমন একটা ধাপের ফল আছে যেটা এর আগে নেই। ওই চিহ্নটা মুছে দিন।')
            if known['go_on']:
                raise No('যে ধাপ আটকালেও বাকিরা এগোয়, তার ফল এখানে বসানো যায় না: ফলটা তখন না-ও থাকতে পারে।')
            chip = f'{known["ref"]}.{chip}'
        elif chip not in ctx.marks:
            raise No('এই লেখায় এমন একটা তথ্য আছে যা এই শুরুতে পাওয়া যায় না। ওই চিহ্নটা মুছে দিন।')
        out += '{' + chip + '}'
        marks.append(chip)
    if re.search('[\ud800-\udfff]', out) or TURNING.search(out):
        raise No('লেখায় একটা ভাঙা বা অদৃশ্য অক্ষর আছে। সেটা মুছে আবার লিখুন।')
    if f['type'] == 'text' and re.search(r'[\r\n]', out):
        raise No('এই ঘরে এক লাইনই লেখা যায়।')
    if MARK.findall(out) != marks:
        raise No('{ } চিহ্নের ভেতরে এভাবে লেখা যায় না। বোতাম থেকে বেছে নিন, বা চিহ্নটা মুছে দিন।')
    if len(out) > f['max']:
        raise No(f'লেখাটা বেশি লম্বা। {f["max"]} অক্ষরের মধ্যে রাখুন।')
    if f['required'] and not out.strip():
        raise No('এই ঘরটা ফাঁকা আছে।')
    return out


def load_text(v, ctx):
    if not isinstance(v, str):
        raise Foreign
    out, end, refs = [], 0, {k['ref']: uid for uid, k in ctx.steps.items()}
    for m in MARK.finditer(v):
        head, _, tail = m[1].partition('.')
        if m[1] in ctx.marks:
            chip = {'chip': m[1]}
        elif head in refs and tail in ctx.steps[refs[head]]['results']:
            chip = {'chip': tail, 'step': refs[head]}
        else:
            raise Foreign
        out += [v[end:m.start()], chip]
        end = m.end()
    return [x for x in out + [v[end:]] if x != '']


def store(tool, e, f, v, ctx, known, before):
    """One answer of the page, checked, as it stands in the flow. before: what stands there now, for an earlier step."""
    kind = f['type']
    if v is None and kind != 'account':
        if f['required']:
            raise No('এই ঘরটা বাকি আছে।')
        v = f.get('default')
    if kind in ('text', 'long'):
        return store_text(f, v, ctx)
    if kind == 'choice':
        for o in f['options']:
            if same(o[0], v) and (len(o) < 3 or ctx.details):
                return o[0]
        raise No('একটা বেছে নিন।')
    if kind == 'account':
        fits = [n for n, a in known.items() if set(a['apps']) & set(f['apps'])]
        if isinstance(v, str) and (v in fits or v not in known and v == before.get('account')):
            return v
        raise No('একটা অ্যাকাউন্ট বেছে নিন। জোড়া না থাকলে আগে প্রথম পাতায় গিয়ে জুড়ে নিন।')
    if kind == 'code':
        if isinstance(v, str) and re.fullmatch(f['pattern'], v.strip(), re.ASCII):
            return v.strip()
        raise No('এটা ঠিক মনে হচ্ছে না। ' + f['help'])
    if kind == 'number':
        if isinstance(v, int) and not isinstance(v, bool) and f['min'] <= v <= f['max']:
            return v
        raise No(f'{f["min"]} থেকে {f["max"]}-এর মধ্যে একটা পূর্ণ সংখ্যা দিন।')
    if kind == 'time':
        if isinstance(v, str) and re.fullmatch(r'([01][0-9]|2[0-3]):[0-5][0-9]', v):
            return v
        raise No('সময়টা দিন।')
    if kind == 'days':
        if isinstance(v, list) and v and all(x in DAYS for x in v):
            return [x for x in DAYS if x in v]
        raise No('অন্তত একটা দিন বাছুন।')
    if kind == 'tags':
        if v == '{meta.tags}' and ctx.details:
            return v
        if v is None:
            return []
        if isinstance(v, list) and len(v) <= 100 and all(isinstance(x, str) for x in v):
            v = [x for x in (clean_line(x, 100) for x in v) if x]
            if MARK.search(' '.join(v)) or re.search('[<>\ud800-\udfff]', ''.join(v)):
                raise No('ট্যাগে { } বা < > চলে না।')
            return v
        raise No('ট্যাগগুলো পড়া গেল না।')
    if kind == 'folder':
        safe_folder(tool, v)
        return v.strip()
    if kind == 'place':
        ends = Path(ctx.files).suffix
        if isinstance(v, dict) and isinstance(v.get('beside'), str):
            name = v['beside'].strip()
            if not re.fullmatch(r'[^\W_][\w \u0980-\u09ff\u0900-\u097f-]{0,39}', name) or re.fullmatch(r'(con|prn|aux|nul|com\d|lpt\d)', name, re.I):
                raise No('ফোল্ডারের নামে শুধু অক্ষর, সংখ্যা, ফাঁক আর - দিন।')
            safe_folder(tool, str(Path(ctx.folder).expanduser() / name))  # it may be a link to somewhere else
            return '{folder}/' + name + '/{name}' + ends
        if isinstance(v, dict) and isinstance(v.get('folder'), str):
            there = safe_folder(tool, v['folder'])
            if there == Path(ctx.folder).expanduser().resolve():
                raise No('ফাইলটা তো ওই ফোল্ডারেই আছে। অন্য একটা বেছে নিন।')
            return str(there) + '/{name}' + ends
        raise No('কোথায় সরাবে, বেছে নিন।')
    if kind == 'secret_url':
        if isinstance(v, dict) and v.get('kept') is True and isinstance(before.get(f['id']), str):
            return before[f['id']]
        try:
            u = urllib.parse.urlsplit(v.strip()) if isinstance(v, str) else None
            ok = u and u.scheme == 'https' and u.hostname and '.' in u.hostname and not u.username and (u.port or 443) and len(v) < 2000 and not re.search(r'[\s{}\\\x00-\x1f]', v.strip())
        except ValueError:
            ok = False
        if not ok or not v.strip().isascii():
            raise No('ঠিকানাটা https:// দিয়ে শুরু হতে হবে, আর পুরোটা একসঙ্গে বসাতে হবে।')
        return v.strip()
    raise No('এই ঘরটা চেনা গেল না।')


def host(url):
    try:
        return urllib.parse.urlsplit(str(url)).hostname or ''
    except ValueError:
        return ''


def load_field(tool, f, v, ctx):
    """The other way round: what stands in the flow, as the page shows it. An address with a secret in it stays here."""
    if f['type'] in ('text', 'long'):
        return load_text(v, ctx)
    if f['type'] == 'secret_url':
        return {'kept': True, 'host': host(v)}
    if f['type'] == 'place':
        m = re.fullmatch(r'(?:\{folder\}/([^/{}]+)|([^{}]+))/\{name\}\.\w+', v) if isinstance(v, str) else None
        if not m:
            raise Foreign
        return {'beside': m[1]} if m[1] else {'folder': m[2]}
    return v


def build(tool, e, values, ctx, known, old, uid=None):
    """An entry of the catalog and the page's answers, as the engine wants it. old: the same step as it stands in the file."""
    if not isinstance(values, dict):
        raise No('এই ধাপটা পড়া গেল না।', uid)
    before, got = {}, {}
    if old is not None:
        with contextlib.suppress(Foreign):
            before = unify(e['template'], {**e['absent'], **{k: v for k, v in old.items() if k not in ('name', 'ask', 'go_on')}}, {})
    for f in e['fields']:
        try:
            got[f['id']] = store(tool, e, f, values.get(f['id']), ctx, known, before)
        except No as x:
            raise No(f'{f["label"]}: {x}', uid, f['id'])
    for k in ('channel', 'page', 'instagram'):  # which channel it is comes from the account, never from the page
        acc = known.get(got.get('account'))
        got['account.' + k] = acc[k] if acc else before.get('account.' + k, '')
    at = host(got.get('url'))
    if at and (e.get('hosts') and not any(('.' + at).endswith('.' + h) for h in e['hosts']) or any(('.' + at).endswith('.' + h) for h in e.get('not_hosts', ()))):
        raise No('ঠিকানাটা এই ধাপের সঙ্গে মেলে না। Discord-এর জন্য "Discord-এ বার্তা", অন্যগুলোর জন্য "ওয়েব ঠিকানায় বার্তা" নিন।', uid, 'url')
    return put(e['template'], got)


def read(tool, e, raw, ctx, known):
    """The answers that would make exactly this part of the flow. Foreign when there are none, so nothing can get lost."""
    full = {**e['absent'], **raw}
    try:
        got = unify(e['template'], full, {})
        values = {f['id']: load_field(tool, f, got[f['id']], ctx) for f in e['fields']}
        again = build(tool, e, values, ctx, known, raw)
    except (No, KeyError, TypeError, AttributeError, ValueError):
        raise Foreign
    if not same({**e['absent'], **again}, full) or tool.places.hide(json.dumps(values, ensure_ascii=False)) != json.dumps(values, ensure_ascii=False):
        raise Foreign
    return values


def has_program(step):
    return isinstance(step, dict) and (step.get('do') == 'program' or any(map(has_program, step['steps'] if isinstance(step.get('steps'), list) else [])))


def program_end(steps):
    """Everything up to the last program stays as it is: what comes before it may be what the program is given."""
    return max([i for i, s in enumerate(steps, 1) if has_program(s)], default=0)


def flags(e, d):
    return {**({'ask': not e['ask']} if d.get('ask') is (not e['ask']) else {}), **({'go_on': True} if e.get('go_on') and d.get('go_on') is True else {})}


def note_step(ctx, uid, e, ref, go_on, grouped):
    ctx.steps[uid] = {'ref': ref, 'results': {} if grouped or not e else e['results'], 'go_on': go_on}
    ctx.moved = ctx.moved or bool(e and e.get('moves'))


def opened(tool, flow, known):
    """A flow as the page shows it."""
    when = flow.get('when') if isinstance(flow.get('when'), dict) else {}
    steps = flow.get('steps') if isinstance(flow.get('steps'), list) else []
    ctx, locked = Context(when), program_end(steps)
    start = {'kept': True, 'what': 'হাতে লেখা শুরু'}
    for e in CATALOG['starts']:
        if e['ready']:
            with contextlib.suppress(Foreign):
                start = {'kind': e['id'], 'values': read(tool, e, when, Context({}), known), 'locked': bool(locked)}
                break

    def one(raw, uid, number, grouped):
        full = {k: v for k, v in raw.items() if k not in ('name', 'ask', 'go_on')} if isinstance(raw, dict) else {}
        ref = raw.get('name') if isinstance(raw, dict) and isinstance(raw.get('name'), str) else str(number)
        if not has_program(raw):
            for e in offered(tool):
                with contextlib.suppress(Foreign):
                    if e['template']['do'] != full.get('do') or ctx.fault(e) or grouped and not e.get('group'):
                        continue
                    values = read(tool, e, full, ctx, known)
                    if not all(isinstance(raw.get(k, False), bool) for k in ('ask', 'go_on')) or raw.get('go_on') and not e.get('go_on'):
                        raise Foreign
                    note_step(ctx, uid, e, ref, raw.get('go_on') is True, grouped)
                    return {'kind': e['id'], 'uid': uid, 'from': uid, 'values': values, 'ask': raw.get('ask', e['ask']), 'go_on': raw.get('go_on') is True, 'together': grouped, 'locked': number <= locked}
        note_step(ctx, uid, None, ref, False, grouped)
        ctx.moved = ctx.moved or full.get('do') == 'move'
        return {'kept': True, 'uid': uid, 'from': uid, 'locked': number <= locked, 'what': clean_line(str(full.get('do', '?')), 40), 'parts': sorted(clean_line(str(k), 40) for k in full if k != 'do')}
    out = []
    for i, raw in enumerate(steps):
        inside = raw.get('steps') if isinstance(raw, dict) and raw.get('do') == 'each' and set(raw) == {'do', 'steps'} else None
        if isinstance(inside, list) and inside and i == len(steps) - 1:
            parts = [one(x, f'{i}.{j}', i + 1, True) for j, x in enumerate(inside)]
            if not any('kept' in p for p in parts):
                out += parts
                continue
        out.append(one(raw, str(i), i + 1, False))
    return {'title': title_of(flow, ''), 'start': start, 'steps': out, 'extra': sorted(clean_line(str(k), 40) for k in flow if k not in KEPT_KEYS), 'on': bool(flow.get('on'))}


def title_of(flow, ident):
    t = flow.get('title')
    return clean_line(t, 80) if isinstance(t, str) and t.strip() else ident


def raw_step(steps, uid):
    i, _, j = uid.partition('.')
    return steps[int(i)]['steps'][int(j)] if j else steps[int(i)]


def made(tool, draft, old, known):
    """The draft of the page as a flow, switched off. old: the flow as it is in the file, or nothing."""
    if not isinstance(draft, dict) or not isinstance(draft.get('start'), dict) or not isinstance(draft.get('steps'), list):
        raise No('পাতার লেখাটা পড়া গেল না।')
    title = draft.get('title')
    if not isinstance(title, str) or not clean_line(title, 80) or re.search('[\ud800-\udfff]', title):
        raise No('কাজটার একটা নাম দিন।', None, 'title')
    was = opened(tool, old, known) if old else {'steps': [], 'start': {}}
    had = {s['uid']: s for s in was['steps']}
    old_steps = old['steps'] if had else []
    d = draft['start']
    if was['start'].get('kept'):
        if d.get('kept') is not True:
            raise No('এই কাজের শুরুটা হাতে লেখা। সেটা এখানে বদলানো যায় না।', 'start')
        when = old['when']
    else:
        e, before = entry('starts', d.get('kind')), (old or {}).get('when') if was['start'].get('kind') == d.get('kind') else None
        when = build(tool, e, d.get('values'), Context({}), known, before, 'start')
        if before and same({**e['absent'], **when}, {**e['absent'], **before}):
            when = before  # not touched, so it stays letter for letter
    ctx, steps, group, order, names = Context(when), [], [], [], {str(s['name']) for s in walk(old_steps) if s.get('name')}
    if not 1 <= len(draft['steps']) <= MOST_STEPS:
        raise No(f'এক থেকে {MOST_STEPS}টা ধাপ রাখা যায়।')
    can = {e['id']: e for e in offered(tool)}
    for d in draft['steps']:
        if not isinstance(d, dict) or not isinstance(d.get('uid'), str) or not re.fullmatch(r'[\w.-]{1,40}', d['uid']) or d['uid'] in ctx.steps:
            raise No('একটা ধাপ পড়া গেল না।')
        uid, was_step = d['uid'], had.get(d['uid'])
        if (was_step is None) != (d.get('from') is None) or d.get('from') not in (None, uid):
            raise No('একটা ধাপ পড়া গেল না।')
        raw = raw_step(old_steps, uid) if was_step else None
        if was_step and was_step.get('kept') or d.get('kept'):
            if not (was_step and was_step.get('kept') and d.get('kept') is True):
                raise No('হাতে লেখা ধাপ এখানে বানানো বা বদলানো যায় না।', uid)
            if group:
                raise No('একসঙ্গে পাঠানো ধাপগুলো সবার শেষে থাকতে হবে।', uid)
            steps.append(raw)
            order.append(uid)
            note_step(ctx, uid, None, raw.get('name') or str(len(steps)), False, False)
            ctx.moved = ctx.moved or raw.get('do') == 'move'
            continue
        e = can.get(d.get('kind'))
        if not e or was_step and was_step['kind'] != e['id']:
            raise No('এই ধরনের ধাপ এখানে বানানো যায় না।', uid)
        if fault := ctx.fault(e):
            raise No(fault, uid)
        grouped = d.get('together') is True
        if grouped and not e.get('group') or group and not grouped:
            raise No('একসঙ্গে পাঠানো ধাপগুলো সবার শেষে থাকতে হবে, আর শুধু YouTube, Facebook ও Instagram একসঙ্গে যায়।', uid)
        new = build(tool, e, d.get('values'), ctx, known, raw, uid)
        name = (raw or {}).get('name')
        if not was_step and not grouped:
            name = next(n for n in (e['name'] + (str(i) if i > 1 else '') for i in range(1, 99)) if n not in names)
            names.add(name)
        new = {'do': new['do'], **({'name': name} if name else {}), **new, **flags(e, d)}
        if raw and same({**e['absent'], 'ask': e['ask'], 'go_on': False, **new}, {**e['absent'], 'ask': e['ask'], 'go_on': False, **raw}):
            new = raw
        (group if grouped else steps).append(new)
        if not grouped:
            order.append(uid)
        note_step(ctx, uid, e, name or str(len(steps)), new.get('go_on') is True, grouped)
    if group:
        order.append('group')
        steps.append({'do': 'each', 'steps': group})
    keep_promises(was, old or {}, {'when': when, 'steps': steps}, order, ctx)
    flow = {'title': clean_line(title, 80), 'on': False, **{k: v for k, v in (old or {}).items() if k not in KEPT_KEYS}, 'when': when, 'steps': steps}
    if faults := tool.flow_faults(flow):
        raise No(' '.join(dict.fromkeys(map(in_bengali, faults))))
    return flow, ctx


def walk(steps):
    for s in steps:
        if isinstance(s, dict):
            yield s
            if isinstance(s.get('steps'), list):
                yield from walk(s['steps'])


def keep_promises(was, old, new, order, ctx):
    """What was written by hand is still there, still means the same, and nothing before a program has moved or changed."""
    steps, end = old.get('steps') or [], program_end(old.get('steps') or [])
    if end and not (same(new['when'], old['when']) and same(new['steps'][:end], steps[:end])):
        raise No('এই কাজে একটা প্রোগ্রাম চলে। প্রোগ্রাম আর তার আগের সব কিছু শুধু ফাইলেই বদলানো যায়।')
    if any(has_program(s) for s in new['steps'][end:]):
        raise No('প্রোগ্রামের ধাপ এখানে বানানো যায় না।')
    for s in was['steps']:
        if not s.get('kept'):
            continue
        if s['uid'] not in order:
            raise No('হাতে লেখা ধাপ এখান থেকে মোছা যায় না।', s['uid'])
        here = order.index(s['uid'])
        for path in MARK.findall(json.dumps(raw_step(steps, s['uid']), ensure_ascii=False)):
            head, was_at = path.split('.')[0], int(s['uid'])
            source = [i for i, x in enumerate(steps[:was_at]) if head in (str(i + 1), x.get('name') if isinstance(x, dict) else None)]
            if source:
                now = [i for i, x in enumerate(new['steps'][:here]) if head in (str(i + 1), x.get('name'))]
                if not now or order[now[-1]] != str(source[-1]):
                    raise No('একটা হাতে লেখা ধাপ অন্য একটা ধাপের ফল ব্যবহার করে। ওই ধাপ দুটোর ক্রম আগের মতো রাখুন।', s['uid'])
            elif head in ('file', 'folder', 'sum', 'meta', 'item', 'name') and not ({'item': ctx.app, 'name': ctx.app or ctx.files}.get(head, ctx.files)):
                raise No('একটা হাতে লেখা ধাপ শুরুর তথ্য ব্যবহার করে। শুরুটা আগের মতো রাখুন।', s['uid'])


# ---- the test: what would go where. Nothing is sent and nothing is written.

def sample(tool, flow):
    """(what a run would begin with, the name of a real file or nothing)"""
    when, now = flow['when'], datetime.now().astimezone()
    ctx = {'today': f'{now:%Y-%m-%d}'}
    start = next((e for e in CATALOG['starts'] if e['ready'] and e['context'] == ('folder' if 'folder' in when else 'app' if 'app' in when else '') and (e['context'] != 'app' or Context.fits(e, when))), {'sample': {}})
    ctx.update(json.loads(json.dumps(start['sample'])))
    if 'folder' not in when:
        return ctx, ''
    folder = Path(when['folder']).expanduser()
    real = sorted(((p.stat().st_mtime, p) for p in present(when)), key=lambda x: x[0])[-1:]
    path = real[0][1] if real else folder / ('নমুনা ভিডিও' + Path(when.get('files', '*.mp4')).suffix)
    ctx.update(file=str(path), name=path.stem, folder=str(folder))
    if real:
        side = details_of(path)
        ctx['meta'] = tool.read_details(side) if side.is_file() else {}
    return ctx, path.name if real else ''


def present(when):
    """The files in the folder that the engine would take."""
    out = []
    with contextlib.suppress(OSError, ValueError, NotImplementedError):
        for p in matching(Path(when['folder']).expanduser(), when.get('files', '*.mp4')):
            with contextlib.suppress(OSError):
                if p.is_file():
                    out.append(p)
    return out


def shown(f, v):
    """A value in words."""
    for o in (f or {}).get('options', ()):
        if same(o[0], v):
            return o[1]
    if isinstance(v, bool):
        return 'হ্যাঁ' if v else 'না'
    if isinstance(v, list):
        return ', '.join(map(str, v)) or '(ফাঁকা)'
    return '(ফাঁকা)' if v in ('', None) else str(v)


def rows(e, template, value, acc, key=''):
    """Every single value that goes out, with its name."""
    if isinstance(template, dict):
        return [x for k in template if k in value and k not in ('do', 'method') for x in rows(e, template[k], value[k], acc, k)]
    if isinstance(template, list):
        return [x for t, v in zip(template, value) for x in rows(e, t, v, acc, key)]
    if isinstance(template, str) and template.startswith('$account.'):
        return [[e['labels'].get(key, key), ' · '.join(filter(None, (acc.get('title'), str(value))))]]
    f = next((f for f in e['fields'] if template == '$' + f['id']), None)
    if not f and key in ('object', 'type', 'path', 'file_field'):  # how the app wants it, nothing that anybody reads
        return []
    if f and f['type'] == 'secret_url':
        return [[f['label'], host(value) + ' (ঠিকানার বাকিটা গোপন, তাই দেখানো হয় না)']]
    return [[f['label'] if f else e['labels'].get(key, key), shown(f, value)]]


def who_sees(tool, step, p):
    """What becomes public, in words."""
    if step['do'] == 'youtube_upload':
        return {'private': '', 'unlisted': 'যার কাছে লিঙ্ক আছে সে দেখতে পাবে'}.get(p.get('privacy', 'private'), 'সবাই দেখতে পাবে') or ('ঠিক করা সময়ে সবাই দেখতে পাবে' if p.get('publish_at') else '')
    if step['do'] == 'facebook_video':
        return 'সবাই দেখতে পাবে' if p.get('published') else ''
    if step['do'] == 'instagram_reel':
        return 'সঙ্গে সঙ্গে সবাই দেখতে পাবে'
    url = p.get('url', '') if step['do'] == 'message' else tool.places.app_request(tool.places.load(Path(tool.DATA) / 'accounts', p['account']), p)[1] if step['do'] == 'app' else ''
    return 'সবাই দেখতে পারে' if url and tool.places.public_place(str(url)) else ''


def preview(tool, flow, known):
    """Each step with the sample filled in by the engine's own fill(), its own checks and its own rule for asking."""
    view, (ctx, real) = opened(tool, flow, known), sample(tool, flow)
    by, out, flat = {s['uid']: s for s in view['steps']}, [], []
    for i, s in enumerate(flow['steps']):
        flat += [(f'{i}.{j}', x, i, True) for j, x in enumerate(s['steps'])] if s['do'] == 'each' else [(str(i), s, i, False)]
    for uid, step, i, grouped in flat:
        s = by.get(uid) or {'kept': True, 'what': step.get('do')}
        e = None if s.get('kept') else entry('steps', s['kind'])
        line = {'title': e['title'] if e else 'হাতে লেখা ধাপ: ' + clean_line(str(s['what']), 40), 'rows': [], 'faults': [], 'public': '', 'asks': grouped, 'grouped': grouped, 'kept': not e, 'to': ''}
        try:
            p = tool.fill({k: v for k, v in step.items() if k not in ('do', 'ask', 'go_on', 'name')}, ctx)
            line['public'] = who_sees(tool, step, p)
            line['asks'] = grouped or bool(tool.must_ask(step, p) or tool.from_outside(step, flow['steps'][:i], ctx))
            if e:
                acc = known.get(p.get('account'), {})
                line['rows'] = rows(e, e['template'], {**e['absent'], **p}, acc)
                if step['do'] == 'app':
                    line['to'] = tool.places.parts(tool.places.app_request(tool.places.load(Path(tool.DATA) / 'accounts', p['account']), {**p, 'path': ''})[1])[0] + ' → ' + str(p['path']).split('?')[0]
            tool.guard(p)
            try:
                tool.STEPS[step['do']].check(p)
            except tool.Stop as x:
                line['faults'] += [in_bengali(t) for t in re.split('; (?!on Facebook)', str(x)) if real or 'is not there' not in t and 'thumbnail must be' not in t]
        except tool.Stop as x:
            line['faults'].append(in_bengali(str(x)))
            line['asks'] = line['asks'] or not e
        except Exception:  # a step written by hand, or of another part of the tool
            line['faults'].append('এই ধাপটা নমুনা দিয়ে দেখা গেল না।')
        line['faults'] = list(dict.fromkeys(line['faults']))
        out.append(line)
        ctx[str(i + 1)] = result = (e or {}).get('sample', {})
        if step.get('name'):
            ctx[step['name']] = result
    return {'steps': out, 'real': real, 'sample': ctx.get('name', '') if 'folder' in flow['when'] else ''}


# ---- files: written in one piece, the old one kept

def write(path, data):
    """Another file beside it, then one rename. Whoever reads sees the old one or the new one, also after a power cut."""
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    for old in path.parent.glob('.build-*.tmp'):  # left by a power cut; nobody else writes now
        old.unlink(missing_ok=True)
    tmp = path.parent / f'.build-{secrets.token_hex(8)}.tmp'
    try:
        with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'wb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        for wait in (0.05, 0.1, 0.2, 0.4, None):
            try:
                os.replace(tmp, path)
                break
            except PermissionError:  # Windows: the engine is reading it just now
                if wait is None:
                    raise
                time.sleep(wait)
    finally:
        tmp.unlink(missing_ok=True)
    if os.name != 'nt':
        d = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(d)
        finally:
            os.close(d)


def as_bytes(flow):
    return (json.dumps(flow, ensure_ascii=False, indent=2) + '\n').encode()


def rev(data):
    return hashlib.sha256(data).hexdigest()[:32]


def find(tool, ident):
    """The file of a flow. The name is looked up among those that are there, so a strange one leads nowhere."""
    path = next((p for p in Path(tool.FLOWS).glob('*.json') if p.stem == ident), None) if isinstance(ident, str) else None
    if not path or path.is_symlink() or not path.is_file():
        raise No('এই কাজটা আর নেই।')
    return path


def parse(data):
    try:
        f = json.loads(data)
    except (ValueError, RecursionError):
        f = None
    if not isinstance(f, dict):
        raise No('এই কাজের ফাইলটা পড়া যাচ্ছে না।')
    return f


def current(tool, d):
    """(path, bytes, flow), only if it is still the one that the page was showing."""
    path = find(tool, d.get('id'))
    data = path.read_bytes()
    if d.get('rev') != rev(data):
        raise Changed('এর মধ্যে কাজটা অন্য জায়গায় বদলে গেছে। কিছু লেখা হয়নি। কাজটা আবার খুলে দেখুন।')
    return path, data, parse(data)


def shelf(tool, ident):
    return Path(tool.DATA) / 'flow-versions' / hashlib.sha256(ident.encode('utf-8', 'surrogateescape')).hexdigest()[:24]


def versions(tool, ident):
    return sorted((p for p in shelf(tool, ident).glob('*.json') if re.fullmatch(r'\d{6}', p.stem)), key=lambda p: p.stem, reverse=True)


def keep_version(tool, ident, data):
    old = versions(tool, ident)
    if not old or old[0].read_bytes() != data:
        Path(tool.DATA).mkdir(parents=True, exist_ok=True, mode=0o700)
        (Path(tool.DATA) / 'flow-versions').mkdir(exist_ok=True, mode=0o700)
        write(shelf(tool, ident) / f'{int(old[0].stem) + 1 if old else 1:06d}.json', data)


def save(tool, d):
    draft = d.get('draft')
    if not isinstance(draft, dict):
        raise No('পাতার লেখাটা পড়া গেল না।')
    known = accounts(tool)
    if draft.get('id'):
        path = find(tool, draft['id'])
        data = path.read_bytes()
        try:
            new = as_bytes(made(tool, draft, parse(data), known)[0])
        except No:
            current(tool, draft)  # a draft of an older flow: that is the real reason
            raise
        if rev(new) == rev(data):
            return {'id': path.stem, 'rev': rev(data)}  # the same again, such as after a lost answer
        current(tool, draft)
        keep_version(tool, path.stem, data)
    else:
        if not isinstance(draft.get('token'), str) or not re.fullmatch(r'[\w-]{16,64}', draft['token'], re.ASCII):
            raise No('পাতাটা আবার খুলুন।')
        new = as_bytes(made(tool, draft, None, known)[0])
        path = Path(tool.FLOWS) / f'kaj-{hashlib.sha256(draft["token"].encode()).hexdigest()[:12]}.json'  # always the same for this draft, and fine on Windows
        if path.exists():
            if path.read_bytes() == new:
                return {'id': path.stem, 'rev': rev(new)}
            raise Changed('এই কাজটা একবার সেভ হয়ে গেছে। প্রথম পাতা থেকে সেটা খুলুন।')
    write(path, new)
    return {'id': path.stem, 'rev': rev(new)}


def remove(tool, engine, d):
    """Out of the list, but not gone: it is kept in private/removed-flows."""
    path, data, flow = current(tool, d)
    if flow.get('on'):
        raise No('কাজটা চালু আছে। আগে বন্ধ করুন, তারপর মুছুন।')
    keep = Path(tool.DATA) / 'removed-flows'
    Path(tool.DATA).mkdir(parents=True, exist_ok=True, mode=0o700)
    write(keep / f'{path.stem}.{time.strftime("%Y%m%d-%H%M%S")}.{secrets.token_hex(2)}.json', data)  # first the copy, then away
    path.unlink()
    return {'busy': len(engine.q("SELECT 1 FROM runs WHERE flow=? AND state IN ('ready','working','asking')", path.stem))}


def copy(tool, d):
    """The same job once more, switched off. The same press twice is one copy."""
    path, _, flow = current(tool, d)
    if not isinstance(d.get('token'), str) or not re.fullmatch(r'[\w-]{16,64}', d['token'], re.ASCII):
        raise No('পাতাটা আবার খুলুন।')
    new = Path(tool.FLOWS) / f'kaj-{hashlib.sha256(d["token"].encode()).hexdigest()[:12]}.json'
    if not new.exists():
        write(new, as_bytes({**flow, 'title': clean_line(title_of(flow, path.stem), 72) + ' (কপি)', 'on': False}))
    return {'id': new.stem}


def undo(tool, d):
    path, data, _ = current(tool, d)
    old = next((p for p in versions(tool, path.stem) if p.stem == d.get('version')), None)
    if not old:
        raise No('ওই পুরোনো লেখাটা আর নেই।')
    flow = {**parse(old.read_bytes()), 'on': False}
    if faults := tool.flow_faults(flow):
        raise No('ওই পুরোনো লেখাটা আর চলে না। ' + ' '.join(map(in_bengali, faults)))
    keep_version(tool, path.stem, data)
    write(path, as_bytes(flow))
    return {'id': path.stem, 'rev': rev(as_bytes(flow))}


# ---- switching on

def waiting(tool, engine, ident, when):
    """Files in the folder that this flow has not had yet."""
    if not engine.q('SELECT 1 FROM runs WHERE flow=? LIMIT 1', ident):
        return present(when)
    out = []
    for p in present(when):
        with contextlib.suppress(OSError):
            if not engine.q('SELECT 1 FROM runs WHERE flow=? AND key=?', ident, engine.sum(p)):
                out.append(p)
    return out


def plan(tool, engine, ident, flow, now=None):
    """All that the owner has to know before a flow is switched on. Only looks."""
    now, when, known = now or datetime.now().astimezone(), flow['when'], accounts(tool)
    out = {'files': [], 'count': 0, 'new_folder': '', 'today': False, 'missed': False, 'first': '', 'stops': [], 'kept': False}
    marks = []
    if 'folder' in when:
        if not Path(when['folder']).expanduser().is_dir():
            out['new_folder'] = str(Path(when['folder']).expanduser())
        files = waiting(tool, engine, ident, when)
        marks = [(p.name, p.stat().st_size, p.stat().st_mtime_ns) for p in files]
        out.update(files=[p.name for p in files[:8]], count=len(files))
    elif 'daily' in when:
        out['today'] = (f'{now:%H:%M}' >= when['daily'] and DAYS[now.weekday()] in when.get('days', DAYS)
                        and not engine.q('SELECT 1 FROM runs WHERE flow=? AND key=?', ident, f'{now:%Y-%m-%d}'))
        out['first'] = when['daily']
    elif 'app' in when:
        out['missed'] = bool(engine.q('SELECT 1 FROM known WHERE substr(flow, 1, ?)=? LIMIT 1', len(ident) + 1, ident + ' '))
        out['first'] = 'app'
    else:
        out['first'] = 'every' if 'every_minutes' in when else 'button'
    seen = preview(tool, flow, known)
    out['steps'] = [{k: s[k] for k in ('title', 'asks', 'public', 'grouped', 'kept', 'faults')} for s in seen['steps']]
    for s in [*walk(flow['steps']), when.get('app')]:
        if isinstance(s, dict) and isinstance(s.get('account'), str) and not MARK.search(s['account']) and s['account'] not in known:
            out['stops'].append(f'"{s["account"]}" অ্যাকাউন্টটা এখন জোড়া নেই। আগে প্রথম পাতায় গিয়ে জুড়ুন।')
    out['stops'] = list(dict.fromkeys(out['stops']))
    out['mark'] = rev(json.dumps([out, marks], sort_keys=True, default=str).encode())
    return out


def switch_on(tool, engine, d):
    path, _, flow = current(tool, d)
    if faults := tool.flow_faults(flow):
        raise No(' '.join(map(in_bengali, faults)))
    if flow.get('on'):
        raise Changed('কাজটা আগে থেকেই চালু আছে।')
    p, now = plan(tool, engine, path.stem, flow), datetime.now().astimezone()
    if p['stops']:
        raise No(' '.join(p['stops']))
    if d.get('mark') != p['mark']:
        raise Changed('এর মধ্যে কিছু একটা বদলেছে, যেমন ফোল্ডারে নতুন ফাইল এসেছে। নিচের লেখাটা আবার দেখে নিন।')
    if d.get('old', 'leave') not in ('leave', 'send') or d.get('today', 'tomorrow') not in ('tomorrow', 'today'):
        raise No('একটা বেছে নিন।')
    leave, rows = d.get('old', 'leave') == 'leave', []
    base = {'today': f'{now:%Y-%m-%d}'}
    if p['count'] and leave:
        for f in waiting(tool, engine, path.stem, flow['when']):
            st = f.stat()
            total = engine.sum(f)
            if (f.stat().st_size, f.stat().st_mtime_ns) != (st.st_size, st.st_mtime_ns):
                raise Changed('একটা ফাইল এখনও কপি হচ্ছে। শেষ হলে আবার চালু করুন।')
            rows.append((total, {**base, 'name': f.stem, 'file': str(f), 'folder': str(f.parent), 'sum': total}))
    if p['today'] and d.get('today', 'tomorrow') == 'tomorrow':
        rows.append((base['today'], base))
    if p['new_folder']:
        Path(p['new_folder']).mkdir(parents=True, exist_ok=True)
    current(tool, d)  # hashing large films takes a while
    with engine.together():  # first what is left alone, then the switch: a power cut between them starts nothing
        for key, ctx in rows:
            engine.q("INSERT OR IGNORE INTO runs(flow, key, steps, ctx, state, note, made, changed) VALUES(?,?,?,?,'stopped',?,?,?)",
                     path.stem, key, json.dumps(flow['steps']), json.dumps(ctx), LEFT, time.time(), time.time())
        if p['missed'] and leave:
            engine.q('DELETE FROM known WHERE substr(flow, 1, ?)=?', len(path.stem) + 1, path.stem + ' ')  # the next look is a first look again
    new = as_bytes({**flow, 'on': True})
    write(path, new)
    return {'id': path.stem, 'rev': rev(new), 'left': len(rows)}


def switch_off(tool, engine, d):
    path = find(tool, d.get('id'))
    new = as_bytes({**parse(path.read_bytes()), 'on': False})
    write(path, new)
    return {'id': path.stem, 'rev': rev(new), 'busy': len(engine.q("SELECT 1 FROM runs WHERE flow=? AND state IN ('ready','working','asking')", path.stem))}


def press(tool, engine, d):
    """The button of a flow that starts by hand. The same press twice is one run."""
    path, _, flow = current(tool, d)
    if tool.flow_faults(flow) or 'button' not in flow['when'] or not flow.get('on'):
        raise No('এই কাজটা এখন বোতামে চলে না। আগে চালু করুন।')
    if not isinstance(d.get('token'), str) or not re.fullmatch(r'[\w-]{16,64}', d['token'], re.ASCII):
        raise No('পাতাটা আবার খুলুন।')
    engine.add(path.stem, flow, f'by hand {d["token"]}', {'today': f'{datetime.now().astimezone():%Y-%m-%d}'})
    return {}


# ---- what the page may ask

def listing(tool):
    known, flows = accounts(tool), []
    for name, f in tool.load_flows().items():
        flows.append({'id': name, 'title': title_of(f, name), 'on': bool(f.get('on')) and not f['faults'], 'button': isinstance(f.get('when'), dict) and 'button' in f['when'], 'faults': [in_bengali(x) for x in f['faults']]})
        with contextlib.suppress(No, OSError):
            flows[-1]['rev'] = rev(find(tool, name).read_bytes())
    plain = ('id', 'title', 'about', 'fields', 'results', 'chips', 'details', 'context', 'needs', 'go_on', 'ask', 'group', 'always', 'moves')
    return {'flows': flows, 'accounts': [{'name': n, 'title': a['title'], 'apps': a['apps'], 'id': a['channel'] or a['page'] or a['instagram']} for n, a in known.items()],
            'starts': [{k: s[k] for k in plain if k in s} for s in CATALOG['starts'] if s['ready']], 'steps': [{k: s[k] for k in plain if k in s} for s in offered(tool)],
            'templates': CATALOG['templates'], 'chips': CATALOG['chips'], 'folder': str(roots(tool)[0] / 'auto-upload') if roots(tool) else ''}


def open_flow(tool, d):
    path = find(tool, d.get('id'))
    data = path.read_bytes()
    try:
        flow = parse(data)
        faults = tool.flow_faults(flow)
    except No as e:
        flow, faults = {}, [str(e)]
    except Exception:  # a value of a wrong kind somewhere
        flow, faults = {}, ['there are no steps']
    out = {'id': path.stem, 'rev': rev(data), 'versions': [{'id': p.stem, 'at': p.stat().st_mtime} for p in versions(tool, path.stem)[:20]], 'draft': None, 'faults': [], 'title': title_of(flow, path.stem)}
    if faults:
        return {**out, 'faults': [in_bengali(x) if flow else x for x in faults]}
    return {**out, 'draft': {**(draft := opened(tool, flow, accounts(tool))), 'title': draft['title'] or path.stem, 'id': path.stem, 'rev': rev(data)}, 'on': draft['on']}


def test(tool, d):
    draft = d.get('draft')
    old = parse(find(tool, draft['id']).read_bytes()) if isinstance(draft, dict) and draft.get('id') else None
    known = accounts(tool)
    return preview(tool, made(tool, draft, old, known)[0], known)


def ask_plan(tool, engine, d):
    path, _, flow = current(tool, d)
    if faults := tool.flow_faults(flow):
        raise No(' '.join(map(in_bengali, faults)))
    return plan(tool, engine, path.stem, flow)


JOBS = {
    'list': lambda tool, engine, d: listing(tool), 'open': lambda tool, engine, d: open_flow(tool, d), 'folders': lambda tool, engine, d: folders(tool, d),
    'test': lambda tool, engine, d: test(tool, d), 'save': lambda tool, engine, d: save(tool, d), 'undo': lambda tool, engine, d: undo(tool, d),
    'remove': remove, 'copy': lambda tool, engine, d: copy(tool, d), 'allow': lambda tool, engine, d: allow(tool, d), 'plan': ask_plan, 'on': switch_on, 'off': switch_off, 'go': press,
}


def hidden(tool, x):
    """Whatever goes to the page passes here: a known key in any text is blacked out."""
    if isinstance(x, dict):
        return {k: hidden(tool, v) for k, v in x.items()}
    if isinstance(x, list):
        return [hidden(tool, v) for v in x]
    return tool.places.hide(tool.clean(x)) if isinstance(x, str) else x


def handle(tool, engine, method, path, body, key):
    """(status, kind, bytes) for /build and what is below it; None for any other address.

    tool: the module auto itself. The caller has checked Host and Origin, for POST also the key, the JSON type and the size (LARGEST).
    """
    if path != '/build' and not path.startswith('/build/'):
        return None
    if method == 'GET' and path == '/build':
        nonce = secrets.token_urlsafe(16)
        return 200, 'text/html', PAGE.read_bytes().replace(b'__KEY__', key.encode()).replace(b'__NONCE__', nonce.encode())
    job = JOBS.get(path[7:])
    if method != 'POST' or not job:
        return 404, 'text/plain', b'Not found'

    def say(status, d):
        return status, 'application/json', json.dumps(hidden(tool, d), ensure_ascii=False).encode()
    try:
        d = json.loads(body) if len(body) <= LARGEST else None
    except (ValueError, RecursionError):
        d = None
    if not isinstance(d, dict):
        return 400, 'text/plain', b'No'
    if engine is None:
        return say(200, {'fault': 'টুলটা এখনও চালু হচ্ছে। একটু পরে আবার চেষ্টা করুন।'})
    try:
        with turn:
            return say(200, job(tool, engine, d))
    except Changed as e:
        return say(409, {'fault': str(e)})
    except No as e:
        return say(200, {'fault': str(e), 'step': e.step, 'field': e.field})
    except OSError as e:
        return say(200, {'fault': f'ফাইল পড়া বা লেখা গেল না, তাই কিছু বদলানো হয়নি। ({type(e).__name__})'})
    except Exception as e:  # a strange question must not end the page
        return say(200, {'fault': f'কাজটা করা গেল না। ({type(e).__name__})'})
