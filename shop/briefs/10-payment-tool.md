# Our own payment tool (owner, 2027-01-02)

The owner wants a tool of their own with which they take payments.

**What it is:** a pay page and an order book. The buyer pays by UPI straight into the owner's bank. The tool never holds, receives or passes on money, so it is not a payment company (that would need a licence from the Reserve Bank).

**Way of a payment**
1. Buyer chooses a product, gives an email or phone number, and gets an order number, the amount, a UPI QR and, on a phone, a button that opens the UPI app.
2. After paying, the buyer types the 12-digit UPI reference number. A screenshot proves nothing and is not asked for.
3. The owner gets a notice, looks in their **own bank or UPI business app**, and presses "Money has come" or "Not found". Nobody else can press it.
4. Only then the buyer gets the download link or the CV code by email and on the order page. One reference number works once.
5. Order book: paid, waiting, refunded, per day and month, as a sheet for the accountant.

**Where it runs:** Google Apps Script in the owner's own account, free, as the automation tool in `auto/cloud/`, but a separate project with the fewest permissions. The shop links to it.

**Decided by the CEO**
- Business UPI QR, not the private UPI ID. The UPI ID and the shop's name are typed by the owner on the settings page. They are never written in this repository or in the chat.
- Automatic confirmation only if it is real: a bank or provider notice that the buyer cannot forge. Without that, one press by the owner for each sale. Cards come later, through a licensed company.
- Never asks for a PIN, OTP, card number, CVV or a "request to approve". The page says so.
- Price comes from our own list, never from the address or the buyer's browser.
- Shown before payment: full price, what is delivered and when, refund within 7 days, seller's name and contact.
- Live only after one real payment of Rs 1 by the owner, and the owner's yes.

## Joining it to Shopify (owner, 2027-01-02: "when complete, check everything, then add it to Shopify")
Order: tests, `safety-keeper` attacks it, `rules-keeper` reads the terms, `simple-tester` buys as a first-time buyer, the owner pays Rs 1 as a trial. Each must pass. Then it is added as the manual payment method "Pay by UPI"; switching that on is a press only the owner can make.
