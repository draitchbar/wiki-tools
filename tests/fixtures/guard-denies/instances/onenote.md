---
key: onenote
type: onenote
sections:
  - Team notebook > Plans
state:
  - last_checked
  - cursor
reader:
  - list notebooks: Bash(bash */plugins/onenote/scripts/onenote.sh notebooks)
  - list sections: Bash(bash */plugins/onenote/scripts/onenote.sh sections*)
  - list pages: Bash(bash */plugins/onenote/scripts/onenote.sh pages *)
  - read page: Bash(bash */plugins/onenote/scripts/onenote.sh page *)
reader_deny:
  - Bash(bash */plugins/onenote/scripts/onenote.sh signin*)
  - Bash(bash */plugins/onenote/scripts/onenote.sh signout*)
---

## Reader
The onenote plugin's script, run through bash from a clone (made up for the guard's fixtures): its read commands bound, signin and signout denied. A reader_deny item matches its whole pattern, never just the bash before its first `*`.
