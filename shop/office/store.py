"""The office's rules and its database. Money is whole paise everywhere; amounts come in as text and go out as text."""
import base64, csv, hashlib, io, json, os, re, sqlite3, threading, time, unicodedata
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / 'private' / 'office'
APP_ID, VERSION = 0x4F464943, 1
TOP = 10 ** 11           # 100 crore rupees, the largest single amount
FILE_MAX = 5 << 20
BOOK_MAX = 300 << 20     # the whole book with its bill pictures; a backup must fit into the browser's memory
MONTHS = 'জানুয়ারি ফেব্রুয়ারি মার্চ এপ্রিল মে জুন জুলাই আগস্ট সেপ্টেম্বর অক্টোবর নভেম্বর ডিসেম্বর'.split()
STAGES = {'enquiry': 'খোঁজ নিয়েছে', 'quoted': 'দাম জানিয়েছি', 'agreed': 'রাজি হয়েছে', 'working': 'কাজ চলছে', 'review': 'ক্রেতা দেখছে', 'delivered': 'দিয়ে দিয়েছি', 'dropped': 'বাতিল'}
OPEN_STAGES = ('enquiry', 'quoted', 'agreed', 'working', 'review')
NEXT = {'enquiry': 'দাম জানান', 'quoted': 'উত্তর এলো কি না দেখুন', 'agreed': 'কাজ শুরু করুন', 'working': 'কাজ শেষ করে দেখতে দিন', 'review': 'মত শুনে কাজ বুঝিয়ে দিন'}

SCHEMA = '''
CREATE TABLE people(id INTEGER PRIMARY KEY AUTOINCREMENT, ver INTEGER NOT NULL DEFAULT 1, name TEXT NOT NULL, contact TEXT NOT NULL, address TEXT NOT NULL) STRICT;
CREATE TABLE files(id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL CHECK(kind IN('image/jpeg','image/png','image/webp','application/pdf')), data BLOB NOT NULL) STRICT;
CREATE TABLE bills(id INTEGER PRIMARY KEY AUTOINCREMENT, ver INTEGER NOT NULL DEFAULT 1, kind TEXT NOT NULL CHECK(kind IN('invoice','quote')), no TEXT NOT NULL UNIQUE, fy INTEGER NOT NULL,
  person INTEGER REFERENCES people(id) ON DELETE SET NULL, lang TEXT NOT NULL CHECK(lang IN('bn','hi','en')), date TEXT NOT NULL, due TEXT NOT NULL,
  sub INTEGER NOT NULL CHECK(sub>0), tax INTEGER NOT NULL CHECK(tax>=0), total INTEGER NOT NULL CHECK(total=sub+tax), advance INTEGER NOT NULL CHECK(advance BETWEEN 0 AND total),
  rate INTEGER NOT NULL, taxno TEXT NOT NULL, seller TEXT NOT NULL, note TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN('open','cancelled')), quote INTEGER UNIQUE REFERENCES bills(id)) STRICT;
CREATE TABLE lines(id INTEGER PRIMARY KEY AUTOINCREMENT, bill INTEGER NOT NULL REFERENCES bills(id) ON DELETE CASCADE, what TEXT NOT NULL, qty INTEGER NOT NULL CHECK(qty>0), price INTEGER NOT NULL CHECK(price>=0), amount INTEGER NOT NULL) STRICT;
CREATE TABLE entries(id INTEGER PRIMARY KEY AUTOINCREMENT, ver INTEGER NOT NULL DEFAULT 1, date TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN('in','out','refund')),
  amount INTEGER NOT NULL CHECK(amount>0), fee INTEGER NOT NULL CHECK(fee>=0), category TEXT NOT NULL, source TEXT NOT NULL, note TEXT NOT NULL,
  file INTEGER REFERENCES files(id) ON DELETE SET NULL, bill INTEGER REFERENCES bills(id)) STRICT;
CREATE INDEX entries_date ON entries(date);
CREATE INDEX entries_bill ON entries(bill);
CREATE TABLE sales(id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT NOT NULL, ext TEXT NOT NULL, date TEXT NOT NULL, minor INTEGER NOT NULL CHECK(minor>0), paise INTEGER NOT NULL,
  refunded INTEGER NOT NULL DEFAULT 0, entry INTEGER REFERENCES entries(id) ON DELETE SET NULL, UNIQUE(source, ext)) STRICT;
CREATE INDEX sales_ext ON sales(ext);
CREATE TABLE seen(sha TEXT PRIMARY KEY, source TEXT NOT NULL, idcol TEXT NOT NULL) STRICT;
CREATE TABLE orders(id INTEGER PRIMARY KEY AUTOINCREMENT, ver INTEGER NOT NULL DEFAULT 1, what TEXT NOT NULL, person INTEGER REFERENCES people(id) ON DELETE SET NULL, price INTEGER NOT NULL CHECK(price>=0),
  due TEXT NOT NULL, stage TEXT NOT NULL CHECK(stage IN('enquiry','quoted','agreed','working','review','delivered','dropped')), files TEXT NOT NULL, next TEXT NOT NULL, bill INTEGER REFERENCES bills(id)) STRICT;
CREATE TABLE notes(id INTEGER PRIMARY KEY AUTOINCREMENT, ver INTEGER NOT NULL DEFAULT 1, date TEXT NOT NULL, what TEXT NOT NULL, done INTEGER NOT NULL DEFAULT 0 CHECK(done IN(0,1))) STRICT;
CREATE TABLE series(kind TEXT NOT NULL, fy INTEGER NOT NULL, last INTEGER NOT NULL, PRIMARY KEY(kind, fy)) STRICT;
CREATE TABLE settings(k TEXT PRIMARY KEY, v TEXT NOT NULL) STRICT;
CREATE TABLE done(rid TEXT PRIMARY KEY, at INTEGER NOT NULL, out TEXT NOT NULL) STRICT;
'''


class Fault(Exception):
    """Something the owner can put right; the text is shown on the page."""


class Changed(Fault):
    """Another tab was faster."""
    def __init__(self):
        super().__init__('এটা অন্য ট্যাবে বদলানো বা মোছা হয়েছে। এখানকার বদল সেভ হয়নি। বন্ধ করে নতুন লেখাটা দেখে নিন।')


# ---- reading what was typed

DIGITS = {ord(c): str(i % 10) for i, c in enumerate('০১২৩৪৫৬৭৮৯०१२३४५६७८९')}


def text(d, k, name, most=200, need=False, lines=False):
    v = d.get(k, '')
    if not isinstance(v, str):
        raise Fault(f'{name}: লেখা হতে হবে।')
    v = unicodedata.normalize('NFC', v.replace('\r\n', '\n'))
    # control characters and signs that turn the reading direction are dropped; the joiners of Bengali stay
    v = ''.join(c for c in v if (c == '\n' and lines) or unicodedata.category(c) not in ('Cc', 'Cs', 'Zl', 'Zp') and not ('\u202a' <= c <= '\u202e' or '\u2066' <= c <= '\u2069')).strip()
    if len(v) > most:
        raise Fault(f'{name}: {most} অক্ষরের বেশি হবে না।')
    if need and not v:
        raise Fault(f'{name} লিখুন।')
    return v


def whole(raw, places, name='টাকার অঙ্ক'):
    """'1,23,456.50' with 2 places is 12345650. Never through a floating number."""
    s = raw.strip().translate(DIGITS) if isinstance(raw, str) and len(raw) < 40 else '?'
    s = re.sub(r'^(₹|Rs\.?|INR)\s*', '', s, flags=re.I)
    m = re.fullmatch(r'(\d+|\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})*,\d{3})(?:\.(\d+))?', s, re.A)
    frac = (m[2] or '').rstrip('0') if m else ''
    if not m or len(frac) > places:
        raise Fault(f'{name} বোঝা গেল না। এভাবে লিখুন: 1250 বা 1,250.50')
    return int(m[1].replace(',', '')) * 10 ** places + int(frac.ljust(places, '0') or 0)


def money(d, k, name, need=True):
    raw = d.get(k, '')
    if raw in ('', None) and not need:
        return 0
    n = whole(raw, 2, name)
    if n > TOP:
        raise Fault(f'{name} বেশি বড়। সবচেয়ে বেশি {inr(TOP)}।')
    if need and not n:
        raise Fault(f'{name} শূন্যের বেশি হতে হবে।')
    return n


def day(d, k, name, need=True, future=True):
    v = d.get(k, '')
    if v == '' and not need:
        return ''
    try:
        if not isinstance(v, str) or not re.fullmatch(r'20\d\d-\d\d-\d\d', v, re.A):
            raise ValueError
        date.fromisoformat(v)
    except ValueError:
        raise Fault(f'{name} ঠিক নয়।') from None
    if not future and v > today():
        raise Fault(f'{name} আজকের পরে হতে পারে না।')
    return v


def one_of(d, k, allowed, name):
    v = d.get(k)
    if not isinstance(v, str) or v not in allowed:
        raise Fault(f'{name} বেছে নিন।')
    return v


def number(d, k, need=True):
    v = d.get(k)
    if v in (None, '') and not need:
        return None
    if isinstance(v, str) and re.fullmatch(r'\d{1,15}', v, re.A):
        v = int(v)
    if type(v) is not int or not 0 < v < 10 ** 15:
        raise Fault('কোনটা, বোঝা গেল না। পাতাটা আবার খুলুন।')
    return v


# ---- showing

def plain(p):
    return f'{"-" if p < 0 else ""}{abs(p) // 100}.{abs(p) % 100:02}'


def inr(p):
    r, c = divmod(abs(p), 100)
    s = str(r)
    head, tail = s[:-3], s[-3:]
    head = re.sub(r'(?<=\d)(?=(\d\d)+$)', ',', head)
    return f'{"-" if p < 0 else ""}₹{head + "," if head else ""}{tail}.{c:02}'


def quantity(q):
    return f'{q // 1000}.{q % 1000:03}'.rstrip('0').rstrip('.')


def nice(iso, months=MONTHS):
    return f'{int(iso[8:])} {months[int(iso[5:7]) - 1]} {iso[:4]}' if iso else ''


def today():
    return date.today().isoformat()


def later(iso, days):
    return (date.fromisoformat(iso) + timedelta(days)).isoformat()


def fy_of(iso):
    return int(iso[:4]) - (iso[5:7] < '04')


def fy_name(y):
    return f'{y % 100:02}-{(y + 1) % 100:02}'


def safe_cell(v):
    """A cell that a spreadsheet would take for a formula gets an apostrophe in front."""
    return "'" + v if unicodedata.normalize('NFKC', v).lstrip()[:1] in ('=', '+', '-', '@', '|') or v[:1] in ('\t', '\r', '\n') else v


# ---- the sales file of a checkout

GUESS = {
    'id': ('purchase id', 'sale id', 'payment id', 'order id', 'transaction id', 'order number', 'id'),
    'date': ('purchase date', 'payment date', 'sale date', 'order date', 'created at', 'paid at', 'date'),
    'amount': ('sale price', 'total price', 'order amount', 'total amount', 'amount', 'gross', 'total', 'price'),
    'fee': ('fees', 'total fees', 'fee', 'gumroad fee', 'instamojo fees', 'commission'),
    'item': ('item name', 'product name', 'product', 'purpose', 'item', 'description'),
    'refund': ('partial refund', 'amount refunded', 'refund amount', 'refunded amount'),
    'refunded': ('fully refunded', 'refunded', 'refund status'),
    'status': ('status', 'payment status', 'order status'),
    'currency': ('currency', 'currency code'),
    'disputed': ('disputed', 'chargeback', 'chargedback'),
}
PAID = {'paid', 'captured', 'success', 'successful', 'succeeded', 'completed', 'complete', 'credit', 'refunded', 'partially refunded', 'partial', 'full'}
YES = {'true', 'yes', '1', 'y', 'full', 'refunded', 'fully refunded'}
SOURCES = ('Gumroad', 'Razorpay', 'Instamojo', 'Google Play Books', 'Amazon KDP', 'Pothi', 'অন্য')
CURRENCIES = {'INR': '₹', 'USD': '$', 'EUR': '€', 'GBP': '£'}


def simple(h):
    return ' '.join(re.sub(r'\(.*?\)|[^a-z0-9]+', ' ', h.lower()).split())


def read_csv(raw):
    if len(raw) > FILE_MAX:
        raise Fault('ফাইলটা 5 MB-র চেয়ে বড়। কম দিনের হিসেব নামিয়ে আবার দিন।')
    try:
        t = raw.decode('utf-16' if raw[:2] in (b'\xff\xfe', b'\xfe\xff') else 'utf-8-sig')
    except UnicodeDecodeError:
        raise Fault('ফাইলটা পড়া গেল না। দোকান থেকে নামানো আসল CSV ফাইলটাই দিন, Excel-এ খুলে সেভ করা কপি নয়।') from None
    if '\0' in t or not t.strip():
        raise Fault('এটা CSV ফাইল নয়, বা ফাইলটা খালি।')
    first = t.lstrip().split('\n')[0]
    sep = max(',;\t', key=first.count)
    try:
        rows = [r for r in csv.reader(io.StringIO(t.lstrip(), newline=''), delimiter=sep, strict=True) if any(c.strip() for c in r)]
    except csv.Error:
        raise Fault('CSV ফাইলটা ভাঙা বা মাঝপথে কাটা। আবার নামিয়ে দিন। কিছুই তোলা হয়নি।') from None
    head = [h.strip() for h in rows[0]]
    if len(head) < 2 or len(head) > 200 or len(rows) < 2:
        raise Fault('ফাইলে বিক্রির কোনো লাইন নেই, বা এটা CSV নয়।')
    if len(rows) > 20001:
        raise Fault('একবারে 20,000 লাইনের বেশি নয়। কম দিনের হিসেব নামিয়ে দিন।')
    if len(set(head)) < len(head):
        raise Fault('ফাইলে একই নামের দুটো ঘর আছে, তাই নিরাপদে পড়া গেল না।')
    return head, rows[1:]


def guess(head):
    names = [simple(h) for h in head]
    return {k: next((head[names.index(n)] for n in want if n in names), '') for k, want in GUESS.items()}


def file_date(s, order):
    s = s.strip().translate(DIGITS)
    if m := re.fullmatch(r'(\d{4}-\d\d-\d\d)([T ].*)?', s):
        if m[2] and re.search(r'(Z|UTC|[+-]\d\d:?\d\d)$', s):  # a clock elsewhere: 31 March evening there can be 1 April here
            return datetime.fromisoformat(re.sub(r' ?UTC$', '+00:00', s).replace(' +', '+')).astimezone().date().isoformat()
        return date.fromisoformat(m[1]).isoformat()
    if m := re.match(r'(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})(?!\d)', s):
        a, b = int(m[1]), int(m[2])
        return date(int(m[3]), *((b, a) if order == 'dmy' else (a, b))).isoformat()
    short = re.sub(r'\s+\d{1,2}:.*$', '', s).replace(',', '')
    for f in ('%d %b %Y', '%b %d %Y', '%d %B %Y', '%B %d %Y', '%d-%b-%Y'):
        try:
            return datetime.strptime(short, f).date().isoformat()
        except ValueError:
            pass
    raise ValueError


def file_money(s, currency):
    """Smallest units of the file's currency; may be negative."""
    s = s.strip()
    neg = s.startswith('-') or s.startswith('(') and s.endswith(')')
    s = s.strip('()-').strip()
    for mark in (currency, CURRENCIES[currency]):
        s = s.removeprefix(mark).removesuffix(mark).strip()
    s = s.strip('-').strip()
    n = whole(s, 2)
    if n > TOP:
        raise Fault('অঙ্কটা বেশি বড়।')
    return -n if neg else n


class Book:
    def __init__(self):
        self.lock = threading.RLock()
        self.warning = ''
        self.path = DATA / 'office.db'
        for f in DATA.glob('*.tmp'):  # left by a power cut
            f.unlink(missing_ok=True)
        self.open()

    def open(self):
        new, self.db = not self.path.exists(), None
        try:
            self.db = self.connect(self.path)
            if new or not self.q('SELECT 1 FROM sqlite_master'):
                self.fresh(self.db)
            else:
                v = self.q('PRAGMA user_version')[0][0]
                if v > VERSION:
                    raise SystemExit('The book was made by a newer version of this tool. Use the newer version.')
                fault = self.examine(self.db)
                if fault:
                    raise sqlite3.DatabaseError(fault)
        except sqlite3.OperationalError:
            raise
        except (sqlite3.DatabaseError, ValueError):  # damaged text inside comes as a ValueError
            if self.db:
                self.db.close()
            kept = DATA / f'damaged-{datetime.now():%Y%m%d-%H%M%S}.db'
            os.replace(self.path, kept)
            if (j := DATA / 'office.db-journal').exists():
                os.replace(j, DATA / (kept.name + '-journal'))
            self.warning = f'খাতার ফাইলটা নষ্ট হয়ে গিয়েছিল। সেটা {kept.name} নামে রাখা আছে, আর এখন খাতা খালি। নতুন কিছু লেখার আগে "ব্যাকআপ" থেকে ফিরিয়ে আনুন।'
            self.db = self.connect(self.path)
            self.fresh(self.db)

    @staticmethod
    def connect(path):
        db = sqlite3.connect(path, check_same_thread=False, isolation_level=None, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            for p in ('journal_mode=DELETE', 'synchronous=EXTRA', 'foreign_keys=ON', 'secure_delete=ON', 'trusted_schema=OFF'):
                db.execute('PRAGMA ' + p)
        except BaseException:
            db.close()  # Windows cannot move a file that is still open
            raise
        return db

    @staticmethod
    def fresh(db):
        db.executescript(f'BEGIN IMMEDIATE;{SCHEMA};PRAGMA application_id={APP_ID};PRAGMA user_version={VERSION};COMMIT;')

    @classmethod
    def examine(cls, db):
        """What is wrong with this database, or nothing. Only our own tables are let in: a strange trigger or view could change the book later."""
        shape = lambda d: {tuple(r) for r in d.execute('SELECT type, name, tbl_name, sql FROM sqlite_master')}
        model = cls.connect(':memory:')
        cls.fresh(model)
        same = shape(db) == shape(model)
        model.close()
        if db.execute('PRAGMA application_id').fetchone()[0] != APP_ID or not same:
            return 'not a book of this tool'
        if db.execute('PRAGMA integrity_check').fetchone()[0] != 'ok' or db.execute('PRAGMA foreign_key_check').fetchone():
            return 'damaged'
        for (table,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name<>'files'").fetchall():
            for _ in db.execute(f'SELECT * FROM {table}'):  # every text must be readable, or a whole list would fail later
                pass
        for (v,) in db.execute('SELECT DISTINCT seller FROM bills'):
            j = json.loads(v)
            if not isinstance(j, dict) or {*j} != {'name', 'address', 'contact', 'pay'}:
                return 'damaged'
        # a date of another shape would break every list
        for table, col in (('entries', 'date'), ('bills', 'date'), ('bills', 'due'), ('orders', 'due'), ('notes', 'date'), ('sales', 'date')):
            for (v,) in db.execute(f'SELECT DISTINCT {col} FROM {table}'):
                try:
                    if v or table != 'orders':
                        day({'d': v}, 'd', '')
                except Fault:
                    return 'damaged'
        return ''

    def q(self, sql, *a):
        with self.lock:
            return self.db.execute(sql, a).fetchall()

    def one(self, table, i):
        r = self.q(f'SELECT * FROM {table} WHERE id=?', i)
        if not r:
            raise Changed()
        return r[0]

    @contextmanager
    def all_or_nothing(self):
        with self.lock:
            self.db.execute('BEGIN IMMEDIATE')
            try:
                yield
                self.db.execute('COMMIT')
            except BaseException:
                if self.db.in_transaction:
                    self.db.execute('ROLLBACK')
                raise

    def do(self, name, d):
        """One button press: everything is saved or nothing, and the same press arriving twice counts once."""
        f = getattr(self, 'do_' + name, None) if re.fullmatch(r'[a-z_]+', name) else None
        if not f:
            raise Fault('এমন কাজ নেই।')
        rid = d.get('rid')
        if not isinstance(rid, str) or not re.fullmatch(r'[0-9a-f-]{36}', rid):
            raise Fault('পাতাটা আবার খুলুন।')
        with self.all_or_nothing():
            before = self.q('SELECT out FROM done WHERE rid=?', rid)
            if before:
                return json.loads(before[0]['out'])
            out = f(d) or {}
            self.q('DELETE FROM done WHERE at<?', int(time.time()) - 7 * 86400)
            self.q('INSERT INTO done VALUES(?,?,?)', rid, int(time.time()), json.dumps(out))
            return out

    def put(self, table, d, row):
        """Adds a row, or changes one when the page had seen its newest state."""
        i = number(d, 'id', need=False)
        if i is None:
            return self.db.execute(f'INSERT INTO {table}({",".join(row)}) VALUES({",".join("?" * len(row))})', [*row.values()]).lastrowid
        n = self.db.execute(f'UPDATE {table} SET {",".join(k + "=?" for k in row)}, ver=ver+1 WHERE id=? AND ver=?', [*row.values(), i, number(d, 'ver')]).rowcount
        if n != 1:
            raise Changed()
        return i

    def drop(self, table, d):
        if self.db.execute(f'DELETE FROM {table} WHERE id=? AND ver=?', (number(d, 'id'), number(d, 'ver'))).rowcount != 1:
            raise Changed()

    def check_ver(self, table, d):
        r = self.one(table, number(d, 'id'))
        if r['ver'] != number(d, 'ver'):
            raise Changed()
        return r

    # ---- settings

    def settings(self):
        s = dict(name='', address='', contact='', pay='', taxno='', rate='', prefix='INV', backup='')
        s.update({r['k']: r['v'] for r in self.q('SELECT * FROM settings')})
        return s

    def do_settings(self, d):
        s = {'name': text(d, 'name', 'নাম', 100), 'address': text(d, 'address', 'ঠিকানা', 300, lines=True), 'contact': text(d, 'contact', 'ফোন বা ইমেল', 120),
             'pay': text(d, 'pay', 'টাকা পাঠানোর ঠিকানা', 300, lines=True), 'taxno': text(d, 'taxno', 'ট্যাক্স নম্বর', 20).upper(), 'rate': text(d, 'rate', 'ট্যাক্সের হার', 8),
             'prefix': text(d, 'prefix', 'বিলের নম্বরের শুরু', 5).upper() or 'INV'}
        if not re.fullmatch(r'[A-Z0-9]{1,5}', s['prefix'], re.A) or s['prefix'] == 'QT':
            raise Fault('বিলের নম্বরের শুরুতে 1 থেকে 5টা ইংরেজি অক্ষর বা সংখ্যা দিন। QT চলবে না, সেটা কোটেশনের।')
        if bool(s['taxno']) != bool(s['rate']):
            raise Fault('ট্যাক্স নম্বর আর হার, দুটোই দিন, নয়তো দুটোই খালি রাখুন।')
        if s['taxno']:
            r = whole(s['rate'].rstrip('% '), 2, 'ট্যাক্সের হার')
            if not re.fullmatch(r'[A-Z0-9-]{5,20}', s['taxno'], re.A) or not 0 < r <= 10000:
                raise Fault('ট্যাক্স নম্বর বা হার ঠিক নয়। হার 0-র বেশি আর 100-র মধ্যে হবে।')
            s['rate'] = quantity(r * 10)
        shown = d.get('was')  # two tabs: what this tab had read must still stand
        if shown != self.settings_mark():
            raise Changed()
        for k, v in s.items():
            self.q('INSERT INTO settings VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v', k, v)

    def settings_mark(self):
        s = self.settings()
        s.pop('backup')
        return hashlib.sha256(json.dumps(s, sort_keys=True).encode()).hexdigest()

    def do_backed_up(self, d):
        self.q("INSERT INTO settings VALUES('backup',?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", today())

    # ---- buyers

    def do_person(self, d):
        return {'id': self.put('people', d, {'name': text(d, 'name', 'ক্রেতার নাম', 100, need=True), 'contact': text(d, 'contact', 'ফোন বা ইমেল', 120), 'address': text(d, 'address', 'ঠিকানা', 300, lines=True)})}

    def who(self, d):
        """The chosen buyer, or a new one whose name was typed."""
        i = number(d, 'person', need=False)
        if i is None:
            return self.do_person({'name': d.get('new_name', ''), 'contact': d.get('new_contact', '')})['id']
        self.one('people', i)
        return i

    def do_person_delete(self, d):
        p = self.check_ver('people', d)
        self.q("UPDATE orders SET files='', next='', ver=ver+1 WHERE person=?", p['id'])
        self.q("UPDATE bills SET note='', ver=ver+1 WHERE person=?", p['id'])
        self.drop('people', d)
        (DATA / 'before-restore.db').unlink(missing_ok=True)
        # what the owner typed by hand elsewhere is counted, not changed
        left = 0
        for w in {w.casefold() for w in (p['name'], p['contact']) if len(w) > 2}:
            for t, cols in (('entries', ('source', 'note')), ('orders', ('what',)), ('notes', ('what',)), ('lines', ('what',))):
                left += sum(any(w in r[c].casefold() for c in cols) for r in self.q(f'SELECT {",".join(cols)} FROM {t}'))
        return {'left': left}

    # ---- money book

    def take_file(self, d):
        raw = d.get('file')
        if not raw:
            return None
        try:
            b = base64.b64decode(raw, validate=True) if isinstance(raw, str) else b''
        except ValueError:
            b = b''
        kind = 'image/jpeg' if b[:3] == b'\xff\xd8\xff' else 'image/png' if b[:8] == b'\x89PNG\r\n\x1a\n' else 'image/webp' if b[:4] == b'RIFF' and b[8:12] == b'WEBP' else 'application/pdf' if b[:5] == b'%PDF-' else ''
        if not kind:
            raise Fault('বিলের ছবি JPG, PNG বা WebP, কিংবা PDF হতে হবে। iPhone-এর HEIC ছবি আগে JPG করে নিন।')
        if len(b) > FILE_MAX:
            raise Fault('বিলের ফাইল 5 MB-র বেশি হবে না।')
        pages, size = self.q('PRAGMA page_count')[0][0], self.q('PRAGMA page_size')[0][0]
        if pages * size + len(b) > BOOK_MAX:
            raise Fault('খাতায় আর ছবির জায়গা নেই (300 MB)। পুরোনো বিলের ছবি আলাদা রেখে এখান থেকে সরান।')
        return self.db.execute('INSERT INTO files(kind,data) VALUES(?,?)', (kind, b)).lastrowid

    def do_entry(self, d):
        i = number(d, 'id', need=False)
        old = self.check_ver('entries', d) if i else None
        row = {'date': day(d, 'date', 'তারিখ', future=False), 'kind': one_of(d, 'kind', ('in', 'out', 'refund'), 'টাকা এলো না গেল'), 'amount': money(d, 'amount', 'টাকা'), 'fee': money(d, 'fee', 'ফি', need=False),
               'category': text(d, 'category', 'ধরন', 60, need=True), 'source': text(d, 'source', 'কোথা থেকে বা কাকে', 120), 'note': text(d, 'note', 'নোট', 500, lines=True)}
        new = self.take_file(d)
        row['file'] = new or (old['file'] if old and not d.get('file_off') else None)
        if old and old['bill'] and row['kind'] == 'out':
            raise Fault('এটা একটা বিলের টাকা। এটাকে খরচ করা যাবে না।')
        out = self.put('entries', d, row)
        if old and old['file'] and old['file'] != row['file']:
            self.q('DELETE FROM files WHERE id=?', old['file'])
        if old and old['bill']:
            self.sound(old['bill'])
        return {'id': out}

    def do_entry_delete(self, d):
        r = self.check_ver('entries', d)
        self.drop('entries', d)
        if r['file']:
            self.q('DELETE FROM files WHERE id=?', r['file'])
        if r['bill']:
            self.sound(r['bill'])

    def span(self, period):
        y = int(period[2:6]) if isinstance(period, str) and re.fullmatch(r'm:20\d\d-(0[1-9]|1[0-2])|[yf]:20\d\d', period, re.A) else 0
        if period == 'all':
            return '0', '9'
        if not y:
            raise Fault('সময়টা বেছে নিন।')
        return {'m': (period[2:] + '-01', period[2:] + '-31'), 'y': (f'{y}-01-01', f'{y}-12-31'), 'f': (f'{y}-04-01', f'{y + 1}-03-31')}[period[0]]

    def sums(self, period):
        a, b = self.span(period)
        r = {k: (n, f) for k, n, f in self.q('SELECT kind, sum(amount), sum(fee) FROM entries WHERE date BETWEEN ? AND ? GROUP BY kind', a, b)}
        get = lambda k: r.get(k, (0, 0))[0]
        fee = sum(f for _, f in r.values())
        return {'in': get('in'), 'refund': get('refund'), 'out': get('out'), 'fee': fee, 'profit': get('in') - get('refund') - get('out') - fee}

    def show_money(self, period, most):
        a, b = self.span(period)
        rows = self.q('SELECT e.*, b.no FROM entries e LEFT JOIN bills b ON b.id=e.bill WHERE e.date BETWEEN ? AND ? ORDER BY e.date DESC, e.id DESC LIMIT ?', a, b, most + 1)
        lo, hi = self.q('SELECT min(date), max(date) FROM entries')[0]
        now = today()
        lo, hi = min(lo or now, now), max(hi or now, now)
        months, y, m = [], int(hi[:4]), int(hi[5:7])
        while f'{y}-{m:02}' >= lo[:7]:
            months.append([f'm:{y}-{m:02}', f'{MONTHS[m - 1]} {y}'])
            y, m = (y, m - 1) if m > 1 else (y - 1, 12)
        fys = range(fy_of(hi), fy_of(lo) - 1, -1)
        return {'sums': {k: inr(v) for k, v in self.sums(period).items()}, 'loss': self.sums(period)['profit'] < 0,
                'cats': [{'kind': r[0], 'name': r[1], 'sum': inr(r[2])} for r in self.q('SELECT kind, category, sum(amount) s FROM entries WHERE date BETWEEN ? AND ? GROUP BY kind, category ORDER BY kind, s DESC LIMIT 40', a, b)],
                'rows': [{**{k: r[k] for k in ('id', 'ver', 'date', 'kind', 'category', 'source', 'note', 'file', 'bill', 'no')}, 'day': nice(r['date']), 'amount': plain(r['amount']), 'fee': plain(r['fee']) if r['fee'] else '',
                          'shown': inr(r['amount']), 'fee_shown': inr(r['fee'])} for r in rows[:most]], 'more': len(rows) > most,
                'known': [r[0] for r in self.q('SELECT category FROM entries GROUP BY category ORDER BY count(*) DESC LIMIT 30')],
                'periods': [['মাস', months], ['এপ্রিল থেকে মার্চ', [[f'f:{y}', f'{y}-{(y + 1) % 100:02}'] for y in fys]], ['জানুয়ারি থেকে ডিসেম্বর', [[f'y:{y}', str(y)] for y in range(int(hi[:4]), int(lo[:4]) - 1, -1)]], ['', [['all', 'শুরু থেকে সব']]]]}

    def export(self, period):
        a, b = self.span(period)
        out = io.StringIO(newline='')
        w = csv.writer(out, quoting=csv.QUOTE_ALL)
        w.writerow(['তারিখ', 'এলো/গেল/ফেরত', 'টাকা', 'ফি', 'ধরন', 'কোথা থেকে বা কাকে', 'নোট', 'বিল'])
        word = {'in': 'এলো', 'out': 'গেল', 'refund': 'ফেরত'}
        for r in self.q('SELECT e.*, b.no FROM entries e LEFT JOIN bills b ON b.id=e.bill WHERE e.date BETWEEN ? AND ? ORDER BY e.date, e.id', a, b):
            w.writerow([r['date'], word[r['kind']], plain(r['amount']), plain(r['fee']), *(safe_cell(r[k] or '') for k in ('category', 'source', 'note', 'no'))])
        return ('\ufeff' + out.getvalue()).encode()

    # ---- the checkout's file

    def sales_file(self, d, write=False):
        """Reads the file and says what is new; with write it is also put into the book."""
        try:
            raw = base64.b64decode(d.get('data') or '', validate=True)
        except (ValueError, TypeError):
            raise Fault('ফাইলটা পড়া গেল না।') from None
        head, rows = read_csv(raw)
        cols = d.get('cols') if isinstance(d.get('cols'), dict) else guess(head)
        cols = {k: cols.get(k) if cols.get(k) in head else '' for k in GUESS}
        at = {k: head.index(v) for k, v in cols.items() if v}
        cur = d.get('currency') or next((c for c, s in CURRENCIES.items() if c != 'INR' and cols['amount'] and (s in cols['amount'] or c in cols['amount'])), '')
        if not cur:
            found = {r[at['currency']].strip().upper() for r in rows if 'currency' in at and len(r) == len(head)} & set(CURRENCIES)
            cur = found.pop() if len(found) == 1 else 'INR'
        out = {'head': head, 'cols': cols, 'currency': cur, 'order': d.get('order') or 'dmy', 'ready': False, 'why': ''}
        if cur not in CURRENCIES or out['order'] not in ('dmy', 'mdy'):
            raise Fault('টাকার ধরন বা তারিখের ধরন বেছে নিন।')
        slash = [m for r in rows if 'date' in at and len(r) == len(head) and (m := re.match(r'\s*(\d{1,2})[/.-](\d{1,2})[/.-]\d{4}', r[at['date']]))]
        if slash and not d.get('order'):
            if any(int(m[2]) > 12 for m in slash):
                out['order'] = 'mdy'
        out['unsure'] = bool(slash) and all(int(m[1]) <= 12 and int(m[2]) <= 12 for m in slash)
        missing = [n for k, n in (('id', 'বিক্রির নম্বর'), ('date', 'তারিখ'), ('amount', 'দাম')) if k not in at]
        source = d.get('source')
        rate = 10000
        if missing:
            out['why'] = 'কোন ঘরে কী আছে বেছে দিন: ' + ', '.join(missing)
        elif source not in SOURCES:
            out['why'] = 'কোন দোকানের ফাইল, বেছে নিন।'
        elif cur != 'INR' and not d.get('rate'):
            out['why'] = f'1 {cur} = কত টাকা, লিখুন।'
        if out['why']:
            return self.stop(out, write)
        if cur != 'INR':
            rate = whole(d['rate'], 4, 'বিনিময় হার')
            if not 0 < rate <= 10 ** 7:
                raise Fault('বিনিময় হার ঠিক নয়।')
        sha = hashlib.sha256(raw).hexdigest()
        was = self.q('SELECT * FROM seen WHERE sha=?', sha)
        if was and (was[0]['source'], was[0]['idcol']) != (source, cols['id']):
            raise Fault(f'এই ফাইলটা আগে "{was[0]["source"]}" নামে, "{was[0]["idcol"]}" ঘর ধরে তোলা হয়েছে। দুবার গোনা আটকাতে এবার অন্যভাবে তোলা হলো না।')

        bad, sale, back, lines = [], {}, {}, {}
        for n, r in enumerate(rows, 2):
            try:
                if len(r) != len(head):
                    raise Fault('ঘরের সংখ্যা মেলে না')
                get = lambda k: r[at[k]].strip() if k in at else ''
                ext = text({'x': get('id')}, 'x', 'বিক্রির নম্বর', 100, need=True)
                if get('currency') and get('currency').upper() != cur:
                    raise Fault(f'অন্য দেশের টাকা ({get("currency")[:10]})')
                if 'status' in at and get('status').lower().replace('_', ' ') not in PAID:
                    raise Fault(f'টাকা আসেনি বা অবস্থা অজানা ({get("status")[:30]})')
                if get('disputed').lower() in YES:
                    raise Fault('ক্রেতা আপত্তি তুলেছেন (dispute)। দোকানের পাতায় দেখে হাতে লিখুন')
                minor = file_money(get('amount'), cur)
                if not minor:
                    raise Fault('দাম শূন্য')
                if tuple(r) in lines:
                    continue  # the very same line again
                if minor < 0:
                    lines[tuple(r)] = n
                    back[ext] = back.get(ext, 0) - minor
                    continue
                if ext in sale:
                    sale[ext] = None
                    raise Fault('একই নম্বরে দুটো আলাদা লাইন')
                try:
                    when = file_date(get('date'), out['order'])
                    day({'d': when}, 'd', 'তারিখ', future=False)
                except (ValueError, Fault):
                    raise Fault(f'তারিখ বোঝা গেল না ({get("date")[:30]})') from None
                part = file_money(get('refund'), cur) if get('refund') else 0
                whole_back = get('refunded').lower() in YES or get('status').lower() == 'refunded' and not part
                given = minor if whole_back else abs(part)
                if given > minor:
                    raise Fault('ফেরত দামের চেয়ে বেশি')
                lines[tuple(r)] = n
                fee = abs(file_money(get('fee'), cur)) if get('fee') else 0
                if max(minor, fee) * rate // 10000 > TOP:
                    raise Fault('অঙ্কটা বেশি বড়')
                sale[ext] = {'line': n, 'date': when, 'minor': minor, 'paise': (minor * rate + 5000) // 10000, 'fee': (fee * rate + 5000) // 10000, 'item': text({'x': get('item')[:200]}, 'x', 'প্রোডাক্ট', 200), 'back': given}
                if not sale[ext]['paise']:
                    del sale[ext]
                    raise Fault('অঙ্কটা এক পয়সার কম')
            except Fault as e:
                bad.append([n, str(e).rstrip('।')])
        for ext, sum_ in back.items():
            s = sale.get(ext)
            if not s or s['back'] + sum_ > s['minor']:
                bad.append([0, f'{ext[:40]}: ফেরত আছে, কিন্তু মূল বিক্রিটা ফাইলে নেই বা অঙ্ক মেলে না। "ফেরত" হাতে লিখুন'])
            else:
                s['back'] += sum_
        good = {k: s for k, s in sale.items() if s}
        twice = [k for k, s in sale.items() if s is None]
        if twice:
            bad.append([0, f'{len(twice)}টা নম্বর একাধিক লাইনে আছে, তাই একটাও তোলা হয়নি। অন্য ঘরটা "বিক্রির নম্বর" কি না দেখুন'])

        fresh = refunds = known = gone = 0
        total = returned = 0
        sample = []
        for ext, s in good.items():
            old = self.q('SELECT * FROM sales WHERE source=? AND ext=?', source, ext) or self.q('SELECT * FROM sales WHERE ext=? AND minor=? AND date=?', ext, s['minor'], s['date'])
            if old:
                o = old[0]
                known += 1
                if o['entry'] is None:
                    gone += 1  # the owner deleted it from the book: it stays deleted
                    continue
                if s['back'] and s['minor'] != o['minor']:
                    bad.append([s['line'], 'আগে তোলা দামের সঙ্গে মেলে না, ফেরত হাতে লিখুন'])
                    continue
            else:
                o = {'id': None, 'minor': s['minor'], 'paise': s['paise'], 'refunded': 0}
                fresh += 1
                total += s['paise']
            # refunds are worked out from the rupees that were booked, whatever today's rate is
            due = o['paise'] * s['back'] // o['minor'] - o['paise'] * o['refunded'] // o['minor']
            if len(sample) < 5 and (not old or due > 0):
                sample.append({'date': nice(s['date']), 'item': s['item'], 'amount': inr(s['paise']), 'fee': inr(s['fee']), 'back': inr(due) if due > 0 else ''})
            if due > 0:
                refunds += 1
                returned += due
            if not write:
                continue
            sid = o['id']
            if not old:
                e = self.put('entries', {}, {'date': s['date'], 'kind': 'in', 'amount': s['paise'], 'fee': s['fee'], 'category': 'বিক্রি', 'source': source, 'note': s['item'], 'file': None, 'bill': None})
                sid = self.db.execute('INSERT INTO sales(source,ext,date,minor,paise,entry) VALUES(?,?,?,?,?,?)', (source, ext, s['date'], s['minor'], s['paise'], e)).lastrowid
            if due > 0:  # the file does not say when the money went back, so a later refund gets the day it was noticed
                self.put('entries', {}, {'date': today() if old else s['date'], 'kind': 'refund', 'amount': due, 'fee': 0, 'category': 'বিক্রি ফেরত', 'source': source, 'note': s['item'], 'file': None, 'bill': None})
                self.q('UPDATE sales SET refunded=? WHERE id=?', s['back'], sid)
        if write and not was:
            self.q('INSERT INTO seen VALUES(?,?,?)', sha, source, cols['id'])
        out.update(ready=bool(fresh or refunds), new=fresh, known=known, gone=gone, refunds=refunds, total=inr(total), returned=inr(returned), bad=bad[:50], bad_count=len(bad), sample=sample)
        if not out['ready']:
            out['why'] = 'নতুন কিছু নেই। সব আগেই খাতায় আছে।' if known and not bad else 'তোলার মতো নতুন কিছু পাওয়া গেল না।'
        return out

    @staticmethod
    def stop(out, write):
        if write:
            raise Fault(out['why'])
        return out

    def do_sales_file(self, d):
        out = self.sales_file(d, write=True)
        return {k: out[k] for k in ('new', 'refunds', 'known', 'bad_count', 'total', 'why')}

    # ---- bills and quotations

    def paid(self, i):
        return self.q("SELECT coalesce(sum(CASE kind WHEN 'in' THEN amount ELSE -amount END),0) FROM entries WHERE bill=?", i)[0][0]

    def sound(self, i):
        b, p = self.one('bills', i), self.paid(i)
        if p < 0:
            raise Fault('এতে এই বিলে যত টাকা এসেছে তার চেয়ে বেশি ফেরত হয়ে যাবে।')
        if p > b['total']:
            raise Fault(f'বিলের বাকির চেয়ে বেশি। বিল {inr(b["total"])}।')
        if p and b['state'] == 'cancelled':
            raise Fault('বিলটা বাতিল। এতে টাকা লেখা যাবে না।')

    def do_bill(self, d):
        i = number(d, 'id', need=False)
        old = self.check_ver('bills', d) if i else None
        kind = old['kind'] if old else one_of(d, 'kind', ('invoice', 'quote'), 'বিল না কোটেশন')
        when = day(d, 'date', 'তারিখ')
        if when > later(today(), 31):
            raise Fault('তারিখ এক মাসের বেশি পরে হতে পারে না।')
        due = day(d, 'due', 'শেষ তারিখ')
        if due < when:
            raise Fault('শেষ তারিখ বিলের তারিখের আগে হতে পারে না।')
        raw = d.get('lines')
        if not isinstance(raw, list) or not 0 < len(raw) <= 30 or not all(isinstance(x, dict) for x in raw):
            raise Fault('কাজের লাইন 1 থেকে 30টা হতে হবে।')
        lines = []
        for x in raw:
            q, p = whole(x.get('qty'), 3, 'কতটা'), money(x, 'price', 'দর', need=False)
            if not 0 < q <= 10 ** 9 or q * p // 1000 > TOP:
                raise Fault('লাইনের পরিমাণ বা টাকা ঠিক নয়।')
            lines.append((text(x, 'what', 'কাজের নাম', 200, need=True), q, p, (q * p + 500) // 1000))
        s = self.settings()
        if old:
            if old['state'] != 'open' or self.q('SELECT 1 FROM entries WHERE bill=?', i) or self.q('SELECT 1 FROM bills WHERE quote=?', i):
                raise Fault('এই বিলে টাকা লেখা হয়ে গেছে, বা এটা বাতিল, বা এটা থেকে বিল হয়েছে। তাই আর বদলানো যায় না।')
            if fy_of(when) != old['fy']:
                raise Fault('বিলের নম্বরটা ওই বছরের। তারিখ অন্য বছরে নিতে হলে এটা বাতিল করে নতুন বিল বানান।')
            rate, taxno, seller = old['rate'], old['taxno'], old['seller']
        else:
            if not s['name']:
                raise Fault('আগে "সেটিং"-এ নিজের বা দোকানের নাম লিখুন। বিলে সেটাই থাকবে।')
            rate, taxno = (whole(s['rate'], 2), s['taxno']) if s['taxno'] else (0, '')
            seller = json.dumps({k: s[k] for k in ('name', 'address', 'contact', 'pay')}, ensure_ascii=False)
        sub = sum(x[3] for x in lines)
        tax = (sub * rate + 5000) // 10000
        advance = money(d, 'advance', 'অগ্রিম', need=False)
        if not 0 < sub + tax <= TOP:
            raise Fault('মোট টাকা শূন্যের বেশি হতে হবে।')
        if advance > sub + tax:
            raise Fault('অগ্রিম মোট টাকার চেয়ে বেশি।')
        row = {'kind': kind, 'person': self.who(d), 'lang': one_of(d, 'lang', ('bn', 'hi', 'en'), 'ভাষা'), 'date': when, 'due': due, 'sub': sub, 'tax': tax, 'total': sub + tax, 'advance': advance,
               'rate': rate, 'taxno': taxno, 'seller': seller, 'note': text(d, 'note', 'নোট', 500, lines=True), 'state': 'open', 'fy': fy_of(when)}
        if not old:
            row['no'] = self.next_no(kind, row['fy'], s)
        order = None if old else number(d, 'order', need=False)
        b = self.put('bills', d, row)
        if old:
            self.q('DELETE FROM lines WHERE bill=?', b)
        for x in lines:
            self.q('INSERT INTO lines(bill,what,qty,price,amount) VALUES(?,?,?,?,?)', b, *x)
        if order:
            self.one('orders', order)
            self.q('UPDATE orders SET bill=?, ver=ver+1 WHERE id=?', b, order)
        return {'id': b}

    def next_no(self, kind, fy, s):
        """Each year from April has its own numbers; a number is never used again, not even after a cancelled bill."""
        self.q('INSERT INTO series VALUES(?,?,1) ON CONFLICT(kind,fy) DO UPDATE SET last=last+1', kind, fy)
        n = self.q('SELECT last FROM series WHERE kind=? AND fy=?', kind, fy)[0][0]
        return f'{s["prefix"] if kind == "invoice" else "QT"}-{fy_name(fy)}-{n:03}'

    def do_bill_from_quote(self, d):
        q = self.check_ver('bills', d)
        if q['kind'] != 'quote' or q['state'] != 'open' or self.q('SELECT 1 FROM bills WHERE quote=?', q['id']):
            raise Fault('এই কোটেশন থেকে বিল আগেই হয়েছে, বা এটা বাতিল।')
        now = today()
        row = {k: q[k] for k in ('person', 'lang', 'sub', 'tax', 'total', 'advance', 'rate', 'taxno', 'seller', 'note')}
        row.update(kind='invoice', date=now, due=later(now, 7), fy=fy_of(now), state='open', quote=q['id'])
        row['no'] = self.next_no('invoice', row['fy'], self.settings())
        b = self.put('bills', {}, row)
        self.q('INSERT INTO lines(bill,what,qty,price,amount) SELECT ?,what,qty,price,amount FROM lines WHERE bill=? ORDER BY id', b, q['id'])
        self.q('UPDATE orders SET bill=?, ver=ver+1 WHERE bill=?', b, q['id'])
        self.q('UPDATE bills SET ver=ver+1 WHERE id=?', q['id'])
        return {'id': b}

    def do_bill_cancel(self, d):
        b = self.check_ver('bills', d)
        if self.paid(b['id']):
            raise Fault('এই বিলে টাকা এসেছে। আগে সেই টাকা "ফেরত" লিখুন, তারপর বাতিল করুন।')
        self.q("UPDATE bills SET state='cancelled', ver=ver+1 WHERE id=?", b['id'])

    def do_pay(self, d):
        b = self.check_ver('bills', d)
        if b['kind'] != 'invoice':
            raise Fault('কোটেশনে টাকা লেখা যায় না। আগে এটা থেকে বিল বানান।')
        kind = one_of(d, 'kind', ('in', 'refund'), 'টাকা এলো না ফেরত')
        self.put('entries', {}, {'date': day(d, 'date', 'তারিখ', future=False), 'kind': kind, 'amount': money(d, 'amount', 'টাকা'), 'fee': money(d, 'fee', 'ফি', need=False),
                                 'category': 'সার্ভিস' if kind == 'in' else 'সার্ভিস ফেরত', 'source': b['no'], 'note': text(d, 'note', 'নোট', 500, lines=True), 'file': None, 'bill': b['id']})
        self.sound(b['id'])
        self.q('UPDATE bills SET ver=ver+1 WHERE id=?', b['id'])

    def bill_out(self, b):
        paid = self.paid(b['id'])
        left = b['total'] - paid
        next_ = self.q('SELECT id, no FROM bills WHERE quote=?', b['id'])
        state = 'cancelled' if b['state'] == 'cancelled' else ('accepted' if next_ else 'quote') if b['kind'] == 'quote' else 'paid' if not left else 'late' if b['due'] < today() else 'part' if paid else 'unpaid'
        return {**{k: b[k] for k in ('id', 'ver', 'kind', 'no', 'person', 'lang', 'date', 'due', 'note')}, 'name': b['name'] or '(নাম মুছে দেওয়া হয়েছে)', 'day': nice(b['date']), 'due_day': nice(b['due']),
                'total': inr(b['total']), 'paid': inr(paid) if paid else '', 'left': inr(left), 'left_plain': plain(left), 'paid_plain': plain(paid), 'advance': plain(b['advance']) if b['advance'] else '', 'state': state, 'next': next_[0]['no'] if next_ else '',
                'free': state in ('quote', 'unpaid', 'late') and not self.q('SELECT 1 FROM entries WHERE bill=?', b['id']),
                'lines': [{'what': x['what'], 'qty': quantity(x['qty']), 'price': plain(x['price'])} for x in self.q('SELECT * FROM lines WHERE bill=? ORDER BY id', b['id'])]}

    BILLS = 'SELECT b.*, p.name FROM bills b LEFT JOIN people p ON p.id=b.person '

    def unpaid(self):
        return [o for b in self.q(self.BILLS + "WHERE b.kind='invoice' AND b.state='open' AND b.total > (SELECT coalesce(sum(CASE kind WHEN 'in' THEN amount ELSE -amount END),0) FROM entries WHERE bill=b.id) ORDER BY b.due, b.id") for o in [self.bill_out(b)]]

    def show_bills(self, which, most):
        if which == 'unpaid':
            rows = self.unpaid()
        else:
            rows = [self.bill_out(b) for b in self.q(self.BILLS + 'WHERE b.kind=? ORDER BY b.date DESC, b.id DESC LIMIT ?', 'quote' if which == 'quote' else 'invoice', most + 1)]
        return {'rows': rows[:most], 'more': len(rows) > most, 'people': self.people(), 'ready': bool(self.settings()['name'])}

    def people(self):
        return [dict(r) for r in self.q('SELECT * FROM people ORDER BY name, id')]

    def show_people(self):
        n = {r[0]: r[1] for r in self.q('SELECT person, count(*) FROM bills GROUP BY person')}
        m = {r[0]: r[1] for r in self.q(f'SELECT person, count(*) FROM orders WHERE stage IN ({",".join("?" * len(OPEN_STAGES))}) GROUP BY person', *OPEN_STAGES)}
        return {'rows': [{**p, 'bills': n.get(p['id'], 0), 'orders': m.get(p['id'], 0)} for p in self.people()]}

    # ---- orders

    def do_order(self, d):
        row = {'what': text(d, 'what', 'কী কাজ', 200, need=True), 'person': self.who(d), 'price': money(d, 'price', 'দাম', need=False), 'due': day(d, 'due', 'কবে দিতে হবে', need=False),
               'stage': one_of(d, 'stage', STAGES, 'কোন ধাপে আছে'), 'files': text(d, 'files', 'ফাইল', 1000, lines=True), 'next': text(d, 'next', 'এরপর কী', 200)}
        if row['stage'] in ('agreed', 'working', 'review') and not row['due']:
            raise Fault('ক্রেতা রাজি হলে কবে দিতে হবে, সেই তারিখটা লিখুন। নইলে মনে করানো যাবে না।')
        return {'id': self.put('orders', d, row)}

    def do_order_step(self, d):
        o = self.check_ver('orders', d)
        names = list(OPEN_STAGES) + ['delivered']
        if o['stage'] not in OPEN_STAGES:
            raise Fault('এই অর্ডার শেষ হয়ে গেছে।')
        to = names[names.index(o['stage']) + 1]
        if to == 'agreed' and not o['due']:
            raise Fault('আগে "বদলান" চেপে কবে দিতে হবে, সেই তারিখটা লিখুন।')
        self.q("UPDATE orders SET stage=?, next='', ver=ver+1 WHERE id=?", to, o['id'])

    def do_order_delete(self, d):
        self.drop('orders', d)

    def show_orders(self, which, most):
        mark = ','.join('?' * len(OPEN_STAGES))
        ended, sort = ('NOT', 'o.id DESC') if which == 'done' else ('', "o.due='', o.due, o.id")
        rows = self.q(f'SELECT o.*, p.name, b.no FROM orders o LEFT JOIN people p ON p.id=o.person LEFT JOIN bills b ON b.id=o.bill WHERE o.stage {ended} IN ({mark}) ORDER BY {sort} LIMIT ?', *OPEN_STAGES, most + 1)
        return {'rows': [{**{k: o[k] for k in ('id', 'ver', 'what', 'person', 'due', 'stage', 'files', 'bill', 'no')}, 'next': o['next'], 'hint': o['next'] or NEXT.get(o['stage'], ''), 'name': o['name'] or '(নাম মুছে দেওয়া হয়েছে)', 'price': plain(o['price']) if o['price'] else '', 'shown': inr(o['price']) if o['price'] else '',
                          'stage_name': STAGES[o['stage']], 'due_day': nice(o['due']), 'warn': self.warn(o['due']) if o['stage'] in OPEN_STAGES else ''} for o in rows[:most]], 'more': len(rows) > most, 'people': self.people(), 'stages': STAGES}

    @staticmethod
    def warn(due):
        if not due:
            return ''
        n = (date.fromisoformat(due) - date.today()).days
        return '' if n > 2 else f'{-n} দিন দেরি হয়ে গেছে' if n < 0 else ('আজই দিতে হবে', 'কাল দিতে হবে', 'আর 2 দিন বাকি')[n]

    # ---- notes and today

    def do_note(self, d):
        return {'id': self.put('notes', d, {'date': day(d, 'date', 'তারিখ'), 'what': text(d, 'what', 'কাজ', 300, need=True)})}

    def do_note_done(self, d):
        r = self.check_ver('notes', d)
        self.put('notes', d, {'done': 1 - r['done']})

    def do_note_delete(self, d):
        self.drop('notes', d)

    def show_today(self):
        now, rows = today(), []
        for o in self.show_orders('open', 10000)['rows']:
            if o['warn'] or o['stage'] == 'enquiry':
                rows.append({'kind': 'order', 'id': o['id'], 'what': f'{o["what"]}, {o["name"]}', 'why': o['warn'] or 'দাম জানতে চেয়েছেন, উত্তর দিন', 'hint': o['hint'], 'late': bool(o['due']) and o['due'] < now, 'date': o['due'] or now})
        waiting = self.unpaid()
        for b in waiting:
            if b['due'] <= now:
                rows.append({'kind': 'bill', 'id': b['id'], 'what': f'{b["name"]}-এর কাছে {b["left"]} বাকি', 'why': f'{b["no"]}, শেষ তারিখ {b["due_day"]}', 'hint': 'টাকা চান, এসে থাকলে লিখে রাখুন', 'late': b['due'] < now, 'date': b['due']})
        for n in self.q('SELECT * FROM notes WHERE done=0 AND date<=?', now):
            rows.append({'kind': 'note', 'id': n['id'], 'ver': n['ver'], 'what': n['what'], 'why': nice(n['date']), 'hint': '', 'late': n['date'] < now, 'date': n['date']})
        rows.sort(key=lambda r: (r['date'], r['kind'], r['id']))
        last, used = self.settings()['backup'], self.q('SELECT 1 FROM entries UNION ALL SELECT 1 FROM bills UNION ALL SELECT 1 FROM orders LIMIT 1')
        if used and (not last or last <= later(now, -7)):
            rows.append({'kind': 'backup', 'id': 0, 'what': 'ব্যাকআপ নিন', 'why': f'শেষবার {nice(last)}' if last else 'এখনও একবারও নেওয়া হয়নি', 'hint': '', 'late': False, 'date': now})
        m = self.sums('m:' + now[:7])
        return {'day': nice(now), 'date': now, 'rows': rows, 'notes': [{**dict(n), 'day': nice(n['date'])} for n in self.q('SELECT * FROM notes WHERE done=0 AND date>? ORDER BY date, id LIMIT 50', now)],
                'later': sum(b['due'] > now for b in waiting), 'month': MONTHS[int(now[5:7]) - 1], 'in': inr(m['in']), 'out': inr(m['out'] + m['refund'] + m['fee']), 'profit': inr(m['profit'])}

    # ---- backup

    def backup(self):
        with self.lock:
            return self.db.serialize()

    def restore(self, path):
        """Puts the book in this file in the place of the present one, which is kept as before-restore.db."""
        try:
            new = self.connect(path)
            try:
                v = new.execute('PRAGMA user_version').fetchone()[0]
                fault = 'newer' if v > VERSION else self.examine(new)
            finally:
                new.close()
        except (sqlite3.DatabaseError, ValueError):
            fault = 'damaged'
        if fault:
            raise Fault('ব্যাকআপটা এই টুলের নয়, বা নষ্ট। এখনকার খাতা যেমন ছিল তেমনই আছে।')
        with self.lock:
            keep = DATA / 'before-restore.db.tmp'
            keep.unlink(missing_ok=True)
            copy = sqlite3.connect(keep)
            self.db.backup(copy)
            copy.close()
            settle(keep)
            os.replace(keep, DATA / 'before-restore.db')
            settle(path)
            self.db.close()
            try:
                os.replace(path, self.path)
                settle(DATA)
            finally:
                self.db = self.connect(self.path)
            self.warning = ''


def settle(p):
    """Waits until the disk has it."""
    if p.is_dir() and os.name == 'nt':
        return
    fd = os.open(p, os.O_RDONLY if p.is_dir() else os.O_RDWR)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
