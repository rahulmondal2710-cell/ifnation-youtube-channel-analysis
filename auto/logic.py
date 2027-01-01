"""Steps that stay on this computer: filter, format, wait and table. They use no network and no files of their own.

A step is run(p, ctx, box): p its filled settings, ctx the run's results so far, box what it may remember and use.
It returns a dict of results, or Stop(reason): the condition was not met, or Later(until, note): look again then, and that is not a try.
It raises Wrong, with a message for the owner, when a setting or a value is of the wrong kind. Wrong never counts as yes or no.

Texts from outside are only ever values. What decides (the kind of condition, the action, the name of a table or column) must stand
in the flow itself: faults() refuses {marks} there.
"""
import collections, csv, io, json, re, unicodedata
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Context, Decimal, DivisionByZero, InvalidOperation, localcontext

INDIA = timezone(timedelta(hours=5, minutes=30))  # fixed, because Windows has no list of time zones for Python
LONG = 100_000            # letters in one text
ITEMS = 1000              # parts of a list, or pairs of a lookup
BIGGEST = Decimal(10) ** 30
RULES = 50
MINUTE, HOUR, DAY = 60, 3600, 86400
LONGEST_WAIT = 366 * DAY
LOOK = HOUR               # a wait looks at the clock at least this often
LATE = 10 * MINUTE        # later than planned by more than this may be a clock that jumped, so it looks twice
AGAIN = 2 * MINUTE        # time for a wrong clock to be put right
CELL, CELLS, ROW, ROWS, TABLES, TABLE = 20_000, 50, 100_000, 10_000, 100, 5_000_000  # letters, columns, letters, rows, tables, letters
FOUND, FOUND_LETTERS = 100, 500_000


class Wrong(Exception):
    """A mistake that the owner can read and put right. The run fails, and trying again by itself would not help."""


Stop = collections.namedtuple('Stop', 'reason')
Later = collections.namedtuple('Later', 'until note', defaults=[''])


class Missing:
    """Stands for {meta.title} when there is no title. Only "empty", "not_empty" and "default" accept it."""
    def __str__(self):
        raise Wrong('একটি তথ্য পাওয়া যায়নি।')


MISSING = Missing()


class Box:
    """mem: what this step remembers between looks. run: a name that no other run ever had. step: its place in the run. now: seconds since 1970."""
    def __init__(self, mem, run, step, now, db=None):
        self.mem, self.run, self.step, self.now, self.db = mem, str(run), str(step), now, db


# ---- letters

JOINERS = '\u200c\u200d'
UNSEEN = dict.fromkeys(map(ord, '\u200b\u2060\ufeff' + JOINERS))
DIGITS = {'en': '0123456789', 'bn': '০১২৩৪৫৬৭৮৯', 'hi': '०१२३४५६७८९'}
TO_ENGLISH = {ord(c): str(i) for k in ('bn', 'hi') for i, c in enumerate(DIGITS[k])}


def fold(text):
    """The same writing in one form: joined letters one way, English digits, nothing unseen, no space around."""
    return unicodedata.normalize('NFC', text).translate(TO_ENGLISH).translate(UNSEEN).strip()


def show(v):
    """A value inside a message: short, on one line."""
    if v is MISSING:
        return '(পাওয়া যায়নি)'
    if v is None or isinstance(v, (dict, list)):
        return {dict: '(একগুচ্ছ তথ্য)', list: '(তালিকা)'}.get(type(v), '(খালি)')
    if isinstance(v, int) and abs(v) >= BIGGEST:
        return '(খুব বড় সংখ্যা)'
    s = ''.join(c if c in JOINERS or unicodedata.category(c)[0] not in 'CZ' else ' ' for c in str(v)[:60])
    return f'"{cut(s, 40)}"'


def text(v, most=LONG):
    """Text, or a number as text."""
    if v is MISSING:
        raise Wrong('এই তথ্যটি পাওয়া যায়নি। নামের বানান দেখুন।')
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return plain(number(v))
    if not isinstance(v, str):
        raise Wrong(f'এখানে লেখা দরকার, কিন্তু এসেছে {show(v)}।')
    if len(v) > most:
        raise Wrong(f'লেখাটি খুব বড়: {len(v)} অক্ষর। সবচেয়ে বেশি {most} অক্ষর চলে।')
    return v


def some_text(v):
    v = text(v)
    if not v:
        raise Wrong('এই ঘরটি খালি রাখা যায় না।')
    return v


def breaks(s, i):
    """May the text be cut before letter i, without tearing a joined letter or an emoji?"""
    if i <= 0 or i >= len(s):
        return True
    a, b = s[i - 1], s[i]
    if unicodedata.category(b)[0] == 'M' or b in JOINERS or a == '\u200d' or 0x1F3FB <= ord(b) <= 0x1F3FF or 0xE0020 <= ord(b) <= 0xE007F or a + b == '\r\n':
        return False
    if unicodedata.combining(a) == 9 and unicodedata.category(b)[0] == 'L':  # a hasanta joins it to the next letter
        return False
    if 0x1F1E6 <= ord(b) <= 0x1F1FF:  # a flag is two of these
        n = i
        while n and 0x1F1E6 <= ord(s[n - 1]) <= 0x1F1FF:
            n -= 1
        return (i - n) % 2 == 0
    return True


def cut(s, most, end='…'):
    if len(s) <= most:
        return s
    i = most - len(end)
    while i > 0 and not breaks(s, i):
        i -= 1
    return s[:max(i, 0)].rstrip() + end


# ---- numbers

NUMBER = re.compile(r'[+-]?([0-9]+|[0-9]{1,3}(,[0-9]{2,3})*,[0-9]{3})(\.[0-9]+)?')


def find_number(v):
    """The number, or None when it is none. 1,00,000 and 100,000 are both fine."""
    if isinstance(v, str):
        s = fold(v[:200]).replace('\u2212', '-') if len(v) <= 200 else ''
        if len(s) > 60 or not NUMBER.fullmatch(s):
            return None
        v = Decimal(s.replace(',', ''))
    elif isinstance(v, int) and not isinstance(v, bool):
        v = Decimal(v) if abs(v) < BIGGEST else Decimal('Infinity')
    elif isinstance(v, float):
        v = Decimal(repr(v))
    else:
        return None
    if not v.is_finite() or abs(v) >= BIGGEST:
        raise Wrong('সংখ্যাটি খুব বড়, অথবা সংখ্যাই নয়।')
    return v


def number(v):
    n = find_number(v)
    if n is None:
        raise Wrong(f'এখানে একটি সংখ্যা দরকার, যেমন ৫০০। এসেছে {show(v)}।')
    return n


def whole(v, low, high):
    n = number(v)
    if n != n.to_integral_value() or not low <= n <= high:
        raise Wrong(f'এখানে {low} থেকে {high}-এর মধ্যে একটি পূর্ণ সংখ্যা দরকার। এসেছে {show(v)}।')
    return int(n)


def rounded(n, places):
    with localcontext(Context(prec=60)):
        n = n.quantize(Decimal(1).scaleb(-places), ROUND_HALF_UP)
    return abs(n) if n == 0 else n


def plain(n):
    s = f'{rounded(n, 10):f}'
    return s.rstrip('0').rstrip('.') if '.' in s else s


def as_json(n):
    return int(n) if n == n.to_integral_value() else float(n)


# ---- dates

MONTHS = {
    'bn': 'জানুয়ারি ফেব্রুয়ারি মার্চ এপ্রিল মে জুন জুলাই আগস্ট সেপ্টেম্বর অক্টোবর নভেম্বর ডিসেম্বর'.split(),
    'hi': 'जनवरी फ़रवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्टूबर नवंबर दिसंबर'.split(),
    'en': 'January February March April May June July August September October November December'.split(),
}
WEEKDAYS = {
    'bn': 'সোমবার মঙ্গলবার বুধবার বৃহস্পতিবার শুক্রবার শনিবার রবিবার'.split(),
    'hi': 'सोमवार मंगलवार बुधवार गुरुवार शुक्रवार शनिवार रविवार'.split(),
    'en': 'Monday Tuesday Wednesday Thursday Friday Saturday Sunday'.split(),
}
MONTH = {fold(name).lower(): i for names in MONTHS.values() for i, name in enumerate(names, 1)}
MONTH |= {name[:3].lower(): i for i, name in enumerate(MONTHS['en'], 1)} | {'sept': 9}
MONTH |= {fold(k): v for k, v in {'জানুয়ারী': 1, 'ফেব্রুয়ারী': 2, 'অগাস্ট': 8, 'আগষ্ট': 8, 'फरवरी': 2, 'सितम्बर': 9, 'अक्तूबर': 10, 'नवम्बर': 11, 'दिसम्बर': 12}.items()}
CLOCK = re.compile(r'(?:^|[ t])([0-9]{1,2}):([0-9]{2})(?::([0-9]{2})(?:\.[0-9]{1,9})?)? ?(am|pm)? ?(z|[+-][0-9]{2}:?[0-9]{2})?$')
DATE_HELP = 'এভাবে লিখুন: 2027-01-05, ৫/১/২০২৭ বা ৫ জানুয়ারি ২০২৭, দরকার হলে শেষে সময় 18:30'


def zone(v):
    """+05:30. Names of places are not used, because Windows does not know them."""
    s = fold(text(v, 20))
    m = re.fullmatch(r'([+-])([0-9]{2}):?([0-9]{2})', s)
    if s in ('z', 'Z'):
        return timezone.utc
    if not m or int(m[2]) > 14 or int(m[3]) > 59:
        raise Wrong(f'সময়ের অঞ্চল এভাবে লিখুন: +05:30 (ভারত), +06:00 (বাংলাদেশ)। এসেছে {show(v)}।')
    gap = timedelta(hours=int(m[2]), minutes=int(m[3]))
    return timezone(-gap if m[1] == '-' else gap)


def read_date(v, tz=INDIA):
    """(year, month, day) or None, (hour, minute, second) or None, zone. None when it is no date at all."""
    if not isinstance(v, str) or len(v) > 80:
        return None
    s = ' '.join(fold(v).lower().replace(',', ' ').split())
    clock = None
    m = CLOCK.search(s)
    if m:
        h, mi, sec = int(m[1]), int(m[2]), int(m[3] or 0)
        if m[4]:
            if not 1 <= h <= 12:
                return None
            h = h % 12 + (12 if m[4] == 'pm' else 0)
        if h > 23 or mi > 59 or sec > 59:
            return None
        clock, tz, s = (h, mi, sec), zone(m[5]) if m[5] else tz, s[:m.start()].strip()
    if not s:
        return (None, clock, tz) if clock else None
    if m := re.fullmatch(r'([0-9]{4})-([0-9]{1,2})-([0-9]{1,2})', s):
        day = int(m[1]), int(m[2]), int(m[3])
    elif m := re.fullmatch(r'([0-9]{1,2})([/.-])([0-9]{1,2})\2([0-9]{4})', s):  # the day first, as in India
        day = int(m[4]), int(m[3]), int(m[1])
    else:
        names = [w.rstrip('.') for w in s.split()]
        month = [MONTH[w] for w in names if w in MONTH]
        rest = [re.sub(r'^([0-9]{1,2})(st|nd|rd|th|ই|লা|রা|ঠা|শে)$', r'\1', w) for w in names if w not in MONTH]
        years, days = [w for w in rest if re.fullmatch('[0-9]{4}', w)], [w for w in rest if re.fullmatch('[0-9]{1,2}', w)]
        if len(names) != 3 or not len(month) == len(years) == len(days) == 1:
            return None
        day = int(years[0]), month[0], int(days[0])
    try:
        datetime(*day)
    except ValueError:
        return None
    return (day, clock, tz) if 1900 <= day[0] <= 2200 else None


def date(v, tz=INDIA):
    """The moment, and whether a time of day was given."""
    found = read_date(v, tz)
    if not found or not found[0]:
        raise Wrong(f'এখানে একটি তারিখ দরকার। এসেছে {show(v)}। {DATE_HELP}।')
    return datetime(*found[0], *(found[1] or ()), tzinfo=found[2]), bool(found[1])


def compare_dates(a, b, tz=INDIA):
    """-1, 0 or 1. When one of them is only a day, whole days are compared."""
    (x, timed), (y, timed2) = date(a, tz), date(b, tz)
    if not (timed and timed2):
        x, y = (x.astimezone(tz) if timed else x).date(), (y.astimezone(tz) if timed2 else y).date()
    return (x > y) - (x < y)


# ---- filter

YESNO = {**dict.fromkeys(['true', 'yes', 'হ্যাঁ', 'हाँ', 'हां'], True), **dict.fromkeys(['false', 'no', 'না', 'नहीं'], False)}
YESNO = {fold(k): v for k, v in YESNO.items()}


def single(v):
    if v is None or v is MISSING:
        raise Wrong('যে তথ্যটি মেলানোর কথা, সেটি খালি। আগে "খালি নয়" শর্তটি দিন।')
    if not isinstance(v, (str, int, float)):
        raise Wrong(f'এখানে একটি লেখা বা সংখ্যা দরকার। এসেছে {show(v)}।')
    if isinstance(v, str):
        return text(v)
    if not isinstance(v, bool):
        number(v)  # not beyond all bounds
    return v


def same(a, b):
    """Numbers as numbers, dates as dates, and everything else letter by letter, capitals too. 007 and 7 are two different texts."""
    a, b = single(a), single(b)
    if isinstance(a, bool) or isinstance(b, bool):
        a, b = (v if isinstance(v, bool) else YESNO.get(fold(v).lower()) if isinstance(v, str) else None for v in (a, b))
        if a is None or b is None:
            raise Wrong('একদিকে হ্যাঁ/না, অন্যদিকে অন্য কিছু। এ দুটো মেলানো যায় না।')
        return a == b
    texts = isinstance(a, str) and isinstance(b, str)
    if not (texts and any(re.match(r'[+-]?0[0-9]', fold(x[:200])) for x in (a, b))):
        x, y = find_number(a), find_number(b)
        if x is not None and y is not None:
            return x == y
    if not texts:
        raise Wrong(f'একদিকে সংখ্যা, অন্যদিকে লেখা: {show(a)} আর {show(b)}। এ দুটো মেলানো যায় না।')
    x, y = read_date(a), read_date(b)
    if x and y and x[0] and y[0]:
        return compare_dates(a, b) == 0
    return fold(a) == fold(b)


def is_empty(v):
    return v is None or v is MISSING or (isinstance(v, str) and not fold(v)) or (isinstance(v, (list, dict)) and not v)


def part(v, small):
    """The text to look for. Nothing would be found in every text, so that is refused."""
    small = fold(text(small)).casefold()
    if not small:
        raise Wrong('কোন লেখাটি খুঁজব, সেটি খালি।')
    return fold(text(v)).casefold(), small


def contains(a, b):
    if isinstance(a, list):
        if len(a) > ITEMS:
            raise Wrong(f'তালিকাটি খুব বড়। সবচেয়ে বেশি {ITEMS}টি চলে।')
        if is_empty(b):
            raise Wrong('কোন লেখাটি খুঁজব, সেটি খালি।')
        return any([same(x, b) for x in a])
    a, b = part(a, b)
    return b in a


def starts(a, b):
    a, b = part(a, b)
    return a.startswith(b)


CONDITIONS = {
    'equals': ('এর সমান', same),
    'not_equals': ('এর সমান নয়', lambda a, b: not same(a, b)),
    'contains': ('আছে', contains),
    'starts_with': ('দিয়ে শুরু', starts),
    'greater': ('এর চেয়ে বড়', lambda a, b: number(a) > number(b)),
    'less': ('এর চেয়ে ছোট', lambda a, b: number(a) < number(b)),
    'empty': ('খালি', lambda a, _: is_empty(a)),
    'not_empty': ('খালি নয়', lambda a, _: not is_empty(a)),
    'before': ('এর আগে', lambda a, b: compare_dates(a, b) < 0),
    'after': ('এর পরে', lambda a, b: compare_dates(a, b) > 0),
}
ALONE = ('empty', 'not_empty')


def rules(v):
    if not isinstance(v, list) or not 1 <= len(v) <= RULES:
        raise Wrong(f'অন্তত একটি শর্ত দরকার, আর সবচেয়ে বেশি {RULES}টি।')
    for i, r in enumerate(v, 1):
        if not isinstance(r, dict) or set(r) - {'value', 'is', 'with'} or 'value' not in r:
            raise Wrong(f'শর্ত {i}: এতে থাকবে value, is আর with।')
        if not isinstance(r.get('is'), str) or r['is'] not in CONDITIONS:
            raise Wrong(f'শর্ত {i}: "is" হবে এদের একটি: {", ".join(CONDITIONS)}।')
        if r['is'] not in ALONE and 'with' not in r:
            raise Wrong(f'শর্ত {i}: কিসের সঙ্গে মেলাব, তা "with"-এ লিখুন।')
        want = {'greater': number, 'less': number, 'before': date, 'after': date}.get(r['is'])
        if want and not marks(r['with']):
            within(f'শর্ত {i}', want, r['with'])
    return v


def run_filter(p, ctx, box):
    p = settings('filter', p)
    every, no = p.get('match', 'all') == 'all', []
    for i, r in enumerate(p['rules'], 1):  # in order, so that "not_empty" can stand before the others
        name, test = CONDITIONS[r['is']]
        yes = within(f'শর্ত {i}', test, r['value'], r.get('with'))
        if yes and not every:
            return {'matched': i}
        if not yes:
            no.append(f'মান {show(r["value"])}, শর্ত ছিল: ' + ('' if r['is'] in ALONE else show(r['with']) + ' ') + name)
            if every:
                break
    return {'matched': len(p['rules'])} if every and not no else Stop('শর্ত মেলেনি: ' + '; '.join(no[:5]))


# ---- format

def sized(s):
    if len(s) > LONG:
        raise Wrong(f'ফলটি খুব বড় হয়ে যাচ্ছে। সবচেয়ে বেশি {LONG} অক্ষর চলে।')
    return s


def do_replace(p):
    s, find, put = text(p['value']), p['find'], p.get('put', '')
    if len(s) + s.count(find) * (len(put) - len(find)) > LONG:  # counted first, so a huge text is never made
        sized(' ' * (LONG + 1))
    return {'text': s.replace(find, put)}


def do_shorten(p):
    s, most, end = unicodedata.normalize('NFC', text(p['value'])).strip(), p['length'], p.get('end', '…')
    if len(end) >= most:
        raise Wrong('শেষের চিহ্নটি পুরো মাপের সমান বা বড়। মাপ বাড়ান।')
    short = cut(s, most, end)
    if len(s) > most and short == end:
        raise Wrong(f'{most} অক্ষরে প্রথম যুক্তাক্ষরটিও ধরে না। মাপ বাড়ান।')
    return {'text': short}


def do_split(p):
    s, by = text(p['value']), p.get('by', ',')
    if s.count(by) >= ITEMS:
        raise Wrong(f'খুব বেশি টুকরো হয়ে যাচ্ছে। সবচেয়ে বেশি {ITEMS}টি চলে।')
    parts = [x.strip() for x in s.split(by)]
    return {**{str(i): x for i, x in enumerate(parts[:20], 1)}, 'parts': parts, 'count': len(parts), 'last': parts[-1]}


def do_join(p):
    if not isinstance(p['value'], list) or len(p['value']) > ITEMS:
        raise Wrong(f'এখানে একটি তালিকা দরকার, সবচেয়ে বেশি {ITEMS}টি। এসেছে {show(p["value"])}।')
    parts, by = [text(x) for x in p['value']], p.get('by', ', ')
    if sum(map(len, parts)) + len(by) * len(parts) > 2 * LONG:
        sized(' ' * (LONG + 1))
    return {'text': sized(by.join(parts))}


def written(n, p):
    """A number as people read it."""
    s = f'{rounded(n, p["places"]):f}' if 'places' in p else plain(n)
    sign, s = ('-', s[1:]) if s[0] == '-' else ('', s)
    big, dot, small = s.partition('.')
    if p.get('commas', 'none') != 'none':
        head, tail, size = big[:-3], [big[-3:]], 2 if p['commas'] == 'indian' else 3
        while head:
            head, tail = head[:-size], [head[-size:]] + tail
        big = ','.join(tail)
    return (sign + big + dot + small).translate({ord(str(i)): c for i, c in enumerate(DIGITS[p.get('digits', 'en')])})


def do_number(p):
    n = number(p['value'])
    return {'text': written(n, p), 'number': as_json(rounded(n, p.get('places', 10)))}


def do_arithmetic(p):
    a, b = number(p['value']), p['second']
    with localcontext(Context(prec=60, traps=[InvalidOperation, DivisionByZero])):
        try:
            n = {'+': a.__add__, '-': a.__sub__, '*': a.__mul__, '/': a.__truediv__}[p['sign']](b)
        except (DivisionByZero, InvalidOperation):
            raise Wrong('শূন্য দিয়ে ভাগ করা যায় না।')
    if abs(n) >= BIGGEST:
        raise Wrong('হিসাবের ফল খুব বড়।')
    return {'text': written(n, p), 'number': as_json(rounded(n, p.get('places', 10)))}


def do_date(p):
    tz = p.get('zone', INDIA)
    t, timed = date(p['value'], tz)
    t = (t.astimezone(tz) if timed else t) + timedelta(days=p.get('days', 0))
    lang, style = p.get('language', 'bn'), p.get('style', 'date')
    say = lambda s: s.translate({ord(str(i)): c for i, c in enumerate(DIGITS[lang])})
    return {'text': {'date': f'{t:%Y-%m-%d}', 'moment': t.isoformat(timespec='seconds'), 'time': say(f'{t:%H:%M}'),
                     'words': say(f'{t.day} {MONTHS[lang][t.month - 1]} {t.year}'), 'weekday': WEEKDAYS[lang][t.weekday()]}[style]}


def do_lookup(p):
    for k, v in p['pairs'].items():
        if fits(p['value'], k):
            return {'text': v}
    if 'otherwise' not in p:
        raise Wrong(f'তালিকায় {show(p["value"])} নেই। তালিকায় যোগ করুন, অথবা "otherwise" দিন।')
    return {'text': p['otherwise']}


def do_default(p):
    return {'text': p['otherwise'] if is_empty(p['value']) else single(p['value'])}


def fits(a, b):
    """Like same(), but another kind of value is simply another value."""
    try:
        return not is_empty(a) and same(a, b)
    except Wrong:
        return False


# action: what it does, settings it needs, settings it may have
ACTIONS = {
    'trim': (lambda p: {'text': text(p['value']).strip().strip('\ufeff\u200b').strip()}, '', ''),
    'replace': (do_replace, 'find', 'put'),
    'shorten': (do_shorten, 'length', 'end'),
    'split': (do_split, '', 'by'),
    'join': (do_join, '', 'by'),
    'number': (do_number, '', 'digits places commas'),
    'arithmetic': (do_arithmetic, 'sign second', 'digits places commas'),
    'date': (do_date, '', 'style language days zone'),
    'lookup': (do_lookup, 'pairs', 'otherwise'),
    'default': (do_default, 'otherwise', ''),
}


def run_format(p, ctx, box):
    p = settings('format', p)
    return ACTIONS[p['action']][0](p)


# ---- wait

UNITS = {fold(w): n for n, words in {
    MINUTE: 'minute minutes min মিনিট मिनट', HOUR: 'hour hours ঘণ্টা ঘন্টা घंटा घंटे घण्टा घण्टे', DAY: 'day days দিন दिन',
    7 * DAY: 'week weeks সপ্তাহ हफ्ता हफ्ते हफ़्ता हफ़्ते सप्ताह'}.items() for w in words.split()}


def span(v):
    """Seconds in "2 hours" or "১ দিন ৬ ঘণ্টা"."""
    s = fold(v).lower() if isinstance(v, str) and len(v) <= 80 else ''
    pairs = re.findall(r'([0-9]{1,6}(?:\.[0-9]{1,3})?) ?([^\s0-9.,]+)', s)
    if not pairs or re.sub(r'([0-9]{1,6}(?:\.[0-9]{1,3})?) ?([^\s0-9.,]+)', '', s).strip(' ,') or any(u not in UNITS for _, u in pairs):
        raise Wrong(f'কতক্ষণ অপেক্ষা, তা এভাবে লিখুন: ৩০ মিনিট, ২ ঘণ্টা বা ৩ দিন। এসেছে {show(v)}।')
    seconds = sum(float(n) * UNITS[u] for n, u in pairs)
    if not 0 < seconds <= LONGEST_WAIT:
        raise Wrong('অপেক্ষা শূন্যের বেশি আর এক বছরের কম হতে হবে।')
    return seconds


def until(v, tz=INDIA):
    found = read_date(v, tz)
    if not found:
        raise Wrong(f'কখন পর্যন্ত অপেক্ষা, তা বোঝা গেল না: {show(v)}। {DATE_HELP}। শুধু সময়ও চলে: 18:30।')
    return found


def run_wait(p, ctx, box):
    """The end is written down at the first look. A span is over when that much time was seen to pass, whatever the clock shows.
    A moment is over when the clock shows it. A clock that leaps ahead is looked at twice, and one that went back cannot hold it for ever."""
    p, m, now, tz = settings('wait', p), box.mem, box.now, INDIA
    if 'span' not in m:
        if 'for' in p:
            length = p['for']
        else:
            day, clock, tz = until(p['until'], p.get('zone', INDIA))
            here = datetime.fromtimestamp(now, tz)
            end = datetime(*(day or (here.year, here.month, here.day)), *(clock or ()), tzinfo=tz)
            if not day and end <= here:
                end += timedelta(days=1)
            length = end.timestamp() - now
            if length < -DAY:
                raise Wrong(f'এই সময়টা এক দিনেরও বেশি আগে পেরিয়ে গেছে: {show(p["until"])}। তারিখটা দেখুন।')
            if length > LONGEST_WAIT:
                raise Wrong('এক বছরের বেশি অপেক্ষা করা যায় না।')
        m.update(span=length, end=now + length, moment='until' in p, waited=0, seen=now, next=now)
    else:
        doubt = m.pop('doubt', None)
        if now > m['next'] + LATE and (doubt is None or now < doubt):
            m['doubt'] = now  # the computer was off, or the clock is wrong: nothing is counted yet
            return Later(now + AGAIN, 'কম্পিউটারের ঘড়ি আর একবার দেখা হচ্ছে।')
        m['waited'] += max(0, now - m['seen'])
        m['seen'] = now
    left = m['end'] - now if m['moment'] else m['span'] - m['waited']
    if left <= 0:
        return {'text': datetime.fromtimestamp(now, INDIA).isoformat(timespec='seconds'), 'minutes': round(m['waited'] / MINUTE)}
    if m['moment'] and m['waited'] > max(0, m['span']) + DAY:
        raise Wrong('কম্পিউটারের ঘড়ি পিছিয়ে গেছে বলে মনে হচ্ছে। তারিখ আর সময় ঠিক করে "আবার চেষ্টা" চাপুন।')
    m['next'] = now + min(left, LOOK)
    return Later(m['next'], f'অপেক্ষা চলছে, {datetime.fromtimestamp(now + left, INDIA):%Y-%m-%d %H:%M} পর্যন্ত (ভারতীয় সময়)।')


# ---- table. One fixed set of SQL tables; the owner's table and column names are only values in them.

def prepare(db):
    """Once, when the program starts, on the same connection (and so the same file) as the runs."""
    db.execute('CREATE TABLE IF NOT EXISTS table_names(name TEXT PRIMARY KEY, columns TEXT)')
    db.execute('CREATE TABLE IF NOT EXISTS table_rows(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, run TEXT, step TEXT, cells TEXT, size INTEGER, made REAL, UNIQUE(run, step))')
    db.execute('CREATE INDEX IF NOT EXISTS table_rows_name ON table_rows(name, id)')
    db.execute('CREATE TABLE IF NOT EXISTS table_done(run TEXT, step TEXT, result TEXT, UNIQUE(run, step))')  # so that no change is ever made twice


def label(v):
    """The name of a table or a column."""
    s = unicodedata.normalize('NFC', v).strip() if isinstance(v, str) and len(v) <= 200 else ''
    if not 1 <= len(s) <= 60 or any(unicodedata.category(c)[0] == 'C' and c not in JOINERS for c in s):
        raise Wrong(f'টেবিল বা ঘরের নাম ১ থেকে ৬০ অক্ষরের সাধারণ লেখা হবে। এসেছে {show(v)}।')
    return s


def cells(v):
    if not isinstance(v, dict) or not 1 <= len(v) <= CELLS:
        raise Wrong(f'ঘরগুলো এভাবে দিন: {{"নাম": "...", "দাম": 50}}। অন্তত ১টি, সবচেয়ে বেশি {CELLS}টি ঘর।')
    out = {}
    for k, x in v.items():
        k = label(k)
        if re.search(r'[\s.{}]', k):  # {1.row.phone number} could not be read
            raise Wrong(f'ঘরের নামে ফাঁকা জায়গা, ফুটকি বা {{}} চলে না। ফাঁকার বদলে _ দিন, যেমন ফোন_নম্বর। এসেছে {show(k)}।')
        if k in out:
            raise Wrong(f'একই ঘর দুবার আছে: {show(k)}।')
        if isinstance(x, str):
            within(f'ঘর {show(k)}', text, x, CELL)
        elif isinstance(x, (dict, list)) or x is MISSING:
            raise Wrong(f'ঘর {show(k)}: এতে শুধু একটি লেখা বা সংখ্যা রাখা যায়। এসেছে {show(x)}।')
        elif isinstance(x, (int, float)) and not isinstance(x, bool):
            within(f'ঘর {show(k)}', number, x)
        out[k] = x
    return out


def where(v):
    """Only "this column is this value", so a value from outside can never become another condition, nor nothing at all match everything."""
    v = cells(v)
    for k, x in v.items():
        if is_empty(x):
            raise Wrong(f'ঘর {show(k)}: কী খুঁজব, সেটি খালি।')
    return v


def size(row):
    n = sum(len(k) + len(str(x)) for k, x in row.items())
    if n > ROW:
        raise Wrong(f'সারিটি খুব বড়। সবচেয়ে বেশি {ROW} অক্ষর চলে।')
    return n


def columns(db, name):
    found = db.execute('SELECT columns FROM table_names WHERE name=?', (name,)).fetchone()
    return json.loads(found[0]) if found else None


def widen(db, name, row):
    """Writes down the table and its columns."""
    old = columns(db, name)
    if old is None and db.execute('SELECT COUNT(*) FROM table_names').fetchone()[0] >= TABLES:
        raise Wrong(f'সবচেয়ে বেশি {TABLES}টি টেবিল রাখা যায়।')
    new = list(dict.fromkeys([*(old or []), *row]))
    if len(new) > CELLS:
        raise Wrong(f'এক টেবিলে সবচেয়ে বেশি {CELLS}টি ঘর রাখা যায়।')
    if new != old:
        db.execute('INSERT OR REPLACE INTO table_names VALUES(?,?)', (name, json.dumps(new)))


def room(db, name):
    rows, letters = db.execute('SELECT COUNT(*), COALESCE(SUM(size), 0) FROM table_rows WHERE name=?', (name,)).fetchone()
    if rows > ROWS or letters > TABLE:
        raise Wrong(f'টেবিল {show(name)} ভরে গেছে: সবচেয়ে বেশি {ROWS}টি সারি বা {TABLE} অক্ষর। পুরোনো সারি সরান বা নতুন টেবিল নিন।')


def matching(db, name, want):
    """The rows that fit, oldest first, one by one."""
    have = columns(db, name)
    if have is None:
        return
    for k in want:
        if k not in have:
            raise Wrong(f'টেবিল {show(name)}-এ {show(k)} নামে কোনো ঘর নেই। বানান দেখুন।')
    last = 0
    while True:  # in small parts, so a change to a row cannot disturb the reading
        part = db.execute('SELECT id, cells FROM table_rows WHERE name=? AND id>? ORDER BY id LIMIT 200', (name, last)).fetchall()
        if not part:
            return
        for ident, row in part:
            last, row = ident, json.loads(row)
            if all(fits(row.get(k), x) for k, x in want.items()):
                yield ident, row


def table_add(db, p, box):
    row = p['row']
    widen(db, p['table'], row)
    ident = db.execute('INSERT INTO table_rows(name, run, step, cells, size, made) VALUES(?,?,?,?,?,?)',
                       (p['table'], box.run, box.step, json.dumps(row), size(row), box.now)).lastrowid
    room(db, p['table'])
    return {'id': ident, 'count': 1}


def table_find(db, p, box):
    rows, letters, more = [], 0, False
    for _, row in matching(db, p['table'], p.get('where', {})):
        letters += size(row)
        if len(rows) >= p.get('limit', 10) or (rows and letters > FOUND_LETTERS):
            more = True
            break
        rows.append(row)
    return {'count': len(rows), 'rows': rows, 'row': rows[0] if rows else {}, 'more': more}


def table_update(db, p, box):
    n = 0
    for ident, row in matching(db, p['table'], p['where']):
        row = {**row, **p['set']}
        db.execute('UPDATE table_rows SET cells=?, size=? WHERE id=?', (json.dumps(row), size(row), ident))
        n += 1
    if n:
        widen(db, p['table'], p['set'])
        room(db, p['table'])
    return {'count': n}


def table_take(db, p, box):
    """The oldest row that fits leaves the table and goes to this run, in one act."""
    for ident, row in matching(db, p['table'], p.get('where', {})):
        db.execute('DELETE FROM table_rows WHERE id=?', (ident,))
        return {'count': 1, 'row': row, 'id': ident}
    return {'count': 0, 'row': {}}


TABLE_ACTIONS = {
    'add': (table_add, 'row', ''),
    'find': (table_find, '', 'where limit'),
    'update': (table_update, 'where set', ''),
    'take': (table_take, '', 'where'),
}


def run_table(p, ctx, box):
    """Runs inside the transaction in which the engine also writes that this step is done. So there is both, or neither."""
    p, db = settings('table', p), box.db
    if db is None or not db.in_transaction:
        raise RuntimeError('the table step must run inside the transaction of the engine')
    done = db.execute('SELECT result FROM table_done WHERE run=? AND step=?', (box.run, box.step)).fetchone()
    if done:
        return json.loads(done[0])
    out = TABLE_ACTIONS[p['action']][0](db, p, box)
    if p['action'] != 'find':
        db.execute('INSERT INTO table_done VALUES(?,?,?)', (box.run, box.step, json.dumps(out)))
    return out


def harmless(v):
    """A cell for a spreadsheet. Nothing in it can begin a formula, not even where a program splits at other signs than the comma."""
    if v is None or isinstance(v, bool):
        return '' if v is None else str(v).upper()
    if isinstance(v, (int, float)):
        return plain(number(v))
    out, start = [], True
    for c in v.encode('utf-8', 'replace').decode().replace('\0', ''):
        if start and unicodedata.normalize('NFKC', c) in ('=', '+', '-', '@', '\u2212'):
            out.append("'")
            start = False
        elif c in ';\t\r\n':
            start = True
        elif not (c.isspace() or c in '"\'' or unicodedata.category(c)[0] in 'CM'):
            start = False
        out.append(c)
    return ''.join(out)


def csv_bytes(db, name):
    """The whole table for Excel, LibreOffice or Google Sheets. The mark at the beginning lets Excel read Bengali."""
    name = label(name)
    head = columns(db, name)
    if head is None:
        raise Wrong(f'{show(name)} নামে কোনো টেবিল নেই।')
    f = io.StringIO(newline='')
    w = csv.writer(f, quoting=csv.QUOTE_ALL)
    w.writerow(map(harmless, head))
    for _, row in matching(db, name, {}):
        w.writerow([harmless(row.get(k)) for k in head])
    return f.getvalue().encode('utf-8-sig')


# ---- settings

def marks(v):
    """Is there a {mark} in it, which is filled in only when the step runs?"""
    if isinstance(v, dict):
        return any(marks(x) for x in v.values())
    if isinstance(v, list):
        return any(map(marks, v))
    return isinstance(v, str) and bool(re.search(r'\{[^{}]+\}', v))


def one_of(*names):
    def check(v):
        if not isinstance(v, str) or v not in names:
            raise Wrong(f'এখানে হবে এদের একটি: {", ".join(names)}। এসেছে {show(v)}।')
        return v
    return check


def pairs(v):
    if not isinstance(v, dict) or not 1 <= len(v) <= ITEMS:
        raise Wrong(f'তালিকাটি এভাবে দিন: {{"mon": "সোমবার"}}। সবচেয়ে বেশি {ITEMS}টি।')
    for x in v.values():
        if not marks(x):
            single(x)
    return v


def anything(v):
    return v


def within(name, do, *a):
    """Says where the mistake is."""
    try:
        return do(*a)
    except Wrong as e:
        raise Wrong(f'{name}: {e}') from None


# kind: how it is read (raises Wrong). need: always needed. fixed: it decides, so it must stand in the flow and never come from outside;
# 'keys' means that only the names in it are fixed.
Field = collections.namedtuple('Field', 'kind need fixed', defaults=[False, False])
# run, fields, out and test and check as in auto.STEPS. repeat: may be done again after a break. shared: needs box.db inside the engine's transaction.
# missing: takes MISSING for a mark that is unknown.
Step = collections.namedtuple('Step', 'run fields out test check repeat shared missing', defaults=[lambda p: None, True, False, False])
STEPS = {
    'filter': Step(run_filter, {
        'match': Field(one_of('all', 'any'), fixed=True),
        'rules': Field(rules, True, 'keys'),
    }, 'own', 'Filter', missing=True),
    'format': Step(run_format, {
        'action': Field(one_of(*ACTIONS), True, True),
        'value': Field(anything, True),
        'find': Field(some_text), 'put': Field(text), 'length': Field(lambda v: whole(v, 1, LONG)), 'end': Field(lambda v: text(v, 20)),
        'by': Field(some_text), 'places': Field(lambda v: whole(v, 0, 10)), 'second': Field(number),
        'digits': Field(one_of(*DIGITS), fixed=True), 'commas': Field(one_of('none', 'indian', 'western'), fixed=True), 'sign': Field(one_of('+', '-', '*', '/'), fixed=True),
        'style': Field(one_of('date', 'moment', 'time', 'words', 'weekday'), fixed=True), 'language': Field(one_of(*MONTHS), fixed=True),
        'days': Field(lambda v: whole(v, -3660, 3660)), 'zone': Field(zone),
        'pairs': Field(pairs, fixed='keys'), 'otherwise': Field(single),
    }, 'own', 'Format', missing=True),
    'wait': Step(run_wait, {'for': Field(span), 'until': Field(anything), 'zone': Field(zone)}, 'own', 'Wait'),
    'table': Step(run_table, {
        'action': Field(one_of(*TABLE_ACTIONS), True, True),
        'table': Field(label, True, True),
        'row': Field(cells, fixed='keys'), 'set': Field(cells, fixed='keys'), 'where': Field(where, fixed='keys'),
        'limit': Field(lambda v: whole(v, 1, FOUND)),
    }, 'own', 'Table', shared=True),
}
COMMON = {'do', 'name', 'ask', 'go_on'}  # settings that every step may have; the engine looks after them


def misfit(name, p):
    """Settings that are missing, unknown, or belong to another action."""
    fields, given = STEPS[name].fields, set(p) - COMMON
    out = [f'অজানা ঘর: {show(k)}।' for k in sorted(given - set(fields), key=str)]
    out += [f'"{k}" দেওয়া হয়নি।' for k, f in fields.items() if f.need and k not in p]
    if name == 'wait' and ('for' in p) == ('until' in p):
        out.append('"for" (কতক্ষণ) বা "until" (কখন পর্যন্ত), এ দুটোর ঠিক একটি দিন।')
    actions = {'format': ACTIONS, 'table': TABLE_ACTIONS}.get(name, {})
    action = p.get('action')
    if isinstance(action, str) and action in actions:
        need, may = actions[action][1].split(), actions[action][2].split()
        out += [f'"{action}" কাজে "{k}" দরকার।' for k in need if k not in p]
        out += [f'"{action}" কাজে "{k}" লাগে না।' for k in fields if k in given and not fields[k].need and k not in need + may]
    return out


def settings(name, p):
    """The filled settings, each read as its kind."""
    bad = misfit(name, p)
    if bad:
        raise Wrong(' '.join(bad))
    return {k: within(k, f.kind, p[k]) for k, f in STEPS[name].fields.items() if k in p}


def shape(v):
    """{marks} inside stand for values that come later."""
    return {k: 'x' if marks(x) else x for k, x in v.items()} if isinstance(v, dict) else v


def faults(step):
    """Mistakes in a step as it stands in the flow, before anything is filled in. An empty list means that it is fine."""
    name = step.get('do')
    out = misfit(name, step)
    for k, f in STEPS[name].fields.items():
        if k not in step:
            continue
        v = step[k]
        if f.fixed is True and marks(v):
            out.append(f'{k}: এটি ফ্লোতেই লেখা থাকতে হবে, বাইরের লেখা থেকে আসতে পারে না।')
        elif f.fixed == 'keys' or not marks(v):
            try:
                if name == 'wait' and k == 'until':
                    until(v)
                within(k, f.kind, shape(v))
            except Wrong as e:
                out.append(str(e))
    return out
