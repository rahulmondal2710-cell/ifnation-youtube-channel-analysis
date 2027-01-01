#!/usr/bin/env python3
"""Bengali, Hindi and English voice tool. Free, no credits, runs on your own computer.

  python3 voice.py setup                          download the voices (once, about 550 MB)
  python3 voice.py setup --human                  also the human-like Bengali voice (2.2 GB more)
  python3 voice.py web                            open the page at http://127.0.0.1:8765
  python3 voice.py say "নমস্কার" -o out.mp3
  python3 voice.py say -f story.txt -o story.mp3  also writes story.srt
  python3 voice.py voices
"""
import argparse, hashlib, io, json, os, re, subprocess, sys, tarfile, threading, unicodedata, urllib.request, wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np

import human

HERE = Path(__file__).resolve().parent
MODELS = Path(os.environ.get('VOICE_MODELS', HERE / 'models'))
RATE = 24000
URL = 'https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/'
PACKS = {
    'vits-coqui-bn-custom_female': 'a03292d7da03650e892bb1989b40dc2c62574c0d6c34c8bef185fbb3151417a1',
    'kokoro-multi-lang-v1_0': '554078e536e7f426be00f3bda601307dbc26b3baa3607af962abe61fe167c25c',
}
# name: (language, speaker id, pitch, description). Pitch below 1 is a deeper voice.
VOICES = {
    'bn-human': ('bn', HERE / 'bn_human.wav', 1.0, 'Bengali, human-like deep woman, can show feeling (slow to make)'),
    'bn-woman': ('bn', 0, 1.0, 'Bengali, woman'),
    'bn-deep': ('bn', 0, 0.80, 'Bengali, deep (the woman\'s voice lowered)'),
    'bn-child': ('bn', 0, 1.18, 'Bengali, child-like (the woman\'s voice raised)'),
    'hi-woman': ('hi', 31, 1.0, 'Hindi, woman'),
    'hi-woman2': ('hi', 32, 1.0, 'Hindi, second woman'),
    'hi-man': ('hi', 33, 1.0, 'Hindi, man'),
    'hi-man2': ('hi', 34, 1.0, 'Hindi, second man'),
    'en-woman': ('en', 3, 1.0, 'American English, woman'),
    'en-woman2': ('en', 2, 1.0, 'American English, second woman'),
    'en-man': ('en', 16, 1.0, 'American English, man'),
    'en-man2': ('en', 14, 1.0, 'American English, second man'),
}
# your own voices: my_voices/<name>.wav with the words it says in <name>.txt. Never put in git.
for f in sorted((HERE / 'my_voices').glob('*.wav')):
    VOICES['my-' + f.stem] = ('bn', f, 1.0, 'Own voice: ' + f.stem)
DEFAULT = {'bn': 'bn-human' if (MODELS / human.MODEL).exists() else 'bn-woman', 'hi': 'hi-woman', 'en': 'en-woman'}

BN = ('শূন্য এক দুই তিন চার পাঁচ ছয় সাত আট নয় দশ এগারো বারো তেরো চৌদ্দ পনেরো ষোলো সতেরো আঠারো উনিশ '
      'বিশ একুশ বাইশ তেইশ চব্বিশ পঁচিশ ছাব্বিশ সাতাশ আটাশ ঊনত্রিশ ত্রিশ একত্রিশ বত্রিশ তেত্রিশ চৌত্রিশ পঁয়ত্রিশ ছত্রিশ সাঁইত্রিশ আটত্রিশ ঊনচল্লিশ '
      'চল্লিশ একচল্লিশ বিয়াল্লিশ তেতাল্লিশ চুয়াল্লিশ পঁয়তাল্লিশ ছেচল্লিশ সাতচল্লিশ আটচল্লিশ ঊনপঞ্চাশ '
      'পঞ্চাশ একান্ন বাহান্ন তিপ্পান্ন চুয়ান্ন পঞ্চান্ন ছাপ্পান্ন সাতান্ন আটান্ন ঊনষাট ষাট একষট্টি বাষট্টি তেষট্টি চৌষট্টি পঁয়ষট্টি ছেষট্টি সাতষট্টি আটষট্টি ঊনসত্তর '
      'সত্তর একাত্তর বাহাত্তর তিয়াত্তর চুয়াত্তর পঁচাত্তর ছিয়াত্তর সাতাত্তর আটাত্তর ঊনআশি আশি একাশি বিরাশি তিরাশি চুরাশি পঁচাশি ছিয়াশি সাতাশি আটাশি ঊননব্বই '
      'নব্বই একানব্বই বিরানব্বই তিরানব্বই চুরানব্বই পঁচানব্বই ছিয়ানব্বই সাতানব্বই আটানব্বই নিরানব্বই').split()


def bn_number(n):
    """Whole number in Bengali words: 1250 -> এক হাজার দুইশো পঞ্চাশ"""
    if n < 100:
        return BN[n]
    for size, word in ((10**7, ' কোটি'), (10**5, ' লাখ'), (1000, ' হাজার'), (100, 'শো')):
        if n >= size:
            head, rest = divmod(n, size)
            return bn_number(head) + word + (' ' + bn_number(rest) if rest else '')


def bn_clean(text):
    """The Bengali voice knows a fixed set of letters only, so spell out the rest."""
    def num(m):
        whole, _, part = m[0].replace(',', '').partition('.')
        out = ' '.join(BN[int(d)] for d in whole) if len(whole) > 9 else bn_number(int(whole))
        return out + (' দশমিক ' + ' '.join(BN[int(d)] for d in part) if part else '')
    text = re.sub(r'\d+(?:,\d+)*(?:\.\d+)?', num, text)
    # NFC leaves these three letters split in two; the voice has them as one
    text = unicodedata.normalize('NFC', text)
    for a, b in (('\u09a1\u09bc', '\u09dc'), ('\u09a2\u09bc', '\u09dd'), ('\u09af\u09bc', '\u09df')):
        text = text.replace(a, b)
    text = text.replace('%', ' শতাংশ').replace('॥', '।').replace('…', '.').replace('–', '-')
    text = re.sub(r'[;:]', ',', text)
    return re.sub(r"[^\u0980-\u09ff।.?!,\-—‘’ ]", ' ', text)


def language(ch):
    if '\u0980' <= ch <= '\u09ff':
        return 'bn'
    if '\u0900' <= ch <= '\u097f' and ch not in '।॥':
        return 'hi'
    if ch.isalpha() and ord(ch) < 0x250:
        return 'en'


def runs(text, first):
    """Split mixed text by script, so an English word in a Bengali line is read in English."""
    out, lang, buf = [], None, ''
    for ch in text:
        new = language(ch)
        if new and lang and new != lang:
            out.append((lang, buf))
            buf = ''
        lang = new or lang
        buf += ch
    if re.search(r'\w', buf):
        out.append((lang or first, buf))
    return out


def sentences(text):
    return [s.strip() for s in re.split(r'(?<=[।॥?!])\s*|(?<=\.)\s+', text) if re.search(r'\w', s)]


_engines, _lock = {}, threading.RLock()


def engine(lang):
    with _lock:
        if lang in _engines:
            return _engines[lang]
        import sherpa_onnx as s
        opts = {'num_threads': min(4, os.cpu_count() or 1)}
        pack = MODELS / ('vits-coqui-bn-custom_female' if lang == 'bn' else 'kokoro-multi-lang-v1_0')
        if not (pack / 'model.onnx').exists():
            sys.exit('The voices are not here yet. Run: python3 voice.py setup')
        p = lambda n: str(pack / n)
        if lang == 'bn':
            opts['vits'] = s.OfflineTtsVitsModelConfig(model=p('model.onnx'), tokens=p('tokens.txt'))
        else:
            opts['kokoro'] = s.OfflineTtsKokoroModelConfig(
                model=p('model.onnx'), voices=p('voices.bin'), tokens=p('tokens.txt'), data_dir=p('espeak-ng-data'),
                lexicon=p('lexicon-us-en.txt') if lang == 'en' else '', lang='en-us' if lang == 'en' else 'hi')
        _engines[lang] = s.OfflineTts(s.OfflineTtsConfig(model=s.OfflineTtsModelConfig(**opts)))
        return _engines[lang]


def resample(x, n):
    return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype('f4') if len(x) > 1 else x


def fixes():
    """words.txt: one 'written = spoken' pair a line, for words that come out wrong."""
    f = HERE / 'words.txt'
    rows = (l.split('=', 1) for l in f.read_text('utf-8').splitlines() if '=' in l and l[0] != '#') if f.exists() else ()
    return sorted(((a.strip(), b.strip()) for a, b in rows if a.strip()), key=lambda r: -len(r[0]))


def cut_tail(x):
    """Drop a faint sound that follows a short silence at the very end."""
    h = RATE // 50
    level = [np.sqrt(np.mean(x[i:i + h] ** 2)) for i in range(0, len(x) - h + 1, h)]
    end, quiet = len(level), 0
    for i in range(len(level) - 1, 2, -1):
        if level[i] > 0.016:
            break
        quiet = quiet + 1 if level[i] < 0.004 else 0
        if quiet >= 3:
            end = i
    return x[:end * h]


def even_out(x, target=0.09):
    """Trim silence at both ends and bring the loudness to one level."""
    loud = np.flatnonzero(np.abs(x) > 0.01)
    if len(loud):
        x = x[max(0, loud[0] - RATE // 50):loud[-1] + RATE // 20]
        x = x * min(target / max(np.sqrt(np.mean(x * x)), 1e-6), 0.9 / np.abs(x).max())
    return x


def human_engine():
    with _lock:
        if 'human' not in _engines:
            if not all((MODELS / f).exists() for f in human.FILES):
                raise ValueError('The human-like voice is not here yet. Run: python3 voice.py setup --human')
            _engines['human'] = human.Human(MODELS)
        return _engines['human']


def speak(text, voice, speed, tone=1.0, mood='calm'):
    lang, sid, pitch, _ = VOICES[voice]
    pitch *= tone
    if isinstance(sid, Path):
        text = re.sub(r'\s+', ' ', bn_clean(text)).strip()
        if not re.search(r'\w', text):
            return np.zeros(0, 'f4')
        with _lock:
            x = human.bend(human_engine().speak(text, sid, mood), speed, pitch)
        return even_out(x, {'angry': 0.11, 'sad': 0.075}.get(mood, 0.09))
    if lang == 'bn':
        # ending on a full stop and a space keeps the voice from adding a stray sound
        text = re.sub(r'[।.\s]*$', '', bn_clean(text))
        text += ' ' if text[-1:] in ('?', '!', ',') else '. '
    if not re.search(r'\w', text):
        return np.zeros(0, 'f4')
    with _lock:
        # a pitch change also changes the pace, so speak slower or faster first to cancel it
        audio = engine(lang).generate(text if lang == 'bn' else text.strip(), sid=sid, speed=speed / pitch)
    x = np.array(audio.samples, 'f4')
    if not len(x):
        raise RuntimeError(f'The voice could not read: {text!r}')
    x = resample(x, int(len(x) * RATE / audio.sample_rate / pitch))
    if lang == 'bn':
        x = cut_tail(x)
    return even_out(x)


def make(text, voice=None, speed=1.0, pause=0.35):
    """Whole script to (samples, subtitles). A line may start with a voice and settings,
    any of them: [hi-man speed=0.9 pitch=0.95 pause=0.8] ..."""
    for a, b in fixes():
        text = text.replace(a, b)
    parts, subs, pos = [], [], 0

    def add(x):
        nonlocal pos
        parts.append(x)
        pos += len(x)

    for line in text.splitlines():
        if not line.strip():
            add(np.zeros(int(RATE * pause), 'f4'))
            continue
        who, now = voice, {'speed': speed, 'pitch': 1.0, 'pause': pause, 'mood': 'calm'}
        m = re.match(r'\s*\[([^\]]+)\]\s*', line)
        if m:
            line = line[m.end():]
            for word in m[1].split():
                key, eq, value = word.partition('=')
                if key == 'mood':
                    if value not in human.MOODS:
                        raise ValueError(f'No mood called {value}. Choose from: {", ".join(human.MOODS)}')
                    now['mood'] = value
                elif eq:
                    low, high = {'speed': (0.5, 2), 'pitch': (0.6, 1.6), 'pause': (0, 10)}.get(key, (1, 0))
                    if low > high:
                        raise ValueError(f'No setting called {key}. Choose from: speed, pitch, pause, mood')
                    if not re.fullmatch(r'\d+(\.\d+)?', value) or not low <= float(value) <= high:
                        raise ValueError(f'{key} must be a number from {low} to {high}.')
                    now[key] = float(value)
                elif word in VOICES:
                    who = word
                else:
                    raise ValueError(f'No voice called {word}. Choose from: {", ".join(VOICES)}')
        for sent in sentences(line):
            start = pos
            for lang, bit in runs(sent, VOICES[who][0] if who else 'en'):
                add(speak(bit, who if who and VOICES[who][0] == lang else DEFAULT[lang], now['speed'], now['pitch'], now['mood']))
            if pos > start:
                subs.append((start / RATE, pos / RATE, sent))
                add(np.zeros(int(RATE * now['pause']), 'f4'))
    if not subs:
        raise ValueError('There is nothing to read.')
    return np.concatenate(parts), subs


def wav_bytes(x):
    buf = io.BytesIO()
    with wave.open(buf, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype('<i2').tobytes())
    return buf.getvalue()


def save(x, subs, out):
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.suffix.lower() == '.wav':
        out.write_bytes(wav_bytes(x))
    else:
        subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-i', '-', '-b:a', '192k', str(out)], input=wav_bytes(x), check=True)

    def t(s):
        ms = round(s * 1000)
        return f'{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}'
    out.with_suffix('.srt').write_text(''.join(f'{i}\n{t(a)} --> {t(b)}\n{s}\n\n' for i, (a, b, s) in enumerate(subs, 1)), 'utf-8')


def fetch(url, want, to):
    print('Downloading', to.name, '...', flush=True)
    tmp, h = to.with_name(to.name + '.part'), hashlib.sha256()
    with urllib.request.urlopen(url, timeout=60) as r, open(tmp, 'wb') as f:
        while block := r.read(1 << 20):
            f.write(block); h.update(block)
    if h.hexdigest() != want:
        tmp.unlink()
        sys.exit(f'{to.name}: the download is damaged or has changed. It was not installed.')
    tmp.rename(to)


def setup(with_human=False):
    MODELS.mkdir(parents=True, exist_ok=True)
    for name, want in PACKS.items():
        if (MODELS / name / 'model.onnx').exists():
            print(name, 'is already here')
            continue
        pack = MODELS / (name + '.tar.bz2')
        fetch(URL + pack.name, want, pack)
        with tarfile.open(pack) as tar:
            tar.extractall(MODELS, filter='data')
        pack.unlink()
    for name, (url, want) in human.FILES.items() if with_human else ():
        if (MODELS / name).exists():
            print(name, 'is already here')
        else:
            fetch(url, want, MODELS / name)
    print('Ready.')


PAGE = '''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>My Voice Tool</title><style>
body{font:17px/1.5 system-ui,"Noto Sans Bengali","Noto Sans Devanagari",sans-serif;max-width:720px;margin:0 auto;padding:24px 16px;background:#fbf7f0;color:#2b2320}
h1{margin:0 0 4px}textarea{width:100%;height:220px;box-sizing:border-box;font:inherit;padding:12px;border:1px solid #bba;border-radius:8px}
label{display:block;margin:14px 0 4px}select,input{font:inherit;width:100%;box-sizing:border-box}
button{font:inherit;font-weight:600;margin:18px 0;padding:12px 24px;border:0;border-radius:8px;background:#a33b20;color:#fff}button:disabled{opacity:.5}
audio{width:100%}#msg{min-height:1.5em}</style>
<h1>My Voice Tool</h1><p>বাংলা, हिन्दी, English. To change the speaker, start a line with a voice name, such as [hi-man]. Add settings like this: [bn-human mood=angry speed=0.9 pause=0.8]. Moods: calm, angry, sad, happy, afraid, clear. The human-like voice takes ten to twenty times as long as the speech it makes.</p>
<label for="t">Text</label><textarea id="t">নমস্কার! আজ একটা নতুন গল্প শুনুন।
नमस्ते! आज एक नई कहानी सुनिए।
Hello! Here is a new story for you.</textarea>
<label for="v">Voice</label><select id="v"><option value="">Choose by language</option>OPTIONS</select>
<label for="s">Speed: <span id="n">1</span></label><input id="s" type="range" min="0.6" max="1.5" step="0.05" value="1">
<button id="b">Make the voice</button><div id="msg" role="status"></div><audio id="a" controls hidden></audio><p><a id="d" download="voice.wav" hidden>Save the file</a></p>
<script>
const $=i=>document.getElementById(i);$('s').oninput=()=>$('n').textContent=$('s').value;
$('b').onclick=async()=>{$('b').disabled=true;$('msg').textContent='Working...';try{
const body=JSON.stringify({text:$('t').value,voice:$('v').value,speed:+$('s').value});
if(new Blob([body]).size>65536)throw Error('The text is too long for this page. Make it in parts.');
const r=await fetch('/speak',{method:'POST',headers:{'Content-Type':'application/json'},body});
if(!r.ok)throw Error(await r.text());const u=URL.createObjectURL(await r.blob());$('a').src=$('d').href=u;$('a').hidden=$('d').hidden=false;$('msg').textContent='Ready.';
}catch(e){$('msg').textContent='Problem: '+e.message}$('b').disabled=false}</script></html>'''


class Web(BaseHTTPRequestHandler):
    timeout = 30

    def reply(self, code, kind, body):
        self.send_response(code)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('X-Frame-Options', 'DENY')
        self.end_headers()
        self.wfile.write(body)

    def ours(self):
        # refuses other websites that are open in the same browser
        hosts = [f'{name}:{self.server.server_port}' for name in ('127.0.0.1', 'localhost')]
        if self.headers.get('Host') in hosts and self.headers.get('Origin') in (None, *('http://' + h for h in hosts)):
            return True
        self.reply(403, 'text/plain', b'No')

    def do_GET(self):
        if not self.ours():
            return
        if self.path != '/':
            return self.reply(404, 'text/plain', b'Not found')
        opts = ''.join(f'<option value="{k}">{k}: {v[3]}</option>' for k, v in VOICES.items())
        self.reply(200, 'text/html; charset=utf-8', PAGE.replace('OPTIONS', opts).encode())

    def do_POST(self):
        if not self.ours():
            return
        # JSON only: another website open in the browser cannot send that here
        if self.path != '/speak' or self.headers.get('Content-Type') != 'application/json':
            return self.reply(404, 'text/plain', b'Not found')
        size = self.headers.get('Content-Length', '')
        if not re.fullmatch('[0-9]{1,5}', size) or int(size) > 65536:
            return self.reply(400, 'text/plain', b'The text is too long, or its length is missing.')
        try:
            q = json.loads(self.rfile.read(int(size)))
            voice = q.get('voice') or None
            if voice and voice not in VOICES:
                raise ValueError('No such voice.')
            x, _ = make(q['text'], voice, min(2.0, max(0.5, float(q.get('speed', 1)))))
            self.reply(200, 'audio/wav', wav_bytes(x))
        except Exception as e:
            self.reply(400, 'text/plain; charset=utf-8', str(e).encode())

    def log_message(self, *a):
        pass


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('setup').add_argument('--human', action='store_true', help='also the human-like Bengali voice')
    sub.add_parser('voices')
    w = sub.add_parser('web'); w.add_argument('--port', type=int, default=8765)
    s = sub.add_parser('say')
    s.add_argument('text', nargs='?'); s.add_argument('-f', '--file'); s.add_argument('-o', '--out', default='voice.mp3')
    s.add_argument('-v', '--voice', choices=VOICES); s.add_argument('--speed', type=float, default=1.0)
    s.add_argument('--pause', type=float, default=0.35, help='seconds between sentences')
    a = ap.parse_args()
    if a.cmd == 'setup':
        setup(a.human)
    elif a.cmd == 'voices':
        for k, v in VOICES.items():
            print(f'{k:11}{v[3]}')
    elif a.cmd == 'web':
        print(f'Open http://127.0.0.1:{a.port} (Ctrl+C stops it)', flush=True)
        ThreadingHTTPServer(('127.0.0.1', a.port), Web).serve_forever()
    else:
        text = Path(a.file).read_text('utf-8') if a.file else a.text
        if not text:
            ap.error('give some text, or a file with -f')
        if not 0.5 <= a.speed <= 2:
            ap.error('speed must be between 0.5 and 2')
        try:
            x, subs = make(text, a.voice, a.speed, a.pause)
        except ValueError as e:
            sys.exit(str(e))
        save(x, subs, a.out)
        print(f'{a.out}: {len(x) / RATE:.1f} seconds')


if __name__ == '__main__':
    main()
