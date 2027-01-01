# My automation tool

Our own small Zapier, free, on your own computer. It watches folders, the clock and connected apps, and does the steps of each flow. Python 3.11 or newer, nothing else to install.

```bash
python3 auto/auto.py run      # then open http://127.0.0.1:8770
python3 auto/auto.py check    # mistakes in the flows
```

Connect apps, say yes or no, and see what failed on that page. Keys stay in `auto/private/`, readable by you only, and git ignores that folder.

## Apps

- **Own steps:** YouTube upload (goes on where it stopped after a broken connection) and Facebook page video.
- **Ready in the list:** Google Drive, Sheets, Calendar, Gmail (sending), Telegram, Notion, Slack, Airtable, GitHub, Shopify, WordPress.
- **Any other app** that has a web API, with a key or a sign-in.
- **Not possible:** apps without a public API, such as a personal WhatsApp account or a personal Facebook profile. Some apps ask for a developer account or a paid plan of their own.

Addresses and sign-in kinds in `apps.json` were written from knowledge on 2027-01-01. None has been tried with a real account yet.

## A flow: one JSON file in `auto/flows/`

`when`, one of:

| | |
| --- | --- |
| `{"folder": "~/auto-upload", "files": "*.mp4"}` | a file that has rested for a minute, with its details beside it as `same-name.json` (or `"needs_details": false`) |
| `{"daily": "07:00", "days": ["mon", "fri"]}` | also later that day if the computer was off |
| `{"every_minutes": 30}` | |
| `{"app": {"account": "my-notes", "path": "..."}, "list": "results", "id": "id", "every_minutes": 5}` | each new thing in an app; what is there at the first look is left alone |
| `{"button": true}` | `auto.py start FLOW` |

Steps: `youtube_upload`, `facebook_video`, `app`, `message` (webhook), `voice`, `move`, `program`. `{file}`, `{name}`, `{folder}`, `{today}`, `{meta.title}`, `{item...}` and earlier results such as `{yt.link}` can be used in any setting.

```json
{"do": "app", "account": "my-bot", "method": "POST", "path": "sendMessage", "json": {"chat_id": "123", "text": "Done: {yt.link}"}}
```

## It asks before others can see something

Public, unlisted or planned videos, and every change in YouTube, Facebook or Instagram through an app step, always wait for your yes. A private upload and other apps wait too, unless the step says `"ask": false`. The page shows everything that will be sent.

## When something goes wrong

- No connection, a busy server or a used-up daily limit: it waits and tries again, up to 30 times.
- The computer went off: it goes on where it was.
- It cannot know whether something arrived: it stops and asks you to look, so nothing is sent twice. The same video never goes twice to the same channel.
- A message on your phone: put `{"alert_url": "https://ntfy.sh/a-long-secret-word"}` in `auto/private/settings.json` (flow names and faults then pass through that service).

It works only while the computer is on, connected and the program runs. Start it at sign-in: Windows, a Task Scheduler task "At log on"; Linux, `@reboot` in `crontab -e`.

Google ends the sign-in of a project in "Testing" after 7 days, so set the project to "In production". YouTube's machine-readable API description, read on 2027-01-01, allows 100 uploads a day for each project and says uploads from unverified projects are not held private. Facebook's rules for an own app were not fully confirmed.
