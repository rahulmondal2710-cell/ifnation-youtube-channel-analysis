"""Puts the shop's fonts into the customer book: shop/care/customer-book.src.html -> shop/out/care/customer-book-bn.html"""
import base64, pathlib, re
shop = pathlib.Path(__file__).resolve().parents[1]
css = (shop / "style.css").read_text()
faces = "".join(f for f in re.findall(r"@font-face\{.*\}", css) if "Hind Siliguri" in f or "Tiro Bangla" in f)
faces = re.sub(r"url\((fonts/[^)]+)\)", lambda m: "url(data:font/woff2;base64," + base64.b64encode((shop / m[1]).read_bytes()).decode() + ")", faces)
out = shop / "out/care/customer-book-bn.html"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text((shop / "care/customer-book.src.html").read_text().replace("/*FONTS*/", "/* Hind Siliguri, Indian Type Foundry; Tiro Bangla, Tiro Typeworks: SIL Open Font License 1.1 */" + faces))
print(out, out.stat().st_size // 1024, "KB")
