"""The apps that the tool talks to: YouTube, a Facebook page, and any app with a web API. Standard library only."""
import base64, hashlib, http.client, json, mimetypes, os, re, secrets, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

GOOGLE = os.environ.get('AUTO_GOOGLE', 'https://www.googleapis.com')
TOKEN = os.environ.get('AUTO_TOKEN', 'https://oauth2.googleapis.com/token')
META = os.environ.get('AUTO_META', 'https://graph-video.facebook.com/v25.0')
CHUNK = int(os.environ.get('AUTO_CHUNK', 8 << 20))  # YouTube wants multiples of 256 KB
SCOPES = 'https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly'


class Later(Exception):
    """Something passing, such as no network. Try again."""
    def __init__(self, text, minutes=None):
        super().__init__(text)
        self.minutes = minutes


class Stop(Exception):
    """Trying again will not help, or could send the same thing twice."""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a):
        return None  # YouTube answers 308 for "send more"; a token must never follow a redirect either


opener = urllib.request.build_opener(NoRedirect)


def call(method, url, body=None, headers=None, timeout=120):
    """(status, headers, bytes) for every answer; Later when there is no answer."""
    try:
        with opener.open(urllib.request.Request(url, body, headers or {}, method=method), timeout=timeout) as r:
            return r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()
    except (OSError, http.client.HTTPException) as e:
        raise Later(f'No connection: {getattr(e, "reason", e)}')


def explain(status, data):
    """Turn an error answer into Later or Stop."""
    try:
        err = json.loads(data)['error']
        text = err if isinstance(err, str) else err.get('message', '')
        reason = '' if isinstance(err, str) else ((err.get('errors') or [{}])[0].get('reason') or '')
    except (ValueError, KeyError, TypeError, AttributeError):
        text, reason = data[:200].decode('utf-8', 'replace'), ''
    text = f'{status} {reason} {text}'.strip()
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
    return json.loads(f.read_text('utf-8'))


def save(store, name, data):
    store = Path(store)
    store.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = store / f'{name}.tmp'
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
    return d


def fresh(store, name, acc):
    """A short-lived key from the saved lasting one."""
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
        srv = HTTPServer(('127.0.0.1', 8771 if c.get('auth_url') else 0), Back)
    except OSError:
        raise Stop('Another sign-in is still open. Finish it, or wait ten minutes.')
    srv.timeout = 5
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
    if kind == 'facebook':
        if not f['page'].isdigit():
            raise Stop('The page number has digits only.')
        return save(store, name, {'kind': 'facebook', 'page': f['page'], 'token': f['key']})
    if kind in ('youtube', 'google', 'signin'):
        c = {'client_id': f['client_id'], 'client_secret': f['client_secret'], 'auth_url': web_address(f['auth_url']).rstrip('/'), 'token_url': web_address(f['token_url']).rstrip('/'),
             'scopes': f['scopes']} if kind == 'signin' else {**google_client(f['client']), 'scopes': SCOPES if kind == 'youtube' else app['scopes']}
        base = web_address(f['address']) if kind == 'signin' else app.get('base')
        url, wait = sign_in(c)

        def finish():
            t = wait()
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


def multipart(fields, field, path):
    """(body, headers) that send a large file without loading it into memory."""
    edge = secrets.token_hex(16)
    clean = re.sub(r'[^\w.-]', '_', path.name, flags=re.ASCII)
    head = b''.join(f'--{edge}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in fields.items())
    head += f'--{edge}\r\nContent-Disposition: form-data; name="{field}"; filename="{clean}"\r\nContent-Type: {mimetypes.guess_type(path.name)[0] or "application/octet-stream"}\r\n\r\n'.encode()
    tail = f'\r\n--{edge}--\r\n'.encode()

    def body():
        yield head
        with open(path, 'rb') as f:
            while b := f.read(1 << 20):
                yield b
        yield tail
    return body(), {'Content-Type': 'multipart/form-data; boundary=' + edge, 'Content-Length': str(len(head) + path.stat().st_size + len(tail))}


def app_call(p, mem, keep, store):
    """One request to a connected app. Its key goes only to the address that was connected."""
    acc = load(store, p['account'])
    if not acc.get('base'):
        raise Stop('This connection has its own step: youtube_upload or facebook_video.')
    method, path = str(p.get('method', 'GET')).upper(), str(p.get('path', '')).lstrip('/')
    if '..' in path or re.search(r'[\s\\#]', path):
        raise Stop('The path is not valid.')
    if mem.get('sending'):
        raise Stop('The connection broke, so the app may have done this already. Look there before sending it again.')
    url = acc['base'] + path
    if p.get('query'):
        url += ('&' if '?' in url else '?') + urllib.parse.urlencode(p['query'])
    heads = dict(acc.get('headers', {}))
    if acc.get('refresh_token'):
        heads['Authorization'] = 'Bearer ' + fresh(store, p['account'], acc)
    body = None
    if p.get('file'):
        f = Path(p['file'])
        if not f.is_file():
            raise Stop(f'The file is not there: {f}')
        body, more = multipart(p.get('form') or {}, p.get('file_field', 'file'), f)
        heads.update(more)
    elif p.get('form'):
        body, heads['Content-Type'] = urllib.parse.urlencode(p['form']).encode(), 'application/x-www-form-urlencoded'
    elif 'json' in p:
        body, heads['Content-Type'] = json.dumps(p['json'], ensure_ascii=False).encode(), 'application/json'
    if method != 'GET':
        mem['sending'] = True
        keep(mem)
    try:
        s, _, d = call(method, url, body, heads, 1800 if p.get('file') else 120)
    except Later as e:
        if method == 'GET':
            raise
        raise Stop(f'{e}. The app may have done this already. Look there before sending it again.')
    if s >= 300:
        if method != 'GET' and s >= 500:
            raise Stop(f'The app answered {s}. Look there before sending it again.')
        mem.pop('sending', None)
        keep(mem)
        explain(s, d)
    try:
        out = json.loads(d) if d else {}
    except ValueError:
        return {'text': d[:2000].decode('utf-8', 'replace')}
    if isinstance(out, dict) and out.get('ok') is False:  # Slack says "200, but no"
        mem.pop('sending', None)
        keep(mem)
        raise Stop('The app refused: ' + str(out.get('error', '')))
    return {'answer': out}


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


def youtube_upload(p, mem, keep, store):
    """mem is what an earlier try remembered; keep(mem) writes it down before anything risky."""
    if 'id' not in mem:
        if not mem.get('sent_all'):
            check_video(p)
        acc = load(store, p['account'])
        token = fresh(store, p['account'], acc)
        auth = {'Authorization': 'Bearer ' + token}
        real, title = my_channel(token)
        if real != p['channel']:
            raise Stop(f'Wrong channel: this sign-in is for {title} ({real}). Nothing was sent.')
        path, size = Path(p['video']), Path(p['video']).stat().st_size
        if mem.get('size') not in (None, size):
            raise Stop('The video file changed during the upload. Look at the channel before sending it again.')
        pos = 0
        if 'url' in mem:
            s, h, d = call('PUT', mem['url'], b'', {**auth, 'Content-Range': f'bytes */{size}'})
            if s in (200, 201):
                mem['id'] = json.loads(d)['id']
            elif s == 308:
                pos = int(h['Range'].split('-')[1]) + 1 if h.get('Range') else 0
            elif s in (404, 410):
                if mem.get('sent_all'):
                    raise Stop('YouTube no longer knows this upload, but the whole video had been sent. Look at the channel before sending it again.')
                mem.pop('url')
            else:
                explain(s, d)
        if 'url' not in mem:
            status = {'privacyStatus': p.get('privacy', 'private'), 'selfDeclaredMadeForKids': p['made_for_kids'], 'containsSyntheticMedia': p['realistic_ai']}
            if p.get('publish_at'):
                status['publishAt'] = datetime.fromisoformat(p['publish_at']).astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
            body = {'snippet': {'title': p['title'], 'description': p.get('description', ''), 'tags': p.get('tags') or [], 'categoryId': str(p.get('category', 24))}, 'status': status}
            if p.get('language'):
                body['snippet']['defaultAudioLanguage'] = body['snippet']['defaultLanguage'] = p['language']
            s, h, d = call('POST', GOOGLE + '/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status', json.dumps(body).encode(),
                           {**auth, 'Content-Type': 'application/json; charset=utf-8', 'X-Upload-Content-Length': str(size), 'X-Upload-Content-Type': 'video/*'})
            if s != 200 or not h.get('Location'):
                explain(s, d)
            mem.update(url=h['Location'], size=size)
            keep(mem)
        with open(path, 'rb') as f:
            while 'id' not in mem:
                f.seek(pos)
                part = f.read(CHUNK)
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
                    pos = new
                else:
                    explain(s, d)
        keep(mem)
    if p.get('thumbnail') and not mem.get('thumb'):
        acc = load(store, p['account'])
        token = fresh(store, p['account'], acc)
        s, _, d = call('POST', GOOGLE + '/upload/youtube/v3/thumbnails/set?uploadType=media&videoId=' + urllib.parse.quote(mem['id']), Path(p['thumbnail']).read_bytes(),
                       {'Authorization': 'Bearer ' + token, 'Content-Type': mimetypes.guess_type(p['thumbnail'])[0]})
        if s != 200:
            try:
                explain(s, d)
            except Stop as e:
                raise Stop(f'The video is on YouTube ({mem["id"]}), but the thumbnail was refused: {e}')
        mem['thumb'] = True
        keep(mem)
    return {'id': mem['id'], 'link': 'https://youtu.be/' + mem['id']}


def facebook_video(p, mem, keep, store):
    if mem.get('sending'):
        raise Stop('The connection broke while the video was going to Facebook, so it may be there already. Look at the page before sending it again.')
    path = Path(p['video'])
    if not path.is_file() or not 0 < path.stat().st_size < 1 << 30:
        raise Stop('The video is not there, or is over 1 GB.')
    acc = load(store, p['account'])
    if acc['page'] != p.get('page'):
        raise Stop('Wrong page. Nothing was sent.')
    body, heads = multipart({'access_token': acc['token'], 'description': p.get('description', ''), 'title': p.get('title', ''), 'published': 'true' if p.get('published') else 'false'}, 'source', path)
    mem['sending'] = True
    keep(mem)
    try:
        s, _, d = call('POST', f'{META}/{p["page"]}/videos', body, heads, 1800)
    except Later as e:
        raise Stop(f'{e}. The video may be on the page already. Look there before sending it again.')
    if s != 200:
        if s < 500:  # refused, so it is not there
            mem.pop('sending')
            keep(mem)
            explain(s, d)
        raise Stop(f'Facebook answered {s}. Look at the page before sending the video again.')
    return {'id': json.loads(d)['id']}
