---
key: notes
type: onenote
sections:
  - Team notebook > Plans
state:
  - last_checked
  - cursor
reader:
  - list notebooks: Bash(notes-cli notebooks *)
  - list sections: Bash(notes-cli sections *)
  - list pages: PowerShell(Get-NotesPage *)
  - read page: Bash(notes-cli read *)
  - show scope: mcp__notes_server__scope
reader_deny:
  - Bash(notes-cli delete *)
  - Bash(notes-cli move:*)
  - PowerShell(Remove-NotesPage *)
  - mcp__notes_server__delete_page
  - mcp__notes_admin
---

A CLI reader (made up) for the guard's source denies: its write commands
and tools in reader_deny, under Bash(...) and PowerShell(...).
