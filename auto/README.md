# My automation tool

Our own small Zapier, free, on your own computer. It watches folders, the clock and connected apps, and does the steps of each flow. Python 3.11 or newer, nothing else to install.

**First time:** install Python 3.11 or newer from https://www.python.org/downloads/ (Windows: tick "Add python.exe to PATH"). Copy the whole `auto` folder into your own user folder, not to a USB stick, a shared folder or a folder that OneDrive or Google Drive copies, because the keys will lie inside it. Then double-click `start.bat` on Windows, or type `sh start.sh` in a terminal on Mac or Linux. The page opens by itself. Closed it? Start the same file again; the tool goes on and only the page opens. Keep the black window open: closing it stops the tool. How to get the keys: `SETUP_BN.md`. **Not tried on a real Windows or Mac computer yet.**

```bash
python3 auto/auto.py run --open   # also opens the page
python3 auto/auto.py check    # mistakes in the flows
python3 auto/test_auto.py     # tests against stand-in servers; test_page.py does the page in a browser
```

Connect apps, say yes or no, and see what failed on that page. Keys stay in `auto/private/`, and git ignores that folder.

## Apps

- **Own steps:** YouTube upload (goes on where it stopped after a broken connection) Facebook page video, and Instagram reels (professional accounts only).
- **Ready in the list:** Google Drive, Sheets, Calendar, Gmail (sending), Telegram, Notion, Slack, Airtable, GitHub, Shopify, WordPress.
- **Any other app** that has a web API, with a key or a sign-in.
- **Not possible:** apps without a public API, such as a personal WhatsApp account or a personal Facebook profile. Some apps ask for a developer account or a paid plan of their own.

Addresses and sign-in kinds in `apps.json` were written from knowledge on 2027-01-01. The permissions of Google, Meta, Slack, Shopify and WordPress were compared that day with search extracts of the official pages, because the pages themselves could not be opened. None has been tried with a real account yet.

## A flow: one JSON file in `auto/flows/`

Git ignores your flows, because webhook addresses in them are secret. A quite new tool puts three flows in place by itself, for a first trial one place at a time: `1-youtube` (private, asks, **on**), `2-facebook` (unpublished, off) and `3-instagram` (off). See `SETUP_BN.md`.

`when`, one of:

| | |
| --- | --- |
| `{"folder": "~/auto-upload", "files": "*.mp4"}` | a file that has rested for a minute, with its details beside it as `same-name.json` (or `"needs_details": false`). Capital letters make no difference (`clip.MP4`). Files that no flow takes are named on the page |
| `{"daily": "07:00", "days": ["mon", "fri"]}` | also later that day if the computer was off |
| `{"every_minutes": 30}` | |
| `{"app": {"account": "my-notes", "path": "..."}, "list": "results", "id": "id", "every_minutes": 5}` | each new thing in an app; what is there at the first look is left alone. Only the first page of results is read, so let the newest come first; when too much came at once, the page says so. Only requests known to be reading: GET to an app that the tool knows, or a Notion query or search. For another app that surely only reads, put `"reads": true` beside the path |
| `{"button": true}` | `auto.py start FLOW` |

Steps: `youtube_upload`, `facebook_video`, `instagram_reel`, `each`, `app`, `message` (webhook), `voice`, `move`, `program`. `{file}`, `{name}`, `{folder}`, `{today}`, `{meta.title}`, `{item...}` and earlier results such as `{yt.link}` can be used in any setting. A step's `"name"` may not be `file`, `folder`, `name`, `today`, `sum`, `meta`, `item`, a number, or a name that stands twice.

```json
{"do": "app", "account": "my-bot", "method": "POST", "path": "sendMessage", "json": {"chat_id": "123", "text": "Done: {yt.link}"}}
```

### One video to YouTube, Facebook and Instagram

Only after each place has worked alone. Copy `flows/all-three.json.example` to `flows/all-three.json` and put in your numbers. For each video put `same-name.json` beside it, made from `video-details.json.example`.

YouTube gets it first, privately and without a question (set `"ask": true` there if you want one). Then one question shows the whole text for Facebook and Instagram, and one yes sends both. Nothing stops or repeats another:

- `"go_on": true`: when YouTube fails, or has to wait long, that step moves to a run of its own, with its half upload, and the rest goes on.
- `"each"`: after the yes every part has a run of its own, with its own "try again". If its text or film has changed since the yes, that part asks again. It must be the last step, and the file stays where it is, because a part may still need it.

**Instagram:** always public, so it always asks. 3 seconds to 15 minutes, at most 300 MB, mp4 or mov, best upright 9:16; `ffprobe`, if installed, checks this first. After a break during the upload the film is sent again from the start (nothing was visible yet). After a break while publishing, the newest posts are read, and nothing is published again by itself. A caption that is already among the newest 25 posts is refused. `"ai_label": true` sets Meta's AI label. On Facebook this step cannot set that label; do it there by hand.

**Captions** for both: at most five hashtags, no outside links, "follow" and not "subscribe".

## It asks before others can see something

- **Always waits for your yes:** public, unlisted or planned videos, every Instagram reel, a step in which text from a message, an app or a program stands in a path, `args`, `url`, `path` or `query`, and every `app` or `message` step to YouTube, Facebook, Instagram, Threads, X, TikTok, LinkedIn, Pinterest and similar places, unless it is known to be only reading.
- **Waits unless the step says `"ask": false`:** private uploads, messages and changes in other apps, also those that send on GET, such as Telegram.
- **Does not wait unless `"ask": true`:** reading from a known app (a GET to any other address counts as sending), `filter` and the like, `program`, `voice`, `move`.

Text from outside never decides the account, the channel, the method, the server of a `url` or which program is started: such a flow is refused.

The page shows what will be sent, and for each file the beginning of its sum (SHA-256); only those bytes are sent. If the text, the address or a file in it changes after your yes, it asks again. A yes counts only for the text that your page was showing.

## When something goes wrong

- No connection, a busy server or a used-up daily limit: it waits and tries again, up to 30 times.
- The computer went off: it goes on where it was. A long upload gets a new key by itself when the old one ends.
- It cannot know whether something arrived (the line broke midway, or the other side answered with a fault of its own): it stops and asks you to look, so nothing is sent twice. A `program` that was cut off stops too. `"may_repeat": true` in a `message` or `program` step lets it repeat.
- A mistake in the details file: correct the file, then press "আবার চেষ্টা". It is read again, as long as the video beside it is still the same one. A mistake in the flow itself is different: a run keeps the steps it began with.
- The same video never goes twice to the same channel or page through the two upload steps. Once YouTube has it, only the thumbnail can be tried again or left out.
- You said no: nothing goes. Correct the text or rename the film, then press "আবার চেষ্টা" beside it. The run begins afresh, and from then on every step of it that sends something asks.
- Instagram: when an end was unclear and you sent the film afresh, the earlier try is remembered. Before the same film goes there again, also from another flow, the account is looked at, and the question says that it is not sure.
- One bad flow, file or saved sign-in is shown on the page, and the others go on.
- `move` never replaces a file. To another disk it copies, checks and only then removes.
- A second copy of the program with the same `private` folder does not start. If another program holds the port, it says so, and that the tool is not running.
- A copied, moved or older `private` folder stops everything until you press "এখন থেকে এটাই চালাব". Then films that lie in the folders and unfinished work are asked about. It is noticed by a small file in `~/.auto-lists` (no keys in it). **Not noticed:** the old copy on another computer.
- A clock that shows a date before December 2026 stops everything. A list that began under such a clock asks about every film that was there. A clock that is wrong by less is not noticed, unless a film is newer than the clock.
- A message on your phone: put `{"alert_url": "https://ntfy.sh/a-long-secret-word"}` in `auto/private/settings.json` (flow names and faults then pass through that service).

## Security: what is closed, and what is not

- The page listens only on this computer, refuses other websites, and wants a secret with every button press. The secret is new at each start and stands only in the page. The page opens only in a browser that came in through `private/open.html`, a file that only you can read. Its link works once and is not left in the history. Everyone else sees only how to open it.
- The folder with the keys is closed to other users: `chmod` on Mac and Linux, `icacls` on Windows. No step may read or send a file from it, also not through links or "..".
- Keys are blacked out in faults, questions and messages. They go only to the address they belong to, never along a redirect.
- **Not stopped:** a program that runs under your own user name can read the page, its secret and the key files. Whoever sits at your open browser can press the buttons. The cookie of the page is also sent to other programs on this same address (127.0.0.1) if you open their pages in the same browser while the tool runs; never open such a page of another user. An administrator can read everything. The keys are not encrypted on the disk. A `program` step can do whatever you can. On a USB stick without file rights (FAT, exFAT) the folder cannot be closed. So use it only on your own computer with a password, and keep the disk encrypted.

## Making flows on the page

"নিজের কাজ বানান বা বদলান" opens the builder (`build.py`, `build.html`, `catalog.json`). It saves flows switched off; switching on is a separate press. Flows can be copied and removed there; a removed one is kept in `private/removed-flows`. It works with folders inside your own user folder, and on another disk once you have opened that disk on the page. Own tables (`table`) can be downloaded from the first page as CSV. Steps with `program` are only written by hand.

No app has been tried with a real account yet, and the page says so at each. Set `"tried": true` in `apps.json` after a real one has worked.

## Updating

Stop the tool, then copy `private/` and your own `flows/*.json` from the old folder into the new one. Start the new one, press "এখন থেকে এটাই চালাব", then rename the old folder and remove its `start.bat`; delete it after a few days, because keys lie in it. `private/auto.db` knows which films were sent. With a new, empty list the tool asks before it touches any film that lay in the folder before.

## Tests

`python3 test_auto.py` (the tool), `test_attack3.py` (an independent tester's attacks), `test_logic.py`, `test_build.py`, `test_page.py` (browser). All of them side by side: `python3 test_all.py`, or `python3 test_all.py 3` for three times in a row.

## A new kind of step

One line in `STEPS` in `auto.py`: its name, what it does, its fields, whether it sends something out (`public`, `sends` or `own`), its checks before the question, and the class with its tests in `test_auto.py`. A test fails when something of this is missing.

A module of its own (such as `logic.py`) gives `STEPS`, `Box`, `Stop`, `Later`, and if it likes `Wrong`, `MISSING`, `faults(step)` and `prepare(db)`. Its name stands in the list beside `join_steps` in `auto.py`. Each step is `run(p, ctx, box)` and returns a dict of results, `Stop(reason)` or `Later(until, note)`. It may be looked at earlier than `until`, at least every 7 hours, and then returns `Later` again. `repeat=False`: never done again after a break. `shared=True`: `box.db` is open in the same transaction that writes down that the step is done. Without these files the tool works all the same.

## Starting it every day

It works only while the computer is on, connected and the program runs. Start it at sign-in: Windows, a Task Scheduler task "At log on"; Linux, `@reboot` in `crontab -e`.

Google ends the sign-in of a project in "Testing" after 7 days, so set the project to "In production". YouTube's machine-readable API description, read on 2027-01-01, allows 100 uploads a day for each project and says uploads from unverified projects are not held private. For Meta see `SETUP_BN.md`.
