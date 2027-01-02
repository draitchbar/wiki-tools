# Plan: a team wiki for coding agents

Status: handoff from a design discussion, 2026-12-23 and 24; steps 3 to 6 reordered with the owner, 2026-12-24; designs for steps 2 and 4 written and reviewed the same day ([`github-prs`](github-prs.md), [`wiki-context`](wiki-context.md)). Built: `wiki-context`'s phases 1 (1a, its page reader and `check`; 1b, the server, 2026-12-29) and 2 (the plugin's skills and research agent, several wikis, 2026-12-30) and the `github-prs` source type (its phases 1 to 3, 2027-01-01). The team wiki exists, with its ontology and component pages, and its first ingest of pull requests is done. Not built: the `wiki-context` source type (Decided 5), and everything under **Later**. Indexed in [the roadmap](../roadmap.md). **Decided** below is what the owner said; everything else is a proposal to check against the code and to question. This is an experiment: prefer the smallest version that teaches something.

**TL;DR**
- An experiment: does a wiki of what is known about one product (pull requests and reviews, code, Jira, Teams) make coding agents do better work on it?
- Coding agents and other wikis' agents read it through one read-only MCP server, `wiki-context`.
- Done: the ontology's P1 and P2, `github-prs`, the server, the wiki and its first ingest.
- Next: a quick check on real coding tasks, then the `wiki-context` source type and two weeks of normal use.
- A container, gap reports, nightly research and team use come only if that shows value.
- Pages name no people; some do today, to be cleaned up.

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
5. Other wikis' agents reach the team wiki through that MCP server too, not only coding agents: through a standard source type, `wiki-context`, whose wrapper is an MCP client of the server, already within the experiment (2026-12-24).
6. Page shape (2026-12-24): `component` pages carry a `paths` list (matched longest prefix first) and the sections `## Decisions`, `## Conventions`, `## Pitfalls`; decisions are pages of their own with `explains`, `supersedes`, `status` (`current | rejected | superseded`) and `status_as_of`. A pull request is cited as `GitHub PR <key>: #<n> <title> (merged YYYY-MM-DD)`, inline `(GitHub PR <key> #<n>, <path>)`; no line numbers, no SHA. No names of people on pages.
7. `github-prs` (2026-12-24): a standard type from the start, one code repository per instance; only PRs authored by a team list kept in the instance (updatable; new listings only); a backfill of about 30 PRs (the first design's cut-off date, with a held-out test set, was removed, owner, 2026-12-30); review comments from bots and humans count by their outcome (2026-12-28): fixed by a code change and a general lesson likely to recur, a follow-up agreed, or declined with a reason (the plan's section 4), calibrated on real data; read with `gh` over GitHub's REST interface, locally or in a cloud session, the latter not yet tested live ([the cloud plan](github-prs-cloud.md)).
8. `wiki-context` (2026-12-24): a second plugin here, `plugins/wiki-context-mcp/`, with skills the coding agent discovers and a research agent working through the server's tools; nothing committed to the code repository; both clients, both systems; everything through the MCP server.
9. Designs are graded by a gate (the owner's requirements met), then maintenance 50%, requirements 30%, setup 20%.

## Order of work

### 1. Ontology
Proposed trigger for step 2: phases P1 (format and checks) and P2 (`{wiki} query`) merged. Both are, and P3 too: `/wiki:init` drafts the team wiki's `ontology.md`. P4 can wait.

The team wiki has its ontology and its `component` pages. It was the test case, with these competency questions:
- Which decisions apply to this component?
- What replaced this decision, and why?
- Which conventions came out of pull request reviews?
- Which ticket led to this change?

Candidate page types: `component`, `decision`, `convention`, `pitfall`. Candidate relations: `applies_to`, and the planned `supersedes`.

### 2. Pull request source (`github-prs`)
Design: [`github-prs`](github-prs.md). The type is built, its evidence rule calibrated, and this wiki's first ingest done. Replaces this plan's first sketch (wiki-local first, bot comments skipped) with Decided 7.

Left to do:
- **Read the early pull requests again.** Most were read before the newer rules for keeping design decisions. It waits for the fixes of issues #516 and #517; then **Handled PRs again** in the type's contract does it.
- **Take people's names off the pages** (Decided 6). The ones found came from other sources than pull requests.
- **The page shape that worked** goes into the type's contract (a `## Data model` section) and a decision under `docs/adr/`: phase 4 of [its plan](github-prs.md), neither written yet.

### 3. Quick check
**Next.** The server of step 4 is already connected in the code repository, but no coding task is known to have used it yet. So try it on a few real tasks there, and see whether the pages it returns help.

Without the server: run `claude --add-dir <wiki folder>` on the tasks, with a line in its `AGENTS.md` or `CLAUDE.md`: check the wiki's index before changing code, never edit the wiki from here. (`--add-dir` also allows edits, so only that line and the permission prompts prevent them.)

This step is about the pages; with the server it also shows whether the right one is found. If they don't help when read, fix the content before the trial (step 5).

### 4. A simple `wiki-context` MCP server
Design: [`wiki-context`](wiki-context.md), which supersedes the sketch below where they differ (it reads the wiki through git at one commit, adds `wiki_info`, a call log and the research agent).

Built before a longer trial (owner's decision, 2026-12-24): with `--add-dir` the agent must remember to look and then pick the right page, so a poor result wouldn't say whether the wiki or the lookup failed. The server also gives no write access to the wiki, and one server can serve Claude Code and Copilot.

The server, the plugin's two skills and its research agent are built ([how to use it](../wiki-context.md)); one server can serve several wikis. On 2026-12-29 the owner moved it (phase 1b) ahead of the calibration and first ingest of step 2 and the quick check of step 3.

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
Not started. Work normally for about two weeks, in the code repository and in one other wiki. Note each time the wiki helped, misled the agent or had nothing to say.

`log-summary --by-branch` shows what each branch of the code repository was served ([the plan](wiki-context.md), "Judging use"). Judge by it with care: work in a worktree entered after the session started, or by a subagent in its own worktree, is expected under the first folder's branch; not verified by a run.

If the result is unclear, a stricter test: 5 to 10 finished tickets, each solved with and without the wiki from the commit before the fix, with those pull requests and anything later left out of the wiki: take work not merged yet, or an older commit of the wiki. The source itself holds nothing back.

- Clearly helps: go on to step 6.
- Helps, but the right page is often missed: improve the ranking and the tools first.
- No difference: look at which pages were read, and rethink; the server may be dropped.

## Later, only if step 5 shows value

### 6. The full `wiki-context`
What is left for the plugin `wiki-context-mcp`, built in step 4, for *using* a wiki from another repository; `wiki` stays for maintaining one.

- `report_gap(question)` queues an issue in the wiki's repository; never edits a page. Creating issues needs a further permission.
- `read_page` also gives signals for stale or unreviewed content.
- The container, HTTP and a clone kept current in the background: [Wiki instances on Docker](wiki-docker.md), which starts after step 5.
- To keep a shared server possible: repository-relative paths, no state between calls, settings in environment variables. A shared server also needs sign-in.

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
- Whether [A wiki as a research source for another wiki](wiki-source.md) is still needed for the team wiki. There, the other wiki's agent does the research and answers; this server has no model and only returns pages. [Deep research](wiki-deep-research.md) (designed 2026-12-31) covers coding sessions; one wiki asking another stays open.
