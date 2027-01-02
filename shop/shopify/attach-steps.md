# Attaching the files to the Shopify products

For the owner. Written 2027-01-02 by `order-keeper`. Shopify's help site could not be opened from here; the steps come from **search summaries of its pages**, so button names may differ. A point marked (?) is not confirmed.

**Wait until** `product-checker` has passed the product and the files have been built again after that. Attaching a file does not put a product on sale: leave every product as **Draft**.

## Before you start (for us)
1. `python3 shop/shopify/pack.py` builds the zips, checks them and refreshes the table below.
2. `python3 shop/shopify/pack.py --check` must say `ok` for every line on the day of attaching.
3. The zips are in `shop/out/deliver/`, which is not in git. They must be handed to the owner privately, never through this public repository.

## Once: install the app
1. Shopify admin, Settings, Apps, Shopify App Store.
2. Search for **Digital Products**. Many apps have similar names: take the one made by **Shopify** ([listing](https://apps.shopify.com/delivery)). Older pages call it "Digital Downloads".
3. Look at the price on the listing before pressing Install. We believe it is free (?). If it asks for money, stop and tell us.

## For each product
1. Products, open the draft from the table.
2. Find the **Digital Products** block on the product page and add the zip from the same row. If there is no such block, open the Digital Products app, choose the existing product (?) and add the file there. Do not make a new product.
3. If the product has variants, each variant needs the file.
4. In Shipping, "This is a physical product" must be off.
5. Compare the file name and size with the table, then save. Status stays Draft.

<!--table-->
| Product handle | File to attach | Size | SHA-256, first 12 |
| --- | --- | --- | --- |
| `my-day-picture-chart` | `day-chart.zip` | 383 KB | `357a3623bae2` |
| `revise-today-study-planner` | `study-plan.zip` | 616 KB | `cb21e1b926c0` |
| `first-interview-practice` | `interview.zip` | 625 KB | `c94b55d934b5` |
| `kitchen-week` | `kitchen.zip` | 395 KB | `e50bda2a5e16` |
| `work-slip` | `work-slip.zip` | 387 KB | `d54b42a71bf6` |
| `wedding-book` | `wedding.zip` | 622 KB | `5320e8e0c7b2` |
| `family-health-file` | `health-file.zip` | 352 KB | `5bc3a2292f6f` |
| `important-things-in-big-letters` | `big-letter.zip` | 390 KB | `5ec9c46760a5` |
| `everyday-prompts` | `everyday-prompts.zip` | 919 KB | `c1dddb75da96` |
<!--/table-->

KB here is 1,000 bytes; Windows shows a slightly smaller number.

## Settings to look at once
- **Delivery straight after payment:** the order must be fulfilled automatically, otherwise the email with the link may wait (?). Look for the fulfilment setting in the app.
- **Download limit:** none, if the app offers the choice, so that a buyer can download again.

## Trial before opening
One test order without real money, for one product first: does the link come on the screen and by email, does the zip open on an Android phone, is it the right product? Then one for each other product. Until this has worked, a buyer could pay and get nothing.

## When a product changes
Build again, then replace the file in the app. Whether earlier buyers get the new file by themselves is not confirmed (?).

## What Shopify's pages say, and what is open
| Point | Found | State |
| --- | --- | --- |
| Size | 50 files and 5 GB in all for each variant ([help, German](https://help.shopify.com/de/manual/products/digital-service-product/digital-downloads)); 500 MB a file when added on the product page ([help, French](https://help.shopify.com/fr/manual/products/digital-service-product/digital-downloads)) | our zips are far below both; an [older page](https://help.shopify.com/manual/apps/apps-by-shopify/digital-downloads) says one file for each product, which also suits us |
| Zip files | allowed; loose folders are not (German page) | search summary |
| Existing products | files can be added to new or existing products ([listing](https://apps.shopify.com/delivery)) | search summary; exact buttons not confirmed |
| Link by email, trial order advised | [help](https://help.shopify.com/en/manual/ai-powered-tools/connecting-ai-tools/selling-digital-products-from-an-ai-tool) | search summary |
| Price of the app, place of the fulfilment setting, test orders on our plan and payment method | not found | open |
