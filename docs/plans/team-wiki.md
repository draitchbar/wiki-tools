# Plan: a team wiki for coding agents

Status: handoff from a design discussion, 2026-12-23 and 24; steps 3 to 6 reordered with the owner, 2026-12-24. Nothing is built. Indexed in [the roadmap](../roadmap.md). **Decided** below is what the owner said; everything else is a proposal to check against the code and to question. This is an experiment: prefer the smallest version that teaches something.

This repository is public: no employer names, tickets, code or examples from work in it.

## Goal

A team wiki, built with wiki-tools, that gathers what is known about developing one software product: pull requests with their reviews, the codebase, Jira and Microsoft Teams. Two kinds of agents use it, both through the same MCP server (step 4):

- **Coding agents** (Claude Code, Copilot), while working in the code repository.
- **Other wikis' agents**, such as a personal wiki's: while researching, they look things up in the team wiki and cite its pages instead of copying its content.

Question to answer: does the wiki make coding agents do better work on the product?

## Decided

1. The ontology (`docs/plans/wiki-ontology.md`) comes first.
2. Then the pull request source is built and simply tried out, rather than running a formal test first.
3. The wiki also uses the `codebase`, `jira` and `ms-teams` sources.
4. After a quick check of the pages, a simple MCP server is built, before a longer trial. It should eventually run in a local container (e.g. Docker Desktop), preferably always on.
5. Other wikis' agents reach the team wiki through that MCP server too, not only coding agents.

## Order of work

### 1. Ontology
Proposed trigger for step 2: phases P1 (format and checks) and P2 (`{wiki} query`) merged. P3 and P4 can wait; the team wiki's first `ontology.md` can be written by hand.

Use the team wiki as a test case. Competency questions:
- Which decisions apply to this component?
- What replaced this decision, and why?
- Which conventions came out of pull request reviews?
- Which ticket led to this change?

Candidate page types: `component`, `decision`, `convention`, `pitfall`. Candidate relations: `applies_to`, and the planned `supersedes`.

### 2. Pull request source (`github-prs`)
A wiki-local source type first, so the plugin doesn't change; promoted to a standard type if it proves useful.

- **List new:** merged pull requests since a cursor (model: `jira`), starting with about the latest 30.
- **Fetch:** title, description, changed files, reviews, and inline review comments with file and line.
- **Skip:** bot comments (a review bot's output must not feed back into the wiki) and pull requests with no real discussion.
- **Save:** decisions, conventions and pitfalls on the relevant component page, citing the pull request and the files it changed. Never one page per pull request, and never who made a mistake.
- Prefer review comments that led to a code change.

What exists: `plugins/wiki/sources/codebase/gh.py` reads a pull request's description, files, reviews (each body cut to 500 characters) and general comments. It does not read inline review comments, and `codebase` is research-only, so nothing picks up merged pull requests.

### 3. Quick check
In the code repository, run `claude --add-dir <wiki folder>` on a few real tasks, with a line in its `AGENTS.md` or `CLAUDE.md`: check the wiki's index before changing code, never edit the wiki from here. (`--add-dir` also allows edits, so only that line and the permission prompts prevent them.)

This checks the pages, not the lookup: if they don't help when read, fix the content before building step 4.

### 4. A simple `wiki-context` MCP server
Built before a longer trial (owner's decision, 2026-12-24): with `--add-dir` the agent must remember to look and then pick the right page, so a poor result wouldn't say whether the wiki or the lookup failed. The server also gives no write access to the wiki, and one server can serve Claude Code and Copilot.

Named `wiki-context` because "reader" (`/wiki:bind-reader`) and `wiki-query` (`docs/plans/wiki-source.md`) are taken. Connections are named after the wiki.

Tools, with no model in the server:

| Tool | Returns |
|---|---|
| `context_for_files(paths)` | Pages that cite these files, then their folders: decisions, conventions, pitfalls. The most valuable one: build it first. |
| `search_wiki(query)` | Pages by words, name, alias or ticket key: title, summary, matching lines |
| `read_page(path)` | One page with its citations, its date and the wiki's commit, so another wiki can cite it |

- Python, started with the session, reading a local wiki folder. Nothing else in this version.
- Include rejected and superseded decisions, marked as such, so agents don't propose them again.
- For another wiki's agent, `search_wiki` and `read_page` are the entry points; `context_for_files` is for coding agents.
- Current code and Jira status are looked up live, not served from the wiki.
- Speed is not the constraint: on a made-up wiki of 2,000 pages, git searches took 30 to 50 ms and a full citation index about 120 ms (Linux). The agent's context is: few, ranked, short results.

### 5. Use it
Work normally for about two weeks, in the code repository and in one other wiki. Note each time the wiki helped, misled the agent or had nothing to say.

If the result is unclear, a stricter test: 5 to 10 finished tickets, each solved with and without the wiki from the commit before the fix, with those pull requests and anything later left out of the wiki.

- Clearly helps: go on to step 6.
- Helps, but the right page is often missed: improve the ranking and the tools first.
- No difference: look at which pages were read, and rethink; the server may be dropped.

## Later, only if step 5 shows value

### 6. The full `wiki-context`
A second plugin in this marketplace, for *using* a wiki from a code repository; `wiki` stays for maintaining one.

- `report_gap(question)` queues an issue in the wiki's repository; never edits a page. Creating issues needs a further permission.
- `read_page` also gives signals for stale or unreviewed content.
- The server keeps its own clone, fetches in the background and reads from git at `origin/main` (`git show`, `git grep`), so no worktree is needed. A local path still works.
- A Dockerfile. Always on through Compose, HTTP on `127.0.0.1` only, `Origin` checked, the clone in a volume, a read-only token outside git.
- To keep a shared server possible: repository-relative paths, no state between calls, settings in environment variables. A shared server also needs sign-in.
- Skills: `context` (look up before changing code) and `review` (check a change against the wiki only; every comment cites a page; advise, never approve or block; stop if the wiki can't be reached).

### 7. Automatic research
A nightly unattended run on reported gaps, with `--critique` and `verify-all`. `/wiki:research` has no unattended mode today. Start with every update as a pull request; later publish only cited facts about how the code works. A person decides on reasons for decisions, conflicts with a page, deletions and conventions. Research describes what the code does, never that it is right, or a wrong page can lead to wrong code that then confirms it.

### 8. Team use
- `/wiki:save` pushes ordinary page changes to the default branch; a team may want a pull request instead (rejected in `docs/adr.md` for the current use).
- Teams: one or two decision channels and the design documents, no chats; tell the team, get IT approval, save outcomes rather than conversations.
- One machine ingests: two machines ingesting one source is unsolved (`docs/roadmap.md`).

## Similar work
- Unblocked (commercial; GitHub, Jira, Teams and more over MCP) and Enhanciar (hosted wiki).
- repowise (decisions linked to files, a one-line notice on edit), decision-ledger (`decisions_for_path`, `check_change`; maturity not checked), adrkit (surfaces rejected decisions), mcp-llm-wiki.
- [Evaluating AGENTS.md](https://arxiv.org/pdf/2602.11988): context files raised cost without a significant change in success rate, so store only what the code doesn't already say.

## Open questions
- How another wiki uses the server: ad hoc, or as a source with a contract, a reader binding and a citation format that can be checked later.
- Whether [A wiki as a research source for another wiki](wiki-source.md) is still needed for the team wiki. There, the other wiki's agent does the research and answers; this server has no model and only returns pages.
- Which code repository to use.
- Whether P2 is really needed before the pull request source.
- How pull request citations look, and how `context_for_files` finds changed files from them.
