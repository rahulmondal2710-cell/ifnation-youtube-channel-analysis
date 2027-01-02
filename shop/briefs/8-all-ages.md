# Brief 8: eight products for people of every age

Asked for by the owner on 2027-01-02: useful products for every age and every gender, each made by its own new agent. Shop order of age: small child, student, first job, home, worker, family, health, older people. No product is "for women" or "for men"; words, names and pictures show everyone.

| Id | Product, working name | For | Maker |
| --- | --- | --- | --- |
| `day-chart` | My day chart: a child's daily steps in pictures, made and printed at home | age 3 to 9, with a parent | `child-day-maker` |
| `study-plan` | 12-week study planner that says what to revise today (from brief 2) | age 14 to 26 | `study-plan-maker` |
| `interview` | First interview practice: write own answers, practise aloud with a timer, print one sheet | age 18 to 30 | `interview-maker` |
| `kitchen` | Kitchen week: what to cook, shopping list, what it costs | anyone who runs a home | `kitchen-maker` |
| `work-slip` | Work slip: price agreed before the work, and for extra work | plumber, electrician, mason, tailor, beautician, any trade | `work-slip-maker` |
| `wedding` | Wedding book: jobs, guests, spending, gifts given and received | families | `wedding-maker` |
| `health-file` | Family health file: medicines, readings, visits, one page to show the doctor | adults, carers, older people | `health-file-maker` |
| `big-letter` | Important things in big letters: phone numbers, papers and where they lie, yearly dates | age 60 and over, and their children | `big-letter-maker` |

## The same for all
- **One HTML file** that opens with a press on a phone or computer, without internet, account or install. Hindi, English and Bengali inside, chosen with one button; each written for its own readers.
- Folder `shop/out/<id>/`: source, build step, finished file, `test.cjs`, `LISTING.md`. It is ignored by git because the repository is public. Only the cover goes to `shop/img/<id>-cover.jpg`, 900 x 900, under 120 KB.
- Pattern to learn from: `shop/care/customer-book.src.html`, `build.py`, `test.cjs`. Fonts from `shop/fonts`, embedded. Colours from `shop/style.css`, but each product has its own layout, drawing and idea.
- Large letters (16 px or more), press areas of 44 px or more, good contrast, works at 320 px. One thing on the screen at a time. An invented, clearly marked example can be looked at and cleared.
- Nothing leaves the phone: security rule in the page that blocks every address. Where data is kept is said on the screen, with a backup file, a way back from it, and a reminder. Typed text is never run as code. Never ask for passwords, PINs, OTPs, card, bank account or ID numbers.
- Printing gives clean A4 pages.
- No promise of marks, jobs, income, health or savings. No tax, legal or medical advice. Say that AI tools helped.
- No shop name, seller name, invented reviews or buyers.
- Original: before building, search the web for the idea and name in English and Hindi or Bengali. Note the nearest three things and how ours differs. Copy nothing. Compare with `docs/made_list.md`.

## Tests each maker runs
Empty, example, full, very long text, wrong input, closed in the middle and opened again, backup and back, all three languages, 320, 390 and 1280 px, print as PDF looked at as a picture, no page errors, no outside request. Look at the pictures, not only the numbers.

## `LISTING.md`
Name, one line, what is in it, what is not, for whom and price idea, in Hindi, English and Bengali; nearest rivals; what was tested, with numbers; what only a person can still test.

Nothing is on sale before `product-checker`, a reader for each language and the owner have accepted it.
