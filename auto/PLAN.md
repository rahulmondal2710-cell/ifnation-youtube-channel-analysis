# Plan: the large tool (owner's wish, 2027-01-01)

Goal: what Zapier can do, on the owner's own computer, made on the page itself in simple Bengali, without code. Zapier's own pages could not be opened; the comparison rests on search results and knowledge.

Not possible at home: running while the computer is off, receiving webhooks without a public address, ready connections to thousands of apps, apps that demand a review or contract.

Rules for every part: standard library only; nothing sent twice; what goes out waits for the owner's yes unless they chose otherwise for a harmless step; keys never leave; page only on 127.0.0.1; outside text is never an address, path, setting, command or condition.

## Who changes which file
| Stage | Part | Files | Agent's tests |
| --- | --- | --- | --- |
| 0 | Ground: outside text in `args`, `url`, `path`, `query` always asks; step names `meta` and `file` reserved; page key not given to another user of the computer; empty hooks | `auto.py`, `places.py`, `test_auto.py`, `start.*` | outside text, reserved names, second user, foreign Origin |
| 1A | Builder page | `build.py`, `build.html`, `catalog.json`, `test_build.py` | beginner's path at 390 px, test button writes nothing, two tabs, power cut, old videos not sent, scripts in titles |
| 1B | Steps `filter`, `format`, `wait`, `table` | `logic.py`, `test_logic.py` | kill at every point, clock jumps, huge input, formula injection |
| 2C | YouTube comments to a table, backup to Drive, paging | `sources.py`, `test_sources.py` | many pages, same id twice, cut upload, quota |
| 2D | `split`, `loop`, `on_fault`, `find`, `flow` | `auto.py`, `logic.py`, `test_logic.py` | kill midway, loop of 51, cycles, yes only for its own part |
| 3E | AI step: local Ollama or own key with a spending cap | `ai.py`, `test_ai.py` | instructions hidden in comments, cap with three workers |
| 3F | Local form as a start | `form.py`, `test_form.py` | |
| 4 | Webhook mailbox, only on need | `inbox.py` | forged, repeated, oversized |

## Contract between the parts
- `logic.STEPS` is a dict `name -> Step` joined into `auto.STEPS`. Each step tells: its fields with type and whether needed, whether it sends something out, whether it may be repeated, and its run function.
- A step gets its filled settings, the run's context and a small `box` for what it must remember, and returns a dict of results, or one of two signals: `Stop(reason)` ends the run as "শর্ত মেলেনি", `Later(until)` waits without counting as a try.
- `/build*` on the local page goes to `build.handle(...)`. It saves flows only as off. Switching on is a separate act.
- `catalog.json` is the one list of starts and steps the builder shows: Bengali title, fields, results, sample.

## Steps
- `filter`: all or any of equals, contains, greater, less, empty, before, after.
- `format`: fixed list: trim, replace, shorten, split, join, number, arithmetic, date, lookup, default. No `eval`.
- `wait`: for a time or until a time; the end is stored in the run.
- `table`: add, find, update, take; rows unique by run and step, so a crash cannot double them. CSV export makes formulas harmless.

## Computer switched off
Free now: YouTube's own publish time, and Windows Task Scheduler waking a sleeping computer. A rented server would need the owner's keys to leave home, so it is not recommended.
