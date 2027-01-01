"""pack: one clean ZIP for each language edition."""
import fnmatch, io, os, unicodedata, zipfile
from common import *
from scan import look, ext, FOR_BUYERS
import listing

README = {
"bn": """{title}

কেনার জন্য ধন্যবাদ।

এই ফোল্ডারে আছে:
{files}

কীভাবে খুলবেন
1. আগে ZIP ফাইলটা খুলে (Windows-এ ডান ক্লিক, "Extract all"; ফোনে ফাইলটায় চাপ দিন) সব ফাইল বের করে নিন।
2. {open}
3. কোনো ফাইল না খুললে বা বিবরণের সঙ্গে না মিললে আমাদের লিখুন: {contact}

ব্যবহারের নিয়ম LICENCE.txt ফাইলে আছে। এটি তৈরিতে এআই (AI) টুলের সাহায্য নেওয়া হয়েছে।
{shop}
""",
"hi": """{title}

खरीदने के लिए धन्यवाद।

इस फ़ोल्डर में है:
{files}

कैसे खोलें
1. पहले ZIP फ़ाइल खोलकर (Windows में राइट क्लिक, "Extract all"; फ़ोन में फ़ाइल पर टैप करें) सारी फ़ाइलें बाहर निकाल लें।
2. {open}
3. कोई फ़ाइल न खुले या विवरण से मेल न खाए, तो हमें लिखें: {contact}

इस्तेमाल के नियम LICENCE.txt में हैं। इसे बनाने में एआई (AI) टूल की मदद ली गई है।
{shop}
""",
"en": """{title}

Thank you for buying this.

In this folder:
{files}

How to open it
1. Unpack the ZIP first (Windows: right-click, "Extract all"; phone: tap the file) and take all files out.
2. {open}
3. If a file does not open or does not match its description, write to us: {contact}

What you may do with it is in LICENCE.txt. AI tools helped to make it.
{shop}
"""}
OPEN = {
"bn": {".pdf": "PDF যেকোনো ফোন বা কম্পিউটারে খোলে।", ".epub": "EPUB খুলতে বই পড়ার অ্যাপ লাগে, যেমন Google Play Books বা Apple Books।", ".xlsx": "XLSX খুলতে Excel বা Google Sheets লাগে।", "": "ফাইলগুলো আপনার নিজের প্রোগ্রামে খুলুন।"},
"hi": {".pdf": "PDF किसी भी फ़ोन या कंप्यूटर पर खुलती है।", ".epub": "EPUB के लिए किताब पढ़ने वाला ऐप चाहिए, जैसे Google Play Books या Apple Books।", ".xlsx": "XLSX के लिए Excel या Google Sheets चाहिए।", "": "फ़ाइलें अपने प्रोग्राम में खोलें।"},
"en": {".pdf": "PDF files open on any phone or computer.", ".epub": "EPUB needs a reading app, such as Google Play Books or Apple Books.", ".xlsx": "XLSX needs Excel or Google Sheets.", "": "Open the files in your own program."}}


def text_file(t):
    """The same bytes every time, and readable in old Notepad too."""
    return ("\ufeff" + t.replace("\r\n", "\n").strip("\n\ufeff").replace("\n", "\r\n") + "\r\n").encode("utf-8")


def zip_bytes(files, target):
    """No dates, no user names, no compression: the same input gives the same ZIP on every computer."""
    with zipfile.ZipFile(target, "w", zipfile.ZIP_STORED) as z:
        for name in sorted(files):
            i = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            i.create_system, i.external_attr = 3, 0o100644 << 16
            z.writestr(i, files[name])


def edition_files(shop, pid, lang):
    """(files {name: bytes}, left out, problems, cannot). Every file is read once: what is checked is what is packed."""
    rule = shop.rules()["products"].get(pid)
    if not rule:
        raise Stop("ops/rules.json-এ এই পণ্যের নিয়ম লেখা নেই।")
    if lang not in rule["editions"]:
        raise Stop("ops/rules.json-এ এই ভাষার ফোল্ডার লেখা নেই।")
    top, deep = inside(shop.out, rule["folder"]), rule.get("tree", False)
    twins = {}
    for d, subs, names in os.walk(top):
        for n in names:
            s = os.lstat(os.path.join(d, n))
            twins[s.st_dev, s.st_ino] = twins.get((s.st_dev, s.st_ino), 0) + 1
    files, left, bad, cannot, counts = {}, [], [], [], dict.fromkeys(rule["files"], 0)
    for part in rule["editions"][lang]:
        for rel, p in tree(inside(top, part) if part != "." else top, deep):
            if not any(fnmatch.fnmatchcase(rel.rsplit("/", 1)[-1].lower(), w) for w in rule["files"]):
                left.append(rel)
                continue
            name = unicodedata.normalize("NFC", f"{part}/{rel}" if deep and len(rule["editions"][lang]) > 1 else rel)
            s = os.lstat(p)
            if s.st_nlink > twins.get((s.st_dev, s.st_ino), 1):
                bad.append(f"{rel}: ফাইলটা পণ্যের ফোল্ডারের বাইরের একটা ফাইলের সঙ্গে জোড়া (hard link)")
            if name_problem(name):
                bad.append(f"{clean(name)}: {name_problem(name)}")
            if name.lower() in map(str.lower, files):
                bad.append(f"{name}: একই নাম দুবার (Windows-এ একটাই থাকবে)")
            if ext(name) not in FOR_BUYERS:
                bad.append(f"{clean(name)}: এই ধরনের ফাইল ক্রেতাকে দেওয়া হয় না")
                continue
            data = p.read_bytes()
            b, c = look(name, data, mail=not ext(name) == ".txt" or "OFL" not in name)
            bad += [f"{name}: {x}" for x in b]
            cannot += [f"{name}: {x}" for x in c]
            files[name] = data
            for w in rule["files"]:
                counts[w] += fnmatch.fnmatchcase(name.rsplit("/", 1)[-1].lower(), w)
    for w, want in rule["files"].items():
        if counts[w] < want:
            bad.append(f"{w} ফাইল {counts[w]}টা, দরকার অন্তত {want}টা")
        elif not deep and counts[w] > want:
            bad.append(f"{w} ফাইল {counts[w]}টা, থাকার কথা {want}টা")
    return files, left, bad, cannot


def near(shop, pid, lang, names):
    """A text beside the edition; only an edition that lives in the main folder uses the main one."""
    rule = shop.rules()["products"][pid]
    top = inside(shop.out, rule["folder"])
    for part in [lang] + rule["editions"][lang] + (["."] if rule.get("tree") and "listing" not in names[0].lower() else []):
        try:
            d = top if part == "." else inside(top, part)
        except Stop:
            raise
        for n in names:
            if d.is_dir():
                for p in d.iterdir():
                    if p.name == n:
                        if is_link(p):
                            raise Stop(f"{n} একটা লিংক।")
                        return p.read_bytes()
    return None


def build(shop, pid, lang):
    """(files, problems, notes, prices) for one edition. Nothing is written."""
    product = shop.products().get(pid)
    if not product:
        raise Stop("products.json-এ এই পণ্য নেই।")
    files, left, bad, cannot = edition_files(shop, pid, lang)
    text, price = None, {}
    try:
        text = listing.read(shop, pid, lang)
        bad += text["problems"]
        price = page_price(product, lang)
        if not price:
            bad.append("products.json: দাম ফাঁকা")
        elif text["price"] and text["price"] != price:
            bad.append(f"দাম মেলে না: পাতায় {money(price)}, বিবরণে {money(text['price'])}")
    except Stop as e:
        bad.append(str(e))
    for names, new, must in ((("BUYER_LICENCE.txt",), "LICENCE.txt", True), (("LICENCES.txt",), "MADE-WITH.txt", False)):
        raw = near(shop, pid, lang, names)
        if raw is None:
            if must:
                bad.append(f"{names[0]} নেই")
            continue
        b, _ = look(names[0], raw, strict=must, mail=must)
        bad += [f"{names[0]}: {x}" for x in b]
        files[new] = text_file(raw.decode("utf-8-sig", "replace"))
    s = seller_settings(shop)
    contact, name = setting(s, "contact", lang), setting(s, "name", lang)
    if not contact:
        bad.append("ক্রেতা কোথায় লিখবেন তা ঠিক হয়নি (private/seller.json-এ email)")
    if not name:
        bad.append("দোকানের নাম ঠিক হয়নি (shopName)")
    if lang not in README:
        bad.append(f"{lang} ভাষায় README লেখা নেই")
    elif text:
        kinds = [e for e in (".pdf", ".epub", ".xlsx") if any(ext(f) == e for f in files)] or [""]
        readme = README[lang].format(title=text["title"], files="\n".join("- " + f for f in sorted(files)),
                                     open=" ".join(OPEN[lang][k] for k in kinds), contact=contact, shop=name)
        files["README.txt"] = text_file(readme)
    return files, bad, cannot, left, price


def run(shop, only=None):
    """Packs every edition that is finished. 0 when all asked editions were packed."""
    products, rules = shop.products(), shop.rules()["products"]
    wanted = [only] if only else [p for p, v in products.items() if v.get("status") in ("checking", "ready", "on_sale")]
    done = failed = 0
    for pid in wanted:
        if pid not in products:
            raise Stop(f"{clean(pid)} নামে কোনো পণ্য নেই।")
        for lang in products[pid].get("langs") or list(rules.get(pid, {}).get("editions", {})):
            try:
                files, bad, cannot, left, price = build(shop, pid, lang)
            except Stop as e:
                files, bad, cannot, left, price = {}, [str(e)], [], [], {}
            name = f"{pid}-{lang}"
            if bad:
                failed += 1
                report(f"থামানো হয়েছে: {name}", dict.fromkeys(bad))
                continue
            target = shop.release / f"{name}.zip"
            target.parent.mkdir(parents=True, exist_ok=True)
            part = target.with_name(name + ".zip.part")
            zip_bytes(files, part)
            with zipfile.ZipFile(part) as z:
                if z.testzip() or {n: sha(z.read(n)) for n in z.namelist()} != {n: sha(d) for n, d in files.items()}:
                    part.unlink()
                    raise Stop(f"{name}: ZIP ঠিকমতো লেখা হয়নি। ডিস্কে জায়গা আছে কি না দেখুন।")
            os.replace(part, target)
            record = shop.release / "release.json"
            all_ = read_json(record) if record.exists() else {}
            all_[name] = {"sha256": sha_file(target), "size": target.stat().st_size, "files": {n: sha(d) for n, d in files.items()}}
            write_json(record, all_)
            done += 1
            report(f"তৈরি: {target.name} ({all_[name]['size'] / 1e6:.1f} MB)", [f"checksum {all_[name]['sha256']}"]
                   + [f"মানুষকে দেখতে হবে: {x}" for x in cannot[:5]] + ([f"আরও {len(cannot) - 5}টা ফাইল"] if len(cannot) > 5 else [])
                   + ([f"ZIP-এ দেওয়া হয়নি: {', '.join(clean(x, 40) for x in left if x.lower() not in ('listing.txt', 'buyer_licence.txt', 'licences.txt'))}"] if left else []))
    print(f"তৈরি {done}, থামানো {failed}")
    return 0 if done and not failed else 1


def seller_settings(shop):
    """Public settings plus the seller's private details."""
    s = shop.settings()
    private = shop.private / "seller.json"
    if private.exists():
        if is_link(private):
            raise Stop("private/seller.json একটা লিংক।")
        own = read_json(private)
        if not isinstance(own, dict) or set(own) - SELLER_KEYS:
            raise Stop("private/seller.json-এ অচেনা ঘর আছে। চলবে শুধু: " + ", ".join(sorted(SELLER_KEYS)))
        s = {**s, **own}
    return s


SELLER_KEYS = {"email", "phone", "sellerName", "sellerAddress", "grievanceName", "grievanceContact"}
