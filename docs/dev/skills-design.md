# How the skills work

What the `wiki` plugin's skills share, and why they work as they do. For changing a skill; what each one does for a user is in [skills.md](../skills.md).

**Contents**
- [The call form](#the-call-form)
- [Manual-only skills](#manual-only-skills)
- [The guard marker and the canary](#the-guard-marker-and-the-canary)
- [Reader selection and the probe](#reader-selection-and-the-probe)
- [Nobody to answer](#nobody-to-answer)
- [Unattended ingest](#unattended-ingest)
- [Research](#research)
- [Saving](#saving)

## The call form

A skill names the plugin's scripts as `{wiki} <command> <args>` (for example `{wiki} sources list`, `{wiki} lint`, `{wiki} save --check`) and the plugin's files as `{plugin}/...`. The SessionStart context header gives both, filled in: `{plugin}` is the plugin's folder (quoted `'...'`), `{wiki}` is `<py> -I -S -X utf8 '<plugin>/scripts/wiki.py'` (`<py>` is `py -3` on Windows, `python3` elsewhere), which the guard recognises and lets through without a prompt (`docs/dev/guard-internals.md`, "How the guard works"). No skill has a `` !`cmd` `` line or `${CLAUDE_PLUGIN_ROOT}` for a script call, since Copilot CLI fills in neither, and a relative path starting with `_` or `-` is written with a leading `./`. No skill's `allowed-tools` names a plugin script (the `git`, `pdftotext` and `libreoffice` entries stay), and no skill or contract names a core `.sh` script (`tests/test_agent_files.py`). A path the call form can't carry (Claude's absolute `tool-results/*.bin`, a name with `( ) ' & !`) goes as the first line of a file below the wiki or the key's cache folder, passed as `'@<file>'` to `{wiki} ocr` or `{wiki} decode-download` (without `--key`, `{wiki} ocr`'s path file can only be below the wiki).

## Manual-only skills

The manual-only skills (`init`, `add-source`, `ingest`, `clarify`, `lint`, `audit`, `commit-themes`; `disable-model-invocation`) start with a line saying to run only when the user typed `/<name>` and otherwise to stop and ask: Copilot CLI refuses such a skill at its `skill` tool, but a model can read the skill file and follow it by hand. A test plan therefore marks starting them as the user's step.

## The guard marker and the canary

The context holds `Wiki guard: active (<commit>)`, ahead of the wiki-conventions part's heading (the parts may arrive in any order, so not always at the top). Nothing proves the guard runs before a session starts; the wiki's CLAUDE.md rule has the first call be the canary, and the skills that read a source (`bind-reader`, `ingest`) also run `{wiki} guard-canary <nonce>` once per session and stop unless the output holds the guard's own refusal message (`guard canary: the guard ran and refused this call`).

## Reader selection and the probe

Every skill that reads a tool-neutral source (`ingest`, unattended too, `audit`, `research`, a re-read in `clarify`) first looks up the bound tools in the session's tool list, runs `{wiki} sources select <key> [<name>...]` with the names it found, and makes the probe call it prints, before any state, cursor or cache change (`plugins/wiki/skills/ingest/reader-selection.md`, `docs/adr.md` 12). Exit 4, no reader in this session, skips the source with nothing changed; a probe error is a failed Check; from then on only the printed items are called. The steps are a file the skills read, not part of the schema, whose parts are near the size limit for a session's context.

## Nobody to answer

With nobody to answer (a headless or autopilot run, or a question answered "the user is not available"): the run is unattended, as `/wiki:ingest --unattended` is: each question is deferred to `open-questions.md`, nothing that needed the answer is written, and the run reports the open questions (`plugins/wiki/schema/wiki-conventions.md`).

## Unattended ingest

Why `/wiki:ingest … --unattended` and `open-questions.md` work as they do (`docs/adr.md`, 12):

- **Closing a question:** in any ingest, material that settles an `unclear` or `conflict` question closes it. A `filing` question needs your answer; a `suspicious` one needs `/wiki:clarify`.
- **An answer you type into the file** (`answer: …`) is applied only by `/wiki:clarify`. While that edit is uncommitted, unattended runs refuse to start.
- **Fixed bullets per question,** so that scripts can count them.
- **No source name in an ID:** commit messages carry the IDs, and the guard refuses those words.
- **The skills are prose:** a live run checks them, not the tests.

## Research

Why `/wiki:research` runs as it does (`docs/adr.md`, 5; what a run does: `docs/dev/source-reference.md`, "Research types"):

- **Model and effort:** the agents run on the session's model at medium effort, so start the session on the strongest model it offers. A smaller model or low effort gave thinner and some wrong answers. A cheaper setup must cost at least 15% less at equal quality.
- **Questions:** only what the user alone can answer, can't answer now and matters for the wiki's purpose goes to `open-questions.md`, usually a handful: a run can produce many, and `/wiki:clarify` takes them one by one. Claims that couldn't be verified, with nothing to decide, stay in the page's own list. A run without pages raises none, since a question needs a page for its marker.
- **No code index:** searches scoped to a few paths, and leaving bulk files out, are the fix for slow searches. An index must save at least 25% of the time or cost at equal quality.
- **If an index comes,** it only gives leads. It is built in the cache, never in the clone. The names kept for it are in the `codebase` contract's Caveats.

## Saving

The flow as a diagram: [skills.md, "Saving"](../skills.md#saving).

**The exit code** of `{wiki} save` tells `/wiki:save` what to do: 0 saved (or nothing new), 1 refused, 3 a merge conflict left in progress. A permission refusal lists the commits it asks about as `commit:` lines. A refusal is shown with its fix and never worked around; most are the user's to fix (the config, the remote, the host's protection).

**Conflicts** are resolved by fixed rules first; save prints a `resolved: <path>: <rule>` line per file it resolved whole, and Claude resolves the rest:

- **`raw/sync-log.md`** takes each source's state lines from the side with the later history row (the remote's on the same date) and keeps both sides' history rows.
- **`raw/state/*.tsv`** keeps both sides' rows (a URI with two different tokens is checked again by the next ingest).
- **`open-questions.md`** keeps both sides' blocks (a duplicate ID is renumbered).
- **Pages and `wiki/index.md`** combine both sides; two figures for one fact are both kept and raise a `conflict` question.
- **Anything else** is combined, or else the remote's version is kept and what was dropped is recorded.
- **Left to Claude,** since no rule decides them: page bodies, index rows for one page with different summaries, a history row edited on both sides, newest-first history tables, protected files and files with CRLF line endings. A conflict in a protected file (`.claude/…`) is the user's to resolve. One in `ontology.md` is the user's to decide (an unattended run aborts the merge).
- **The log:** each merge gets a `## YYYY-MM-DD | merge | <files>` entry in `wiki/log.md`, one line per file, those save resolved included.

How the push is kept to the right place (`docs/adr.md`, 18; conflicts: 27; turning it on, and which paths need your permission: `docs/setup.md`, "Saving"):

- **The target** is the URL and branch in the committed config, read from HEAD. Save takes no URL, and refuses when git's config would send the pinned URL elsewhere.
- **Git runs in a cleaned environment:** without the git settings the session's environment carries, without hooks, without a prompt for a password, and with TLS checks on.
- **Your permission** is an "ask" from the guard. A headless run can't be asked and is denied, so an unattended run uses a holding branch.
- **`origin/<base>`** is moved to the remote's branch by a save and by `--update`, when `origin` is the pinned URL. If that fails, save only warns.

Other ways, not taken:

- **A `git push` the guard lets through:** git takes the remote, the branch and the URL from config a session can change.
- **A pre-push hook:** it must be installed in every cloud VM, and `core.hooksPath` switches it off.
- **A Stop hook:** it runs after every turn and would push half-finished work.
- **A branch and pull request per run:** until one is merged, the next run ingests the same material again and the sync-log diverges.
- **Rebase:** it rewrites commits and can stop at each one.
- **A check of the content for personal data:** the wiki is private, so this is an accepted risk. What is pushed stays in the history.
- **A list of refused git settings:** constant upkeep, and it would refuse the cloud proxy's own settings.

Left open:

- A command obfuscated enough to pass the guard can push anywhere.
- `core.sshCommand` or a proxy can redirect the connection, and git's config can change between save's check and its push.
- You can allow a change without reading its diff.
- On a host other than GitHub, save can't check the protection against force pushes and deletion; it only reminds you.
- Lint findings never block a save, since a cloud session's unpushed commits are lost.
