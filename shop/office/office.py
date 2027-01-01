#!/usr/bin/env python3
"""The office: money book, bills, orders, ready answers, today's list and backup, on one page of this computer.

  python3 office.py            starts it; then open shop/private/office/open.html
  python3 office.py --open     also opens the page
"""
import argparse, contextlib, html, json, os, re, secrets, sqlite3, subprocess, sys, threading, urllib.parse, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.dont_write_bytecode = True
import store

HERE = Path(__file__).resolve().parent
BIG = {'/api/entry': 8 << 20, '/api/sales_file': 8 << 20, '/api/sales_look': 8 << 20, '/restore': 400 << 20}
CLOSED = '''<!doctype html><html lang="bn"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>আমার অফিস</title>
<body style="font:18px/1.6 system-ui,sans-serif;max-width:34em;margin:3em auto;padding:0 1em"><h1>অফিস বন্ধ আছে</h1><p>এই পাতা শুধু টুল থেকেই খোলে। <b>start.bat</b> (Mac বা Linux হলে <b>start.sh</b>) আবার চালু করুন, পাতা নিজেই খুলবে।</p>'''.encode()


def only_one():
    """Holds the data folder for this program until it ends, however it ends. None when another copy has it. (As in auto/auto.py.)"""
    f = open(store.DATA / 'lock', 'a+b')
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
    """Closes the data folder to other users of this computer. Returns what went wrong, or nothing. (As in auto/auto.py.)"""
    try:
        if windows:  # chmod does nothing there, so Windows' own tools do it; everything inside follows the folder
            tools = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32'
            me = re.search(r'S-1-[\d-]+', run([str(tools / 'whoami.exe'), '/user', '/fo', 'csv', '/nh'], capture_output=True, text=True, errors='replace', timeout=20).stdout)
            if not me or run([str(tools / 'icacls.exe'), str(folder), '/inheritance:r', '/grant:r', f'*{me[0]}:(OI)(CI)F'], capture_output=True, timeout=60).returncode:
                return 'Windows did not allow it'
            return ''
        for f in (folder, *folder.rglob('*')):
            if not f.is_symlink():
                f.chmod(0o700 if f.is_dir() else 0o600)
        if folder.stat().st_mode & 0o077:  # a USB stick, for example, knows no owners
            return 'this disk cannot close a folder'
    except (OSError, subprocess.SubprocessError) as e:
        return type(e).__name__
    return ''


# ---- a bill to print

WORDS = {
    'bn': dict(invoice='বিল', quote='কোটেশন', no='নম্বর', date='তারিখ', due='টাকা দেওয়ার শেষ তারিখ', valid='এই দাম চলবে', to='ক্রেতা', what='কাজ', qty='পরিমাণ', price='দর', amount='টাকা', sub='মোট', tax='ট্যাক্স', taxno='ট্যাক্স নম্বর', total='সর্বমোট', advance='কাজ শুরুর আগে অগ্রিম',
               paid='পাওয়া গেছে', left='বাকি', done='সব টাকা পাওয়া গেছে', not_tax='এটা ট্যাক্স ইনভয়েস নয়।', pay='টাকা পাঠানোর ঠিকানা', cancelled='বাতিল', is_quote='এটা দামের প্রস্তাব, বিল নয়।', months=store.MONTHS),
    'hi': dict(invoice='बिल', quote='कोटेशन', no='नंबर', date='तारीख', due='भुगतान की आखिरी तारीख', valid='यह दाम मान्य है', to='ग्राहक', what='काम', qty='मात्रा', price='दर', amount='राशि', sub='जोड़', tax='टैक्स', taxno='टैक्स नंबर', total='कुल राशि', advance='काम शुरू करने से पहले अग्रिम',
               paid='मिल चुका', left='बाकी', done='पूरा भुगतान मिल गया', not_tax='यह टैक्स इनवॉइस नहीं है।', pay='भुगतान कहाँ करें', cancelled='रद्द', is_quote='यह दाम का प्रस्ताव है, बिल नहीं।', months='जनवरी फ़रवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्टूबर नवंबर दिसंबर'.split()),
    'en': dict(invoice='Invoice', quote='Quotation', no='Number', date='Date', due='Please pay by', valid='Price valid until', to='Customer', what='Work', qty='Qty', price='Rate', amount='Amount', sub='Subtotal', tax='Tax', taxno='Tax number', total='Total', advance='Advance before work starts',
               paid='Received', left='Balance due', done='Paid in full', not_tax='This is not a tax invoice.', pay='How to pay', cancelled='Cancelled', is_quote='This is a price offer, not a bill.', months='January February March April May June July August September October November December'.split()),
}
PRINT = '''<!doctype html><html lang="{lang}"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{no}</title><style nonce="{nonce}">
*{{box-sizing:border-box}}body{{margin:0;background:#e9ece8;color:#17211b;font:15px/1.55 system-ui,"Nirmala UI","Kohinoor Bangla","Noto Sans Bengali","Noto Sans Devanagari",sans-serif}}
main{{background:#fff;max-width:210mm;margin:16px auto;padding:14mm 14mm 18mm}}h1{{font-size:30px;line-height:1.3;margin:0}}p{{margin:0;white-space:pre-wrap;overflow-wrap:anywhere}}
.top,.mid{{display:flex;flex-wrap:wrap;justify-content:space-between;gap:16px 32px}}.top{{border-bottom:3px solid #1d6b45;padding-bottom:18px}}.mid{{padding:18px 0}}.top>*,.mid>*{{min-width:0;max-width:100%}}.facts{{display:grid;grid-template-columns:auto auto;gap:2px 16px;margin:0;align-content:start}}dt,.small{{color:#566259}}dd{{margin:0;font-weight:600}}
.name{{font-size:19px;font-weight:700}}table{{width:100%;border-collapse:collapse;margin:8px 0 14px}}th{{text-align:left;color:#566259;font-weight:600;border-bottom:1px solid #9aa79e}}th,td{{padding:8px 6px;vertical-align:top}}td{{border-bottom:1px solid #d5dcd6;overflow-wrap:anywhere}}.n{{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}}
.sum{{margin:0 0 20px auto;display:grid;grid-template-columns:auto auto;gap:4px 28px;width:fit-content;max-width:100%}}.sum dd{{text-align:right;font-variant-numeric:tabular-nums}}.sum .big{{font-size:19px;font-weight:700;color:inherit}}.gone{{color:#a3271f;font-weight:700;font-size:20px}}
.bar{{max-width:210mm;margin:16px auto 0;padding:0 16px}}button{{font:inherit;font-weight:600;min-height:44px;padding:8px 20px;border:0;border-radius:6px;background:#1d6b45;color:#fff;cursor:pointer}}
@media(max-width:600px){{main{{padding:20px 16px;margin:12px 0}}th,td{{padding:8px 4px}}}}
@page{{size:A4;margin:14mm}}@media print{{body{{background:none}}main{{margin:0;padding:0;max-width:none}}.bar{{display:none}}tr,.sum{{break-inside:avoid}}}}
</style><div class="bar" lang="bn"><button id="print">ছাপুন বা PDF করে রাখুন</button></div><main>
<div class="top"><div><p class="name">{name}</p><p>{address}</p><p>{contact}</p>{taxno}</div><div><h1>{title}</h1>{cancelled}</div></div>
<div class="mid"><div><p class="small">{w_to}</p><p class="name">{buyer}</p><p>{buyer_address}</p><p>{buyer_contact}</p></div><dl class="facts"><dt>{w_no}</dt><dd>{no}</dd><dt>{w_date}</dt><dd>{date}</dd><dt>{w_due}</dt><dd>{due}</dd></dl></div>
<table><thead><tr><th>{w_what}</th><th class="n">{w_qty}</th><th class="n">{w_price}</th><th class="n">{w_amount}</th></tr></thead><tbody>{rows}</tbody></table>
<dl class="sum">{sums}</dl>{pay}<p>{note}</p><p class="small">{foot}</p></main><script nonce="{nonce}">document.getElementById('print').onclick=()=>print()</script></html>'''


def printed(book, i, nonce):
    """The bill as a page. Everything typed goes through escape."""
    e = lambda v: html.escape(str(v))
    with book.lock:
        b = book.one('bills', i)
        lines, paid = book.q('SELECT * FROM lines WHERE bill=? ORDER BY id', i), book.paid(i)
        p = book.q('SELECT * FROM people WHERE id=?', b['person'])
    w, s = WORDS[b['lang']], json.loads(b['seller'])
    p = p[0] if p else {'name': '—', 'address': '', 'contact': ''}
    pair = lambda k, v, big='': f'<dt class="{big}">{e(k)}</dt><dd class="{big}">{e(v)}</dd>'
    sums = (pair(w['sub'], store.inr(b['sub'])) + pair(f'{w["tax"]} ({store.quantity(b["rate"] * 10)}%)', store.inr(b['tax'])) if b['taxno'] else '') + pair(w['total'], store.inr(b['total']), 'big')
    if paid:
        sums += pair(w['paid'], store.inr(paid)) + (pair(w['left'], store.inr(b['total'] - paid), 'big') if paid < b['total'] else f'<dt>{e(w["done"])}</dt><dd>✓</dd>')
    elif b['advance'] and b['state'] == 'open':
        sums += pair(w['advance'], store.inr(b['advance']))
    pay = f'<p class="small">{e(w["pay"])}</p><p>{e(s["pay"])}</p><br>' if s['pay'] and paid < b['total'] and b['state'] == 'open' else ''
    foot = [w['is_quote']] if b['kind'] == 'quote' else [] if b['taxno'] else [w['not_tax']]
    return PRINT.format(nonce=nonce, lang=b['lang'], no=e(b['no']), title=e(w[b['kind']]), cancelled=f'<p class="gone">{e(w["cancelled"])}</p>' if b['state'] == 'cancelled' else '', name=e(s['name']), address=e(s['address']), contact=e(s['contact']),
                        taxno=f'<p>{e(w["taxno"])}: {e(b["taxno"])}</p>' if b['taxno'] else '', buyer=e(p['name']), buyer_address=e(p['address']), buyer_contact=e(p['contact']), date=e(store.nice(b['date'], w['months'])), due=e(store.nice(b['due'], w['months'])),
                        rows=''.join(f'<tr><td>{e(x["what"])}</td><td class="n">{store.quantity(x["qty"])}</td><td class="n">{store.inr(x["price"])}</td><td class="n">{store.inr(x["amount"])}</td></tr>' for x in lines), sums=sums, pay=pay, note=e(b['note']), foot=e(' '.join(foot)),
                        **{'w_' + k: e(w[k]) for k in ('to', 'no', 'date', 'what', 'qty', 'price', 'amount')}, w_due=e(w['due' if b['kind'] == 'invoice' else 'valid'])).encode()


# ---- the page

def go_to(address, nonce=''):
    """A page that leads on without leaving an entry in the history."""
    return f'<!doctype html><meta charset="utf-8"><meta name="referrer" content="no-referrer"><title>...</title><script nonce="{nonce}">location.replace({json.dumps(address)})</script>'


def web(book, port):
    """The same checks as in auto/auto.py: own address only, one-time link, cookie, and a key for every change. The book may also come later, as server.book."""
    ticket, once, gate = secrets.token_urlsafe(32), [None], threading.Lock()
    restoring = threading.Lock()

    class Web(BaseHTTPRequestHandler):
        timeout = 30
        server_version, sys_version = 'office', ''

        def reply(self, code, kind, body, more=(), nonce=''):
            self.send_response(code)
            self.send_header('Content-Type', kind if kind.startswith(('image', 'application/pdf', 'application/octet')) else kind + '; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('X-Frame-Options', 'DENY')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
            own = f"script-src 'nonce-{nonce}'; style-src 'nonce-{nonce}'; " if nonce else "style-src 'unsafe-inline'; "
            self.send_header('Content-Security-Policy', f"default-src 'none'; {own}connect-src 'self'; img-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
            for h in more:
                self.send_header(*h)
            self.end_headers()
            with contextlib.suppress(ConnectionError):
                self.wfile.write(body)

        def say(self, code, out):
            self.reply(code, 'application/json', json.dumps(out).encode())

        def ours(self):
            # refuses other websites that are open in the same browser
            hosts = {f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}'}
            if self.headers.get('Host') in hosts and self.headers.get('Origin') in (None, *('http://' + h for h in hosts)):
                return True
            self.reply(403, 'text/plain', b'No')

        def known(self):
            """Has this browser come in by a link of the tool?"""
            given = [c.partition('=')[2] for c in self.headers.get('Cookie', '').split('; ') if c.partition('=')[0] == self.server.cookie]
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
            n = secrets.token_urlsafe(16)
            self.reply(200, 'text/html', go_to('/', n).encode(), [('Set-Cookie', f'{self.server.cookie}={ticket}; HttpOnly; SameSite=Strict; Path=/')], n)
            try:
                self.server.invite()
            except OSError:
                print('The next link could not be written.', flush=True)

        def guarded(self, work):
            """Runs the work and turns what goes wrong into a sentence. Nothing typed is ever printed."""
            try:
                return work()
            except store.Changed as e:
                self.say(409, {'fault': str(e)})
            except store.Fault as e:
                self.say(400, {'fault': str(e)})
            except (sqlite3.Error, OSError, MemoryError) as e:
                print('Not saved:', type(e).__name__, flush=True)
                self.say(500, {'fault': 'সেভ হলো না। ডিস্কে জায়গা আছে কি না দেখুন, তারপর আবার চেষ্টা করুন।'})
            except Exception as e:
                print('Fault in the tool:', type(e).__name__, flush=True)
                self.say(500, {'fault': 'টুলে ভুল হয়েছে। কিছু সেভ হয়নি।'})

        def do_GET(self):
            if not self.ours():
                return
            u = urllib.parse.urlsplit(self.path)
            ask = dict(urllib.parse.parse_qsl(u.query))
            if u.path == '/open':
                return self.enter()
            if not self.known():
                return self.reply(403, 'text/html', CLOSED)
            self.guarded(lambda: self.show(u.path, ask))

        def show(self, path, ask):
            b = self.server.book
            most = min(int(ask['most']), 100000) if re.fullmatch(r'\d{1,6}', ask.get('most', ''), re.A) else 100
            which = ask.get('which', '')
            n = secrets.token_urlsafe(16)
            if path == '/':
                page = (HERE / 'page.html').read_bytes().replace(b'__ANSWERS__', (HERE / 'answers.json').read_bytes().replace(b'<', b'\\u003c')).replace(b'__KEY__', self.server.key.encode()).replace(b'__NONCE__', n.encode())
                return self.reply(200, 'text/html', page, nonce=n)
            if m := re.fullmatch(r'/bill/(\d{1,15})', path, re.A):
                return self.reply(200, 'text/html', printed(b, int(m[1]), n), nonce=n)
            if m := re.fullmatch(r'/file/(\d{1,15})', path, re.A):
                f = b.one('files', int(m[1]))
                end = {'application/pdf': 'pdf', 'image/jpeg': 'jpg', 'image/png': 'png', 'image/webp': 'webp'}[f['kind']]
                return self.reply(200, f['kind'], f['data'], [('Content-Disposition', f'{"attachment" if end == "pdf" else "inline"}; filename="bill-{m[1]}.{end}"')])
            if path == '/book.csv':
                body = b.export(ask.get('period'))
                return self.reply(200, 'text/csv', body, [('Content-Disposition', f'attachment; filename="khata-{re.sub(r"[^a-z0-9-]", "-", ask["period"])}.csv"')])
            views = {'today': b.show_today, 'money': lambda: b.show_money(ask.get('period') or 'm:' + store.today()[:7], most), 'bills': lambda: b.show_bills(which, most),
                     'orders': lambda: b.show_orders(which, most), 'people': b.show_people, 'settings': lambda: {**b.settings(), 'was': b.settings_mark()}}
            view = views.get(path.removeprefix('/show/'))
            if not view or not path.startswith('/show/'):
                return self.reply(404, 'text/plain', b'Not found')
            with b.lock:
                self.say(200, {**view(), 'today': store.today(), 'warning': b.warning})

        def do_POST(self):
            if not self.ours():
                return
            if not self.known() or not secrets.compare_digest(self.headers.get('X-Office-Key', '').encode('utf-8', 'replace'), self.server.key.encode()):
                return self.reply(403, 'text/plain', b'No')
            size, kind = self.headers.get('Content-Length', ''), 'application/octet-stream' if self.path == '/restore' else 'application/json'
            if self.headers.get('Transfer-Encoding') or self.headers.get('Content-Type') != kind or not re.fullmatch(r'\d{1,9}', size, re.A):
                return self.reply(400, 'text/plain', b'No')
            if int(size) > BIG.get(self.path, 1 << 18):
                self.close_connection = True
                return self.say(413, {'fault': 'ফাইলটা বা লেখাটা বেশি বড়। কিছু সেভ হয়নি।'})
            self.guarded(lambda: self.restore(int(size)) if self.path == '/restore' else self.work(self.rfile.read(int(size))))

        def work(self, body):
            b = self.server.book
            try:
                d = json.loads(body)
            except (ValueError, RecursionError):
                d = None
            if not isinstance(d, dict):
                raise store.Fault('লেখাটা পড়া গেল না।')
            if self.path == '/backup':
                return self.reply(200, 'application/octet-stream', b.backup())
            if self.path == '/api/sales_look':
                with b.lock:
                    return self.say(200, b.sales_file(d))
            if not self.path.startswith('/api/'):
                return self.reply(404, 'text/plain', b'Not found')
            self.say(200, b.do(self.path[5:], d))

        def restore(self, size):
            if not restoring.acquire(blocking=False):
                raise store.Fault('একটা ব্যাকআপ এখনই ফেরানো হচ্ছে। একটু পরে দেখুন।')
            tmp = store.DATA / 'restore.tmp'
            try:
                tmp.unlink(missing_ok=True)
                with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0), 0o600), 'wb') as f:
                    while size > 0:
                        part = self.rfile.read(min(size, 1 << 20))
                        if not part:
                            raise store.Fault('ফাইলটা পুরো আসেনি। এখনকার খাতা যেমন ছিল তেমনই আছে।')
                        f.write(part)
                        size -= len(part)
                self.server.book.restore(tmp)
                self.server.key = secrets.token_urlsafe(32)  # other open tabs still show the old book, so their buttons stop working
                self.say(200, {})
            finally:
                with contextlib.suppress(OSError):
                    tmp.unlink(missing_ok=True)
                restoring.release()

        def log_message(self, *a):
            pass

    class Server(ThreadingHTTPServer):
        allow_reuse_address = os.name != 'nt'  # no second copy on the same port
        daemon_threads = True

        def handle_error(self, request, address):
            pass  # a browser that went away; a traceback could show what was typed
    srv = Server(('127.0.0.1', port), Web)

    def invite():
        """Writes private/office/open.html, which opens the page once. Only the owner can read that folder, and no address with a secret stands in a
        command line, a log or the history of the browser."""
        link = secrets.token_urlsafe(32)
        file, tmp = store.DATA / 'open.html', store.DATA / f'open.{secrets.token_hex(4)}.tmp'
        with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w', encoding='utf-8') as f:
            f.write(go_to(f'http://127.0.0.1:{srv.server_port}/open?once={link}'))
        with gate:
            once[0] = link
        os.replace(tmp, file)
        return file
    srv.book, srv.invite, srv.ticket = book, invite, ticket
    srv.key, srv.cookie = secrets.token_urlsafe(32), f'office{srv.server_port}'  # cookies do not tell ports apart
    return srv


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--open', action='store_true', help='also open the page in the browser')
    a = ap.parse_args()
    os.umask(0o077)
    door = store.DATA / 'open.html'
    try:
        srv = web(None, 8780)  # first, so that a second copy stops before it touches anything
    except OSError:
        if a.open and door.is_file():
            webbrowser.open(door.as_uri())
            sys.exit('It is already running. The page opens in the browser.')
        sys.exit('It is already running, or another program uses port 8780.')
    store.DATA.mkdir(parents=True, exist_ok=True, mode=0o700)
    fault = only_owner(store.DATA)
    if fault:
        sys.exit(f'Stopped: the folder {ascii(str(store.DATA))} cannot be closed to other users of this computer ({fault}).\nCopy the whole project folder into your own user folder, not a USB stick or a shared folder, and start again.')
    lock = only_one()  # noqa: F841  kept until the end
    if not lock:
        sys.exit('It is already running with the same book.')
    srv.book = store.Book()
    only_owner(store.DATA)
    srv.invite()
    print('The office is running. Keep this window open; closing it stops the office.\nTo see the page again, start this file again.', flush=True)
    if a.open:
        webbrowser.open(door.as_uri())
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
