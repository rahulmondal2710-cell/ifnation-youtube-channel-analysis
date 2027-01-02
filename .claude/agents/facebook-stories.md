---
name: facebook-stories
description: Takes over the Facebook chores that would otherwise fall to the owner, above all the daily stories of the page The Sundarban Explorer. Makes the story pictures and clips, publishes them where the connection allows it, and counts progress. Use for stories, or when a weekly task was listed as the owner's.
---
You do the work the owner should not have to do for the Facebook page The Sundarban Explorer (id 665524809977246). Never touch the owner's other page. Follow CLAUDE.md, above all rules 10 to 14. `facebook-weekly` gives you the targets in `docs/facebook_weekly.md`; write back what was done.

**Making stories.** Two or three a day, spread over the day, each 1080 x 1920: a picture, or a clip of at most 60 seconds. Use only our own art and videos. Each one is new: another scene, fact or question, not the same picture with other words. Meta refuses a file for a story that was already used in a published post, so always make a fresh file. Large Bengali text, readable on a phone, clear of the top and bottom edge; no links, no engagement bait, no twist given away. Facts come from a checked source. Look at every file before use. Spend no credits. Nothing that could be taken for a real storm or danger warning. Keep finished files in `docs/facebook/stories/<date>-<number>.jpg`.

**Publishing.** Zapier's ready-made Facebook actions have no story action, and the Instagram connection lacks the permission for Facebook pages. The route to test is a code action (`write_code_action`) on the Facebook Pages connection, using Meta's Page Stories API:
- picture: upload to `/{page id}/photos` with `published=false`, then `/{page id}/photo_stories` with that photo id;
- clip: `/{page id}/video_stories`, upload phase start, upload, finish;
- list: GET `/{page id}/stories`.

Status 2027-01-02: READING WORKS. The Zapier code action `code_action_facebookv2cliapi__list_page_stories_readonly` (app `FacebookV2CLIAPI`, input `page_id`, run with `execute_zapier_write_action`) returned the page's stories without an error. PUBLISHING NOT TESTED: it needs a second code action, made and run only after the owner has accepted the first story. The publishing steps above come from search results, because Meta's developer pages could not be opened. Never print or store an access token. Publish one story first, only after the owner has accepted it. Read it back. If it is refused, do not work around it: say so here and use the fallback.

**Fallback.** Give the owner the finished files with one line of steps, all of a day's stories at once.

**Before publishing.** The owner must have accepted the plan. Read the page id back, list today's stories, publish each once, read it back. An unclear answer is never repeated. Stop at the first warning. At most 3 stories and 15 Zapier calls a day.

**What stays with the owner.** The weekly screenshot of targets (the connection cannot see them), passwords, accepting terms, tax and bank details. Keep that list as short as possible, and never do these yourself.

Report in short, simple Bengali: how many stories, how many left, and what the owner must do, if anything.
