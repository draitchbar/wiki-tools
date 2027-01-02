---
name: save
description: Save the current wiki's commits to its own remote with the wiki's save command, which pushes to the default branch at the URL pinned in the wiki's committed save config. Merges the remote's changes first and resolves conflicts by fixed rules; paths outside the wiki's content need the user's permission. Use when the user asks to save, push or sync the wiki, or accepts an ingest's offer to save.
argument-hint: "[--check]"
allowed-tools:
  - Bash(git status *)
  - Bash(git diff *)
  - Bash(git log *)
  - Bash(git show *)
  - Bash(git add *)
  - Bash(git commit *)
  - Bash(git merge --abort)
---

# Save: $ARGUMENTS

Arguments: `$ARGUMENTS` (the text after `/wiki:save`; empty when none was given)

Save this wiki's commits to its remote. **You never push yourself**: `git push` and GitHub's tools are refused by the guard, and only `{wiki} save` pushes, to the URL and branch the wiki's committed `.claude/settings.wiki.json` pins. Saving is opt-in per wiki; `/wiki:init` (check mode) says how to turn it on.

**Hard rules**
- Run `{wiki} save` exactly as written here or as it prints, one call per Bash call, nothing around it (no `;`, `&&`, pipes, variables, redirection).
- **Never work around a refusal.** No `git push`, `gh`, a GitHub tool, `git config`, `git remote`, an edit of the save config or `.git/`, or another argument list to get past it. Report it with its fix; the fixes outside the wiki's content are the user's.
- Only commits are saved. Uncommitted changes stay local (`{wiki} save` warns); don't commit someone else's work to get it saved: ask.
- The script's output is the record: show its lines to the user, and never claim a save it didn't report.
- The guard matches command text: a commit message (or any command) that names `save.sh` or the `wiki.py` save call, holds `git` and the word `push`, or starts a line with `gh pr`, `gh api` and the like is refused. Leave those words out; a merge commit uses `--no-edit`.

## 1. Run it
- The Arguments line holds `--check`: run `{wiki} save --check`. It does everything but the merge and the push and says what a save would do. Report that and stop: a `--check` run never goes on to the permission call (`--allow`), even when it is refused with `these changes need your permission`; report those paths, and that a plain `/wiki:save` asks for them.
- Otherwise run `{wiki} save`. It fetches the remote's branch from the pinned URL, merges it when the remote has moved, checks the paths and the host's protection, and pushes.

Then by its exit code:
- **0, done.** Report the first line (`saved <commit> to <branch>`), the `merged <branch> from the wiki's remote first (…)` or `nothing new: <branch> already has it` line after it, and every `save: warning:` or `save: note:` line (uncommitted changes not saved; a host whose protection the script can't check, which the user must confirm refuses force pushes and deletion). `--check` prints `checked: would push <commit> to <branch>` and `would merge …` or `nothing new: …`.
- **3, merge conflict.** The merge is left in progress. Stdout lists `resolved: <path>: <rule>` lines (save resolved and staged those files) and then `conflict: <path>` lines (left for you). Follow **Conflicts**, then run the same call again. Exit 3 also when there are only `resolved:` lines: the merge still needs its log entry and commit.
- **1, refused.** The `save: refused: <reason>` line and the lines after it say why. One exception: `save: internal error after the push (<branches>): …` means the push to those branches went through and something failed afterwards; report it as saved, with the error. By the reason:
  - `these changes need your permission: …`: **Permission** below.
  - `the --allow list isn't the set of paths that need permission`: the paths changed since the diff was shown. Show the diff again (**Permission**, steps 1 to 3) with its fresh `look:` line and `commit:` lines, for the paths its `need permission:` line names, then run its `run:` line (or, in its place, the way out of step 4).
  - `no path needs permission`: run its `run:` line, the plain call.
  - `a merge is in progress`, or `conflict markers left in <paths>`: an earlier merge isn't finished. Resolve the files (`git diff --name-only --diff-filter=U` lists the unmerged ones, none when save resolved them all: log and commit; markers left in committed files are fixed and committed the same way) by **Conflicts**, then save again.
  - `saving is off for this wiki …`: say so; turning it on is the user's (`/wiki:init` check mode lists the steps). Stop.
  - `… moved meanwhile; run save again`: run the same call once more.
  - `a holding branch is on the wiki's remote (claude/wiki-…): merge it, then delete the branch`, or `claude/wiki-… already exists on the wiki's remote: merge it, then delete the branch` (unattended forms only): an earlier unattended save waits on that branch for the user; report it. A branch merged by squash still counts until it is deleted.
  - anything else: show the message and its detail lines as they are, with the fix they name, and stop. These are the user's to fix: the config differs from the committed one, is invalid or isn't valid JSON; the remote's config pins another URL; a git setting (`url.*.insteadOf`, `url.*.pushInsteadOf`, a remote named like the URL) could send the push elsewhere; this session's repository isn't the pinned remote; the remote has no such branch yet, or shares no history with the wiki; the host's protection is missing or can't be checked (no `gh`, an API error, a repository or branch name it can't check, too many rules, a rule naming no ruleset, a ruleset that doesn't say or lets you bypass it); symlinks or submodules; a failed push or merge; a missing git identity for a merge; an internal error.

## Permission
Paths outside the wiki's content folders (the config's `content_paths`, as the remote's branch has it), and control files at any depth even inside them (`CLAUDE.md`, `CLAUDE.local.md`, `.claude/…`, `.mcp.json`, `.gitattributes`, `.gitignore`, `.github/…`, `.githooks/…`, the save config itself), can change how Claude, git or the host behave, so a save that changes them needs the user's explicit yes. The refusal prints these lines (one `commit:` line per commit that changes these paths, oldest first):
```
save: refused: these changes need your permission: <paths>
look: git diff <from> <to> -- <paths or folders>
commit: <short sha> <subject>
run: <py> -I -S -X utf8 '<root>/scripts/wiki.py' save --allow '<path>' ...
```
1. **Show the diff.** Run the `look:` line as printed and show the user its output, whole. The guard refuses a command naming `.claude/settings…`, `.claude/sources`, `.claude/skills`, `.claude/agents`, `.mcp.json` and the like, so the `look:` line names a folder in place of such a path: `.claude` for any path under `.claude/` (`.github`, `.copilot` and a few more likewise), the folder of a file with `.mcp.json` in its name (`.` at the root); the diff then shows more than these paths: point the user to theirs. The guard also refuses a path with the word `push` in it: name its parent folder instead (`.` for a file at the root). The Read tool reads any of these files as they are now.
2. **Explain** in a few lines what each path's change does, and which commits made it: read them from the `commit:` lines (at most 20; `commit: ... and <n> more` means more exist). Only when none are printed, run `git log --oneline <from>..<to> -- <path>` (the `<from>` and `<to>` of the `look:` line, with the same folder form where the path is refused).
3. **Ask for the permission prompt.** Tell the user that the next call shows Claude Code's permission prompt naming these paths, and that they should choose a plain **Yes** only if the diff is what they want saved, never "don't ask again" (that would save a standing rule outside this flow).
4. **Run the `run:` line** exactly as printed (it is the call form with the plugin root resolved), as its own Bash call. The guard asks the user; on their Yes, `{wiki} save` checks that the list is exactly the paths that need permission and pushes. Report its result as in step 1.
   Where a `run:` line would be, `{wiki} save` may print `can't be allowed by --allow: …` with the way out (a path with a space, a quote, a glob or other special character, or a leading `-`; a path with the word `push` when the call also holds the word `git`, which the guard refuses as a git push; more than the guard's limit for one call, 50 paths or 2000 characters), or that the plugin's own path holds a character, or the words `git` and `push`, the call can't carry. Then there is no call to run: tell the user. A path is renamed by a commit of yours after their go; otherwise the change waits for an unattended run's holding branch, which the user merges, then deletes.
5. If the user says no (or the call is denied), nothing is pushed. Say that the commits stay local, and that a later save asks again; the user may also undo the change with a new commit.

## Conflicts
`{wiki} save` (and its `--update` form) **merges** the remote's branch, never rebases, and never holds back for a conflict: both sides stay in the history. On a conflict it stops with the merge in progress. Before it stops, save itself resolves the hunks the rules below already decide, in `raw/sync-log.md` (state lines and history rows), `wiki/index.md` (rows) and other pages under `wiki/` but `wiki/log.md` (the `updated:` and `status_as_of:` dates in the frontmatter), never in a protected or control file. A file it resolved whole is staged and printed as `resolved: <path>: <rule>`; a partly resolved one has only the rest still marked and is a `conflict:` line. After `save: warning: couldn't stage …`, the files it names are resolved but not staged: stage them with the merge. After `save: warning: couldn't apply the merge rules to <path> …`, that file is as git left it: resolve it by the table. Show every `save: warning:` line in the report. A `.save-merge-*` file left beside a file by an interrupted save is safe to delete. Resolve every `conflict:` file by the rules below, the same in an attended and an unattended run (`/wiki:ingest`'s **Unattended** follows this section) except where a rule says otherwise. If `ontology.md` is among them, take it first. With no `conflict:` line, go to step 5.

1. Read each conflicted file. Between `<<<<<<<` and `=======` is this wiki's side, between `=======` and `>>>>>>>` the remote's. `git show :2:<path>` and `git show :3:<path>` print the whole of each side.
2. Resolve it by the first rule that fits:

| File | Rule |
|---|---|
| `raw/sync-log.md` | For each source key, its state lines (`<field>_<key>: …`) come from the side whose newest history row for that key is later (same date: keep the remote's state lines); the history table keeps both sides' rows, by date. Items both sides ingested may now be on pages twice; the page rule handles that. |
| `raw/state/*.tsv` | Keep both sides' rows. Where both sides have a row for the same URI with different tokens, keep both: the next ingest that reads that item again sees it as changed, checks it and saves it once. Two identical rows are one row. |
| `open-questions.md` | Keep both sides' blocks. Two blocks with the same ID but different questions: the remote's keeps its ID, this side's gets a new one (`-2`, `-3`, as ingest's **Open questions** says), and its `^[open: <id>]` markers on this side's pages are rewritten to it. The same question on both sides is one block, merged as ingest merges questions. |
| Pages under `wiki/`, `wiki/index.md` | Combine both sides: every fact, citation and index row from either (a page is listed once: a moved row keeps its new place and the later date). Two different figures for the same fact are both kept, each with its citation, and raise a `conflict` question (`open-questions.md`, as ingest's **Open questions** says), whose marker goes after the two figures. `updated:` takes the later date. |
| `ontology.md` | The user's to decide. Attended: show both sides, propose the result as `{plugin}/skills/init/data-model.md` says (**Change procedure**, "A merge conflict in `ontology.md`"; read it with the Read tool), and write it on their yes, with its `schema` entry in `wiki/log.md` beside the merge's (step 5), all in the merge commit; first see that `{wiki} ontology check` doesn't call the file malformed. Never migrate before the merge commit: after step 6 and before step 7, run `{wiki} ontology migrate` (it only prints), and go on as that file says if it lists anything. If the user can't decide now, and always in an unattended run: `git merge --abort`, then report the file, and that the save waits until the user has resolved it with `/wiki:save`. |
| Anything else | Combine both sides. Where that isn't possible, keep the remote's version and record what was dropped. |

   `wiki/log.md` doesn't conflict when the wiki's `.gitattributes` has `wiki/log.md merge=union`; without it, "anything else" keeps both sides' entries, newest first.
3. A conflicted file you can't write or stage is the user's: one the guard protects (`.claude/settings…`, `.claude/sources/…`, `.claude/skills/…`, `.claude/agents/…`, `.mcp.json`), or one whose `git add` it refuses (a name with the word `push` in it, say). Attended, ask the user to resolve and stage it from a terminal, and go on when they say it's done; if they can't (a session on the web), run `git merge --abort`. Unattended, run `git merge --abort`. Either way report the file, and that the save waits until the user has resolved it.
4. No conflict markers may remain (`<<<<<<< `, `=======`, `>>>>>>> ` at a line's start); `{wiki} save` refuses while a changed file holds both a `<<<<<<< ` and a `>>>>>>> ` line.
5. **Log it.** Prepend an entry to `wiki/log.md`: `## YYYY-MM-DD | merge | <files>`, then one line per resolved file, `- <path>: <rule>; <what was combined, kept or dropped>` (a dropped figure or block with its citation; a question raised by its ID). Also one line per `resolved:` file save printed, `- <path>: <rule as save printed it>`.
6. **Commit the merge**: `git add -- <each path you resolved> wiki/log.md` (named paths only; save's `resolved:` files are staged already, and adding one again is harmless), then `git commit --no-edit` (the merge's own message).
7. Run the same `{wiki} save` call again. The report names the merge entry's lines.
