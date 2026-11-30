---
type: tasker
title: Tasker (local test type)
access: script
platforms:
  - linux
  - windows
parameters:
  - board (required): board name
state:
  - last_checked: date
cite_prefix: Tasker
read_tools:
  - Bash(bash .claude/sources/types/tasker/fetch.sh *)
bookkeeping_tools:
forbidden_tools:
  - PowerShell(Set-TaskState *)
  - Bash(tasker close *)
  - mcp__tasker__close_task
guard_words:
scripts:
  - fetch.sh
---

# Source type: Tasker

## Check
## List new
## Fetch
## Mark ingested
## Cite
## Resolve citation
## Caveats
