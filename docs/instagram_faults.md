# Instagram sundarban_explorer: faults and repairs

Kept by `instagram-analyst`. Done means: seen on the account.

| Found | Fault | Cause | Repair | State |
| --- | --- | --- | --- | --- |
| 2027-01-02 | Reels show a random frame instead of our thumbnail | The posting job sent video and caption only, no `cover_url` | The evening job puts our cover at the very start of the Instagram copy (4 frames); Instagram uses the first frame by default. Second way, if that is not enough: `cover_url` in the posting job, which only the owner can edit | changed on 2027-01-02; check on the first reel of 4 January |
| 2027-01-02 | Words at the top of a tall thumbnail would be cut off in the profile grid | The grid shows only the middle of the picture | The cover keeps words and face in the middle part | written in the guide; check on 4 January |
| 2027-01-02 | Older reels keep their random covers | The cover cannot be changed through the connection after posting | Files and a list for the owner's phone | open |
