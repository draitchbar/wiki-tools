---
serves: ms-teams
interface: 1
---

# teams-reader

The reader manifest (`docs/plans/teams-reader-plugin.md` in wiki-tools, "The injection interface"): the source type this plugin serves and the version of the wiki plugin's reader format it is written for. The wiki plugin's `sources.sh show` (at every use of an instance that names this plugin) and `sources.sh reader-check` compare `interface` with the contract's `reader_interface`. The notes are in the skill `teams-reader:ms-teams`.

The notes' section names, `## Bind`, `## List new`, `## Fetch`, `## Resolve citation` and `## Caveats`, are part of the reader interface: the wiki plugin names them. Renaming one, like a change to the reader format or to an operation the notes map, raises `interface` here and `reader_interface` in the `ms-teams` contract.
