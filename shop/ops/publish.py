"""publish: the page's own builder makes a folder with only the public files. Nothing is sent without a host and the owner's yes for this very version."""
import json, os, re, shutil, subprocess
from common import *

FOLDERS = {"img", "fonts", "audio"}
TOP = {".html", ".css", ".js", ".ico", ".webmanifest"}
NAMED = {"_headers", "_redirects", "robots.txt", "sitemap.xml"}
DEEP = {".jpg", ".jpeg", ".png", ".webp", ".avif", ".svg", ".ico", ".mp3", ".mp4", ".webm", ".woff", ".woff2", ".ttf", ".otf", ".txt"}
DATA = {"@products.json", "@settings.json"}     # kept beside a version for watch, never published


def build_page(shop, folder):
    """shop/build.mjs (shop-website's work) writes the pages, with the seller's private details, into folder."""
    node = shutil.which("node")
    if not node or not (shop.root / "build.mjs").is_file():
        raise Stop("পাতা বানানো যায়নি: Node.js বা shop/build.mjs নেই।")
    r = subprocess.run([node, str(shop.root / "build.mjs"), "--out", str(folder)], capture_output=True, encoding="utf-8", errors="replace", timeout=180)
    if r.returncode:
        raise Stop("পাতা বানানো যায়নি: " + clean((r.stderr or r.stdout).strip().split("\n")[0], 200))


def collect(shop):
    """{public name: bytes}, freshly built, plus the two data files. Anything unexpected in the folder stops it."""
    folder = shop.release / "page"
    folder.parent.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(folder, ignore_errors=True)
    build_page(shop, folder)
    files = {}
    for rel, p in tree(folder):
        end, parts = os.path.splitext(rel)[1].lower(), rel.split("/")
        if not (rel in NAMED or len(parts) == 1 and end in TOP or parts[0] in FOLDERS and end in DEEP) or name_problem(rel):
            raise Stop(f"প্রকাশের ফোল্ডারে এই ফাইল থাকার কথা নয়: {clean(rel)}")
        files[rel] = p.read_bytes()
    files["@products.json"] = (shop.root / "products.json").read_bytes()
    files["@settings.json"] = (shop.root / "settings.json").read_bytes()
    return files


def public(files):
    return {n: d for n, d in files.items() if n not in DATA}


def version_of(files):
    return sha("\n".join(f"{n}\t{sha(d)}" for n, d in sorted(files.items())).encode("utf-8"))[:16]


def load(folder):
    return {**{rel: p.read_bytes() for rel, p in tree(folder / "public")}, **{"@" + rel: p.read_bytes() for rel, p in tree(folder / "data")}}


def live(shop):
    f = shop.release / "live.json"
    return read_json(f)["history"] if f.exists() else []


def prices(files):
    try:
        data = json.loads(files["@products.json"])
        return {f"{p['id']}-{l}": money(page_price(p, l)) for p in data for l in p.get("langs") or []}
    except (KeyError, ValueError, TypeError, AttributeError, Stop):
        return {}


def changes(old, new):
    out = [f"নতুন: {n}" for n in sorted(new.keys() - old.keys() - DATA)] + [f"সরবে: {n}" for n in sorted(old.keys() - new.keys())]
    out += [f"বদলাবে: {n}" for n in sorted((new.keys() & old.keys()) - DATA) if new[n] != old[n]]
    a, b = prices(old), prices(new)
    return [f"দাম: {k}: {a.get(k, 'নেই')} → {b.get(k, 'নেই')}" for k in sorted(a.keys() | b.keys()) if a.get(k, "নেই") != b.get(k, "নেই")] + out


def kept(shop, version):
    """A kept version, only when nobody touched it since."""
    if not re.fullmatch(r"[0-9a-f]{16}", version):
        raise Stop("সংস্করণের নম্বর ঠিক নয়।")
    folder = shop.release / "site" / version
    files = load(folder)
    if version_of(files) != version:
        raise Stop(f"রাখা সংস্করণ {version} পরে বদলে গেছে। এটা পাঠানো হবে না।")
    return files


def host(shop):
    f = shop.private / "host.json"
    if not f.exists():
        return None
    h = read_json(f)
    target = Path(str(h.get("path", "")))
    if h.get("kind") == "manual":
        return "manual"
    if h.get("kind") != "folder" or not target.is_absolute():
        raise Stop('হোস্ট ঠিক নয়: private/host.json-এ {"kind": "folder", "path": "পুরো পথ"} বা {"kind": "manual"} থাকতে হবে।')
    if is_link(target) or not target.is_dir():
        raise Stop("হোস্টের ফোল্ডারটা নেই বা লিংক।")
    if target.resolve().is_relative_to(shop.root) or shop.root.is_relative_to(target.resolve()):
        raise Stop("হোস্টের ফোল্ডার দোকানের ফোল্ডারের ভেতরে বা ওপরে হতে পারে না।")
    return target


def send(shop, target, files, old, version):
    """Pictures and texts first, the page last, then old files of ours. Files we did not put there stay."""
    files, old = public(files), public(old)
    if target == "manual":
        print("হোস্টের পাতায় এই ফোল্ডারটা নিজে তুলুন:", shop.release / "site" / version / "public")
        return
    for n in sorted(files, key=lambda n: (n == "index.html", n.endswith((".html", ".json")), n)):
        inside(target, n)
        write(target / n, files[n])
    for n in old.keys() - files.keys():
        inside(target, n).unlink(missing_ok=True)
    if any((target / n).read_bytes() != d for n, d in files.items()):
        raise Stop("হোস্টের ফোল্ডারে সব ফাইল ঠিকমতো পৌঁছায়নি। আবার চালান, বা publish --back দিন।")


def run(shop, yes=None, back=False):
    history = live(shop)
    if back:
        if len(history) < 2:
            raise Stop("ফেরার মতো আগের সংস্করণ নেই।")
        target = host(shop)
        if not target:
            raise Stop("হোস্ট ঠিক করা নেই, তাই কিছু পাঠানো হয়নি।")
        send(shop, target, kept(shop, history[-2]), kept(shop, history[-1]), history[-2])
        write_json(shop.release / "live.json", {"history": history[:-1]})
        print(f"আগের সংস্করণ {history[-2]}-এ ফেরা হয়েছে। watch চালিয়ে দেখে নিন।")
        return 0
    files = collect(shop)
    version = version_of(files)
    folder = shop.release / "site" / version
    if not folder.exists():
        part = folder.with_name(version + ".part")
        shutil.rmtree(part, ignore_errors=True)
        for n, d in files.items():
            write(part / "data" / n[1:] if n in DATA else part / "public" / n, d)
        os.replace(part, folder)
    kept(shop, version)
    old = kept(shop, history[-1]) if history else {}
    print(f"সংস্করণ {version}: {len(public(files))}টা ফাইল, {sum(map(len, files.values())) / 1e6:.1f} MB")
    print(f"ফোল্ডার: {folder.relative_to(shop.root).as_posix()}/public")
    diff = changes(old, files)
    report("এখন যা চলছে তার তুলনায়:" if history else "এখনও কিছু প্রকাশ হয়নি, তাই সবই নতুন:", diff[:40] or ["কিছু বদলায়নি"])
    if len(diff) > 40:
        print(f"   আরও {len(diff) - 40}টা")
    if not yes:
        print("কিছু পাঠানো হয়নি।")
        return 0
    if yes != version:
        raise Stop(f"মালিকের হ্যাঁ ছিল {clean(yes, 20)} সংস্করণে, এখনকারটা {version}। কিছু পাঠানো হয়নি।")
    import check
    bad, _, seen = check.look_all(shop)
    if bad or seen != version:
        report("পরীক্ষায় পাশ করেনি, তাই কিছু পাঠানো হয়নি:", bad or ["পরীক্ষার মাঝখানে ফাইল বদলেছে"])
        return 1
    target = host(shop)
    if not target:
        raise Stop("হোস্ট ঠিক করা নেই, তাই কিছু পাঠানো হয়নি।")
    if history and history[-1] == version:
        send(shop, target, files, {}, version)
        print("এই সংস্করণই চলছে। ফাইলগুলো আবার মিলিয়ে দেওয়া হলো।")
        return 0
    # The record comes first: if sending breaks off, --back still knows what to take away.
    write_json(shop.release / "live.json", {"history": history + [version]})
    send(shop, target, files, old, version)
    print(f"{version} পাঠানো হয়েছে। এবার watch চালিয়ে দেখে নিন। ফিরতে: publish --back")
    return 0
