"""The shop's own work behind the page. Run: python shop/ops/ops.py <command>"""
import argparse, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True
import common


def main(argv=None, root=None):
    common.utf8_console()
    a = argparse.ArgumentParser(prog="ops.py", description="দোকানের কাজ")
    c = a.add_subparsers(dest="cmd", required=True)
    for name, text in (("pack", "ক্রেতার ZIP বানানো"), ("listing", "পেমেন্ট সাইটে বসানোর লেখা")):
        c.add_parser(name, help=text).add_argument("product", nargs="?")
    c.add_parser("check", help="খোলার আগে সব পরীক্ষা").add_argument("--open", action="store_true", help="ready পণ্যকেও বিক্রির জন্য ধরা")
    p = c.add_parser("publish", help="শুধু প্রকাশের ফাইলের ফোল্ডার")
    p.add_argument("--owner-yes", metavar="VERSION", help="মালিক ঠিক এই সংস্করণে হ্যাঁ বলেছেন")
    p.add_argument("--back", action="store_true", help="আগের সংস্করণে ফেরা")
    c.add_parser("watch", help="রোজের দেখা")
    c.add_parser("backup", help="পণ্যের তারিখ দেওয়া ব্যাকআপ").add_argument("--to", metavar="FOLDER")
    x = a.parse_args(argv)
    shop = common.Shop(root or Path(__file__).resolve().parents[1])
    try:
        if x.cmd in ("pack", "listing"):
            return __import__(x.cmd).run(shop, x.product)
        if x.cmd == "check":
            return __import__("check").run(shop, x.open)
        if x.cmd == "publish":
            return __import__("publish").run(shop, x.owner_yes, x.back)
        if x.cmd == "backup":
            return __import__("backup").run(shop, x.to)
        return __import__("watch").run(shop)
    except common.Stop as e:
        print("থামল:", e)
        return 2
    except OSError as e:
        print(f"থামল: কম্পিউটার ফাইলটা পড়তে বা লিখতে দেয়নি ({type(e).__name__}).", getattr(e, "filename", "") or "")
        return 2


if __name__ == "__main__":
    sys.exit(main())
