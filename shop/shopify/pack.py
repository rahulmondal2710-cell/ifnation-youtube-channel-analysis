"""Builds the files a buyer downloads: shop/out/deliver/<id>.zip, checks them, and refreshes the table in attach-steps.md.

python3 shop/shopify/pack.py            build all, then check all
python3 shop/shopify/pack.py kitchen    only the named ones
python3 shop/shopify/pack.py --check    build nothing: is each zip still equal to today's product file?

Run it again after every change to a product. The same input gives the same zip, byte for byte.
Needs node and playwright for the browser part. Reads the products, never changes them. Ends with 1 if a check fails."""
import hashlib, io, json, os, pathlib, re, subprocess, sys, tempfile, zipfile

SHOP = pathlib.Path(__file__).resolve().parents[1]
OUT = SHOP / "out" / "deliver"
STEPS = SHOP / "shopify" / "attach-steps.md"
# id: (folder in shop/out, files for the buyer, handle in the store)
ITEMS = {
    "day-chart": ("day-chart", ["day-chart.html"], "my-day-picture-chart"),
    "study-plan": ("study-plan", ["study-plan.html"], "revise-today-study-planner"),
    "interview": ("interview", ["my-own-words-interview.html"], "first-interview-practice"),
    "kitchen": ("kitchen", ["kitchen-week.html"], "kitchen-week"),
    "work-slip": ("work-slip", ["work-slip.html"], "work-slip"),
    "wedding": ("wedding", ["wedding-book.html"], "wedding-book"),
    "health-file": ("health-file", ["family-health-file.html"], "family-health-file"),
    "big-letter": ("big-letter", ["big-letter.html"], "important-things-in-big-letters"),
    "everyday-prompts": ("prompts", ["roz-ke-prompt-hi.html", "everyday-prompts-en.html", "dainondin-kajer-prompt-bn.html"], "everyday-prompts"),
}
LICENCE, README = "LICENCES.txt", "Read me first.txt"

OPEN = {
    "hi": "फ़ाइल: {f}", "en": "Your file: {f}", "bn": "আপনার ফাইল: {f}"}
THREE = {
    "hi": "फ़ाइलें: हिन्दी के लिए {0}, English के लिए {1}, বাংলা के लिए {2}",
    "en": "Your files: {0} (Hindi), {1} (English), {2} (Bengali)",
    "bn": "ফাইল: বাংলার জন্য {2}, हिन्दी-র জন্য {0}, English-এর জন্য {1}"}
SAVE = {
    "hi": "आप जो लिखते हैं, वह इसी फ़ोन या कंप्यूटर के ब्राउज़र में रहता है, और हर फ़ोन उसे बंद करने के बाद नहीं रखता। इसलिए बंद करने से पहले पेज के अंदर कॉपी सहेजने वाला बटन दबाइए, और वह कॉपी संभालकर रखिए।",
    "en": "What you write stays in the browser on this phone or computer, and not every phone keeps it after closing. So before you close the page, press the button inside it that saves a copy, and keep that copy safe.",
    "bn": "আপনি যা লেখেন, তা এই ফোন বা কম্পিউটারের ব্রাউজারেই থাকে, আর বন্ধ করার পর সব ফোন তা রাখে না। তাই বন্ধ করার আগে পাতার ভিতরে কপি রাখার বোতামটা টিপুন, আর কপিটা যত্ন করে রাখুন।"}
SAVE_PROMPTS = {  # this product has a button that copies a prompt, none that saves everything
    "hi": "आप जो भरते हैं, वह इसी ब्राउज़र में रहता है, और हर फ़ोन उसे बंद करने के बाद नहीं रखता। जो प्रॉम्प्ट फिर काम आएगा, उसे कॉपी करके अपने नोट्स में रख लीजिए।",
    "en": "What you fill in stays in this browser, and not every phone keeps it after closing. If you will need a prompt again, copy it and keep it in your notes.",
    "bn": "আপনি যা ভরেন, তা এই ব্রাউজারেই থাকে, আর বন্ধ করার পর সব ফোন তা রাখে না। যে প্রম্পট আবার লাগবে, সেটা কপি করে নিজের নোটসে রেখে দিন।"}
TEXT = {
    "hi": ("हिन्दी", [
        "पहले ZIP खोलिए। फ़ोन पर: Files ऐप के Downloads में ZIP पर टैप करके Extract चुनिए। Windows पर: ZIP पर राइट-क्लिक करके Extract All चुनिए।",
        "निकली हुई .html फ़ाइल को Chrome में खोलिए। फ़ोन पूछे कि किस ऐप में खोलें, तो Chrome चुनिए। बटन काम न करें, तो वह सिर्फ़ झलक है: फ़ाइल को Chrome में खोलिए।",
        "{save}",
        "मदद चाहिए? जिस दुकान से ख़रीदा, उसके संपर्क पेज से लिखिए। ऑर्डर नंबर और स्क्रीन पर जो लिखा आता है, वह बताइए। OTP, PIN, पासवर्ड या कार्ड नंबर कभी मत भेजिए।"]),
    "en": ("English", [
        "First unzip. On a phone: open Downloads in the Files app, tap the ZIP and choose Extract. On Windows: right-click the ZIP and choose Extract All.",
        "Open the .html file that comes out in Chrome. If your phone asks which app to use, choose Chrome. If the buttons do nothing, you are only seeing a preview: open the file in Chrome.",
        "{save}",
        "Need help? Write to us through the contact page of the shop where you bought this. Tell us your order number and what the screen says. Never send an OTP, PIN, password or card number."]),
    "bn": ("বাংলা", [
        "আগে ZIP খুলুন। ফোনে: Files অ্যাপের Downloads-এ গিয়ে ZIP-এ টিপে Extract বাছুন। Windows-এ: ZIP-এর উপর রাইট-ক্লিক করে Extract All বাছুন।",
        "যে .html ফাইলটা বেরোবে, সেটা Chrome-এ খুলুন। কোন অ্যাপে খুলবে জানতে চাইলে Chrome বাছুন। বোতাম কাজ না করলে ওটা শুধু ঝলক: ফাইলটা Chrome-এ খুলুন।",
        "{save}",
        "সাহায্য লাগলে? যে দোকান থেকে কিনেছেন, তার যোগাযোগের পাতা থেকে লিখুন। অর্ডার নম্বর আর পর্দায় কী লেখা আসছে, জানান। OTP, PIN, পাসওয়ার্ড বা কার্ডের নম্বর কখনও পাঠাবেন না।"]),
}


def readme(files):
    save = SAVE_PROMPTS if len(files) > 1 else SAVE
    which = THREE if len(files) > 1 else OPEN
    parts = []
    for lang, (name, steps) in TEXT.items():
        lines = [name, "", which[lang].format(*files, f=files[0]), ""]
        lines += [f"{n}. {s.format(save=save[lang])}" for n, s in enumerate(steps, 1)]
        parts.append("\n".join(lines))
    text = ("\n\n" + "-" * 30 + "\n\n").join(parts) + "\n"
    return b"\xef\xbb\xbf" + text.replace("\n", "\r\n").encode()  # the mark and line ends that Windows Notepad needs


def wanted(pid):
    """Exactly what belongs in the zip: {name: bytes}, read fresh from the product folder."""
    folder, files, _ = ITEMS[pid]
    src = SHOP / "out" / folder
    got = {README: readme(files)}
    got.update({f: (src / f).read_bytes() for f in files})
    if (src / LICENCE).exists():
        got[LICENCE] = (src / LICENCE).read_bytes()
    return got


def build(pid):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name, data in wanted(pid).items():
            info = zipfile.ZipInfo(name, (2027, 1, 1, 0, 0, 0))  # fixed date: same input, same zip
            info.compress_type, info.create_system, info.external_attr = zipfile.ZIP_DEFLATED, 3, 0o644 << 16
            z.writestr(info, data, compresslevel=9)
    OUT.mkdir(parents=True, exist_ok=True)
    tmp = OUT / f".{pid}.tmp"
    tmp.write_bytes(buf.getvalue())
    os.replace(tmp, OUT / f"{pid}.zip")


RESERVED = {"con", "prn", "aux", "nul", *(f"{a}{n}" for a in ("com", "lpt") for n in range(1, 10))}


def bad_name(n):
    return (not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._-]*[A-Za-z0-9]", n) or len(n) > 80
            or n.split(".")[0].strip().lower() in RESERVED)


BROWSER = r"""const {chromium}=require('playwright');(async()=>{const b=await chromium.launch(),out={};
for(const f of process.argv.slice(1)){const er=[],p=await(await b.newContext({viewport:{width:390,height:800}})).newPage();
p.on('pageerror',e=>er.push(e.message));p.on('console',m=>m.type()==='error'&&er.push(m.text()));p.on('crash',()=>er.push('crashed'));
p.on('request',r=>/^(file|data|blob|about):/.test(r.url())||er.push('goes online: '+r.url()));
try{await p.goto(require('url').pathToFileURL(f).href);await p.waitForTimeout(500);const n=(await p.innerText('body')).trim().length;if(n<100)er.push('page almost empty');
if(!await p.locator('button:visible').count())er.push('no button to be seen')}catch(e){er.push(String(e))}out[f]=er}
console.log(JSON.stringify(out));await b.close()})().catch(e=>{console.error(e);process.exit(1)})"""


def check(pid, tmp):
    """Returns (faults, paths of the unpacked html files)."""
    path, faults = OUT / f"{pid}.zip", []
    if not path.exists():
        return ["no zip"], []
    want = wanted(pid)
    try:
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            if z.testzip():
                faults.append("damaged: " + z.testzip())
            if sorted(names) != sorted(want):
                faults.append(f"wrong files: {names}, wanted {sorted(want)}")
            if len({n.lower() for n in names}) != len(names):
                faults.append("two names differ only in capitals")
            faults += [f"name not safe: {n}" for n in names if bad_name(n)]
            if any(bad_name(n) for n in names):
                return faults, []  # do not unpack it
            into = pathlib.Path(tmp) / pid
            z.extractall(into)
    except zipfile.BadZipFile as e:
        return [f"does not open: {e}"], []
    for n in names:
        if n in want and (into / n).read_bytes() != want[n]:
            faults.append(f"{n} is not today's file: run pack.py again")
    text = (into / README).read_text("utf-8-sig") if README in names else ""
    if "@" in text or "http" in text:
        faults.append("address in the read-me")
    return faults, [into / n for n in names if n.endswith(".html")]


def browser(paths):
    root = subprocess.run(["npm", "root", "-g"], capture_output=True, text=True).stdout.strip()
    r = subprocess.run(["node", "-e", BROWSER, *map(str, paths)], capture_output=True, text=True,
                       env={**os.environ, "NODE_PATH": os.environ.get("NODE_PATH") or root})
    if r.returncode:
        sys.exit("The browser check did not run:\n" + r.stderr)
    return json.loads(r.stdout)


def table():
    rows = ["| Product handle | File to attach | Size | SHA-256, first 12 |", "| --- | --- | --- | --- |"]
    for pid, (_, _, handle) in ITEMS.items():
        p = OUT / f"{pid}.zip"
        if p.exists():
            d = p.read_bytes()
            rows.append(f"| `{handle}` | `{pid}.zip` | {len(d) / 1000:.0f} KB | `{hashlib.sha256(d).hexdigest()[:12]}` |")
    return "\n".join(rows)


def main():
    args = sys.argv[1:]
    only_check = "--check" in args
    ids = [a for a in args if a != "--check"] or list(ITEMS)
    if set(ids) - set(ITEMS):
        sys.exit(f"Unknown: {sorted(set(ids) - set(ITEMS))}. Known: {list(ITEMS)}")
    if not only_check:
        for pid in ids:
            build(pid)
    failed = False
    with tempfile.TemporaryDirectory() as tmp:
        result = {pid: check(pid, tmp) for pid in ids}
        pages = [p for _, ps in result.values() for p in ps]
        errors = browser(pages) if pages else {}
        for pid, (faults, ps) in result.items():
            faults = faults + [f"{p.name}: {e}" for p in ps for e in errors[str(p)]]
            failed |= bool(faults)
            print("FAIL" if faults else "ok  ", f"{pid}.zip", "; ".join(faults) or "right files, equal to the source, opens without error")
            if not (SHOP / "out" / ITEMS[pid][0] / LICENCE).exists() and any(
                    b"font/woff2" in p.read_bytes() and b"SIL OPEN FONT LICENSE" not in p.read_bytes() for p in ps):
                print("     WARNING: fonts inside, but no font licence in the page or beside it")
    if not only_check and STEPS.exists():
        t = STEPS.read_text()
        new = re.sub(r"(<!--table-->\n).*?(<!--/table-->)", lambda m: m[1] + table() + "\n" + m[2], t, flags=re.S)
        if new != t:
            STEPS.write_text(new)
            print("attach-steps.md: table refreshed")
    sys.exit(failed)


if __name__ == "__main__":
    main()
