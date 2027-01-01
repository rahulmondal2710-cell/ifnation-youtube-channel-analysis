# Online shop

`index.html` is the page, `lang/` its words, `audio/` and `img/` its samples. Open it with `python3 -m http.server -d shop`, then http://127.0.0.1:8000. All these files are needed when it is published.

Draft: nothing is on sale. "স্বরঘর / स्वरघर / Swarghar" is a working name that was not checked for prior use. Bengali audio is a demo only: it is not sold until its rights are clear (`voice/README.md`). Policy pages are drafts for someone who knows Indian law and tax.

This folder is public. Files for sale stay in `out/`, which git ignores. `img/` takes only covers and watermarked samples, under 200 KB each.

## Add a language
1. Copy `lang/en.js` to `lang/<code>.js` (Marathi: `mr.js`). Change `TEXT.en` in its first line to `TEXT.mr`, then write the texts after the colons naturally in that language. Keep the names before the colons, `{n}`, and the order of `voices`.
2. Add one line to `lang/languages.js`: `mr:{name:'मराठी',script:'devanagari'},`. The menu shows only what is listed there. Fonts for the scripts of Marathi, Telugu, Tamil, Gujarati, Kannada, Malayalam, Odia, Punjabi and Assamese are already in that file. For a language written from right to left add `dir:'rtl'`.
3. Open `?lang=mr`, look at every page on a phone, and let a native reader check it.

The page itself is not changed. A text that is missing appears in English; a list (such as `steps`, `faq` or a product's `l`) counts as one text. The language comes from `?lang=` in the address, then the visitor's last choice, then the browser, then English.

## Add or change a product
In `index.html`, find `const products`. Words go in `lang/*.js` under `product.<id>`.

| Field | Meaning |
| --- | --- |
| `id` | name in the address (`#activity`) and in the language files |
| `made` | `true`: "Made, being checked". `false`: "Coming" |
| `langs`, `soon` | languages the file exists in now, and those still being made |
| `cover` | picture in `img/`, best square. Without it the drawn icon `i` is shown |
| `shots` | list of sample pictures in `img/` |
| `video` | short sample video in `img/`; shown in place of `shots` |
| `audio` | samples in `audio/` by language: `{hi:'hi.mp3',en:'en.mp3'}` |
| `price` | with currency and tax: one text, or one for each language `{en:'…',hi:'…'}` |
| `buy` | the payment company's https link |
| `i` | drawn icon |

`{lang}` in the name of a cover or sample picture stands for the page's language: `storybook-cover-{lang}.jpg` needs `-bn`, `-hi` and `-en` files, one for each code in `langs` and `soon`. Other page languages show the `en` picture.

Example: to add samples to the template pack, save `img/templates-1.jpg` and add `shots:['templates-cover-{lang}.jpg','templates-1.jpg'],` to its line.

Words of a product: `n` name, `d` short line, `long`, `l` contents, `spec` pairs, `know` good to know, `who`, `ai`, `licence`. When a product is finished, replace planned wording in every language file.

The buy button appears only when `made`, `price` and `buy` are all set. Set them only after `product-checker` has passed the product and the owner has accepted it; then also change the yellow draft line (`noteB`, `note`).
