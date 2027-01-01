"""watch: the daily look at the open shop. Only reads; buys nothing, changes nothing."""
import datetime, json, os, re, socket, ssl, time, urllib.error, urllib.request
from urllib.parse import quote, urlsplit
from common import *
import publish

LIMIT = 20_000_000


class Unknown(Exception):
    """Could not be checked: neither good nor bad."""


class Gone(Exception):
    pass


def fetch(url, hosts, test=False):
    """The bytes behind url. Every hop must be https on an allowed host."""
    def ok(u):
        s = urlsplit(u)
        return not s.username and (s.scheme == "https" and s.hostname in hosts and s.port in (None, 443) or test and s.hostname == "127.0.0.1")

    class Hop(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, new):
            if not ok(new):
                raise Gone(f"অন্য সাইটে পাঠিয়ে দিচ্ছে: {clean(urlsplit(new).hostname or '?', 50)}")
            return super().redirect_request(req, fp, code, msg, headers, new)
    if not ok(url):
        raise Gone("লিংকটা অনুমোদিত সাইটে নয়")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; link-check)", "Cache-Control": "no-cache", "Accept-Encoding": "identity"})
        with urllib.request.build_opener(Hop).open(req, timeout=20) as r:
            data, want = r.read(LIMIT + 1), r.headers.get("Content-Length")
            if want and want.isdigit() and len(data) < min(int(want), LIMIT):
                raise Unknown("মাঝপথে কেটে গেছে")
            return data
    except urllib.error.HTTPError as e:
        if e.code in (404, 410):
            raise Gone(f"পাতা নেই ({e.code})")
        raise Unknown(f"সাইট উত্তর দিতে চায়নি ({e.code})")
    except urllib.error.URLError as e:
        if isinstance(e.reason, ssl.SSLCertVerificationError):
            raise Gone("নিরাপত্তার সার্টিফিকেট ঠিক নয়")
        raise Unknown("পৌঁছানো যায়নি")
    except (OSError, ValueError, __import__("http.client").client.HTTPException):
        raise Unknown("পৌঁছানো যায়নি")


def cert_days(host, port=443, context=None, now=None):
    try:
        with socket.create_connection((host, port), timeout=15) as s:
            with (context or ssl.create_default_context()).wrap_socket(s, server_hostname=host) as t:
                return int((ssl.cert_time_to_seconds(t.getpeercert()["notAfter"]) - (now or time.time())) // 86400)
    except ssl.SSLCertVerificationError:
        return -1
    except OSError:
        raise Unknown("সার্টিফিকেট পড়া যায়নি")


def look(shop, test=False, days=cert_days):
    """(problems, could not check, good)."""
    bad, unknown, good = [], [], []
    history = publish.live(shop)
    if not history:
        raise Stop("দোকান এখনও প্রকাশ হয়নি, তাই দেখার কিছু নেই।")
    files = publish.kept(shop, history[-1])
    s = json.loads(files["@settings.json"])
    home = setting(s, "home").rstrip("/") + "/"
    host = urlsplit(home).hostname
    first, same, products = None, 0, json.loads(files["@products.json"])
    price = {f"{l}-{p['id']}.html": page_price(p, l) for p in products if p.get("status") == "on_sale" for l in p.get("langs") or []}
    for n in sorted(publish.public(files), key=lambda n: n != "index.html"):
        if n.startswith("_") or n == "404.html":
            continue
        try:
            data = fetch(home + ("" if n == "index.html" else quote(n)), {host}, test)
            if n == "index.html":
                first = data
            if data == files[n]:
                same += 1
            else:
                gone = n in price and not all(shown(data.decode("utf-8", "replace"), a) for a in price[n].values())
                bad.append(f"{n} বদলে গেছে, আমরা বদলাইনি।" + (f" আমাদের দাম {money(price[n])} আর দেখা যাচ্ছে না!" if gone else ""))
        except Gone as e:
            bad.append(f"{n}: {e}")
        except Unknown as e:
            unknown.append(f"{n}: {e}")
            if n == "index.html":
                break
    if first is not None:
        good.append(f"পাতা খুলছে, {same}টা ফাইল হুবহু ঠিক")
        for n in ("private/seller.json", "private/host.json", "ops/rules.json", "out/release/release.json", ".git/config"):
            try:
                if fetch(home + n, {host}, test) != first:
                    bad.append(f"{n} বাইরে থেকে দেখা যাচ্ছে! এখনই হোস্ট থেকে সরান")
            except (Gone, Unknown):
                pass
    try:
        left = days(host)
        (bad if left < 14 else good).append(f"সার্টিফিকেট আর {left} দিন চলবে" if left >= 0 else "সার্টিফিকেট ঠিক নয় বা মেয়াদ শেষ")
    except Unknown as e:
        unknown.append(str(e))
    hosts, alive = set(s.get("payHosts") or []), 0
    for p in products:
        if p.get("status") != "on_sale":
            continue
        for l in p.get("langs") or []:
            name = f"{p['id']}-{l}"
            try:
                html = fetch(buy_link(p, l), hosts, test).decode("utf-8", "replace")
                alive += 1
                if not any(shown(html, a) for a in page_price(p, l).values()):
                    unknown.append(f"{name}: পেমেন্টের পাতায় আমাদের দাম ({money(page_price(p, l))}) খুঁজে পাইনি। নিজে খুলে দেখুন")
            except Gone as e:
                bad.append(f"{name}: কেনার লিংক কাজ করছে না: {e}")
            except Unknown as e:
                unknown.append(f"{name}: কেনার লিংক: {e}")
    good.append(f"{alive}টা কেনার লিংক খুলছে")
    unknown.append("কেনার পরে ফাইল আসে কি না, তা না কিনে জানা যায় না")
    return bad, unknown, good


def run(shop, test=False, days=cert_days):
    bad, unknown, good = look(shop, test, days)
    day = datetime.date.today().isoformat()
    lines = [f"দোকানের রোজের দেখা, {day}", "অবস্থা: " + ("সমস্যা আছে" if bad else "যা দেখা গেছে সব ঠিক")]
    for title, part in (("সমস্যা:", bad), ("দেখা যায়নি:", unknown), ("ঠিক আছে:", good)):
        if part:
            lines += [title] + [f" - {x}" for x in part]
    if bad:
        lines.append("কী করবেন: আমরা কিছু না বদলে থাকলে publish --back দিন, আর shop-manager-কে জানান।")
    text = "\n".join(lines)
    write(shop.private / "watch" / f"{day}.txt", text.encode("utf-8-sig"))
    print(text)
    return 1 if bad else 0
