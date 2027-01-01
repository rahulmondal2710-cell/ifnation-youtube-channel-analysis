"""The apps that the tool talks to: YouTube and any app with a web API (Facebook and Instagram are in meta.py). Standard library only."""
import base64, collections, hashlib, http.client, json, mimetypes, os, re, secrets, threading, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def address(name, real):
    """Another address only for the tests, and only on this computer, so that no key can be led elsewhere."""
    other = os.environ.get(name, '')
    return other if re.match(r'http://127\.0\.0\.1:\d+(/|$)', other) else real


GOOGLE = address('AUTO_GOOGLE', 'https://www.googleapis.com')
TOKEN = address('AUTO_TOKEN', 'https://oauth2.googleapis.com/token')
META = address('AUTO_META', 'https://graph.facebook.com/v25.0')
CHUNK = int(os.environ.get('AUTO_CHUNK', 8 << 20))  # YouTube wants multiples of 256 KB
SCOPES = 'https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly'


class Later(Exception):
    """Something passing, such as no network. Try again."""
    def __init__(self, text, minutes=None, arrived=True):
        super().__init__(text)
        self.minutes, self.arrived = minutes, arrived  # arrived is False only when surely nothing was done there


class Stop(Exception):
    """Trying again will not help, or could send the same thing twice."""


class Changed(Exception):
    """Something lies there that the owner has not approved. The step begins again, and so asks again."""


secret = set()


def hide(text):
    """Some apps repeat a wrong key in their answer. It must not reach the page, the run list or the phone."""
    for s in sorted(list(secret), key=len, reverse=True):
        text = text.replace(s, '[hidden]')
    return text


def readable(text):
    """Names and the password in "Basic ..."."""
    try:
        both = base64.b64decode(text, validate=True).decode()
        return [both, both.partition(':')[2]]
    except ValueError:
        return []


def remember(acc):
    found = [acc.get(k) for k in ('token', 'refresh_token', 'client_secret', 'key')] + re.findall(r'/bot([^/]+)', str(acc.get('base') or ''))
    for v in (acc.get('headers') or {}).values() if isinstance(acc.get('headers'), dict) else ():
        last = str(v).split(' ')[-1]
        found += [last, *(readable(last) if str(v).lower().startswith('basic ') else [])]
    found = [s for s in found if isinstance(s, str) and len(s) >= 8]
    secret.update(found + [urllib.parse.quote(s, safe='') for s in found] + [urllib.parse.unquote(s) for s in found])


CHANGED = 'The video file was changed during the upload.'


def stamp(path):
    st = os.stat(path)
    return [st.st_size, st.st_mtime_ns]


class Film:
    """A file that is opened once and sent from there. Its last piece is given out only when the whole is what the owner said yes to (want, a sha256),
    so that a file replaced at any moment before or during the sending never becomes a video."""
    def __init__(self, path, want=None, was=None):
        try:
            self.path, self.f = path, open(path, 'rb')
        except OSError as e:
            raise Stop(f'The file is not there: {path} ({e.strerror})')
        self.stamp, self.want = stamp(self.f.fileno()), want
        self.size, self.at, self.sum = self.stamp[0], 0, hashlib.sha256()
        if was and was != self.stamp:
            self.f.close()
            raise Stop(CHANGED)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.f.close()

    def check(self):
        try:
            if stamp(self.f.fileno()) == self.stamp == stamp(self.path):
                return
        except OSError:
            pass
        raise Stop(CHANGED)

    def read(self, pos, n):
        """The piece at pos. What stands before it is counted into the sum too, also when an earlier try had sent it."""
        if pos < self.at:
            self.at, self.sum = 0, hashlib.sha256()
        self.f.seek(self.at)
        while self.at < pos:
            b = self.f.read(min(1 << 20, pos - self.at))
            if not b:
                raise Stop(CHANGED)
            self.sum.update(b)
            self.at += len(b)
        b = self.f.read(min(n, self.size - pos))
        self.sum.update(b)
        self.at += len(b)
        self.check()
        if not b or self.at >= self.size and self.want and self.sum.hexdigest() != self.want:
            raise Stop(CHANGED)
        return b

    def __iter__(self):
        while self.at < self.size:
            yield self.read(self.at, 1 << 20)


def keep_out(path, store):
    """The tool's own folder, with the keys, is closed to every step, whatever way the path takes there."""
    for home in (Path(store).parent, Path(__file__).resolve().parent / 'private'):
        try:
            ours = home.stat()
        except OSError:
            continue
        real = Path(path).expanduser().resolve()
        for p in (real, *real.parents):
            try:
                if os.path.samestat(p.stat(), ours):
                    raise Stop('This is in the folder of the tool\'s own keys. No step may use it.')
            except (OSError, ValueError):
                pass
        try:
            st = real.stat()
        except (OSError, ValueError):
            continue
        if st.st_nlink > 1 and real.is_file() and any(os.path.samestat(f.stat(), st) for f in home.rglob('*') if f.is_file()):  # a second name of the same file
            raise Stop('This is one of the tool\'s own files. No step may use it.')


def matching(folder, pattern):
    """The files of a folder, whatever capital letters their names have: clip.MP4 is a film on every system."""
    loose = re.sub(r'\[[^\]]*\]|\w', lambda m: f'[{m[0].lower()}{m[0].upper()}]' if len(m[0]) == 1 and len(m[0].lower() + m[0].upper()) == 2 and m[0].lower() != m[0].upper() else m[0], pattern)
    return sorted(Path(folder).glob(loose))


def details_of(path):
    """The file with the details beside a film. Windows makes no difference between .json and .JSON, so the others do not either."""
    return next((p for p in map(path.with_suffix, ('.json', '.JSON', '.Json')) if p.is_file()), path.with_suffix('.json'))


def passed_over(folder, taken):
    """Names of files that no flow takes, without those that belong to a film or to the system."""
    stems = {p.stem for p in taken}
    return sorted(f.name for f in Path(folder).iterdir() if f not in taken and f.is_file() and not f.name.startswith(('.', '~$')) and f.name.lower() not in ('thumbs.db', 'desktop.ini')
                  and f.suffix.lower() not in ('.json', '.jpg', '.jpeg', '.png', '.part', '.tmp', '.crdownload', '.download')
                  and not (f.suffix.lower() == '.txt' and (f.stem in stems or Path(f.stem).stem in stems)))


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a):
        return None  # YouTube answers 308 for "send more"; a token must never follow a redirect either


class NoDoor(OSError):
    """There was no connection yet, so nothing was sent."""


def careful(kind):
    class Connection(kind):
        def connect(self):
            try:
                super().connect()
            except OSError as e:
                raise NoDoor(str(e)) from e
    return Connection


class Http(urllib.request.HTTPHandler):
    def http_open(self, req):
        return self.do_open(careful(http.client.HTTPConnection), req)


class Https(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(careful(http.client.HTTPSConnection), req)


opener = urllib.request.build_opener(NoRedirect, Http, Https)


def call(method, url, body=None, headers=None, timeout=120):
    """(status, headers, bytes) for every answer; Later when there is no answer."""
    try:
        with opener.open(urllib.request.Request(url, body, headers or {}, method=method), timeout=timeout) as r:
            return r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        try:
            return e.code, e.headers, e.read()
        except (OSError, http.client.HTTPException):
            raise Later(f'{e.code}, and the answer was cut short', arrived=not 400 <= e.code < 500)
    except (http.client.InvalidURL, ValueError):
        raise Stop('The address is not valid.')  # it may hold a key, so it is not shown
    except (OSError, http.client.HTTPException) as e:
        why = getattr(e, 'reason', e)
        raise Later(f'No connection: {why}', arrived=not isinstance(why, NoDoor))


def refused(status, data):
    """Did the server surely not do it? Not after 408, and some apps answer "400, please try again" to what they have taken."""
    try:
        e = json.loads(data)['error']
        unclear = e.get('code') in (1, 2) or e.get('is_transient')  # Meta
    except (ValueError, KeyError, TypeError, AttributeError):
        unclear = False
    return 400 <= status < 500 and status != 408 and not unclear


def send_once(mem, keep, method, url, body, heads, timeout=120, repeat=False):
    """For whatever must not happen twice. A mark is written down first, and goes only when surely nothing arrived."""
    def clear():
        mem.pop('sending', None)
        keep(mem)
    look = 'It may have arrived already. Look there before sending it again.'
    if mem.get('sending') and not repeat:
        raise Stop('The connection broke. ' + look)
    mem['sending'] = True
    keep(mem)
    try:
        s, h, d = call(method, url, body, heads, timeout)
    except Later as e:
        if e.arrived and not repeat:
            raise Stop(f'{e}. {look}')
        clear()
        raise
    except Stop:
        clear()
        raise
    if s < 300:
        return d
    if not refused(s, d) and not repeat:
        raise Stop(f'The answer was {s}. {look}')
    clear()
    explain(s, d)


# ---- what an address does, read as loosely as a server may read it

PUBLIC = ('facebook.com', 'fb.com', 'instagram.com', 'threads.net', 'threads.com', 'youtube.com', 'youtube.googleapis.com', 'x.com', 'twitter.com', 'tiktok.com', 'tiktokapis.com',
          'linkedin.com', 'pinterest.com', 'reddit.com', 'tumblr.com', 'bsky.social', 'bsky.app', 'snapchat.com', 'vimeo.com', 'dailymotion.com', 'medium.com', 'wordpress.com', 'blogger.com')


# a GET is trusted to be only reading where we know the app; a webhook does its work on GET too
KNOWN = ('googleapis.com', 'api.telegram.org', 'slack.com', 'api.notion.com', 'api.airtable.com', 'api.github.com', 'myshopify.com', 'graph.facebook.com', 'graph.instagram.com',
         re.sub(r'.*//|:.*', '', GOOGLE))


def plain(text):
    while (new := urllib.parse.unquote(text)) != text:
        text = new
    return text.casefold()


def parts(url):
    """Host, path and query without capitals and percent signs."""
    try:
        u = urllib.parse.urlsplit(url)
        return plain(u.hostname or '').rstrip('.'), plain(u.path), plain(u.query)
    except ValueError:
        return '', '', ''


def public_place(url):
    """A channel, a page, or an address that cannot be read for sure."""
    host, path, _ = parts(url)
    return (not re.fullmatch(r'[a-z0-9.-]+', host) or any(('.' + host).endswith('.' + h) for h in PUBLIC)
            or (host.endswith('googleapis.com') and bool(re.search('youtube|blogger|batch', path))))


def known_app(url):
    host, path, _ = parts(url)
    return any(('.' + host).endswith('.' + h) for h in KNOWN) or path.startswith('/wp-json/wp/v2/')


def only_reads(method, url, p):
    """Known to change nothing, so it may go without a yes and may be repeated."""
    host, path, query = parts(url)
    last = path.rstrip('/').rsplit('/', 1)[-1]
    if host == 'api.notion.com' and method == 'POST':
        return last in ('query', 'search')
    if method not in ('GET', 'HEAD') or any(k in p for k in ('json', 'form', 'file')) or re.search(r'[?&;][^=&;]*method', f'{path}?{query}'):
        return False  # Facebook and WordPress take ?method=post as a post
    if host == 'api.telegram.org':  # Telegram and Slack also send on GET
        return last.startswith('get')
    if host == 'slack.com':
        return bool(re.search(r'\.(list|info|history|replies|members|test|lookupbyemail|get\w*)$', last))
    return known_app(url) and not re.search('send|publish|create|delete|remove', last)


def explain(status, data):
    """Turn an error answer into Later or Stop."""
    try:
        err = json.loads(data)['error']
        text = err if isinstance(err, str) else err.get('message', '')
        reason = '' if isinstance(err, str) else ((err.get('errors') or [{}])[0].get('reason') or '')
    except (ValueError, KeyError, TypeError, AttributeError):
        text, reason = data[:200].decode('utf-8', 'replace'), ''
    reason = str(reason)
    text = hide(f'{status} {reason} {text}'.strip())
    if reason in ('quotaExceeded', 'uploadLimitExceeded', 'dailyLimitExceeded'):
        raise Later("Today's limit is used up. " + text, 6 * 60)
    if status in (408, 429) or status >= 500 or 'ateLimitExceeded' in reason:
        raise Later(text)
    raise Stop(text)


# ---- saved sign-ins: one file each, readable by the owner only, never in git

def load(store, name):
    f = Path(store) / f'{name}.json'
    if not f.exists():
        raise Stop(f'"{name}" is not connected. Connect it on the tool\'s page.')
    try:
        acc = json.loads(f.read_text('utf-8'))
        if isinstance(acc, dict):
            remember(acc)
            return acc
    except ValueError:
        pass
    raise Stop(f'The saved sign-in "{name}" is broken. Connect it again.')


def save(store, name, data):
    store = Path(store)
    store.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = store / f'{name}.{secrets.token_hex(4)}.tmp'
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w', encoding='utf-8') as f:
        json.dump(data, f)
    os.replace(tmp, store / f'{name}.json')


def token_call(url, fields):
    s, _, d = call('POST', url, urllib.parse.urlencode(fields).encode(), {'Content-Type': 'application/x-www-form-urlencoded', 'Accept': 'application/json'})
    if s != 200:
        if b'invalid_grant' in d:
            raise Stop('The app has ended this sign-in. Connect it again, then press "try again".')
        explain(s, d)
    d = json.loads(d)
    if 'access_token' not in d:
        raise Stop('The app gave no access: ' + str(d.get('error', '')))
    remember({'token': d['access_token'], 'refresh_token': d.get('refresh_token')})
    return d


turns = collections.defaultdict(threading.Lock)


def fresh(store, name):
    """A short-lived key from the saved lasting one."""
    with turns[name]:  # some apps give a new lasting key each time, so one at a time
        acc = load(store, name)
        if not all(acc.get(k) for k in ('client_id', 'client_secret', 'refresh_token')):
            raise Stop(f'The saved sign-in "{name}" is broken. Connect it again.')
        t = token_call(acc.get('token_url') or TOKEN, {'client_id': acc['client_id'], 'client_secret': acc['client_secret'], 'refresh_token': acc['refresh_token'], 'grant_type': 'refresh_token'})
        if t.get('refresh_token', acc['refresh_token']) != acc['refresh_token']:
            save(store, name, {**acc, 'refresh_token': t['refresh_token']})
        return t['access_token']


def google_client(text):
    try:
        c = json.loads(text)['installed']
        return {'client_id': c['client_id'], 'client_secret': c['client_secret']}
    except (ValueError, KeyError, TypeError):
        raise Stop('This is not the client file of a Google "Desktop app".')


def sign_in(c):
    """(page to open, function that waits for the sign-in and returns the keys). c: client_id, client_secret, scopes, and for other apps auth_url and token_url."""
    state, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(64)
    got = {}

    class Back(BaseHTTPRequestHandler):
        timeout = 10  # browsers open spare connections that say nothing

        def do_GET(self):
            q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(self.path).query))
            ok = secrets.compare_digest(q.get('state', '').encode(), state.encode())
            if ok:
                got.update(q)
            self.send_response(200 if ok else 400)
            self.send_header('Content-Type', 'text/plain; charset=utf-8')
            self.end_headers()
            self.wfile.write(('হয়ে গেছে। এই পাতা বন্ধ করে দিন।' if ok else 'Not from this sign-in.').encode())

        def log_message(self, *a):
            pass

    try:  # Google takes any port; other apps want the address written down beforehand
        srv = ThreadingHTTPServer(('127.0.0.1', 8771 if c.get('auth_url') else 0), Back)
    except OSError:
        raise Stop('Another sign-in is still open. Finish it, or wait ten minutes.')
    srv.timeout = 0.5
    back = f'http://127.0.0.1:{srv.server_port}/'
    url = (c.get('auth_url') or 'https://accounts.google.com/o/oauth2/v2/auth') + '?' + urllib.parse.urlencode({
        'client_id': c['client_id'], 'redirect_uri': back, 'response_type': 'code', 'scope': c['scopes'], 'access_type': 'offline', 'prompt': 'consent',
        'state': state, 'code_challenge_method': 'S256',
        'code_challenge': base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()})

    def wait():
        end = time.monotonic() + 600
        try:
            while not got and time.monotonic() < end:
                srv.handle_request()
        finally:
            srv.server_close()
        if 'code' not in got:
            raise Stop('Sign-in was not finished. ' + got.get('error', ''))
        t = token_call(c.get('token_url') or TOKEN, {'client_id': c['client_id'], 'client_secret': c['client_secret'], 'code': got['code'], 'code_verifier': verifier,
                                                     'redirect_uri': back, 'grant_type': 'authorization_code'})
        if 'refresh_token' not in t:
            raise Stop('The app gave no lasting sign-in.')
        return t
    return url, wait


def web_address(text):
    u = urllib.parse.urlsplit(text)
    if u.scheme != 'https' or not u.hostname or u.username or u.query or u.fragment:
        raise Stop('The address must look like https://api.example.com/')
    return text.rstrip('/') + '/'


def connect(store, app, name, f):
    """Connect one app. Returns None when done, or (page to open, function that finishes)."""
    if not re.fullmatch(r'[\w-]{1,40}', name):
        raise Stop('The name may have letters, numbers, - and _ only.')
    f = {k: str(v).strip() for k, v in f.items()}
    for k in app['ask']:
        if not f.get(k):
            raise Stop(f'{k} is missing')
        if k != 'client' and re.search(r'[\r\n]', f[k]):
            raise Stop(f'{k} must be one line')
    kind = app['kind']
    remember(f)
    if kind in ('facebook', 'instagram'):
        import meta  # it needs this file itself
        return save(store, name, meta.connect(kind, f))
    if kind in ('youtube', 'google', 'signin'):
        c = {'client_id': f['client_id'], 'client_secret': f['client_secret'], 'auth_url': web_address(f['auth_url']).rstrip('/'), 'token_url': web_address(f['token_url']).rstrip('/'),
             'scopes': f['scopes']} if kind == 'signin' else {**google_client(f['client']), 'scopes': SCOPES if kind == 'youtube' else app['scopes']}
        base = web_address(f['address']) if kind == 'signin' else app.get('base')
        url, wait = sign_in(c)

        def finish():
            t = wait()
            if kind != 'signin' and 'scope' in t and set(c['scopes'].split()) - set(str(t['scope']).split()):  # Google lets people leave boxes unticked
                raise Stop('Google did not get every permission. Sign in again and tick every box.')
            data = {'kind': kind, 'client_id': c['client_id'], 'client_secret': c['client_secret'], 'refresh_token': t['refresh_token'], 'base': base}
            if c.get('token_url'):
                data['token_url'] = c['token_url']
            if kind == 'youtube':
                data['channel'], data['title'] = my_channel(t['access_token'])
            save(store, name, data)
        return url, finish
    site = f.get('site', '')
    if 'site' in app['ask'] and not re.fullmatch(r'[a-z0-9.-]+\.[a-z]{2,}', site):
        raise Stop('The site must look like myshop.example.com')
    base = web_address(f['address']) if 'address' in app['ask'] else app['base'].replace('{site}', site).replace('{key}', urllib.parse.quote(f.get('key', ''), safe=':'))
    heads = dict(app.get('headers', {}))
    if kind == 'basic':
        heads['Authorization'] = 'Basic ' + base64.b64encode(f'{f["user"]}:{f["key"]}'.encode()).decode()
    elif kind == 'key':
        head = f.get('header') or app.get('header', 'Authorization')
        if not re.fullmatch(r'[A-Za-z0-9-]+', head):
            raise Stop('The header name is not valid.')
        before = app.get('before', 'Bearer ') if head == 'Authorization' else ''
        heads[head] = before + f['key']
    save(store, name, {'kind': 'app', 'base': base, 'headers': heads})


def multipart(fields, field, path, want=None):
    """(body, headers) that send a large file without loading it into memory. want: see Film."""
    edge = secrets.token_hex(16)
    clean = re.sub(r'[^\w.-]', '_', path.name, flags=re.ASCII)
    head = b''.join(f'--{edge}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in fields.items())
    head += f'--{edge}\r\nContent-Disposition: form-data; name="{field}"; filename="{clean}"\r\nContent-Type: {mimetypes.guess_type(path.name)[0] or "application/octet-stream"}\r\n\r\n'.encode()
    tail = f'\r\n--{edge}--\r\n'.encode()

    was = stamp(path)

    def body():
        yield head
        with Film(path, want, was) as film:
            yield from film
            film.check()  # without its tail the request is not whole, and nothing comes of it
        yield tail
    return body(), {'Content-Type': 'multipart/form-data; boundary=' + edge, 'Content-Length': str(len(head) + was[0] + len(tail))}


def app_request(acc, p):
    """(method, address) of an app step."""
    if not acc.get('base'):
        raise Stop('This connection has its own step: youtube_upload, facebook_video or instagram_reel.')
    path = str(p.get('path', '')).lstrip('/')
    if '..' in plain(path) or re.search(r'[\s\\#]', path):
        raise Stop('The path is not valid.')
    url = acc['base'] + path
    if p.get('query'):
        url += ('&' if '?' in url else '?') + urllib.parse.urlencode(p['query'])
    return str(p.get('method', 'GET')).upper(), url


def more_pages(out, heads, url):
    """Does the app say that there are more results than it gave? None when it does not say."""
    if 'rel="next"' in str(heads.get('Link') or ''):
        return True
    if parts(url)[0] == 'api.github.com' or heads.get('X-WP-TotalPages'):
        return False
    if isinstance(out, dict):
        inner = out.get('response_metadata')  # Slack
        for d in (out, inner if isinstance(inner, dict) else {}):
            for k in ('has_more', 'next_cursor', 'nextPageToken', 'offset', 'next'):  # Notion, Google, Airtable and others
                if d.get(k):
                    return True
                if k in d:
                    return False
        if parts(url)[0] == 'api.airtable.com' or parts(url)[0].endswith('googleapis.com'):  # they leave the word out at the end
            return False
    return None


def app_call(p, mem, keep, store, must_read=False):
    """One request to a connected app. Its key goes only to the address that was connected."""
    acc = load(store, p['account'])
    method, url = app_request(acc, p)
    reads = only_reads(method, url, p)
    if must_read and not reads and not (p.get('reads') is True and method == 'GET' and not known_app(url) and not public_place(url)):
        raise Stop('"when" may only read from an app, and this request is not known to be reading. If you are sure that it only reads, put "reads": true beside the path.')
    reads = reads or must_read
    heads = dict(acc.get('headers', {}))
    if acc.get('refresh_token'):
        heads['Authorization'] = 'Bearer ' + fresh(store, p['account'])
    body = None
    if p.get('file'):
        f = Path(p['file'])
        keep_out(f, store)
        if not f.is_file():
            raise Stop(f'The file is not there: {f}')
        body, more = multipart(p.get('form') or {}, p.get('file_field', 'file'), f, mem.get('film'))
        heads.update(more)
    elif p.get('form'):
        body, heads['Content-Type'] = urllib.parse.urlencode(p['form']).encode(), 'application/x-www-form-urlencoded'
    elif 'json' in p:
        body, heads['Content-Type'] = json.dumps(p['json']).encode(), 'application/json'
    pages = None
    if reads:
        s, pages, d = call(method, url, body, heads)
        if s >= 300:
            explain(s, d)
    else:
        d = send_once(mem, keep, method, url, body, heads, 1800 if p.get('file') else 120)
    try:
        out = json.loads(d) if d else {}
    except ValueError:
        return {'text': d[:2000].decode('utf-8', 'replace')}
    if isinstance(out, dict) and out.get('ok') is False:  # Slack says "200, but no"
        mem.pop('sending', None)
        keep(mem)
        raise Stop('The app refused: ' + str(out.get('error', '')))
    return {'answer': out, 'more': more_pages(out, pages, url)} if must_read else {'answer': out}


def my_channel(token):
    s, _, d = call('GET', GOOGLE + '/youtube/v3/channels?part=snippet&mine=true', headers={'Authorization': 'Bearer ' + token})
    if s != 200:
        explain(s, d)
    items = json.loads(d).get('items') or []
    if len(items) != 1:
        raise Stop('This sign-in has no YouTube channel.')
    return items[0]['id'], items[0]['snippet']['title']


def check_video(p):
    """Everything that can be found wrong before sending a single byte."""
    bad = []
    for k in ('account', 'channel', 'video', 'title'):
        if not isinstance(p.get(k), str) or not p[k].strip():
            bad.append(f'{k} is missing')
    title, text = str(p.get('title', '')), str(p.get('description', ''))
    if re.search('[\ud800-\udfff]', json.dumps([title, text, p.get('tags')], ensure_ascii=False)):
        bad.append('the title, description or tags have half an emoji or a broken letter')
        title = text = ''
    if len(title) > 100 or '<' in title or '>' in title:
        bad.append('the title is over 100 letters or has < or >')
    if len(text.encode()) > 5000 or '<' in text or '>' in text:
        bad.append('the description is over 5000 bytes or has < or >')
    if sum(len(t) + 3 for t in p.get('tags') or []) > 500:
        bad.append('the tags are over 500 letters')
    for k in ('made_for_kids', 'realistic_ai'):
        if not isinstance(p.get(k), bool):
            bad.append(f'{k} must be answered true or false')
    if p.get('privacy', 'private') not in ('private', 'unlisted', 'public'):
        bad.append('privacy must be private, unlisted or public')
    v = Path(str(p.get('video', '')))
    if not v.is_file() or not v.stat().st_size:
        bad.append(f'the video is not there: {v}')
    if p.get('thumbnail'):
        t = Path(p['thumbnail'])
        if not t.is_file() or t.stat().st_size > 2 * 1024 * 1024 or t.suffix.lower() not in ('.jpg', '.jpeg', '.png'):
            bad.append('the thumbnail must be a jpg or png under 2 MB')
    if p.get('publish_at'):
        try:
            at = datetime.fromisoformat(p['publish_at'])
            if at.tzinfo is None:
                bad.append('publish_at needs a time zone, such as 2027-01-05T07:00:00+05:30')
            elif at < datetime.now(timezone.utc) + timedelta(minutes=5):
                bad.append('publish_at has passed or is too near')
        except ValueError:
            bad.append('publish_at is not a date and time')
        if p.get('privacy', 'private') != 'private':
            bad.append('a planned video must be private until its time')
    if bad:
        raise Stop('; '.join(bad))


def upload_address(url):
    """Google names the address for the pieces. The key goes along, so it must be Google's own."""
    if not (GOOGLE.startswith('http:') and url.startswith(GOOGLE + '/') or re.match(r'https://([a-z0-9-]+\.)*googleapis\.com(:443)?/', url)):
        raise Stop('The address for the upload is not one of Google. Nothing was sent there.')
    return url


PLACES = {'youtube_upload': ('channel', 'channel'), 'facebook_video': ('page', 'page'), 'instagram_reel': ('instagram', 'Instagram account')}


def right_place(do, p, store):
    """Seen without a network: does the number in the flow belong to the connected account?"""
    k, word = PLACES[do]
    acc = load(store, str(p.get('account')))
    if acc.get(k) and acc[k] != p.get(k):  # without one it is asked at the app itself
        raise Stop(f'Wrong {word}: the flow says {p.get(k)}, but {p.get("account")} is {acc.get("title") or ""} ({acc[k]}). Nothing was sent.')


def youtube_upload(p, mem, keep, store):
    """mem is what an earlier try remembered; keep(mem) writes it down before anything risky."""
    def enter():
        token = fresh(store, p['account'])
        real, title = my_channel(token)
        if real != p['channel']:
            raise Stop(f'Wrong channel: this sign-in is for {title} ({real}). Nothing was sent.')
        return {'Authorization': 'Bearer ' + token}

    for k in ('video', 'thumbnail'):
        if p.get(k):
            keep_out(p[k], store)
    if 'id' not in mem:
        if not mem.get('sent_all'):
            check_video(p)
        status = {'privacyStatus': p.get('privacy', 'private'), 'selfDeclaredMadeForKids': p['made_for_kids'], 'containsSyntheticMedia': p['realistic_ai']}
        if p.get('publish_at'):
            status['publishAt'] = datetime.fromisoformat(p['publish_at']).astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        about = {'snippet': {'title': p['title'], 'description': p.get('description', ''), 'tags': p.get('tags') or [], 'categoryId': str(p.get('category', 24))}, 'status': status}
        if p.get('language'):
            about['snippet']['defaultAudioLanguage'] = about['snippet']['defaultLanguage'] = p['language']
        about = json.dumps(about).encode()
        mark = hashlib.sha256(about).hexdigest()
        auth = enter()
        path, size = Path(p['video']), Path(p['video']).stat().st_size
        if mem.get('size') not in (None, size):
            raise Stop('The video file changed during the upload. Look at the channel before sending it again.')
        if mem.get('about') != mark and not mem.get('sent_all'):
            mem.pop('url', None)  # the title or text was corrected; a half upload never becomes a video
        pos = 0
        if 'url' in mem:
            s, h, d = call('PUT', upload_address(mem['url']), b'', {**auth, 'Content-Range': f'bytes */{size}'})
            if s in (200, 201):
                mem['id'] = json.loads(d)['id']
            elif s == 308:
                pos = int(h['Range'].split('-')[1]) + 1 if h.get('Range') else 0
                if pos >= size:
                    raise Later('YouTube has the whole video and is still working on it.')
                if mem.get('about') != mark:  # corrected after the last piece broke off; a half upload never becomes a video
                    check_video(p)
                    for k in ('url', 'sent_all', 'about', 'size'):
                        mem.pop(k, None)
                    keep(mem)
                    pos = 0
            elif s in (404, 410):
                if mem.get('sent_all'):
                    raise Stop('YouTube no longer knows this upload, but the whole video had been sent. Look at the channel before sending it again.')
                mem.pop('url')
            else:
                explain(s, d)
        if 'id' not in mem and 'url' not in mem:
            s, h, d = call('POST', GOOGLE + '/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status', about,
                           {**auth, 'Content-Type': 'application/json; charset=utf-8', 'X-Upload-Content-Length': str(size), 'X-Upload-Content-Type': 'video/*'})
            if s != 200 or not h.get('Location'):
                explain(s, d)
            mem.update(url=upload_address(h['Location']), size=size, about=mark)
            keep(mem)
        renewed = False
        with Film(path, mem.get('film')) as film:
            while 'id' not in mem:
                try:
                    if film.size != size:
                        raise Stop(CHANGED)
                    part = film.read(pos, CHUNK)
                except Stop:  # before the last piece it is no video yet
                    if not mem.get('sent_all'):
                        mem.pop('url', None)
                        keep(mem)
                    raise Stop(CHANGED + ' Look at the channel before sending it again.')
                if pos + len(part) >= size and not mem.get('sent_all'):
                    mem['sent_all'] = True
                    keep(mem)
                s, h, d = call('PUT', mem['url'], part, {**auth, 'Content-Range': f'bytes {pos}-{pos + len(part) - 1}/{size}'}, 600)
                if s in (200, 201):
                    mem['id'] = json.loads(d)['id']
                elif s == 308:
                    new = int(h['Range'].split('-')[1]) + 1 if h.get('Range') else 0
                    if new <= pos:
                        raise Later('YouTube did not take the last piece.')
                    pos, renewed = new, False
                elif s == 401 and not renewed:  # the key lives for an hour; the same piece goes again with a new one
                    auth, renewed = enter(), True
                else:
                    explain(s, d)
        keep(mem)
    if p.get('thumbnail') and not mem.get('thumb'):
        try:
            pic = Path(p['thumbnail'])
            if not pic.is_file():
                raise Stop('the picture is not there')
            data = pic.read_bytes()
            if mem.get('pic') and hashlib.sha256(data).hexdigest() != mem['pic']:
                raise Changed('The picture was changed in the meantime.')
            s, _, d = call('POST', GOOGLE + '/upload/youtube/v3/thumbnails/set?uploadType=media&videoId=' + urllib.parse.quote(mem['id']), data,
                           {**enter(), 'Content-Type': mimetypes.guess_type(pic.name)[0] or 'image/jpeg'})
            if s != 200:
                explain(s, d)
        except Stop as e:
            raise Stop(f'The video is on YouTube ({mem["id"]}), but the thumbnail is not: {e}')
        mem['thumb'] = True
        keep(mem)
    return {'id': mem['id'], 'link': 'https://youtu.be/' + mem['id']}
