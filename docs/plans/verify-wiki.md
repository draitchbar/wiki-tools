# Plan: `verify-wiki`, an agent checks a change in a live wiki session

**TL;DR**
- A repo skill, `verify-wiki`, lets an agent try a change in a real session of a throwaway wiki, instead of leaving it to the owner.
- One new script builds the wiki and a copy of the plugin. The existing `tests/live/run.sh` runs the sessions.
- Three features at first: ingest, save and the `wiki-researcher` agent. What proves each is a file, a commit or an event in the client's record, never the model's word.
- Claude Code first; Copilot CLI follows for `wiki-researcher`.
- Model runs need a computer where the client is signed in.

Designed and approved by the owner 2027-01-02, the rule change included. Indexed in [the roadmap](../roadmap.md); deleted when built.

## Goal and requirements
1. An agent checks a change to the plugins in a live session itself: build, start, drive, keep the evidence, clean up.
2. It never touches a real wiki, account, source, the user's settings or this checkout. All content is made up.
3. The plugin runs unmodified, guard included, and the session is proven ready before its result counts.
4. Each feature's proof is a fact on disk or in the client's event stream.
5. Small: a run tries only the feature the change touches. Never in CI (`docs/adr.md`, 6).

## The two open points
**How to start the manual-only skills.** In Claude Code this is solved: `claude -p "/wiki:ingest raw"` counts as typing the command, and the skill's questions are answered by resuming the session. An agent did this on 2027-01-02 (`tests/live/results.md`, "The Linux pass"). Copilot CLI can't: `copilot -p` passes the command on as words. `copilot --acp` can, but needs a driver, which [the Docker plan](wiki-docker.md) builds for its own use. Until then those skills stay the user's step in Copilot.

**Which features first.** Ingest (the most used, and it asks questions), save (it pushes) and `wiki-researcher` (#574 changed what it is shown, and wasn't tried live). Another feature is added with the first change that needs it; lint is the likely next one.

## What is reused

| Exists | Choice | Why |
|---|---|---|
| `tests/live/run.sh` | reuse, unchanged | its variables let it run any plugin folder in any wiki, and resume |
| `tests/ontology-wiki` | reuse, for ingest and save | 17 made-up pages and a data model; the builder adds what a live wiki needs |
| `commit_wiki` in `tests/wiki_context_story.py` | reuse, for `wiki-researcher` | it already holds the case #574 fixed: a rejected decision, "Cache invoices", that its component's Decisions section doesn't link |
| `tests/live/setup.sh` | leave | it replaces the plugin's hooks with recording ones, so it doesn't test the real plugin |

## Files

| File | Change | Lines, about |
|---|---|---|
| `.claude/skills/verify-wiki/SKILL.md` | new; an agent may start it itself | 80 |
| `tests/live/build_wiki.py` | new; runs with `.venv`'s Python, since `commit_wiki` imports pytest | 200 |
| `tests/test_live_build_wiki.py` | new | 100 |
| `implement-feature-ai/SKILL.md`, step 6 | live steps go through `verify-wiki` | 3 |
| `docs/dev/` (`development.md`, `layout.md`, `skills-design.md`), `tests/live/README.md` | pointers and corrections | 10 |

## The build
`build_wiki.py <new folder outside the repo> [<commit>]` calls no model. It refuses a folder that exists or is inside the repo, and uncommitted changes under `plugins/`. It writes:
- **`plugins/<name>/<commit>/`** for both plugins, from `git archive`. The guard's start line then shows that commit, and nothing is written to the checkout. An older commit gives the "before" side of a comparison.
- **`wiki/`**: the ontology wiki with the folders, settings and sync log it lacks (`wiki-check` fails it on five points today), the guard section that makes a guard check the session's first call, one new note in `raw/` that leaves out whether an amount includes VAT, and a save setting that points to **`remote.git`** beside it, one commit behind.
- **`team-wiki/`** and **`code/`**, an empty repository, for `wiki-researcher`. The server's call log goes to the build folder (`WIKI_CONTEXT_LOG`), not the user's.
- **`mcp.json`**, which registers the `wiki-context` server for the session in `code/` only (`--mcp-config`, with `--agent wiki-context-mcp:wiki-researcher`).
- **`wiki.env`** and **`code.env`**: `run.sh`'s variables, the model and the flags.

## Starting a session
One command each, since a shell's variables don't last between an agent's calls:

```bash
. "$OUT/wiki.env" && bash tests/live/run.sh claude ready "/cost" "${CLAUDE_FLAGS[@]}"
. "$OUT/wiki.env" && bash tests/live/run.sh claude ingest-1 "/wiki:ingest raw" "${CLAUDE_FLAGS[@]}"
. "$OUT/wiki.env" && SPIKE_RESUME=<session id> bash tests/live/run.sh claude ingest-2 "<answers>" "${CLAUDE_FLAGS[@]}"
```

- **The flags** leave out the user's settings, plugins and servers (`--setting-sources project --strict-mcp-config`), allow edits and what the wiki template allows, allow reading the exported plugin, and cap the cost (`--max-budget-usd`). `WIKI_SAVE_TEST_FILE_URLS=1` lets save push to the local remote. No permission bypass.
- **On Windows** the commands are for Git Bash. From Copilot CLI, whose shell there is PowerShell, the skill says to start Git Bash by its path. Git Bash turns an argument that starts with `/` into a path, so the env files set `MSYS2_ARG_CONV_EXCL`.
- Each run that writes gets a fresh build.

## What proves each feature

| Feature | Passed when |
|---|---|
| Ready, no model | the start event names the exported plugin, and a start hook printed `Wiki guard: active (<commit>)`; for `wiki-researcher`, the server is connected and the agent listed |
| Ready, in each wiki run | the guard refused its check call |
| Ingest | after the first run nothing is committed; after the answers there is one ingest commit, a date in the sync log, and a page with the amount that cites the note |
| Save | the remote's `main` equals the wiki's `HEAD`, and didn't before |
| `wiki-researcher` | the answer cites "Cache invoices" as rejected, and the record holds the server's reply that named it |

A run is **not ready** (a ready proof is missing, or not signed in), **not attempted** (the command or tool call never appears, or the budget or time ran out; run once more, then report), **failed** or **passed**.

## Evidence and clean-up
`$OUT/runs/` keeps each session's stream, errors, arguments and client version. `results.md` gets one row: date, client, version, model, commit, feature, outcome, cost. After every run, failed ones too, `claude purge -y <folder>` removes the client's own record of that folder and no other. The agent deletes `$OUT` once the results are written down and the pull request is merged or closed.

## Cost
Not measured yet; the first runs record it. The caps are guesses: $3 a wiki session, so $6 for an ingest, and $1 for `wiki-researcher`. One feature tried once needs no question inside work the user started. More than that is asked first, with the total cap.

## Tests
In CI, without a model: `wiki-check` finds nothing on a built wiki but the plugin setting left out on purpose; `save --check` accepts the local remote; the server's log path is the build folder's; `read_page` lists "Cache invoices" as not linked by its component's section.

## Delivery
1. **The skill for Claude Code,** the builder, its tests, the docs, and idea A's rule in `docs/dev/agent-pr-flow.md` (run a wording change before and after, pass mark first; exempt is a change not meant to alter what an agent does, a corrected reference, say). Done when ingest, save and `wiki-researcher` have each passed once live, on a signed-in computer.
2. **Copilot CLI for `wiki-researcher`.** Done when it has passed once live.

Idea A's first use is the next pull request that changes a skill's or agent's wording: its pass mark, the old and the new wording about three times each, on the same model, and the total cap asked first.

After phase 2, A and B leave the roadmap.

## Rule change, accepted by the owner
Agents may start manual-only skills themselves, in a scratch wiki through `verify-wiki`. `AGENTS.md` ("Test plans for a wiki session") calls them the user's step, and decision 6 says live checks run by hand. Each gets a few words; `AGENTS.md` and `CONTRIBUTING.md` have 38 bytes left. In a real wiki, and for manual-only skills in Copilot CLI, the step stays the user's.

## Risks and open live checks
- **Not tried with a model:** the guard's refusal in the event stream, the resumed turn through `run.sh`, the rule for reading the plugin's files. Phase 1 tries them first; if the refusal isn't in the hook events, the tool's result shows it.
- **Starting a second session:** an agent's own permission mode may refuse `claude -p`, as it did once in a cloud session. Then the skill reports it and the run is the user's to allow; no way round it.
- **Windows:** the argument setting and the form of paths in the read rule.
- **Copilot (phase 2):** starting a plugin's agent, and signing in with a separate profile folder.
- **Cloud sessions:** Claude Code wasn't signed in inside the cloud container tried, so there only the build and the no-model check work.

## Review outcomes
One design (small goal), one reviewer, no blocker.
- **Fixed:** the server's log went to the user's folder; the start lines needed one command and a Windows form; the size was too low (330 lines, now about 400); decision 6's "by hand"; clean-up after failed runs; idea A's rule waited for phase 2.
- **Dropped:** lint as a first feature, Copilot in phase 1, an edit to `save.py`'s docstring.
- **Second round:** the reviewer found the first fixes in place, and one new problem: the case that proves `wiki-researcher` failed in the plugin at the time.
- **After the approval:** #574 fixed that case (issue #545) in the server, so its trial of old and new wording, 12 sessions, is gone from phase 2.
- **Kept against the review:** the change to `AGENTS.md`. Left as it is, it would tell agents to hand the owner the steps this skill exists to take over.
- **Grades:** designer maintenance 9, requirements 7.5, setup 8; reviewer 7.5, 7 and 7.5, before the fixes.
