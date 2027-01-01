# Shop tools

Python 3.12 or newer, nothing to install. On Windows write `py` instead of `python3`. Answers come in Bengali. Exit code 0 means good.

| Command: `python3 shop/ops/ops.py ...` | What it does |
| --- | --- |
| `pack [product]` | one ZIP for each language edition in `out/release/`. Stops on draft marks, empty prices, notes, names, paths, links, cut files |
| `listing [product]` | `out/release/listing/<product>-<lang>/`: text and cover to paste into the payment company's page |
| `check` | may the shop open: yes or no. `--open` counts products marked `ready` as on sale |
| `publish` | runs `shop/build.mjs` (needs Node.js), keeps the clean folder in `out/release/site/<version>/public/`, shows the changes, sends nothing |
| `publish --owner-yes VERSION` | sends that version if the owner said yes to exactly it, `check` says yes and a host is set up. **Only after the owner's own yes** |
| `publish --back` | the version before, at once |
| `watch` | daily look at the open shop; report also in `private/watch/` |
| `backup [--to FOLDER]` | dated ZIP of `out/`, read back file by file. Use `--to` for another disk |

## Order of work
1. Price in the product's `LISTING.txt` (a line such as `Price: INR 199, USD 5`) and the same in `products.json`. Clean licence, then `pack`.
2. `product-checker` opens the ZIP. Passed: its checksum goes into `products.json`. Any later change of the ZIP is noticed.
3. `listing`, upload, put the buy link into `products.json` and our own page there into `our_pages` in `rules.json`, for example `<our name>.myinstamojo.com`. The same full host goes into `payHosts`.
4. `check`, `publish`, the owner's yes, then one real purchase to see that the file arrives.

## Settings
- `rules.json`: folder and files of each product, labels of the payment page (`listing`), `our_pages`: our own page at the payment company, `shared_domains`: domains where anyone can open a shop, so only a full shop name below them is accepted.
- `settings.json`, `payHosts`: payment sites a buy link may lead to.
- `private/seller.json` (never in git): `{"email": "", "phone": "", "sellerName": "", "sellerAddress": "", "grievanceName": "", "grievanceContact": ""}`. Added while publishing.
- `private/host.json` (never in git): `{"kind": "folder", "path": "/full/path"}` copies the files there. `{"kind": "manual"}` names the `public` folder that the owner uploads by hand, for example to Cloudflare Pages. A host that publishes by itself needs a few lines in `publish.py`.

## Money
Sales, fees and refunds are only in the office tool (`shop/office/`). Give it the file downloaded from the payment company. These tools keep no sales figures.

## Instamojo (accepted checkout, looked up 2027-01-01)
- A Lite shop lives at `<name>.myinstamojo.com` ([Instamojo](https://www.instamojo.com/domains/)); its product links look like `https://<name>.myinstamojo.com/product/<number>/<words>` (seen in Instamojo's own shop, linked from its blog).
- Unknown until the shop is open: our shop's name, the labels of the product form, the headings of the sales file. The help pages could not be opened from here. Then set `labels_checked` to `true`.

## Limits
Writing inside pictures and videos, and Indian letters inside a PDF, must be read by a person. Nobody can see from here which file lies at the payment company. Versions and ZIPs are only on this computer: use `backup --to`.

Every day on Windows, once the shop is open: Task Scheduler, daily, `py C:\...\shop\ops\ops.py watch`.

Tests: `python3 shop/ops/test_ops.py`
