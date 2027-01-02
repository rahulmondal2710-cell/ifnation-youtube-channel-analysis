# Prices

Kept by `price-keeper`. First round: 2027-01-02. All prices were looked at on that day. **Advice only: nothing was changed in the store, where every product is still a draft.** Sums in rupees, not a forecast; nobody has bought anything yet.

**How each fact is known.** P = page read. S = only the search result seen; open the page before relying on it. G = our guess. "Sales" are what the seller's page shows.

## 1. In short
- No product loses money on a single sale, with any payment way. **The loss comes from the fixed plan:** in a month with no buyers the whole Shopify plan is lost.
- After the opening offer ends, about **32 to 39 sales a month** (half at Rs 49, half at Rs 99) only pay for Shopify.
- **Two prices should go up:** Kitchen Week Rs 49 to **79**, money books Rs 99 to **149**. All others stay.
- Proof that people buy such files is weak: the four seller pages that show a count for the product (wedding, interview, expense sheet, CV) each show 1 sale. A lower price will not repair that.

## 2. Fees and fixed cost
| What | Figure | Known |
| --- | --- | --- |
| Shopify Basic, India | Rs 1,994 a month, or Rs 1,499 a month paid for a year at once (Rs 17,988) | S, [Shopify](https://www.shopify.com/in/pricing), blocked here; also [Avada](https://avada.io/blog/shopify-price-in-india/) |
| Opening offer | 3 days free, then "Rs 20 a month for the first 3 months" on most plans | S, same Shopify page. **Our shop has it, until 3 April 2027** (owner's picture, 2027-01-02) |
| GST on the plan | charged when no GSTIN is given ([Shopify help](https://help.shopify.com/en/manual/your-account/manage-billing/billing-charges/types-of-charges/taxes/billing-taxes-india-malaysia-singapore-thailand)) S; the rate of 18% is G | with it: Rs 2,352.92 a month |
| Our shop | made on 1 January 2027, 23:33 IST; shows plan "Basic" | P, store data. It does not show trial, offer or next bill. A 3-day trial would end about 4 January |
| Shopify's fee for an outside payment company | 2% on Basic | S, [Avada](https://avada.io/blog/shopify-price-in-india/), [user forum](https://community.shopify.com/t/can-someone-explain-the-2-transaction-fee-in-the-basic-plan/154679); [Shopify help](https://help.shopify.com/en/manual/your-account/manage-billing/billing-charges/types-of-charges/third-party-charges/third-party-transaction-fees) says only that it depends on the plan |
| Manual payment (UPI by hand) | no such fee, says Shopify's support in a [forum answer](https://community.shopify.com/t/fees-for-shopify-when-using-manual-payment-methods/244001) | S |
| Merchant UPI | nothing for payments up to Rs 2,000, and nothing for small merchants up to Rs 1 lakh a month by QR; 0.4% above Rs 2,000 for larger ones since 15 October 2026 | S, [Finance Ministry](https://pib.gov.in/PressReleasePage.aspx?PRID=2310586). The provider's own charge and use in an online shop: unknown |
| Razorpay | 2% + 18% GST on the fee = 2.36%; no yearly fee | P, [Razorpay](https://razorpay.com/pricing/) |
| Razorpay and Shopify together | 2.36% + 2% = **4.36%**; if Shopify's 2% also carries GST (G), 4.72%. The tables use 4.72%, the worse one | sum |
| Instamojo Lite store | digital files 10% + Rs 3, + 18% GST on the fee; Rs 0 a year | P, [Instamojo](https://www.instamojo.com/pricing/) |
| Instamojo behind the Shopify shop | not found whether 10% applies there; Shopify's 2% would come on top (Rs 49 then leaves about 38.70) | unknown |
| Sending the file | Rs 0: Shopify's own app has a free plan | S, [app page](https://apps.shopify.com/digital-downloads) |
| Making the files | Rs 0 in cash. AI plans and the owner's time are not counted | see `docs/` |

**Not open yet:** Razorpay and Instamojo need their written yes for the CV maker, and a private UPI ID is stopped (`docs/rules_list.md`). Razorpay's list also names intangible goods, so this question touches the whole shop.

## 3. Floor
Smallest price at which one sale pays its fee and its share of the plan (Rs 2,352.92). It falls only when more is sold.

| Sales a month, all products | Share of each sale | Floor UPI | Floor Razorpay | Floor Instamojo |
| --- | --- | --- | --- | --- |
| 10 | 235.29 | 236 | 247 | 271 |
| 40 | 58.82 | 59 | 62 | 71 |
| 50 | 47.06 | 48 | 50 | 58 |
| 100 | 23.53 | 24 | 25 | 31 |
| 200 | 11.76 | 12 | 13 | 18 |

**Where Rs 49 is too low:** for every Rs 49 product, whenever the shop sells fewer than about 50 to 60 things a month at that price and pays the full plan. During the Rs 20 offer, one sale a month is enough. On Instamojo the fee takes Rs 9.32 of Rs 49 (19%). Raising everything is not the cure: almost nobody is known to pay more, and free rivals are one click away.

## 4. Our prices and what is left
Left from one sale, before tax and refunds. Last column: sales a month of this product alone that cover the full plan (UPI / Razorpay / Instamojo). With the offer: 1 sale.

| Product | Now | Advised | Left, UPI | Left, Razorpay | Left, Instamojo | Sales to cover the plan |
| --- | --- | --- | --- | --- | --- | --- |
| Picture book, 3 languages | 49 | **49** | 49.00 | 46.69 | 39.68 | 49 / 51 / 60 |
| My Day | 49 | **49** | 49.00 | 46.69 | 39.68 | 49 / 51 / 60 |
| Kitchen Week | 49 | **79** | 79.00 | 75.27 | 66.14 | 30 / 32 / 36 |
| Study planner | 49 | **49** | 49.00 | 46.69 | 39.68 | 49 / 51 / 60 |
| Interview practice | 49 | **49** | 49.00 | 46.69 | 39.68 | 49 / 51 / 60 |
| Everyday prompts | 49 | **49** | 49.00 | 46.69 | 39.68 | 49 / 51 / 60 |
| Important Things in Big Letters | 49 | **49** | 49.00 | 46.69 | 39.68 | 49 / 51 / 60 |
| Money books, 2 spreadsheets | 99 | **149** | 149.00 | 141.97 | 127.88 | 16 / 17 / 19 |
| Story template pack | 99 | **99** | 99.00 | 94.33 | 83.78 | 24 / 25 / 29 |
| Work Slip | 99 | **99** | 99.00 | 94.33 | 83.78 | 24 / 25 / 29 |
| Wedding Book | 99 | **99** | 99.00 | 94.33 | 83.78 | 24 / 25 / 29 |
| Family Health File | 99 | **99** | 99.00 | 94.33 | 83.78 | 24 / 25 / 29 |
| CV maker, 30 days (owner's price) | 99 | **99** | 99.00 | 94.33 | 83.78 | 24 / 25 / 29 |
| PSD pack, each (owner's price) | 99 | **99** | 99.00 | 94.33 | 83.78 | 24 / 25 / 29 |
| 3 print packs | 249 | **249** | 249.00 | 237.25 | 216.08 | 10 / 10 / 11 |
| 5 print packs | 399 | **399** | 399.00 | 380.17 | 348.38 | 6 / 7 / 7 |
| 10 print packs | 699 | **699** | 699.00 | 666.01 | 612.98 | 4 / 4 / 4 |
| Shop kit | 149 | **149** | 149.00 | 141.97 | 127.88 | 16 / 17 / 19 |
| Website made to order | 1,999 | **1,999** | 1,999.00 | 1,904.65 | 1,759.58 | 2 / 2 / 2 |

UPI means by hand or merchant UPI, as far as no charge by the provider is found. By hand it costs the owner's time: look at the bank, mark the order, answer the buyer.

## 5. What others ask
| Ours | Sellers found | Why this price |
| --- | --- | --- |
| Picture book | [Hindi reader, 20 stories](https://superprofile.bio/vp/my-first-hindi-reader-graded-stories-kids-pdf) **free** S; [StoryWeaver](https://storyweaver.org.in/about), [Room to Read](https://www.roomtoread.org/hindi-story-books-for-kids/) **free** S; [screen-free kit, 30 days](https://superprofile.bio/vp/6ae067db5004e70007b3e4fa) Rs 199 S; [Malayalam tracing book](https://topmate.io/av_enterprises) Rs 49 P; printed [Pratham, 16 pages](https://prathambooks.org/wp-content/uploads/2024/04/Pratham-Books-Catalogue-2024.pdf) Rs 65 S | **Keep 49.** Weakest case: good free books. Only the new story and the search game speak for ours. Never higher |
| My Day | printed charts, pack of 2, [Rs 286](https://www.flipkart.com/go-woo-pack-2-time-daily-routine-educational-charts/p/itm0d4e9ad6306f1) and [Rs 232](https://www.flipkart.com/go-woo-pack-2-life-cycle-daily-routine-educational-charts/p/itm85777a883a926) S; [classroom cards](https://www.etsy.com/listing/1837807995) about Rs 330 S (which Etsy page is not certain); free printables exist S | **Keep 49.** Buyer also pays for printing. Own order of pictures and three languages are the gain |
| Kitchen Week | [Kerala 4-week planner, PDF + Excel](https://topmate.io/av_enterprises) Rs 79 P; [30-day ragi planner](https://topmate.io/avanpakasastram/2298565) Rs 199 S; [meal sheet](https://payhip.com/b/5xlVL) Rs 199 S; [Etsy](https://www.etsy.com/listing/4355096816) Rs 143 S; [tiffin and meals, 167 + 117 pages](https://superprofile.bio/vp/tiffin-meal-planner-complete) **free** S | **49 is too low: 79.** Ours plans by itself, makes the shopping list and has 43 dishes in three languages. Same as the cheapest paid one, far under the others. If the free one proves as good, go back to 49 |
| Study planner | [board exam planner](https://topmate.io/av_enterprises/2488858) Rs 49 P, [revision kit](https://topmate.io/av_enterprises/2489545) Rs 49 P; [NestKyt](https://topmate.io/nestkyt_official/2315060) Rs 99 S; [10 planners](https://uddan.gumroad.com/l/multiple-planner) Rs 99 S | **Keep 49.** Two direct rivals at the same price |
| Interview practice | [30 HR answers](https://topmate.io/sinchana_h_j/2360934) Rs 50, 1 sale P; [resume and interview kit](https://topmate.io/av_enterprises) Rs 199 P; [Naukri](https://www.naukri.com/blog/frequently-asked-hr-interview-questions-and-answers/amp/) **free** S | **Keep 49.** Ours lets people practise aloud, it gives no answers |
| Everyday prompts | [15,000 prompts](https://topmate.io/sky111/2303546) Rs 49 P; [prompt guide](https://topmate.io/vaishnavi_bhagat22/2312664) Rs 49 S; [for creators](https://topmate.io/buchi_babu/1561009) Rs 99 S; countless free ones G | **Keep 49.** Never higher. Could become a free taster or a gift with another product |
| Important Things | [My Family Record Book](https://topmate.io/viveksatam/1891333) Rs 1,000 P; [Family Money List](https://topmate.io/adil_khanprimex/2495149) Rs 49 S (page gone); printed [emergency book](https://www.flipkart.com/medical-emergency-informations/p/itm65aef7f147665) Rs 197 S | **Keep 49.** No true twin found, so nothing proves more. First one to try at 79 after real sales |
| Money books | [family budget](https://topmate.io/thefamilyrupee/2447565) Rs 299 P; [expense dashboard](https://topmate.io/timtemplates/2463338) Rs 349, 1 sale P; [3 sheets](https://topmate.io/thefamilyrupee/2447613) Rs 699 P; [saver's kit](https://topmate.io/av_enterprises) Rs 49 P, EMI plan Rs 99 P; [5 sheets](https://superprofile.bio/vp/bytee-money-pack) **free** S | **99 is low: 149.** Two tools, home and shop; still half of the nearest single sheets |
| Story templates | [20,000 Canva designs](https://topmate.io/digimint/2207266) Rs 199 P; [video bundle 70 GB](https://superprofile.bio/vp/696641332c9ef90013fef8cb) Rs 199 S; [10,000 designs](https://superprofile.bio/vp/10-000--canva-templates-bundle) Rs 359 S; [Canva](https://www.canva.com/hi_in/youtube/templates/) **free** S | **Keep 99.** Half of the bundles; we sell one clean style |
| Work Slip | No paid Indian twin found. Near: [shop bill sheet](https://superprofile.bio/vp/6af56f844ef4190007ac87c5) Rs 49 S; lawyer's [agreement](https://www.legalkart.com/en/document/agreements--contracts/freelancer-ageement) Rs 4,499 S (another kind); bill formats [free](https://vyaparapp.in/invoice-formats/excel) S | **Keep 99, a guess.** If ten craftsmen look and none pays, try 49 |
| Wedding Book | [Kerala planner](https://topmate.io/av_enterprises/2489589) Rs 99, 1 sale P; [spreadsheet](https://payhip.com/b/LJn0M) Rs 250 S; [Excel kit](https://superprofile.bio/vp/shubhkaaj-planner-lite) Rs 599 S; [savings kit](https://superprofile.bio/vp/the-india-wedding-savings-kit) **free** S | **Keep 99.** Same as the cheapest paid one |
| Family Health File | No Indian seller with a clear price. [17 pages](https://payhip.com/b/aiIxk) Rs 0.60 S (odd; the exact page is not certain); foreign files about $2.60 to 7.22 on Etsy S; printed [record book](https://www.flipkart.com/medical-records-book/p/itmf6mjzzv7m9pr2) Rs 3,697 S; health apps, prices not checked | **Keep 99, a guess** |
| CV maker | [GyaanStack](https://topmate.io/gyaanstack/2461016) Rs 99, 1 sale P; [Resume10](https://www.producthunt.com/posts/resume10-in) Rs 10 S; [ResumeLevelUp](https://www.producthunt.com/products/resumelevelup) Rs 19 S; [ResumeGyani](https://resumegyani.in/pricing) Rs 699 for 30 days S; [WorkIndia](https://www.workindia.in/resume-builder/) **free** S | **Owner's price, no loss.** But Rs 10, Rs 19 and free exist: the page must show why ours is worth 99 (Bengali and Hindi, 12 templates, data stays on the phone) |
| PSD packs | [52 files, 30 cards](https://topmate.io/saimencreativesuite/1727114) Rs 199 P; [25 banners](https://graphicbud.com/product/25-flex-banner-design-bundle-cdr-file/) Rs 80 S; [20 bill books](https://graphicbud.com/product/20-premium-bill-book-design-bundle-fully-editable-cdr-files/) Rs 40 S; more in `shop/briefs/7-print-shop-packs.md` | **Owner's price, no loss.** Rs 8 a design for 12 cards, against about 7 and 2 to 3: not the cheapest |
| Print bundles | [wedding bundle](https://vectonica.com/) Rs 199 S; [mega bundle](https://graphicpacks.gumroad.com/l/megabundleindia) Rs 500 S; [large bundle](https://freehindidesign.com/category/wedding-card/) Rs 1,499 S | **Keep 249, 399, 699.** True saving against Rs 297, 495, 990, only while the packs are really sold singly |
| Shop kit | [bill sheet](https://superprofile.bio/vp/6af56f844ef4190007ac87c5) Rs 49 S; [Vyapar](https://www.capterra.com/p/180579/Vyapar/pricing/) Rs 3,399 a year on a computer S, [Android from Rs 699 a year](https://echai.ventures/d2c/r/vyapar-plans-and-pricing--t5-d2c-r047) S, and a free phone app S | **Keep 149,** paid once for three tools |
| Website to order | [one page](https://ezygodigi.pages.dev/blog/website-cost-small-business-india) Rs 999 to 2,500 S; [5 pages](https://m.indiamart.com/impcat/html-website-designs.html) Rs 3,999 S (exact page not certain); [plan](https://m.indiamart.com/proddetail/basic-website-development-plan-2855505984591.html) Rs 11,999 S | **Keep 1,999.** In cash no loss; the risk is time. Keep to two rounds of changes; more is a new order |

## 6. A month with 0, 10 and 100 buyers
Each buys one thing, half at Rs 49 and half at Rs 99. Not a forecast.

| Buyers | Payment way | Left after fees | After Rs 20 (offer, no GST) | After Rs 2,352.92 (full plan, GST) |
| --- | --- | --- | --- | --- |
| 0 | UPI | 0 | -20 | -2,353 |
| 0 | Razorpay | 0 | -20 | -2,353 |
| 0 | Instamojo | 0 | -20 | -2,353 |
| 10 | UPI | 740 | 720 | -1,613 |
| 10 | Razorpay | 705 | 685 | -1,648 |
| 10 | Instamojo | 617 | 597 | -1,736 |
| 100 | UPI | 7,400 | 7,380 | 5,047 |
| 100 | Razorpay | 7,051 | 7,031 | 4,698 |
| 100 | Instamojo | 6,173 | 6,153 | 3,820 |

To cover the full plan: 32 (UPI), 34 (Razorpay) or 39 (Instamojo) sales a month. At Rs 1,499 a month + GST: 24, 26, 29; but that means paying a year at once, and is not advised before there are sales.

**Shopify or not.** Instamojo's own free shop page costs nothing in a month without buyers. With this mix, Shopify with free UPI leaves more only from about **192 sales a month** (with Razorpay, 269). Below that the Instamojo page is cheaper, if Instamojo says yes to our products. This is to be settled before the first full bill.

## 7. Risks of loss
1. **Full plan with few buyers:** about Rs 2,353 a month from the first full bill. The largest risk by far.
2. **Refunds** (full price within 7 days): the fee may be lost. Instamojo keeps it (S, `docs/rules_list.md`): Rs 9.32 at Rs 49, 15.22 at Rs 99, 86.02 at Rs 699. Razorpay: whether the fee comes back was not found. For UPI nothing is lost but time.
3. **Apps with a monthly price** and a paid web address would add to the fixed cost: none without the owner's yes.
4. **Discount codes** on Rs 49 products: none. At Rs 49 there is nothing left to give away.

## 8. Ask a tax adviser; not decided here
- Does the shop need GST registration at this size, and for sales to other states or abroad? If GST had to be paid out of our price at 18% (rate G), Rs 49 would hold Rs 7.47 of tax and Rs 99 Rs 15.10.
- The store is set to "prices include tax". Is that right for a seller without registration?
- Is GST due on services from a foreign company, such as Shopify's bill? How is this income shown in the income tax return?

## 9. Next look
Weekly: open again every S line that decides a price. After the first 30 sales or two weeks of real visitors: try one change at a time. First open question: **does the admin page Settings > Plan show a trial, the Rs 20 offer, and the date of the first full bill?**
