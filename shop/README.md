# Online shop

Plain pages in Bengali, Hindi and English. `build.mjs` (Node.js 20 or newer, nothing to install) writes every page from four places. Never edit the `.html` files: the next build overwrites them.

| File | Holds |
| --- | --- |
| `products.json` | products, their state, prices, buy links |
| `settings.json` | shop name, refund days, address of the site, payment company |
| `lang/<code>.json` | every word on the pages |
| `private/seller.json` | seller's name, address, email, phone. Never in git, read only when publishing |

`node shop/build.mjs` writes the preview here. It never shows seller details or a buy button. Look at it with `python3 -m http.server -d shop`, then http://127.0.0.1:8000.

## Open the shop
1. `settings.json`: `shopName` in all three languages, `refundDays` (1 to 365), `site` (the address, starting with `https://`; a free one is fine).
2. `private/seller.json`: `{"email": "", "phone": "", "sellerName": "", "sellerAddress": "", "grievanceName": "", "grievanceContact": ""}`. Name, address and email are required.
3. Someone who knows Indian law and tax reads the policy pages. Someone who speaks each language reads its pages and products.
4. In `products.json`, for each language edition: `"price": {"bn": {"INR": 0}}` with the real number (add `"USD"` if sold abroad), `"buy": {"bn": "https://..."}`, and the `checksum` from `ops`. When `product-checker` has passed the product and the owner has accepted it: `"status": "on_sale"`.
5. Check and publish with `ops/` (see `ops/README.md`). It builds a clean folder with only the public files. Nothing goes live without the owner's yes.

An edition gets a buy button only when everything in 1, 2 and 4 is there and its link leads to an allowed payment address. Otherwise the page says "not on sale yet". `--strict` makes the build fail when an edition marked `on_sale` is blocked, and the build always prints why.

## Payment company
Only `settings.json` names it. `payHosts` lists the exact web addresses a buy link may lead to, now those of Instamojo. If the account gets an address of its own, add that one. To change company, change `payHosts` and the buy links. `buyerFee` is empty: the page then says that the price is the full price. If the company adds a fee for the buyer, write `"buyerFee": {"its.address": {"INR": 5}}` and the page shows fee and total before the button.

After payment the company can send the buyer to `/bn-thanks`, `/hi-thanks` or `/en-thanks`.

## Product fields
`id` (also the page address), `status` (`coming`, `checking`, `ready`, `on_sale`), `langs` (finished editions), `soon` (editions being made), `cover`, `shots`, `video`, `price`, `buy`, `checksum`. `{lang}` in a picture name stands for the page's language. Its words go under `product.<id>` in every language file.

## Add a language
Copy `lang/en.json`, write it naturally for its readers, keep the names before the colons and the `{words}` in braces, and add the language to `lang/languages.json`. Its script may need a font in `fonts/` and `style.css`.

## Pictures
`NODE_PATH=$(npm root -g) node shop/make-img.mjs` makes covers, marked samples and share pictures from `out/` (needs Playwright, pdftoppm, ImageMagick). Files for sale stay in `out/`, never in `img/`. Each picture stays under 200 KB.

## Test
`NODE_PATH=$(npm root -g) node shop/test-site.mjs [folder for pictures]` takes about four minutes. It tries a pretend payment company, wrong links and missing settings, then opens every page at four widths, light and dark. Run it after each change, and look at the pictures too.

## Good to know
- Links have no `.html` in the published folder, as Cloudflare Pages expects. For a host that needs it, set `"cleanLinks": false`.
- On a site in a subfolder (`https://name.example/shop`) the pages work, but `ops check` expects the root of an address.
- "স্বরঘর / स्वरघर / Swarghar" is a working name, not checked for prior use.
- `audio/` holds old voice samples. No page uses them and they are not published.
- Fonts are under the SIL Open Font License, texts in `fonts/`.
