"""backup: a dated ZIP of everything in shop/out/, read back and compared before it counts."""
import datetime, hashlib, json, os, shutil, zipfile
from common import *

SKIP = {"__pycache__", "node_modules", ".git"}


def run(shop, to=None):
    folder = Path(to).resolve() if to else shop.out / "backup"
    if to and folder.is_relative_to(shop.root.parent):
        raise Stop("এই ফোল্ডারটা সবার দেখার ভাণ্ডারের ভেতরে। অন্য ডিস্ক বা পেনড্রাইভ দিন।")
    if to and not folder.is_dir():
        raise Stop("ফোল্ডারটা নেই। পেনড্রাইভ লাগানো আছে তো?")
    folder.mkdir(parents=True, exist_ok=True)
    files, left = [], []
    for d, subs, names in os.walk(shop.out):
        here = Path(d)
        left += [(here / s).relative_to(shop.out).as_posix() for s in subs if is_link(here / s)]
        subs[:] = sorted(s for s in subs if s not in SKIP and not (here == shop.out and s == "backup") and not is_link(here / s))
        for n in sorted(names):
            p = here / n
            rel = p.relative_to(shop.out).as_posix()
            (left if is_link(p) else files).append(rel)
    files = [f for f in files if not f.endswith(".part")]
    if not files:
        raise Stop("shop/out/-এ কিছু নেই।")
    size = sum((shop.out / f).stat().st_size for f in files)
    if shutil.disk_usage(folder).free < size * 1.05 + 10_000_000:
        raise Stop(f"জায়গা কম: দরকার {size / 1e9:.1f} GB।")
    name = folder / f"shop-out-{datetime.datetime.now():%Y-%m-%d-%H%M%S}.zip"
    part, sums = name.with_name(name.name + ".part"), {}
    try:
        with zipfile.ZipFile(part, "w", zipfile.ZIP_STORED) as z:
            for f in files:
                h = hashlib.sha256()
                with open(shop.out / f, "rb") as src, z.open(zipfile.ZipInfo(f, (1980, 1, 1, 0, 0, 0)), "w", force_zip64=True) as dst:
                    while block := src.read(1 << 20):
                        h.update(block)
                        dst.write(block)
                sums[f] = h.hexdigest()
            z.writestr("BACKUP-LIST.json", json.dumps(sums, ensure_ascii=False, indent=1))
        problem = test(part, sums)
        if problem:
            raise Stop("ব্যাকআপ পরীক্ষায় পাশ করেনি: " + problem)
        os.replace(part, name)
    finally:
        part.unlink(missing_ok=True)
    print(f"ব্যাকআপ হয়েছে: {name}")
    print(f"{len(files)}টা ফাইল, {size / 1e6:.0f} MB। আবার খুলে প্রতিটা ফাইল মিলিয়ে দেখা হয়েছে: সব ঠিক।")
    if left:
        report("লিংক বলে নেওয়া হয়নি:", [clean(x) for x in left])
    if not to:
        print("এটা একই কম্পিউটারে আছে। ডিস্ক নষ্ট হলে এটাও যাবে: পেনড্রাইভে নিতে --to দিন।")
    return 0


def test(path, sums=None):
    """'' when every file in the ZIP reads back with its own checksum."""
    try:
        with zipfile.ZipFile(path) as z:
            want = json.loads(z.read("BACKUP-LIST.json"))
            if sums is not None and want != sums or set(z.namelist()) != set(want) | {"BACKUP-LIST.json"}:
                return "ফাইলের তালিকা মেলে না"
            for f, h in want.items():
                with z.open(f) as s:
                    if hashlib.file_digest(s, "sha256").hexdigest() != h:
                        return f
    except (zipfile.BadZipFile, KeyError, ValueError, EOFError, OSError) as e:
        return type(e).__name__
    return ""
