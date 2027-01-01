"""check: may the shop open? A clear yes or no, in Bengali, with what to do."""
import html, json, re, zipfile
from common import *
import listing, publish
from scan import look, SECRET, PATHS, MAIL
from pack import SELLER_KEYS, seller_settings

NEED = ("name", "contact", "seller", "address", "refund", "home")
NEED_BN = {"name": "দোকানের নাম (shopName)", "contact": "যোগাযোগের ইমেল", "seller": "বিক্রেতার নাম", "address": "বিক্রেতার ঠিকানা",
           "refund": "ফেরতের দিন (refundDays)", "home": "সাইটের ঠিকানা (site)"}


def texts(shop):
    """{language: texts} from lang/<code>.json."""
    out, bad = {}, []
    for rel, p in tree(shop.root / "lang", deep=False):
        m = re.fullmatch(r"([a-z]{2,3})\.json", rel)
        if m:
            try:
                out[m[1]] = json.loads(p.read_text("utf-8-sig"), object_pairs_hook=no_twice)
            except ValueError:
                bad.append(f"lang/{rel}: ভাষার ফাইলটা পড়া যায় না")
    return out, bad


def shape(v, at=""):
    """{place: number of entries}; lists may differ in length, because each language is written for itself."""
    if isinstance(v, dict):
        return {k: n for name, w in v.items() for k, n in shape(w, f"{at}.{name}".strip(".")).items()}
    return {at: len(v) if isinstance(v, list) else 1}


def look_all(shop, opening=False):
    """(reasons for no, things to know, version)."""
    bad, know = [], []
    try:
        files = publish.collect(shop)
    except Stop as e:
        return [str(e)], know, "-"
    version = publish.version_of(files)
    files = publish.public(files)
    products, settings, rules = shop.products(), shop.settings(), shop.rules()
    record = shop.release / "release.json"
    zips = read_json(record) if record.exists() else {}

    # 1. the shop itself
    full = seller_settings(shop)
    for k in NEED:
        if not setting(full, k):
            bad.append(f"{NEED_BN[k]} ফাঁকা। " + ("private/seller.json-এ লিখুন" if k in ("contact", "seller", "address") else "settings.json-এ লিখুন"))
    if setting(full, "home") and link_problem(setting(full, "home")):
        bad.append("সাইটের ঠিকানা: " + link_problem(setting(full, "home")))
    if setting(full, "refund") and not re.fullmatch(r"[1-9]\d{0,2}", setting(full, "refund")):
        bad.append("ফেরতের দিন একটা সংখ্যা হতে হবে")
    if any(settings.get(k) for k in SELLER_KEYS):
        bad.append("settings.json-এ মালিকের নাম, ঠিকানা বা যোগাযোগ আছে, অথচ সেটা সবার দেখার ভাণ্ডারে। private/seller.json-এ সরান")
    hosts = settings.get("payHosts")
    hosts = hosts if isinstance(hosts, list) and all(isinstance(h, str) for h in hosts) else []
    ours = rules.get("our_pages", [])
    shared = rules.get("shared_domains", [])
    for h in hosts + [o.removeprefix("https://").split("/")[0] for o in ours]:
        if link_problem(f"https://{h}/") or h.removeprefix("www.") in shared:
            bad.append(f"{clean(h, 50)}: এই ঠিকানায় যে কেউ দোকান খুলতে পারে, বা এটা পুরো ঠিকানা নয়। শুধু আমাদের দোকানের পুরো ঠিকানা লিখুন, যেমন amader-dokan.myinstamojo.com")

    # 2. page, pictures, languages
    words, b = texts(shop)
    bad += b
    for l in LANGS:
        if l not in words:
            bad.append(f"{LANG_BN[l]} ভাষার লেখা নেই (lang/{l})")
    if words:
        have = {l: {k: n for k, n in shape(w).items() if n} for l, w in words.items()}
        every = set().union(*have.values())
        for l in words:
            miss = sorted(every - have[l].keys())
            if miss:
                bad.append(f"{LANG_BN.get(l, l)} ভাষায় {len(miss)}টা লেখা কম, যেমন {miss[0]}")
        uneven = sorted(k for k in every if len({h.get(k) for h in have.values()}) > 1 and all(k in h for h in have.values()))
        if uneven:
            know.append("এক ভাষায় সারি কম, অন্য ভাষায় বেশি। ইচ্ছে করে করা কি না দেখুন: " + ", ".join(uneven[:5]))
    for l, w in words.items():
        for at, t in leaves(w):
            if not t.strip():
                bad.append(f"lang/{l}: {at} ফাঁকা")
            if re.search(r"<\s*(script|iframe|object|img|svg|style|link|form|meta|base)|\son\w+\s*=|javascript:", t, re.I):
                bad.append(f"lang/{l}: {at} লেখার ভেতরে কোড আছে")
            if not re.match(r"(draft|closed)", at.rsplit(".", 1)[-1], re.I) and marks(t):
                bad.append(f"lang/{l}: {at}: {marks(t)[0]}")
    pages = {n: d.decode("utf-8", "replace") for n, d in files.items() if n.endswith((".html", ".css"))}
    need = ["index.html"] + [f"{l}.html" for l in LANGS] + [f"{l}-{k}.html" for l in LANGS for k in [*products, *(words.get("en") or {}).get("pages", {})]]
    bad += [f"{n}: পাতাটা নেই" for n in need if n not in files]
    selling = [p for p in products.values() if p.get("status") == "on_sale" or opening and p.get("status") == "ready"]
    pay = {buy_link(p, l): f"{l}-{p['id']}.html" for p in selling for l in p.get("langs") or [] if buy_link(p, l)}
    home, draft = setting(full, "home").rstrip("/") + "/", set()
    for n, t in pages.items():
        refs = re.findall(r"""(?:src|href|poster|action)\s*=\s*["']([^"']+)["']|url\(\s*["']?([^"')]+)["']?\s*\)""", t)
        refs = [html.unescape(a or b).strip() for a, b in refs] + [x.split()[0] for s in re.findall(r'srcset="([^"]+)"', t) for x in s.split(",") if x.strip()]
        for ref in refs:
            if re.match(r"(?:[a-z][a-z0-9+.-]*:|//)", ref, re.I):
                if not (ref.startswith("mailto:") or ref.startswith("tel:") or len(home) > 9 and ref.startswith(home) or pay.get(ref) == n):
                    bad.append(f"{n}: বাইরের অচেনা লিংক: {clean(ref, 60)}")
                continue
            path = re.split(r"[?#]", ref)[0].lstrip("/").removeprefix("./")
            base = n.rsplit("/", 1)[0] + "/" if "/" in n and not ref.startswith("/") else ""
            at = re.sub(r"[^/]+/\.\./", "", base + path)
            if path and not {at, at + ".html"} & files.keys():
                bad.append(f"{n}: {clean(path, 60)} ফাইলটা নেই")
        for l, w in words.items():
            for at, x in leaves(w):
                if re.fullmatch(r"draft\w*|closed\w*|contactMissing|sellerMissing", at) and html.escape(x).replace("&#x27;", "&#39;") in t:
                    draft.add(n)
    if draft and not opening:
        bad.append(f"{len(draft)}টা পাতায় এখনও লেখা আছে যে বিক্রি শুরু হয়নি বা পাতাটা খসড়া, যেমন {min(draft)}। ওপরের তথ্য আর পণ্যের অবস্থা ঠিক হলে নিজেই সরবে")

    # 3. what is published: no secret, no private thing, nothing that is for sale
    sold = {h for z in zips.values() for h in [z["sha256"], *(v for k, v in z["files"].items() if k not in ("LICENCE.txt", "MADE-WITH.txt", "README.txt"))]}
    own = {str(v) for v in full.values() if v}
    for n, d in files.items():
        if SECRET.search(d) or PATHS.search(d):
            bad.append(f"{n}: গোপন চাবি বা কম্পিউটারের ভেতরের পথ আছে। এখনই সরান")
        if sha(d) in sold or d[:4] == b"PK\x03\x04" or d[:5] == b"%PDF-" or (not n.endswith((".js", ".html", ".css", ".json")) and (b"%PDF-1" in d or b"PK\x03\x04\x14" in d and b"PK\x05\x06" in d)):
            bad.append(f"{n}: এটা বিক্রির ফাইল বা তার ভেতরে বিক্রির ফাইল আছে। প্রকাশের ফোল্ডার থেকে সরান")
        if name_problem(n):
            bad.append(f"{clean(n)}: {name_problem(n)}")
        if n.startswith(("img/", "audio/")):
            bad += [f"{n}: {x}" for x in look(n, d)[0]]
        elif not n.startswith("fonts/"):
            for m in set(MAIL.findall(d)):
                if m.decode() not in own:
                    bad.append(f"{n}: অচেনা ইমেল ঠিকানা আছে")

    # 4. each thing for sale
    waiting = [i for i, p in products.items() if p.get("status") == "ready" and not opening]
    if not selling:
        bad.append("বিক্রির জন্য কোনো পণ্য চালু নেই। পণ্য পাশ হলে আর মালিক মানলে status “on_sale” হবে")
    if waiting:
        know.append("তৈরি, কিন্তু এখনও চালু নয়: " + ", ".join(waiting))
    links = {}
    for pid, p in products.items():
        if p not in selling:
            if p.get("status") == "on_sale" or p.get("status") not in ("coming", "checking", "ready"):
                bad.append(f"{pid}: অচেনা অবস্থা “{clean(p.get('status'), 20)}”")
            elif p.get("status") != "ready" and any(buy_link(p, l) for l in LANGS):
                bad.append(f"{pid}: বিক্রি শুরু হয়নি, অথচ কেনার লিংক আছে। লিংকটা সরান")
            continue
        if not p.get("langs"):
            bad.append(f"{pid}: কোন ভাষায় আছে তা লেখা নেই")
        for l in p.get("langs") or []:
            name = f"{pid}-{l}"
            url = buy_link(p, l)
            problem = link_problem(url, hosts) if url else "কেনার লিংক নেই"
            if not problem and not any(under(url, o, shared) for o in ours):
                problem = "লিংকটা আমাদের নিজের দোকানের পাতা কি না জানা নেই। ops/rules.json-এর our_pages-এ আমাদের পাতা লিখুন"
            if problem:
                bad.append(f"{name}: {problem}")
            elif url in links:
                bad.append(f"{name}: {links[url]}-এর সঙ্গে একই কেনার লিংক। ভুল ফাইল যেতে পারে")
            links[url] = name
            try:
                price, text = page_price(p, l), listing.read(shop, pid, l)
                if not price:
                    bad.append(f"{name}: পাতায় দাম নেই")
                elif price != text["price"]:
                    bad.append(f"{name}: দাম মেলে না: পাতায় {money(price)}, বিবরণে {money(text['price'])}। এক করুন")
                bad += [f"{name}: {x}" for x in text["problems"]]
                t = pages.get(f"{l}-{pid}.html", "")
                if not opening:
                    if f'href="{html.escape(url)}"' not in t:
                        bad.append(f"{name}: পাতায় কেনার বোতাম নেই বা অন্য জায়গায় যায়")
                    if not price or not all(shown(t, n) for n in price.values()) or offers(t) != price:
                        bad.append(f"{name}: পাতায় products.json-এর দাম দেখা যাচ্ছে না")
                for at, t in leaves(words.get(l) or {}):
                    if pid not in at.split("."):
                        continue
                    for m in MONEY.finditer(t):
                        if number(m[2] or m[3]) != price.get(SIGNS[(m[1] or m[4]).lower()]):
                            bad.append(f"{name}: lang/{l}-এর লেখায় অন্য দাম আছে ({m[0]})")
            except Stop as e:
                bad.append(f"{name}: {e}")
            want, z = checksum(p, l), shop.release / f"{name}.zip"
            if not re.fullmatch(r"[0-9a-f]{64}", want):
                bad.append(f"{name}: পাশ করা ফাইলের checksum লেখা নেই। product-checker পাশ করলে products.json-এ বসান")
            elif not z.is_file() or is_link(z):
                bad.append(f"{name}: ZIP নেই। pack চালান")
            elif sha_file(z) != want:
                bad.append(f"{name}: ফাইলটা পাশ করার পরে বদলেছে। আবার product-checker দেখবে")
            elif zipfile.ZipFile(z).testzip():
                bad.append(f"{name}: ZIP নষ্ট")
    if selling:
        know.append("পেমেন্ট সাইটে তোলা ফাইলটা এখান থেকে দেখা যায় না। নিজে একবার কিনে মিলিয়ে নিন")
    return list(dict.fromkeys(bad)), know, version


def offers(page):
    """The price that search engines read from the page."""
    try:
        data = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)[1])
        return {o["priceCurrency"]: number(o["price"]) for o in data["offers"]}
    except (TypeError, KeyError, ValueError, Stop):
        return {}


def under(url, page, shared=()):
    """Is url on our own page there? A whole host is enough only when it is our own name below a shared domain."""
    page = page.removeprefix("https://").rstrip("/")
    at = url.removeprefix("https://")
    own = any(page.endswith("." + d) and page != "www." + d for d in shared)
    return ("/" in page or own) and ".." not in at and "%" not in at and (at == page or at.startswith((page + "/", page + "?")))


def run(shop, opening=False):
    bad, know, version = look_all(shop, opening)
    print(f"দোকান খোলা যাবে? {'না' if bad else 'হ্যাঁ'}   (সংস্করণ {version})")
    if bad:
        report(f"আগে এই {len(bad)}টা ঠিক করতে হবে:", bad)
    if know:
        report("জেনে রাখুন:", know)
    print("কী করবেন: " + ("ওপরের প্রথমটা দিয়ে শুরু করুন, তারপর আবার check চালান।" if bad else f"রাজি থাকলে এই সংস্করণে হ্যাঁ বলুন: {version}"))
    return 1 if bad else 0
