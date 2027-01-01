# My automation tool

Our own small Zapier, free, on your own computer. It watches folders, the clock and connected apps, and does the steps of each flow. Python 3.11 or newer, nothing else to install.

```bash
python3 auto/auto.py run      # then open http://127.0.0.1:8770
python3 auto/auto.py check    # mistakes in the flows
python3 auto/test_auto.py     # tests against stand-in servers; test_page.py does the page in a browser
```

Connect apps, say yes or no, and see what failed on that page. Keys stay in `auto/private/`, readable by you only, and git ignores that folder.

## Apps

- **Own steps:** YouTube upload (goes on where it stopped after a broken connection) and Facebook page video.
- **Ready in the list:** Google Drive, Sheets, Calendar, Gmail (sending), Telegram, Notion, Slack, Airtable, GitHub, Shopify, WordPress.
- **Any other app** that has a web API, with a key or a sign-in.
- **Not possible:** apps without a public API, such as a personal WhatsApp account or a personal Facebook profile. Some apps ask for a developer account or a paid plan of their own.

Addresses and sign-in kinds in `apps.json` were written from knowledge on 2027-01-01. None has been tried with a real account yet.

## A flow: one JSON file in `auto/flows/`

Git ignores your flows, because webhook addresses in them are secret. To begin, copy `youtube-private.json.example` to `youtube-private.json`, correct it and set `"on": true`.

`when`, one of:

| | |
| --- | --- |
| `{"folder": "~/auto-upload", "files": "*.mp4"}` | a file that has rested for a minute, with its details beside it as `same-name.json` (or `"needs_details": false`) |
| `{"daily": "07:00", "days": ["mon", "fri"]}` | also later that day if the computer was off |
| `{"every_minutes": 30}` | |
| `{"app": {"account": "my-notes", "path": "..."}, "list": "results", "id": "id", "every_minutes": 5}` | each new thing in an app; what is there at the first look is left alone. Only requests known to be reading: GET, or a Notion query or search |
| `{"button": true}` | `auto.py start FLOW` |

Steps: `youtube_upload`, `facebook_video`, `app`, `message` (webhook), `voice`, `move`, `program`. `{file}`, `{name}`, `{folder}`, `{today}`, `{meta.title}`, `{item...}` and earlier results such as `{yt.link}` can be used in any setting.

```json
{"do": "app", "account": "my-bot", "method": "POST", "path": "sendMessage", "json": {"chat_id": "123", "text": "Done: {yt.link}"}}
```

## It asks before others can see something

- **Always waits for your yes:** public, unlisted or planned videos, and every `app` or `message` step to YouTube, Facebook, Instagram, Threads, X, TikTok, LinkedIn, Pinterest and similar places, unless it is known to be only reading.
- **Waits unless the step says `"ask": false`:** private uploads, messages and changes in other apps, also those that send on GET, such as Telegram.
- **Does not wait unless `"ask": true`:** reading, `program`, `voice`, `move`.

The page shows what will be sent. If the text, the address or a file in it changes after your yes, it asks again.

## When something goes wrong

- No connection, a busy server or a used-up daily limit: it waits and tries again, up to 30 times.
- The computer went off: it goes on where it was. A long upload gets a new key by itself when the old one ends.
- It cannot know whether something arrived (the line broke midway, or the other side answered with a fault of its own): it stops and asks you to look, so nothing is sent twice. A `program` that was cut off stops too. `"may_repeat": true` in a `message` or `program` step lets it repeat.
- A mistake in the details file: correct the file, then press "আবার চেষ্টা". It is read again. A mistake in the flow itself is different: a run keeps the steps it began with.
- The same video never goes twice to the same channel or page through the two upload steps. Once YouTube has it, only the thumbnail can be tried again or left out.
- One bad flow, file or saved sign-in is shown on the page, and the others go on.
- `move` never replaces a file. To another disk it copies, checks and only then removes.
- A second copy of the program with the same `private` folder does not start.
- A message on your phone: put `{"alert_url": "https://ntfy.sh/a-long-secret-word"}` in `auto/private/settings.json` (flow names and faults then pass through that service).

It works only while the computer is on, connected and the program runs. Start it at sign-in: Windows, a Task Scheduler task "At log on"; Linux, `@reboot` in `crontab -e`.

Google ends the sign-in of a project in "Testing" after 7 days, so set the project to "In production". YouTube's machine-readable API description, read on 2027-01-01, allows 100 uploads a day for each project and says uploads from unverified projects are not held private. Facebook's rules for an own app were not fully confirmed.
