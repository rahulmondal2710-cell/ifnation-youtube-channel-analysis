# Free site

Front page, maths sheet maker, three English talks and one sample website for a tuition teacher. Nothing is for sale here and no seller is named.

`NODE_PATH=$(npm root -g) node shop/free/build.mjs FOLDER` puts it together. `node shop/maths/test-maths.mjs` checks 42,000 sums.

Maths sheets: `maths/sums.js` makes the sums, `maths/words.js` holds all words (Bengali, Hindi), `maths/maths.js` draws the pages. The same number, level and choice give the same sheet again.
