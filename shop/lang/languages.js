// The language menu. One line for each language that has a text file here: code, own name, script.
// Add the line only when lang/<code>.js exists. How to do it: shop/README.md
const LANGUAGES={
bn:{name:'বাংলা',script:'bengali'},
hi:{name:'हिन्दी',script:'devanagari'},
en:{name:'English',script:'latin'}
};
// Google Fonts for each script: [headings, text]. All were found there on 2027-01-01.
const SCRIPTS={
latin:['Baloo 2','Hind'],                        // en
devanagari:['Baloo 2','Hind'],                   // hi, mr
bengali:['Baloo Da 2','Hind Siliguri'],          // bn, as
telugu:['Baloo Tammudu 2','Hind Guntur'],        // te
tamil:['Baloo Thambi 2','Hind Madurai'],         // ta
gujarati:['Baloo Bhai 2','Hind Vadodara'],       // gu
kannada:['Baloo Tamma 2','Noto Sans Kannada'],   // kn
malayalam:['Baloo Chettan 2','Noto Sans Malayalam'], // ml
odia:['Baloo Bhaina 2','Noto Sans Oriya'],       // or
gurmukhi:['Baloo Paaji 2','Noto Sans Gurmukhi']  // pa
};
