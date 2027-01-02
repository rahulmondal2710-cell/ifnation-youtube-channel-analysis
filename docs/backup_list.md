# What exists only on this machine

Kept by `backup-keeper`. This file is public: kinds of work only, no private names, no keys, no buyer data.

## Packed 2027-01-02, 16:27 UTC
17 ZIP files, `backup-2027-01-02-part01.zip` to `part17.zip`, each at most 24 MB, in `shop/out/backup/2027-01-02/` (ignored by git). Every packed file was opened again from a fresh folder and matched its checksum.

**State: packed, still only on this machine.** They are safe only when the owner has them. Another place (a private claude.ai page, Google Drive) needs the owner's yes first.

| Part | What | MB | SHA-256 |
| --- | --- | --- | --- |
| 01 | Sources: print kit engine, CV maker, cafe papers, cafe photo, cloud tool, policies, What If Wes stories and both kits, video templates, steps, money books, picture book | 19.0 | `19483fbc23e6d501bf0113090e11d154fb1348d8d82f54a978bca37644bd48a2` |
| 02 | Print kit: first pack for sale | 13.7 | `c89d4cc02146b34145859b0dde89f3170d06f0a4a209698c0af68b2adc34d37b` |
| 03 | Print kit: bundle and trial | 17.6 | `a917e1767c34b2991eb5c7a3ccc4d9214632b50e9729196dfbc8fd5ee95c0218` |
| 04 | Website maker with its sources | 17.3 | `8dd6ed4b17648a117151e27010e3f2c8725a1d15f32343e12945ac2d5de9b70c` |
| 05 | Shop kit with its sources | 15.4 | `42df5eb6d424319366e75cce8822af10b4ba4a6a9aabf42c23bd718151d8c583` |
| 06 | Money books | 3.8 | `0059bfb64d7e1bcba53f869e1495f1caeab766fbb0f63f7d57dcd7e047a9ca89` |
| 07 | Picture book (1 of 3) | 20.1 | `d259cf8c141ab0ab155a3439e1dd0c14a8fe0268f9a1cec04dc7332fe610790b` |
| 08 | Picture book (2 of 3) | 21.8 | `f14a75e7f3b3836c3872e52cdba6fb37a314866a86a4cc0a48c5b0750289083f` |
| 09 | Picture book (3 of 3) | 5.7 | `7d3029f0dd406a029a0320c6507af0c6687a73c27a5b0dd73ea1586363117fcf` |
| 10 | Price-step bundles and their working files | 20.6 | `c1620aaf8559792d06db98594510cc3034b242a6df49c245bb11da1b041cc942` |
| 11 | Price-step bundles | 17.2 | `e7eb185130bd68e08125b027dafc586c89a4013ae6724a9a6d7b9edd40d80f9b` |
| 12 | Price-step bundles | 19.3 | `5c54bbccc15f8b50f7b54fc2d54b2ae6561c1fd0b25cbed6cbb8970a874e0042` |
| 13 | Price-step bundles | 10.2 | `1948b818798b75b2acfb2dd4021e9b32d26038ad1743b8b05d160678b931e386` |
| 14 | Activity books (1 of 2) | 19.4 | `b9c934bdce722fb80046e952a12fde78a3a472b58e7ff1816ebf1d19c9e92134` |
| 15 | Activity books (2 of 2), first-sale kit | 24.0 | `18fb90a4f8ea012884dae3a7c8f08dda75a8db65277fb2b261f11938c35603ff` |
| 16 | First-job set, design pack sources, credit book, samples, page drafts | 20.6 | `83c6cb196d28ea4a6d6da304cca77db604042b3ab8554174ac81e1395b1e8f65` |
| 17 | Look drafts, free pages | 3.9 | `27b792925e95dc249ff36cf6e043ee48923375eb7c80d0aaa51a1dcb14f24950` |

`ALL-FILES.csv` beside the parts lists each file with size, date and checksum; each ZIP holds its own list too.

**To restore:** unpack all parts into the `shop/` folder. Then `npm install` in the print kit engine, cafe papers `lib-src` and the Wes kit; the Wes kit also needs its `setup.sh`.

## Needs a second save
Still being written when packed: CV maker, cafe papers, cafe photo, print kit (packs 02 to 04), What If Wes kit.

## Not packed
| What | Why |
| --- | --- |
| Private folder of the CV maker (signing key) | never leaves by this way; if it is lost, a new key is made and older codes stop working |
| `shop/private/` (36 KB) | private notes, exist only here |
| Print kit packs 02 and 03 (about 500 MB) | unfinished, built by the engine |
| Two large picture-book bundles; story template packs (1.5 GB) and template videos | too large; built again from the sources |
| Design pack pictures (about 500 MB) | too large; sources are packed |
| Voice recordings, models, downloaded packages, older 2.2 GB backup | left out on purpose |
| Everyday prompts | no copy on this machine; its three web pages are on GitHub in two other branches |
