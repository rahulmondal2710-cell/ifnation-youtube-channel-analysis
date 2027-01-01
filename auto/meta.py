"""Facebook page and Instagram: who a token belongs to, our rules for captions, and reels. Standard library only.

Meta's own pages could not be opened on 2027-01-01. What is used here was read in search extracts of them, except where a line says "from knowledge".
"""
import contextlib, json, math, re, shutil, subprocess, urllib.parse
from pathlib import Path

import places
from places import Film, Later, Stop, stamp

GRAPH = places.address('AUTO_GRAPH', 'https://graph.facebook.com/v25.0')
RUPLOAD = places.address('AUTO_RUPLOAD', 'https://rupload.facebook.com/ig-api-upload/v25.0')
FORM = {'Content-Type': 'application/x-www-form-urlencoded'}


def fault(status, data):
    """Turn an error answer of Meta into Later or Stop. With "minutes" it is surely a refusal."""
    try:
        d = json.loads(data)
        e = d.get('error') or d['debug_info']
        code, sub, text = e.get('code'), e.get('error_subcode'), str(e.get('error_user_msg') or e.get('message') or '')
    except (ValueError, KeyError, TypeError, AttributeError):
        return places.explain(status, data)
    text = places.hide(f'{status} {code or ""} {text}'.strip())
    if code == 190:
        raise Stop('The token has ended or is wrong. Connect the account again, then press "try again". ' + text)
    if code == 9 or sub == 2207042:  # from knowledge: the daily number of posts
        raise Later("Today's limit is used up. " + text, 6 * 60)
    if code in (4, 17, 32, 613):  # from knowledge: too many requests
        raise Later(text, 60)
    if code == 9007:
        raise Later('Instagram is still preparing the video. ' + text, 1)
    if code in (1, 2) or e.get('is_transient') or e.get('retriable') or status in (408, 429) or status >= 500:
        raise Later(text)
    raise Stop(text)


def graph(method, path, token, fields=None):
    s, _, d = places.call(method, f'{GRAPH}/{path}', urllib.parse.urlencode(fields).encode() if fields else None, {'Authorization': 'Bearer ' + token, **(FORM if fields else {})})
    if s >= 300:
        fault(s, d)
    return json.loads(d)


def page_name(page, token):
    """The name of the page, if this really is its token."""
    me = graph('GET', 'me?fields=id,name', token)
    if str(me.get('id')) != page:
        raise Stop(f'Wrong page: this token is for {me.get("name", "")} ({me.get("id", "")}). A page needs its own page token. Nothing was sent.')
    return str(me.get('name', ''))


def insta_name(number, token):
    me = graph('GET', number + '?fields=id,username', token)
    if str(me.get('id')) != number or not me.get('username'):
        raise Stop('Wrong Instagram account. Nothing was sent.')
    return '@' + str(me['username'])


def connect(kind, f):
    """What is saved for a page or an Instagram account. The name is read back, so that the owner sees which one it is."""
    number = f['page'] if kind == 'facebook' else f['instagram']
    if not re.fullmatch('[0-9]+', number):
        raise Stop('The number of the page or account has digits only.')
    if kind == 'facebook':
        return {'kind': kind, 'page': number, 'token': f['key'], 'title': page_name(number, f['key'])}
    return {'kind': kind, 'instagram': number, 'token': f['key'], 'title': insta_name(number, f['key'])}


# ---- checks before anything is sent or asked

LINK = re.compile(r'https?:|www\.|[a-z0-9-]\.(com|org|net|(?-i:in|co|io|me|tv|be|ly|gl|gg|to|ai|app|dev|info|biz|xyz|shop|store|online|site|website|live|link|page|club|blog|news|tech|bd|uk|edu|gov|IN|CO|IO)|ভারত|भारत)\b|[a-z0-9-]\.[a-z]{2,}/\w', re.I)


def caption_faults(text):
    """Meta's limits, and our own rules 8 and 12 in CLAUDE.md."""
    bad = []
    if not isinstance(text, str) or not text.strip():
        return ['the caption is missing']
    if re.search('[\ud800-\udfff]', text):
        return ['the caption has half an emoji or a broken letter']
    if len(text.encode('utf-16-le')) // 2 > 2200:
        bad.append('the caption is over 2200 letters')
    if len(re.findall(r'[#＃]\w', text)) > 5:
        bad.append('the caption has more than five hashtags')
    if len(re.findall(r'@\w', text)) > 20:
        bad.append('the caption names more than 20 people')
    if LINK.search(text):
        bad.append('the caption has an outside link')
    if re.search(r'\bsubscribe\b|সাবস্ক্রাইব|सब्सक्राइब', text, re.I):
        bad.append('the caption says subscribe; on Facebook and Instagram it is follow')
    return bad


def check_page_video(p):
    bad = caption_faults(p['description']) if p.get('description') else []
    v = Path(str(p.get('video', '')))
    if not v.is_file() or not v.stat().st_size:
        bad.append(f'the video is not there: {v}')
    if bad:
        raise Stop('; '.join(bad))


looked = {}


def probe(path):
    """What ffprobe says, or None when it is not installed."""
    st = path.stat()
    mark = (str(path), st.st_size, st.st_mtime_ns)
    if mark not in looked:
        tool = shutil.which('ffprobe')
        if not tool:
            return None
        try:
            r = subprocess.run([tool, '-v', 'error', '-show_format', '-show_streams', '-of', 'json', str(path.resolve())], stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
            looked[mark] = json.loads(r.stdout or b'{}')
        except (OSError, ValueError, subprocess.TimeoutExpired):
            looked[mark] = {}
    return looked[mark]


def number(text):
    try:
        a, _, b = str(text).partition('/')
        return float(a) / float(b or 1)
    except (ValueError, ZeroDivisionError):
        return 0.0


def shape(info):
    """(seconds, width, height, pictures a second) as the viewer sees it."""
    v = next((s for s in info.get('streams', []) if s.get('codec_type') == 'video'), {})
    w, h = int(v.get('width') or 0), int(v.get('height') or 0)
    turned = next((d['rotation'] for d in v.get('side_data_list', []) if 'rotation' in d), 0)
    if abs(number(turned)) % 180 == 90:
        w, h = h, w
    return number(info.get('format', {}).get('duration')), w, h, number(v.get('avg_frame_rate'))


def reel_faults(info):
    sec, w, h, fps = shape(info)
    if not w or not h or not sec:
        return ['the video cannot be read']
    video = next(s for s in info['streams'] if s.get('codec_type') == 'video')
    sound = next((s for s in info['streams'] if s.get('codec_type') == 'audio'), None)
    bad = []
    if not 3 <= sec <= 900:
        bad.append(f'a reel must be 3 seconds to 15 minutes long, this is {sec:.0f} seconds')
    if w > 1920 or not 0.01 <= w / h <= 10:
        bad.append(f'the picture may be at most 1920 wide, this is {w}x{h}')
    if not 22.9 <= fps <= 60.1:
        bad.append(f'a reel needs 23 to 60 pictures a second, this has {fps:.0f}')
    if video.get('codec_name') not in ('h264', 'hevc'):
        bad.append('the video must be H264 or HEVC')
    if sound and (sound.get('codec_name') != 'aac' or number(sound.get('sample_rate')) > 48000 or sound.get('channels', 2) > 2):
        bad.append('the sound must be AAC, at most 48 kHz, one or two channels')
    return bad


def check_reel(p):
    bad = caption_faults(p.get('caption'))
    if not isinstance(p.get('ai_label'), bool) or not isinstance(p.get('share_to_feed', True), bool):
        bad.append('ai_label and share_to_feed must be answered true or false')
    at = p.get('cover_second', 0)
    if isinstance(at, bool) or not isinstance(at, (int, float)) or not 0 <= at < 900:
        bad.append('cover_second must be a number of seconds')
    v = Path(str(p.get('video', '')))
    if not v.is_file() or not v.stat().st_size:
        bad.append(f'the video is not there: {v}')
    elif v.suffix.lower() not in ('.mp4', '.mov') or v.stat().st_size > 300_000_000:
        bad.append('a reel must be mp4 or mov and at most 300 MB')
    elif (info := probe(v)) is not None:
        bad += reel_faults(info)
    if bad:
        raise Stop('; '.join(bad))


def remarks(do, p, acc):
    """Lines for the owner's question: where it goes, and what may surprise."""
    lines = [f'to: {acc.get("title") or "name not known, connect it again to see it"} ({acc.get("page") or acc.get("instagram")})']
    if do == 'facebook_video':
        return lines + ['AI label: this step cannot set it. Set it on Facebook by hand if the video needs it.']
    lines.append('public: everyone sees it at once')
    v = Path(str(p.get('video', '')))
    info = probe(v) if v.is_file() else {}
    if info is None:
        lines.append('length and shape: not checked, because ffprobe is not installed')
    elif info:
        sec, w, h, _ = shape(info)
        lines.append(f'length and shape: {sec:.0f} seconds, {w}x{h}' + ('' if h and math.isclose(w / h, 9 / 16, rel_tol=0.02) else '. Not upright 9:16, so it gets empty bars or is cropped'))
    return lines


# ---- the steps

def facebook_video(p, mem, keep, store):
    path = Path(p['video'])
    places.keep_out(path, store)
    if not path.is_file() or not 0 < path.stat().st_size < 1 << 30:
        raise Stop('The video is not there, or is over 1 GB.')
    if not isinstance(p.get('published', False), bool):
        raise Stop('published must be true or false, without quotes.')
    acc = places.load(store, p['account'])
    if not acc.get('token') or acc.get('page') != p.get('page'):
        raise Stop('Wrong page. Nothing was sent.')
    if not mem.get('sending'):
        page_name(acc['page'], acc['token'])
    body, heads = places.multipart({'access_token': acc['token'], 'description': p.get('description', ''), 'title': p.get('title', ''), 'published': 'true' if p.get('published') else 'false'}, 'source', path, mem.get('film'))
    return {'id': json.loads(places.send_once(mem, keep, 'POST', f'{places.META}/{p["page"]}/videos', body, heads, 1800))['id']}


def same(a, b):
    return ' '.join(str(a or '').split()) == ' '.join(str(b or '').split())


def instagram_reel(p, mem, keep, store):
    """Container, upload, wait, publish once. Until media_publish nothing can be seen, so everything before it may simply be done afresh."""
    acc = places.load(store, p['account'])
    me, token = str(p.get('instagram') or ''), acc.get('token')
    if not token or not me or acc.get('instagram') != me:
        raise Stop('Wrong Instagram account. Nothing was sent.')
    name = insta_name(me, token)
    mine = f'https://www.instagram.com/{urllib.parse.quote(name[1:])}/'

    def forget():
        for k in ('container', 'uploaded', 'about'):
            mem.pop(k, None)
        keep(mem)

    def there(caption):
        posts = graph('GET', f'{me}/media?fields=id,caption,permalink&limit=25', token).get('data') or []
        return [x for x in posts if same(x.get('caption'), caption)]

    def state():
        d = graph('GET', f'{mem["container"]}?fields=status_code,status', token)
        return d.get('status_code'), str(d.get('status', ''))

    def earlier():
        """Sent afresh by the owner: did one of the earlier tries come through after all?"""
        for c in mem.get('before') or []:
            with contextlib.suppress(Stop):  # an upload is forgotten there after a day
                if graph('GET', f'{c}?fields=status_code', token).get('status_code') == 'PUBLISHED':
                    return True
        for c, text in mem.get('tries') or []:  # other tries with this film, by this run with another caption or by another one
            state = ''
            if c:
                with contextlib.suppress(Stop):
                    state = graph('GET', f'{c}?fields=status_code', token).get('status_code')
            if state == 'PUBLISHED' or text and not same(text, p.get('caption')) and there(text):
                raise Stop('An earlier try of this same film is on Instagram after all. It was not sent twice.')
        return False

    def finish(ident, link=''):
        mem['id'] = ident
        keep(mem)
        if ident and not link:
            try:
                link = graph('GET', f'{ident}?fields=permalink', token).get('permalink', '')
            except (Later, Stop, ValueError):
                pass  # it is public already; only its address is missing
        return {'id': ident, 'link': link or mine}

    def published(caption):
        """It is there. Its address is known only when just one post has this caption."""
        try:
            posts = there(caption)
        except (Later, Stop, ValueError):
            posts = []
        return finish(posts[0]['id'], posts[0].get('permalink', '')) if len(posts) == 1 else finish('')

    if 'id' in mem:
        return finish(mem['id'])
    if mem.get('sending'):  # the line broke at media_publish: look for what was sent then, and never publish from here
        if state()[0] == 'PUBLISHED':  # only this tells. A post with this caption may be that of another video
            return published(mem['caption'])
        mem['looks'] = mem.get('looks', 0) + 1
        keep(mem)
        if mem['looks'] % 4:
            raise Later('The connection broke while publishing. It is not seen on Instagram yet; looking again.', 2)
        raise Stop('The connection broke while publishing, and it was not seen on Instagram. It may still come. Look there before sending it again.')

    if earlier():
        return finish('')
    path = Path(p['video'])
    places.keep_out(path, store)
    check_reel(p)
    fields = {'media_type': 'REELS', 'upload_type': 'resumable', 'caption': p['caption'], 'share_to_feed': 'true' if p.get('share_to_feed', True) else 'false'}
    if p['ai_label']:
        fields['is_ai_generated'] = 'true'
    if p.get('cover_second'):
        fields['thumb_offset'] = str(int(p['cover_second'] * 1000))
    film = stamp(path)
    about = json.dumps([fields, film])
    if mem.get('container') and (not mem.get('uploaded') or mem.get('about') != about):
        forget()  # half an upload, or the caption or the film was changed
    if not mem.get('container'):
        if there(p['caption']):
            raise Stop('A post with this same caption is already on Instagram. Nothing was sent.')
        ident = str(graph('POST', f'{me}/media', token, fields)['id'])
        if not re.fullmatch('[0-9]+', ident):
            raise Stop('Instagram gave no number for the upload.')
        mem.update(container=ident, about=about)
        keep(mem)
        try:
            with Film(path, mem.get('film'), film) as f:  # the answer also names an address; ours is used, so that the token cannot be led elsewhere
                s, _, d = places.call('POST', f'{RUPLOAD}/{ident}', iter(f),
                                      {'Authorization': 'OAuth ' + token, 'offset': '0', 'file_size': str(film[0]), 'Content-Length': str(film[0]), 'Content-Type': 'application/octet-stream'}, 600)
                if s >= 300:
                    fault(s, d)
                if json.loads(d).get('success') is False:
                    raise Later('Instagram did not take the video.')
                f.check()
        except (Later, Stop, ValueError, OSError):
            forget()
            raise
        mem['uploaded'] = True
        keep(mem)
    code, why = state()
    if code == 'PUBLISHED':
        return published(p['caption'])
    if code == 'EXPIRED':
        forget()
        raise Later('The upload was over a day old and has ended. It is sent afresh.', 1)
    if code == 'ERROR':
        forget()
        raise Stop(f'Instagram could not use this video: {why}')
    if code != 'FINISHED':
        raise Later('Instagram is still preparing the video.', 1)  # Meta asks for one look a minute
    if there(p['caption']):
        raise Stop('A post with this same caption is already on Instagram. Nothing was published.')
    if earlier():
        return finish('')

    def clear():
        mem.pop('sending', None)
        keep(mem)
    mem.update(sending=True, caption=p['caption'])
    keep(mem)
    unclear = 'The connection broke while publishing. Looking on Instagram before anything else.'
    try:
        s, _, d = places.call('POST', f'{GRAPH}/{me}/media_publish', urllib.parse.urlencode({'creation_id': mem['container']}).encode(), {'Authorization': 'Bearer ' + token, **FORM})
    except Later as e:
        if e.arrived:
            raise Later(unclear, 1)
        clear()
        raise
    if s < 300:
        try:
            ident = str(json.loads(d)['id'])
        except (ValueError, KeyError, TypeError):
            raise Later(unclear, 1)
        return finish(ident)
    try:
        fault(s, d)
    except Later as e:
        if s >= 500 or not e.minutes and s != 429:
            raise Later(unclear, 1)
        clear()
        raise
    except Stop:
        clear()
        raise
