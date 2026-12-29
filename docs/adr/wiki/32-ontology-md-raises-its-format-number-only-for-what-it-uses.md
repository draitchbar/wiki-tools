# 32. ontology.md raises its format number only for what it uses
**Decision.** `ontology.md` says `"format": 2` only when it uses a form that format 1 lacks: a replacement per page type, any-of in a question, or fixed values in a list. The change that adds the first such form sets the number, and the one that removes the last sets it back. A plugin refuses a newer format than it reads, and says to update it.

**Why.** A model read half would judge pages wrongly, so an older plugin has to stop. Always writing the newest number would lock older copies out of wikis that gain nothing.

**Consequences.**
- A file that stays at 1 needs no migration.
- A change that sets 2 first tells the user to update every client and machine that uses or serves the wiki; no command can check that.
- "Newer than this plugin reads" is no fault in the file, so no skill proposes a fix.
- `wiki-context` reads `ontology.md` with its own code (4) and follows the same number; a test holds its names equal to the core's.
- The forms: `plugins/wiki/skills/init/data-model.md`.
