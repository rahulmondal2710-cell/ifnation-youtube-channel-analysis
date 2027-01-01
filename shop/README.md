# Online shop

`index.html` is the whole shop page and `audio/` holds its samples. Open it with `python3 -m http.server -d shop`, then http://127.0.0.1:8000.

Draft: nothing is on sale. "স্বরঘর" is a working name that was not checked for prior use. The Bengali samples come from the voice tool's `bn-human` voice.

To sell a product, add `price` and `buy` (the payment company's https link) to its entry in `products`. Do this only after `product-checker` has passed it and the owner has accepted it.
