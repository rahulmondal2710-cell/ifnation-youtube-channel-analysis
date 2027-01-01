# Getting by in English: three free talks

Static pages for the site, from `shop/briefs/5-learn-english.md`. Not yet joined to the site build, and nothing is public.

| File | What |
| --- | --- |
| `bn.html`, `hi.html` | the pages, almost empty |
| `lesson-bn.js`, `lesson-hi.js` | all words, talks and button names, one file per language |
| `learn.js`, `learn.css` | how it runs and looks; colours and fonts come from `../style.css` |
| `make-pictures.mjs`, `img/` | our own drawings; `node shop/learn/make-pictures.mjs` draws them again |
| `test-learn.mjs` | the test |
| `make-single.mjs` | one language in one file, for a private trial: `node shop/learn/make-single.mjs bn /path/to/file.html` |
| `preview-bn.png` | picture of the steps, for looking at only |

**For the site build:** publish the two pages, the two lesson files, `learn.js`, `learn.css` and `img/` in a folder `learn/` beside `style.css` and `fonts/`. Leave out the three `.mjs` files, this page and the preview. Take away `noindex` only when the shop goes live.

**Add a talk:** add an entry to `stories`. `turns` holds what the other person says; each answer leads on (`to`), a `mood: 'weak'` one to a turn where the person kindly asks once more. That turn carries `part`, the name of the turn it belongs to. `guess` and `words` may be left out (`words: 0`). Keep two guesses in a talk: that gives about 20 presses, and the test stops at 21. Each line is `[English, how it sounds, meaning]`. The home page says "three talks" in words: change `stories` and `allDone` in `ui` too. Then run the test.

**Voice:** only voices that live on the device are used, Indian English first. Some browsers have voices that send the text to another computer; those are never used. Without a voice, or when it stays silent for four seconds, the words appear and everything works by reading. After a press that belongs to the talk, the other person answers by voice without one more press; nothing speaks by itself after back or reload.

**Kept on the device:** the last place and the finished talks, nothing else, with a button to delete it. The place also stands in the address, so back and reload work without it.

**Test:** `NODE_PATH=$(npm root -g) node shop/learn/test-learn.mjs [folder for pictures]`, about three minutes. Chromium only, with a pretend voice: a real voice on a real phone has to be heard by a person.
