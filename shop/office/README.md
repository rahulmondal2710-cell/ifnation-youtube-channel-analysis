# Office

One local page for the business: money book, bills and quotations, orders, ready answers, today's list, backup. Python 3.11 or newer, nothing else to install. Guide for the owner: `GUIDE_BN.md`.

Start `start.bat` (Windows) or `sh start.sh` (Mac, Linux). The page is on 127.0.0.1:8780 and opens only through the one-time link that the program writes. **Not tried on a real Windows or Mac computer yet.**

| File | |
| --- | --- |
| `store.py` | rules and database; money is whole paise |
| `office.py` | the page's server, its checks, and the printed bill |
| `page.html`, `answers.json` | the page and the ready answers |
| `test_office.py`, `test_page.py` | tests; the second needs Node with Playwright |

- **Data:** `shop/private/office/office.db`, ignored by git, closed to other users. The program does not start when the folder cannot be closed. The book itself is not encrypted.
- **Two tabs:** each row has a version. The slower tab is refused and told. A press that arrives twice counts once.
- **Checkout file:** columns are guessed by name and can be corrected on the page. The names come from general knowledge; no real export has been tried. A sale is known by shop and sale number. Names and emails of buyers are not taken in. Lines that cannot be read safely are listed, not guessed.
- **Refunds in the file** are counted from the rupees first booked. A refund found in a later file gets the date of that day, because the file does not say when it happened.
- **Bill numbers** start again each April and are never reused. A bill with money on it cannot be changed or cancelled before the money is returned.
- **Tax** appears only with the owner's own number and rate, as one line. Whether that is enough for a tax invoice is for an accountant.
- **Backup:** Python's standard library has no encryption, so the browser does it: PBKDF2-SHA256 (600,000 rounds) and AES-256-GCM. File: `OFFICE-BACKUP-1\n`, 16 bytes salt, 12 bytes IV, ciphertext with its tag; the first 16 bytes are also authenticated. Inside is the SQLite file. A forgotten password cannot be recovered.
- **Restore** checks the whole file first and keeps the old book as `before-restore.db`. Deleting a buyer deletes that copy too.
