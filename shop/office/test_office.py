#!/usr/bin/env python3
"""python3 shop/office/test_office.py    the rules and the door, attacks included. Works in a temporary folder; the real book is never touched."""
import base64, csv, http.client, io, json, os, random, shutil, signal, sqlite3, subprocess, sys, tempfile, threading, time, unittest, uuid
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import office, store
from store import Changed, Fault

PNG = base64.b64encode(b'\x89PNG\r\n\x1a\n' + b'x' * 50).decode()
EVIL = '<img src=x onerror=harm=1><script>harm=1</script>"\'&'
NOW = date.today()
day = lambda n=0: (NOW + timedelta(n)).isoformat()


class Base(unittest.TestCase):
    def setUp(self):
        self.old, self.dir = store.DATA, Path(tempfile.mkdtemp())
        store.DATA = self.dir / 'office'
        store.DATA.mkdir(mode=0o700)
        self.b = store.Book()

    def tearDown(self):
        self.b.db.close()
        store.DATA = self.old
        shutil.rmtree(self.dir)

    def do(self, name, /, **d):
        return self.b.do(name, {'rid': str(uuid.uuid4()), **d})

    def no(self, error, name, part='', /, **d):
        state = lambda: [tuple(r) for t in ('entries', 'bills', 'lines', 'orders', 'people', 'series', 'sales', 'files') for r in self.b.q(f'SELECT * FROM {t}')]
        before = state()
        with self.assertRaises(error) as e:
            self.do(name, **d)
        self.assertIn(part, str(e.exception))
        self.assertEqual(before, state())

    def entry(self, **d):
        return self.do('entry', **{'kind': 'in', 'amount': '100', 'date': day(), 'category': 'x', **d})['id']

    def set(self, **d):
        self.do('settings', was=self.b.settings_mark(), **{'name': 'আমার দোকান', **d})

    def bill(self, **d):
        i = self.do('bill', **{'kind': 'invoice', 'new_name': 'Ravi', 'lang': 'en', 'date': day(), 'due': day(7), 'lines': [{'what': 'Subtitles', 'qty': '12.5', 'price': '80'}], **d})['id']
        return self.b.one('bills', i)

    def sums(self, period='all'):
        return self.b.sums(period)


class Money(Base):
    def test_amounts_are_exact(self):
        for s, n in {'0.1': 10, '1,23,456.50': 12345650, '123,456': 12345600, '₹ 99': 9900, '১২৩.৪৫': 12345, '१०': 1000, '5.10': 510, 'Rs. 7': 700, '5.000': 500}.items():
            self.assertEqual(store.whole(s, 2), n, s)
        for s in ('', ' ', '-5', '1e5', '5.001', '12,50', '1,2,3', '५,', 'abc', '.5', 'NaN', 'inf', '0x10', '1 2', '9' * 50, None, 5, 5.5, [], '5\n6', '²'):
            with self.assertRaises(Fault, msg=repr(s)):
                store.whole(s, 2)
        for p, s in {0: '₹0.00', 5: '₹0.05', 99999: '₹999.99', 100000: '₹1,000.00', 12345678900: '₹12,34,56,789.00', -10000000: '-₹1,00,000.00'}.items():
            self.assertEqual(store.inr(p), s)
        rnd = random.Random(1)
        for _ in range(500):
            p = rnd.randrange(store.TOP)
            self.assertEqual(store.whole(store.inr(p), 2), p)

    def test_totals(self):
        for _ in range(10):
            self.entry(amount='0.10')
        self.entry(amount='1000', fee='23.60')
        self.entry(kind='out', amount='200.05')
        self.entry(kind='refund', amount='50')
        self.assertEqual(self.sums(), {'in': 100100, 'refund': 5000, 'out': 20005, 'fee': 2360, 'profit': 72735})
        for _ in range(3):
            self.entry(amount='99,99,99,999.99')
        self.assertEqual(self.sums()['in'], 100100 + 3 * 99999999999)

    def test_year_change(self):
        for d, a in {'2025-12-31': '1', '2026-01-01': '2', '2026-03-31': '4', '2026-04-01': '8', '2026-12-31': '16'}.items():
            self.entry(date=d, amount=a)
        got = {p: self.sums(p)['in'] // 100 for p in ('m:2025-12', 'm:2026-01', 'y:2025', 'y:2026', 'f:2025', 'f:2026', 'all')}
        self.assertEqual(got, {'m:2025-12': 1, 'm:2026-01': 2, 'y:2025': 1, 'y:2026': 30, 'f:2025': 7, 'f:2026': 24, 'all': 31})
        shown = self.b.show_money('y:2026', 100)
        months = [m[0] for m in shown['periods'][0][1]]
        self.assertIn('m:2026-01', months)
        self.assertIn('m:2025-12', months)
        self.assertEqual(len(months), len(set(months)))
        for p in ('m:2026-13', "y:2026' OR 1=1", '', None, 'm:২০২৬-০১', 'all '):
            with self.assertRaises(Fault):
                self.b.sums(p)

    def test_wrong_input(self):
        for bad in ({'amount': '0'}, {'amount': '10000000000'}, {'amount': {'a': 1}}, {'date': '2026-02-30'}, {'date': day(1)}, {'date': '1999-01-01'}, {'date': 5}, {'kind': 'steal'}, {'kind': []}, {'category': ''}, {'category': 'x' * 61}, {'note': 'x' * 501},
                    {'note': 5}, {'fee': '-1'}, {'file': '!!'}, {'file': base64.b64encode(b'MZ not a picture').decode()}, {'file': base64.b64encode(b'<svg onload=harm()>').decode()}, {'file': base64.b64encode(b'%PDF-' + b'x' * store.FILE_MAX).decode()}, {'id': 99, 'ver': 1}, {'id': -1}, {'id': True}):
            with self.assertRaises(Fault, msg=str(bad)[:80]):
                self.entry(**bad)
        self.assertFalse(self.b.q('SELECT 1 FROM entries'))
        self.assertFalse(self.b.q('SELECT 1 FROM files'))
        i = self.entry(source='a\x00b\ud800\u202ec', note='ক্‌ষ\nদুই')
        r = self.b.one('entries', i)
        self.assertEqual((r['source'], r['note']), ('abc', 'ক্‌ষ\nদুই'))
        for name in ('__init__', 'entry__', '../x', 'nothing', ''):
            with self.assertRaises(Fault):
                self.do(name)

    def test_two_tabs(self):
        i = self.entry(amount='5')
        self.do('entry', id=i, ver=1, kind='in', amount='6', date=day(), category='x')
        self.no(Changed, 'entry', id=i, ver=1, kind='in', amount='7', date=day(), category='x')
        self.no(Changed, 'entry_delete', id=i, ver=1)
        self.do('entry_delete', id=i, ver=2)
        self.assertNotEqual(self.entry(), i)  # an old tab can never meet a new line under the old number
        self.no(Changed, 'entry', id=i, ver=1, kind='in', amount='7', date=day(), category='x')
        mark = self.b.settings_mark()
        self.do('settings', was=mark, name='A')
        self.no(Changed, 'settings', was=mark, name='B')

    def test_same_press_twice(self):
        d = {'rid': str(uuid.uuid4()), 'kind': 'in', 'amount': '5', 'date': day(), 'category': 'x'}
        out = []
        ts = [threading.Thread(target=lambda: out.append(self.b.do('entry', dict(d)))) for _ in range(12)]
        [t.start() for t in ts], [t.join() for t in ts]
        self.assertEqual((len(out), len({str(x) for x in out}), self.sums()['in']), (12, 1, 500))

    def test_bill_file(self):
        i = self.entry(file=PNG)
        f = self.b.one('entries', i)['file']
        self.assertEqual(self.b.one('files', f)['kind'], 'image/png')
        self.do('entry', id=i, ver=1, kind='in', amount='6', date=day(), category='x')
        self.assertEqual(self.b.one('entries', i)['file'], f)  # kept when only the amount changes
        self.do('entry', id=i, ver=2, kind='in', amount='6', date=day(), category='x', file=PNG)
        self.assertEqual(len(self.b.q('SELECT 1 FROM files')), 1)
        self.do('entry_delete', id=i, ver=3)
        self.assertFalse(self.b.q('SELECT 1 FROM files'))

    def test_export(self):
        for s in ('=1+1', '+1', '-1', '@x', '  =cmd', '\t=x', '＝1+1', '|x', '"=1"\n=2', 'ঠিক আছে'):
            self.entry(source=s, note=s, category=s)
        rows = list(csv.reader(io.StringIO(self.b.export('all').decode('utf-8-sig'), newline='')))
        self.assertEqual(len(rows), 11)
        for r in rows[1:]:
            self.assertEqual(len(r), 8)
            for c in r:
                self.assertNotIn(c.lstrip()[:1], tuple('=+-@|＝'), c)
        self.assertEqual(rows[-1][2:6], ['100.00', '0.00', 'ঠিক আছে', 'ঠিক আছে'])


class Sales(Base):
    HEAD = 'Purchase ID,Item Name,Buyer Name,Purchase Email,Purchase Date,Sale Price ($),Fees ($),Fully Refunded?,Partial Refund ($)'

    def file(self, *rows, head=None, **d):
        return {'data': base64.b64encode('\n'.join([head or self.HEAD, *rows]).encode()).decode(), 'source': 'Gumroad', 'rate': '85.5', **d}

    def take(self, *rows, **d):
        return self.do('sales_file', **self.file(*rows, **d))

    A = 'a1,Book,Secret Person,secret@x.test,2026-12-31,5.00,1.15,false,0'
    B = 'b2,Book,Secret Person,secret@x.test,2026-01-01,10.01,2.00,false,0'

    def test_same_file_twice(self):
        look = self.b.sales_file(self.file(self.A, self.B))
        self.assertEqual((look['new'], look['currency'], look['ready'], look['total']), (2, 'USD', True, '₹1,283.36'))
        self.assertFalse(self.b.q('SELECT 1 FROM entries'))  # looking changes nothing
        self.take(self.A, self.B)
        want = {'in': 42750 + 85586, 'refund': 0, 'out': 0, 'fee': 9833 + 17100}
        self.assertEqual({k: v for k, v in self.sums().items() if k != 'profit'}, want)
        for again in ({}, {'rate': '90'}):
            self.assertEqual(self.take(self.A, self.B, **again)['new'], 0)
        self.assertEqual(self.take(self.A, self.B, 'c3,Book,,,2026-12-31,5,0,false,')['new'], 1)
        with self.assertRaises(Fault):  # the same file under other names
            self.take(self.A, self.B, cols={'id': 'Purchase Email', 'date': 'Purchase Date', 'amount': 'Sale Price ($)'})
        with self.assertRaises(Fault):
            self.take(self.A, self.B, source='Razorpay')
        self.assertEqual(self.take(self.A, source='Razorpay')['new'], 0)  # another file, same sale, wrong shop chosen
        self.assertNotIn(b'secret', self.b.db.serialize().lower())  # buyers' data is never taken in

    def test_two_tabs_same_file(self):
        out, f = [], self.file(self.A, self.B)
        ts = [threading.Thread(target=lambda: out.append(self.do('sales_file', **f)['new'])) for _ in range(6)]
        [t.start() for t in ts], [t.join() for t in ts]
        self.assertEqual((sorted(out), len(self.b.q('SELECT 1 FROM entries'))), ([0] * 5 + [2], 2))

    def test_refunds(self):
        self.take(self.A, self.B)
        part, full = self.B.replace('false,0', 'false,3.33'), self.B.replace('false,0', 'true,0')
        self.assertEqual(self.take(self.A, part, rate='200')['refunds'], 1)  # the day's rate does not change what was booked
        self.assertEqual(self.sums()['refund'], 85586 * 333 // 1001)
        self.assertEqual(self.take(part)['refunds'], 0)
        self.assertEqual(self.take(self.A, full)['refunds'], 1)
        self.assertEqual(self.sums()['refund'], 85586)
        for old in (self.B, part, full):  # older files do not undo or repeat it
            self.assertEqual(self.take(self.A, old, 'z9,x,,,2026-05-05,0,0,false,')['refunds'], 0)
        self.assertEqual(self.sums()['refund'], 85586)
        r = self.take('n1,Book,,,2026-06-01,4,0,true,')  # sold and returned before the first look
        self.assertEqual((r['new'], r['refunds']), (1, 1))

    def test_minus_lines(self):
        h = 'id,date,amount,status,currency'
        r = self.take('p1,2026-05-01,500.00,captured,INR', 'p1,2026-05-02,-200,refunded,INR', 'p2,2026-05-02,-5,refunded,INR', head=h, rate='')
        self.assertEqual((r['new'], r['refunds'], r['bad_count'], self.sums()['refund']), (1, 1, 1, 20000))

    def test_only_money_that_came(self):
        h = 'id,created_at,amount,fee,status,currency,amount_refunded'
        rows = ['p1,01/02/2026 10:00:00,199.00,4.70,captured,INR,0', 'p2,13/02/2026 10:00:00,199,4.7,failed,INR,', 'p3,13/02/2026 10:00:00,199,4.7,authorized,INR,', 'p4,13/02/2026 10:00:00,10,0,captured,USD,', 'p5,13/02/2026 10:00:00,199,4.7,refunded,INR,199', 'p6,13/02/2026 10:00:00,199,4.7,captured,INR,500']
        r = self.take(*rows, head=h, rate='', source='Razorpay')
        self.assertEqual((r['new'], r['refunds'], r['bad_count']), (2, 1, 4))
        self.assertEqual(self.b.q('SELECT date FROM entries ORDER BY date')[0][0], '2026-02-01')
        d = self.b.sales_file(self.file('d1,x,,,2026-05-05,5,0,false,0,true', head=self.HEAD + ',Disputed?'))
        self.assertEqual((d['new'], d['bad_count']), (0, 1))

    def test_dates(self):
        self.assertEqual(store.file_date('01/02/2026', 'mdy'), '2026-01-02')
        self.assertEqual(store.file_date('2026-12-31', 'dmy'), '2026-12-31')
        self.assertEqual(store.file_date('Dec 31, 2026', 'dmy'), '2026-12-31')
        self.assertEqual(store.file_date('31 Dec 2026 10:20', 'dmy'), '2026-12-31')
        if os.name != 'nt':
            with mock.patch.dict(os.environ, TZ='Asia/Kolkata'):
                time.tzset()
                try:
                    for s in ('2026-03-31T20:00:00Z', '2026-03-31 20:00:00 UTC', '2026-03-31 20:00:00+00:00', '2026-03-31 20:00:00 +0000'):
                        self.assertEqual(store.file_date(s, 'dmy'), '2026-04-01', s)
                finally:
                    del os.environ['TZ']
                    time.tzset()
            time.tzset()
        look = self.b.sales_file(self.file('a,x,,,01/25/2026,5,0,,', 'b,x,,,01/02/2026,5,0,,'))
        self.assertEqual((look['order'], look['unsure'], look['new']), ('mdy', False, 2))
        self.assertTrue(self.b.sales_file(self.file('b,x,,,01/02/2026,5,0,,'))['unsure'])
        self.assertEqual(self.take('a,x,,,2099-01-01,5,0,,', 'b,x,,,nonsense,5,0,,')['bad_count'], 2)

    def test_wrong_files(self):
        raw = lambda b: {'data': base64.b64encode(b).decode(), 'source': 'Gumroad', 'rate': '85'}
        for f in (raw(b''), raw(b'\x00\x01\x02'), raw(b'\xff\xfe\x00'), raw(b'hello'), raw(b'a,b\n'), raw(b'a,a\n1,2'), raw(b'\x89PNG\r\n'), {'data': '***'}, {'data': 5}, raw(b'id,date,amount\n"broken,2026-01-01,5'), raw(('id,date,amount\n' + 'x,2026-01-01,5\n' * 20002).encode()), raw(b'x' * (store.FILE_MAX + 1)), raw(b'id,n\n1,2')):
            self.no(Fault, 'sales_file', **f)
        r = self.take('x1,x,,,2026-01-01,5,0,,', 'x1,y,,,2026-01-01,6,0,,', 'x2,short', ',x,,,2026-01-01,5,0,,', 'x3,x,,,2026-01-01,1e9,0,,', 'x4,x,,,2026-01-01,0,0,,', 'x5,x,,,2026-01-01,5,0,,')
        self.assertEqual((r['new'], self.sums()['in']), (1, 42750))  # one number on two different lines: neither is taken, and it is said
        self.assertGreaterEqual(r['bad_count'], 5)
        same = self.take('y1,x,,,2026-01-01,5,0,,', 'y1,x,,,2026-01-01,5,0,,')
        self.assertEqual(same['new'], 1)

    def test_deleted_stays_deleted(self):
        self.take(self.A)
        e = self.b.q('SELECT * FROM entries')[0]
        self.do('entry_delete', id=e['id'], ver=e['ver'])
        self.assertEqual((self.take(self.A)['new'], self.sums()['in']), (0, 0))
        self.assertEqual(self.b.sales_file(self.file(self.A))['gone'], 1)

    def test_utf16_and_semicolons(self):
        t = 'id;date;amount\nক1;2026-01-01;5,000.50\n'
        r = self.do('sales_file', data=base64.b64encode(t.encode('utf-16')).decode(), source='অন্য')
        self.assertEqual((r['new'], self.sums()['in']), (1, 500050))


class Bills(Base):
    def setUp(self):
        super().setUp()
        self.set()

    def test_sums_and_payments(self):
        b = self.bill(advance='400')
        self.assertEqual((b['total'], b['tax'], b['no'][:4]), (100000, 0, 'INV-'))
        self.do('pay', id=b['id'], ver=b['ver'], kind='in', amount='400', date=day(), fee='9.44')
        b = self.b.one('bills', b['id'])
        self.assertEqual(self.b.bill_out(self.b.q(self.b.BILLS + 'WHERE b.id=?', b['id'])[0])['state'], 'part')
        self.no(Fault, 'pay', 'বাকির চেয়ে বেশি', id=b['id'], ver=b['ver'], kind='in', amount='600.01', date=day())
        self.no(Fault, 'pay', 'বেশি ফেরত', id=b['id'], ver=b['ver'], kind='refund', amount='400.01', date=day())
        self.no(Fault, 'bill_cancel', id=b['id'], ver=b['ver'])
        self.no(Fault, 'bill', id=b['id'], ver=b['ver'], person=1, lang='en', date=day(), due=day(), lines=[{'what': 'x', 'qty': '1', 'price': '1'}])
        self.do('pay', id=b['id'], ver=b['ver'], kind='in', amount='600', date=day())
        self.assertEqual(self.b.unpaid(), [])
        self.no(Changed, 'pay', id=b['id'], ver=b['ver'], kind='refund', amount='1', date=day())  # the other tab still shows it unpaid
        e = self.b.q('SELECT * FROM entries ORDER BY id')[0]
        self.no(Fault, 'entry', id=e['id'], ver=1, kind='in', amount='401', date=day(), category='x')  # not around the corner either
        self.no(Fault, 'entry', id=e['id'], ver=1, kind='out', amount='400', date=day(), category='x')
        b = self.b.one('bills', b['id'])
        self.do('pay', id=b['id'], ver=b['ver'], kind='refund', amount='1000', date=day())
        b = self.b.one('bills', b['id'])
        self.no(Fault, 'entry_delete', id=e['id'], ver=1)
        self.do('bill_cancel', id=b['id'], ver=b['ver'])
        r = self.b.q("SELECT * FROM entries WHERE kind='refund'")[0]
        self.no(Fault, 'entry_delete', id=r['id'], ver=1)  # would leave money on a cancelled bill
        self.assertEqual(self.sums()['profit'], -944)

    def test_numbers(self):
        y = store.fy_of(day())
        old = date(y, 3, 31).isoformat()
        nos = [self.bill(date=d, due=day(40))['no'] for d in (day(), old, day(), old)]
        cur, last = store.fy_name(y), store.fy_name(y - 1)
        self.assertEqual(nos, [f'INV-{cur}-001', f'INV-{last}-001', f'INV-{cur}-002', f'INV-{last}-002'])
        b = self.b.q('SELECT * FROM bills ORDER BY id')[2]
        self.do('bill_cancel', id=b['id'], ver=b['ver'])
        self.assertEqual(self.bill()['no'], f'INV-{cur}-003')
        self.assertEqual(self.bill(kind='quote')['no'], f'QT-{cur}-001')
        self.no(Fault, 'bill', 'অন্য বছরে', id=1, ver=1, person=1, lang='en', date=old, due=day(), lines=[{'what': 'x', 'qty': '1', 'price': '1'}])
        got = []
        ts = [threading.Thread(target=lambda: got.append(self.bill()['no'])) for _ in range(8)]
        [t.start() for t in ts], [t.join() for t in ts]
        self.assertEqual(sorted(got), [f'INV-{cur}-{n:03}' for n in range(4, 12)])

    def test_tax_only_with_own_number(self):
        b = self.bill()
        for lang, words in {'bn': 'ট্যাক্স ইনভয়েস নয়', 'hi': 'टैक्स इनवॉइस नहीं', 'en': 'not a tax invoice'}.items():
            self.assertIn(words, office.printed(self.b, self.bill(lang=lang)['id'], 'n').decode())
        for bad in ({'taxno': 'ABC12345'}, {'rate': '18'}, {'taxno': 'ABC12345', 'rate': '0'}, {'taxno': 'ABC12345', 'rate': '101'}, {'taxno': '<b>12345', 'rate': '18'}, {'prefix': 'QT'}, {'prefix': 'A/B'}):
            with self.assertRaises(Fault, msg=str(bad)):
                self.set(**bad)
        self.set(taxno='ABC12345', rate='18%')
        t = self.bill(lines=[{'what': 'x', 'qty': '1', 'price': '99.99'}])
        self.assertEqual((t['tax'], t['total']), (1800, 11799))
        page = office.printed(self.b, t['id'], 'n').decode()
        self.assertTrue('ABC12345' in page and '(18%)' in page and 'not a tax invoice' not in page)
        self.assertEqual(self.b.one('bills', b['id'])['tax'], 0)  # older bills stay as they were given

    def test_quote_to_bill(self):
        q = self.bill(kind='quote', advance='500', new_name='A')
        o = self.do('order', what='Edit', person=q['person'], stage='agreed', due=day(5))['id']
        self.b.q('UPDATE orders SET bill=? WHERE id=?', q['id'], o)
        self.no(Fault, 'pay', id=q['id'], ver=1, kind='in', amount='1', date=day())
        b = self.do('bill_from_quote', id=q['id'], ver=1)['id']
        self.assertEqual((self.b.one('bills', b)['total'], self.b.one('orders', o)['bill']), (q['total'], b))
        self.no(Changed, 'bill_from_quote', id=q['id'], ver=1)
        self.no(Fault, 'bill_from_quote', id=q['id'], ver=2)
        self.assertEqual(self.b.show_bills('quote', 9)['rows'][0]['state'], 'accepted')

    def test_wrong_bills(self):
        for bad in ({'lines': []}, {'lines': 'x'}, {'lines': [5]}, {'lines': [{'what': 'x', 'qty': '1', 'price': '1'}] * 31}, {'lines': [{'what': '', 'qty': '1', 'price': '1'}]}, {'lines': [{'what': 'x', 'qty': '0', 'price': '1'}]}, {'lines': [{'what': 'x', 'qty': '1.0001', 'price': '1'}]},
                    {'lines': [{'what': 'x', 'qty': '1', 'price': '0'}]}, {'lines': [{'what': 'x', 'qty': '999999', 'price': '9999999'}]}, {'lines': [{'what': 'x'}]}, {'due': day(-1)}, {'due': ''}, {'date': day(40), 'due': day(50)}, {'lang': 'fr'}, {'new_name': ''}, {'person': 77}, {'advance': '1000.01'}, {'order': 55}):
            self.no(Fault, 'bill', **{'kind': 'invoice', 'new_name': 'R', 'lang': 'en', 'date': day(), 'due': day(7), 'lines': [{'what': 'x', 'qty': '1', 'price': '1000'}], **bad})
        self.b.q('DELETE FROM settings')
        self.no(Fault, 'bill', 'সেটিং', kind='invoice', new_name='R', lang='en', date=day(), due=day(7), lines=[{'what': 'x', 'qty': '1', 'price': '1'}])

    def test_script_in_names(self):
        self.set(name=EVIL, address=EVIL, pay=EVIL, contact=EVIL)
        b = self.bill(new_name=EVIL, new_contact=EVIL, note=EVIL, lines=[{'what': EVIL, 'qty': '1', 'price': '1'}])
        page = office.printed(self.b, b['id'], 'n').decode()
        self.assertEqual(page.count('<script'), 1)  # only our own
        self.assertNotIn('<img', page)
        self.assertEqual(page.count('&lt;img'), 8)

    def test_delete_buyer(self):
        b = self.bill(new_name='Zubin Unusual', new_contact='zubin@x.test', note='for Zubin Unusual')
        p = b['person']
        o = self.do('order', what='Zubin Unusual wedding film', person=p, stage='enquiry', files='zubin@x.test folder')['id']
        (store.DATA / 'before-restore.db').write_bytes(b'x')
        self.no(Changed, 'person_delete', id=p, ver=9)
        self.assertEqual(self.do('person_delete', id=p, ver=1)['left'], 1)  # the order's own title is the owner's to change
        self.assertEqual((self.b.one('bills', b['id'])['total'], self.b.one('orders', o)['person']), (100000, None))
        self.assertFalse((store.DATA / 'before-restore.db').exists())
        raw = (store.DATA / 'office.db').read_bytes()
        self.assertNotIn(b'zubin@x.test', raw)  # gone from the file itself, not only from the page
        self.assertEqual(raw.count(b'Zubin Unusual'), 1)
        self.assertIn('—', office.printed(self.b, b['id'], 'n').decode())


class Orders(Base):
    def test_warning_two_days_before(self):
        self.set()
        for n in (-1, 0, 1, 2, 3):
            self.do('order', what=f'job {n}', new_name='R', stage='working', due=day(n))
        self.do('order', what='asked', new_name='R', stage='enquiry')
        self.do('order', what='over', new_name='R', stage='delivered', due=day(-5))
        self.assertEqual([r['what'].split(',')[0] for r in self.b.show_today()['rows'] if r['kind'] == 'order'], ['job -1', 'job 0', 'asked', 'job 1', 'job 2'])
        self.assertEqual(len(self.b.show_orders('open', 99)['rows']), 6)

    def test_steps(self):
        i = self.do('order', what='film', new_name='R', stage='enquiry')['id']
        self.do('order_step', id=i, ver=1)
        self.no(Changed, 'order_step', id=i, ver=1)  # pressed in two tabs: one step
        self.no(Fault, 'order_step', 'তারিখ', id=i, ver=2)
        self.no(Fault, 'order', id=i, ver=2, what='film', person=1, stage='agreed')
        self.do('order', id=i, ver=2, what='film', person=1, stage='agreed', due=day(9), price='1,500')
        for v in (3, 4, 5):
            self.do('order_step', id=i, ver=v)
        self.assertEqual(self.b.one('orders', i)['stage'], 'delivered')
        self.no(Fault, 'order_step', id=i, ver=6)

    def test_today(self):
        self.set()
        self.bill(due=day(0))
        self.bill(due=day(3))
        n = self.do('note', what='call', date=day())['id']
        self.do('note', what='later', date=day(4))
        t = self.b.show_today()
        self.assertEqual(([r['kind'] for r in t['rows']], t['later'], len(t['notes'])), (['bill', 'note', 'backup'], 1, 1))
        self.do('note_done', id=n, ver=1)
        self.do('backed_up')
        self.assertEqual([r['kind'] for r in self.b.show_today()['rows']], ['bill'])


class Safe(Base):
    def put_back(self, raw):
        p = store.DATA / 'restore.tmp'
        p.write_bytes(raw)
        self.b.restore(p)

    def test_backup_and_restore(self):
        self.set()
        self.entry(amount='5', file=PNG)
        self.bill()
        saved, shape = self.b.backup(), [tuple(r) for r in self.b.q('SELECT * FROM entries')]
        self.entry(amount='7')
        self.put_back(saved)
        self.assertEqual([tuple(r) for r in self.b.q('SELECT * FROM entries')], shape)
        self.assertEqual(len(self.b.q('SELECT data FROM files')[0][0]), 58)
        kept = sqlite3.connect(store.DATA / 'before-restore.db')
        self.assertEqual(kept.execute('SELECT sum(amount) FROM entries').fetchone()[0], 1200)
        kept.close()
        self.entry(amount='1')  # the book goes on
        self.assertEqual(self.sums()['in'], 600)

    def test_bad_backups(self):
        for _ in range(40):
            self.entry(note='ক' * 400)
        good = self.b.backup()
        before = self.sums()

        def changed(sql):
            db = sqlite3.connect(':memory:', isolation_level=None)
            db.deserialize(good)
            db.executescript(sql)
            out = db.serialize()
            db.close()
            return out
        cases = [b'', b'x' * 5000, good[:len(good) // 2], good[:100], good[:-4096],
                 changed('CREATE TRIGGER t AFTER INSERT ON entries BEGIN DELETE FROM entries; END'), changed('CREATE VIEW v AS SELECT 1'), changed('DROP TABLE notes'), changed('PRAGMA user_version=9'), changed('PRAGMA application_id=1'),
                 changed("UPDATE entries SET date='yesterday'"), changed("PRAGMA ignore_check_constraints=ON; UPDATE entries SET amount=-5"), changed('UPDATE entries SET bill=999')]
        for c in cases:
            with self.assertRaises(Fault):
                self.put_back(c)
            self.assertEqual(self.sums(), before)
        rnd, refused = random.Random(3), 0
        for _ in range(40):  # random damage: either refused or the book is still sound
            b = bytearray(good)
            for _ in range(20):
                b[rnd.randrange(len(b))] ^= 1 << rnd.randrange(8)
            try:
                self.put_back(bytes(b))
                self.assertEqual(self.b.examine(self.b.db), '')
                self.b.show_money('all', 100)
            except Fault:
                refused += 1
        self.assertGreater(refused, 5)
        self.entry()

    def test_damaged_at_start(self):
        self.entry()
        self.b.db.close()
        p = store.DATA / 'office.db'
        raw = p.read_bytes()
        p.write_bytes(raw[:3000] + os.urandom(3000) + raw[6000:])
        self.b = store.Book()
        self.assertIn('damaged-', self.b.warning)
        self.assertEqual(len([*store.DATA.glob('damaged-*.db')]), 1)  # kept, never thrown away
        self.entry()
        self.assertEqual(self.sums()['in'], 10000)

    def test_power_cut(self):
        """A program that writes bills with money is killed without warning, again and again. Each bill is there whole or not at all."""
        self.set()
        self.b.db.close()
        code = f'''
import sys, uuid; sys.dont_write_bytecode = True; sys.path.insert(0, {str(Path(__file__).resolve().parent)!r})
import store; from pathlib import Path
store.DATA = Path({str(store.DATA)!r}); b = store.Book(); do = lambda n, **d: b.do(n, dict(d, rid=str(uuid.uuid4())))
while True:
    i = do('bill', kind='invoice', new_name='R', lang='en', date={day()!r}, due={day()!r}, lines=[dict(what='w' * 200, qty='1', price='10')] * 30)['id']
    do('pay', id=i, ver=1, kind='in', amount='300', date={day()!r})
    print(i, flush=True)
'''
        rnd, told = random.Random(), 0
        for _ in range(12):
            p = subprocess.Popen([sys.executable, '-c', code], stdout=subprocess.PIPE, text=True)
            p.stdout.readline()
            time.sleep(rnd.random() * 0.15)
            p.kill()
            lines = p.stdout.read().split()
            p.wait(), p.stdout.close()
            told = max([told, *map(int, [x for x in lines if x.isdigit()])])
            self.b = store.Book()
            self.assertEqual(self.b.warning, '')
            n = self.b.q('SELECT count(*) FROM bills')[0][0]
            self.assertGreaterEqual(n, told)  # what was confirmed is still there
            self.assertEqual(self.b.q('SELECT count(*) FROM lines')[0][0], 30 * n)
            self.assertEqual(self.b.q("SELECT last FROM series WHERE kind='invoice'")[0][0], n)
            self.assertEqual(self.b.q('SELECT count(*) FROM people')[0][0], n)
            self.b.db.close()
        self.b = store.Book()

    def test_cut_during_restore(self):
        self.entry(amount='5')
        saved = self.b.backup()
        self.entry(amount='7')
        for step in ('before-restore.db', 'office.db'):
            real = os.replace

            def cut(a, b):
                if Path(b).name == step:
                    raise OSError('cut')
                return real(a, b)
            with mock.patch.object(store.os, 'replace', cut), self.assertRaises(OSError):
                self.put_back(saved)
            self.assertEqual(self.sums()['in'], 1200)
            self.entry(kind='out', amount='1')
        self.put_back(saved)
        self.assertEqual(self.sums()['in'], 500)

    def test_full_disk(self):
        self.entry()
        n = self.b.q('PRAGMA page_count')[0][0]
        self.b.q(f'PRAGMA max_page_count={n}')
        with self.assertRaises(sqlite3.Error):
            self.entry(file=base64.b64encode(b'%PDF-' + b'x' * 300000).decode())
        self.b.q('PRAGMA max_page_count=1000000')
        self.assertEqual((len(self.b.q('SELECT 1 FROM entries')), self.b.examine(self.b.db)), (1, ''))


class Door(Base):
    def setUp(self):
        super().setUp()
        self.srv = office.web(self.b, 0)
        self.port = self.srv.server_port
        self.host = f'127.0.0.1:{self.port}'
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown(), self.srv.server_close()
        super().tearDown()

    def ask(self, way, path, body=None, head=None, **off):
        h = {'Host': self.host, 'Cookie': f'{self.srv.cookie}={self.srv.ticket}', 'X-Office-Key': self.srv.key, 'Content-Type': 'application/json', **(head or {})}
        for k in off:
            h.pop({'cookie': 'Cookie', 'key': 'X-Office-Key', 'kind': 'Content-Type'}[k])
        c = http.client.HTTPConnection('127.0.0.1', self.port, timeout=10)
        c.putrequest(way, path, skip_host=True)
        if body is not None and 'Content-Length' not in h:
            h['Content-Length'] = str(len(body))
        for k, v in h.items():
            c.putheader(k, v)
        c.endheaders()
        if body:
            try:
                c.send(body)
            except OSError:
                pass
        r = c.getresponse()
        out = r.status, r.read(), r.headers
        c.close()
        return out

    def new(self, **d):
        return json.dumps({'rid': str(uuid.uuid4()), 'kind': 'in', 'amount': '5', 'date': day(), 'category': 'x', **d}).encode()

    def test_only_this_computer(self):
        self.assertEqual(self.srv.server_address[0], '127.0.0.1')

    def test_strangers(self):
        for path in ('/', '/show/today', '/show/settings', '/book.csv?period=all', '/file/1', '/bill/1'):
            self.assertEqual(self.ask('GET', path, cookie=0)[0], 403)
            for h in ({'Host': 'evil.test'}, {'Host': f'evil.test:{self.port}'}, {'Origin': 'http://evil.test'}, {'Origin': 'null'}, {'Origin': f'http://127.0.0.1:{self.port + 1}'}, {'Cookie': f'{self.srv.cookie}=ক'.encode().decode('latin-1')}):
                self.assertEqual(self.ask('GET', path, head=h)[0], 403, (path, h))
        for path in ('/api/entry', '/api/sales_look', '/backup', '/restore'):
            for off in ({'cookie': 0}, {'key': 0}):
                self.assertEqual(self.ask('POST', path, self.new(), **off)[0], 403)
            for h in ({'Host': 'evil.test'}, {'Origin': 'http://evil.test'}, {'X-Office-Key': 'x'}):
                self.assertEqual(self.ask('POST', path, self.new(), head=h)[0], 403)
        self.assertFalse(self.b.q('SELECT 1 FROM entries'))
        self.assertEqual(self.ask('POST', '/api/entry', self.new())[0], 200)

    def test_sizes_and_shapes(self):
        for h, want in (({'Content-Type': 'text/plain'}, 400), ({'Content-Length': '-1'}, 400), ({'Content-Length': '9999999999'}, 400), ({'Content-Length': '１'.encode().decode('latin-1')}, 400), ({'Content-Length': '99999999'}, 413), ({'Transfer-Encoding': 'chunked'}, 400)):
            self.assertEqual(self.ask('POST', '/api/entry', b'{}', head=h)[0], want, h)
        self.assertEqual(self.ask('POST', '/api/note', b'x' * (300 << 10))[0], 413)
        for body in (b'', b'[]', b'5', b'nonsense', b'\xff', b'[' * 100000, b'{"rid":1}', json.dumps({'rid': 'x' * 36}).encode(), self.new(amount=5.5), b'{"rid":NaN}'):
            self.assertEqual(self.ask('POST', '/api/entry', body)[0], 400, body[:30])
        for path in ('/../store.py', '/store.py', '/private/office.db', '/show/../x', '/show/none', '/file/1/..', '/%2e%2e/x', '/bill/%E0%A7%A7'):
            self.assertIn(self.ask('GET', path)[0], (404, 409), path)
        self.assertEqual(self.ask('GET', '/show/today?most=99999999999999')[0], 200)
        self.assertFalse(self.b.q('SELECT 1 FROM entries'))

    def test_headers_and_files(self):
        s, body, h = self.ask('GET', '/')
        self.assertEqual(s, 200)
        for bad in ('unsafe-inline', 'http:', 'https:', '*'):
            self.assertNotIn(bad, h['Content-Security-Policy'])
        self.assertEqual((h['X-Frame-Options'], h['Cache-Control'], h['X-Content-Type-Options'], h['Access-Control-Allow-Origin']), ('DENY', 'no-store', 'nosniff', None))
        self.assertNotIn(b'http', body.lower().replace(b'httpequiv', b''))  # no outside address anywhere in the page
        self.b.do('entry', json.loads(self.new(file=base64.b64encode(b'%PDF-1.4 x').decode())))
        s, body, h = self.ask('GET', '/file/1')
        self.assertEqual((s, body, h['Content-Type']), (200, b'%PDF-1.4 x', 'application/pdf'))
        self.assertTrue(h['Content-Disposition'].startswith('attachment'))

    def test_one_time_link(self):
        link = self.srv.invite().read_text().split('/open?once=')[1].split('"')[0]
        self.assertEqual(self.ask('GET', '/open?once=wrong', cookie=0)[0], 403)
        s, _, h = self.ask('GET', f'/open?once={link}', cookie=0)
        self.assertEqual(s, 200)
        self.assertIn('HttpOnly; SameSite=Strict', h['Set-Cookie'])
        self.assertEqual(self.ask('GET', f'/open?once={link}', cookie=0)[0], 403)
        if os.name != 'nt':
            self.assertEqual((store.DATA / 'open.html').stat().st_mode & 0o77, 0)

    def test_restore_closes_other_tabs(self):
        self.ask('POST', '/api/entry', self.new())
        s, raw, _ = self.ask('POST', '/backup', b'{}')
        self.assertEqual((s, raw[:15]), (200, b'SQLite format 3'))
        old = self.srv.key
        o = {'Content-Type': 'application/octet-stream'}
        self.assertEqual(self.ask('POST', '/restore', b'nonsense', head=o)[0], 400)
        self.assertEqual(self.srv.key, old)
        self.assertEqual(self.ask('POST', '/restore', raw, head=o)[0], 200)
        self.assertEqual(self.ask('POST', '/api/entry', self.new(), head={'X-Office-Key': old})[0], 403)
        self.assertEqual(self.ask('POST', '/api/entry', self.new())[0], 200)
        self.assertFalse([*store.DATA.glob('*.tmp')])

    def test_nothing_in_the_log(self):
        out = io.StringIO()
        with mock.patch('sys.stdout', out), mock.patch('sys.stderr', out):
            self.ask('POST', '/api/entry', self.new(source='SECRETNAME', amount='x'))
            with mock.patch.object(store.Book, 'do', side_effect=RuntimeError('SECRETNAME')):
                self.assertEqual(self.ask('POST', '/api/entry', self.new())[0], 500)
            with mock.patch.object(store.Book, 'do', side_effect=sqlite3.OperationalError('SECRETNAME')):
                s, body, _ = self.ask('POST', '/api/entry', self.new())
            self.assertEqual((s, b'SECRETNAME' in body), (500, False))
        self.assertNotIn('SECRETNAME', out.getvalue())


class Program(unittest.TestCase):
    @unittest.skipIf(os.name == 'nt', 'Unix only')
    def test_start(self):
        """The real program, in a copy of the folder: closes its folder to others, refuses a second copy."""
        d = Path(tempfile.mkdtemp())
        try:
            os.umask(0o022)
            shutil.copytree(Path(__file__).resolve().parent, d / 'shop' / 'office')
            env = {**os.environ, 'BROWSER': 'true'}
            p = subprocess.Popen(['sh', str(d / 'shop/office/start.sh')], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env)
            line = p.stdout.readline()
            if 'another program' in line or 'already running' in line:
                self.skipTest('port 8780 is taken here')
            data = d / 'shop/private/office'
            self.assertIn('running', line)
            self.assertNotIn('once', line)
            for f in (data, *data.iterdir()):
                self.assertEqual(f.stat().st_mode & 0o77, 0, f)
            r = subprocess.run([sys.executable, str(d / 'shop/office/office.py')], capture_output=True, text=True, env=env, timeout=20)
            self.assertIn('already running', r.stderr)
            p.send_signal(signal.SIGINT)
            self.assertEqual(p.wait(10), 0)
            p.stdout.close()
        finally:
            shutil.rmtree(d)

    def test_windows_folder(self):
        """Stand-in for Windows: the commands that are given, and that a refusal is noticed. Not a real Windows."""
        asked = []

        def run(cmd, **k):
            asked.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, '"pc\\me","S-1-5-21-1-2-3-1001"')
        self.assertEqual(office.only_owner(Path('C:/x'), True, run), '')
        self.assertIn('*S-1-5-21-1-2-3-1001:(OI)(CI)F', asked[1])
        self.assertTrue(office.only_owner(Path('C:/x'), True, lambda c, **k: subprocess.CompletedProcess(c, 1, '')))


if __name__ == '__main__':
    unittest.main()
