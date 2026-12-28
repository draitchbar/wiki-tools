# 32. ontology.md raises its format number only for what it uses
**Decision.** `ontology.md` says `"format": 2` only when it uses a form that format 1 doesn't have: a replacement per page type, any-of in a question, or fixed values in a list. The change that adds the first such form sets the number, and the one that removes the last sets it back; no command rewrites the file. A plugin refuses a format newer than it reads, and says to update it.

**Why.** A model read half would judge pages wrongly, so an older plugin has to stop, not guess. Always writing the newest number would lock older copies of the plugin out of wikis that gain nothing. A new form under the old number is an error because an older plugin would answer it with a puzzling line.

**Consequences.**
- A wiki whose file stays at 1 needs nothing: no migration, and it works with every version of the plugin.
- A change that sets 2 tells the user first to update every client and machine that uses or serves the wiki. No command can check that.
- "Newer than this plugin reads" is never a fault in the file, so no skill proposes a fix for it.
- Programs that read a wiki without the core, such as the `wiki-context` server (4), read `ontology.md` with their own code and follow the same number. A test holds their names equal to the core's.
- A next format follows the same rule. What a format holds: `plugins/wiki/skills/init/data-model.md`.
