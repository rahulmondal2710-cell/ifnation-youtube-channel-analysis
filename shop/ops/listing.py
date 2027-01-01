"""listing: the text, cover and settings to paste into the payment company's product page."""
import re
from common import *
from scan import SECRET, PATHS, ext

PRICE_LINE = re.compile(r"^\s*(?:Price|दाम|कीमत|क़ीमत|मूल्य|দাম|মূল্য)\s*[:：]\s*(.*)$", re.I | re.M)
TITLE_LINE = re.compile(r"^\s*(?:Title|शीर्षक|শিরোনাম|নাম)\s*:?\s*$", re.I)
AI = re.compile(plain("(?<![A-Za-z])AI(?![A-Za-z])|এআই|एआई"))


def read(shop, pid, lang):
    """{title, body, price, problems}. Needs the product's listing in this language."""
    import pack
    raw = pack.near(shop, pid, lang, ("LISTING.txt", "listing.txt"))
    if raw is None:
        raise Stop("এই ভাষায় বিবরণ (LISTING.txt) নেই")
    try:
        t = raw.decode("utf-8-sig").replace("\r\n", "\n")
    except UnicodeError:
        raise Stop("বিবরণের লেখাটা UTF-8 নয়")
    bad = ["বিবরণ: " + x for x in marks(t)]
    if CODE.search(t):
        bad.append(f"বিবরণ: লেখার ভেতরে কোড আছে: “{clean(CODE.search(t)[0], 30)}”")
    if SECRET.search(raw) or PATHS.search(raw):
        bad.append("বিবরণ: গোপন চাবি বা কম্পিউটারের পথ আছে")
    if any(unicodedata.category(c) in ("Cc", "Cf") and c not in "\n\t\u200c\u200d" for c in t):
        bad.append("বিবরণ: অদৃশ্য অক্ষর আছে")
    price, lines = {}, PRICE_LINE.findall(t)
    try:
        if len(lines) != 1 or not lines[0].strip():
            raise Stop("দামের লাইন নেই বা একাধিক আছে (যেমন “Price: INR 99”)" if len(lines) != 1 else "দাম ফাঁকা")
        price = parse_price(lines[0])
    except Stop as e:
        bad.append("বিবরণ: " + str(e))
    if not AI.search(plain(t)):
        bad.append("বিবরণ: এআই-এর কথা বলা নেই")
    rows = [x for x in t.split("\n")]
    while rows and (not rows[0].strip() or TITLE_LINE.match(rows[0]) or rows[0].lstrip().startswith("***")):
        rows.pop(0)
    title = rows.pop(0).strip() if rows else ""
    if not title:
        bad.append("বিবরণ: শিরোনাম নেই")
    body = PRICE_LINE.sub("", "\n".join(rows)).strip()
    ai = next((x.strip() for x in body.split("\n") if AI.search(plain(x)) and len(x) > 15), "")
    return {"title": title, "body": body, "price": price, "ai": ai, "problems": bad}


def run(shop, only=None):
    import pack
    products, rules = shop.products(), shop.rules()
    how = rules.get("listing", {})
    record = shop.release / "release.json"
    zips = read_json(record) if record.exists() else {}
    s, done, failed = pack.seller_settings(shop), 0, 0
    for pid, p in products.items():
        if only and pid != only or not only and p.get("status") not in ("checking", "ready", "on_sale"):
            continue
        for lang in p.get("langs") or []:
            name, bad = f"{pid}-{lang}", []
            try:
                text = read(shop, pid, lang)
                bad += text["problems"]
                price = page_price(p, lang)
                if not price or text["price"] and price != text["price"]:
                    bad.append(f"দাম মেলে না: পাতায় {money(price)}, বিবরণে {money(text['price'])}")
                if len(text["title"]) > how.get("title_limit", 10 ** 6):
                    bad.append(f"শিরোনাম {len(text['title'])} অক্ষর, সীমা {how['title_limit']}")
                cover = inside(shop.root / "img", str(p.get("cover", "")).replace("{lang}", lang))
                if not p.get("cover") or not cover.is_file():
                    bad.append("মলাটের ছবি নেই")
                target = shop.release / f"{name}.zip"
                if name not in zips or not target.is_file() or sha_file(target) != zips[name]["sha256"]:
                    bad.append("ZIP তৈরি হয়নি বা বদলে গেছে। আগে pack চালান")
                if not setting(s, "refund"):
                    bad.append("ফেরতের দিন ঠিক হয়নি (refundDays)")
            except Stop as e:
                bad.append(str(e))
            if bad:
                failed += 1
                report(f"থামানো হয়েছে: {name}", dict.fromkeys(bad))
                continue
            values = {"title": text["title"], "description": text["body"], "price": money(price), "cover": "cover" + ext(cover.name),
                      "file": f"{name}.zip  (sha256 {zips[name]['sha256']})", "type": "Digital download, one file", "ai": text["ai"],
                      "refund": f"{setting(s, 'refund')} days"}
            folder = shop.release / "listing" / name
            write(folder / values["cover"], cover.read_bytes())
            write(folder / "paste-this.txt", "\r\n\r\n".join(f"== {label} ==\r\n" + str(values[key]).replace("\n", "\r\n")
                  for label, key in how["fields"].items()).encode("utf-8-sig"))
            done += 1
            print(f"তৈরি: {folder.relative_to(shop.root).as_posix()}/paste-this.txt")
    if done and not how.get("labels_checked"):
        print(f"{how.get('checkout', 'পেমেন্ট সাইট')}-এর ফর্মে ঘরগুলোর আসল নাম এখনও মিলিয়ে দেখা হয়নি। অর্থ দেখে বসান।")
    print(f"তৈরি {done}, থামানো {failed}")
    return 0 if done and not failed else 1
