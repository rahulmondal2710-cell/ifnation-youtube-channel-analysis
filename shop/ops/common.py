"""Shared parts: places, safe file reading, prices, links, page texts."""
import hashlib, json, os, re, stat, sys, unicodedata
from decimal import Decimal, InvalidOperation
from pathlib import Path

LANGS = ("hi", "en", "bn")          # every page needs these three
LANG_BN = {"bn": "বাংলা", "hi": "হিন্দি", "en": "ইংরেজি"}


class Stop(Exception):
    """A reason to refuse, in words the owner can read."""


class Shop:
    """Where everything lives. Tests use a shop of their own."""
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.out = self.root / "out"
        self.release = self.out / "release"
        self.private = self.root / "private"

    def rules(self):
        return read_json(self.root / "ops" / "rules.json")

    def products(self):
        data = read_json(self.root / "products.json")
        if isinstance(data, dict):
            data = data.get("products", data)
        if isinstance(data, dict):
            data = [dict(v, id=k) for k, v in data.items() if isinstance(v, dict)]
        if not isinstance(data, list) or not all(isinstance(p, dict) and isinstance(p.get("id"), str) for p in data):
            raise Stop("products.json পড়া যায়নি: পণ্যের তালিকা নেই।")
        ids = [p["id"] for p in data]
        if len(ids) != len(set(ids)):
            raise Stop("products.json-এ একই পণ্য দুবার আছে।")
        return {p["id"]: p for p in data}

    def settings(self):
        data = read_json(self.root / "settings.json")
        if not isinstance(data, dict):
            raise Stop("settings.json পড়া যায়নি।")
        return data


def no_twice(pairs):
    keys = [k for k, _ in pairs]
    if len(keys) != len(set(keys)):
        raise ValueError("same key twice")
    return dict(pairs)


def read_json(path):
    try:
        return json.loads(Path(path).read_text("utf-8-sig"), object_pairs_hook=no_twice)
    except FileNotFoundError:
        raise Stop(f"{Path(path).name} ফাইলটা নেই।")
    except (ValueError, OSError) as e:
        raise Stop(f"{Path(path).name} পড়া যায়নি ({type(e).__name__})।")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def sha_file(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def write(path, data):
    """Whole file or nothing."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    tmp.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
    os.replace(tmp, path)


def write_json(path, data):
    write(path, json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n")


def is_link(path):
    path = Path(path)
    return path.is_symlink() or path.is_junction()


def tree(top, deep=True):
    """Real files under top as (relative posix name, path). Links are refused, not followed."""
    top = Path(top)
    if is_link(top):
        raise Stop(f"{top.name} একটা লিংক, আসল ফোল্ডার নয়।")
    if not top.is_dir():
        raise Stop(f"{top.name} ফোল্ডারটা নেই।")
    found = []
    def go(d):
        for p in sorted(d.iterdir(), key=lambda p: p.name):
            if is_link(p):
                raise Stop(f"{p.relative_to(top).as_posix()} একটা লিংক। আসল ফাইলটা বসান।")
            if p.is_dir():
                if deep:
                    go(p)
            elif stat.S_ISREG(p.lstat().st_mode):
                found.append((p.relative_to(top).as_posix(), p))
            else:
                raise Stop(f"{p.name} সাধারণ ফাইল নয়।")
    go(top)
    return found


def inside(top, rel):
    """top/rel, only when it really stays inside top."""
    if not isinstance(rel, str) or "\\" in rel or ":" in rel or rel.startswith("/") or ".." in rel.split("/"):
        raise Stop(f"ভুল পথ: {clean(str(rel))}")
    p = Path(top)
    for part in rel.split("/"):
        p = p / part
        if is_link(p):
            raise Stop(f"{rel} একটা লিংক। আসল ফাইলটা বসান।")
    if not p.resolve().is_relative_to(Path(top).resolve()):
        raise Stop(f"ভুল পথ: {clean(rel)}")
    return p


BAD_NAME = re.compile(r'[<>:"|?*\\\x00-\x1f]|[. ]$|^ ')
RESERVED = re.compile(r"^(con|prn|aux|nul|com\d|lpt\d)(\.|$)", re.I)


def name_problem(name):
    """Why this name would fail on Windows or hide something; '' when fine."""
    if len(name) > 150:
        return "নামটা খুব লম্বা"
    for part in name.split("/"):
        if part in ("", ".", "..") or BAD_NAME.search(part) or RESERVED.match(part):
            return "নামটা Windows-এ চলবে না"
        if part.startswith("."):
            return "লুকোনো ফাইল"
        if len(part.encode("utf-8")) > 200:
            return "নামটা খুব লম্বা"
    if any(unicodedata.category(c) in ("Cc", "Cf", "Co", "Cs") and c not in "\u200c\u200d" for c in name):
        return "নামে অদৃশ্য অক্ষর আছে"
    return ""


def clean(text, limit=70):
    """Text from outside, safe to show: no control marks, no address, no phone, no formula."""
    text = "".join(c if unicodedata.category(c) not in ("Cc", "Cf", "Cs", "Co") or c in "\u200c\u200d" else " " for c in str(text))
    text = re.sub(r"\S+@\S+", "[ইমেল]", text)
    text = re.sub(r"\+?\d[\d \-]{7,}\d", "[নম্বর]", text)
    text = " ".join(text.split())[:limit]
    return "'" + text if text[:1] in "=+-@|" and text else text


# ---- marks that must never reach a buyer ----
def plain(text):
    return "".join(c for c in unicodedata.normalize("NFC", text) if unicodedata.category(c) != "Cf")


_W = r"(?<![A-Za-z]){}(?![A-Za-z])"
DRAFT = re.compile("|".join([_W.format("DRAFT")] + [re.escape(plain(w)) for w in ("খসড়া", "मसौदा", "मसौदे", "प्रारूप")]))
DRAFT_ANY = re.compile(DRAFT.pattern + "|" + _W.format("draft"), re.I)
EMPTY = re.compile(plain(r"\[\s*(?:owner|price|মালিক|দাম|मालिक|कीमत|दाम)[^\]\n]*\]"), re.I)
NOTE = re.compile(plain("|".join([_W.format("TODO"), _W.format("FIXME"), _W.format("TBD"), "lorem ipsum", r"^\s*\*\*\*.*",
    "was not checked", "not checked yet", "shop copy", r"(?<![\w/.])src/", "shop owner", "owner must", "owner to decide",
    "do not (?:copy|publish) this line", "internal note"])), re.I | re.M)
CODE = re.compile(r"<\s*/?\s*[a-z!?][^>]*>?|javascript\s*:|data\s*:\s*text/|&#|\{\{|\$\{|<%", re.I)


def marks(text, strict=True):
    """Draft marks, empty prices and notes to ourselves, each with its line."""
    text, found = plain(text), []
    for what, rx in (("খসড়ার চিহ্ন", DRAFT_ANY if strict else DRAFT), ("ফাঁকা ঘর", EMPTY), ("নিজেদের নোট", NOTE)):
        m = rx.search(text)
        if m:
            line = text.count("\n", 0, m.start()) + 1
            found.append(f"{what}, লাইন {line}: “{m.group(0).strip()[:50]}”")
    return found


# ---- prices ----
SIGNS = {"₹": "INR", "rs.": "INR", "rs": "INR", "inr": "INR", "रु.": "INR", "रु": "INR", "रुपये": "INR", "टका": "INR", "টাকা": "INR",
         "us$": "USD", "$": "USD", "usd": "USD", "€": "EUR", "eur": "EUR", "£": "GBP", "gbp": "GBP"}
_S = "|".join(sorted(map(re.escape, SIGNS), key=len, reverse=True))
_N = r"\d+(?:,\d{2,3})*(?:\.\d+)?"
MONEY = re.compile(rf"(?<![a-z\d])({_S})\s*({_N})|({_N})\s*({_S})(?![a-z])", re.I)


def number(text):
    """One exact amount, or Stop. 'Infinity', '=1+1' and '1e9' are not amounts."""
    t = "".join(str(unicodedata.digit(c)) if c.isdigit() else c for c in str(text).strip())
    if isinstance(text, bool) or not re.fullmatch(r"\d+(?:,\d{2,3})*(?:\.\d+)?", t):
        raise Stop(f"টাকার অঙ্ক পড়া যায়নি: {clean(text, 25)}")
    try:
        return Decimal(t.replace(",", ""))
    except InvalidOperation:
        raise Stop(f"টাকার অঙ্ক পড়া যায়নি: {clean(text, 25)}")


def parse_price(text):
    """'₹99 / $2' -> {'INR': 99, 'USD': 2}. Anything doubtful is refused."""
    t = unicodedata.normalize("NFC", str(text))
    t = "".join(str(unicodedata.digit(c)) if c.isdigit() else c for c in t)
    got = {}
    for m in MONEY.finditer(t):
        cur, n = SIGNS[(m[1] or m[4]).lower()], number(m[2] or m[3])
        if got.get(cur, n) != n or n <= 0:
            raise Stop(f"দামটা পরিষ্কার নয়: {clean(text, 40)}")
        got[cur] = n
    rest = re.sub(r"\d+(?:\.\d+)?\s*%", "", MONEY.sub("", t))
    if not got or re.search(r"\d", rest):
        raise Stop(f"দামটা পরিষ্কার নয়: {clean(text, 40)}")
    return got


def page_price(product, lang):
    """Price on the page for one edition as {currency: amount}; {} when not set.
    Reads {INR:{hi:99}}, {hi:{INR:99}}, {hi:'₹99'}, {INR:99} and '₹99'."""
    raw = product.get("price")
    if raw in (None, "", {}):
        return {}
    if not isinstance(raw, dict):
        return parse_price(raw)
    got = {}
    for k, v in raw.items():
        if re.fullmatch(r"[A-Z]{3}", k):
            v = v.get(lang) if isinstance(v, dict) else v
            if v not in (None, ""):
                got[k] = number(v) if re.fullmatch(r"[\d,.]+", str(v)) else parse_price(v).get(k)
        elif k == lang and v not in (None, "", {}):
            got.update({c: number(n) for c, n in v.items()} if isinstance(v, dict) else parse_price(v))
    if any(not n or n <= 0 for n in got.values()):
        raise Stop("দাম শূন্য বা ভুল।")
    return got


def money(prices):
    return ", ".join(f"{c} {n:.2f}" for c, n in sorted(prices.items())) or "নেই"


def shown(page, amount):
    """Is this amount written in the page? 1,299 and 1299.00 count, 199 inside 1990 does not."""
    page = "".join(str(unicodedata.digit(c)) if c > "\x7f" and c.isdigit() else c for c in page)
    n = f"{amount.normalize():f}"
    whole, _, part = n.partition(".")
    return re.search(r"(?<![\d.,])" + ",?".join(whole) + (rf"\.{part}0*" if part else r"(?:\.0+)?") + r"(?![\d]|[.,]\d)", page) is not None


def per_lang(product, names, lang):
    for n in names:
        v = product.get(n)
        if isinstance(v, dict):
            v = v.get(lang)
        if v:
            return str(v)
    return ""


def buy_link(product, lang):
    return per_lang(product, ("buy", "buy_link", "link"), lang)


def checksum(product, lang):
    return per_lang(product, ("checksum", "sha256"), lang).lower().removeprefix("sha256:").strip()


URL = re.compile(r"https://([a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+)(/[A-Za-z0-9._~/%?=&+-]*)?")


def link_problem(url, hosts=None):
    """'' when url is a plain https link, on exactly one of the allowed hosts when given."""
    m = URL.fullmatch(url or "")
    if not m:
        return "লিংকটা সাধারণ https লিংক নয়"
    if "xn--" in m[1] or re.fullmatch(r"[\d.]+", m[1]):
        return "লিংকের ঠিকানা সন্দেহজনক"
    if hosts is not None and m[1] not in hosts:
        return f"{m[1]} আমাদের অনুমোদিত পেমেন্ট সাইট নয়"
    return ""


# ---- settings, whatever the exact spelling ----
NAMES = {"name": ("name", "shop_name", "shopName", "shop"), "contact": ("contact", "email", "contact_email", "contactEmail"),
         "seller": ("seller_name", "sellerName", "seller"), "address": ("seller_address", "sellerAddress", "address"),
         "refund": ("refund_days", "refundDays", "refund"), "home": ("home", "home_address", "homeAddress", "home_url", "url", "site")}


def setting(s, key, lang="bn"):
    for n in NAMES[key]:
        v = s.get(n)
        if isinstance(v, dict) and n == "seller":
            v = v.get("name")
        if v is None and key in ("seller", "address") and isinstance(s.get("seller"), dict):
            v = s["seller"].get("name" if key == "seller" else "address")
        if isinstance(v, dict):
            v = v.get(lang) or v.get("en")
        if v not in (None, "", []) and not isinstance(v, (bool, dict, list)):
            return str(v).strip()
    return ""


def leaves(v, at=""):
    """(path, text) for every text inside."""
    if isinstance(v, dict):
        for k, x in v.items():
            yield from leaves(x, f"{at}.{k}" if at else str(k))
    elif isinstance(v, list):
        for n, x in enumerate(v):
            yield from leaves(x, f"{at}.{n}")
    elif isinstance(v, str):
        yield at, v


def report(title, lines):
    print(title)
    for x in lines:
        print(" -", x)


def utf8_console():
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
