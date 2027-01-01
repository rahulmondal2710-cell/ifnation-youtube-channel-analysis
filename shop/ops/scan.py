"""Looks inside one file for what a buyer must not get: cut files, names, paths, hidden data, draft marks, code."""
import io, re, struct, zipfile, zlib
from common import marks

TEXT = {".txt", ".csv", ".md", ".xml", ".opf", ".xhtml", ".html", ".htm", ".css", ".svg", ".json", ".ncx", ".rels", ".srt"}
ZIPPED = {".epub", ".xlsx", ".docx", ".pptx"}
FOR_BUYERS = {".pdf", ".txt", ".csv", ".png", ".jpg", ".jpeg", ".webp", ".svg", ".mp3", ".wav", ".mp4", ".mov", ".webm", ".ttf", ".otf", ".srt"} | ZIPPED
PATHS = re.compile(rb"(?<![\w.])(?:/home/|/root/|/Users/|/tmp/|/mnt/|[A-Za-z]:\\{1,2}Users\\)[\w.-]{2,}")
SECRET = re.compile(rb"-----BEGIN [A-Z ]*PRIVATE KEY|\b(?:sk|rk|whsec|rzp)_(?:live|test)_?\w{8,}|\bwhsec_\w{16,}|\bAKIA[0-9A-Z]{16}\b|\bgh[pousr]_\w{30,}|\bgithub_pat_\w{20,}"
                    rb"|\bAIza[\w-]{30,}|\bxox[abp]-[\w-]{10,}|\bsk-[\w-]{20,}|\bya29\.[\w-]{20,}"
                    rb"|(?i:\b(?:api[_-]?key|client[_-]?secret|password|passwd|access[_-]?token|secret[_-]?key))[\"']?\s*[:=]\s*[\"'][^\"'\s]{8,}[\"']")
MAIL = re.compile(rb"[\w.+-]+@[\w-]+\.[\w.-]*[A-Za-z]{2,}")
ACTIVE = re.compile(rb"/JavaScript\b|/JS\s*[(<]|/Launch\b|/EmbeddedFile\b|/RichMedia\b")
MAX_OPEN = 400_000_000          # a small file that unfolds into more than this is refused


def ext(name):
    return ("." + name.rsplit(".", 1)[1].lower()) if "." in name.rsplit("/", 1)[-1] else ""


def text_of(data):
    for enc in ("utf-8-sig", "utf-16") if data[:2] not in (b"\xff\xfe", b"\xfe\xff") else ("utf-16",):
        try:
            return data.decode(enc)
        except UnicodeError:
            pass
    return None


def look(name, data, strict=False, mail=True, depth=0):
    """(problems, cannot) for one file."""
    e, bad, cannot = ext(name), [], []
    if not data:
        return ["ফাইলটা খালি"], []
    def raw(d):
        if any(x in d for x in (b"/home/", b"/root/", b"/Users/", b"/tmp/", b"/mnt/", b"Users\\")) and PATHS.search(d):
            bad.append("কম্পিউটারের ভেতরের পথ রয়ে গেছে: " + PATHS.search(d)[0].decode("latin-1")[:40])
        if e in (".mov", ".mp4", ".webm", ".wav", ".mp3") and len(d) > 2_000_000:
            d = d[:1_000_000] + b"\n" + d[-1_000_000:]      # long sound and film: keys can only hide in the head or tail texts
        if SECRET.search(d):
            bad.append("গোপন চাবির মতো কিছু আছে")
    raw(data)
    if e in TEXT:
        t = text_of(data)
        if t is None:
            bad.append("লেখাটা UTF-8 নয়")
        else:
            bad += marks(t, strict)
            if e in (".svg", ".xhtml", ".html", ".htm") and re.search(r"<\s*script|\son\w+\s*=|javascript:", t, re.I):
                bad.append("ভেতরে চালানোর মতো কোড আছে")
            if mail and MAIL.search(data):
                bad.append("একটা ইমেল ঠিকানা রয়ে গেছে")
            if e in (".opf", ".xml"):
                for m in re.finditer(r"<(dc:creator|cp:lastModifiedBy|dc:publisher|Company|Manager)[^>]*>([^<]*)<", t):
                    if m[2].strip() and m[2].strip() != "openpyxl":
                        bad.append(f"নাম রয়ে গেছে ({m[1]})")
    elif e == ".pdf":
        pdf(data, bad, cannot, raw)
    elif e in ZIPPED:
        zipped(data, bad, cannot, e, depth)
    elif e == ".png":
        png(data, bad)
    elif e in (".jpg", ".jpeg"):
        jpg(data, bad)
    elif e in (".mp4", ".mov"):
        mp4(data, bad)
    elif e == ".wav":
        if data[:4] != b"RIFF" or struct.unpack("<I", data[4:8])[0] + 8 > len(data) + 1:
            bad.append("WAV ফাইলটা কাটা বা নষ্ট")
        if re.search(rb"IART|ICMT|IENG", data[:2000] + data[-4000:]):
            bad.append("WAV-এর ভেতরে নাম বা মন্তব্য আছে")
    elif e == ".mp3":
        if data[:3] == b"ID3":
            size = sum((b & 127) << s for b, s in zip(data[6:10], (21, 14, 7, 0)))
            if re.search(rb"TPE\d|TCOM|COMM|PRIV|GEOB|TENC|TP1|COM\0", data[:size + 10]):
                bad.append("MP3-এর ভেতরে নাম বা মন্তব্য আছে")
        elif data[0] != 255:
            bad.append("MP3 ফাইলটা নষ্ট")
    elif e == ".webm" and data[:4] != b"\x1a\x45\xdf\xa3":
        bad.append("WebM ফাইলটা নষ্ট")
    if e in (".png", ".jpg", ".jpeg", ".webp", ".webm"):
        cannot.append("ছবি বা ভিডিওর ভেতরের লেখা যন্ত্র পড়তে পারে না")
    return bad, cannot


def zipped(data, bad, cannot, e, depth):
    if depth > 1:
        bad.append("ফাইলের ভেতরে ফাইল, খুব গভীর")
        return
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        infos = z.infolist()
        if sum(i.file_size for i in infos) > MAX_OPEN:
            bad.append("খুললে অস্বাভাবিক বড় হয়")
            return
        if z.comment or len({i.filename for i in infos}) != len(infos):
            bad.append("ভেতরে লুকোনো মন্তব্য বা একই নাম দুবার")
        for i in infos:
            if i.filename.startswith("/") or ".." in i.filename.split("/") or "\\" in i.filename:
                bad.append("ভেতরে ভুল পথ: " + i.filename[:40])
                continue
            if "vbaProject" in i.filename or ext(i.filename) in (".bin", ".exe", ".js", ".vbs", ".bat"):
                bad.append("ভেতরে ম্যাক্রো বা প্রোগ্রাম আছে")
            d = z.read(i)
            if d:
                b, _ = look(i.filename, d, False, ext(i.filename) not in (".css",), depth + 1)
                bad += [f"{i.filename}: {x}" for x in b]
    except (zipfile.BadZipFile, zlib.error, EOFError, RuntimeError, NotImplementedError, struct.error):
        bad.append("ফাইলটা কাটা বা নষ্ট")


def png(data, bad):
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        bad.append("PNG ফাইলটা নষ্ট")
        return
    p = 8
    while p + 12 <= len(data):
        n, kind = struct.unpack(">I4s", data[p:p + 8])
        body = data[p + 8:p + 8 + n]
        if kind in (b"eXIf", b"tEXt", b"iTXt", b"zTXt") and not body.startswith(b"Software\0"):
            bad.append("ছবির ভেতরে লুকোনো তথ্য আছে")
        p += 12 + n
        if kind == b"IEND":
            if p != len(data):
                bad.append("ছবির শেষে বাড়তি কিছু জোড়া আছে")
            return
    bad.append("PNG ফাইলটা কাটা")


def jpg(data, bad):
    if data[:2] != b"\xff\xd8":
        bad.append("JPG ফাইলটা নষ্ট")
        return
    p = 2
    while p + 4 <= len(data) and data[p] == 255 and data[p + 1] != 0xDA:
        kind, n = data[p + 1], struct.unpack(">H", data[p + 2:p + 4])[0]
        if kind in (0xE1, 0xED, 0xFE):
            bad.append("ছবির ভেতরে লুকোনো তথ্য আছে")
        p += 2 + n
    end = data.find(b"\xff\xd9", p)
    last = data.rfind(b"\xff\xd9")
    if end < 0:
        bad.append("JPG ফাইলটা কাটা")
    elif data[last + 2:].strip(b"\0\r\n") or b"PK\x03\x04" in data[end:] or b"%PDF-" in data[end:]:
        bad.append("ছবির শেষে বাড়তি কিছু জোড়া আছে")


def mp4(data, bad):
    p, seen = 0, set()
    while p + 8 <= len(data):
        n, kind = struct.unpack(">I4s", data[p:p + 8])
        if n == 1 and p + 16 <= len(data):
            n = struct.unpack(">Q", data[p + 8:p + 16])[0]
        elif n == 0:
            n = len(data) - p
        if n < 8 or p + n > len(data):
            break
        seen.add(kind)
        if kind == b"moov" and re.search(rb"\xa9(?:ART|aut|cmt|nam|xyz)|artist|comment", data[p:p + n]):
            bad.append("ভিডিওর ভেতরে নাম বা মন্তব্য আছে")
        p += n
    if p != len(data) or b"moov" not in seen or b"mdat" not in seen:
        bad.append("ভিডিও ফাইলটা কাটা বা নষ্ট")


def pdf(data, bad, cannot, raw):
    if not data.startswith(b"%PDF-") or b"%%EOF" not in data[-2048:]:
        bad.append("PDF ফাইলটা কাটা বা নষ্ট")
        return
    opened, streams, total = [data], {}, 0
    for m in re.finditer(rb"(\d+) 0 obj\b", data):
        at, end = data.find(b"stream", m.end()), data.find(b"endobj", m.end())
        head = data[m.end():at]
        if at < 0 or end < at or b"FlateDecode" not in head or re.search(rb"/Subtype ?/Image", head):
            continue
        at += 8 if data[at + 6:at + 8] == b"\r\n" else 7
        d = zlib.decompressobj()
        try:
            out = d.decompress(data[at:], 50_000_000)
        except zlib.error:
            continue
        total += len(out)
        if total > MAX_OPEN:
            bad.append("খুললে অস্বাভাবিক বড় হয়")
            return
        streams[int(m[1])] = out
        opened.append(out)
    for d in opened:
        if d is not data:
            raw(d)
        if ACTIVE.search(d):
            bad.append("PDF-এর ভেতরে চালানোর মতো কিছু বা লুকোনো ফাইল আছে")
        if re.search(rb"/Author\s*(?:\((?!\))|<(?!>))", d) or re.search(rb"<dc:creator>.*?<rdf:li[^>]*>[^<]", d, re.S):
            bad.append("PDF-এর ভেতরে লেখকের নাম আছে")
    if re.search(rb"/Encrypt\s", data):
        bad.append("PDF-টা তালাবন্ধ")
    text = pdf_text(data, streams)
    if text:
        bad += [x for x in marks(text, False)]
        if re.search("[\u0900-\u0dff]", text):
            cannot.append("PDF-এর ভারতীয় হরফের লেখা যন্ত্র নিশ্চিত করে পড়তে পারে না")
    else:
        cannot.append("PDF-এর পাতার লেখা যন্ত্র পড়তে পারেনি")


def pdf_text(data, streams):
    """Words on the pages, for PDFs made by a browser. Enough to find a mark, not to read a book."""
    uni = {}
    for m in re.finditer(rb"(\d+) 0 obj\b", data):
        body = data[m.end():data.find(b"endobj", m.end())][:200_000]
        ref = re.search(rb"/ToUnicode (\d+) 0 R", body) if b"/Font" in body[:200] else None
        if not ref:
            continue
        table, cmap = {}, streams.get(int(ref[1]), b"")
        h = lambda x: bytes.fromhex(x.decode()).decode("utf-16-be", "replace")
        for block in re.findall(rb"beginbfchar(.*?)endbfchar", cmap, re.S):
            for a, b in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", block):
                table[int(a, 16)] = h(b)
        for block in re.findall(rb"beginbfrange(.*?)endbfrange", cmap, re.S):
            for a, b, c in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", block):
                first = h(c)
                for n in range(int(a, 16), min(int(b, 16), int(a, 16) + 70000) + 1):
                    table[n] = first[:-1] + chr(min(ord(first[-1]) + n - int(a, 16), 0x10FFFF)) if first else ""
        uni[int(m[1])] = (table, 2 if b"/Type0" in body else 1)
    fonts = {m[1]: int(m[2]) for m in re.finditer(rb"/(F\d+) (\d+) 0 R", data)}
    out = []
    for s in streams.values():
        if b"Tj" not in s and b"TJ" not in s:
            continue
        table, w = {}, 1
        for m in re.finditer(rb"/(F\d+) [\d.]+ Tf|<([0-9A-Fa-f\s]+)>|(\((?:[^()\\]|\\.)*\))|(ET|Td|Tm|T\*)", s, re.S):
            if m[1]:
                table, w = uni.get(fonts.get(m[1]), ({}, 1))
            elif m[4]:
                out.append("\n" if m[4] == b"ET" else "")
            else:
                if m[2]:
                    b = bytes.fromhex(re.sub(rb"\s", b"", m[2]).decode().ljust(2, "0")) if len(re.sub(rb"\s", b"", m[2])) % 2 == 0 else b""
                else:
                    esc = {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"f": b"\f"}
                    b = re.sub(rb"\\([0-7]{1,3}|.)", lambda q: bytes([int(q[1], 8) & 255]) if q[1][:1].isdigit() else esc.get(q[1], q[1]), m[3][1:-1], flags=re.S)
                out.append("".join(table.get(int.from_bytes(b[i:i + w], "big"), "") for i in range(0, len(b), w)))
    return "".join(out).strip()
