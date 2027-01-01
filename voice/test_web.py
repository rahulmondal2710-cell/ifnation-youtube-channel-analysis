"""Checks who may use the web page: python3 test_web.py   (makes no real speech, needs no models)"""
import json, socket, threading
from http.server import ThreadingHTTPServer

import numpy as np

import voice

made = []
voice.make = lambda text, *a: (made.append(text), (np.zeros(2400, 'f4'), []))[1]
srv = ThreadingHTTPServer(('127.0.0.1', 0), voice.Web)
threading.Thread(target=srv.serve_forever, daemon=True).start()
PORT = srv.server_port
HOST = f'127.0.0.1:{PORT}'
JSON = {'Content-Type': 'application/json'}


def ask(method, path, host=HOST, body=b'', **heads):
    """Sends exactly these headers. Returns the status and the body."""
    heads = {k.replace('_', '-'): v for k, v in heads.items()}
    lines = [f'{method} {path} HTTP/1.1'] + ([f'Host: {host}'] if host else []) + [f'{k}: {v}' for k, v in heads.items()]
    with socket.create_connection(('127.0.0.1', PORT), timeout=10) as s:
        s.sendall('\r\n'.join(lines + ['', '']).encode('latin-1') + body)
        data = b''
        while block := s.recv(65536):
            data += block
    head, _, rest = data.partition(b'\r\n\r\n')
    return int(head.split()[1]), rest


def speak(body, size=None, host=HOST, path='/speak', **heads):
    return ask('POST', path, host, body, **{'Content-Type': 'application/json', 'Content-Length': str(len(body)) if size is None else size, **heads})


fine = json.dumps({'text': 'Hello.', 'voice': 'en-man', 'speed': 1}).encode()
bad = 0


def check(name, got, want):
    global bad
    bad += got != want
    print('ok  ' if got == want else 'BAD ', name, got if got == want else f'{got}, not {want}')


code, page = ask('GET', '/')
check('page', code, 200)
check('all voices listed', all(f'value="{v}"'.encode() in page for v in voice.VOICES), True)
check('page by localhost', ask('GET', '/', f'localhost:{PORT}')[0], 200)
code, sound = speak(fine, Origin=f'http://{HOST}')
check('speak', (code, sound[:4]), (200, b'RIFF'))
check('speak by localhost', speak(fine, host=f'localhost:{PORT}', Origin=f'http://localhost:{PORT}')[0], 200)
empty = len(json.dumps({'text': ''}))
check('exactly 64 KB', speak(json.dumps({'text': 'a' * (65536 - empty)}).encode())[0], 200)
check('reached the voice', len(made), 3)

made.clear()
for host in ('evil.example', f'evil.example:{PORT}', f'127.0.0.1.evil.example:{PORT}', f'127.0.0.1:{PORT + 1}', '127.0.0.1', f'0.0.0.0:{PORT}', None):
    check(f'GET, Host {host}', ask('GET', '/', host)[0], 403)
    check(f'POST, Host {host}', speak(fine, host=host)[0], 403)
for origin in ('http://evil.example', f'http://evil.example:{PORT}', f'https://{HOST}', 'http://127.0.0.1:1', 'null'):
    check(f'GET, Origin {origin}', ask('GET', '/', Origin=origin)[0], 403)
    check(f'POST, Origin {origin}', speak(fine, Origin=origin)[0], 403)
for size in ('65537', '60000000', '9' * 5000, '-1', '+5', '1_0', 'x', '', '\u00b2'):  # only announced, not sent
    check(f'length {size[:12]!r}', speak(b'', size)[0], 400)
check('no length', ask('POST', '/speak', **JSON)[0], 400)
check('chunked', ask('POST', '/speak', **JSON, Transfer_Encoding='chunked')[0], 400)
check('not JSON type', speak(fine, Content_Type='text/plain')[0], 404)
for path in ('/../voice.py', '/voice.py', '/%2e%2e/voice.py', '/my_voices/', '/?x', f'http://{HOST}/', '/speak'):
    check(f'GET {path}', ask('GET', path)[0], 404)
for path in ('/', '/speak/', '/speak/../speak', '/speak?x'):
    check(f'POST {path}', speak(fine, path=path)[0], 404)
check('nothing refused reached the voice', len(made), 0)
check('POST //speak is the same as /speak', speak(fine, path='//speak')[0], 200)  # Python itself joins the slashes
print('All fine.' if not bad else f'{bad} went wrong.')
raise SystemExit(bool(bad))
