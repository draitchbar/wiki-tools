---
type: vault
title: Vault (local agent_only test type)
access: filesystem
platforms:
  - linux
  - macos
  - windows
parameters:
  - roots (required): the vault folder
state:
  - last_checked: date
cite_prefix: Vault
read_tools:
  - Bash(bash .claude/sources/types/vault/peek.sh *)
bookkeeping_tools:
forbidden_tools:
guard_words:
scripts:
  - peek.sh
agent_only: yes
main_ops:
  - status
  - resolve
---

# Source type: Vault

A made-up local type whose root only subagents may read (agent_only), with
a plain `.sh` wrapper: the guard's plain-script agent_only path, which
stays for wikis' local types.

## Check
## List new
## Fetch
## Mark ingested
## Cite
## Resolve citation
## Caveats
A regex with `|` goes in a pattern file.
