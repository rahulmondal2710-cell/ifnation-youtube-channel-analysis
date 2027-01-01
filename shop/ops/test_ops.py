"""python shop/ops/test_ops.py   Uses a shop of its own in a temporary folder and a web server on this computer only."""
import contextlib, hashlib, http.server, io, json, os, shutil, struct, subprocess, sys, tempfile, threading, unittest, zipfile, zlib
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True
import backup, check, common, listing, ops, pack, publish, scan, watch

HERE = Path(__file__).resolve().parent
TITLE = {"bn": "টুনির খাতা", "hi": "टुनी की कॉपी", "en": "Tuni's Book"}
PRICE = {"bn": "দাম: ₹৯৯", "hi": "कीमत: INR 99", "en": "Price: INR 99, USD 3"}
AI = {"bn": "ছবি আর লেখা এআই-এর সাহায্যে তৈরি।", "hi": "चित्र और लेख एआई की मदद से बने हैं।", "en": "Pictures and text were made with AI."}


def png(extra=b"", tail=b""):
    c = lambda k, d: struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d))
    return b"\x89PNG\r\n\x1a\n" + c(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 0, 0, 0, 0)) + extra + c(b"IDAT", zlib.compress(b"\0\0")) + c(b"IEND", b"") + tail


def pdf(words="hello", info=""):
    s = zlib.compress(f"BT /F1 9 Tf ({words}) Tj ET".encode())
    cmap = zlib.compress(b"1 beginbfrange <20> <7E> <0020> endbfrange")
    obj = lambda n, d, s: b"%d 0 obj\n<</Filter /FlateDecode /Length %d%s>> stream\n" % (n, len(s), d) + s + b"\nendstream\nendobj\n"
    return (b"%PDF-1.4\n1 0 obj\n<</Type /Font /Subtype /Type3 /ToUnicode 3 0 R>>\nendobj\n" + obj(2, b"", s) + obj(3, b"", cmap)
            + b"4 0 obj\n<</Font <</F1 1 0 R>>>>\nendobj\n5 0 obj\n<<" + info.encode() + b">>\nendobj\n%%EOF\n")


class Base(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.top = Path(self.t.name).resolve()
        self.root = self.top / "repo" / "shop"
        self.shop = common.Shop(self.root)
        w = self.put
        w("ops/rules.json", json.dumps({"our_pages": ["ours.myinstamojo.com", "topmate.io/ours/"], "shared_domains": ["myinstamojo.com"], "products": {"book": {"folder": "book", "files": {"*.pdf": 1}, "editions": {"bn": ["."], "hi": ["hi"], "en": ["en"]}}},
            "listing": {"title_limit": 80, "fields": {"Title": "title", "Text": "description", "Price": "price", "Cover": "cover", "File": "file", "AI": "ai"}}}))
        for l, d in (("bn", ""), ("hi", "hi/"), ("en", "en/")):
            w(f"out/book/{d}{'টুনির খাতা' if l == 'bn' else l}.pdf", pdf(l))
            w(f"out/book/{d}LISTING.txt", f"{TITLE[l]}\n\nA small book.\n{AI[l]}\n\n{PRICE[l]}\n")
            w(f"out/book/{d}BUYER_LICENCE.txt", "For your family only.\n")
            w(f"out/book/{d}build.js", "x")
            w(f"img/c-{l}.png", png())
            w(f"lang/{l}.json", json.dumps({"h": TITLE[l], "draftNotice": "draft", "product": {"book": {"n": TITLE[l]}}}))
        self.extra = {}
        self.real = publish.build_page
        publish.build_page = self.fake_page
        self.addCleanup(setattr, publish, "build_page", self.real)
        w("README.md", "inside note")
        w("research/x.md", "secret plan")
        w("office/x.html", "office")
        self.p = {"id": "book", "status": "on_sale", "langs": ["bn", "hi", "en"], "soon": [], "cover": "c-{lang}.png", "shots": [], "video": "",
                  "price": {"bn": {"INR": 99}, "hi": {"INR": 99}, "en": {"INR": 99, "USD": 3}},
                  "buy": {l: f"https://ours.myinstamojo.com/product/{n}/book" for n, l in enumerate(TITLE, 1)}, "checksum": {}}
        self.s = {"shopName": {"bn": "ঘর", "hi": "घर", "en": "Ghar"}, "refundDays": 7, "site": "https://shop.example.com", "payHosts": ["ours.myinstamojo.com", "topmate.io", "payhip.com"]}
        w("private/seller.json", json.dumps({"email": "help@example.com", "sellerName": "A Seller", "sellerAddress": "1 Road, Town"}))
        self.save()

    def put(self, name, data):
        p = self.root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
        return p

    def fake_page(self, shop, folder):
        """Stands in for build.mjs; the real one is tried in RealPage."""
        f = {"index.html": "<a href='en'>x</a>", "_headers": "/*"}
        for l in TITLE:
            f[f"{l}.html"] = "<img src='img/c-en.png'>" + self.seller()
            price, url = self.p["price"][l], self.p["buy"][l].replace("&", "&amp;")
            f[f"{l}-book.html"] = (f'<a href="{url}">' if self.p["status"] == "on_sale" else "") + " ".join(map(str, price.values())) + \
                '<script type="application/ld+json">' + json.dumps({"offers": [{"priceCurrency": c, "price": str(n)} for c, n in price.items()]}) + "</script>"
            f[f"img/c-{l}.png"] = png()
        for n, d in {**f, **self.extra}.items():
            common.write(Path(folder) / n, d)

    def seller(self):
        return json.loads((self.root / "private/seller.json").read_text("utf-8"))["email"]

    def save(self):
        self.put("products.json", json.dumps([self.p], ensure_ascii=False))
        self.put("settings.json", json.dumps(self.s, ensure_ascii=False))

    def go(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = ops.main(list(args), self.root)
        self.assertNotIn("Traceback", out.getvalue())
        return code, out.getvalue()

    def packed(self):
        code, out = self.go("pack")
        self.assertEqual(code, 0, out)
        for l in TITLE:
            self.p["checksum"][l] = common.sha_file(self.shop.release / f"book-{l}.zip")
        self.save()

    def no(self, *args, says=""):
        code, out = self.go(*args)
        self.assertNotEqual(code, 0, out)
        self.assertIn(says, out)
        return out


class Pack(Base):
    def test_clean_same_every_time(self):
        self.packed()
        first = {l: (self.shop.release / f"book-{l}.zip").read_bytes() for l in TITLE}
        for p in (self.shop.out / "book").rglob("*"):
            os.utime(p, (1e9, 1e9))
        self.packed()
        for l in TITLE:
            self.assertEqual(first[l], (self.shop.release / f"book-{l}.zip").read_bytes())
            z = zipfile.ZipFile(io.BytesIO(first[l]))
            self.assertEqual(len(z.namelist()), 3)
            self.assertTrue({"README.txt", "LICENCE.txt"} < set(z.namelist()))
            self.assertIn(TITLE[l], z.read("README.txt").decode("utf-8-sig"))
            self.assertTrue(all(i.date_time[0] == 1980 and not i.extra and not i.comment for i in z.infolist()))

    def test_bengali_names(self):
        self.packed()
        i = [i for i in zipfile.ZipFile(self.shop.release / "book-bn.zip").infolist() if i.filename.endswith(".pdf")][0]
        self.assertEqual(i.filename, "টুনির খাতা.pdf")
        self.assertTrue(i.flag_bits & 0x800)                # marked UTF-8, so Windows shows it right
        for bad in ("con.pdf", "a:b.pdf", "টু?.pdf", "a. ", "x\u202efdp.exe", "../a.pdf", ".env", "টু" * 100 + ".pdf"):
            self.assertTrue(common.name_problem(bad), bad)

    def test_stops(self):
        cases = {"out/book/en/BUYER_LICENCE.txt": ("*** DRAFT ***", "D\u200bRAFT", "the shop owner must approve", "see src/build.js"),
                 "out/book/en/LISTING.txt": ("T\nmade with AI\nPrice: [owner to decide]", "T\nmade with AI\nPrice:", "T\nmade with AI", "T\nPrice: INR 99, USD 3",
                                            "T\nmade with AI\nPrice: INR 98, USD 3", "T <script>alert(1)</script>\nmade with AI\nPrice: INR 99, USD 3",
                                            "T [x](javascript:x)\nmade with AI\nPrice: INR 99, USD 3", "খসড়া\nmade with AI\nPrice: INR 99, USD 3"),
                 "out/book/en/en.pdf": (pdf("DRAFT copy"), pdf(info="/Author (Some One)"), pdf("/home/someone/book"), pdf()[:-9], pdf(info="/JS (x)"), b"")}
        for name, contents in cases.items():
            good = (self.root / name).read_bytes()
            for c in contents:
                with self.subTest(name=name, c=c[:30]):
                    self.put(name, c)
                    self.assertIn("book-en", self.no("pack"))
                    self.assertFalse((self.shop.release / "book-en.zip").exists())
            self.put(name, good)
        self.assertEqual(self.go("pack")[0], 0)

    def test_empty_price_and_missing(self):
        self.p["price"]["hi"] = {}
        self.save()
        self.no("pack", says="দাম ফাঁকা")
        (self.root / "out/book/hi/hi.pdf").unlink()
        self.no("pack", says="0টা")

    def test_links_and_paths(self):
        secret = self.top / "secret.pdf"
        secret.write_bytes(pdf("secret"))
        for make in (os.symlink, os.link):
            with self.subTest(make=make.__name__):
                try:
                    make(secret, self.root / "out/book/en/zz.pdf")
                except OSError:
                    self.skipTest("links not allowed here")
                self.no("pack", says="জোড়া" if make is os.link else "লিংক")
                (self.root / "out/book/en/zz.pdf").unlink()
        os.symlink(self.top, self.root / "out/book/en/sub")
        self.no("pack", says="লিংক")
        for bad in ("../x", "/etc", "a/../../x", "C:\\x", "..\\x"):
            with self.assertRaises(common.Stop):
                common.inside(self.root, bad)

    def test_inside_files(self):
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr("docProps/core.xml", "<dc:creator>Some One</dc:creator>")
            z.writestr("../x.txt", "x")
        self.assertEqual(len(scan.look("a.xlsx", b.getvalue())[0]), 2)
        self.assertTrue(scan.look("a.xlsx", b.getvalue()[:-30])[0])
        self.assertFalse(scan.look("a.png", png())[0])
        self.assertTrue(scan.look("a.png", png(extra=struct.pack(">I", 8) + b"tEXtAuthor\0x" + b"\0" * 4))[0])
        self.assertTrue(scan.look("a.png", png(tail=b"PK\x03\x04"))[0])
        self.assertTrue(scan.look("a.png", png()[:-5])[0])


class Listing(Base):
    def test_ready_to_paste(self):
        self.no("listing", says="pack")
        self.packed()
        self.assertEqual(self.go("listing")[0], 0)
        for l in TITLE:
            d = self.shop.release / "listing" / f"book-{l}"
            t = (d / "paste-this.txt").read_text("utf-8-sig")
            self.assertTrue(all(x in t for x in (TITLE[l], AI[l], "INR 99.00", self.p["checksum"][l])), t)
            self.assertTrue((d / "cover.png").exists())


class Check(Base):
    def test_yes(self):
        self.packed()
        code, out = self.go("check")
        self.assertEqual(code, 0, out)
        self.assertIn("হ্যাঁ", out)

    def test_each_no(self):
        self.packed()
        p, s = json.dumps(self.p), json.dumps(self.s)
        def case(says, change):
            with self.subTest(says=says):
                self.p, self.s = json.loads(p), json.loads(s)
                change()
                self.save()
                self.no("check", says=says)
        for bad in ("http://topmate.io/ours/a", "https://topmate.io.evil.com/ours/a", "https://topmаte.io/ours/a", "https://topmate.io@evil.com/ours/a", "https://t0pmate.io/ours/a",
                    "https://topmate.io\\@evil.com/", "https://www.topmate.io/ours/a", "https://topmate.io:8443/ours/a", "https://xn--topmte-4nf.io/ours/a", "javascript:alert(1)", "",
                    "https://topmate.io/other/a", "https://topmate.io/ours/../other/a", "https://topmate.io/ours/%2e%2e/other", "https://topmate.io/ours-2/a", "https://ours.myinstamojo.com/product/1/book", "https://theirs.myinstamojo.com/product/3/book",
                    "https://ours.myinstamojo.com.evil.com/product/3/x", "https://myinstamojo.com/product/3/x", "https://a.ours.myinstamojo.com/product/3/x", "https://payhip.com/b/abc"):
            case("book-en", lambda: self.p["buy"].update(en=bad))
        for bad in ("myinstamojo.com", "*.myinstamojo.com", "www.myinstamojo.com", ".myinstamojo.com", "https://x.com"):
            case("যে কেউ দোকান খুলতে পারে", lambda: self.s["payHosts"].append(bad))
        case("দাম মেলে না", lambda: self.p["price"]["en"].update(INR=199))
        case("দাম নেই", lambda: self.p["price"].update(en={}))
        case("পাশ করার পরে বদলেছে", lambda: self.p["checksum"].update(en="0" * 64))
        case("ফেরতের দিন", lambda: self.s.update(refundDays=None))
        case("private/seller.json-এ সরান", lambda: self.s.update(email="help@example.com"))
        case("চালু নেই", lambda: self.p.update(status="ready"))
        self.p, self.s = json.loads(p), json.loads(s)
        self.save()
        self.assertEqual(self.go("check")[0], 0)

    def test_published_files(self):
        self.packed()
        sold = (self.root / "out/book/en/en.pdf").read_bytes()
        key = "rzp_" + "live_abcdefgh12345678"                    # a made-up key, split so that no scanner reports it
        for name, data, says in (("en-book.html", "<a href='https://evil.example/pay'>99 3", "অচেনা লিংক"), ("en-book.html", "99 3", "বোতাম নেই"),
                                 ("en-book.html", f'<a href="{self.p["buy"]["en"]}">49', "দাম দেখা যাচ্ছে না"), ("hi.html", "draft", "খসড়া"), ("x.zip", "x", "থাকার কথা নয়"), ("research/x.html", "x", "থাকার কথা নয়"),
                                 ("img/free.png", sold, "বিক্রির ফাইল"), ("img/p.png", png(tail=sold), "বিক্রির ফাইল"), ("app.js", f"k='{key}'", "গোপন চাবি"),
                                 ("note.html", "me@private.example", "ইমেল"), ("lang/en.json", '{"h":"x"}', "লেখা কম"), ("lang/hi.json", '{"h":', "পড়া যায় না"),
                                 ("lang/bn.json", json.dumps({"h": "<img src=x onerror=alert(1)>", "draftNotice": "x", "product": {"book": {"n": "₹49"}}}), "কোড"),
                                 ("index.html", "<script src='https://evil.example/x.js'></script>", "অচেনা লিংক"), ("index.html", "<img src='img/none.png'>", "none.png")):
            with self.subTest(name=name):
                lang = name.startswith("lang/")
                old = (self.root / name).read_bytes() if lang else b""
                self.put(name, data) if lang else self.extra.update({name: data})
                self.no("check", says=says)
                self.extra = {}
                if lang:
                    self.put(name, old)
        self.put("lang/en.json", json.dumps({"h": "x", "draftNotice": "x", "product": {"book": {"n": "Now ₹49"}}}))
        self.no("check", says="অন্য দাম")

    def test_changed_zip(self):
        self.packed()
        z = self.shop.release / "book-hi.zip"
        for data in (z.read_bytes() + b"x", z.read_bytes()[:-40]):
            z.write_bytes(data)
            self.no("check", says="book-hi: ফাইলটা পাশ করার পরে বদলেছে")


class RealPage(Base):
    """The real build.mjs, pictures and words of the shop, with made-up prices and seller."""
    @unittest.skipUnless(shutil.which("node") and (HERE.parent / "build.mjs").exists(), "no Node.js")
    def test_real_builder(self):
        publish.build_page = self.real
        for n in ("build.mjs", "site.js", "style.css"):
            shutil.copy(HERE.parent / n, self.root / n)
        for n in ("lang", "img", "fonts"):
            shutil.rmtree(self.root / n, ignore_errors=True)
            shutil.copytree(HERE.parent / n, self.root / n)
        self.p = {**json.loads((HERE.parent / "products.json").read_text("utf-8"))[0], "price": self.p["price"], "buy": self.p["buy"], "status": "on_sale", "checksum": {}}
        rules = json.loads((self.root / "ops/rules.json").read_text("utf-8"))
        rules["products"] = {self.p["id"]: rules["products"]["book"]}
        self.put("ops/rules.json", json.dumps(rules))
        self.save()
        self.assertEqual(self.go("pack")[0], 0)
        self.p["checksum"] = {l: common.sha_file(self.shop.release / f"{self.p['id']}-{l}.zip") for l in TITLE}
        self.save()
        code, out = self.go("check")
        lines = [x for x in out.splitlines() if x.startswith(" - ") and "lang/" not in x and "ভাষায়" not in x and "কিনে" not in x]
        self.assertEqual(lines, [], out)                    # only the shop's words may still be unfinished
        files = publish.collect(self.shop)
        self.assertIn(b"help@example.com", files["en-contact.html"])
        self.assertFalse((self.root / "en-contact.html").exists())


class Publish(Base):
    def setUp(self):
        super().setUp()
        self.packed()
        self.host = self.top / "host"
        self.host.mkdir()

    def version(self):
        code, out = self.go("publish")
        self.assertEqual(code, 0)
        self.assertIn("কিছু পাঠানো হয়নি", out)
        return publish.version_of(publish.collect(self.shop))

    def set_host(self):
        self.put("private/host.json", json.dumps({"kind": "folder", "path": str(self.host)}))

    def on_host(self):
        return {p.relative_to(self.host).as_posix(): p.read_bytes() for p in self.host.rglob("*") if p.is_file()}

    def test_only_public_files(self):
        files = publish.kept(self.shop, self.version())
        self.assertEqual({n.split("/")[0] for n in files}, {"index.html", "_headers", "img", "@products.json", "@settings.json"} | {f"{l}{x}.html" for l in TITLE for x in ("", "-book")})
        self.assertIn("help@example.com", files["en.html"].decode())       # added here, not in the repository
        self.assertNotIn("help@example.com", (self.root / "settings.json").read_text("utf-8"))
        self.set_host()
        self.go("publish", "--owner-yes", self.version())
        self.assertFalse([n for n in self.on_host() if n.endswith(".json")])
        self.put("private/host.json", json.dumps({"kind": "manual"}))
        self.extra["b.css"] = "a{}"
        self.assertIn("নিজে তুলুন", self.go("publish", "--owner-yes", self.version())[1])

    def test_needs_host_yes_and_this_version(self):
        v = self.version()
        self.no("publish", "--owner-yes", v, says="হোস্ট")
        self.set_host()
        self.no("publish", "--owner-yes", "0" * 16, says="কিছু পাঠানো হয়নি")
        self.p["price"]["en"]["INR"] = 1
        self.save()
        self.no("publish", "--owner-yes", v, says="কিছু পাঠানো হয়নি")           # changed after the yes
        self.no("publish", "--owner-yes", self.version(), says="পাশ করেনি")       # yes, but the check says no
        self.assertEqual(self.on_host(), {})

    def test_send_and_back(self):
        self.set_host()
        (self.host / "theirs.txt").write_text("keep")
        v1 = self.version()
        self.assertEqual(self.go("publish", "--owner-yes", v1)[0], 0)
        first = self.on_host()
        self.extra["extra.css"] = "a{}"
        v2 = self.version()
        self.assertEqual(self.go("publish", "--owner-yes", v2)[0], 0)
        self.assertEqual(self.go("publish", "--owner-yes", v2)[0], 0)             # twice does no harm
        self.assertIn("extra.css", self.on_host())
        self.assertEqual(self.go("publish", "--back")[0], 0)
        self.assertEqual(self.on_host(), first)
        self.assertEqual(publish.live(self.shop), [v1])
        self.no("publish", "--back")

    def test_kept_version_touched(self):
        self.set_host()
        for extra in ("a.css", "b.css"):
            self.extra[extra] = "a{}"
            self.go("publish", "--owner-yes", self.version())
        v1 = publish.live(self.shop)[0]
        (self.shop.release / "site" / v1 / "public" / "index.html").write_text("evil")
        before = self.on_host()
        self.no("publish", "--back", says="বদলে গেছে")
        self.assertEqual(self.on_host(), before)

    def test_host_folder(self):
        v = self.version()
        for bad in (self.root, self.root / "img", self.root.parent, "relative", self.top / "none"):
            self.put("private/host.json", json.dumps({"kind": "folder", "path": str(bad)}))
            self.no("publish", "--owner-yes", v, says="হোস্ট")


class Watch(Base):
    def setUp(self):
        super().setUp()
        self.packed()
        test = self
        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                code, body, head = test.answer(self.path)
                self.send_response(code)
                for k, v in head.items():
                    self.send_header(k, v)
                self.send_header("Content-Length", str(head.get("cut", 0) or len(body)))
                self.end_headers()
                self.wfile.write(body)
            def log_message(self, *a):
                pass
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        base = f"http://127.0.0.1:{self.server.server_port}"
        self.s["site"] = base
        self.p["buy"] = {l: f"{base}/pay/{l}" for l in TITLE}
        self.save()
        self.go("publish")
        v = publish.version_of(publish.collect(self.shop))
        common.write_json(self.shop.release / "live.json", {"history": [v]})
        self.files = publish.kept(self.shop, v)
        self.special = {}
        os.environ["no_proxy"] = "127.0.0.1"

    def answer(self, path):
        name = path.strip("/") or "index.html"
        if name in self.special:
            return self.special[name]
        if name.startswith("pay/"):
            return 200, "<b>₹99</b>".encode(), {}
        return (200, self.files[name], {}) if name in publish.public(self.files) else (404, b"", {})

    def see(self, days=lambda h: 60):
        return watch.look(self.shop, True, days)

    def test_good(self):
        bad, unknown, good = self.see()
        self.assertEqual(bad, [])
        self.assertEqual(len(unknown), 1)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(watch.run(self.shop, True, lambda h: 60), 0)
        self.assertEqual(len(list((self.root / "private/watch").iterdir())), 1)

    def test_bad(self):
        price = self.files["en-book.html"].replace(b"99", b"9")
        for name, a, says in (("index.html", (200, b"hacked", {}), "index.html বদলে গেছে"), ("en-book.html", (200, price, {}), "আর দেখা যাচ্ছে না"),
                              ("pay/en", (404, b"", {}), "book-en"), ("pay/en", (302, b"", {"Location": "https://topmate.io.evil.example/x"}), "evil.example"),
                              ("private/seller.json", (200, b"{}", {}), "বাইরে থেকে দেখা যাচ্ছে")):
            with self.subTest(says=says):
                self.special = {name: a}
                self.assertIn(says, " ".join(self.see()[0]))
        self.special = {}
        self.assertIn("3 দিন", " ".join(self.see(lambda h: 3)[0]))

    def test_could_not_check(self):
        for name, a, says in (("pay/en", (403, b"", {}), "403"), ("pay/en", (200, b"<b>1990</b> and 199", {}), "খুঁজে পাইনি"),
                              ("index.html", (200, b"<!DO", {"cut": 999}), "কেটে গেছে")):
            with self.subTest(says=says):
                self.special = {name: a}
                bad, unknown, _ = self.see()
                self.assertEqual(bad, [])
                self.assertIn(says, " ".join(unknown))
        def none(h):
            raise watch.Unknown("সার্টিফিকেট পড়া যায়নি")
        self.special = {}
        self.assertIn("সার্টিফিকেট পড়া যায়নি", self.see(none)[1])

    @unittest.skipUnless(shutil.which("openssl"), "no openssl")
    def test_certificate(self):
        import ssl
        k, c = str(self.top / "k"), str(self.top / "c")
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", k, "-out", c, "-days", "10", "-subj", "/CN=localhost",
                        "-addext", "subjectAltName=DNS:localhost"], check=True, capture_output=True)
        s = http.server.HTTPServer(("127.0.0.1", 0), http.server.BaseHTTPRequestHandler)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(c, k)
        s.socket = ctx.wrap_socket(s.socket, server_side=True)
        s.handle_error = lambda *a: None
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        self.assertEqual(watch.cert_days("localhost", s.server_port, ssl.create_default_context(cafile=c)), 9)
        self.assertEqual(watch.cert_days("localhost", s.server_port), -1)          # not trusted


class Backup(Base):
    def test_backup(self):
        code, out = self.go("backup")
        self.assertEqual(code, 0, out)
        z = next((self.shop.out / "backup").glob("*.zip"))
        self.assertEqual(backup.test(z), "")
        with zipfile.ZipFile(z) as f:
            self.assertEqual(f.read("book/টুনির খাতা.pdf"), pdf("bn"))
        self.assertEqual(self.go("backup", "--to", str(self.top))[0], 0)
        self.no("backup", "--to", str(self.root), says="ভাণ্ডার")
        data = z.read_bytes()
        at = data.index(b"%PDF")
        for bad in (data[:-50], data[:at + 20] + b"#" + data[at + 21:]):
            z.write_bytes(bad)
            self.assertTrue(backup.test(z))


class Small(unittest.TestCase):
    def test_one_book_for_money(self):
        """Sales figures live only in shop/office/; nothing here may start a second book."""
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            ops.main(["orders", "sales.csv"])

    def test_prices(self):
        for t, want in (("₹99", {"INR": 99}), ("INR 1,299.00 / $3", {"INR": 1299, "USD": 3}), ("₹৯৯", {"INR": 99}), ("₹99 (incl. 18% GST)", {"INR": 99})):
            self.assertEqual(common.parse_price(t), want)
        for t in ("₹49 to 99", "₹0", "99", "", "₹49 ₹99", "free"):
            with self.assertRaises(common.Stop):
                common.parse_price(t)
        for p in ({"INR": {"hi": 99}}, {"hi": {"INR": 99}}, {"hi": "₹99"}, {"INR": 99}, "₹99"):
            self.assertEqual(common.page_price({"price": p}, "hi"), {"INR": 99})

    def test_private_is_ignored_by_git(self):
        if shutil.which("git"):
            r = subprocess.run(["git", "-C", str(HERE.parent), "check-ignore", "private/seller.json", "private/office/office.db", "out/release/a.zip"], capture_output=True, text=True)
            self.assertEqual(len(r.stdout.split()), 3)


if __name__ == "__main__":
    unittest.main()
