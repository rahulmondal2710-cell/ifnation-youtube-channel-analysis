# Brief 3: Tuition Teacher's Fee and Attendance Book

For `product-maker`. By `product-manager`, 2027-01-01. Start only after a real tuition teacher has looked at this page and wants it. Folder: `shop/out/tuition/`. Use the build code in `shop/out/sheets/src/` again.

**Buyer and problem.** One teacher with 10 to 60 students at home or in one room. Writes fees in a notebook, forgets who has not paid, and does not like to ask.

**Rivals** (search only, 2027-01-01)
| Rival | Price, sign | Weakness |
| --- | --- | --- |
| [LRS fee register, printed](https://www.flipkart.com/lrs-fees-record-register-100-pages-gsm-thick-paper-0-part/p/itmb7062e6de7bd9) | Rs 544 to 573, 4.5 from about 225 | does not add up |
| [Etsy payment trackers](https://www.etsy.com/market/private_lesson_payment_tracker) | one at $9.99 marked "(66)" | made for lessons abroad, not monthly fees in rupees |
| [Classplus](https://www.capterra.in/software/208852/class-plus), app | free listing seen; plan prices not seen | more than one teacher needs (our view) |

**Ours.** Monthly fees in rupees, April to March or any other first month. Shows who still owes, writes a polite message and prints a receipt. The names of the children stay in the teacher's own file.

## Contents
`Tuition-Book.xlsx`, English first, then Hindi; each blank and with invented sample data. Sheets:
1. `Start`: name of the class, teacher, phone, first month and year; four steps.
2. `Students`, 60 rows: number, name, class, parent's phone, joined on, left on, monthly fee, new fee, new fee from month.
3. `Payments`, 800 rows: receipt number (fills itself), date, student number (name appears), for which month, amount, cash / UPI / bank, note.
4. `Dues`: 60 students by 12 months, due minus paid. Fee is due from the month of joining to the month of leaving. Paid white, part paid yellow, unpaid red **and** the word, so that it also works in black and white. Total for each student.
5. `Message`: choose a student number; a polite text with name, months and amount to copy into WhatsApp. It sends nothing.
6. `Receipt`: type a receipt number; A5 page for the parent. Says "Fee receipt", not "tax invoice".
7. `Attendance`: 12 sheets, 60 rows by 31 days, P / A / L / H, with totals. H does not count.
8. `Year`: for each month fees due, received, open; number of students.

Also: guide, PDF, 4 pages, in both languages; `BUYER_LICENCE.txt` (one teacher or one class centre); `LICENCES.txt`.

**Form.** As our other sheets: cells to type in pale yellow, others locked without a password, drop-down lists, first row and column fixed. Amounts as Rs 1,20,000. Each sheet prints on A4, the receipt on A5. Arial, Nirmala UI.

**Not in it.** Macros, new functions such as FILTER or XLOOKUP, links out. No Aadhaar, religion, caste or photo of a child. No tax advice, no threat in the message, no real names.

## Tests
- Recalculate in LibreOffice: empty; 60 students and 800 payments; join in the middle of the year; leave; fee changed in October; paid in two parts; paid in advance; paid too much; unknown student number; wrong month. No `#` error.
- All dues compared with a separate Python sum from the same data.
- Receipts 1, 400 and 800 printed to PDF and looked at.
- **Only a person can do:** Excel, Google Sheets and a phone; a Hindi reader; one tuition teacher uses it for a week with invented names.

**The buyer sees first.** Cover: the `Dues` page with three coloured cells and "Who has not paid this month?" Then the message, then the receipt.

**Guide must say:** put a password on the file, keep a backup, and share it with nobody, because it holds children's names.

**Price idea, not accepted:** Rs 199.

**Unproven.** No Indian buyer of a digital one was found. Apps may be enough for many. This is why a teacher is asked first.
