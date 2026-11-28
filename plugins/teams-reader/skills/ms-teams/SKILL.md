---
name: ms-teams
description: Reader notes for an ms-teams source instance whose reader_plugin is teams-reader. Loaded by the ms-teams contract's Check, and later by /wiki:bind-reader; not for direct use.
user-invocable: false
---

# Reader notes: ms-teams

A stub for spike check 2: the `ms-teams` contract's Check loads this skill to confirm that the plugin an instance's `reader_plugin` names is loaded. If Check loaded you, say so and go on with its next step.

What moves in here (spike checks 3 and 4), from the `ms-teams` contract in the `wiki` plugin:
- the operation mapping for the claude.ai Microsoft 365 connector: which tool does each contract operation, with its fixed arguments;
- the connector's write tools to deny and the auxiliary rules a binding needs;
- the connector's quirks (paging, modified times, what its search indexes).
