"""What went wrong, in Bengali, for the page. The list itself keeps the English words, because the buttons and the tests go by them."""
import re

NAMES = {'title': 'শিরোনাম (title)', 'account': 'অ্যাকাউন্ট (account)', 'channel': 'চ্যানেলের নম্বর (channel)', 'video': 'ভিডিও (video)', 'key': 'চাবি', 'client': 'Google client ফাইলের লেখা', 'page': 'পেজের নম্বর',
         'made_for_kids': 'বাচ্চাদের জন্য কি না (made_for_kids)', 'realistic_ai': 'আসলের মতো দেখতে AI কি না (realistic_ai)', 'Instagram account': 'Instagram অ্যাকাউন্ট'}
LOOK = ' আবার পাঠানোর আগে ওখানে গিয়ে নিজে দেখে নিন।'

# <rest> is put into Bengali too; <app> is what an app answered, in its own words
RULES = [(re.compile(a + r'\Z', re.S), b) for a, b in [
    (r'step (?P<n>[\d.]+): (?P<rest>.+)', 'ধাপ {n}: {rest}'),
    (r'(?P<rest>.+?)\.? It may have arrived already\. Look there before sending it again\.', '{rest} ভিডিও বা লেখাটা হয়তো পৌঁছে গেছে।' + LOOK),
    (r'Trying again in (?P<n>\d+) min\. (?P<rest>.+)', '{n} মিনিট পরে নিজে থেকেই আবার চেষ্টা হবে। {rest}'),
    (r'Trying again by itself\. (?P<rest>.+)', 'নিজে থেকেই আবার চেষ্টা হচ্ছে। {rest}'),
    (r'Gave up after (?P<n>\d+) tries\. (?P<rest>.+)', '{n} বার চেষ্টা করেও হয়নি। {rest}'),
    (r'The video is on YouTube \((?P<id>[^)]*)\), but the thumbnail is not: (?P<rest>.+)', 'ভিডিওটা YouTube-এ উঠেছে ({id}), কিন্তু থাম্বনেল বসেনি: {rest}'),
    # files and folders
    (r'(?P<film>.+): you said no to this film, .*', '{film}: আপনি এটাকে "না" বলেছিলেন, তারপর লেখা বা নাম বদলেছে। পাঠাতে চাইলে ওপরে এর পাশে "আবার চেষ্টা" চাপুন; সব আবার দেখিয়ে জিজ্ঞেস করা হবে।'),
    (r'An earlier try of this same film is on Instagram after all\..*', 'এই ভিডিওটার আগের একটা চেষ্টা শেষে Instagram-এ পৌঁছে গেছে। দ্বিতীয়বার পাঠানো হয়নি।'),
    (r'The ready flows could not be put in place: (?P<app>.+)', 'প্রথম পরীক্ষার তৈরি কাজগুলো বসানো গেল না। {app}'),
    (r'The picture was changed in the meantime\.', 'ছবিটা এর মধ্যে বদলে গেছে।'),
    (r'(?P<what>.+) could not be written, so a copy of the tool may go unnoticed\.', 'একটা চিহ্ন লিখে রাখা গেল না ({what})। তাই টুলের আর একটা কপি চললে এটা হয়তো টের পাবে না।'),
    (r'the folder is not there: (?P<what>.+)', 'এই ফোল্ডারটা নেই: {what}। এই নামে একটা ফোল্ডার বানান, বা কাজের ভেতরে নামটা ঠিক করুন।'),
    (r'(?P<film>.+): (?P<a>.+) must be renamed (?P<b>.+)', '{film} আটকে আছে: "{a}" নামটা বদলে "{b}" করুন। Windows শেষের অংশটা লুকিয়ে রাখে; ফোল্ডারের View মেনুতে "File name extensions" চালু করলে দেখা যাবে।'),
    (r'(?P<film>.+): the details are missing, (?P<b>.+)', '{film} আটকে আছে: এর পাশে "{b}" নামে বিবরণের ফাইলটা নেই।'),
    (r'(?P<what>.+?) cannot be read: .+', '{what} ফাইলটা পড়া গেল না, লেখায় কোথাও ভুল আছে। প্রায়ই একটা কমা বা " বাদ পড়ে। ঠিক করে "আবার চেষ্টা" চাপুন।'),
    (r'cannot be read: .+', 'কাজের ফাইলটা পড়া গেল না, লেখায় কোথাও ভুল আছে। প্রায়ই একটা কমা বা " বাদ পড়ে।'),
    (r'[Tt]he video is not there: (?P<what>.*)', 'ভিডিওটা এখানে নেই: {what}'),
    (r'The video is not there, or is over 1 GB\.', 'ভিডিওটা নেই, বা ১ GB-র বেশি।'),
    (r'The file is not there: (?P<what>.+)', 'ফাইলটা এখানে নেই: {what}'),
    (r'the picture is not there', 'ছবিটা পাওয়া গেল না।'),
    (r'The video file was changed after it was found\. Nothing was sent\.', 'ভিডিওর ফাইলটা মাঝখানে বদলে গেছে। কিছু পাঠানো হয়নি।'),
    (r'The video file (was )?changed during the upload\.( Look.+)?', 'পাঠানোর মাঝখানে ভিডিওর ফাইলটা বদলে গেছে, তাই থামানো হয়েছে।' + LOOK),
    (r'This same video was already sent there\. It was not sent twice\.', 'এই ভিডিওটা ওখানে আগেই পাঠানো হয়েছে। দ্বিতীয়বার পাঠানো হয়নি।'),
    (r'The file was not moved: (?P<app>.+)', 'ফাইলটা সরানো গেল না: {app}'),
    (r'There is already a file at (?P<what>.+)\. Nothing was replaced\.', 'এখানে আগে থেকেই একটা ফাইল আছে: {what}। কিছু বদলানো হয়নি।'),
    (r'The copy is not the same as the file\.', 'কপিটা আসল ফাইলের সঙ্গে মিলছে না।'),
    (r'This is (in the folder of the tool\'s own keys|one of the tool\'s own files)\. No step may use it\.', 'এটা টুলের নিজের চাবির ফোল্ডার। কোনো কাজ এটা ব্যবহার করতে পারে না।'),
    (r'The folder with the keys could not be closed to other users of this computer.*', 'চাবির ফোল্ডারটা এই কম্পিউটারের অন্য ইউজারদের থেকে আড়াল করা গেল না।'),
    # texts
    (r'the title, description or tags have half an emoji.*|the caption has half an emoji.*', 'লেখায় একটা ভাঙা অক্ষর বা আধখানা ইমোজি আছে। মুছে আবার লিখুন।'),
    (r'the title is over 100 letters.*', 'শিরোনাম ১০০ অক্ষরের বেশি, বা তাতে < বা > আছে।'),
    (r'the description is over 5000 bytes.*', 'বর্ণনা বেশি লম্বা (বাংলায় প্রায় ১৬০০ অক্ষর পর্যন্ত), বা তাতে < বা > আছে।'),
    (r'the tags are over 500 letters', 'ট্যাগ বেশি হয়ে গেছে, কিছু কমান।'),
    (r'the thumbnail must be a jpg or png under 2 MB', 'থাম্বনেলের ছবিটা নেই, বা jpg/png নয়, বা ২ MB-র বেশি। ছবিটা ভিডিওর পাশে রেখে শুধু নামটা লিখুন, যেমন golpo.jpg।'),
    (r'the caption is missing', 'সঙ্গের লেখাটা (caption) নেই।'),
    (r'the caption is over 2200 letters', 'সঙ্গের লেখাটা ২২০০ অক্ষরের বেশি।'),
    (r'the caption has more than five hashtags', 'পাঁচটার বেশি হ্যাশট্যাগ আছে।'),
    (r'the caption names more than 20 people', '২০ জনের বেশি মানুষের নাম আছে।'),
    (r'the caption has an outside link', 'সঙ্গের লেখায় ওয়েবসাইটের ঠিকানা আছে। Facebook আর Instagram-এ লিঙ্ক দেবেন না।'),
    (r'the caption says subscribe.*', 'Facebook আর Instagram-এ "সাবস্ক্রাইব" নয়, "ফলো" লিখুন।'),
    (r'(?P<name>\w+|ai_label and share_to_feed) must be answered true or false', '{name}: true বা false, একটা উত্তর দিতে হবে।'),
    (r'published must be true or false, without quotes\.', 'published: true বা false, উদ্ধৃতিচিহ্ন ছাড়া।'),
    (r'privacy must be private, unlisted or public', 'privacy হবে private, unlisted বা public।'),
    (r'publish_at needs a time zone.*', 'publish_at-এর শেষে +05:30 দিন, যেমন 2027-01-05T07:00:00+05:30।'),
    (r'publish_at has passed or is too near', 'প্রকাশের সময়টা পেরিয়ে গেছে, বা খুব কাছে।'),
    (r'publish_at is not a date and time', 'publish_at ঠিক তারিখ আর সময় নয়। এভাবে লিখুন: 2027-01-05T07:00:00+05:30।'),
    (r'a planned video must be private until its time', 'পরে প্রকাশ করার ভিডিও ততদিন private থাকতে হবে।'),
    (r'(?P<name>\w+) is missing', '{name} বাকি আছে।'),
    (r'(?P<name>\w+) must be one line', '{name} এক লাইনে হবে।'),
    (r'Nothing is known as \{(?P<what>.+)\}', '"{what}" নামে কোনো তথ্য পাওয়া গেল না। বিবরণের ফাইলে এটা আছে কি না দেখুন।'),
    # reels
    (r'a reel must be 3 seconds.*this is (?P<n>\d+) seconds', 'রিল ৩ সেকেন্ড থেকে ১৫ মিনিটের হয়, এটা {n} সেকেন্ডের।'),
    (r'the picture may be at most 1920 wide, this is (?P<n>.+)', 'ছবি বেশি হলে ১৯২০ চওড়া হতে পারে, এটা {n}।'),
    (r'a reel needs 23 to 60 pictures a second, this has (?P<n>.+)', 'রিলে সেকেন্ডে ২৩ থেকে ৬০টা ছবি চাই, এতে আছে {n}টা।'),
    (r'the video must be H264 or HEVC', 'ভিডিওটা H264 বা HEVC ধরনের হতে হবে।'),
    (r'the sound must be AAC.*', 'শব্দটা AAC ধরনের হতে হবে।'),
    (r'a reel must be mp4 or mov and at most 300 MB', 'রিলের ভিডিও mp4 বা mov, বেশি হলে ৩০০ MB।'),
    (r'the video cannot be read', 'ভিডিওটা খোলা গেল না, ফাইলটা নষ্ট মনে হচ্ছে।'),
    (r'cover_second must be a number of seconds', 'cover_second হবে একটা সংখ্যা, সেকেন্ডে।'),
    # accounts
    (r'"(?P<what>.+)" is not connected\. Connect it on the tool\'s page\.', '"{what}" এখনও জোড়া হয়নি। এই পাতার নিচে "নতুন অ্যাপ জুড়ুন" থেকে জুড়ুন।'),
    (r'The saved sign-in "(?P<what>.+)" is broken\. Connect it again\.', '"{what}"-এর সংযোগটা নষ্ট। আবার জুড়ুন।'),
    (r'Wrong (?P<name>.+): the flow says (?P<a>.+), but (?P<acc>.+) is (?P<b>.*)\. Nothing was sent\.', '{name} মিলছে না: কাজের ভেতরে লেখা আছে {a}, কিন্তু জোড়া অ্যাকাউন্ট "{acc}" হলো {b}। কাজের ফাইলে ঠিক নম্বরটা বসিয়ে "আবার চেষ্টা" চাপুন। কিছু পাঠানো হয়নি।'),
    (r'Wrong (?P<name>\w+): this (token|sign-in) is for (?P<b>.+?\))\..*', '{name} মিলছে না: এই সংযোগটা {b}-এর। ঠিক অ্যাকাউন্টটা জুড়ুন। কিছু পাঠানো হয়নি।'),
    (r'Wrong (?P<name>.+)\. Nothing was sent\.', '{name} মিলছে না। কিছু পাঠানো হয়নি।'),
    (r'The token has ended or is wrong\. Connect the account again, then press "try again"\. ?(?P<app>.*)', 'চাবি (token) শেষ হয়ে গেছে বা ভুল। অ্যাকাউন্টটা আবার জুড়ে "আবার চেষ্টা" চাপুন। {app}'),
    (r'The app has ended this sign-in\. Connect it again, then press "try again"\.', 'সাইন ইন শেষ হয়ে গেছে। আবার জুড়ে "আবার চেষ্টা" চাপুন।'),
    (r'The number of the page or account has digits only\.', 'পেজ বা অ্যাকাউন্টের নম্বরে শুধু সংখ্যা থাকে।'),
    (r'This is not the client file of a Google "Desktop app"\.', 'এটা Google "Desktop app"-এর client ফাইল নয়। JSON ফাইলের পুরো লেখাটা বসান, { থেকে } পর্যন্ত।'),
    (r'Google did not get every permission\. Sign in again and tick every box\.', 'Google-এর পাতায় একটা টিক বাকি থেকে গেছে, তাই ভিডিও তোলার অনুমতি মেলেনি। আবার "জুড়ুন" চাপুন আর সব ঘরে টিক দিন।'),
    (r'This sign-in has no YouTube channel\.', 'এই Google অ্যাকাউন্টে কোনো YouTube চ্যানেল নেই। অন্য অ্যাকাউন্ট বা ঠিক চ্যানেলটা বাছুন।'),
    (r'Another sign-in is still open\. Finish it, or wait ten minutes\.', 'আর একটা সাইন ইন এখনও খোলা আছে। সেটা শেষ করুন, বা দশ মিনিট অপেক্ষা করুন।'),
    (r'Sign-in was not finished\. ?(?P<app>.*)', 'সাইন ইন শেষ হয়নি। আবার "জুড়ুন" চাপুন। {app}'),
    (r'The app gave no lasting sign-in\.', 'অ্যাপটা স্থায়ী অনুমতি দেয়নি। আবার জুড়ুন।'),
    (r'The app gave no access: ?(?P<app>.*)', 'অ্যাপটা ঢুকতে দেয়নি। {app}'),
    (r'The name may have letters, numbers, - and _ only\.', 'নামে শুধু ইংরেজি অক্ষর, সংখ্যা, - আর _ চলে, ফাঁকা জায়গা নয়।'),
    (r'The site must look like (?P<what>.+)\.|The address must look like (?P<what2>.+)', 'ঠিকানাটা এমন হবে: {what}{what2}'),
    (r'The header name is not valid\.', 'header-এর নামটা ঠিক নয়।'),
    (r'Choose an app\.', 'একটা অ্যাপ বেছে নিন।'),
    # sending
    (r'No connection: .*|broken', 'ইন্টারনেট সংযোগ পাওয়া গেল না।'),
    (r'The connection broke\.?', 'সংযোগ মাঝপথে কেটে গেছে।'),
    (r'The answer was (?P<n>\d+)\.?', 'পরিষ্কার উত্তর আসেনি ({n})।'),
    (r'(?P<n>\d+), and the answer was cut short', 'উত্তরটা মাঝপথে কেটে গেছে ({n})।'),
    (r'The connection broke while publishing\. (It is not seen|Looking).*', 'প্রকাশ করার সময় সংযোগ কেটে গেছে। ভিডিওটা পৌঁছেছে কি না দেখা হচ্ছে।'),
    (r'The connection broke while publishing, and it was not seen.*', 'প্রকাশ করার সময় সংযোগ কেটে গেছে, আর Instagram-এ ভিডিওটা এখনও দেখা যাচ্ছে না। পরে এসে যেতে পারে।' + LOOK),
    (r"Today's limit is used up\. ?(?P<app>.*)", 'আজকের সীমা শেষ। পরে নিজে থেকেই আবার চেষ্টা হবে। {app}'),
    (r'Instagram is still preparing the video\. ?.*', 'Instagram ভিডিওটা তৈরি করছে, একটু সময় লাগে।'),
    (r'The upload was over a day old and has ended\. It is sent afresh\.', 'এক দিনের পুরোনো আপলোড বাতিল হয়ে গেছে, নতুন করে পাঠানো হচ্ছে।'),
    (r'Instagram could not use this video: ?(?P<app>.*)', 'Instagram এই ভিডিওটা নিতে পারেনি। {app}'),
    (r'A post with this same caption is already on Instagram\..*', 'ঠিক এই লেখার একটা পোস্ট Instagram-এ আগেই আছে, তাই পাঠানো হয়নি। নতুন ভিডিও হলে লেখাটা একটু বদলান।'),
    (r'Instagram gave no number for the upload\.|Instagram did not take the video\.', 'Instagram ভিডিওটা নেয়নি।'),
    (r'YouTube has the whole video and is still working on it\.', 'পুরো ভিডিও YouTube-এ পৌঁছেছে, ওরা এখনও কাজ করছে।'),
    (r'YouTube no longer knows this upload.*', 'পুরো ভিডিওটা পাঠানো হয়েছিল, কিন্তু YouTube আর তার খবর দিচ্ছে না।' + LOOK),
    (r'YouTube did not take the last piece\.', 'YouTube শেষ টুকরোটা নেয়নি।'),
    (r'The address for the upload is not one of Google\. Nothing was sent there\.', 'পাঠানোর ঠিকানাটা Google-এর নয়, তাই কিছু পাঠানো হয়নি।'),
    (r'The app refused: ?(?P<app>.*)', 'অ্যাপটা রাজি হয়নি। {app}'),
    (r'The corrected details have a run of their own already\.', 'ঠিক করা বিবরণ নিয়ে কাজটা আগেই আলাদা করে শুরু হয়ে গেছে।'),
    # flows
    (r'The (address|path) is not valid\.|the address in url .*|the program in args .*|\w+ must stand in the flow itself.*', 'ঠিকানা, অ্যাকাউন্ট আর প্রোগ্রাম কাজের ভেতরেই লেখা থাকতে হবে, বাইরে থেকে আসা লেখা দিয়ে ঠিক করা যায় না।'),
    (r'url must begin with https://', 'ঠিকানা https:// দিয়ে শুরু হতে হবে।'),
    (r'args must be a list.*', 'args একটা তালিকা হবে, যেমন ["ffmpeg", "-i", "a.mp4", "b.mp4"]।'),
    (r'(The program|This step) was cut off midway\..*', 'এই ধাপটা মাঝপথে কেটে গেছে। আবার চালানোর আগে দেখুন কতটা হয়েছে।'),
    (r'The program took too long and was ended\.', 'প্রোগ্রামটা বেশি সময় নিচ্ছিল, তাই থামানো হয়েছে।'),
    (r'The program ended with (?P<n>-?\d+): ?(?P<app>.*)|The program could not start: (?P<app2>.*)', 'প্রোগ্রামটা ঠিকমতো শেষ হয়নি। {app}{app2}'),
    (r'Not found: (?P<what>.*)', 'এই প্রোগ্রামটা কম্পিউটারে নেই: {what}'),
    (r'there are no steps|"each" needs steps of its own', 'অন্তত একটা ধাপ লাগবে।'),
    (r'"each" must be the last step', 'একসঙ্গে পাঠানো ধাপগুলো সবার শেষে থাকতে হবে।'),
    (r'"move" cannot stand inside "each".*', 'একসঙ্গে পাঠানোর ভেতরে ফাইল সরানো যায় না, কারণ বাকিদের তখনও ফাইলটা লাগে।'),
    (r'with "go_on" no "move" may follow.*', 'যে ধাপ আটকালেও বাকিরা এগোয়, তার পরে ফাইল সরানো যায় না।'),
    (r'the name .*', 'ধাপের একটা নাম (name) চলে না, বা দুবার আছে। অন্য নাম দিন।'),
    (r'"do" must be one of .*', 'এই ধরনের ধাপ টুল জানে না। "do" বানানটা দেখুন।'),
    (r'not known: (?P<what>.*)', 'এই ঘরগুলো চেনা যাচ্ছে না, বানান দেখুন: {what}'),
    (r'"when" needs exactly one.*|daily must look like.*|days must be from.*|app needs an account.*|folder and files must be text.*|every_minutes must be.*', 'কাজের শুরুটা (when) ঠিক লেখা হয়নি।'),
    (r'"when" may only read from an app.*', 'শুরুর অংশ অ্যাপ থেকে শুধু পড়তে পারে। এটা শুধু পড়ে বলে নিশ্চিত হলে path-এর পাশে "reads": true দিন।'),
    (r'This connection has its own step.*', 'এই অ্যাকাউন্টের নিজের ধাপ আছে: youtube_upload, facebook_video বা instagram_reel।'),
    (r'The answer of the app has no such list or id\.', 'অ্যাপের উত্তরে এই তালিকা বা নম্বরটা নেই।'),
    (r'The result could not be written down: .*', 'ফলটা লিখে রাখা গেল না। ডিস্ক ভরে গেছে কি না দেখুন।'),
    (r'(?P<what>\w+\.py): .*', 'টুলের একটা অংশ চালু হয়নি ({what})। বাকিটা চলছে।'),
]]


def one(text):
    for rule, ours in RULES:
        if m := rule.match(text):
            got = {k: v or '' for k, v in m.groupdict().items()}
            if 'rest' in got:
                got['rest'] = bengali(got['rest'])
            if 'name' in got:
                got['name'] = NAMES.get(got['name'], got['name'])
            for k in ('app', 'app2'):
                if got.get(k):
                    got[k] = f'অ্যাপের উত্তর: {got[k]}'
            return re.sub(r'\{([a-z]\w*)\}', lambda x: str(got.get(x[1], x[0])), ours).strip()
    return ''


def bengali(text):
    """A text that is Bengali already stays; what an app said in its own words is shown as that."""
    text = str(text or '').strip()
    if not text or re.match(r'[^a-zA-Z]*[\u0980-\u09ff]', text):
        return text
    out = [one(t) or t for t in ([text] if one(text) else text.split('; '))]
    return ' '.join(t if re.search('[\u0980-\u09ff]', t) else f'টুল বা অ্যাপের উত্তর: {t}' for t in out)


LINES = [('An earlier try with this same film ended unclear. It may be there already, or still come. Look there before you say yes.', 'সাবধান: এই ভিডিওটা আগে একবার পাঠানোর চেষ্টা হয়েছিল, পৌঁছেছে কি না নিশ্চিত নয়। পরেও এসে যেতে পারে। ওখানে গিয়ে নিজে দেখে তবেই "হ্যাঁ" দিন।'),
         ('Another copy of this tool may have sent this already. Look there before you say yes.', 'সাবধান: টুলের অন্য কপিটা হয়তো এটা আগেই পাঠিয়েছে। ওখানে গিয়ে নিজে দেখে তবেই "হ্যাঁ" দিন।'),
         ('One yes for all of this:', 'একটা "হ্যাঁ" এই সব কটার জন্য:'), ('public: everyone sees it at once', 'সঙ্গে সঙ্গে সবাই দেখতে পাবে'),
         ('AI label: this step cannot set it. Set it on Facebook by hand if the video needs it.', 'AI লেবেল: টুল এটা বসাতে পারে না। দরকার হলে Facebook-এ গিয়ে নিজে বসান।'),
         ('length and shape: not checked, because ffprobe is not installed', 'দৈর্ঘ্য আর মাপ: দেখা হয়নি, কারণ ffprobe বসানো নেই'),
         ('The video itself was sent already, with its earlier title and text. Only the thumbnail is still to come.', 'ভিডিওটা আগের শিরোনাম আর লেখা নিয়ে চলে গেছে। শুধু থাম্বনেল বাকি।'),
         ('The last piece broke off. If the video did arrive, it stays as it was sent. If not, it goes afresh like this.', 'শেষ টুকরোটা কেটে গেছে। ভিডিওটা পৌঁছে থাকলে যেমন পাঠানো হয়েছিল তেমনই থাকবে। না পৌঁছলে নতুন করে এভাবে যাবে।')]
CANNOT = 'CANNOT GO YET, correct it first or send it separately later: '


def question(text):
    """The tool's own lines of a question in Bengali. Whatever the owner wrote stays as it is, and lines of it always begin with "|"."""
    out = []
    for line in str(text or '').split('\n'):
        ours = dict(LINES).get(line)
        if line.startswith(CANNOT):
            ours = 'এখন যাবে না: ' + bengali(line[len(CANNOT):])
        elif line.startswith('to: '):
            ours = 'যাবে এখানে: ' + line[4:]
        out.append(ours or line)
    return '\n'.join(out)
